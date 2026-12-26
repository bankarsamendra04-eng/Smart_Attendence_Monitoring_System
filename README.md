# Face Recognition-Based Student Attendance Monitoring System

A local, privacy-conscious web application for automating classroom student attendance using **Python 3.11**, **Flask**, **SQLite (SQLAlchemy)**, **OpenCV YuNet** (face detection), and **OpenCV SFace** (face recognition).

---

## 1. Problem Statement
Manual roll-call attendance wastes instructional time, is prone to clerical and proxy errors, delays monthly percentage calculations, and lacks an audit trail for manual corrections. This system assists faculty by recognizing consenting enrolled students via a standard webcam while keeping teachers in control through review, manual correction, and explicit session finalization.

## 2. Main Features
- **Administrator Authentication:** Secure login/logout with `Werkzeug` password hashing, `Flask-Login`, CSRF protection, and `HttpOnly`/`SameSite=Lax` session cookies.
- **Academic Management:** Full CRUD for Classes, Subjects, Class-Subject assignments, and Students with search and filters.
- **Consent-Gated Facial Enrollment:** Explicit informed consent required before processing; YuNet quality validation (single face, size, blur, exposure); SFace 128-D embeddings; automatic raw-image cleanup; consent withdrawal and deletion.
- **Single-Image & Live Classroom Recognition:** Browser `getUserMedia` capture (on admin action only), lightweight multi-face tracking (`FaceTracker`), **3-of-5** temporal confirmation, configurable `0.42` cosine threshold and `0.05` ambiguity margin.
- **Attendance Session Lifecycle (`CREATED → ACTIVE → FINALIZED`):** Server-side `PRESENT` (`<= 15 min`) and `LATE` (`> 15 min`) rules, database `UNIQUE(session_id, student_id)` duplicate prevention, auditable manual corrections (`AttendanceAuditLog`), and explicit `ABSENT` marking on finalization.
- **Analytics & Excel Reports:** Finalized-session dashboard with Chart.js visualizations, `75%` low-attendance warnings (`LOW` vs. `NO_HISTORY`), individual student history, monthly reports, and formula-safe `.xlsx` exports via `OpenPyXL`.

## 3. Technology Stack
- **Backend:** Python 3.11 (tested on 3.11.9), Flask 3.1.3, Flask-SQLAlchemy 3.1.1, SQLAlchemy 2.1.10, Flask-Login 0.6.3, Flask-WTF 1.3.0
- **Computer Vision:** OpenCV (`opencv-contrib-python` 5.1.0.95) with YuNet & SFace ONNX models, NumPy 2.4.6, Pillow 13.0.0
- **Database:** SQLite (local `instance/attendance.db` with `PRAGMA foreign_keys=ON`)
- **Reporting & Frontend:** Pandas 3.1.2, OpenPyXL 3.1.5, HTML5, CSS3, Bootstrap 5.3, Chart.js 4.4.3
- **Testing:** Pytest 9.2.0

## 4. System Architecture & Face Recognition Workflow
- **Architecture:** Modular Flask MVC + Service Layer (`DatasetService`, `EnrollmentService`, `RecognitionService`, `LiveRecognitionService`, `AttendanceService`, `ReportService`, `ExcelExportService`) + Vision Engine (`YuNetDetector`, `SFaceRecognizer`, `FaceTracker`).
- **Recognition Pipeline:** Frame decoded in memory → high-res aspect-ratio downscale (`<= 800 px`) → YuNet face detection → SFace `alignCrop()` + 128-D L2-normalized embedding → max cosine similarity per active, consented student → `MATCHED` (`>= 0.42`, margin `>= 0.05`), `UNKNOWN`, or `AMBIGUOUS` → `FaceTracker` confirms identity after **3 matching hits in 5 frames**.

## 5. Project Folder Structure
```text
FaceAttendance_System/
├── app/
│   ├── __init__.py          # Flask app factory, security headers, safe SQLite migrations
│   ├── config.py            # Environment-driven configuration
│   ├── extensions.py        # SQLAlchemy, LoginManager, CSRFProtect
│   ├── models/              # ORM models (admins, classes, subjects, students, embeddings, sessions, attendance, logs)
│   ├── routes/              # Blueprints (auth, dashboard, students, classes, subjects, enrollment, recognition, attendance, reports)
│   ├── services/            # Business logic, reporting, and Excel export services
│   ├── vision/              # YuNetDetector, SFaceRecognizer, FaceTracker
│   ├── templates/           # Jinja2 + Bootstrap 5 templates
│   └── static/              # CSS and JavaScript assets
├── models/                  # ONNX models (face_detection_yunet_2023mar.onnx, face_recognition_sface_2021dec.onnx)
├── dataset/                 # Local enrollment staging (gitignored)
├── instance/                # Local SQLite database (gitignored)
├── tests/                   # Pytest suite
├── docs/                    # Architecture, stage reports, and final submission package
├── requirements.txt         # Pinned Python dependencies
├── .env.example             # Environment variable template
└── run.py                   # Application entry point
```

