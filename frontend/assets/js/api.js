(function () {
    const TOKEN_KEY = "fa_access_token";
    const ADMIN_KEY = "fa_admin_profile";
    const FLASH_KEY = "fa_pending_flash";

    function getApiBase() {
        return (window.APP_CONFIG && window.APP_CONFIG.API_BASE_URL || "").replace(/\/+$/, "");
    }

    function getToken() {
        return sessionStorage.getItem(TOKEN_KEY);
    }

    function setAuth(token, admin) {
        sessionStorage.setItem(TOKEN_KEY, token);
        sessionStorage.setItem(ADMIN_KEY, JSON.stringify(admin || {}));
    }

    function clearAuth() {
        sessionStorage.removeItem(TOKEN_KEY);
        sessionStorage.removeItem(ADMIN_KEY);
    }

    function getAdmin() {
        try {
            return JSON.parse(sessionStorage.getItem(ADMIN_KEY) || "null");
        } catch (_e) {
            return null;
        }
    }

    function escapeHtml(str) {
        return String(str ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function queueFlash(message, category = "info") {
        sessionStorage.setItem(FLASH_KEY, JSON.stringify({ message, category }));
    }

    function showFlash(message, category = "info") {
        const container = document.getElementById("alertContainer");
        if (!container) return;
        const div = document.createElement("div");
        div.className = `alert alert-${category} alert-dismissible fade show`;
        div.setAttribute("role", "alert");
        div.innerHTML = `${escapeHtml(message)}<button type="button" class="btn-close" data-bs-dismiss="alert" aria-label="Close"></button>`;
        container.prepend(div);
    }

    function flushQueuedFlash() {
        const raw = sessionStorage.getItem(FLASH_KEY);
        if (!raw) return;
        sessionStorage.removeItem(FLASH_KEY);
        try {
            const { message, category } = JSON.parse(raw);
            if (message) showFlash(message, category || "info");
        } catch (_e) {
            // ignore
        }
    }

    async function apiFetch(path, options = {}) {
        const token = getToken();
        const headers = new Headers(options.headers || {});
        if (token) {
            headers.set("Authorization", `Bearer ${token}`);
        }
        if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
            headers.set("Content-Type", "application/json");
        }

        const resp = await fetch(`${getApiBase()}${path}`, {
            ...options,
            headers,
        });

        if (resp.status === 401 && !path.startsWith("/api/auth/login")) {
            clearAuth();
            queueFlash("Your session expired. Please sign in again.", "warning");
            window.location.href = "/login.html";
            throw new Error("Unauthorized");
        }

        const contentType = resp.headers.get("content-type") || "";
        if (contentType.includes("application/json")) {
            const data = await resp.json();
            if (!resp.ok || data.ok === false) {
                const err = new Error(data.error || `Request failed (${resp.status})`);
                err.status = resp.status;
                err.data = data;
                throw err;
            }
            return data;
        }

        if (!resp.ok) {
            throw new Error(`Request failed (${resp.status})`);
        }
        return resp;
    }

    async function downloadExcel(path, fallbackFilename = "report.xlsx") {
        const token = getToken();
        const resp = await fetch(`${getApiBase()}${path}`, {
            headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
        if (resp.status === 401) {
            clearAuth();
            window.location.href = "/login.html";
            return;
        }
        const ct = resp.headers.get("content-type") || "";
        if (!resp.ok || ct.includes("application/json")) {
            const data = ct.includes("application/json") ? await resp.json() : {};
            showFlash(data.error || "Failed to export Excel report.", "warning");
            return;
        }
        const disp = resp.headers.get("Content-Disposition") || "";
        const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(disp);
        const filename = decodeURIComponent((match && (match[1] || match[2])) || fallbackFilename);
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
    }

    let confirmModalInstance = null;
    let confirmCallback = null;

    function askConfirm(message, onConfirm) {
        const modalEl = document.getElementById("confirmActionModal");
        const msgEl = document.getElementById("confirmActionMessage");
        if (!modalEl) {
            if (window.confirm(message)) onConfirm();
            return;
        }
        if (!confirmModalInstance) {
            confirmModalInstance = new bootstrap.Modal(modalEl);
            const submitBtn = document.getElementById("confirmActionSubmit");
            if (submitBtn) {
                submitBtn.addEventListener("click", () => {
                    const cb = confirmCallback;
                    confirmCallback = null;
                    confirmModalInstance.hide();
                    if (cb) cb();
                });
            }
        }
        confirmCallback = onConfirm;
        if (msgEl) msgEl.textContent = message;
        confirmModalInstance.show();
    }

    const NAV_ITEMS = [
        { key: "dashboard", label: "Dashboard", href: "/dashboard.html", icon: "bi-speedometer2" },
        { key: "students", label: "Students", href: "/students/list.html", icon: "bi-people" },
        { key: "classes", label: "Classes", href: "/classes/list.html", icon: "bi-building" },
        { key: "subjects", label: "Subjects", href: "/subjects/list.html", icon: "bi-book" },
        { key: "enrollment", label: "Enrollment", href: "/enrollment/index.html", icon: "bi-person-bounding-box" },
        { key: "recognition_test", label: "Recognition Test", href: "/recognition/test.html", icon: "bi-upc-scan" },
        { key: "recognition_live", label: "Live Recognition", href: "/recognition/live.html", icon: "bi-broadcast" },
        { key: "attendance", label: "Attendance", href: "/attendance/index.html", icon: "bi-camera-video" },
        { key: "analytics", label: "Analytics", href: "/reports/analytics.html", icon: "bi-bar-chart-line" },
        { key: "class_report", label: "Class Reports", href: "/reports/class_report.html", icon: "bi-table" },
        { key: "student_history", label: "Student History", href: "/reports/student_list.html", icon: "bi-person-lines-fill" },
        { key: "monthly", label: "Export Reports", href: "/reports/monthly.html", icon: "bi-file-earmark-excel" },
    ];

    async function initShell(activeKey, pageTitle) {
        if (!getToken()) {
            window.location.replace("/login.html");
            return false;
        }

        const desktopLinks = NAV_ITEMS.map(
            (n) => `<a class="nav-link ${n.key === activeKey ? "active" : ""}" href="${n.href}"><i class="bi ${n.icon}"></i> ${n.label}</a>`
        ).join("");
        const mobileLinks = NAV_ITEMS.map(
            (n) => `<a class="nav-link text-light rounded ${n.key === activeKey ? "bg-primary" : ""}" href="${n.href}"><i class="bi ${n.icon} me-2"></i> ${n.label}</a>`
        ).join("");

        const admin = getAdmin();
        const adminName = escapeHtml(admin?.full_name || admin?.username || "Administrator");

        const pageContent = document.getElementById("pageContent");
        const contentHtml = pageContent ? pageContent.innerHTML : "";

        document.body.innerHTML = `
<div class="app-shell">
    <aside class="app-sidebar d-none d-lg-flex">
        <div class="brand-header">
            <div class="d-flex align-items-center gap-2">
                <i class="bi bi-person-bounding-box fs-4 text-primary"></i>
                <div>
                    <div class="fw-semibold lh-sm">FaceAttendance</div>
                    <div class="small text-secondary">Monitoring System</div>
                </div>
            </div>
        </div>
        <nav class="nav flex-column py-3 flex-grow-1" aria-label="Main navigation">${desktopLinks}</nav>
        <div class="p-3 border-top border-secondary border-opacity-25 small text-secondary">Academic Administration Portal</div>
    </aside>
    <div class="offcanvas offcanvas-start bg-dark text-light d-lg-none" tabindex="-1" id="mobileSidebar" aria-labelledby="mobileSidebarLabel">
        <div class="offcanvas-header border-bottom border-secondary border-opacity-25">
            <h5 class="offcanvas-title d-flex align-items-center gap-2" id="mobileSidebarLabel">
                <i class="bi bi-person-bounding-box text-primary"></i> FaceAttendance
            </h5>
            <button type="button" class="btn-close btn-close-white" data-bs-dismiss="offcanvas" aria-label="Close"></button>
        </div>
        <div class="offcanvas-body p-2"><nav class="nav flex-column gap-1">${mobileLinks}</nav></div>
    </div>
    <div class="app-main">
        <header class="app-topbar">
            <div class="d-flex align-items-center gap-2">
                <button class="btn btn-outline-secondary btn-sm d-lg-none" type="button" data-bs-toggle="offcanvas" data-bs-target="#mobileSidebar" aria-controls="mobileSidebar" aria-label="Open navigation">
                    <i class="bi bi-list"></i>
                </button>
                <span class="fw-semibold text-dark">${escapeHtml(pageTitle)}</span>
            </div>
            <div class="d-flex align-items-center gap-3">
                <span id="topbarAdminName" class="text-muted small d-none d-sm-inline">
                    <i class="bi bi-person-circle me-1"></i>${adminName}
                </span>
                <button type="button" id="btnLogout" class="btn btn-outline-secondary btn-sm">
                    <i class="bi bi-box-arrow-right me-1"></i>Logout
                </button>
            </div>
        </header>
        <main class="app-content">
            <div id="alertContainer"></div>
            <div id="pageContent">${contentHtml}</div>
        </main>
    </div>
</div>
<div class="modal fade" id="confirmActionModal" tabindex="-1" aria-labelledby="confirmActionTitle" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered">
        <div class="modal-content">
            <div class="modal-header">
                <h5 class="modal-title" id="confirmActionTitle">Confirm Action</h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
            </div>
            <div class="modal-body" id="confirmActionMessage">Are you sure you want to proceed?</div>
            <div class="modal-footer">
                <button type="button" class="btn btn-outline-secondary btn-sm" data-bs-dismiss="modal">Cancel</button>
                <button type="button" class="btn btn-danger btn-sm" id="confirmActionSubmit">Confirm</button>
            </div>
        </div>
    </div>
</div>`;

        document.getElementById("btnLogout").addEventListener("click", async () => {
            try {
                await apiFetch("/api/auth/logout", { method: "POST" });
            } catch (_e) {
                // ignore
            }
            clearAuth();
            queueFlash("You have been logged out.", "info");
            window.location.href = "/login.html";
        });

        flushQueuedFlash();

        try {
            const me = await apiFetch("/api/auth/me");
            if (me?.admin) {
                sessionStorage.setItem(ADMIN_KEY, JSON.stringify(me.admin));
                const nameEl = document.getElementById("topbarAdminName");
                if (nameEl) {
                    nameEl.innerHTML = `<i class="bi bi-person-circle me-1"></i>${escapeHtml(me.admin.full_name || me.admin.username)}`;
                }
            }
        } catch (_e) {
            return false;
        }
        return true;
    }

    function getParam(name) {
        return new URLSearchParams(window.location.search).get(name) || "";
    }

    window.FA = {
        getApiBase,
        getToken,
        setAuth,
        clearAuth,
        getAdmin,
        escapeHtml,
        queueFlash,
        showFlash,
        flushQueuedFlash,
        apiFetch,
        downloadExcel,
        askConfirm,
        initShell,
        getParam,
    };
})();
