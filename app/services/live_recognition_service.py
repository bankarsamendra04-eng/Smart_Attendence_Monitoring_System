"""In-memory live frame recognition service with per-admin session isolation."""

from collections import OrderedDict
import io
import threading

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.extensions import db
from app.models.attendance import RecognitionLog
from app.services.recognition_service import RecognitionService
from app.vision.tracker import FaceTracker, TrackedDetection


class LiveSessionStore:
    """Thread-safe, bounded store of FaceTracker instances keyed by (admin_id, session_id)."""

    def __init__(self, max_sessions: int = 64):
        self.max_sessions = max_sessions
        self._lock = threading.Lock()
        self._sessions: OrderedDict[tuple[int, str], FaceTracker] = OrderedDict()

    def get_or_create(
        self,
        admin_id: int,
        live_session_id: str,
        confirm_hits: int,
        confirm_window: int,
        max_missed_frames: int,
        iou_threshold: float,
    ) -> FaceTracker:
        key = (int(admin_id), str(live_session_id))
        with self._lock:
            if key in self._sessions:
                self._sessions.move_to_end(key)
                return self._sessions[key]
            tracker = FaceTracker(
                confirm_hits=confirm_hits,
                confirm_window=confirm_window,
                max_missed_frames=max_missed_frames,
                iou_threshold=iou_threshold,
            )
            self._sessions[key] = tracker
            if len(self._sessions) > self.max_sessions:
                self._sessions.popitem(last=False)
            return tracker

    def reset(self, admin_id: int, live_session_id: str) -> bool:
        key = (int(admin_id), str(live_session_id))
        with self._lock:
            tracker = self._sessions.pop(key, None)
            if tracker is not None:
                tracker.reset()
                return True
            return False


live_session_store = LiveSessionStore()


