document.addEventListener("DOMContentLoaded", async () => {
    const pageEl = document.getElementById("pageContent");
    const mode = pageEl?.dataset.page || "list";
    const ok = await FA.initShell("subjects", "Subjects Management");
    if (!ok) return;

    if (mode === "list") {
        async function loadList() {
            const card = document.getElementById("subjectsTableCard");
            try {
                const data = await FA.apiFetch("/api/subjects");
                const subjects = data.subjects || [];
                const activeClasses = data.active_classes || [];
                if (subjects.length === 0) {
                    card.innerHTML = `<div class="empty-state"><i class="bi bi-book"></i><div class="fw-semibold text-dark mb-1">No subjects created yet</div><p class="small mb-3">Create your first academic subject and assign it to classes.</p><a href="/subjects/form.html" class="btn btn-primary btn-sm">Create First Subject</a></div>`;
                    return;
                }
                const classOpts = activeClasses.map((c) => `<option value="${c.id}">${FA.escapeHtml(c.class_code)}</option>`).join("");
                const rows = subjects.map((s) => {
                    const badges = (s.assigned_classes || []).length
                        ? s.assigned_classes.map((c) => `<span class="badge text-bg-light border">${FA.escapeHtml(c.class_code)}</span>`).join(" ")
                        : '<span class="text-muted small">Unassigned</span>';
                    return `
                    <tr>
                        <td class="fw-semibold">${FA.escapeHtml(s.subject_code)}</td>
                        <td>${FA.escapeHtml(s.subject_name)}</td>
                        <td>${FA.escapeHtml(s.department)}</td>
                        <td>${badges}</td>
                        <td>${s.is_active ? '<span class="badge text-bg-success">Active</span>' : '<span class="badge text-bg-secondary">Inactive</span>'}</td>
                        <td>
                            <div class="d-flex gap-1 align-items-center">
                                <select class="form-select form-select-sm assign-select" style="width:130px" data-id="${s.id}">
                                    <option value="">Assign class...</option>${classOpts}
                                </select>
                                <button type="button" class="btn btn-sm btn-outline-primary btn-assign" data-id="${s.id}">Assign</button>
                            </div>
                        </td>
                        <td class="text-end text-nowrap">
                            <a href="/subjects/form.html?id=${s.id}" class="btn btn-sm btn-outline-primary">Edit</a>
                            <button type="button" class="btn btn-sm btn-outline-warning btn-toggle" data-id="${s.id}">${s.is_active ? "Deactivate" : "Activate"}</button>
                            <button type="button" class="btn btn-sm btn-outline-danger btn-delete" data-id="${s.id}" data-code="${FA.escapeHtml(s.subject_code)}">Delete</button>
                        </td>
                    </tr>`;
                }).join("");
                card.innerHTML = `
                    <div class="table-responsive">
                        <table class="table table-hover align-middle mb-0">
                            <thead class="table-light"><tr><th>Code</th><th>Subject Name</th><th>Department</th><th>Assigned Classes</th><th>Status</th><th>Quick Assign</th><th class="text-end">Actions</th></tr></thead>
                            <tbody>${rows}</tbody>
                        </table>
                    </div>`;
                card.querySelectorAll(".btn-assign").forEach((btn) => {
                    btn.addEventListener("click", async () => {
                        const sel = card.querySelector(`.assign-select[data-id="${btn.dataset.id}"]`);
                        try {
                            const res = await FA.apiFetch(`/api/subjects/${btn.dataset.id}/assign-class`, {
                                method: "POST",
                                body: JSON.stringify({ class_id: sel.value }),
                            });
                            FA.showFlash(res.message, "success");
                            loadList();
                        } catch (err) {
                            FA.showFlash(err.message, "warning");
                        }
                    });
                });
                card.querySelectorAll(".btn-toggle").forEach((btn) => {
                    btn.addEventListener("click", async () => {
                        try {
                            const res = await FA.apiFetch(`/api/subjects/${btn.dataset.id}/toggle-status`, { method: "POST" });
                            FA.showFlash(res.message, "info");
                            loadList();
                        } catch (err) {
                            FA.showFlash(err.message, "danger");
                        }
                    });
                });
                card.querySelectorAll(".btn-delete").forEach((btn) => {
                    btn.addEventListener("click", () => {
                        FA.askConfirm(`Delete subject '${btn.dataset.code}'?`, async () => {
                            try {
                                const res = await FA.apiFetch(`/api/subjects/${btn.dataset.id}`, { method: "DELETE" });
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
        const subjectId = FA.getParam("id");
        const isEdit = Boolean(subjectId);
        const boxContainer = document.getElementById("classCheckboxes");
        let assignedIds = new Set();
        let classes = [];

        if (isEdit) {
            document.getElementById("formHeading").textContent = "Edit Subject";
            document.getElementById("btnSubmit").textContent = "Save Changes";
            document.getElementById("activeToggleGroup").classList.remove("d-none");
            try {
                const data = await FA.apiFetch(`/api/subjects/${subjectId}`);
                const s = data.subject;
                classes = data.classes || [];
                assignedIds = new Set(s.assigned_class_ids || []);
                document.getElementById("subject_code").value = s.subject_code;
                document.getElementById("subject_name").value = s.subject_name;
                document.getElementById("department").value = s.department;
                document.getElementById("is_active").checked = Boolean(s.is_active);
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        } else {
            try {
                const data = await FA.apiFetch("/api/classes");
                classes = (data.classes || []).filter((c) => c.is_active);
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        }

        if (classes.length === 0) {
            boxContainer.innerHTML = '<span class="text-muted small">No classes available.</span>';
        } else {
            boxContainer.innerHTML = classes.map((c) => `
                <div class="form-check form-check-inline">
                    <input class="form-check-input" type="checkbox" id="cls_${c.id}" name="class_ids" value="${c.id}" ${assignedIds.has(c.id) ? "checked" : ""}>
                    <label class="form-check-label small" for="cls_${c.id}">${FA.escapeHtml(c.class_code)} — ${FA.escapeHtml(c.class_name)}</label>
                </div>`).join("");
        }

        document.getElementById("subjectForm").addEventListener("submit", async (e) => {
            e.preventDefault();
            const class_ids = Array.from(boxContainer.querySelectorAll('input[name="class_ids"]:checked')).map((cb) => parseInt(cb.value, 10));
            const payload = {
                subject_code: document.getElementById("subject_code").value.trim(),
                subject_name: document.getElementById("subject_name").value.trim(),
                department: document.getElementById("department").value.trim(),
                is_active: document.getElementById("is_active").checked,
                class_ids,
            };
            try {
                const res = await FA.apiFetch(isEdit ? `/api/subjects/${subjectId}` : "/api/subjects", {
                    method: isEdit ? "PUT" : "POST",
                    body: JSON.stringify(payload),
                });
                FA.queueFlash(res.message, "success");
                window.location.href = "/subjects/list.html";
            } catch (err) {
                FA.showFlash(err.message, "danger");
            }
        });
    }
});
