# Face Recognition-Based Student Attendance Monitoring System

**A Diploma Final-Year Project Report**

Submitted in partial fulfillment of the requirements for the Diploma in  
**[Department Name — e.g., Information Technology / Computer Engineering]**

**Submitted By:**
- **Student Name:** `[Full Name]`
- **Enrollment Number:** `[Enrollment Number]`

**Under the Guidance of:**
- **Project Guide / Mentor:** `[Guide / Mentor Name, Designation]`

**Institute / College:** `[Institute / College Name]`  
**Academic Year:** `[2025–2026]`

---

## Certificate

This is to certify that the project report entitled **"Face Recognition-Based Student Attendance Monitoring System"** has been carried out by **`[Student Name]`** (Enrollment No.: **`[Enrollment Number]`**) under my guidance during the academic year **`[2025–2026]`** in partial fulfillment of the Diploma in **`[Department Name]`** at **`[Institute / College Name]`**.

| | |
|---|---|
| **Project Guide:** `[Guide Name]` | **Head of Department:** `[HOD Name]` |
| Signature: \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_ | Signature: \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_ |
| Date: \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_ | Date: \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_ |

**External Examiner:** \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

---

## Declaration

I hereby declare that the project work entitled **"Face Recognition-Based Student Attendance Monitoring System"** submitted to **`[Institute / College Name]`** is an original record of work carried out by me under the supervision of **`[Guide / Mentor Name]`**. No part of this work has been submitted elsewhere for the award of any other diploma or degree.

**Student Name:** `[Student Name]`  
**Enrollment Number:** `[Enrollment Number]`  
**Date:** `[Date]`

---

## Acknowledgement

I express my sincere gratitude to **`[Guide / Mentor Name]`** for their continuous guidance, technical feedback, and encouragement throughout this project. I also thank the Head of Department, faculty members, and lab staff of **`[Department Name]`** at **`[Institute / College Name]`**, as well as the consenting test participants who assisted during technical validation.

---

## Abstract

Manual classroom attendance using paper registers or verbal roll calls is time-consuming, prone to human error, and susceptible to proxy attendance. This project presents a local, privacy-conscious **Face Recognition-Based Student Attendance Monitoring System** built with **Python 3.11**, **Flask**, **SQLite (SQLAlchemy)**, **OpenCV YuNet** (face detection), and **OpenCV SFace** (face recognition).

The system provides an authenticated administrator web dashboard for managing classes, subjects, student profiles, informed biometric consent, and dataset enrollment. During an active attendance session, a browser webcam streams selected frames to the backend where YuNet detects multiple faces, SFace generates 128-dimensional embeddings, and a lightweight tracker confirms identities using a **3-matching-hits-within-5-frames** rule against a configurable `0.42` cosine similarity threshold and `0.05` ambiguity margin. Confirmed students are automatically marked **PRESENT** (within 15 minutes of session start) or **LATE** (after 15 minutes), while **ABSENT** records are generated only upon explicit session finalization. Teachers can review and manually correct any record with a mandatory reason logged in an immutable audit trail, view finalized-session analytics with a `75%` low-attendance warning threshold, and export formatted `.xlsx` reports. Automated testing (`45 passed` in `pytest`) and end-to-end Chrome browser QA verify system reliability and security.

---

## Table of Contents

1. Introduction
2. Problem Statement
3. Objectives
4. Existing System and Its Limitations
5. Proposed System
6. Scope of the Project
7. Hardware and Software Requirements
8. Technology Stack and Justification
9. System Architecture
10. Module Descriptions
11. Database Design and Table Descriptions
12. Face Detection and Recognition Methodology
13. Student Enrollment and Consent Workflow
14. Attendance Marking and Session Finalization Workflow
15. Reports and Excel Export Functionality
16. Security and Privacy Measures
17. Testing Methodology and Actual Test Results
18. System Limitations
19. Future Enhancements
20. Conclusion
21. References

---

## 1. Introduction
Attendance monitoring is a core administrative responsibility in educational institutions. Traditional manual methods consume valuable instructional time and require tedious manual aggregation to compute monthly attendance percentages or identify students below institutional thresholds (typically 75%). Computer vision offers a non-intrusive way to assist faculty by recognizing consenting enrolled students through a standard classroom webcam and maintaining structured digital records.