class LiveRecognitionService:
    """Processes single live webcam frames in memory using YuNet, SFace, and FaceTracker."""

    SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}

    def __init__(
        self,
        yunet_model_path: str,
        sface_model_path: str,
        cosine_threshold: float = 0.42,
        ambiguity_margin: float = 0.05,
        confirm_hits: int = 3,
        confirm_window: int = 5,
        max_missed_frames: int = 6,
        iou_threshold: float = 0.30,
        max_frame_dim: int = 640,
        max_frame_bytes: int = 2 * 1024 * 1024,
        store: LiveSessionStore | None = None,
    ):
        self.recognition_service = RecognitionService(
            yunet_model_path=yunet_model_path,
            sface_model_path=sface_model_path,
            cosine_threshold=cosine_threshold,
            ambiguity_margin=ambiguity_margin,
        )
        self.confirm_hits = int(confirm_hits)
        self.confirm_window = int(confirm_window)
        self.max_missed_frames = int(max_missed_frames)
        self.iou_threshold = float(iou_threshold)
        self.max_frame_dim = int(max_frame_dim)
        self.max_frame_bytes = int(max_frame_bytes)
        self.store = store or live_session_store

    @classmethod
    def decode_frame_bytes(
        cls, raw_bytes: bytes, max_frame_dim: int
    ) -> tuple[np.ndarray | None, str | None]:
        """Decode image bytes strictly in memory, apply EXIF orientation, and bound size."""
        if not raw_bytes:
            return None, "Empty frame payload."
        try:
            with Image.open(io.BytesIO(raw_bytes)) as pil_img:
                fmt = (pil_img.format or "").upper()
                if fmt not in cls.SUPPORTED_FORMATS:
                    return None, f"Unsupported frame format '{fmt or 'UNKNOWN'}'."
                pil_img = ImageOps.exif_transpose(pil_img)
                rgb = pil_img.convert("RGB")
                bgr = cv2.cvtColor(np.ascontiguousarray(np.array(rgb)), cv2.COLOR_RGB2BGR)
        except (UnidentifiedImageError, OSError, ValueError):
            return None, "Malformed or corrupted frame image."

        if bgr is None or bgr.ndim != 3 or bgr.shape[2] != 3 or bgr.size == 0:
            return None, "Invalid frame dimensions."

        h, w = bgr.shape[:2]
        if max_frame_dim > 0 and max(w, h) > max_frame_dim:
            scale = float(max_frame_dim) / float(max(w, h))
            bgr = cv2.resize(
                bgr,
                (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                interpolation=cv2.INTER_AREA,
            )
        return np.ascontiguousarray(bgr, dtype=np.uint8), None

    def process_frame(
        self,
        admin_id: int,
        live_session_id: str,
        raw_bytes: bytes,
        log_confirmations: bool = True,
    ) -> tuple[dict, int]:
        """Run YuNet + SFace + FaceTracker on an in-memory frame."""
        if len(raw_bytes) > self.max_frame_bytes:
            return {"ok": False, "error": "Frame payload exceeds maximum allowed size."}, 413

        bgr, err = self.decode_frame_bytes(raw_bytes, self.max_frame_dim)
        if bgr is None:
            return {"ok": False, "error": err or "Invalid frame."}, 400

        h, w = bgr.shape[:2]
        tracker = self.store.get_or_create(
            admin_id=admin_id,
            live_session_id=live_session_id,
            confirm_hits=self.confirm_hits,
            confirm_window=self.confirm_window,
            max_missed_frames=self.max_missed_frames,
            iou_threshold=self.iou_threshold,
        )

        detected = self.recognition_service.detector.detect_faces(bgr)
        eligible = self.recognition_service.load_eligible_students()

        raw_detections: list[dict] = []
        for det in detected:
            emb = self.recognition_service.recognizer.extract_embedding(bgr, det.face_row)
            if emb is None:
                raw_detections.append(
                    {
                        "bbox": det.bbox,
                        "detection_confidence": det.confidence,
                        "outcome": "UNKNOWN",
                        "student_id": None,
                        "roll_number": None,
                        "full_name": None,
                        "similarity_score": None,
                        "reason": "Could not extract valid face embedding.",
                    }
                )
            else:
                outcome, info = self.recognition_service.match_embedding(emb, eligible)
                raw_detections.append(
                    {
                        "bbox": det.bbox,
                        "detection_confidence": det.confidence,
                        "outcome": outcome,
                        "student_id": info.get("student_id"),
                        "roll_number": info.get("roll_number"),
                        "full_name": info.get("full_name"),
                        "similarity_score": info.get("similarity_score"),
                        "reason": info.get("reason", ""),
                    }
                )

        tracked: list[TrackedDetection] = tracker.update(raw_detections)

        if log_confirmations:
            logged_any = False
            for t in tracked:
                if t.newly_confirmed and t.student_id is not None:
                    db.session.add(
                        RecognitionLog(
                            session_id=None,
                            student_id=t.student_id,
                            event_type="LIVE_CONFIRMED",
                            confidence_score=t.similarity_score,
                            message=f"Live track {t.track_id} confirmed ({t.hits}/{t.confirm_window} frames).",
                        )
                    )
                    logged_any = True
            if logged_any:
                db.session.commit()

        summary = {"confirmed": 0, "pending": 0, "unknown": 0, "ambiguous": 0}
        confirmed_map: dict[int, dict] = {}
        faces_payload: list[dict] = []

        for t in tracked:
            key = t.status.lower()
            if key in summary:
                summary[key] += 1
            if t.status == "CONFIRMED" and t.student_id is not None:
                confirmed_map[t.student_id] = {
                    "student_id": t.student_id,
                    "roll_number": t.roll_number,
                    "full_name": t.full_name,
                    "similarity_score": round(t.similarity_score, 3)
                    if t.similarity_score is not None
                    else None,
                    "track_id": t.track_id,
                }
            faces_payload.append(
                {
                    "track_id": t.track_id,
                    "bbox": list(t.bbox),
                    "detection_confidence": round(t.detection_confidence, 3),
                    "status": t.status,
                    "newly_confirmed": t.newly_confirmed,
                    "hits": t.hits,
                    "confirm_hits_required": t.confirm_hits_required,
                    "confirm_window": t.confirm_window,
                    "roll_number": t.roll_number if t.status == "CONFIRMED" else None,
                    "full_name": t.full_name if t.status == "CONFIRMED" else None,
                    "similarity_score": round(t.similarity_score, 3)
                    if t.similarity_score is not None
                    else None,
                    "reason": t.reason,
                }
            )

        return (
            {
                "ok": True,
                "frame_width": w,
                "frame_height": h,
                "face_count": len(faces_payload),
                "eligible_student_count": len(eligible),
                "faces": faces_payload,
                "confirmed_students": list(confirmed_map.values()),
                "summary": summary,
            },
            200,
        )
