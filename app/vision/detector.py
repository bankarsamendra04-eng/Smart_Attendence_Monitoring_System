"""YuNet face detection engine wrapper with content-based decoding and EXIF support."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


@dataclass
class DetectedFace:
    """Single detected face in original image coordinates."""

    bbox: tuple[int, int, int, int]  # (x, y, w, h)
    confidence: float
    face_row: np.ndarray  # 15-element YuNet row in original coordinates


class YuNetDetector:
    """Wrapper around OpenCV YuNet (FaceDetectorYN)."""

    SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}
    MAX_DETECTION_DIM = 800

    def __init__(
        self,
        model_path: str,
        score_threshold: float = 0.7,
        nms_threshold: float = 0.3,
        top_k: int = 5000,
    ):
        self.model_path = model_path
        self.score_threshold = score_threshold
        self.nms_threshold = nms_threshold
        self.top_k = top_k
        self._detector = None

    def _get_detector(self):
        if self._detector is None:
            if not Path(self.model_path).is_file():
                raise FileNotFoundError(f"YuNet model not found: {self.model_path}")
            self._detector = cv2.FaceDetectorYN.create(
                self.model_path,
                "",
                (320, 320),
                self.score_threshold,
                self.nms_threshold,
                self.top_k,
            )
            if self._detector is None:
                raise RuntimeError("Failed to initialize OpenCV YuNet FaceDetectorYN.")
        return self._detector

    @classmethod
    def load_bgr_image(cls, image_path: Path) -> tuple[np.ndarray | None, str | None]:
        """Decode JPEG/PNG/WebP by file signature, apply EXIF orientation, return BGR uint8."""
        try:
            with Image.open(image_path) as pil_img:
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

    def detect_faces(self, bgr_image: np.ndarray) -> list[DetectedFace]:
        """Detect all faces in a BGR uint8 image, scaling high-res images safely."""
        if bgr_image is None or bgr_image.ndim != 3 or bgr_image.shape[2] != 3:
            raise ValueError("Input must be a valid 3-channel BGR image.")

        h, w = bgr_image.shape[:2]
        if h < 20 or w < 20:
            return []

        detector = self._get_detector()

        scale = min(1.0, float(self.MAX_DETECTION_DIM) / float(max(w, h)))
        if scale < 1.0:
            det_w = max(1, int(round(w * scale)))
            det_h = max(1, int(round(h * scale)))
            det_img = cv2.resize(bgr_image, (det_w, det_h), interpolation=cv2.INTER_AREA)
        else:
            det_w, det_h = w, h
            det_img = bgr_image

        detector.setInputSize((det_w, det_h))
        _, faces = detector.detect(det_img)

        if faces is None or len(faces) == 0:
            return []

        results: list[DetectedFace] = []
        for row in faces:
            face_orig = row.copy().astype(np.float32)
            if scale < 1.0:
                face_orig[:14] = face_orig[:14] / scale
            x, y, fw, fh = [int(round(v)) for v in face_orig[:4]]
            score = float(face_orig[-1])
            results.append(
                DetectedFace(bbox=(x, y, fw, fh), confidence=score, face_row=face_orig)
            )
        return results