---

## 6. Prerequisites & Cross-Device Installation (Windows)

### Prerequisites
- **Windows 10 or 11 (64-bit)**
- **Python 3.11 (64-bit)** (recommended; tested on Python `3.11.9`) — [python.org](https://www.python.org/downloads/)
- **Git for Windows** — [git-scm.com](https://git-scm.com/download/win)
- **Visual Studio Code** (recommended) with the Python extension
- **Google Chrome** and a working **Webcam** (for live recognition)

### Step 1: Clone the Repository
```powershell
git clone <repository-url>
cd FaceAttendance_System
```
Open the folder in VS Code:
```powershell
code .
```

### Step 2: Create and Activate a Fresh Virtual Environment
**PowerShell:**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
**Command Prompt (CMD):**
```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

### Step 3: Install Dependencies
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Step 4: Obtain the Required ONNX Model Files
Place these two official OpenCV Zoo ONNX models inside `models/`:
- `models/face_detection_yunet_2023mar.onnx`
- `models/face_recognition_sface_2021dec.onnx`

You can download them from the official OpenCV Model Zoo repository (`https://github.com/opencv/opencv_zoo`) into `models/`:
```powershell
mkdir models -Force
curl.exe -fL -o models\face_detection_yunet_2023mar.onnx https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
curl.exe -fL -o models\face_recognition_sface_2021dec.onnx https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx
```

### Step 5: Configure `.env`
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
Generate a secure random `SECRET_KEY` using Python:
```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```
Edit `.env` and set your generated `SECRET_KEY` and Indian Standard Time (`Asia/Kolkata`) or your local timezone:
```text
FLASK_ENV=development
SECRET_KEY=<paste-generated-secret-key-here>
DATABASE_URL=sqlite:///attendance.db
APP_TIMEZONE=Asia/Kolkata
RECOGNITION_COSINE_THRESHOLD=0.42
RECOGNITION_AMBIGUITY_MARGIN=0.05
RECOGNITION_CONFIRM_HITS=3
RECOGNITION_CONFIRM_WINDOW=5
LATE_THRESHOLD_MINUTES=15
LOW_ATTENDANCE_THRESHOLD=75.0
DELETE_RAW_AFTER_VERIFICATION=True
```
*Note: A fresh clone does not contain any existing database or private student data. The application creates its own SQLite database at `instance/attendance.db`.*

### Step 6: Initialize Database & Create First Administrator
```powershell
flask --app run.py init-db
flask --app run.py create-admin
```
Enter your chosen administrator username, full name, email, and password when prompted.

### Step 7: Run the Application
```powershell
python run.py
```
Open **Google Chrome** and visit `http://127.0.0.1:5000`.  
When starting the camera on **Live Recognition** or **Attendance**, click **Allow** when Chrome prompts for webcam permission.

---

## 7. Running Tests (`pytest`)
```powershell
pytest -v
```
All tests run against isolated in-memory SQLite databases and synthetic test fixtures without modifying `instance/attendance.db`.

## 8. Using the Application
1. **Classes & Subjects:** Create classes and subjects, then assign subjects to classes.
2. **Students & Enrollment:** Register students, open **Enrollment → Manage**, click **Record Informed Consent**, upload clear face photos, and click **Process Enrollment**.
3. **Recognition Test:** Use `/recognition/test` to verify single-image detection and matching.
4. **Attendance Sessions:** Under **Attendance**, create a session, click **Start Session**, click **Start Camera** for live 3-of-5 attendance marking (or use **Manual Correction** with a reason), and click **Finalize Attendance** to mark remaining unmarked students `ABSENT`.
5. **Analytics & Exports:** View **Analytics**, **Class Reports**, **Student History**, and **Export Reports** to download `.xlsx` workbooks.

## 9. Privacy, Security & Limitations
- **Biometric Privacy:** Consent is mandatory before enrollment; temporary raw copies in `dataset/raw/` are deleted after verification; `.env`, `instance/`, `*.db`, and `dataset/` are excluded in `.gitignore`.
- **Security:** CSRF tokens, `Werkzeug` password hashing, `HttpOnly`/`SameSite=Lax` cookies, cross-admin `403` isolation, security headers, and Excel formula-injection escaping.
- **Limitations:** YuNet and SFace do not provide liveness detection or anti-spoofing; extreme lighting or occlusion reduces detection confidence; `run.py` is for local use (use a WSGI server + HTTPS for production).
- **Future Enhancements:** Liveness/anti-spoofing, multi-camera support, automated low-attendance email/SMS alerts, and multi-role faculty/HOD accounts.

## 10. Troubleshooting
- **Camera permission denied:** Enable camera access in Windows Privacy Settings and Chrome site settings for `http://127.0.0.1:5000`.
- **Missing model error:** Verify both `.onnx` files exist in `models/`.
- **Timezone shows UTC:** Ensure `APP_TIMEZONE=Asia/Kolkata` is set in `.env` and restart `python run.py`.
