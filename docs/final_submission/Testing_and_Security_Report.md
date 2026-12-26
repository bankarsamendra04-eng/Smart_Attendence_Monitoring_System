# Testing and Security Report

**Project:** Face Recognition-Based Student Attendance Monitoring System  
**Test Environment:** Windows 10 (64-bit), Python 3.11.9, Pytest 9.2.0, Google Chrome, Isolated SQLite QA Databases

---

## 1. Automated Test Suite Results (`pytest -v`)
- **Total Tests Executed:** `45`
- **Result:** **45 PASSED, 0 FAILED**

| Test Module | Scope | Result |
|---|---|---|
| `tests/test_auth.py` | Login, logout, protected redirect, open-redirect prevention | **3 passed** |
| `tests/test_config_and_models.py` | Approved config defaults, ONNX model files, 8+ DB tables, unique constraint, cascade delete | **5 passed** |
| `tests/test_stage4_crud.py` | Auth guards, CSRF enforcement, Class/Subject/Student CRUD, search/filter, safe delete | **5 passed** |
| `tests/test_stage5_ui.py` | Dashboard DB stats, honest empty states, attendance navigation | **3 passed** |
| `tests/test_stage6_enrollment.py` | Dataset mapping, consent gate, YuNet validation, SFace embeddings, EXIF, high-res resize, deletion | **8 passed** |
| `tests/test_stage7_recognition.py` | Cosine similarity, vector validation, MATCHED/UNKNOWN/AMBIGUOUS, eligibility, `/recognition/test` | **5 passed** |
| `tests/test_stage8_live_recognition.py` | FaceTracker IDs, 3-of-5 confirmation, track isolation, dedup, oversized/malformed frames, session isolation | **5 passed** |
| `tests/test_stage9_attendance.py` | Session lifecycle, PRESENT/LATE 15-min rule, dedup, manual correction + audit log, finalization, live 3-of-5 | **4 passed** |
| `tests/test_stage10_reports.py` | Finalized-only analytics, filters, percentage formula, NO_HISTORY vs LOW, 4 Excel exports, formula escaping | **3 passed** |
| `tests/test_stage11_security_audit.py` | Security headers, cookie flags, cross-admin 403, `Asia/Kolkata` timezone, `.gitignore` hygiene | **4 passed** |

---

## 2. Chrome Browser QA & Excel Workbook Evidence
- **Stage 3–13 Browser QA**: Executed in Chrome on isolated temporary QA databases (`0` console errors, `0` unexpected HTTP 4xx/5xx errors, `0` horizontal overflow across `1440x900`, `1366x768`, `768x1024`, `390x844`, and `360x800`). All 11 sidebar navigation routes and honest empty states verified.
- **Real Participant Technical Tests**: Verified YuNet detection (`0.93–0.95` confidence) and SFace matching (`0.733` cosine similarity on an unseen pose) using consented participant photographs in isolated QA databases.
- **Live Webcam Streaming**: Verified `Start Camera`, `Pause`, `Resume`, and `Stop Camera` in Chrome (`~205–237 ms` per frame).
- **Excel Exports**: All 4 `.xlsx` workbooks (Session, Class, Student History, Monthly) were downloaded through Chrome and verified with `OpenPyXL` (including `Asia/Kolkata` IST timestamps).

---

## 3. Security Controls Verified
- **Authentication & Session Security:** `Werkzeug` password hashing, `Flask-Login`, `SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE='Lax'`, `PERMANENT_SESSION_LIFETIME=60 min`, safe `?next=` redirect validation.
- **Authorization:** `@login_required` on all management, enrollment, recognition, attendance, report, and export routes; cross-admin session access/export blocked with `HTTP 403`.
- **CSRF & Headers:** `Flask-WTF` CSRF protection on all forms and `X-CSRFToken` on live fetch requests; `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`.
- **SQL & XSS Safety:** Parameterized SQLAlchemy ORM queries; `escapeHtml()` in `live_recognition.js` and Jinja2 auto-escaping.
- **Spreadsheet Formula Injection:** `sanitize_excel_cell()` escapes leading `=`, `+`, `-`, `@`, `\t`, `\r` with `'`.
- **Biometric Privacy:** Consent gate (`CONSENT_REQUIRED`), raw image cleanup (`DELETE_RAW_AFTER_VERIFICATION=True`), no raw embeddings in UI/exports/logs, `.gitignore` excludes `.env`, `instance/`, `*.db`, `dataset/incoming/*`, `dataset/raw/*`.

---

## 4. Untested Cases & Remaining Limitations
- **Untested in Browser:** Camera permission denial (`NotAllowedError`) and hardware camera disconnection (`ended` track event) were **NOT TESTED** in Chrome because the test environment granted webcam access; multi-face live recognition with 2+ simultaneous real people in front of the webcam was **NOT TESTED** (multi-face detection/tracking is verified via `pytest`).
- **Known Limitations:** Two enrolled students are insufficient for statistical accuracy benchmarking; YuNet and SFace do not provide liveness detection or anti-spoofing; local Flask development server is for academic demonstration (use a WSGI server + HTTPS for production).
