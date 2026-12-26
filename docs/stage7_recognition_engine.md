# Stage 7 — Face Detection and Recognition Engine

## 1. Recognition Pipeline Overview

1. **Image Decoding & Orientation (`YuNetDetector.load_bgr_image`)**: Validates file content (`JPEG`, `PNG`, `WEBP`), applies EXIF orientation via `ImageOps.exif_transpose()`, and converts to contiguous `uint8` BGR.
2. **Face Detection (`YuNetDetector.detect_faces`)**: Uses `models/face_detection_yunet_2023mar.onnx`. High-resolution images (`max(w, h) > 800`) are aspect-ratio downscaled before `detector.detect()`, and bounding boxes + 5 facial landmarks are mapped back to original coordinates.
3. **Face Alignment & Embedding (`SFaceRecognizer.extract_embedding`)**: Uses `models/face_recognition_sface_2021dec.onnx` (`alignCrop` + `feature`), validates shape `(1, 128)` and finite values, and applies L2 normalization.
4. **Identity Matching (`RecognitionService.match_embedding`)**: Compares the normalized query vector against eligible enrolled student embeddings using cosine similarity.

## 2. Thresholds, Aggregation & Ambiguity Handling

- **Cosine Similarity Threshold (`RECOGNITION_COSINE_THRESHOLD`, default `0.42`)**: Configurable in `.env` / `app/config.py`. Any candidate below `0.42` is classified as `UNKNOWN`.
- **Multiple Embeddings per Student**: Each student may have multiple embeddings (poses). Similarity is aggregated using `max(cosine_similarity)` across that student's valid embeddings so multiple embeddings of one student count as **one** student candidate without inflating confidence.
- **Ambiguity Margin (`RECOGNITION_AMBIGUITY_MARGIN`, default `0.05`)**: When two or more distinct eligible students exist and `(best_score - second_best_score) < 0.05`, the face is classified as `AMBIGUOUS` rather than forcing a match. If only one eligible student exists, no second-candidate margin check applies.
- **Calibration Note**: Both `0.42` and `0.05` are conservative initial defaults and require empirical calibration using consented test participants.

## 3. Consent & Eligibility Rules

A student's embeddings are loaded for recognition **only if**:
- `Student.is_active == True`
- `Student.consent_given == True`
- At least one active, valid 128-D `FaceEmbedding` exists (supports both `ENROLLED` and `PARTIAL` dataset statuses for controlled technical testing).

Withdrawing consent or deactivating a student immediately excludes them from recognition.

## 4. Recognition Testing Interface & Logging

- **Route**: `/recognition/test` (`@login_required`, administrator-only).
- **Privacy**: Uploaded test images are processed via a temporary file deleted immediately after inference; annotated previews are rendered in memory as base64 JPEG data URIs; raw embedding vectors are never exposed.
- **Logging**: Events are recorded in `recognition_logs` (`session_id=NULL` for manual tests) with `event_type` (`TEST_MATCHED`, `TEST_UNKNOWN`, `TEST_AMBIGUOUS`, `TEST_NO_FACE`), optional `student_id` (only when `MATCHED`), `confidence_score`, and `message`. No attendance records are created.

## 5. Known Limitations

- **Small Sample Size**: Two enrolled students are insufficient to establish general real-world recognition accuracy.
- **No Liveness / Anti-Spoofing**: YuNet and SFace alone do not provide liveness detection or anti-spoofing against printed photographs or screen replays.
- **CPU-Only Single-Image Testing**: Live classroom webcam streaming and attendance marking are deferred to Stages 8–9.
