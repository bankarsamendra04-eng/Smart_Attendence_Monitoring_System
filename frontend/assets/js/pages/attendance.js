document.addEventListener("DOMContentLoaded", async () => {
    const pageEl = document.getElementById("pageContent");
    const mode = pageEl?.dataset.page || "index";
    const ok = await FA.initShell("attendance", mode === "detail" ? "Attendance Session Monitor" : "Attendance Sessions");
    if (!ok) return;

    if (mode === "index") {
        let classSubjectsMap = {};
        let dropdownsLoaded = false;

        function populateSubjects() {
            const cid = document.getElementById("create_class_id").value;
            const subSel = document.getElementById("create_subject_id");
            const items = classSubjectsMap[cid] || [];
            subSel.innerHTML = "";
            if (!cid) {
                subSel.innerHTML = '<option value="">Select Class First...</option>';
                return;
            }
            if (items.length === 0) {
                subSel.innerHTML = '<option value="">No subjects assigned to this class</option>';
                return;
            }
            items.forEach((item) => {
                const opt = document.createElement("option");
                opt.value = String(item.id);
                opt.textContent = `${item.code} — ${item.name}`;
                subSel.appendChild(opt);
            });
        }

        async function loadSessions() {
            const cid = document.getElementById("filter_class_id").value;
            const sid = document.getElementById("filter_subject_id").value;
            const params = new URLSearchParams({ class_id: cid, subject_id: sid });
            const card = document.getElementById("sessionsTableCard");

            try {
                const data = await FA.apiFetch(`/api/attendance/sessions?${params.toString()}`);
                classSubjectsMap = data.class_subjects_map || {};
                if (!dropdownsLoaded) {
                    document.getElementById("late_threshold_minutes").value = data.default_late_minutes ?? 15;
                    const c1 = document.getElementById("create_class_id");
                    const c2 = document.getElementById("filter_class_id");
                    (data.classes || []).forEach((c) => {
                        const label = `${c.class_code} — ${c.class_name}`;
                        c1.add(new Option(label, String(c.id)));
                        c2.add(new Option(label, String(c.id)));
                    });
                    const s2 = document.getElementById("filter_subject_id");
                    (data.subjects || []).forEach((s) => {
                        s2.add(new Option(`${s.subject_code} — ${s.subject_name}`, String(s.id)));
                    });
                    c1.addEventListener("change", populateSubjects);
                    dropdownsLoaded = true;
                }

                const rows = data.session_rows || [];
                if (rows.length === 0) {
                    card.innerHTML = `<div class="empty-state"><i class="bi bi-calendar2-check"></i><div class="fw-semibold text-dark mb-1">No attendance sessions found</div><p class="small mb-0">Create a new attendance session using the form above.</p></div>`;
                    return;
                }

                const tbody = rows.map((row) => {
                    const s = row.session;
                    const sm = row.summary;
                    const badge = s.status === "ACTIVE" ? "text-bg-success" : (s.status === "CREATED" ? "text-bg-warning" : "text-bg-secondary");
                    return `
                    <tr>
                        <td class="fw-semibold">#${s.id}</td>
                        <td class="small">${FA.escapeHtml(s.session_date)}</td>
                        <td>${FA.escapeHtml(s.class_code)}</td>
                        <td>${FA.escapeHtml(s.subject_code)} — ${FA.escapeHtml(s.subject_name)}</td>
                        <td><span class="badge ${badge}">${FA.escapeHtml(s.status)}</span></td>
                        <td class="small">
                            <span class="text-success fw-semibold">${sm.present}</span> /
                            <span class="text-warning fw-semibold">${sm.late}</span> /
                            <span class="text-danger fw-semibold">${sm.absent}</span>
                            <span class="text-muted">(of ${sm.total_eligible})</span>
                        </td>
                        <td class="fw-semibold">${sm.attendance_percentage}%</td>
                        <td class="text-end"><a href="/attendance/session_detail.html?id=${s.id}" class="btn btn-sm btn-outline-primary">Open</a></td>
                    </tr>`;
                }).join("");

                card.innerHTML = `
                    <div class="table-responsive">
                        <table class="table table-hover align-middle mb-0">
                            <thead class="table-light"><tr><th>ID</th><th>Date</th><th>Class</th><th>Subject</th><th>Status</th><th>P / L / A</th><th>Attendance %</th><th class="text-end">Action</th></tr></thead>
                            <tbody>${tbody}</tbody>
                        </table>
                    </div>`;
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }

        document.getElementById("createSessionForm").addEventListener("submit", async (e) => {
            e.preventDefault();
            try {
                const res = await FA.apiFetch("/api/attendance/sessions", {
                    method: "POST",
                    body: JSON.stringify({
                        class_id: document.getElementById("create_class_id").value,
                        subject_id: document.getElementById("create_subject_id").value,
                        late_threshold_minutes: document.getElementById("late_threshold_minutes").value,
                    }),
                });
                FA.queueFlash(res.message, "success");
                window.location.href = `/attendance/session_detail.html?id=${res.session_id}`;
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        });

        document.getElementById("filterSessionForm").addEventListener("submit", (e) => {
            e.preventDefault();
            loadSessions();
        });
        document.getElementById("btnResetSessionFilters").addEventListener("click", () => {
            document.getElementById("filter_class_id").value = "";
            document.getElementById("filter_subject_id").value = "";
            loadSessions();
        });
        loadSessions();
    } else if (mode === "detail") {
        const sessionId = FA.getParam("id");
        const container = document.getElementById("sessionDetailContainer");
        let searchQuery = "";
        let liveSessionId = crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : String(Date.now()) + "000000000000";

        async function loadSessionDetail() {
            try {
                const qs = searchQuery ? `?q=${encodeURIComponent(searchQuery)}` : "";
                const data = await FA.apiFetch(`/api/attendance/sessions/${sessionId}${qs}`);
                const s = data.session;
                const sm = data.summary;
                const roster = data.roster_rows || [];
                const audits = data.audit_logs || [];
                const lc = data.live_config || {};

                const statusBadge = s.status === "ACTIVE" ? "text-bg-success" : (s.status === "CREATED" ? "text-bg-warning" : "text-bg-secondary");
                let actionBtns = "";
                if (s.status === "CREATED") {
                    actionBtns += `<button type="button" id="btnStartSession" class="btn btn-success btn-sm"><i class="bi bi-play-circle me-1"></i>Start Session</button>`;
                } else if (s.status === "ACTIVE") {
                    actionBtns += `<button type="button" id="btnFinalizeSession" class="btn btn-danger btn-sm"><i class="bi bi-lock-fill me-1"></i>Finalize Attendance</button>`;
                }
                actionBtns += `<button type="button" id="btnExportSession" class="btn btn-outline-success btn-sm"><i class="bi bi-file-earmark-excel me-1"></i>Export Excel</button>`;
                actionBtns += `<a href="/attendance/index.html" class="btn btn-outline-secondary btn-sm">All Sessions</a>`;

                const liveBlock = s.status === "ACTIVE" ? `
                    <div id="cameraErrorAlert" class="alert alert-danger d-none" role="alert"></div>
                    <div class="row g-3 mb-4" id="liveWorkspace" data-session-id="${liveSessionId}" data-attendance-session-id="${s.id}" data-interval-ms="${lc.frame_interval_ms || 500}" data-max-dim="${lc.max_frame_dim || 640}">
                        <div class="col-lg-7">
                            <div class="card">
                                <div class="card-header d-flex justify-content-between align-items-center">
                                    <span>Live Attendance Camera</span>
                                    <span id="cameraStatusBadge" class="badge text-bg-secondary">Camera Stopped</span>
                                </div>
                                <div class="card-body">
                                    <div class="position-relative bg-dark rounded overflow-hidden d-flex align-items-center justify-content-center" style="min-height: 260px;">
                                        <video id="liveVideo" class="w-100 d-none" autoplay playsinline muted style="max-height: 360px; object-fit: contain;"></video>
                                        <canvas id="overlayCanvas" class="position-absolute top-0 start-0 w-100 h-100 d-none" style="pointer-events: none;"></canvas>
                                        <div id="cameraStoppedPlaceholder" class="text-center text-light p-4">
                                            <i class="bi bi-camera-video-off fs-2 text-secondary d-block mb-2"></i>
                                            <div class="small">Click <strong>Start Camera</strong> to begin automatic attendance capture.</div>
                                        </div>
                                    </div>
                                    <div class="d-flex flex-wrap gap-2 mt-3">
                                        <button type="button" id="btnStartCamera" class="btn btn-primary btn-sm"><i class="bi bi-play-fill me-1"></i>Start Camera</button>
                                        <button type="button" id="btnPauseCamera" class="btn btn-outline-warning btn-sm" disabled><i class="bi bi-pause-fill me-1"></i>Pause</button>
                                        <button type="button" id="btnResumeCamera" class="btn btn-outline-success btn-sm d-none"><i class="bi bi-play-circle me-1"></i>Resume</button>
                                        <button type="button" id="btnStopCamera" class="btn btn-outline-danger btn-sm" disabled><i class="bi bi-stop-fill me-1"></i>Stop Camera</button>
                                    </div>
                                </div>
                            </div>
                        </div>
                        <div class="col-lg-5">
                            <div class="card mb-3">
                                <div class="card-header">Live Recognition &amp; Attendance Feed</div>
                                <div class="card-body">
                                    <div class="small d-flex justify-content-between mb-2">
                                        <span>Detected: <strong id="statFaceCount">0</strong> | Confirmed: <strong id="statConfirmed">0</strong> | Pending: <strong id="statPending">0</strong></span>
                                        <span id="statLastStatus" class="text-muted">Idle</span>
                                    </div>
                                    <span id="statUnknown" class="d-none">0</span>
                                    <span id="statAmbiguous" class="d-none">0</span>
                                    <div id="confirmedListContainer" class="mb-2"><p class="text-muted small mb-0">No confirmed identities yet.</p></div>
                                    <div id="attendanceEventFeed" class="mt-2" style="max-height: 150px; overflow-y: auto;"></div>
                                </div>
                            </div>
                        </div>
                    </div>` : "";

                const rosterHtml = roster.length ? roster.map((item) => {
                    const rec = item.record;
                    let statusHtml = '<span class="badge text-bg-light border text-muted">PENDING</span>';
                    if (rec) {
                        const bMap = { PRESENT: "text-bg-success", LATE: "text-bg-warning", ABSENT: "text-bg-danger" };
                        statusHtml = `<span class="badge ${bMap[rec.status] || "text-bg-info"}">${FA.escapeHtml(rec.status)}</span>`;
                    }
                    const currentSt = rec ? rec.status : "PRESENT";
                    const correctCell = s.status !== "CREATED" ? `
                        <form class="d-flex gap-1 manual-correct-form" data-student-id="${item.student_id}">
                            <select name="status" class="form-select form-select-sm" style="width:110px">
                                ${["PRESENT", "LATE", "ABSENT", "EXCUSED"].map((st) => `<option value="${st}" ${currentSt === st ? "selected" : ""}>${st}</option>`).join("")}
                            </select>
                            <input type="text" name="reason" class="form-control form-control-sm" style="width:160px" placeholder="Reason *" required>
                            <button type="submit" class="btn btn-sm btn-outline-primary">Save</button>
                        </form>` : '<span class="text-muted small">Start session first</span>';
                    return `
                        <tr>
                            <td class="fw-semibold">${FA.escapeHtml(item.roll_number)}</td>
                            <td>${FA.escapeHtml(item.full_name)}</td>
                            <td>${statusHtml}</td>
                            <td class="small text-muted">${rec ? FA.escapeHtml(rec.marked_by) : "—"}</td>
                            <td class="small text-muted">${rec ? FA.escapeHtml(rec.marked_at_local) : "—"}</td>
                            <td>${correctCell}</td>
                        </tr>`;
                }).join("") : '<tr><td colspan="6" class="text-center text-muted py-3">No active students in this class roster.</td></tr>';

                const auditHtml = audits.length ? `
                    <div class="table-responsive"><table class="table table-sm align-middle mb-0">
                        <thead class="table-light"><tr><th>Time (${FA.escapeHtml(data.timezone)})</th><th>Student</th><th>Change</th><th>Reason</th><th>Admin</th></tr></thead>
                        <tbody>${audits.map((l) => `<tr><td class="small text-muted">${FA.escapeHtml(l.changed_at_local)}</td><td class="small fw-medium">${FA.escapeHtml(l.student_roll)} — ${FA.escapeHtml(l.student_name)}</td><td class="small">${FA.escapeHtml(l.previous_status || "NONE")} &rarr; <strong>${FA.escapeHtml(l.new_status)}</strong></td><td class="small">${FA.escapeHtml(l.reason)}</td><td class="small text-muted">${FA.escapeHtml(l.admin_username || "—")}</td></tr>`).join("")}</tbody>
                    </table></div>` : '<div class="card-body small text-muted">No manual corrections recorded for this session.</div>';

                container.innerHTML = `
                    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                        <div>
                            <div class="d-flex align-items-center gap-2">
                                <h3 class="fw-bold mb-0">Session #${s.id}</h3>
                                <span class="badge ${statusBadge}">${FA.escapeHtml(s.status)}</span>
                            </div>
                            <p class="text-muted small mb-0">${FA.escapeHtml(s.class_code)} — ${FA.escapeHtml(s.subject_code)} (${FA.escapeHtml(s.subject_name)}) | Date: ${FA.escapeHtml(s.session_date)} | Late after: ${s.late_threshold_minutes} min</p>
                        </div>
                        <div class="d-flex flex-wrap gap-2">${actionBtns}</div>
                    </div>
                    <div class="row g-2 mb-3">
                        <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Eligible</div><div class="fs-5 fw-bold">${sm.total_eligible}</div></div></div></div>
                        <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Present</div><div class="fs-5 fw-bold text-success" id="attPresentCount">${sm.present}</div></div></div></div>
                        <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Late</div><div class="fs-5 fw-bold text-warning" id="attLateCount">${sm.late}</div></div></div></div>
                        <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Absent</div><div class="fs-5 fw-bold text-danger" id="attAbsentCount">${sm.absent}</div></div></div></div>
                        <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Pending</div><div class="fs-5 fw-bold text-secondary" id="attPendingCount">${sm.pending}</div></div></div></div>
                        <div class="col-6 col-md-2"><div class="card"><div class="card-body py-2"><div class="text-muted small">Attendance %</div><div class="fs-5 fw-bold" id="attPct">${sm.attendance_percentage}%</div></div></div></div>
                    </div>
                    ${liveBlock}
                    <div class="card mb-4">
                        <div class="card-header d-flex flex-wrap justify-content-between align-items-center gap-2">
                            <span>Class Roster &amp; Attendance (${roster.length})</span>
                            <form id="rosterSearchForm" class="d-flex gap-2">
                                <input type="text" class="form-control form-control-sm" id="rosterSearchInput" value="${FA.escapeHtml(searchQuery)}" placeholder="Search student...">
                                <button type="submit" class="btn btn-sm btn-outline-dark">Search</button>
                            </form>
                        </div>
                        <div class="table-responsive"><table class="table table-hover align-middle mb-0"><thead class="table-light"><tr><th>Roll No.</th><th>Student Name</th><th>Status</th><th>Source</th><th>Marked At</th><th>Manual Correction</th></tr></thead><tbody>${rosterHtml}</tbody></table></div>
                    </div>
                    <div class="card"><div class="card-header">Manual Correction Audit Trail (${audits.length})</div>${auditHtml}</div>`;

                const startBtn = document.getElementById("btnStartSession");
                if (startBtn) {
                    startBtn.addEventListener("click", async () => {
                        try {
                            const res = await FA.apiFetch(`/api/attendance/sessions/${sessionId}/start`, { method: "POST" });
                            FA.showFlash(res.message, "success");
                            loadSessionDetail();
                        } catch (err) {
                            FA.showFlash(err.message, "danger");
                        }
                    });
                }

                const finBtn = document.getElementById("btnFinalizeSession");
                if (finBtn) {
                    finBtn.addEventListener("click", () => {
                        FA.askConfirm("Finalize this session and mark all remaining unmarked students as ABSENT?", async () => {
                            try {
                                const res = await FA.apiFetch(`/api/attendance/sessions/${sessionId}/finalize`, {
                                    method: "POST",
                                    body: JSON.stringify({ live_session_id: liveSessionId }),
                                });
                                FA.showFlash(res.message, "info");
                                loadSessionDetail();
                            } catch (err) {
                                FA.showFlash(err.message, "danger");
                            }
                        });
                    });
                }

                document.getElementById("btnExportSession").addEventListener("click", () => {
                    FA.downloadExcel(`/api/reports/export/session/${sessionId}`, `session_${sessionId}.xlsx`);
                });

                document.getElementById("rosterSearchForm").addEventListener("submit", (e) => {
                    e.preventDefault();
                    searchQuery = document.getElementById("rosterSearchInput").value.trim();
                    loadSessionDetail();
                });

                container.querySelectorAll(".manual-correct-form").forEach((form) => {
                    form.addEventListener("submit", async (e) => {
                        e.preventDefault();
                        const student_id = form.dataset.studentId;
                        const status = form.querySelector('select[name="status"]').value;
                        const reason = form.querySelector('input[name="reason"]').value.trim();
                        try {
                            const res = await FA.apiFetch(`/api/attendance/sessions/${sessionId}/manual-correct`, {
                                method: "POST",
                                body: JSON.stringify({ student_id, status, reason }),
                            });
                            FA.showFlash(res.message, "success");
                            loadSessionDetail();
                        } catch (err) {
                            FA.showFlash(err.message, "danger");
                        }
                    });
                });

                if (s.status === "ACTIVE" && window.initLiveRecognitionWorkspace) {
                    window.initLiveRecognitionWorkspace({
                        attendanceSessionId: String(s.id),
                        frameIntervalMs: lc.frame_interval_ms,
                        maxFrameDim: lc.max_frame_dim,
                    });
                }
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }
        loadSessionDetail();
    }
});
