# Stage 8 — Live Classroom Face Recognition

**Note:** Stage 8 performs **live recognition only**. Attendance marking, late calculation, session finalization, and absence marking are deferred to Stage 9.

---

## 1. Browser Camera & Frame-Processing Architecture

1. **Permission-on-Demand**: Opening `/recognition/live` does **not** activate the webcam automatically. The browser calls `navigator.mediaDevices.getUserMedia()` only when the administrator clicks **Start Camera**.
2. **Controls & Track Cleanup**: Provides **Start Camera**, **Pause**, **Resume**, and **Stop Camera**. Stopping the camera or closing/leaving the page (`pagehide` / `beforeunload`) immediately stops all active `MediaStreamTrack`s.
3. **Bounded Sequential Processing**: Every `LIVE_FRAME_INTERVAL_MS` (`500` ms), `live_recognition.js` captures the current `<video>` frame onto an offscreen canvas scaled to `<= LIVE_MAX_FRAME_DIM` (`640` px), encodes it as JPEG (`0.8` quality), and POSTs it to `/recognition/live/frame` with `X-CSRFToken`. An `inFlight` lock prevents overlapping requests from queuing.
4. **In-Memory Processing**: Frames are decoded in memory (`io.BytesIO` -> Pillow -> BGR `uint8`) and never written to disk or SQLite.

## 2. Multi-Face Tracking & Temporal Confirmation (3-of-5)

- **Temporary Tracking IDs (`FaceTracker`)**: Detected faces are assigned temporary IDs (`T-1`, `T-2`, ...) using greedy IoU (`>= 0.30`) plus normalized center-distance fallback. Multiple faces receive independent tracks, and stale tracks expire after `LIVE_TRACK_EXPIRATION_FRAMES` (`6`) missed frames.
- **3-of-5 Confirmation**: Each track maintains its own sliding window (`RECOGNITION_CONFIRM_WINDOW = 5`). A face transitions from `PENDING` to `CONFIRMED` only after `RECOGNITION_CONFIRM_HITS = 3` `MATCHED` observations for the same student within that window.
- **`UNKNOWN` & `AMBIGUOUS` Handling**: `UNKNOWN` (`< 0.42`) and `AMBIGUOUS` (margin `< 0.05`) never count as identity hits and never confirm a student.
- **Duplicate Confirmation Prevention**: Once a track is `CONFIRMED`, `newly_confirmed` is emitted only once; subsequent frames on that stable track stay `CONFIRMED` without re-emitting confirmation events unless the identity genuinely changes or the session is reset.

## 3. Consent, Privacy & Session Isolation

- Reuses Stage 7 `RecognitionService` eligibility (`Student.is_active == True` and `Student.consent_given == True`).
- Live tracker state is isolated in `LiveSessionStore` keyed by `(admin_id, live_session_id)`, preventing one administrator from accessing another's live session.
- Raw embeddings are never sent to the browser, and zero `AttendanceRecord` or `ClassSession` rows are created.

## 4. Configuration Values (`.env.example`)

- `RECOGNITION_COSINE_THRESHOLD=0.42`
- `RECOGNITION_AMBIGUITY_MARGIN=0.05`
- `RECOGNITION_CONFIRM_HITS=3`
- `RECOGNITION_CONFIRM_WINDOW=5`
- `LIVE_FRAME_INTERVAL_MS=500`
- `LIVE_MAX_FRAME_DIM=640`
- `LIVE_TRACK_EXPIRATION_FRAMES=6`
- `LIVE_TRACK_IOU_THRESHOLD=0.30`
- `LIVE_MAX_FRAME_BYTES=2097152`

## 5. Known Limitations & How to Test

- Two enrolled students are insufficient to establish general classroom recognition accuracy.
- YuNet and SFace do not provide liveness detection or anti-spoofing.
- **Testing**: Log in as admin, open **Live Recognition** (`/recognition/live`), click **Start Camera**, grant webcam permission, and verify **Pause**, **Resume**, **Stop Camera**, and **3-of-5** confirmation.
