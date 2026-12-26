# Stage 4 Database & Relationship Documentation

This document records the Stage 4 schema additions applied without resetting existing data:

1. **`classes` (`ClassRoom`)**
   - Added `is_active` (`BOOLEAN`, default `1`) to support soft deactivation of classes.
   - Enforced uniqueness on both `class_code` and `class_name`.
   - Protected against unsafe deletion when `students`, `class_subjects`, or `class_sessions` reference the class (`ON DELETE RESTRICT`).

2. **`subjects` (`Subject`)**
   - Added `is_active` (`BOOLEAN`, default `1`) to support subject activation/deactivation.
   - Enforced uniqueness on `subject_code`.
   - Protected against unsafe deletion when `class_subjects` or `class_sessions` reference the subject (`ON DELETE RESTRICT`).

3. **`class_subjects` (`ClassSubject`)**
   - Association table linking `classes.id` and `subjects.id`.
   - Enforces `UNIQUE(class_id, subject_id)` (`uq_class_subject`) to prevent duplicate subject assignments to the same class.

4. **`students` (`Student`)**
   - Added `enrollment_date` (`DATE`, default `CURRENT_DATE`) for student registration date tracking.
   - `email` is optional (`NULL` when omitted) and unique when provided.
   - Safe deletion: students with `attendance_records` or `face_embeddings` cannot be accidentally hard-deleted when academic records depend on them (admin is guided to deactivate instead).
