document.addEventListener("DOMContentLoaded", async () => {
    const ok = await FA.initShell("recognition_live", "Live Classroom Recognition");
    if (!ok) return;

    try {
        const cfg = await FA.apiFetch("/api/recognition/live-config");
        document.getElementById("cfgEligible").textContent = cfg.eligible_count;
        document.getElementById("cfgThreshold").textContent = cfg.threshold;
        document.getElementById("cfgMargin").textContent = cfg.margin;
        document.getElementById("cfgConfirm").textContent = `${cfg.confirm_hits} / ${cfg.confirm_window} frames`;
        window.initLiveRecognitionWorkspace({
            frameIntervalMs: cfg.frame_interval_ms,
            maxFrameDim: cfg.max_frame_dim,
        });
    } catch (err) {
        FA.showFlash(err.message, "danger");
        window.initLiveRecognitionWorkspace();
    }
});
