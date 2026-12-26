# Read-Only SQLite Database Verification Report — Stage 6

**Database Inspected:** `E:\banka\FaceAttendance_System\instance\attendance.db`  
**Access Mode:** Strict Read-Only (`sqlite3` URI `mode=ro`)  
**Verification Date:** 2026-12-26  
**Note:** All results below reflect the actual production/demo database (`instance/attendance.db`), distinct from earlier temporary QA databases (`stage6_qa.db`, `stage6_fix_qa.db`).

---

## 1. Existing Tables & Schema Summary

All **10** expected tables exist in `instance/attendance.db`:

| Table | Category | Row Count | Key Columns |
|---|---|---|---|
| `students` | Student Information | 2 | `id` (PK), `roll_number`, `full_name`, `email`, `phone`, `class_id` (FK), `enrollment_date`, `is_active`, `consent_given`, `consent_timestamp`, `created_at` |
| `face_embeddings` | Face Embeddings | 4 | `id` (PK), `student_id` (FK), `embedding_vector` (BLOB), `embedding_dim`, `model_name`, `source_image_ref`, `image_hash`, `quality_score`, `is_active`, `created_at` |
| `dataset_enrollments` | Dataset Enrollment Metadata | 2 | `id` (PK), `student_id` (FK), `model_version`, `found_count`, `accepted_count`, `rejected_count`, `enrollment_status`, `consent_confirmed`, `consent_timestamp`, `raw_cleaned`, `processing_notes`, `enrolled_at`, `updated_at` |
| `classes` | Classes | 1 | `id` (PK), `class_code`, `class_name`, `department`, `semester`, `is_active`, `created_at` |
| `subjects` | Subjects | 1 | `id` (PK), `subject_code`, `subject_name`, `department`, `is_active`, `created_at` |
| `class_subjects` | Class-Subject Assignment | 1 | `id` (PK), `class_id` (FK), `subject_id` (FK), `created_at` |
| `admins` | Administration | 1 | `id` (PK), `username`, `full_name`, `email`, `password_hash`, `is_active`, `created_at` |
| `class_sessions` | Attendance Sessions (Stage 7+) | 0 | `id` (PK), `class_id`, `subject_id`, `admin_id`, `session_date`, `start_time`, `end_time`, `late_threshold_minutes`, `status`, `created_at` |
| `attendance_records` | Attendance Records (Stage 7+) | 0 | `id` (PK), `session_id`, `student_id`, `status`, `marked_by`, `confidence_score`, `marked_at`, `updated_at`, `updated_by_admin_id`, `remarks` |
| `recognition_logs` | Recognition Audit Logs (Stage 7+) | 0 | `id` (PK), `session_id`, `student_id`, `event_type`, `confidence_score`, `message`, `detected_at` |

---

## 2. Student Records Verification

- **Total Registered Students:** `2`
- **Missing Records:** None (both expected students are registered).

| ID | Enrollment No. | Full Name | Class | Department | Active | Consent Given | Consent Timestamp (UTC) |
|---|---|---|---|---|---|---|---|
| 1 | `24310930326` | Vinay Premlal Bankar | `IT0092` | Information Technology | Yes (`1`) | Yes (`1`) | `2026-12-26 11:55:52` |
| 2 | `25310930199` | Pranay Nandlal Nakade | `IT0092` | Information Technology | Yes (`1`) | Yes (`1`) | `2026-12-26 12:39:42` |

---

## 3. Face Embeddings Verification

- **Total `face_embeddings` Rows:** `4`
- **Orphan Embeddings (no matching student):** `0` (all 4 rows reference valid `students.id` records)

| Enrollment No. | Full Name | Stored Embeddings | Embedding Dimension |
|---|---|---|---|
| `24310930326` | Vinay Premlal Bankar | `2` | `128` |
| `25310930199` | Pranay Nandlal Nakade | `2` | `128` |

*(Raw embedding vectors are omitted for privacy.)*

---

## 4. Duplicate & Referential Integrity Checks

| Check | Result |
|---|---|
| Duplicate `students.roll_number` | **PASS** (`0` duplicates) |
| Duplicate `(student_id, image_hash)` in `face_embeddings` | **PASS** (`0` duplicates) |
| Embeddings linked to nonexistent students | **PASS** (`0` orphan rows) |

---

## 5. Dataset Enrollment Metadata (`dataset_enrollments`)

| Enrollment No. | Full Name | Status | Consent Confirmed | Found / Accepted / Rejected | Raw Cleaned | Enrolled At (UTC) |
|---|---|---|---|---|---|---|
| `24310930326` | Vinay Premlal Bankar | `PARTIAL` | Yes (`1`) | `2` / `2` / `0` | Yes (`1`) | `2026-12-26 12:43:25` |
| `25310930199` | Pranay Nandlal Nakade | `PARTIAL` | Yes (`1`) | `2` / `2` / `0` | Yes (`1`) | `2026-12-26 12:40:21` |

*Note: `PARTIAL` reflects the approved 2-image initial test dataset (`< 3` images); this is expected for Stage 6 initial enrollment.*

---

## 6. Overall Verification Result

**PASS** — `E:\banka\FaceAttendance_System\instance\attendance.db` is structurally intact, contains both verified students (`24310930326` and `25310930199`) with recorded consent, `2` valid 128-D SFace embeddings each (`4` total), `0` duplicates, `0` orphan embeddings, and raw temporary copies cleaned (`raw_cleaned = 1`).