## 2. Problem Statement
Manual roll-call attendance in diploma classrooms suffers from:
- Loss of 5–10 minutes per lecture for roll call.
- Risk of proxy attendance and clerical transcription errors.
- Delayed calculation of monthly attendance percentages and low-attendance warnings.
- Lack of an auditable trail when attendance records are manually corrected.

## 3. Objectives
1. Develop a secure, local web application for managing classes, subjects, students, and attendance sessions.
2. Implement informed biometric consent and automated image-quality validation prior to facial enrollment.
3. Integrate OpenCV **YuNet** multi-face detection and **SFace** 128-D embedding matching with configurable thresholds (`0.42` cosine similarity, `0.05` ambiguity margin).
4. Prevent false-positive attendance using temporary face tracking and **3-of-5** temporal confirmation.
5. Enforce strict duplicate prevention (`UNIQUE(session_id, student_id)`), 15-minute `LATE` classification, explicit session finalization for `ABSENT` marking, and auditable manual corrections.
6. Provide finalized-session analytics, `75%` low-attendance warnings, and formula-safe `.xlsx` Excel exports.

## 4. Existing System and Its Limitations
- **Paper Registers:** Slow, error-prone, difficult to search, no automated percentage calculation or backup.
- **Basic Spreadsheet Entry:** Requires manual typing after class; lacks real-time verification or audit history.
- **Legacy Biometric Scanners (Fingerprint):** Require physical contact, create queues at classroom doors, and incur hardware maintenance costs.

## 5. Proposed System
The proposed system uses a standard laptop/USB webcam accessed securely through Google Chrome and processed by a local Flask + OpenCV backend. It combines automated multi-face recognition with teacher-in-the-loop review, manual correction, and explicit session finalization, ensuring that recognition assists rather than blindly replaces faculty oversight.

## 6. Scope of the Project
- **Included:** Local administrator authentication, Class/Subject/Student CRUD, consent-gated facial enrollment, single-image recognition testing, live webcam multi-face tracking and 3-of-5 confirmation, session lifecycle (`CREATED → ACTIVE → FINALIZED`), manual corrections with audit logs, analytics dashboard with Chart.js, and 4 types of Excel exports.
- **Excluded:** Cloud hosting, paid external APIs, GPU/CUDA acceleration, and hardware liveness/anti-spoofing.

## 7. Hardware and Software Requirements
- **Hardware:** 64-bit x86 PC/Laptop, 8+ GB RAM (tested on 15.65 GB RAM), standard webcam (tested on HP Wide Vision HD Camera at 640×480), ~500 MB free disk space.
- **Software:** Windows 10/11 (64-bit), Python 3.11.9, Visual Studio Code, Google Chrome, SQLite (built-in), and packages pinned in `requirements.txt`.

## 8. Technology Stack and Justification
| Layer | Technology | Justification |
|---|---|---|
| Backend | Python 3.11.9, Flask 3.1.3 | Modular Blueprints, clean integration with OpenCV |
| ORM & DB | SQLAlchemy 2.1.10, SQLite | Zero-config local relational DB with parameterized queries |
| Computer Vision | opencv-contrib-python 5.1.0.95, NumPy 2.4.6, Pillow 13.0.0 | Native ONNX YuNet + SFace support without `dlib` build issues |
| Security | Flask-Login, Flask-WTF, Werkzeug | Password hashing, CSRF protection, session cookies |
| Reporting | Pandas 3.1.2, OpenPyXL 3.1.5, Chart.js 4.4.3 | In-memory `.xlsx` generation and responsive charts |
| Frontend | HTML5, CSS3, Bootstrap 5.3, JavaScript | Clean, responsive light-theme administration UI |
| Testing | Pytest 9.2.0 | Automated unit and integration test suite |

## 9. System Architecture
The application follows a **Modular Monolith (Layered MVC + Service + Vision Engine)** architecture:

```mermaid
flowchart TB
    Browser["Browser Client (Bootstrap 5 + JS + getUserMedia)"] <-->|"HTTP / CSRF"| Routes["Flask Blueprints"]
    Routes --> Services["Service Layer (Dataset, Enrollment, Recognition, Attendance, Report, Excel)"]
    Services --> Vision["Vision Engine (YuNetDetector, SFaceRecognizer, FaceTracker)"]
    Services <--> DB[("SQLite (instance/attendance.db)")]
```
*(Editable source: `system_architecture.mmd`)*

