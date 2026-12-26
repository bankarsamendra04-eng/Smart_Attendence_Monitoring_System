document.addEventListener("DOMContentLoaded", () => {
    // Wire destructive-action confirmation modal
    const confirmModalEl = document.getElementById("confirmActionModal");
    if (confirmModalEl) {
        const confirmModal = new bootstrap.Modal(confirmModalEl);
        const msgEl = document.getElementById("confirmActionMessage");
        const submitBtn = document.getElementById("confirmActionSubmit");
        let pendingForm = null;

        document.querySelectorAll("form[data-confirm]").forEach((form) => {
            form.addEventListener("submit", (e) => {
                e.preventDefault();
                pendingForm = form;
                if (msgEl) {
                    msgEl.textContent = form.getAttribute("data-confirm") || "Are you sure you want to proceed?";
                }
                confirmModal.show();
            });
        });

        if (submitBtn) {
            submitBtn.addEventListener("click", () => {
                if (pendingForm) {
                    const formToSubmit = pendingForm;
                    pendingForm = null;
                    confirmModal.hide();
                    formToSubmit.submit();
                }
            });
        }
    }

    // Password visibility toggle on login page
    const togglePwdBtn = document.getElementById("togglePassword");
    const pwdInput = document.getElementById("password");
    if (togglePwdBtn && pwdInput) {
        togglePwdBtn.addEventListener("click", () => {
            const isHidden = pwdInput.type === "password";
            pwdInput.type = isHidden ? "text" : "password";
            togglePwdBtn.innerHTML = isHidden
                ? '<i class="bi bi-eye-slash"></i>'
                : '<i class="bi bi-eye"></i>';
            togglePwdBtn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
        });
    }
});
