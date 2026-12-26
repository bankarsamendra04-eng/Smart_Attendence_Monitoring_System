"""Lightweight multi-face tracker and temporal identity confirmation (3-of-5)."""

from collections import deque
from dataclasses import dataclass, field
import math


def compute_iou(box_a: tuple[int, int, int, int], box_b: tuple[int, int, int, int]) -> float:
    """Compute Intersection-over-Union between two (x, y, w, h) bounding boxes."""
    ax1, ay1, aw, ah = box_a
    bx1, by1, bw, bh = box_b
    ax2, ay2 = ax1 + max(0, aw), ay1 + max(0, ah)
    bx2, by2 = bx1 + max(0, bw), by1 + max(0, bh)

    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter == 0:
        return 0.0
    area_a = max(0, aw) * max(0, ah)
    area_b = max(0, bw) * max(0, bh)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def _center_distance(box_a: tuple[int, int, int, int], box_b: tuple[int, int, int, int]) -> float:
    cx1 = box_a[0] + box_a[2] / 2.0
    cy1 = box_a[1] + box_a[3] / 2.0
    cx2 = box_b[0] + box_b[2] / 2.0
    cy2 = box_b[1] + box_b[3] / 2.0
    return math.hypot(cx1 - cx2, cy1 - cy2)


@dataclass
class TrackState:
    """Per-face temporary track state and confirmation history."""

    track_id: str
    bbox: tuple[int, int, int, int]
    confirm_window: int = 5
    missed_frames: int = 0
    history: deque = field(default_factory=deque)
    confirmed_student_id: int | None = None
    confirmed_roll_number: str | None = None
    confirmed_full_name: str | None = None
    confirmed_score: float | None = None

    def __post_init__(self):
        if not isinstance(self.history, deque) or self.history.maxlen != self.confirm_window:
            self.history = deque(self.history, maxlen=self.confirm_window)


@dataclass
class TrackedDetection:
    """Detection enriched with temporary track ID and temporal confirmation state."""

    track_id: str
    bbox: tuple[int, int, int, int]
    detection_confidence: float
    status: str  # CONFIRMED | PENDING | UNKNOWN | AMBIGUOUS
    newly_confirmed: bool
    hits: int
    confirm_hits_required: int
    confirm_window: int
    student_id: int | None = None
    roll_number: str | None = None
    full_name: str | None = None
    similarity_score: float | None = None
    reason: str = ""


