# Stage 9 — Attendance Management System

## 1. Session Lifecycle (`CREATED -> ACTIVE -> FINALIZED`)
- **CREATED**: Created via `AttendanceService.create_session()` after validating active class, active subject, `ClassSubject` assignment, and no duplicate open session for `(class_id, subject_id)`. Stores `late_threshold_minutes` (default `15`) per session so later config changes do not alter historical sessions.
- **ACTIVE**: Transitioned via `AttendanceService.start_session()`, setting server-authoritative `start_time` and `session_date` (`APP_TIMEZONE`).
- **FINALIZED**: Transitioned via `AttendanceService.finalize_session()`. Marks all remaining unmarked active class students as `ABSENT` (`marked_by='SYSTEM_FINALIZE'`), sets `end_time`, invalidates the associated live recognition session, and blocks further automatic attendance.

## 2. Automatic Attendance Integration (Stage 8 -> Stage 9)
- `POST /recognition/live/frame` accepts an optional `attendance_session_id`.
- The server verifies `session.admin_id == current_user.id` and `session.status == 'ACTIVE'`.
- Only server-side **3-of-5** `newly_confirmed` events from `FaceTracker` trigger `AttendanceService.record_auto_attendance()` (browser-supplied student IDs are never trusted).
- **Present vs. Late**: Computed from `(confirmation_time - session.start_time)` in minutes:
  - `<= session.late_threshold_minutes` (`15` min default) -> `PRESENT`
  - `> session.late_threshold_minutes` -> `LATE`

## 3. Duplicate Prevention & Manual Corrections
- **Database Constraint**: `UNIQUE(session_id, student_id)` (`uq_attendance_session_student`) in `attendance_records` guarantees at most one record per student per session; repeated detections never overwrite `marked_at`.
- **Manual Correction & Audit Trail**: Administrators can mark or correct records in `ACTIVE` or `FINALIZED` sessions with a mandatory `reason`. Original `marked_at` is preserved, and every change appends an immutable row to `attendance_audit_logs` (`previous_status`, `new_status`, `reason`, `admin_id`, `changed_at`).

## 4. Known Limitations
- Face recognition can make mistakes (false positives/negatives); administrators should review the roster before finalizing and use manual correction when needed.
- Daily/monthly analytics and Excel report exports are deferred to Stage 10.
