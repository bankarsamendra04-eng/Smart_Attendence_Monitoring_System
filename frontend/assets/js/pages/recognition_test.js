document.addEventListener("DOMContentLoaded", async () => {
    const ok = await FA.initShell("recognition_test", "Face Recognition Testing");
    if (!ok) return;

    try {
        const info = await FA.apiFetch("/api/recognition/test-info");
        document.getElementById("cfgEligible").textContent = info.eligible_count;
        document.getElementById("cfgThreshold").textContent = info.threshold;
        document.getElementById("cfgMargin").textContent = info.margin;
    } catch (err) {
        FA.showFlash(err.message, "danger");
    }

    const resultBody = document.getElementById("testResultBody");
    const resetBtn = document.getElementById("btnResetTest");
    const fileInput = document.getElementById("test_image");

    resetBtn.addEventListener("click", () => {
        fileInput.value = "";
        resetBtn.classList.add("d-none");
        resultBody.innerHTML = `<div class="empty-state"><i class="bi bi-image"></i><div class="fw-semibold text-dark mb-1">No test image submitted yet</div><p class="small mb-0">Upload a photograph to inspect YuNet face detection and SFace identity matching.</p></div>`;
    });

    document.getElementById("testRecognitionForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!fileInput.files || fileInput.files.length === 0) {
            FA.showFlash("Please select an image file to test.", "warning");
            return;
        }
        const fd = new FormData();
        fd.append("test_image", fileInput.files[0]);
        const btn = document.getElementById("btnRunTest");
        btn.disabled = true;
        try {
            const res = await FA.apiFetch("/api/recognition/test", { method: "POST", body: fd });
            resetBtn.classList.remove("d-none");
            const imgBlock = res.annotated_image_data_uri
                ? `<div class="mb-3 text-center bg-light border rounded p-2"><img src="${res.annotated_image_data_uri}" alt="Annotated recognition preview" class="img-fluid rounded" style="max-height: 360px;"></div>`
                : "";
            let tableBlock = "";
            if (res.face_count === 0) {
                tableBlock = `<div class="alert alert-warning mb-0"><i class="bi bi-exclamation-triangle me-1"></i>No face was detected in the uploaded image.</div>`;
            } else {
                const rows = (res.faces || []).map((f) => {
                    const badge = f.outcome === "MATCHED"
                        ? '<span class="badge text-bg-success">MATCHED</span>'
                        : (f.outcome === "AMBIGUOUS" ? '<span class="badge text-bg-warning">AMBIGUOUS</span>' : '<span class="badge text-bg-danger">UNKNOWN</span>');
                    const stu = f.outcome === "MATCHED"
                        ? `<div class="fw-medium">${FA.escapeHtml(f.full_name)}</div><div class="small text-muted">${FA.escapeHtml(f.roll_number)}</div>`
                        : '<span class="text-muted">—</span>';
                    const sim = f.similarity_score !== null && f.similarity_score !== undefined ? Number(f.similarity_score).toFixed(3) : "—";
                    return `<tr><td class="fw-semibold">#${f.face_index}</td><td>${badge}</td><td>${stu}</td><td>${sim}</td><td class="small text-muted">${FA.escapeHtml(f.reason)}</td></tr>`;
                }).join("");
                tableBlock = `<div class="table-responsive"><table class="table table-sm table-hover align-middle mb-0"><thead class="table-light"><tr><th>Face</th><th>Outcome</th><th>Matched Student</th><th>Similarity</th><th>Details</th></tr></thead><tbody>${rows}</tbody></table></div>`;
            }
            resultBody.innerHTML = `<div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-3"><div><span class="badge text-bg-dark">Detected Faces: ${res.face_count}</span> <span class="badge text-bg-light border text-muted">Eligible Students: ${res.eligible_student_count}</span></div></div>${imgBlock}${tableBlock}`;
        } catch (err) {
            FA.showFlash(err.message, "danger");
        } finally {
            btn.disabled = false;
        }
    });
});
