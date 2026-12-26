"""SFace embedding generation, validation, normalization, and cosine similarity."""

from pathlib import Path

import cv2
import numpy as np

EMBEDDING_DIM = 128


def normalize_embedding(vector: np.ndarray) -> np.ndarray | None:
    """Validate and L2-normalize a 128-D float32 embedding vector.

    Returns None if the vector has wrong shape, NaN/Inf values, or zero norm.
    """
    if vector is None:
        return None
    arr = np.asarray(vector, dtype=np.float32).reshape(-1)
    if arr.shape != (EMBEDDING_DIM,):
        return None
    if not np.isfinite(arr).all():
        return None
    norm = float(np.linalg.norm(arr))
    if norm <= 1e-8:
        return None
    return (arr / norm).astype(np.float32)


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float | None:
    """Compute cosine similarity in [-1.0, 1.0] between two valid 128-D vectors."""
    norm_a = normalize_embedding(vec_a)
    norm_b = normalize_embedding(vec_b)
    if norm_a is None or norm_b is None:
        return None
    score = float(np.dot(norm_a, norm_b))
    return max(-1.0, min(1.0, score))


class SFaceRecognizer:
    """Wrapper around OpenCV SFace (FaceRecognizerSF)."""

    def __init__(self, model_path: str):
        self.model_path = model_path
        self._recognizer = None

    def _get_recognizer(self):
        if self._recognizer is None:
            if not Path(self.model_path).is_file():
                raise FileNotFoundError(f"SFace model not found: {self.model_path}")
            self._recognizer = cv2.FaceRecognizerSF.create(self.model_path, "")
            if self._recognizer is None:
                raise RuntimeError("Failed to initialize OpenCV SFace FaceRecognizerSF.")
        return self._recognizer

    def extract_embedding(
        self, bgr_image: np.ndarray, face_row: np.ndarray
    ) -> np.ndarray | None:
        """Align a detected face and return its L2-normalized 128-D float32 embedding."""
        recognizer = self._get_recognizer()
        aligned = recognizer.alignCrop(bgr_image, face_row)
        if aligned is None or aligned.size == 0:
            return None
        feature = recognizer.feature(aligned)
        if feature is None:
            return None
        return normalize_embedding(feature)