class FaceTracker:
    """Associates detected faces across frames and enforces N-of-M temporal confirmation."""

    def __init__(
        self,
        confirm_hits: int = 3,
        confirm_window: int = 5,
        max_missed_frames: int = 6,
        iou_threshold: float = 0.30,
    ):
        self.confirm_hits = max(1, int(confirm_hits))
        self.confirm_window = max(self.confirm_hits, int(confirm_window))
        self.max_missed_frames = max(1, int(max_missed_frames))
        self.iou_threshold = float(iou_threshold)
        self._next_id = 1
        self._tracks: dict[str, TrackState] = {}

    @property
    def active_tracks(self) -> dict[str, TrackState]:
        """Return currently active temporary tracks."""
        return dict(self._tracks)

    def reset(self) -> None:
        """Clear all temporary tracking state."""
        self._tracks.clear()
        self._next_id = 1

    def _associate(
        self, detections: list[dict]
    ) -> tuple[dict[int, str], list[int]]:
        """Greedily match detection indices to existing track_ids."""
        matched: dict[int, str] = {}
        used_tracks: set[str] = set()

        # Pass 1: IoU matching (highest IoU first)
        candidates: list[tuple[float, int, str]] = []
        for det_idx, det in enumerate(detections):
            det_box = det["bbox"]
            for tid, track in self._tracks.items():
                iou = compute_iou(det_box, track.bbox)
                if iou >= self.iou_threshold:
                    candidates.append((iou, det_idx, tid))
        candidates.sort(key=lambda x: x[0], reverse=True)

        for _, det_idx, tid in candidates:
            if det_idx not in matched and tid not in used_tracks:
                matched[det_idx] = tid
                used_tracks.add(tid)

        # Pass 2: Small-movement fallback using normalized center distance
        dist_candidates: list[tuple[float, int, str]] = []
        for det_idx, det in enumerate(detections):
            if det_idx in matched:
                continue
            det_box = det["bbox"]
            for tid, track in self._tracks.items():
                if tid in used_tracks:
                    continue
                ref_size = max(det_box[2], det_box[3], track.bbox[2], track.bbox[3], 1)
                dist = _center_distance(det_box, track.bbox)
                if dist <= 0.60 * ref_size:
                    dist_candidates.append((dist, det_idx, tid))
        dist_candidates.sort(key=lambda x: x[0])

        for _, det_idx, tid in dist_candidates:
            if det_idx not in matched and tid not in used_tracks:
                matched[det_idx] = tid
                used_tracks.add(tid)

        unmatched = [i for i in range(len(detections)) if i not in matched]
        return matched, unmatched

    def update(self, detections: list[dict]) -> list[TrackedDetection]:
        """Update tracks with current frame detections and return tracked results.

        Each detection dict must contain:
          bbox, detection_confidence, outcome ('MATCHED'|'UNKNOWN'|'AMBIGUOUS'),
          student_id, roll_number, full_name, similarity_score, reason.
        """
        matched_map, unmatched_indices = self._associate(detections)
        matched_track_ids = set(matched_map.values())

        # Increment missed_frames on unmatched tracks and expire stale ones
        for tid in list(self._tracks.keys()):
            if tid not in matched_track_ids:
                self._tracks[tid].missed_frames += 1
                if self._tracks[tid].missed_frames > self.max_missed_frames:
                    del self._tracks[tid]

        # Create new temporary tracks for newly entered faces
        for det_idx in unmatched_indices:
            tid = f"T-{self._next_id}"
            self._next_id += 1
            self._tracks[tid] = TrackState(
                track_id=tid,
                bbox=detections[det_idx]["bbox"],
                confirm_window=self.confirm_window,
            )
            matched_map[det_idx] = tid

        results: list[TrackedDetection] = []
        for det_idx, det in enumerate(detections):
            tid = matched_map[det_idx]
            track = self._tracks[tid]
            track.bbox = det["bbox"]
            track.missed_frames = 0

            outcome = det["outcome"]
            sid = det.get("student_id")
            score = det.get("similarity_score")

            if outcome == "MATCHED" and sid is not None:
                track.history.append(("MATCHED", sid))
                hits_for_sid = sum(
                    1 for o, s in track.history if o == "MATCHED" and s == sid
                )
            else:
                # UNKNOWN and AMBIGUOUS never count as identity hits
                track.history.append((outcome, None))
                hits_for_sid = 0

            newly_confirmed = False

            if track.confirmed_student_id is not None:
                # Already confirmed: check if a *different* student legitimately reached confirm_hits
                if (
                    outcome == "MATCHED"
                    and sid is not None
                    and sid != track.confirmed_student_id
                    and hits_for_sid >= self.confirm_hits
                ):
                    track.confirmed_student_id = sid
                    track.confirmed_roll_number = det.get("roll_number")
                    track.confirmed_full_name = det.get("full_name")
                    track.confirmed_score = score
                    newly_confirmed = True
                status = "CONFIRMED"
                out_sid = track.confirmed_student_id
                out_roll = track.confirmed_roll_number
                out_name = track.confirmed_full_name
                out_score = score if (outcome == "MATCHED" and sid == out_sid) else track.confirmed_score
                out_hits = self.confirm_hits
                out_reason = "Confirmed across multiple frames (duplicate confirmation suppressed)."
            elif outcome == "MATCHED" and sid is not None and hits_for_sid >= self.confirm_hits:
                track.confirmed_student_id = sid
                track.confirmed_roll_number = det.get("roll_number")
                track.confirmed_full_name = det.get("full_name")
                track.confirmed_score = score
                newly_confirmed = True
                status = "CONFIRMED"
                out_sid = sid
                out_roll = track.confirmed_roll_number
                out_name = track.confirmed_full_name
                out_score = score
                out_hits = hits_for_sid
                out_reason = f"Identity confirmed ({hits_for_sid}/{self.confirm_window} frames)."
            elif outcome == "MATCHED" and sid is not None:
                status = "PENDING"
                out_sid = None  # Not confirmed yet; do not expose as confirmed identity
                out_roll = None
                out_name = None
                out_score = score
                out_hits = hits_for_sid
                out_reason = f"Pending confirmation ({hits_for_sid}/{self.confirm_hits} hits)."
            else:
                status = outcome  # UNKNOWN or AMBIGUOUS
                out_sid = None
                out_roll = None
                out_name = None
                out_score = score
                out_hits = 0
                out_reason = det.get("reason", "")

            results.append(
                TrackedDetection(
                    track_id=tid,
                    bbox=track.bbox,
                    detection_confidence=float(det["detection_confidence"]),
                    status=status,
                    newly_confirmed=newly_confirmed,
                    hits=out_hits,
                    confirm_hits_required=self.confirm_hits,
                    confirm_window=self.confirm_window,
                    student_id=out_sid,
                    roll_number=out_roll,
                    full_name=out_name,
                    similarity_score=out_score,
                    reason=out_reason,
                )
            )

        return results
