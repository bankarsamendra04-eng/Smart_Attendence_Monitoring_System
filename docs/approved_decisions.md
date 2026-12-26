# Approved Project-Wide Design Decisions

These decisions were approved after Stage 2 and are enforced in `app/config.py`, `app/models/attendance.py`, and `.env.example`:

1. **Face Recognition Threshold & Confirmation**
   - Initial SFace cosine similarity threshold: `0.42` (`RECOGNITION_COSINE_THRESHOLD`).
   - Multi-frame confirmation: `3` matching hits within a `5`-frame window (`RECOGNITION_CONFIRM_HITS`, `RECOGNITION_CONFIRM_WINDOW`).
   - Both values are configurable and will be calibrated with actual test participants during Stage 5 testing (no guaranteed accuracy is assumed).

2. **Enrollment Image Retention & Biometric Minimization**
   - Raw enrollment photographs are retained temporarily in `dataset/raw/` during development and validation.
   - After verifying embedding generation and re-enrollment capability, raw photographs are deleted by default (`DELETE_RAW_AFTER_VERIFICATION=True`) unless continued retention has explicit consent and a defined purpose.
   - A secure deletion mechanism will be provided in Stage 4.

3. **Late Attendance Rule**
   - Students recognized more than `15` minutes after `session.start_time` are automatically marked `Late`.
   - The `late_threshold_minutes` field is configurable per `ClassSession` by the teacher (default `15`, via `LATE_THRESHOLD_MINUTES`).

4. **Low Attendance Alert**
   - Default low-attendance warning threshold: `75.0%` (`LOW_ATTENDANCE_THRESHOLD`).
   - Students below `75%` trigger a warning; `75%` or above shows no warning. Configurable.

5. **Manual Correction & Session Finalization**
   - Teachers can review and manually correct attendance records (`Present`, `Absent`, `Late`, `Excused`).
   - Students are marked `Absent` only after the teacher explicitly finalizes the attendance session.
