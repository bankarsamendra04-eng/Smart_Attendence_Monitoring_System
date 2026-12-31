document.addEventListener("DOMContentLoaded", async () => {
    const pageEl = document.getElementById("pageContent");
    const mode = pageEl?.dataset.page || "list";
    const ok = await FA.initShell("classes", mode === "detail" ? "Class Details" : "Classes Management");
    if (!ok) return;

    if (mode === "list") {
        async function loadList() {
            const card = document.getElementById("classesTableCard");
            try {
                const data = await FA.apiFetch("/api/classes");
                const classes = data.classes || [];
                if (classes.length === 0) {
                    card.innerHTML = `<div class="empty-state"><i class="bi bi-building"></i><div class="fw-semibold text-dark mb-1">No classes created yet</div><p class="small mb-3">Create your first academic class to register students and assign subjects.</p><a href="/classes/form.html" class="btn btn-primary btn-sm">Create First Class</a></div>`;
                    return;
                }
                const rows = classes.map((c) => `
                    <tr>
                        <td><a href="/classes/detail.html?id=${c.id}" class="fw-semibold text-decoration-none">${FA.escapeHtml(c.class_code)}</a></td>
                        <td>${FA.escapeHtml(c.class_name)}</td>
                        <td>${FA.escapeHtml(c.department)}</td>
                        <td>${FA.escapeHtml(c.semester || "—")}</td>
                        <td>${c.student_count}</td>
                        <td>${c.subject_count}</td>
                        <td>${c.is_active ? '<span class="badge text-bg-success">Active</span>' : '<span class="badge text-bg-secondary">Inactive</span>'}</td>
                        <td class="text-end text-nowrap">
                            <a href="/classes/detail.html?id=${c.id}" class="btn btn-sm btn-outline-secondary">View</a>
                            <a href="/classes/form.html?id=${c.id}" class="btn btn-sm btn-outline-primary">Edit</a>
                            <button type="button" class="btn btn-sm btn-outline-warning btn-toggle" data-id="${c.id}">${c.is_active ? "Deactivate" : "Activate"}</button>
                            <button type="button" class="btn btn-sm btn-outline-danger btn-delete" data-id="${c.id}" data-code="${FA.escapeHtml(c.class_code)}">Delete</button>
                        </td>
                    </tr>`).join("");
                card.innerHTML = `
                    <div class="table-responsive">
                        <table class="table table-hover align-middle mb-0">
                            <thead class="table-light"><tr><th>Code</th><th>Class Name</th><th>Department</th><th>Semester</th><th>Students</th><th>Subjects</th><th>Status</th><th class="text-end">Actions</th></tr></thead>
                            <tbody>${rows}</tbody>
                        </table>
                    </div>`;
                card.querySelectorAll(".btn-toggle").forEach((btn) => {
                    btn.addEventListener("click", async () => {
                        try {
                            const res = await FA.apiFetch(`/api/classes/${btn.dataset.id}/toggle-status`, { method: "POST" });
                            FA.showFlash(res.message, "info");
                            loadList();
                        } catch (err) {
                            FA.showFlash(err.message, "danger");
                        }
                    });
                });
                card.querySelectorAll(".btn-delete").forEach((btn) => {
                    btn.addEventListener("click", () => {
                        FA.askConfirm(`Delete class '${btn.dataset.code}'?`, async () => {
                            try {
                                const res = await FA.apiFetch(`/api/classes/${btn.dataset.id}`, { method: "DELETE" });
                                FA.showFlash(res.message, "success");
                                loadList();
                            } catch (err) {
                                FA.showFlash(err.message, "warning");
                            }
                        });
                    });
                });
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }
        loadList();
    } else if (mode === "form") {
        const classId = FA.getParam("id");
        const isEdit = Boolean(classId);
        if (isEdit) {
            document.getElementById("formHeading").textContent = "Edit Class";
            document.getElementById("btnSubmit").textContent = "Save Changes";
            document.getElementById("activeToggleGroup").classList.remove("d-none");
            try {
                const data = await FA.apiFetch(`/api/classes/${classId}`);
                const c = data.classroom;
                document.getElementById("class_code").value = c.class_code;
                document.getElementById("class_name").value = c.class_name;
                document.getElementById("department").value = c.department;
                document.getElementById("semester").value = c.semester || "";
                document.getElementById("is_active").checked = Boolean(c.is_active);
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }
        document.getElementById("classForm").addEventListener("submit", async (e) => {
            e.preventDefault();
            const payload = {
                class_code: document.getElementById("class_code").value.trim(),
                class_name: document.getElementById("class_name").value.trim(),
                department: document.getElementById("department").value.trim(),
                semester: document.getElementById("semester").value.trim(),
                is_active: document.getElementById("is_active").checked,
            };
            try {
                const res = await FA.apiFetch(isEdit ? `/api/classes/${classId}` : "/api/classes", {
                    method: isEdit ? "PUT" : "POST",
                    body: JSON.stringify(payload),
                });
                FA.queueFlash(res.message, "success");
                window.location.href = isEdit ? `/classes/detail.html?id=${classId}` : "/classes/list.html";
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        });
    } else if (mode === "detail") {
        const classId = FA.getParam("id");
        const container = document.getElementById("classDetailContainer");
        try {
            const data = await FA.apiFetch(`/api/classes/${classId}`);
            const c = data.classroom;
            const students = data.students || [];
            const subjBadges = (c.assigned_subjects || []).length
                ? c.assigned_subjects.map((s) => `<span class="badge text-bg-light border">${FA.escapeHtml(s.subject_code)} — ${FA.escapeHtml(s.subject_name)}</span>`).join(" ")
                : '<span class="text-muted small">No subjects assigned yet.</span>';
            const stuRows = students.length
                ? students.map((s) => `
                    <tr>
                        <td><a href="/students/detail.html?id=${s.id}" class="fw-semibold text-decoration-none">${FA.escapeHtml(s.roll_number)}</a></td>
                        <td>${FA.escapeHtml(s.full_name)}</td>
                        <td>${FA.escapeHtml(s.email || "—")}</td>
                        <td>${s.is_active ? '<span class="badge text-bg-success">Active</span>' : '<span class="badge text-bg-secondary">Inactive</span>'}</td>
                    </tr>`).join("")
                : '<tr><td colspan="4" class="text-center text-muted py-4">No students registered in this class yet.</td></tr>';
            container.innerHTML = `
                <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                    <div>
                        <h3 class="fw-bold mb-1">${FA.escapeHtml(c.class_code)} — ${FA.escapeHtml(c.class_name)}</h3>
                        <p class="text-muted small mb-0">${FA.escapeHtml(c.department)}${c.semester ? " | " + FA.escapeHtml(c.semester) : ""}</p>
                    </div>
                    <div class="d-flex gap-2">
                        <a href="/classes/form.html?id=${c.id}" class="btn btn-outline-primary btn-sm">Edit Class</a>
                        <a href="/classes/list.html" class="btn btn-outline-secondary btn-sm">Back to Classes</a>
                    </div>
                </div>
                <div class="card mb-3"><div class="card-header">Assigned Subjects</div><div class="card-body d-flex flex-wrap gap-2">${subjBadges}</div></div>
                <div class="card">
                    <div class="card-header d-flex justify-content-between align-items-center">
                        <span>Students in Class (${students.length})</span>
                        <a href="/students/form.html" class="btn btn-sm btn-primary">Add Student</a>
                    </div>
                    <div class="table-responsive"><table class="table table-hover align-middle mb-0"><thead class="table-light"><tr><th>Roll No.</th><th>Full Name</th><th>Email</th><th>Status</th></tr></thead><tbody>${stuRows}</tbody></table></div>
                </div>`;
        } catch (err) {
            FA.showFlash(err.message, "danger");
        }
    }
});
