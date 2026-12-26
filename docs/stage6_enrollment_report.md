# Stage 6 Implementation Report — Dataset & Biometric Enrollment

## 1. Dataset Folder Structure & Mapping
- **Incoming Staging (`dataset/incoming/`)**: Stores manually supplied source photographs (`pranay_01.webp`, `pranay_02.webp`, `vinay_01.webp`, `vinay_02.webp`). Originals in `dataset/incoming/` are **never** deleted or overwritten automatically.
- **Per-Student Raw Processing (`dataset/raw/<enrollment_number>/`)**:
  - `dataset/raw/25310930199/` (`image_01.webp`, `image_02.webp`) — Pranay Nandlal Nakade
  - `dataset/raw/24310930326/` (`image_01.webp`, `image_02.webp`) — Vinay Premlal Bankar
- **Adding More Photographs Later**: Place additional `.webp`/`.jpg`/`.png` photos into `dataset/raw/<enrollment_number>/` or upload them via **Enrollment → Manage → Upload Photographs to Raw Folder**, then click **Process Enrollment** (or **Re-enroll**).

## 2. Image Validation (OpenCV YuNet)
Every photograph in `dataset/raw/<enrollment_number>/` is validated by `EnrollmentService.validate_and_extract()` using `models/face_detection_yunet_2023mar.onnx`:
1. File readability check (`cv2.imread` with `Pillow` fallback for `.webp`).
2. Exposure check (mean grayscale brightness between `35.0` and `235.0`).
3. Face count check: **exactly 1** detectable face (`0` or `> 1` rejected).
4. Detection confidence `>= 0.85`, face bounding box `>= 80x80` px, and Laplacian blur variance `>= 30.0`.
Rejected photos are logged with their exact failure reason in `dataset_enrollments.processing_notes`.

## 3. Embedding Generation (OpenCV SFace)
Accepted photographs are aligned via `FaceRecognizerSF.alignCrop()` and encoded into 128-D `float32` vectors via `FaceRecognizerSF.feature()` using `models/face_recognition_sface_2021dec.onnx`. Each vector is verified for shape `(1, 128)` and finite values (no `NaN`/`Inf`).

## 4. Database Association & Duplicate Prevention
- `face_embeddings` stores `embedding_vector` (`BLOB`), `embedding_dim` (`128`), `model_name`, `image_hash` (SHA-256), `quality_score`, and `student_id` (`FK -> students.id ON DELETE CASCADE`).
- `UNIQUE(student_id, image_hash)` (`uq_student_embedding_hash`) prevents duplicate imports of the same photo.
- `dataset_enrollments` stores `found_count`, `accepted_count`, `rejected_count`, `enrollment_status` (`NOT_ENROLLED`, `CONSENT_REQUIRED`, `PARTIAL`, `ENROLLED`, `FAILED`, `DELETED`), `consent_confirmed`, `consent_timestamp`, `raw_cleaned`, and `processing_notes`.

## 5. Consent, Privacy & Verification in SQLite
- **Consent Gate**: Biometric processing is blocked (`CONSENT_REQUIRED`) until `student.consent_given` is recorded. Non-consenting students use manual attendance.
- **Raw Cleanup**: When `DELETE_RAW_AFTER_VERIFICATION=True`, temporary copies in `dataset/raw/<roll_number>/` are deleted automatically after embedding verification.
- **Withdrawal**: Clicking **Delete Embeddings** withdraws consent, deletes all `face_embeddings` rows, and cleans raw copies.
- **SQLite Verification Command**:
  ```powershell
  python -c "import sqlite3; c=sqlite3.connect('instance/attendance.db'); print(c.execute('SELECT s.roll_number, s.full_name, s.consent_given, e.enrollment_status, e.accepted_count FROM students s LEFT JOIN dataset_enrollments e ON s.id=e.student_id').fetchall())"
  ```
