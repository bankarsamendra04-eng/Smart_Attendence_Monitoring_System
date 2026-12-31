document.addEventListener("DOMContentLoaded", async () => {
    const pageEl = document.getElementById("pageContent");
    const mode = pageEl?.dataset.page || "list";
    const ok = await FA.initShell("students", mode === "detail" ? "Student Profile" : "Students Directory");
    if (!ok) return;

    if (mode === "list") {
        let classesLoaded = false;
        async function loadStudents() {
            const q = document.getElementById("q").value.trim();
            const class_id = document.getElementById("class_id").value;
            const status = document.getElementById("status").value;
            const params = new URLSearchParams({ q, class_id, status });
            const card = document.getElementById("studentsTableCard");
            try {
                const data = await FA.apiFetch(`/api/students?${params.toString()}`);
                if (!classesLoaded) {
                    const clsSel = document.getElementById("class_id");
                    (data.classes || []).forEach((c) => {
                        const opt = document.createElement("option");
                        opt.value = String(c.id);
                        opt.textContent = `${c.class_code} — ${c.class_name}`;
                        clsSel.appendChild(opt);
                    });
                    classesLoaded = true;
                }
                const students = data.students || [];
                if (students.length === 0) {
                    card.innerHTML = `<div class="empty-state"><i class="bi bi-people"></i><div class="fw-semibold text-dark mb-1">No students found</div><p class="small mb-3">Adjust your search filters or register a new student.</p><a href="/students/form.html" class="btn btn-primary btn-sm">Add Student</a></div>`;
                    return;
                }
                const rows = students.map((s) => `
                    <tr>
                        <td><a href="/students/detail.html?id=${s.id}" class="fw-semibold text-decoration-none">${FA.escapeHtml(s.roll_number)}</a></td>
                        <td>${FA.escapeHtml(s.full_name)}</td>
                        <td>${FA.escapeHtml(s.class_code || "—")}</td>
                        <td>${s.is_active ? '<span class="badge text-bg-success">Active</span>' : '<span class="badge text-bg-secondary">Inactive</span>'}</td>
                        <td><a href="/enrollment/detail.html?id=${s.id}" class="text-decoration-none small">${FA.escapeHtml(s.enrollment_status)} (${s.embedding_count})</a></td>
                        <td class="text-end text-nowrap">
                            <a href="/students/detail.html?id=${s.id}" class="btn btn-sm btn-outline-secondary">View</a>
                            <a href="/students/form.html?id=${s.id}" class="btn btn-sm btn-outline-primary">Edit</a>
                            <button type="button" class="btn btn-sm btn-outline-warning btn-toggle" data-id="${s.id}">${s.is_active ? "Deactivate" : "Activate"}</button>
                        </td>
                    </tr>`).join("");
                card.innerHTML = `
                    <div class="table-responsive">
                        <table class="table table-hover align-middle mb-0">
                            <thead class="table-light"><tr><th>Roll No.</th><th>Full Name</th><th>Class</th><th>Status</th><th>Biometric</th><th class="text-end">Actions</th></tr></thead>
                            <tbody>${rows}</tbody>
                        </table>
                    </div>`;
                card.querySelectorAll(".btn-toggle").forEach((btn) => {
                    btn.addEventListener("click", async () => {
                        try {
                            const res = await FA.apiFetch(`/api/students/${btn.dataset.id}/toggle-status`, { method: "POST" });
                            FA.showFlash(res.message, "info");
                            loadStudents();
                        } catch (err) {
                            FA.showFlash(err.message, "danger");
                        }
                    });
                });
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }
        document.getElementById("filterForm").addEventListener("submit", (e) => {
            e.preventDefault();
            loadStudents();
        });
        document.getElementById("btnResetFilters").addEventListener("click", () => {
            document.getElementById("q").value = "";
            document.getElementById("class_id").value = "";
            document.getElementById("status").value = "all";
            loadStudents();
        });
        loadStudents();
    } else if (mode === "form") {
        const studentId = FA.getParam("id");
        const isEdit = Boolean(studentId);
        const clsSel = document.getElementById("class_id");
        document.getElementById("enrollment_date").value = new Date().toISOString().slice(0, 10);

        try {
            const clsData = await FA.apiFetch("/api/classes");
            (clsData.classes || []).filter((c) => isEdit || c.is_active).forEach((c) => {
                const opt = document.createElement("option");
                opt.value = String(c.id);
                opt.textContent = `${c.class_code} — ${c.class_name}`;
                clsSel.appendChild(opt);
            });
        } catch (err) {
            FA.showFlash(err.message, "danger");
        }

        if (isEdit) {
            document.getElementById("formHeading").textContent = "Edit Student";
            document.getElementById("btnSubmit").textContent = "Save Changes";
            document.getElementById("activeToggleGroup").classList.remove("d-none");
            try {
                const data = await FA.apiFetch(`/api/students/${studentId}`);
                const s = data.student;
                document.getElementById("roll_number").value = s.roll_number;
                document.getElementById("full_name").value = s.full_name;
                document.getElementById("email").value = s.email || "";
                document.getElementById("phone").value = s.phone || "";
                document.getElementById("class_id").value = String(s.class_id);
                document.getElementById("enrollment_date").value = s.enrollment_date || "";
                document.getElementById("is_active").checked = Boolean(s.is_active);
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }

        document.getElementById("studentForm").addEventListener("submit", async (e) => {
            e.preventDefault();
            const payload = {
                roll_number: document.getElementById("roll_number").value.trim(),
                full_name: document.getElementById("full_name").value.trim(),
                email: document.getElementById("email").value.trim(),
                phone: document.getElementById("phone").value.trim(),
                class_id: document.getElementById("class_id").value,
                enrollment_date: document.getElementById("enrollment_date").value,
                is_active: document.getElementById("is_active").checked,
            };
            try {
                const res = await FA.apiFetch(isEdit ? `/api/students/${studentId}` : "/api/students", {
                    method: isEdit ? "PUT" : "POST",
                    body: JSON.stringify(payload),
                });
                FA.queueFlash(res.message, "success");
                window.location.href = isEdit ? `/students/detail.html?id=${studentId}` : "/students/list.html";
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        });
    } else if (mode === "detail") {
        const studentId = FA.getParam("id");
        const container = document.getElementById("studentDetailContainer");
        async function loadDetail() {
            try {
                const data = await FA.apiFetch(`/api/students/${studentId}`);
                const s = data.student;
                container.innerHTML = `
                    <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                        <div>
                            <h3 class="fw-bold mb-1">${FA.escapeHtml(s.full_name)}</h3>
                            <p class="text-muted small mb-0">Enrollment No: <strong>${FA.escapeHtml(s.roll_number)}</strong></p>
                        </div>
                        <div class="d-flex gap-2">
                            <a href="/students/form.html?id=${s.id}" class="btn btn-outline-primary btn-sm">Edit</a>
                            <a href="/enrollment/detail.html?id=${s.id}" class="btn btn-outline-success btn-sm">Biometric Enrollment</a>
                            <a href="/students/list.html" class="btn btn-outline-secondary btn-sm">Back</a>
                        </div>
                    </div>
                    <div class="card mb-3">
                        <div class="card-body">
                            <div class="row g-3 small">
                                <div class="col-md-4"><span class="text-muted d-block">Class</span><a href="/classes/detail.html?id=${s.class_id}" class="fw-semibold text-decoration-none">${FA.escapeHtml(s.class_code)} — ${FA.escapeHtml(s.class_name)}</a></div>
                                <div class="col-md-4"><span class="text-muted d-block">Email</span><span class="fw-medium">${FA.escapeHtml(s.email || "—")}</span></div>
                                <div class="col-md-4"><span class="text-muted d-block">Phone</span><span class="fw-medium">${FA.escapeHtml(s.phone || "—")}</span></div>
                                <div class="col-md-4"><span class="text-muted d-block">Enrollment Date</span><span class="fw-medium">${FA.escapeHtml(s.enrollment_date || "—")}</span></div>
                                <div class="col-md-4"><span class="text-muted d-block">Account Status</span>${s.is_active ? '<span class="badge text-bg-success">Active</span>' : '<span class="badge text-bg-secondary">Inactive</span>'}</div>
                                <div class="col-md-4"><span class="text-muted d-block">Biometric Status</span><span class="fw-medium">${FA.escapeHtml(s.enrollment_status)} (${s.embedding_count} embeddings)</span></div>
                            </div>
                        </div>
                    </div>
                    <div class="d-flex gap-2">
                        <button type="button" id="btnToggle" class="btn btn-outline-warning btn-sm">${s.is_active ? "Deactivate Student" : "Activate Student"}</button>
                        <button type="button" id="btnDelete" class="btn btn-outline-danger btn-sm">Delete Student</button>
                    </div>`;
                document.getElementById("btnToggle").addEventListener("click", async () => {
                    try {
                        const res = await FA.apiFetch(`/api/students/${s.id}/toggle-status`, { method: "POST" });
                        FA.showFlash(res.message, "info");
                        loadDetail();
                    } catch (err) {
                        FA.showFlash(err.message, "danger");
                    }
                });
                document.getElementById("btnDelete").addEventListener("click", () => {
                    FA.askConfirm(`Delete student '${s.full_name}'?`, async () => {
                        try {
                            const res = await FA.apiFetch(`/api/students/${s.id}`, { method: "DELETE" });
                            FA.queueFlash(res.message, "success");
                            window.location.href = "/students/list.html";
                        } catch (err) {
                            FA.showFlash(err.message, "warning");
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
