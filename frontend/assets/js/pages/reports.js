document.addEventListener("DOMContentLoaded", async () => {
    const pageEl = document.getElementById("pageContent");
    const mode = pageEl?.dataset.page || "analytics";
    const navKeyMap = {
        analytics: "analytics",
        class_report: "class_report",
        student_list: "student_history",
        student_history: "student_history",
        monthly: "monthly",
    };
    const titleMap = {
        analytics: "Attendance Analytics",
        class_report: "Class Attendance Reports",
        student_list: "Student History",
        student_history: "Individual Student History",
        monthly: "Monthly & Export Reports",
    };
    const ok = await FA.initShell(navKeyMap[mode] || "analytics", titleMap[mode] || "Reports");
    if (!ok) return;

    function fillSelect(id, items, labelFn) {
        const sel = document.getElementById(id);
        if (!sel || sel.options.length > 1) return;
        (items || []).forEach((it) => sel.add(new Option(labelFn(it), String(it.id))));
    }

    if (mode === "analytics") {
        let charts = [];
        async function loadAnalytics() {
            const params = new URLSearchParams();
            ["class_id", "subject_id", "student_id", "date_from", "date_to"].forEach((k) => {
                const val = document.getElementById(k).value;
                if (val) params.set(k, val);
            });
            try {
                const data = await FA.apiFetch(`/api/reports/analytics?${params.toString()}`);
                (data.warnings || []).forEach((w) => FA.showFlash(w, "warning"));
                fillSelect("class_id", data.classes, (c) => c.class_code);
                fillSelect("subject_id", data.subjects, (s) => s.subject_code);
                fillSelect("student_id", data.students, (st) => `${st.roll_number} — ${st.full_name}`);

                const f = data.filters || {};
                document.getElementById("analyticsPeriod").textContent =
                    `Finalized sessions only | Period: ${f.date_from || "All Dates"} to ${f.date_to || "Present"}`;

                const sm = data.summary;
                charts.forEach((ch) => ch.destroy());
                charts = [];

                const chartsHtml = sm.total_records > 0 ? `
                    <div class="row g-3 mb-4">
                        <div class="col-lg-4"><div class="card h-100"><div class="card-header">Status Distribution</div><div class="card-body"><canvas id="distChart"></canvas></div></div></div>
                        <div class="col-lg-8"><div class="card h-100"><div class="card-header">Monthly Attendance % Trend</div><div class="card-body"><canvas id="monthlyChart"></canvas></div></div></div>
                    </div>
                    <div class="row g-3 mb-4">
                        <div class="col-lg-6"><div class="card h-100"><div class="card-header">Class-Wise Attendance %</div><div class="card-body"><canvas id="classChart"></canvas></div></div></div>
                        <div class="col-lg-6"><div class="card h-100"><div class="card-header">Subject-Wise Attendance %</div><div class="card-body"><canvas id="subjectChart"></canvas></div></div></div>
                    </div>` : "";

                const lowRows = (sm.low_attendance_students || []).map((r) => `
                    <tr>
                        <td class="fw-semibold">${FA.escapeHtml(r.roll_number)}</td>
                        <td>${FA.escapeHtml(r.full_name)}</td>
                        <td>${FA.escapeHtml(r.class_code)}</td>
                        <td>${r.eligible_sessions}</td>
                        <td>${r.present} / ${r.late} / ${r.absent}</td>
                        <td class="fw-bold text-danger">${r.percentage}%</td>
                        <td class="text-end"><a href="/reports/student_history.html?id=${r.student_id}" class="btn btn-sm btn-outline-primary">History</a></td>
                    </tr>`).join("");

                const lowCard = `
                    <div class="card">
                        <div class="card-header">Low-Attendance Warnings (&lt; ${sm.threshold}%)</div>
                        ${lowRows ? `<div class="table-responsive"><table class="table table-hover align-middle mb-0"><thead class="table-light"><tr><th>Roll No.</th><th>Student</th><th>Class</th><th>Sessions</th><th>P / L / A</th><th>%</th><th class="text-end">Action</th></tr></thead><tbody>${lowRows}</tbody></table></div>` : `<div class="card-body small text-muted">No students are currently below the ${sm.threshold}% finalized attendance threshold.</div>`}
                    </div>`;

                document.getElementById("analyticsBody").innerHTML = `
                    <div class="row g-3 mb-4">
                        <div class="col-6 col-lg-3"><div class="card"><div class="card-body"><div class="text-muted small">Finalized Sessions</div><div class="fs-3 fw-bold">${sm.total_finalized_sessions}</div><div class="small text-muted">${sm.total_records} records</div></div></div></div>
                        <div class="col-6 col-lg-3"><div class="card"><div class="card-body"><div class="text-muted small">Overall Attendance %</div><div class="fs-3 fw-bold text-primary">${sm.overall_percentage}%</div><div class="small text-muted">P: ${sm.present_count} | L: ${sm.late_count} | A: ${sm.absent_count}</div></div></div></div>
                        <div class="col-6 col-lg-3"><div class="card"><div class="card-body"><div class="text-muted small">Active Classes / Students</div><div class="fs-3 fw-bold">${sm.active_classes} / ${sm.active_students}</div><div class="small text-muted">Registered &amp; active</div></div></div></div>
                        <div class="col-6 col-lg-3"><div class="card"><div class="card-body"><div class="text-muted small">Below ${sm.threshold}% Threshold</div><div class="fs-3 fw-bold ${sm.low_attendance_count > 0 ? "text-danger" : "text-success"}">${sm.low_attendance_count}</div><div class="small text-muted">Low-attendance warnings</div></div></div></div>
                    </div>
                    ${chartsHtml}${lowCard}`;

                if (sm.total_records > 0 && typeof Chart !== "undefined") {
                    charts.push(new Chart(document.getElementById("distChart"), {
                        type: "doughnut",
                        data: { labels: ["Present", "Late", "Absent"], datasets: [{ data: [sm.present_count, sm.late_count, sm.absent_count], backgroundColor: ["#16a34a", "#d97706", "#dc2626"] }] },
                        options: { responsive: true, plugins: { legend: { position: "bottom" } } },
                    }));
                    const monthly = sm.monthly_chart || [];
                    charts.push(new Chart(document.getElementById("monthlyChart"), {
                        type: "line",
                        data: { labels: monthly.map((m) => m.month), datasets: [{ label: "Attendance %", data: monthly.map((m) => m.percentage), borderColor: "#1d4ed8", backgroundColor: "rgba(29, 78, 216, 0.1)", fill: true, tension: 0.2 }] },
                        options: { responsive: true, scales: { y: { min: 0, max: 100 } } },
                    }));
                    const clsData = sm.class_chart || [];
                    charts.push(new Chart(document.getElementById("classChart"), {
                        type: "bar",
                        data: { labels: clsData.map((c) => c.label), datasets: [{ label: "Attendance %", data: clsData.map((c) => c.percentage), backgroundColor: "#1d4ed8" }] },
                        options: { responsive: true, scales: { y: { min: 0, max: 100 } } },
                    }));
                    const subData = sm.subject_chart || [];
                    charts.push(new Chart(document.getElementById("subjectChart"), {
                        type: "bar",
                        data: { labels: subData.map((s) => s.label), datasets: [{ label: "Attendance %", data: subData.map((s) => s.percentage), backgroundColor: "#0f172a" }] },
                        options: { responsive: true, scales: { y: { min: 0, max: 100 } } },
                    }));
                }
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }
        document.getElementById("analyticsFilterForm").addEventListener("submit", (e) => {
            e.preventDefault();
            loadAnalytics();
        });
        loadAnalytics();
    } else if (mode === "class_report") {
        let currentPage = 1;
        function buildParams(page = 1) {
            const params = new URLSearchParams({ page: String(page) });
            ["q", "class_id", "subject_id", "warning", "date_from"].forEach((k) => {
                const v = document.getElementById(k).value.trim();
                if (v) params.set(k, v);
            });
            return params;
        }
        async function loadClassReport(page = 1) {
            currentPage = page;
            const card = document.getElementById("classReportCard");
            try {
                const data = await FA.apiFetch(`/api/reports/classes?${buildParams(page).toString()}`);
                fillSelect("class_id", data.classes, (c) => c.class_code);
                fillSelect("subject_id", data.subjects, (s) => s.subject_code);
                const rows = data.rows || [];
                if (rows.length === 0) {
                    card.innerHTML = `<div class="empty-state"><i class="bi bi-table"></i><div class="fw-semibold text-dark mb-1">No class report rows found</div><p class="small mb-0">Try adjusting your filters or finalizing attendance sessions first.</p></div>`;
                    return;
                }
                const tbody = rows.map((r) => {
                    const wBadge = r.warning_status === "LOW"
                        ? `<span class="badge text-bg-danger">Low (&lt;${r.threshold}%)</span>`
                        : (r.warning_status === "NO_HISTORY" ? '<span class="badge text-bg-light border text-muted">No History</span>' : '<span class="badge text-bg-success">Good</span>');
                    return `<tr><td class="fw-semibold">${FA.escapeHtml(r.roll_number)}</td><td>${FA.escapeHtml(r.full_name)}</td><td>${FA.escapeHtml(r.class_code)}</td><td>${r.eligible_sessions}</td><td class="text-success fw-medium">${r.present}</td><td class="text-warning fw-medium">${r.late}</td><td class="text-danger fw-medium">${r.absent}</td><td class="fw-bold">${r.percentage}%</td><td>${wBadge}</td><td class="text-end"><a href="/reports/student_history.html?id=${r.student_id}" class="btn btn-sm btn-outline-primary">View</a></td></tr>`;
                }).join("");
                const pager = data.total_pages > 1 ? `<div class="card-footer d-flex justify-content-between align-items-center"><span class="small text-muted">Page ${data.page} of ${data.total_pages} (${data.total_rows} students)</span><div class="d-flex gap-1">${data.page > 1 ? '<button type="button" id="btnPrevPage" class="btn btn-sm btn-outline-secondary">Prev</button>' : ""}${data.page < data.total_pages ? '<button type="button" id="btnNextPage" class="btn btn-sm btn-outline-secondary">Next</button>' : ""}</div></div>` : "";
                card.innerHTML = `<div class="table-responsive"><table class="table table-hover align-middle mb-0"><thead class="table-light"><tr><th>Roll No.</th><th>Student</th><th>Class</th><th>Sessions</th><th>Present</th><th>Late</th><th>Absent</th><th>Attendance %</th><th>Warning</th><th class="text-end">History</th></tr></thead><tbody>${tbody}</tbody></table></div>${pager}`;
                const prev = document.getElementById("btnPrevPage");
                const next = document.getElementById("btnNextPage");
                if (prev) prev.addEventListener("click", () => loadClassReport(currentPage - 1));
                if (next) next.addEventListener("click", () => loadClassReport(currentPage + 1));
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }
        document.getElementById("classReportFilterForm").addEventListener("submit", (e) => {
            e.preventDefault();
            loadClassReport(1);
        });
        document.getElementById("btnExportClass").addEventListener("click", () => {
            FA.downloadExcel(`/api/reports/export/class?${buildParams(1).toString()}`, "class_attendance_report.xlsx");
        });
        loadClassReport(1);
    } else if (mode === "student_list") {
        async function loadStudentList() {
            const params = new URLSearchParams();
            const q = document.getElementById("q").value.trim();
            const cid = document.getElementById("class_id").value;
            if (q) params.set("q", q);
            if (cid) params.set("class_id", cid);
            const card = document.getElementById("studentHistoryListCard");
            try {
                const data = await FA.apiFetch(`/api/reports/students?${params.toString()}`);
                fillSelect("class_id", data.classes, (c) => c.class_code);
                const students = data.students || [];
                if (students.length === 0) {
                    card.innerHTML = `<div class="empty-state"><i class="bi bi-people"></i><div class="fw-semibold text-dark mb-1">No active students found</div></div>`;
                    return;
                }
                const rows = students.map((s) => `<tr><td class="fw-semibold">${FA.escapeHtml(s.roll_number)}</td><td>${FA.escapeHtml(s.full_name)}</td><td>${FA.escapeHtml(s.class_code || "—")}</td><td class="text-end"><a href="/reports/student_history.html?id=${s.id}" class="btn btn-sm btn-outline-primary">View History</a></td></tr>`).join("");
                card.innerHTML = `<div class="table-responsive"><table class="table table-hover align-middle mb-0"><thead class="table-light"><tr><th>Roll No.</th><th>Student Name</th><th>Class</th><th class="text-end">History</th></tr></thead><tbody>${rows}</tbody></table></div>`;
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }
        document.getElementById("studentListFilterForm").addEventListener("submit", (e) => {
            e.preventDefault();
            loadStudentList();
        });
        loadStudentList();
    } else if (mode === "student_history") {
        const studentId = FA.getParam("id");
        const container = document.getElementById("studentHistoryContainer");
        try {
            const res = await FA.apiFetch(`/api/reports/students/${studentId}`);
            const d = res.data;
            const st = d.student;
            const wBadge = d.warning_status === "LOW"
                ? `<span class="badge text-bg-danger">Low (&lt;${d.threshold}%)</span>`
                : (d.warning_status === "NO_HISTORY" ? '<span class="badge text-bg-light border text-muted">No History</span>' : '<span class="badge text-bg-success">Good</span>');
            const rows = (d.history || []).map((h) => {
                const sb = h.status === "PRESENT" ? "text-bg-success" : (h.status === "LATE" ? "text-bg-warning" : (h.status === "ABSENT" ? "text-bg-danger" : "text-bg-info"));
                return `<tr><td class="small">${FA.escapeHtml(h.session_date)}</td><td>${FA.escapeHtml(h.class_code)}</td><td>${FA.escapeHtml(h.subject_code)} — ${FA.escapeHtml(h.subject_name)}</td><td><span class="badge ${sb}">${FA.escapeHtml(h.status)}</span></td><td class="small text-muted">${FA.escapeHtml(h.marked_at_local || "—")}</td><td class="small text-muted">${FA.escapeHtml(h.marked_by || "—")}</td><td class="small text-muted">${FA.escapeHtml(h.correction_reason || "—")}</td></tr>`;
            }).join("");
            container.innerHTML = `
                <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                    <div><h3 class="fw-bold mb-1">${FA.escapeHtml(st.full_name)}</h3><p class="text-muted small mb-0">Enrollment No: <strong>${FA.escapeHtml(st.roll_number)}</strong> | Class: ${FA.escapeHtml(st.class_code || "")} (${FA.escapeHtml(st.department || "")})</p></div>
                    <div class="d-flex gap-2">
                        <button type="button" id="btnExportStudent" class="btn btn-success btn-sm"><i class="bi bi-file-earmark-excel me-1"></i>Export Student Excel</button>
                        <a href="/reports/student_list.html" class="btn btn-outline-secondary btn-sm">All Students</a>
                    </div>
                </div>
                <div class="row g-2 mb-3">
                    <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Eligible</div><div class="fs-5 fw-bold">${d.eligible_sessions}</div></div></div></div>
                    <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Present</div><div class="fs-5 fw-bold text-success">${d.present}</div></div></div></div>
                    <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Late</div><div class="fs-5 fw-bold text-warning">${d.late}</div></div></div></div>
                    <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Absent</div><div class="fs-5 fw-bold text-danger">${d.absent}</div></div></div></div>
                    <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Attendance %</div><div class="fs-5 fw-bold text-primary">${d.percentage}%</div></div></div></div>
                    <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Standing</div><div>${wBadge}</div></div></div></div>
                </div>
                <div class="card">
                    <div class="card-header">Finalized Session History (${(d.history || []).length})</div>
                    ${rows ? `<div class="table-responsive"><table class="table table-hover align-middle mb-0"><thead class="table-light"><tr><th>Session Date</th><th>Class</th><th>Subject</th><th>Status</th><th>Timestamp</th><th>Source</th><th>Manual Correction</th></tr></thead><tbody>${rows}</tbody></table></div>` : '<div class="card-body small text-muted">No finalized session history found for this student.</div>'}
                </div>`;
            document.getElementById("btnExportStudent").addEventListener("click", () => {
                FA.downloadExcel(`/api/reports/export/student/${studentId}`, `student_${st.roll_number}_history.xlsx`);
            });
        } catch (err) {
            FA.showFlash(err.message, "danger");
        }
    } else if (mode === "monthly") {
        document.getElementById("month").value = new Date().toISOString().slice(0, 7);
        function buildMonthlyParams() {
            const params = new URLSearchParams();
            ["month", "class_id", "subject_id"].forEach((k) => {
                const v = document.getElementById(k).value.trim();
                if (v) params.set(k, v);
            });
            return params;
        }
        async function loadMonthly() {
            const card = document.getElementById("monthlyReportCard");
            try {
                const data = await FA.apiFetch(`/api/reports/monthly?${buildMonthlyParams().toString()}`);
                (data.warnings || []).forEach((w) => FA.showFlash(w, "warning"));
                fillSelect("class_id", data.classes, (c) => c.class_code);
                fillSelect("subject_id", data.subjects, (s) => s.subject_code);
                document.getElementById("month").value = data.month_str;
                document.getElementById("monthlySubtitle").textContent = `Month-by-month summary for finalized sessions (${data.month_str})`;

                const rows = data.rows || [];
                if (rows.length === 0) {
                    card.innerHTML = `<div class="empty-state"><i class="bi bi-file-earmark-excel"></i><div class="fw-semibold text-dark mb-1">No finalized attendance records for ${FA.escapeHtml(data.month_str)}</div><p class="small mb-0">Select another month or finalize attendance sessions first.</p></div>`;
                    return;
                }
                const tbody = rows.map((r) => `<tr><td class="small">${FA.escapeHtml(r.month)}</td><td>${FA.escapeHtml(r.class_code)}</td><td>${FA.escapeHtml(r.subject_code)} — ${FA.escapeHtml(r.subject_name)}</td><td class="fw-semibold">${FA.escapeHtml(r.roll_number)}</td><td>${FA.escapeHtml(r.full_name)}</td><td class="text-success fw-medium">${r.present}</td><td class="text-warning fw-medium">${r.late}</td><td class="text-danger fw-medium">${r.absent}</td><td class="fw-bold">${r.percentage}%</td></tr>`).join("");
                card.innerHTML = `<div class="table-responsive"><table class="table table-hover align-middle mb-0"><thead class="table-light"><tr><th>Month</th><th>Class</th><th>Subject</th><th>Enrollment No.</th><th>Student Name</th><th>Present</th><th>Late</th><th>Absent</th><th>Attendance %</th></tr></thead><tbody>${tbody}</tbody></table></div>`;
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }
        document.getElementById("monthlyFilterForm").addEventListener("submit", (e) => {
            e.preventDefault();
            loadMonthly();
        });
        document.getElementById("btnExportMonthly").addEventListener("click", () => {
            FA.downloadExcel(`/api/reports/export/monthly?${buildMonthlyParams().toString()}`, `monthly_report_${document.getElementById("month").value}.xlsx`);
        });
        loadMonthly();
    }
});