## 10. Module Descriptions
- **`app/routes/auth.py` & `dashboard.py`:** Administrator login/logout, open-redirect protection, and live DB-driven dashboard.
- **`app/routes/classes.py`, `subjects.py`, `students.py`:** Academic CRUD, search/filtering, and safe-deletion guards.
- **`app/routes/enrollment.py` + `DatasetService` & `EnrollmentService`:** Consent recording, photo upload, YuNet quality validation, SFace embedding extraction, raw cleanup, and withdrawal/deletion.
- **`app/routes/recognition.py` + `YuNetDetector`, `SFaceRecognizer`, `FaceTracker`, `LiveRecognitionService`:** Single-image `/recognition/test` and live `/recognition/live` tracking with 3-of-5 confirmation.
- **`app/routes/attendance.py` + `AttendanceService`:** Session lifecycle, auto-marking, duplicate prevention, manual corrections, and finalization.
- **`app/routes/reports.py` + `ReportService` & `ExcelExportService`:** Analytics, class/student/monthly reports, and `.xlsx` exports.

## 11. Database Design and Table Descriptions
The SQLite database (`instance/attendance.db`, `PRAGMA foreign_keys=ON`) contains **11** tables:
1. `admins` — Administrator accounts and hashed passwords.
2. `classes` — Class codes, names, departments, semesters, active status.
3. `subjects` — Subject codes, names, departments, active status.
4. `class_subjects` — Many-to-many assignment with `UNIQUE(class_id, subject_id)`.
5. `students` — Student profiles (`roll_number` unique, `class_id`, `consent_given`, `consent_timestamp`), separated from biometric vectors.
6. `face_embeddings` — 128-D `float32` SFace BLOBs, `image_hash` with `UNIQUE(student_id, image_hash)`, `ON DELETE CASCADE`.
7. `dataset_enrollments` — Per-student validation counts, status (`NOT_ENROLLED`, `CONSENT_REQUIRED`, `PARTIAL`, `ENROLLED`, `FAILED`, `DELETED`), and notes.
8. `class_sessions` — Session metadata, `late_threshold_minutes` (default `15`), `status` (`CREATED`, `ACTIVE`, `FINALIZED`).
9. `attendance_records` — Authoritative attendance (`PRESENT`, `LATE`, `ABSENT`, `EXCUSED`) with `UNIQUE(session_id, student_id)`.
10. `attendance_audit_logs` — Immutable trail of manual corrections (`previous_status`, `new_status`, `reason`, `admin_id`, `changed_at`).
11. `recognition_logs` — Diagnostic recognition events (`session_id` nullable for test/live logs).

*(Editable ER source: `database_er_diagram.mmd`)*

## 12. Face Detection and Recognition Methodology
1. **Image Decoding & Resizing:** Images are decoded by content (`JPEG`, `PNG`, `WEBP`), EXIF-oriented, and aspect-ratio downscaled to `max_dim <= 800 px` for YuNet detection (`face_detection_yunet_2023mar.onnx`) so high-resolution photos fit YuNet's anchor scales.
2. **Alignment & Embedding:** Coordinates map back to original resolution for SFace (`face_recognition_sface_2021dec.onnx`) `alignCrop()` and `feature()`, producing L2-normalized 128-D vectors.
3. **Identity Matching:** Max cosine similarity per eligible (active + consented) student is compared against `0.42` (`UNKNOWN` if below) and second-best margin `0.05` (`AMBIGUOUS` if closer).
4. **Tracking & Confirmation:** `FaceTracker` assigns temporary IDs (`T-1`, `T-2`, ...) and confirms an identity only after `3` `MATCHED` hits in `5` frames.

## 13. Student Enrollment and Consent Workflow
Enrollment requires recorded informed consent (`consent_given=True`). Each uploaded photo must contain **1** detectable face (`score >= 0.85`, size `>= 80x80 px`, normalized `224x224` Laplacian blur variance `>= 30.0`, brightness `35–235`). Temporary raw copies in `dataset/raw/<roll>/` are deleted after verification (`DELETE_RAW_AFTER_VERIFICATION=True`), while `dataset/incoming/` originals remain untouched. Withdrawing consent deletes all stored embeddings.

