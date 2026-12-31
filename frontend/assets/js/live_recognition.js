window.initLiveRecognitionWorkspace = function initLiveRecognitionWorkspace(config = {}) {
    const workspace = document.getElementById("liveWorkspace");
    if (!workspace) return;

    const sessionId =
        workspace.dataset.sessionId ||
        (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : String(Date.now()) + "000000000000");
    workspace.dataset.sessionId = sessionId;

    const attendanceSessionId =
        config.attendanceSessionId || workspace.dataset.attendanceSessionId || "";
    const apiBase = window.FA ? window.FA.getApiBase() : "";
    const frameUrl = `${apiBase}/api/recognition/live/frame`;
    const resetUrl = `${apiBase}/api/recognition/live/reset`;
    const intervalMs = parseInt(config.frameIntervalMs || workspace.dataset.intervalMs || "500", 10);
    const maxDim = parseInt(config.maxFrameDim || workspace.dataset.maxDim || "640", 10);

    const video = document.getElementById("liveVideo");
    const overlay = document.getElementById("overlayCanvas");
    const placeholder = document.getElementById("cameraStoppedPlaceholder");
    const statusBadge = document.getElementById("cameraStatusBadge");
    const errorAlert = document.getElementById("cameraErrorAlert");

    const btnStart = document.getElementById("btnStartCamera");
    const btnPause = document.getElementById("btnPauseCamera");
    const btnResume = document.getElementById("btnResumeCamera");
    const btnStop = document.getElementById("btnStopCamera");

    const statFaceCount = document.getElementById("statFaceCount");
    const statConfirmed = document.getElementById("statConfirmed");
    const statPending = document.getElementById("statPending");
    const statUnknown = document.getElementById("statUnknown");
    const statAmbiguous = document.getElementById("statAmbiguous");
    const statLastStatus = document.getElementById("statLastStatus");
    const confirmedContainer = document.getElementById("confirmedListContainer");

    const captureCanvas = document.createElement("canvas");
    const captureCtx = captureCanvas.getContext("2d");

    let mediaStream = null;
    let timerId = null;
    let isPaused = false;
    let inFlight = false;

    function escapeHtml(str) {
        return String(str ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function showError(msg) {
        errorAlert.textContent = msg;
        errorAlert.classList.remove("d-none");
    }

    function clearError() {
        errorAlert.textContent = "";
        errorAlert.classList.add("d-none");
    }

    function setBadge(text, variant) {
        statusBadge.textContent = text;
        statusBadge.className = `badge text-bg-${variant}`;
    }

    function clearOverlay() {
        const ctx = overlay.getContext("2d");
        ctx.clearRect(0, 0, overlay.width, overlay.height);
    }

    function resetSummaryUI() {
        statFaceCount.textContent = "0";
        statConfirmed.textContent = "0";
        statPending.textContent = "0";
        if (statUnknown) statUnknown.textContent = "0";
        if (statAmbiguous) statAmbiguous.textContent = "0";
        statLastStatus.textContent = "Idle";
        confirmedContainer.innerHTML = '<p class="text-muted small mb-0">No confirmed identities yet.</p>';
    }

    function drawDetections(data) {
        const rect = video.getBoundingClientRect();
        const dispW = Math.max(1, Math.round(rect.width));
        const dispH = Math.max(1, Math.round(rect.height));
        overlay.width = dispW;
        overlay.height = dispH;

        const ctx = overlay.getContext("2d");
        ctx.clearRect(0, 0, dispW, dispH);

        const vidW = video.videoWidth || data.frame_width || dispW;
        const vidH = video.videoHeight || data.frame_height || dispH;
        const renderScale = Math.min(dispW / vidW, dispH / vidH);
        const drawnW = vidW * renderScale;
        const drawnH = vidH * renderScale;
        const offsetX = (dispW - drawnW) / 2;
        const offsetY = (dispH - drawnH) / 2;

        const scaleX = drawnW / (data.frame_width || vidW);
        const scaleY = drawnH / (data.frame_height || vidH);

        const colors = {
            CONFIRMED: "#16a34a",
            PENDING: "#2563eb",
            AMBIGUOUS: "#d97706",
            UNKNOWN: "#dc2626",
        };

        (data.faces || []).forEach((face) => {
            const [bx, by, bw, bh] = face.bbox;
            const x = offsetX + bx * scaleX;
            const y = offsetY + by * scaleY;
            const w = bw * scaleX;
            const h = bh * scaleY;
            const color = colors[face.status] || "#64748b";

            ctx.strokeStyle = color;
            ctx.lineWidth = 2.5;
            ctx.strokeRect(x, y, w, h);

            let label = `${face.track_id}: ${face.status}`;
            if (face.status === "CONFIRMED" && face.roll_number) {
                label = `${face.roll_number} (${face.similarity_score ?? ""})`;
            } else if (face.status === "PENDING") {
                label = `${face.track_id}: Verifying (${face.hits}/${face.confirm_hits_required})`;
            }

            ctx.font = "600 13px system-ui, sans-serif";
            const textW = ctx.measureText(label).width;
            const labelY = Math.max(20, y - 4);
            ctx.fillStyle = color;
            ctx.fillRect(x, labelY - 16, textW + 10, 20);
            ctx.fillStyle = "#ffffff";
            ctx.fillText(label, x + 5, labelY - 2);
        });
    }

    function updateSummaryUI(data) {
        statFaceCount.textContent = String(data.face_count ?? 0);
        statConfirmed.textContent = String(data.summary?.confirmed ?? 0);
        statPending.textContent = String(data.summary?.pending ?? 0);
        if (statUnknown) statUnknown.textContent = String(data.summary?.unknown ?? 0);
        if (statAmbiguous) statAmbiguous.textContent = String(data.summary?.ambiguous ?? 0);

        const confirmed = data.confirmed_students || [];
        if (confirmed.length === 0) {
            confirmedContainer.innerHTML = '<p class="text-muted small mb-0">No confirmed identities yet.</p>';
        } else {
            const items = confirmed.map((c) => (
                `<div class="d-flex justify-content-between align-items-center py-1 border-bottom">
                    <div>
                        <div class="fw-semibold small">${escapeHtml(c.full_name)}</div>
                        <div class="text-muted" style="font-size:0.75rem;">${escapeHtml(c.roll_number)} (${escapeHtml(c.track_id)})</div>
                    </div>
                    <span class="badge text-bg-success">${escapeHtml(c.similarity_score ?? "")}</span>
                </div>`
            ));
            confirmedContainer.innerHTML = items.join("");
        }
    }

    async function processCurrentFrame() {
        if (!mediaStream || isPaused || inFlight || video.readyState < 2 || video.videoWidth === 0) {
            return;
        }
        inFlight = true;
        try {
            const vw = video.videoWidth;
            const vh = video.videoHeight;
            const scale = Math.min(1.0, maxDim / Math.max(vw, vh));
            const cw = Math.max(1, Math.round(vw * scale));
            const ch = Math.max(1, Math.round(vh * scale));
            captureCanvas.width = cw;
            captureCanvas.height = ch;
            captureCtx.drawImage(video, 0, 0, cw, ch);

            const blob = await new Promise((resolve) => captureCanvas.toBlob(resolve, "image/jpeg", 0.8));
            if (!blob) return;

            const formData = new FormData();
            formData.append("live_session_id", sessionId);
            if (attendanceSessionId) {
                formData.append("attendance_session_id", attendanceSessionId);
            }
            formData.append("frame", blob, "frame.jpg");

            const token = window.FA ? window.FA.getToken() : "";
            const t0 = performance.now();
            const resp = await fetch(frameUrl, {
                method: "POST",
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                body: formData,
            });
            if (resp.status === 401 && window.FA) {
                window.FA.clearAuth();
                window.location.href = "/login.html";
                return;
            }
            const data = await resp.json();
            const dt = Math.round(performance.now() - t0);

            if (!resp.ok || !data.ok) {
                statLastStatus.textContent = "Error";
                showError(data.error || "Frame processing failed.");
                return;
            }
            clearError();
            statLastStatus.textContent = `OK (${dt} ms)`;
            drawDetections(data);
            updateSummaryUI(data);

            if (data.attendance_summary) {
                const map = {
                    attPresentCount: data.attendance_summary.present,
                    attLateCount: data.attendance_summary.late,
                    attAbsentCount: data.attendance_summary.absent,
                    attPendingCount: data.attendance_summary.pending,
                    attPct: `${data.attendance_summary.attendance_percentage}%`,
                };
                Object.entries(map).forEach(([id, val]) => {
                    const el = document.getElementById(id);
                    if (el) el.textContent = String(val);
                });
            }
            if (Array.isArray(data.attendance_events) && data.attendance_events.length > 0) {
                const logEl = document.getElementById("attendanceEventFeed");
                if (logEl) {
                    data.attendance_events.forEach((ev) => {
                        const badge = ev.recorded ? "text-bg-success" : "text-bg-secondary";
                        const item = document.createElement("div");
                        item.className = "small py-1 border-bottom d-flex justify-content-between";
                        item.innerHTML = `<span><strong>${escapeHtml(ev.roll_number || "")}</strong> ${escapeHtml(ev.full_name || "")} — ${escapeHtml(ev.reason)}</span><span class="badge ${badge}">${escapeHtml(ev.status || "INFO")}</span>`;
                        logEl.prepend(item);
                    });
                }
            }
        } catch (_err) {
            statLastStatus.textContent = "Network Error";
        } finally {
            inFlight = false;
        }
    }

    function stopTracksOnly() {
        if (timerId !== null) {
            clearInterval(timerId);
            timerId = null;
        }
        if (mediaStream) {
            mediaStream.getTracks().forEach((track) => track.stop());
            mediaStream = null;
        }
        video.srcObject = null;
    }

    async function stopCamera() {
        stopTracksOnly();
        isPaused = false;
        inFlight = false;

        video.classList.add("d-none");
        overlay.classList.add("d-none");
        clearOverlay();
        placeholder.classList.remove("d-none");

        btnStart.disabled = false;
        btnPause.disabled = true;
        btnPause.classList.remove("d-none");
        btnResume.classList.add("d-none");
        btnStop.disabled = true;

        setBadge("Camera Stopped", "secondary");
        resetSummaryUI();

        try {
            const fd = new FormData();
            fd.append("live_session_id", sessionId);
            const token = window.FA ? window.FA.getToken() : "";
            await fetch(resetUrl, {
                method: "POST",
                headers: token ? { Authorization: `Bearer ${token}` } : {},
                body: fd,
            });
        } catch (_err) {
            // Best-effort server reset
        }
    }

    btnStart.addEventListener("click", async () => {
        if (mediaStream) return;
        clearError();

        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            showError("This browser does not support webcam access (getUserMedia unavailable).");
            return;
        }

        btnStart.disabled = true;
        setBadge("Requesting Permission...", "info");

        try {
            mediaStream = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 640 }, height: { ideal: 480 } },
                audio: false,
            });
            video.srcObject = mediaStream;
            mediaStream.getVideoTracks().forEach((track) => {
                track.addEventListener("ended", () => {
                    showError("Camera disconnected.");
                    stopCamera();
                });
            });

            await video.play();
            placeholder.classList.add("d-none");
            video.classList.remove("d-none");
            overlay.classList.remove("d-none");

            isPaused = false;
            btnPause.disabled = false;
            btnPause.classList.remove("d-none");
            btnResume.classList.add("d-none");
            btnStop.disabled = false;
            setBadge("Live", "success");
            statLastStatus.textContent = "Running";

            timerId = setInterval(processCurrentFrame, intervalMs);
        } catch (err) {
            stopTracksOnly();
            btnStart.disabled = false;
            setBadge("Camera Stopped", "secondary");
            if (err && err.name === "NotAllowedError") {
                showError("Camera permission was denied. Please allow webcam access in your browser settings and try again.");
            } else if (err && err.name === "NotFoundError") {
                showError("No webcam device was found on this system.");
            } else {
                showError(`Unable to access webcam: ${err ? err.message : "Unknown error"}`);
            }
        }
    });

    btnPause.addEventListener("click", () => {
        if (!mediaStream) return;
        isPaused = true;
        btnPause.classList.add("d-none");
        btnResume.classList.remove("d-none");
        setBadge("Paused", "warning");
        statLastStatus.textContent = "Paused";
    });

    btnResume.addEventListener("click", () => {
        if (!mediaStream) return;
        isPaused = false;
        btnResume.classList.add("d-none");
        btnPause.classList.remove("d-none");
        setBadge("Live", "success");
        statLastStatus.textContent = "Running";
    });

    btnStop.addEventListener("click", () => {
        stopCamera();
    });

    window.addEventListener("pagehide", () => {
        stopTracksOnly();
    });
    window.addEventListener("beforeunload", () => {
        stopTracksOnly();
    });
};
