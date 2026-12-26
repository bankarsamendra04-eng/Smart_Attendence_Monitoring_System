# Installation and Setup Guide

**Project:** Face Recognition-Based Student Attendance Monitoring System  
**Project Folder:** `E:\banka\FaceAttendance_System\`  
**Virtual Environment:** `E:\banka\FaceAttendance_Setup\Python_Environment\.venv`

---

## 1. Required Software and Versions
- **Operating System:** Windows 10/11 (64-bit)
- **Python:** 3.11.9 (64-bit)
- **Code Editor:** Visual Studio Code (`1.138.0` or newer) with Python, Pylance, and Python Debugger extensions
- **Browser:** Google Chrome (with webcam access for live recognition)
- **Key Python Packages** (pinned in `requirements.txt`): Flask `3.1.3`, Flask-SQLAlchemy `3.1.1`, Flask-Login `0.6.3`, Flask-WTF `1.3.0`, opencv-contrib-python `5.1.0.95`, numpy `2.4.6`, Pillow `13.0.0`, pandas `3.1.2`, openpyxl `3.1.5`, pytest `9.2.0`
- **ONNX Models** (in `models/`):
  - `face_detection_yunet_2023mar.onnx`
  - `face_recognition_sface_2021dec.onnx`

## 2. Opening the Project in VS Code
1. Open Visual Studio Code.
2. Select **File → Open Folder...** and choose `E:\banka\FaceAttendance_System`.
3. Press `Ctrl + Shift + P` → **Python: Select Interpreter** → **Enter interpreter path...** → `E:\banka\FaceAttendance_Setup\Python_Environment\.venv\Scripts\python.exe`.

## 3. Activating the Virtual Environment & Dependencies
Open a PowerShell terminal in VS Code (`Ctrl + ~`):
```powershell
E:\banka\FaceAttendance_Setup\Python_Environment\.venv\Scripts\Activate.ps1
```
*(If setting up on a fresh machine, run `pip install -r requirements.txt` inside the activated `.venv`.)*

## 4. Configuring `.env`
Copy `.env.example` to `.env` if `.env` does not exist, and set secure values:
```text
FLASK_ENV=development
SECRET_KEY=<generate-a-strong-random-key>
DATABASE_URL=sqlite:///attendance.db
APP_TIMEZONE=Asia/Kolkata
RECOGNITION_COSINE_THRESHOLD=0.42
RECOGNITION_AMBIGUITY_MARGIN=0.05
RECOGNITION_CONFIRM_HITS=3
RECOGNITION_CONFIRM_WINDOW=5
LATE_THRESHOLD_MINUTES=15
LOW_ATTENDANCE_THRESHOLD=75.0
```
*Never commit `.env` or real secrets to version control.*

## 5. Initializing the Database & Creating the First Admin
```powershell
flask --app run.py init-db
flask --app run.py create-admin
```
Follow the prompts to enter the administrator username, full name, email, and password.

## 6. Running the Application & Chrome Webcam Access
```powershell
python run.py
```
Open Google Chrome and navigate to `http://127.0.0.1:5000`.  
When clicking **Start Camera** on **Live Recognition** or **Attendance**, Chrome will prompt for webcam permission on `http://127.0.0.1:5000` (localhost is treated as a secure context by Chrome). Click **Allow**.

## 7. Troubleshooting Common Errors
- **Webcam permission denied / NotFoundError:** Check Windows Privacy Settings → Camera, close other apps using the webcam, and click **Allow** in Chrome's address bar site settings.
- **YuNet/SFace model not found:** Ensure `models/face_detection_yunet_2023mar.onnx` and `models/face_recognition_sface_2021dec.onnx` exist in `E:\banka\FaceAttendance_System\models\`.
- **`python` not recognized:** Ensure the `.venv` is activated (`Activate.ps1`).
