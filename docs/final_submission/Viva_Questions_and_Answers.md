# External Viva Questions and Answers

## Project Objectives, Python & Flask
1. **What is the objective of your project?**  
   To automate classroom attendance using a webcam, OpenCV YuNet face detection, and SFace face recognition inside a secure Flask + SQLite web application, reducing manual roll-call time while preserving teacher oversight.
2. **Why did you choose Python 3.11 and Flask?**  
   Python 3.11 has strong OpenCV, NumPy, Pandas, and OpenPyXL support. Flask is lightweight, modular (Blueprints + app factory), and ideal for integrating computer vision with a local SQLite database.
3. **What is the Flask Application Factory pattern?**  
   `create_app(config_name)` in `app/__init__.py` constructs and configures the Flask app dynamically for development or testing, registers blueprints, and initializes extensions cleanly.
4. **What is a Flask Blueprint?**  
   A Blueprint groups related routes (`auth`, `students`, `classes`, `subjects`, `enrollment`, `recognition`, `attendance`, `reports`) into modular files.
5. **Why use a virtual environment (`.venv`)?**  
   It isolates project dependencies (`Flask 3.1.3`, `opencv-contrib-python 5.1.0.95`, etc.) from global system Python so versions remain reproducible.

## SQLite, SQLAlchemy & Database Design
6. **Why did you choose SQLite?**  
   SQLite is serverless, zero-configuration, reliable for single-machine institutional deployment, and requires no paid cloud services.
7. **What is SQLAlchemy ORM?**  
   An Object-Relational Mapper that maps Python classes (`Student`, `ClassSession`, `AttendanceRecord`) to SQLite tables using parameterized queries that prevent SQL injection.
8. **Why are face embeddings stored in `face_embeddings` instead of `students`?**  
   Separating biometric vectors from ordinary student profiles supports multiple poses per student, protects biometric privacy, and enables `ON DELETE CASCADE` purging without losing academic structure.
9. **How is duplicate attendance prevented at the database level?**  
   `AttendanceRecord` enforces `UNIQUE(session_id, student_id)` (`uq_attendance_session_student`), guaranteeing at most one attendance record per student per session.
10. **What is `PRAGMA foreign_keys=ON` in SQLite?**  
    SQLite disables foreign-key enforcement by default; enabling it on every connection enforces `ON DELETE RESTRICT` and `ON DELETE CASCADE` rules.
11. **What is the purpose of `class_subjects`?**  
    It is an association table with `UNIQUE(class_id, subject_id)` that links subjects to specific classes and prevents starting a session for an unassigned subject.

## OpenCV, YuNet & SFace
12. **What is YuNet?**  
    YuNet (`face_detection_yunet_2023mar.onnx`) is OpenCV's lightweight CNN face detector that outputs face bounding boxes, 5 facial landmarks (eyes, nose, mouth corners), and a confidence score.
13. **Why did 12-megapixel smartphone photos initially fail in YuNet, and how did you fix it?**  
    At `3120x4160`, faces exceeded YuNet's anchor receptive field (`8, 16, 32` strides). Aspect-ratio-preserving downscaling to `max(w, h) <= 800` before `detector.detect()` fixed detection (`0.93–0.95` confidence), and scaling coordinates back allowed SFace to crop from the full-res image.
14. **What is SFace?**  
    SFace (`face_recognition_sface_2021dec.onnx`) is OpenCV's deep face-recognition model that aligns a face using `alignCrop()` and extracts a 128-dimensional numerical feature vector (`embedding`).
15. **What is a face embedding?**  
    A 128-element `float32` vector representing facial geometry in Euclidean/cosine space, L2-normalized before comparison.
16. **Why do you use Cosine Similarity instead of Euclidean distance?**  
    For L2-normalized SFace embeddings, cosine similarity (`dot(a, b)`) measures the angle between vectors in `[-1, 1]` and directly matches OpenCV SFace's recommended matching metric.
17. **What is the recognition threshold in your system?**  
    `0.42` (`RECOGNITION_COSINE_THRESHOLD`), configurable in `.env`. Any score `< 0.42` is classified as `UNKNOWN`.
18. **How do you handle multiple embeddings per student?**  
    We compute cosine similarity against each valid embedding of the student and take the **maximum** similarity, so multiple poses count as one student candidate without inflating confidence.
19. **What is the Ambiguity Margin (`0.05`)?**  
    If two or more distinct students score `>= 0.42` and the gap between best and second-best is `< 0.05`, the face is marked `AMBIGUOUS` rather than guessing.
20. **Why don't you use `dlib` or `face_recognition`?**  
    OpenCV YuNet + SFace ONNX models run natively via `opencv-contrib-python` without requiring C++ build tools (`dlib`) or GPU/CUDA dependencies.

## Live Tracking & Temporal Confirmation
21. **How does the browser access the webcam?**  
    Via `navigator.mediaDevices.getUserMedia()` only after the administrator clicks **Start Camera** (never automatically on page load).
22. **How do you prevent browser/server lag during live video?**  
    Frames are captured at a configurable `500 ms` interval (`<= 640 px`) with an `inFlight` lock so a new frame is never sent while the previous request is still processing.
23. **How does `FaceTracker` track faces across frames?**  
    It assigns temporary IDs (`T-1`, `T-2`, ...) using Intersection-over-Union (IoU `>= 0.30`) and normalized center-distance fallback, expiring stale tracks after `6` missed frames.
24. **Explain the 3-of-5 temporal confirmation rule.**  
    Each track keeps a 5-frame sliding window. A student is `CONFIRMED` only after `3` `MATCHED` observations for that student within `5` frames. Single-frame matches stay `PENDING`.
25. **Do `UNKNOWN` or `AMBIGUOUS` frames count toward confirmation?**  
    No. Only `MATCHED` observations for the same `student_id` count as hits.
