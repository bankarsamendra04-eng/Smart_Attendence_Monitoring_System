# Administrator User Manual

**Application:** Face Recognition-Based Student Attendance Monitoring System  
**URL:** `http://127.0.0.1:5000`

---

## 1. Login and Dashboard
1. Open `http://127.0.0.1:5000` in Google Chrome.
2. Enter your administrator **Username** and **Password** (use the eye icon to toggle password visibility) and click **Sign In**.
3. The **Dashboard** displays live database counts (Registered Students, Academic Classes, Subjects, Attendance Sessions), recent attendance activity, and active system thresholds.
4. Click **Logout** in the top-right bar when finished.

![Dashboard](../screenshots/stage5/dashboard_desktop.png)

---

## 2. Managing Classes, Subjects, and Students
1. **Classes (`/classes/`)**: Click **Add Class** to enter Class Code, Class Name, Department, and Semester. Click **View** to see assigned subjects and enrolled students.
2. **Subjects (`/subjects/`)**: Click **Add Subject**, enter Subject Code, Name, Department, and check the classes to assign it to.
3. **Students (`/students/`)**: Click **Add Student**, enter unique Enrollment/Roll Number, Full Name, Class, Enrollment Date, and optional Email/Phone. Use the search bar and Class/Status filters to locate students, or **Deactivate**/**Delete** safely.

![Students List](../screenshots/stage5/students_list.png)

---

## 3. Recording Consent and Enrolling Face Datasets (`/enrollment/`)
1. Open **Enrollment** from the sidebar and click **Manage** next to a student.
2. Click **Record Informed Consent** (biometric processing is blocked until consent is recorded).
3. Under **Upload Photographs to Raw Folder**, select clear front/angled photographs (`.jpg`, `.jpeg`, `.png`, `.webp`) and click **Upload to Raw Folder**.
4. Click **Process Enrollment** (or **Re-enroll** to replace existing embeddings). YuNet validates face count (exactly 1), size, blur, and exposure, and SFace generates 128-D embeddings. Temporary raw copies are cleaned up automatically after verification.
5. To withdraw consent and purge all stored embeddings, click **Delete Embeddings** and confirm.

![Enrollment Management](../screenshots/stage6/enrollment_list.png)

---

## 4. Testing Face Recognition (`/recognition/test`)
1. Open **Recognition Test** from the sidebar.
2. Select a test image and click **Run Recognition Test**.
3. View the detected face count, annotated preview, and per-face outcome (`MATCHED` with student name & similarity score, `UNKNOWN`, or `AMBIGUOUS`). No attendance records are created during testing.

![Recognition Test](../screenshots/stage7/recognition_empty.png)

---

## 5. Live Recognition & Classroom Attendance (`/attendance/`)
1. Open **Attendance** from the sidebar, select an active **Class** and assigned **Subject**, set the **Late Threshold** (default `15` minutes), and click **Create Session**.
2. On the session page, click **Start Session** (`CREATED → ACTIVE`).
3. Click **Start Camera** and allow Chrome webcam permission. Use **Pause**, **Resume**, and **Stop Camera** as needed.
   - Faces are tracked across frames; **3 matching hits within 5 frames** confirms an identity.
   - Confirmed students are marked **PRESENT** (within 15 min) or **LATE** (after 15 min). Duplicate detections do not create extra records.
4. **Manual Correction**: In the Class Roster table, select the status (`PRESENT`, `LATE`, `ABSENT`, `EXCUSED`), enter a mandatory **Reason**, and click **Save**. Every change is recorded in the **Manual Correction Audit Trail**.
5. **Finalize Attendance**: Click **Finalize Attendance** and confirm. Remaining unmarked eligible students are marked **ABSENT**, the session becomes `FINALIZED`, and automatic recognition stops.

![Finalized Session](../screenshots/stage9/finalized_session.png)

---

## 6. Analytics, Reports, and Excel Exports (`/reports/`)
1. **Analytics (`/reports/`)**: View finalized-session KPIs, Chart.js graphs (Present/Late/Absent distribution, monthly trend, class & subject comparisons), and **Low-Attendance Warnings** (`< 75%`). Filter by Class, Subject, Student, or Date Range.
2. **Class Reports (`/reports/classes`)**: View paginated class-wise attendance percentages and export via **Export Class Excel**.
3. **Student History (`/reports/students`)**: Click **View History** for any student to inspect their finalized session log and click **Export Student Excel**.
4. **Monthly Reports (`/reports/monthly`)**: Select a `YYYY-MM` month and click **Export Monthly Excel**.
5. **Session Export**: Open any session and click **Export Excel**.

![Analytics Dashboard](../screenshots/stage10/analytics_dashboard.png)
