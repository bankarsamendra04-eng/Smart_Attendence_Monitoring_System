"""Thread-safe in-process cache for OpenCV YuNet and SFace ONNX model instances."""

from pathlib import Path
import threading

import cv2

_lock = threading.Lock()
_yunet_cache: dict[tuple[str, float, float, int], object] = {}
_sface_cache: dict[str, object] = {}


def get_yunet_detector(
    model_path: str,
    score_threshold: float = 0.7,
    nms_threshold: float = 0.3,
    top_k: int = 5000,
):
    """Return a cached cv2.FaceDetectorYN instance for the given model path and parameters."""
    key = (str(model_path), float(score_threshold), float(nms_threshold), int(top_k))
    with _lock:
        detector = _yunet_cache.get(key)
        if detector is None:
            if not Path(model_path).is_file():
                raise FileNotFoundError(f"YuNet model not found: {model_path}")
            detector = cv2.FaceDetectorYN.create(
                str(model_path),
                "",
                (320, 320),
                score_threshold,
                nms_threshold,
                top_k,
            )
            if detector is None:
                raise RuntimeError("Failed to initialize OpenCV YuNet FaceDetectorYN.")
            _yunet_cache[key] = detector
        return detector


def get_sface_recognizer(model_path: str):
    """Return a cached cv2.FaceRecognizerSF instance for the given model path."""
    key = str(model_path)
    with _lock:
        recognizer = _sface_cache.get(key)
        if recognizer is None:
            if not Path(model_path).is_file():
                raise FileNotFoundError(f"SFace model not found: {model_path}")
            recognizer = cv2.FaceRecognizerSF.create(str(model_path), "")
            if recognizer is None:
                raise RuntimeError("Failed to initialize OpenCV SFace FaceRecognizerSF.")
            _sface_cache[key] = recognizer
        return recognizer