26. **How do you prevent duplicate confirmations on consecutive frames?**  
    Once a track is `CONFIRMED`, `newly_confirmed` is `True` only on the transition frame and `False` on subsequent frames of that stable track.

## Consent, Privacy & Attendance Rules
27. **How is student biometric consent enforced?**  
    `EnrollmentService` blocks embedding generation (`CONSENT_REQUIRED`) until `student.consent_given` is recorded, and `RecognitionService` excludes any student without active consent.
28. **What happens to raw enrollment photographs?**  
    Temporary copies in `dataset/raw/<roll>/` are deleted automatically after verified embedding generation (`DELETE_RAW_AFTER_VERIFICATION=True`), while `dataset/incoming/` originals remain untouched.
29. **What happens if a student withdraws consent?**  
    Clicking **Delete Embeddings** sets `consent_given=False`, deletes all `face_embeddings` rows, and clears raw files. Non-consenting students use manual attendance.
30. **Explain the session lifecycle.**  
    `CREATED -> ACTIVE -> FINALIZED`. Attendance can only be recorded automatically when `ACTIVE`.
31. **How does the 15-minute Late rule work?**  
    Using server-side timestamps, if `(confirmation_time - session.start_time) > late_threshold_minutes` (default `15`), the student is marked `LATE`; otherwise `PRESENT`.
32. **When are students marked `ABSENT`?**  
    Only when the administrator explicitly clicks **Finalize Attendance**. Unmarked active students in the class roster are then marked `ABSENT` (`SYSTEM_FINALIZE`).
33. **How do manual corrections and audit logs work?**  
    Teachers can mark/correct records (`ACTIVE` or `FINALIZED`) by providing a mandatory reason. The original `marked_at` timestamp is preserved, and `AttendanceAuditLog` records `previous_status`, `new_status`, `reason`, `admin_id`, and `changed_at`.

## Reports, Security & Limitations
34. **How is attendance percentage calculated?**  
    `(Present + Late) / Eligible Finalized Sessions * 100`. Unfinalized sessions are excluded.
35. **How does the 75% Low-Attendance Warning distinguish new students?**  
    Students with `0` eligible finalized sessions are labeled `NO_HISTORY` rather than `LOW` (`< 75%`).
36. **How do you prevent Excel formula injection?**  
    `sanitize_excel_cell()` prefixes any string starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with `'`.
37. **How is authentication and session security handled?**  
    `Werkzeug` password hashing, `Flask-Login`, `HttpOnly` + `SameSite=Lax` cookies, 60-minute session lifetime, and `Flask-WTF` CSRF tokens.
38. **Can one administrator view or modify another administrator's session?**  
    No. Session detail, start, finalize, manual correction, live frame attendance, and session Excel export enforce `session.admin_id == current_user.id` (`HTTP 403` otherwise).
39. **What HTTP security headers does the app set?**  
    `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, and `Referrer-Policy: strict-origin-when-cross-origin`.
40. **How are timezones handled?**  
    Timestamps are stored in UTC in SQLite and converted to `APP_TIMEZONE` (e.g., `Asia/Kolkata`) for UI display and Excel exports.
41. **Does the system have liveness detection or anti-spoofing?**  
    No. YuNet and SFace alone do not detect printed photos or screen replays.
42. **Why is a 2-image dataset labeled `PARTIAL`?**  
    Two images per student are sufficient for initial technical testing, but 5–8 varied images per student are recommended for classroom reliability.
43. **What happens if a webcam disconnects or permission is denied?**  
    `live_recognition.js` catches `NotAllowedError` / `NotFoundError` / `ended` events, stops all media tracks, and displays a clear error alert.
44. **What automated testing framework is used?**  
    `pytest` (`45` unit and integration tests passing on isolated in-memory/temporary SQLite databases).
45. **What future enhancements can be added?**  
    Liveness/anti-spoofing detection, multi-camera classroom support, automated email/SMS low-attendance alerts, and role-based teacher/HOD accounts.

---

## Important Viva Explanations

### How the Recognition Pipeline Works (Step-by-Step)
1. **Capture & Decode:** A frame from the webcam or uploaded image is decoded into a BGR NumPy array in memory.
2. **Face Detection (YuNet):** High-resolution images are downscaled (`<= 800 px`) so faces match YuNet's anchor scales. YuNet returns bounding boxes and 5 facial landmarks.
3. **Alignment & Embedding (SFace):** `alignCrop()` warps the face into a canonical `112x112` pose, and `feature()` computes a 128-D vector, which is L2-normalized.
4. **Matching:** Cosine similarity compares the query vector against active, consented students' stored embeddings (taking the max similarity per student). Scores `< 0.42` become `UNKNOWN`; top-two gaps `< 0.05` become `AMBIGUOUS`; others become `MATCHED`.
5. **Tracking & 3-of-5 Confirmation:** `FaceTracker` links faces across frames (`T-1`, `T-2`, ...) and confirms a student only after `3` `MATCHED` hits within `5` frames.

### How an Attendance Record Is Created
1. An administrator creates a session (`CREATED`) for an active class and assigned subject, then clicks **Start Session** (`ACTIVE`), recording the server `start_time`.
2. When `FaceTracker` emits a `newly_confirmed` event (`3/5`), the backend verifies the session is `ACTIVE`, belongs to the admin, and the student is active, consented, and in that class.
3. If `(now - start_time) <= 15 minutes`, status is `PRESENT`; otherwise `LATE`. `UNIQUE(session_id, student_id)` prevents duplicates.
4. When the administrator clicks **Finalize Attendance**, remaining unmarked active students are marked `ABSENT` (`SYSTEM_FINALIZE`), and the session becomes `FINALIZED`.
