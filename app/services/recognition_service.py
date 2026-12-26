"""Modular student identity matching, ambiguity handling, and test logging service."""

import base64
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from app.extensions import db
from app.models.attendance import RecognitionLog
from app.models.embedding import FaceEmbedding
from app.models.student import Student
from app.vision.detector import DetectedFace, YuNetDetector
from app.vision.recognizer import EMBEDDING_DIM, SFaceRecognizer, cosine_similarity, normalize_embedding


@dataclass
class FaceMatchResult:
    """Recognition outcome for one detected face (never exposes raw vectors)."""

    face_index: int
    bbox: tuple[int, int, int, int]
    detection_confidence: float
    outcome: str  # MATCHED | UNKNOWN | AMBIGUOUS
    student_id: int | None = None
    roll_number: str | None = None
    full_name: str | None = None
    similarity_score: float | None = None
    second_best_score: float | None = None
    reason: str = ""


@dataclass
class RecognitionTestResult:
    """Full result for an uploaded manual recognition test image."""

    success: bool
    error: str | None = None
    face_count: int = 0
    eligible_student_count: int = 0
    faces: list[FaceMatchResult] = field(default_factory=list)
    annotated_image_data_uri: str | None = None


class RecognitionService:
    """Compares query face embeddings against eligible enrolled student embeddings."""

    def __init__(
        self,
        yunet_model_path: str,
        sface_model_path: str,
        cosine_threshold: float = 0.42,
        ambiguity_margin: float = 0.05,
    ):
        self.detector = YuNetDetector(yunet_model_path)
        self.recognizer = SFaceRecognizer(sface_model_path)
        self.cosine_threshold = float(cosine_threshold)
        self.ambiguity_margin = float(ambiguity_margin)

    def load_eligible_students(self) -> list[tuple[Student, list[np.ndarray]]]:
        """Load active, consented students with valid 128-D embeddings (ENROLLED or PARTIAL)."""
        students = (
            Student.query.filter(
                Student.is_active.is_(True),
                Student.consent_given.is_(True),
            )
            .order_by(Student.roll_number.asc())
            .all()
        )

        eligible: list[tuple[Student, list[np.ndarray]]] = []
        for student in students:
            valid_vecs: list[np.ndarray] = []
            for emb in student.embeddings:
                if not emb.is_active or not emb.embedding_vector:
                    continue
                if len(emb.embedding_vector) != EMBEDDING_DIM * 4:
                    continue
                raw_vec = np.frombuffer(emb.embedding_vector, dtype=np.float32)
                norm_vec = normalize_embedding(raw_vec)
                if norm_vec is not None:
                    valid_vecs.append(norm_vec)
            if valid_vecs:
                eligible.append((student, valid_vecs))
        return eligible

    def match_embedding(
        self,
        query_embedding: np.ndarray,
        eligible_students: list[tuple[Student, list[np.ndarray]]],
    ) -> tuple[str, dict]:
        """Match a normalized query embedding against eligible students.

        Aggregates multiple embeddings per student using max cosine similarity so
        one student with multiple poses is treated as a single candidate.
        """
        norm_query = normalize_embedding(query_embedding)
        if norm_query is None:
            return "UNKNOWN", {"reason": "Invalid or malformed query embedding."}

        if not eligible_students:
            return "UNKNOWN", {"reason": "No eligible consented students with embeddings."}

        student_scores: list[tuple[float, Student]] = []
        for student, vecs in eligible_students:
            sims = [
                s for s in (cosine_similarity(norm_query, v) for v in vecs) if s is not None
            ]
            if sims:
                student_scores.append((max(sims), student))

        if not student_scores:
            return "UNKNOWN", {"reason": "No valid student embeddings available."}

        student_scores.sort(key=lambda item: item[0], reverse=True)
        best_score, best_student = student_scores[0]
        second_score = student_scores[1][0] if len(student_scores) > 1 else None

        if best_score < self.cosine_threshold:
            return "UNKNOWN", {
                "similarity_score": best_score,
                "second_best_score": second_score,
                "reason": f"Best similarity ({best_score:.3f}) is below threshold ({self.cosine_threshold:.2f}).",
            }

        if second_score is not None and (best_score - second_score) < self.ambiguity_margin:
            return "AMBIGUOUS", {
                "similarity_score": best_score,
                "second_best_score": second_score,
                "reason": (
                    f"Top two candidates are too close ({best_score:.3f} vs {second_score:.3f}; "
                    f"margin < {self.ambiguity_margin:.2f})."
                ),
            }

        return "MATCHED", {
            "student_id": best_student.id,
            "roll_number": best_student.roll_number,
            "full_name": best_student.full_name,
            "similarity_score": best_score,
            "second_best_score": second_score,
            "reason": "Matched above similarity threshold and ambiguity margin.",
        }

    @staticmethod
    def _render_annotated_data_uri(
        bgr_image: np.ndarray, results: list[FaceMatchResult]
    ) -> str | None:
        """Render bounding boxes and outcomes to an in-memory JPEG data URI."""
        h, w = bgr_image.shape[:2]
        scale = min(1.0, 900.0 / float(max(w, h)))
        vis = (
            cv2.resize(
                bgr_image,
                (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                interpolation=cv2.INTER_AREA,
            )
            if scale < 1.0
            else bgr_image.copy()
        )

        colors = {
            "MATCHED": (22, 163, 74),    # green
            "UNKNOWN": (220, 38, 38),    # red
            "AMBIGUOUS": (217, 119, 6),  # amber
        }

        for r in results:
            x, y, fw, fh = [int(round(v * scale)) for v in r.bbox]
            color = colors.get(r.outcome, (100, 116, 139))
            cv2.rectangle(vis, (x, y), (x + fw, y + fh), color, 2)
            if r.outcome == "MATCHED":
                label = f"{r.roll_number} ({r.similarity_score:.2f})"
            elif r.outcome == "AMBIGUOUS":
                label = "AMBIGUOUS"
            else:
                label = "UNKNOWN"
            cv2.putText(
                vis,
                label,
                (max(4, x), max(20, y - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2,
            )

        ok, buf = cv2.imencode(".jpg", vis, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not ok:
            return None
        b64 = base64.b64encode(buf.tobytes()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"

    def recognize_image(
        self, image_path: Path, log_events: bool = True
    ) -> RecognitionTestResult:
        """Detect faces in an image, match against eligible students, and optionally log."""
        bgr_image, load_err = YuNetDetector.load_bgr_image(image_path)
        if bgr_image is None:
            return RecognitionTestResult(
                success=False, error=load_err or "Invalid or corrupted image file."
            )

        detected: list[DetectedFace] = self.detector.detect_faces(bgr_image)
        eligible = self.load_eligible_students()

        if not detected:
            if log_events:
                db.session.add(
                    RecognitionLog(
                        session_id=None,
                        student_id=None,
                        event_type="TEST_NO_FACE",
                        confidence_score=None,
                        message="Manual recognition test: no face detected.",
                    )
                )
                db.session.commit()
            return RecognitionTestResult(
                success=True,
                face_count=0,
                eligible_student_count=len(eligible),
                faces=[],
                annotated_image_data_uri=self._render_annotated_data_uri(bgr_image, []),
            )

        face_results: list[FaceMatchResult] = []
        for idx, det in enumerate(detected, start=1):
            emb = self.recognizer.extract_embedding(bgr_image, det.face_row)
            if emb is None:
                res = FaceMatchResult(
                    face_index=idx,
                    bbox=det.bbox,
                    detection_confidence=det.confidence,
                    outcome="UNKNOWN",
                    reason="Failed to extract a valid 128-D face embedding.",
                )
            else:
                outcome, info = self.match_embedding(emb, eligible)
                res = FaceMatchResult(
                    face_index=idx,
                    bbox=det.bbox,
                    detection_confidence=det.confidence,
                    outcome=outcome,
                    student_id=info.get("student_id"),
                    roll_number=info.get("roll_number"),
                    full_name=info.get("full_name"),
                    similarity_score=info.get("similarity_score"),
                    second_best_score=info.get("second_best_score"),
                    reason=info.get("reason", ""),
                )
            face_results.append(res)

            if log_events:
                db.session.add(
                    RecognitionLog(
                        session_id=None,
                        student_id=res.student_id if res.outcome == "MATCHED" else None,
                        event_type=f"TEST_{res.outcome}",
                        confidence_score=res.similarity_score,
                        message=res.reason[:255],
                    )
                )

        if log_events:
            db.session.commit()

        return RecognitionTestResult(
            success=True,
            face_count=len(face_results),
            eligible_student_count=len(eligible),
            faces=face_results,
            annotated_image_data_uri=self._render_annotated_data_uri(
                bgr_image, face_results
            ),
        )
