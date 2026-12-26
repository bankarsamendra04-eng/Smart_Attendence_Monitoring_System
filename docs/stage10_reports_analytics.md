# Stage 10 — Attendance Reports and Analytics

## 1. Attendance Percentage Formula & Rules
`Attendance Percentage = (Present Sessions + Late Sessions) / Eligible Finalized Sessions * 100`

- Only **FINALIZED** sessions (`ClassSession.status == "FINALIZED"`) are included in analytics, class reports, student history, and monthly reports. `CREATED` and `ACTIVE` sessions are excluded.
- `PRESENT` and `LATE` both count as attended; `ABSENT` counts as not attended.
- Zero eligible sessions returns `0.0%` without division-by-zero errors.
- Manual corrections are reflected using the current authoritative `AttendanceRecord.status` without double-counting.

## 2. Low-Attendance Warning Threshold
- Default threshold: `LOW_ATTENDANCE_THRESHOLD = 75.0%` (configurable in `.env` / `app/config.py`).
- Students with `0` eligible finalized sessions are labeled `NO_HISTORY` (distinct from `LOW`).
- Students with `eligible_sessions > 0` and `percentage < 75.0%` receive a `LOW` attendance warning.

## 3. Reports & Excel Exports
- **Analytics Dashboard (`/reports/`)**: Real-time KPIs, Chart.js visualizations (Present/Late/Absent doughnut, monthly trend, class comparison, subject comparison), and low-attendance summary.
- **Class Attendance Report (`/reports/classes`)**: Paginated roster report with class, subject, date-range, search, and warning filters + Excel export (`/reports/export/class`).
- **Individual Student History (`/reports/students/<id>`)**: Summary + session-wise history in `APP_TIMEZONE` + Excel export (`/reports/export/student/<id>`).
- **Monthly Report (`/reports/monthly`)**: `YYYY-MM` aggregation across classes and subjects + Excel export (`/reports/export/monthly`).
- **Individual Session Export (`/reports/export/session/<id>`)**: Downloadable from the session detail page.

## 4. Security & Formula-Injection Protection
- All report and export routes require `@login_required`.
- Workbooks are generated strictly in memory (`io.BytesIO()`) with `OpenPyXL` (frozen headers, auto-filters, auto-fitted column widths).
- All string cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` are escaped with a leading `'` to prevent spreadsheet formula injection.
- Biometric embeddings, raw photos, passwords, and secrets are never included in any report or export.
