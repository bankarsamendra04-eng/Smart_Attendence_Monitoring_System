# Stage 6 YuNet Face Detection Diagnostic Report

**Date:** 2026-12-26  
**Models Tested:**
- `models/face_detection_yunet_2023mar.onnx`
- `models/face_recognition_sface_2021dec.onnx`

---

## 1. File Inspection Results

| File | File Signature (Magic Bytes) | Actual Format | `cv2.imread()` | PIL Size | EXIF Orientation |
|---|---|---|---|---|---|
| `dataset/raw/24310930326/vinay_01.webp.jpeg` | `FF D8 FF E0` (JFIF) | JPEG | `(4160, 3120, 3) uint8` | `3120 x 4160` | `None` |
| `dataset/raw/24310930326/vinay_02.webp.jpeg` | `FF D8 FF E0` (JFXX) | JPEG | `(4080, 3072, 3) uint8` | `3072 x 4080` | `None` |
| `dataset/incoming/pranay_01.webp.jpeg` | `FF D8 FF E0` (JFXX) | JPEG | `(4080, 3072, 3) uint8` | `3072 x 4080` | `None` |
| `dataset/incoming/pranay_02.webp.jpeg` | `FF D8 FF E0` (JFXX) | JPEG | `(4080, 3072, 3) uint8` | `3072 x 4080` | `None` |

- None of the files are corrupted; all 4 decode cleanly in both OpenCV and Pillow.
- Filenames contain a double extension (`.webp.jpeg`) because the source images are JPEG-encoded.

---

## 2. YuNet Detection Comparison (Before vs After Aspect-Ratio Resize)

`cv2.FaceDetectorYN.create("models/face_detection_yunet_2023mar.onnx", "", (320, 320), 0.7, 0.3, 5000)`

| File | YuNet @ Original Resolution | YuNet @ Aspect-Ratio Resized (`max_dim=800`) | Confidence |
|---|---|---|---|
| `vinay_01.webp.jpeg` | `0 faces` (`3120x4160`) | **1 face** (`600x800`) | `0.9470` |
| `vinay_02.webp.jpeg` | `0 faces` (`3072x4080`) | **1 face** (`602x800`) | `0.9377` |
| `pranay_01.webp.jpeg` | `0 faces` (`3072x4080`) | **1 face** (`602x800`) | `0.9486` |
| `pranay_02.webp.jpeg` | `0 faces` (`3072x4080`) | **1 face** (`602x800`) | `0.9303` |

---

## 3. Exact Root Cause

YuNet (`face_detection_yunet_2023mar.onnx`) uses multi-scale feature strides (`8, 16, 32`) designed for standard video/web resolutions (`~320px–800px`). When fed raw 12-megapixel smartphone photographs (`3120×4160` and `3072×4080`) without downscaling, the face bounding box exceeds YuNet's maximum anchor receptive field, causing `detector.detect()` to return `0` faces.

Aspect-ratio-preserving downscaling to `max(width, height) <= 800` before `detector.detect()` resolves the issue immediately (confidence `0.93–0.95` on all 4 photos), and scaling the detected coordinates back to the original image allows SFace `alignCrop()` to extract a sharp `112×112` crop.
