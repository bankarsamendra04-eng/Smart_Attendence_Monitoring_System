"""Face validation, SFace embedding extraction, consent, and enrollment service."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.extensions import db
from app.models.embedding import DatasetEnrollment, FaceEmbedding
from app.models.student import Student
from app.services.dataset_service import DatasetService


@dataclass
class ImageValidationResult:
    """Result of validating a single enrollment photograph."""

    filename: str
    accepted: bool
    reason: str
    quality_score: float | None = None
    embedding: np.ndarray | None = None
    image_hash: str | None = None


@dataclass
class EnrollmentProcessResult:
    """Summary of processing a student's dataset folder."""

    roll_number: str
    status: str
    found_count: int = 0
    accepted_count: int = 0
    rejected_count: int = 0
    skipped_duplicates: int = 0
    raw_cleaned: bool = False
    details: list[ImageValidationResult] = field(default_factory=list)
    message: str = ""


class EnrollmentService:
    """Validates photographs via YuNet, extracts SFace embeddings, and enforces consent."""

    MIN_FACE_SIZE = 80
    MIN_DETECTION_SCORE = 0.85
    MIN_BLUR_VARIANCE = 30.0
    MIN_BRIGHTNESS = 35.0
    MAX_BRIGHTNESS = 235.0
    MAX_DETECTION_DIM = 800
    YUNET_SCORE_THRESHOLD = 0.7
    YUNET_NMS_THRESHOLD = 0.3
    SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}
    MODEL_VERSION = "face_recognition_sface_2021dec"

    def __init__(
        self,
        yunet_model_path: str,
        sface_model_path: str,
        dataset_service: DatasetService,
        delete_raw_after_verification: bool = True,
    ):
        self.yunet_model_path = yunet_model_path
        self.sface_model_path = sface_model_path
        self.dataset_service = dataset_service
        self.delete_raw_after_verification = delete_raw_after_verification
        self._detector = None
        self._recognizer = None

    def _get_models(self):
        if self._detector is None:
            if not Path(self.yunet_model_path).is_file():
                raise FileNotFoundError(f"YuNet model not found: {self.yunet_model_path}")
            self._detector = cv2.FaceDetectorYN.create(
                self.yunet_model_path,
                "",
                (320, 320),
                self.YUNET_SCORE_THRESHOLD,
                self.YUNET_NMS_THRESHOLD,
                5000,
            )
            if self._detector is None:
                raise RuntimeError("Failed to initialize OpenCV YuNet FaceDetectorYN.")

        if self._recognizer is None:
            if not Path(self.sface_model_path).is_file():
                raise FileNotFoundError(f"SFace model not found: {self.sface_model_path}")
            self._recognizer = cv2.FaceRecognizerSF.create(self.sface_model_path, "")
            if self._recognizer is None:
                raise RuntimeError("Failed to initialize OpenCV SFace FaceRecognizerSF.")

        return self._detector, self._recognizer

    @staticmethod
    def _compute_sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    @classmethod
    def _load_bgr_image(cls, path: Path) -> tuple[np.ndarray | None, str | None]:
        """Decode JPEG/PNG/WebP by content, apply EXIF orientation, and return BGR uint8."""
        try:
            with Image.open(path) as pil_img:
                fmt = (pil_img.format or "").upper()
                if fmt not in cls.SUPPORTED_FORMATS:
                    return None, f"Unsupported image format '{fmt or 'UNKNOWN'}'."
                pil_img = ImageOps.exif_transpose(pil_img)
                rgb = pil_img.convert("RGB")
                bgr = cv2.cvtColor(np.ascontiguousarray(np.array(rgb)), cv2.COLOR_RGB2BGR)
                if bgr is None or bgr.ndim != 3 or bgr.shape[2] != 3 or bgr.size == 0:
                    return None, "Decoded image has invalid dimensions or channels."
                return np.ascontiguousarray(bgr, dtype=np.uint8), None
        except (UnidentifiedImageError, OSError, ValueError):
            return None, "Corrupted or unreadable image file."

    def validate_and_extract(self, image_path: Path) -> ImageValidationResult:
        """Validate a single photo with YuNet and extract its 128-D SFace embedding."""
        filename = image_path.name
        img, load_err = self._load_bgr_image(image_path)
        if img is None:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason=load_err or "Corrupted or unreadable image file.",
            )

        h, w = img.shape[:2]
        if h < self.MIN_FACE_SIZE or w < self.MIN_FACE_SIZE:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason=f"Image dimensions too small ({w}x{h}).",
            )

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        mean_brightness = float(np.mean(gray))
        if mean_brightness < self.MIN_BRIGHTNESS:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason=f"Image too dark (brightness {mean_brightness:.1f} < {self.MIN_BRIGHTNESS}).",
            )
        if mean_brightness > self.MAX_BRIGHTNESS:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason=f"Image overexposed (brightness {mean_brightness:.1f} > {self.MAX_BRIGHTNESS}).",
            )

        detector, recognizer = self._get_models()

        # Aspect-ratio-preserving downscale for high-resolution photos so faces fit YuNet anchors
        scale = min(1.0, float(self.MAX_DETECTION_DIM) / float(max(w, h)))
        if scale < 1.0:
            det_w = max(1, int(round(w * scale)))
            det_h = max(1, int(round(h * scale)))
            det_img = cv2.resize(img, (det_w, det_h), interpolation=cv2.INTER_AREA)
        else:
            det_w, det_h = w, h
            det_img = img

        detector.setInputSize((det_w, det_h))
        _, faces = detector.detect(det_img)

        if faces is None or len(faces) == 0:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason="No detectable face found.",
            )

        if len(faces) > 1:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason=f"Multiple faces detected ({len(faces)}); exactly one face is required.",
            )

        face_det = faces[0].copy()
        score = float(face_det[-1])
        if score < self.MIN_DETECTION_SCORE:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason=f"Low face detection confidence ({score:.2f} < {self.MIN_DETECTION_SCORE}).",
                quality_score=score,
            )

        # Map bounding box and 5 landmarks back to original image coordinates
        face_orig = face_det.copy()
        if scale < 1.0:
            face_orig[:14] = face_orig[:14] / scale

        x, y, fw, fh = [int(v) for v in face_orig[:4]]
        if fw < self.MIN_FACE_SIZE or fh < self.MIN_FACE_SIZE:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason=f"Face too small ({fw}x{fh} px; minimum {self.MIN_FACE_SIZE}x{self.MIN_FACE_SIZE}).",
                quality_score=score,
            )

        x1, y1 = max(0, x), max(0, y)
        x2, y2 = min(w, x + fw), min(h, y + fh)
        face_roi = gray[y1:y2, x1:x2]
        if face_roi.size == 0:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason="Face region out of bounds.",
                quality_score=score,
            )

        # Normalize face ROI to 224x224 so blur variance is comparable across resolutions
        norm_roi = cv2.resize(face_roi, (224, 224), interpolation=cv2.INTER_AREA)
        blur_var = float(cv2.Laplacian(norm_roi, cv2.CV_64F).var())
        if blur_var < self.MIN_BLUR_VARIANCE:
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason=f"Image too blurry (Laplacian variance {blur_var:.1f} < {self.MIN_BLUR_VARIANCE}).",
                quality_score=score,
            )

        aligned = recognizer.alignCrop(img, face_orig)
        feature = recognizer.feature(aligned)
        if feature is None or feature.shape != (1, 128) or not np.isfinite(feature).all():
            return ImageValidationResult(
                filename=filename,
                accepted=False,
                reason="SFace failed to produce a valid finite 128-D embedding.",
                quality_score=score,
            )

        return ImageValidationResult(
            filename=filename,
            accepted=True,
            reason="Accepted",
            quality_score=score,
            embedding=feature.astype(np.float32),
            image_hash=self._compute_sha256(image_path),
        )

    def record_consent(self, student: Student) -> None:
        """Record informed biometric consent for a student."""
        now = datetime.now(timezone.utc)
        student.consent_given = True
        student.consent_timestamp = now
        meta = student.dataset_enrollment or DatasetEnrollment(student_id=student.id)
        meta.consent_confirmed = True
        meta.consent_timestamp = now
        if meta.enrollment_status == "CONSENT_REQUIRED":
            meta.enrollment_status = "NOT_ENROLLED"
        db.session.add(meta)
        db.session.commit()

    def withdraw_consent_and_delete(self, student: Student) -> int:
        """Withdraw consent, delete all stored embeddings, and clean raw copies."""
        removed_embeddings = FaceEmbedding.query.filter_by(student_id=student.id).delete()
        self.dataset_service.cleanup_raw_images(student.roll_number)
        student.consent_given = False
        student.consent_timestamp = None

        meta = student.dataset_enrollment or DatasetEnrollment(student_id=student.id)
        meta.accepted_count = 0
        meta.rejected_count = 0
        meta.found_count = 0
        meta.enrollment_status = "DELETED"
        meta.consent_confirmed = False
        meta.consent_timestamp = None
        meta.raw_cleaned = True
        meta.processing_notes = "Consent withdrawn and all biometric embeddings deleted."
        db.session.add(meta)
        db.session.commit()
        return removed_embeddings

    def process_student_enrollment(
        self, student: Student, force_reenroll: bool = False
    ) -> EnrollmentProcessResult:
        """Discover, validate, and enroll a student's raw dataset into SQLite."""
        self.dataset_service.ensure_student_raw_dir(student.roll_number)
        images = self.dataset_service.discover_student_images(student.roll_number)
        found_count = len(images)

        meta = student.dataset_enrollment or DatasetEnrollment(student_id=student.id)
        meta.found_count = found_count
        meta.model_version = self.MODEL_VERSION

        # Enforce recorded informed consent before processing biometrics
        if not student.consent_given:
            meta.enrollment_status = "CONSENT_REQUIRED"
            meta.consent_confirmed = False
            meta.processing_notes = (
                "Informed consent has not been recorded. Biometric processing paused; "
                "use manual attendance as an alternative."
            )
            db.session.add(meta)
            db.session.commit()
            return EnrollmentProcessResult(
                roll_number=student.roll_number,
                status="CONSENT_REQUIRED",
                found_count=found_count,
                message=meta.processing_notes,
            )

        if found_count == 0 and not force_reenroll:
            existing_count = FaceEmbedding.query.filter_by(
                student_id=student.id, is_active=True
            ).count()
            meta.enrollment_status = (
                "PARTIAL"
                if 0 < existing_count < 3
                else ("ENROLLED" if existing_count >= 3 else "NOT_ENROLLED")
            )
            meta.processing_notes = "No new photographs found in raw dataset folder."
            db.session.add(meta)
            db.session.commit()
            return EnrollmentProcessResult(
                roll_number=student.roll_number,
                status=meta.enrollment_status,
                found_count=0,
                message=meta.processing_notes,
            )

        details: list[ImageValidationResult] = []
        accepted_count = 0
        rejected_count = 0
        skipped_duplicates = 0
        notes: list[str] = []

        try:
            if force_reenroll:
                FaceEmbedding.query.filter_by(student_id=student.id).delete()

            for img_path in images:
                res = self.validate_and_extract(img_path)
                details.append(res)
                if not res.accepted:
                    rejected_count += 1
                    notes.append(f"{res.filename}: REJECTED - {res.reason}")
                    continue

                dup = FaceEmbedding.query.filter_by(
                    student_id=student.id, image_hash=res.image_hash
                ).first()
                if dup is not None:
                    skipped_duplicates += 1
                    notes.append(f"{res.filename}: SKIPPED - Duplicate image already enrolled.")
                    continue

                emb = FaceEmbedding(
                    student_id=student.id,
                    embedding_vector=res.embedding.tobytes(),
                    embedding_dim=128,
                    model_name=self.MODEL_VERSION,
                    source_image_ref=f"dataset/raw/{student.roll_number}/{res.filename}",
                    image_hash=res.image_hash,
                    quality_score=res.quality_score,
                    is_active=True,
                )
                db.session.add(emb)
                accepted_count += 1
                notes.append(f"{res.filename}: ACCEPTED (score={res.quality_score:.2f})")

            db.session.flush()
            total_embeddings = FaceEmbedding.query.filter_by(
                student_id=student.id, is_active=True
            ).count()

            if total_embeddings == 0:
                status = "FAILED" if found_count > 0 else "NOT_ENROLLED"
            elif total_embeddings < 3:
                status = "PARTIAL"
                notes.append(
                    f"Initial dataset limitation: only {total_embeddings} embedding(s) stored "
                    "(recommended 5-8 images for reliable classroom recognition)."
                )
            else:
                status = "ENROLLED"

            raw_cleaned = False
            if accepted_count > 0 and self.delete_raw_after_verification:
                self.dataset_service.cleanup_raw_images(student.roll_number)
                raw_cleaned = True

            meta.accepted_count = accepted_count
            meta.rejected_count = rejected_count
            meta.enrollment_status = status
            meta.consent_confirmed = True
            meta.consent_timestamp = student.consent_timestamp
            meta.raw_cleaned = raw_cleaned
            meta.enrolled_at = datetime.now(timezone.utc) if total_embeddings > 0 else None
            meta.processing_notes = "\n".join(notes)
            db.session.add(meta)
            db.session.commit()

            return EnrollmentProcessResult(
                roll_number=student.roll_number,
                status=status,
                found_count=found_count,
                accepted_count=accepted_count,
                rejected_count=rejected_count,
                skipped_duplicates=skipped_duplicates,
                raw_cleaned=raw_cleaned,
                details=details,
                message=f"Processed {found_count} photo(s): {accepted_count} accepted, {rejected_count} rejected, {skipped_duplicates} duplicate(s) skipped.",
            )
        except Exception:
            db.session.rollback()
            raise
