document.addEventListener("DOMContentLoaded", () => {
    if (FA.getToken()) {
        window.location.replace("/dashboard.html");
        return;
    }
    FA.flushQueuedFlash();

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

    const form = document.getElementById("loginForm");
    const btn = document.getElementById("btnSignIn");
    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        btn.disabled = true;
        btn.textContent = "Signing in...";
        try {
            const data = await FA.apiFetch("/api/auth/login", {
                method: "POST",
                body: JSON.stringify({
                    username: document.getElementById("username").value.trim(),
                    password: pwdInput.value,
                }),
            });
            FA.setAuth(data.access_token, data.admin);
            FA.queueFlash("Logged in successfully.", "success");
            window.location.href = "/dashboard.html";
        } catch (err) {
            FA.showFlash(err.message || "Invalid username or password.", "danger");
            btn.disabled = false;
            btn.textContent = "Sign In";
        }
    });
});