## 14. Attendance Marking and Session Finalization Workflow
1. Admin creates a session (`CREATED`) for an active class and assigned subject, then clicks **Start Session** (`ACTIVE`).
2. Newly confirmed 3-of-5 live identities trigger `AttendanceService.record_auto_attendance()`: `<= 15 min` → `PRESENT`, `> 15 min` → `LATE`.
3. `UNIQUE(session_id, student_id)` prevents duplicate records and preserves the first `marked_at` timestamp.
4. Manual corrections require a reason and append to `attendance_audit_logs`.
5. Clicking **Finalize Attendance** marks remaining unmarked active roster students `ABSENT` (`SYSTEM_FINALIZE`), sets status `FINALIZED`, and blocks further auto-marking.

## 15. Reports and Excel Export Functionality
Finalized-session analytics compute `Attendance % = (Present + Late) / Eligible Finalized Sessions * 100` and flag students below `75.0%` (`LOW` vs. `NO_HISTORY`). Four `.xlsx` exports are generated in memory via `OpenPyXL` (Session, Class, Student History, Monthly) with frozen headers, auto-filters, and formula-injection escaping (`sanitize_excel_cell()`).

## 16. Security and Privacy Measures
- `Werkzeug` password hashing, `Flask-Login` session management, `HttpOnly` + `SameSite=Lax` cookies, 60-minute session lifetime.
- `Flask-WTF` CSRF protection on all forms and `fetch` calls.
- Cross-admin session isolation (`HTTP 403` on unauthorized session view/export).
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) and `escapeHtml()` DOM XSS protection.
- `.gitignore` excludes `.env`, `instance/`, `*.db`, backups, `dataset/incoming/*`, and `dataset/raw/*`.

## 17. Testing Methodology and Actual Test Results
- **Automated Testing (`pytest -v`):** **45 passed, 0 failed** across unit, integration, security, and regression suites (using isolated in-memory/temporary SQLite databases).
- **Chrome Browser QA:** Verified end-to-end flows across Stages 3–11 on isolated QA databases (`0` console errors, `0` unexpected HTTP 4xx/5xx errors, responsive desktop/tablet/mobile layouts, and all 4 `.xlsx` downloads inspected with `OpenPyXL`).
- **Real Participant Technical Validation:** Two consenting participants (`24310930326`, `25310930199`) with 2 images each (`PARTIAL` status) were validated in `instance/attendance.db` (4 embeddings total, `0` duplicates, `0` orphans).

## 18. System Limitations
1. **No Liveness Detection / Anti-Spoofing:** YuNet and SFace cannot distinguish a live person from a printed photo or screen replay.
2. **Limited Initial Dataset:** Two enrolled participants with 2 photos each cannot establish general classroom accuracy or false-acceptance rates.
3. **Environmental Sensitivity:** Extreme backlighting, heavy occlusion, or steep head angles reduce detection confidence.
4. **Local Development Server:** `run.py` is intended for local demonstration; production deployment requires a WSGI server over HTTPS.

## 19. Future Enhancements
- Add liveness/anti-spoofing checks (blink/head-movement or depth sensing).
- Support multi-camera classroom feeds and asynchronous worker queues.
- Add automated email/SMS notifications for low-attendance warnings.
- Introduce multi-role permissions (Faculty vs. Head of Department).

## 20. Conclusion
The **Face Recognition-Based Student Attendance Monitoring System** successfully integrates Python Flask, SQLite, OpenCV YuNet, and SFace into a secure, consent-driven, and auditable web application. By combining 3-of-5 temporal confirmation, duplicate prevention, manual correction audit trails, and finalized-session Excel reporting, the system provides a practical, transparent solution suitable for a Diploma final-year demonstration.

## 21. References
1. OpenCV FaceDetectorYN (YuNet) & FaceRecognizerSF (SFace) Documentation — `https://docs.opencv.org/`
2. OpenCV Model Zoo (`face_detection_yunet_2023mar.onnx`, `face_recognition_sface_2021dec.onnx`) — `https://github.com/opencv/opencv_zoo`
3. Flask Documentation (`3.1.x`) — `https://flask.palletsprojects.com/`
4. SQLAlchemy Documentation (`2.x`) — `https://docs.sqlalchemy.org/`
5. OpenPyXL Documentation (`3.1.x`) — `https://openpyxl.readthedocs.io/`
