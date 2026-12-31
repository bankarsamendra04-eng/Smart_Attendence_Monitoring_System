document.addEventListener("DOMContentLoaded", async () => {
    const ok = await FA.initShell("dashboard", "System Dashboard");
    if (!ok) return;

    try {
        const data = await FA.apiFetch("/api/dashboard");
        const s = data.stats;
        document.getElementById("statTotalStudents").textContent = s.total_students;
        document.getElementById("statActiveStudents").textContent = `${s.active_students} active`;
        document.getElementById("statTotalClasses").textContent = s.total_classes;
        document.getElementById("statTotalSubjects").textContent = s.total_subjects;
        document.getElementById("statSessionsConducted").textContent = s.sessions_conducted;
        document.getElementById("statActiveSessions").textContent = `${s.active_sessions} currently active`;

        const cfg = data.settings;
        document.getElementById("cfgThreshold").textContent = cfg.cosine_threshold;
        document.getElementById("cfgConfirm").textContent = `${cfg.confirm_hits} / ${cfg.confirm_window} frames`;
        document.getElementById("cfgLate").textContent = `${cfg.late_threshold_minutes} minutes`;
        document.getElementById("cfgLow").textContent = `< ${cfg.low_attendance_threshold}%`;

        const body = document.getElementById("recentSessionsBody");
        const sessions = data.recent_sessions || [];
        if (sessions.length === 0) {
            body.innerHTML = `<div class="empty-state"><i class="bi bi-calendar2-x"></i><div class="fw-semibold text-dark mb-1">No sessions recorded yet</div><p class="small mb-0">Start an attendance session from the Attendance page.</p></div>`;
        } else {
            const rows = sessions.map((sess) => `
                <tr>
                    <td>${FA.escapeHtml(sess.session_date)}</td>
                    <td class="fw-medium">${FA.escapeHtml(sess.class_code)}</td>
                    <td>${FA.escapeHtml(sess.subject_code)}</td>
                    <td><span class="badge bg-secondary">${FA.escapeHtml(sess.status)}</span></td>
                </tr>`).join("");
            body.innerHTML = `
                <div class="table-responsive">
                    <table class="table table-hover align-middle mb-0">
                        <thead class="table-light"><tr><th>Date</th><th>Class</th><th>Subject</th><th>Status</th></tr></thead>
                        <tbody>${rows}</tbody>
                    </table>
                </div>`;
        }
    } catch (err) {
        FA.showFlash(err.message || "Failed to load dashboard.", "danger");
    }
});
