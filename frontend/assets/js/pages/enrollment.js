document.addEventListener("DOMContentLoaded", async () => {
    const pageEl = document.getElementById("pageContent");
    const mode = pageEl?.dataset.page || "index";
    const ok = await FA.initShell("enrollment", mode === "detail" ? "Student Enrollment Details" : "Biometric Enrollment");
    if (!ok) return;

    if (mode === "index") {
        const card = document.getElementById("enrollmentTableCard");
        try {
            const data = await FA.apiFetch("/api/enrollment");
            const rows = data.rows || [];
            if (rows.length === 0) {
                card.innerHTML = `<div class="empty-state"><i class="bi bi-person-bounding-box"></i><div class="fw-semibold text-dark mb-1">No students registered</div><p class="small mb-3">Register students before enrolling facial biometrics.</p><a href="/students/form.html" class="btn btn-primary btn-sm">Add Student</a></div>`;
                return;
            }
            const tbody = rows.map((r) => {
                const st = r.meta ? r.meta.enrollment_status : "NOT_ENROLLED";
                const badgeMap = {
                    ENROLLED: "text-bg-success",
                    PARTIAL: "text-bg-info",
                    CONSENT_REQUIRED: "text-bg-warning",
                    FAILED: "text-bg-danger",
                    DELETED: "text-bg-secondary",
                };
                const badge = badgeMap[st] || "text-bg-light border text-dark";
                return `
                <tr>
                    <td class="fw-semibold">${FA.escapeHtml(r.student.roll_number)}</td>
                    <td>${FA.escapeHtml(r.student.full_name)}</td>
                    <td>${FA.escapeHtml(r.student.class_code || "—")}</td>
                    <td>${r.student.consent_given ? '<span class="badge text-bg-success">Consented</span>' : '<span class="badge text-bg-warning">Required</span>'}</td>
                    <td>${r.raw_count}</td>
                    <td>${r.embedding_count}</td>
                    <td><span class="badge ${badge}">${FA.escapeHtml(st)}</span></td>
                    <td class="text-end"><a href="/enrollment/detail.html?id=${r.student.id}" class="btn btn-sm btn-outline-primary">Manage</a></td>
                </tr>`;
            }).join("");
            card.innerHTML = `
                <div class="table-responsive">
                    <table class="table table-hover align-middle mb-0">
                        <thead class="table-light"><tr><th>Roll No.</th><th>Student Name</th><th>Class</th><th>Consent</th><th>Raw Photos</th><th>Embeddings</th><th>Status</th><th class="text-end">Manage</th></tr></thead>
                        <tbody>${tbody}</tbody>
                    </table>
                </div>`;
        } catch (err) {
            FA.showFlash(err.message, "danger");
        }
    } else if (mode === "detail") {
        const studentId = FA.getParam("id");
        const container = document.getElementById("enrollmentDetailContainer");

        async function loadDetail() {
            try {
                const data = await FA.apiFetch(`/api/enrollment/${studentId}`);
                const s = data.student;
                const meta = data.meta;
                const rawImages = data.raw_images || [];

                const consentBlock = s.consent_given
                    ? `<p class="mb-2"><span class="badge text-bg-success me-2">Informed Consent Recorded</span><span class="small text-muted">${FA.escapeHtml(s.consent_timestamp || "")}</span></p>
                       <p class="small text-muted mb-3">Temporary raw images are deleted by default after embedding verification. You can withdraw consent and purge all stored embeddings at any time.</p>`
                    : `<p class="mb-2"><span class="badge text-bg-warning">Consent Required</span></p>
                       <p class="small text-muted mb-3">Biometric embeddings cannot be generated until informed consent is recorded. Students who do not consent will use manual attendance marking.</p>
                       <button type="button" id="btnRecordConsent" class="btn btn-success btn-sm"><i class="bi bi-check-circle me-1"></i>Record Informed Consent</button>`;

                const notesCard = meta && meta.processing_notes
                    ? `<div class="card"><div class="card-header">Validation &amp; Processing Report</div><div class="card-body"><pre class="mb-0 small text-dark" style="white-space: pre-wrap;">${FA.escapeHtml(meta.processing_notes)}</pre></div></div>`
                    : "";

                container.innerHTML = `
                    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                        <div>
                            <h3 class="fw-bold mb-1">${FA.escapeHtml(s.full_name)}</h3>
                            <p class="text-muted small mb-0">Enrollment No: <strong>${FA.escapeHtml(s.roll_number)}</strong> | Class: ${FA.escapeHtml(s.class_code || "")} (${FA.escapeHtml(s.department || "")})</p>
                        </div>
                        <a href="/enrollment/index.html" class="btn btn-outline-secondary btn-sm">Back to Enrollment</a>
                    </div>
                    <div class="row g-3 mb-3">
                        <div class="col-md-6"><div class="card h-100"><div class="card-header">Consent &amp; Privacy Status</div><div class="card-body">${consentBlock}</div></div></div>
                        <div class="col-md-6"><div class="card h-100"><div class="card-header">Enrollment Summary</div><div class="card-body">
                            <ul class="list-group list-group-flush">
                                <li class="list-group-item d-flex justify-content-between px-0"><span class="text-muted small">Raw Dataset Folder</span><span class="small fw-medium">${data.folder_exists ? `Ready (${rawImages.length} files)` : "Not created"}</span></li>
                                <li class="list-group-item d-flex justify-content-between px-0"><span class="text-muted small">Stored SFace Embeddings</span><span class="fw-semibold">${data.embedding_count}</span></li>
                                <li class="list-group-item d-flex justify-content-between px-0"><span class="text-muted small">Last Run (Accepted / Rejected)</span><span class="small fw-medium">${meta ? meta.accepted_count : 0} / ${meta ? meta.rejected_count : 0}</span></li>
                                <li class="list-group-item d-flex justify-content-between px-0"><span class="text-muted small">Enrollment Status</span><span class="fw-semibold">${FA.escapeHtml(meta ? meta.enrollment_status : "NOT_ENROLLED")}</span></li>
                            </ul>
                        </div></div></div>
                    </div>
                    <div class="row g-3 mb-3">
                        <div class="col-lg-6"><div class="card h-100"><div class="card-header">Upload Photographs to Raw Folder</div><div class="card-body">
                            <form id="uploadForm">
                                <div class="mb-3"><label for="photos" class="form-label small">Select images (.webp, .jpg, .png)</label><input class="form-control form-control-sm" type="file" id="photos" name="photos" multiple accept=".webp,.jpg,.jpeg,.png"></div>
                                <button type="submit" id="btnUpload" class="btn btn-outline-primary btn-sm"><i class="bi bi-upload me-1"></i>Upload to Raw Folder</button>
                            </form>
                            ${rawImages.length ? `<div class="mt-3 small text-muted">Pending files: ${FA.escapeHtml(rawImages.join(", "))}</div>` : ""}
                        </div></div></div>
                        <div class="col-lg-6"><div class="card h-100"><div class="card-header">Enrollment Actions</div><div class="card-body d-flex flex-wrap gap-2 align-items-start">
                            <button type="button" id="btnProcess" class="btn btn-primary btn-sm"><i class="bi bi-cpu me-1"></i>Process Enrollment</button>
                            <button type="button" id="btnReenroll" class="btn btn-outline-secondary btn-sm"><i class="bi bi-arrow-repeat me-1"></i>Re-enroll</button>
                            <button type="button" id="btnDeleteEmb" class="btn btn-outline-danger btn-sm"><i class="bi bi-trash me-1"></i>Delete Embeddings</button>
                        </div></div></div>
                    </div>
                    ${notesCard}`;

                const consentBtn = document.getElementById("btnRecordConsent");
                if (consentBtn) {
                    consentBtn.addEventListener("click", async () => {
                        try {
                            const res = await FA.apiFetch(`/api/enrollment/${studentId}/consent`, { method: "POST" });
                            FA.showFlash(res.message, "success");
                            loadDetail();
                        } catch (err) {
                            FA.showFlash(err.message, "danger");
                        }
                    });
                }

                document.getElementById("uploadForm").addEventListener("submit", async (e) => {
                    e.preventDefault();
                    const input = document.getElementById("photos");
                    if (!input.files || input.files.length === 0) {
                        FA.showFlash("Please select at least one image file to upload.", "warning");
                        return;
                    }
                    const fd = new FormData();
                    Array.from(input.files).forEach((f) => fd.append("photos", f));
                    const btn = document.getElementById("btnUpload");
                    btn.disabled = true;
                    try {
                        const res = await FA.apiFetch(`/api/enrollment/${studentId}/upload`, { method: "POST", body: fd });
                        FA.showFlash(res.message, "success");
                        loadDetail();
                    } catch (err) {
                        FA.showFlash(err.message, "danger");
                        btn.disabled = false;
                    }
                });

                async function runProcess(force) {
                    try {
                        const res = await FA.apiFetch(`/api/enrollment/${studentId}/process`, {
                            method: "POST",
                            body: JSON.stringify({ force_reenroll: force }),
                        });
                        FA.showFlash(res.message, res.accepted_count > 0 ? "success" : "info");
                        loadDetail();
                    } catch (err) {
                        FA.showFlash(err.message, "warning");
                        loadDetail();
                    }
                }
                document.getElementById("btnProcess").addEventListener("click", () => runProcess(false));
                document.getElementById("btnReenroll").addEventListener("click", () => runProcess(true));
                document.getElementById("btnDeleteEmb").addEventListener("click", () => {
                    FA.askConfirm(`Withdraw consent and permanently delete all biometric embeddings for '${s.full_name}'?`, async () => {
                        try {
                            const res = await FA.apiFetch(`/api/enrollment/${studentId}/embeddings`, { method: "DELETE" });
                            FA.showFlash(res.message, "info");
                            loadDetail();
                        } catch (err) {
                            FA.showFlash(err.message, "danger");
                        }
                    });
                });
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }
        loadDetail();
    }
});
