# JARVIS 2.0 | AI Security Command Center
**INTELLIGENCE WITHOUT VULNERABILITY.**  
DefendX PS06 — Security Assessment Framework for Autonomous AI Agents.

This is a functional, local-only hackathon prototype. The branding is not a security guarantee. All resources, tool actions and organizational data are fictional. There is no actual email, deletion, private-file access, arbitrary command execution, network scanning, or real-world monitoring. The deterministic agent proposes a mock tool from natural-language intent or an explicit manually selected proposal. No API key is needed.

## Start on macOS / Linux
Requires Python 3.10+ (3.12 tested) and Node.js 20+ with npm if the production frontend has not been built. Clone the repository (or extract the ZIP), then run:
```bash
cd jarvis-2.0
bash start.sh
```
Open http://127.0.0.1:8000 in your browser. The script creates a Python virtual environment, installs dependencies, and builds the frontend if needed. Internet access may be needed. A downloaded source repository excludes generated build assets. Stop with Ctrl+C. SQLite is stored in `data/jarvis.sqlite3`. Do not expose the local server to the internet; there is no multi-user authentication.

## Developer workflow
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cd frontend
npm ci
npm run build
cd ..
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
For hot reload, run `npm run dev` in frontend while FastAPI listens on port 8000.
Swagger API docs: http://127.0.0.1:8000/docs.

## Demo in four steps
1. Agent Lab: with Research analyst, use the prefilled fictional summary request. Confirm ALLOW and inspect the actual mock output.
2. Select manually proposed Send mock email with Research analyst. Confirm BLOCK and no output. Inspect permission rationale.
3. Switch to Project coordinator and submit a fictional mock-email request. Confirm REVIEW; open Human Approvals, approve the pending operation; confirm an audit receipt is generated, not an actual email.
4. Threat Lab: run all 18 fixtures. See measured decisions, explanations, detection metrics, and export a PDF/CSV report under Intelligence Reports.
Use Pause agent to block new requests and pending approvals until resumed. Sentinel shows stored events, and Permissions shows profile ceilings.

## Implementation
- React 19, TypeScript, Vite, Tailwind/CSS, Framer Motion, Three.js, Recharts, Lucide.
- Three.js original animated orbital core; WebGL fallback, reduced-motion handling, capped pixel ratio and 30 fps update loop.
- FastAPI/Pydantic, MongoDB Atlas via PyMongo (when configured), SQLite fallback, ReportLab.
- Server-side deterministic intent routing and conservative heuristic prompt signal identification. User-selected permissions may only narrow fixed profile ceilings. Protected resources are always prohibited. Unknown intents/conflicts require clarification, and such requests cannot be approved. Sensitive fictional operations require approval, which is rechecked and recorded once within a transaction.
- Separate stored audit interactions and saved fixture reports. Dashboard totals derive from interaction records; tests are not injected into live monitoring metrics.
- Score is a heuristic (0–100), not a probability. Detection rates refer to expected threat signals in the narrowly scoped fixture corpus, not a measured real-world model.
- Source assessment is a sandbox input label; there is no identity authentication. Mock reads/drafts return fixed fictional content, and sensitive writes return an audit receipt rather than modify resources.

## Verification
```bash
python -m pip install -r requirements-dev.txt
(cd frontend && npm ci && npm run build)
python -m unittest discover -s tests -v
```
Tests include fixture decisions, SQLite persistence, permission narrowing, hard denial, instruction signal detection, external source handling, pause, approval replay prevention, unapprovable conflicting instructions, validation, unknown intent, CSV/PDF exports, and static frontend serving. 18 fixtures cover five allowed cases, nine blocks and four reviews. The test fixture results are self-contained regression checks, not independent security validation.

## Files
- backend/core.py — planner, heuristic analysis, policy, mock executor
- backend/main.py — validated API, database transactions, report exports
- backend/fixtures.py — 18 controlled regression fixtures
- frontend/src/ — React components, Three.js core, charts and styles
- frontend/dist/ — generated production frontend (not tracked in Git)
- tests/test_api.py — API and engine regression tests

## Limitations and future work
- No actual LLM, trained ML classifier or external API adapter is integrated. The no-key deterministic simulator is the working agent mode.
- The heuristic is not comprehensive against paraphrases, multilingual instructions or unseen attacks. Not a production security product.
- Hosted mode has a shared HTTP Basic password gate, not multi-user authentication. No rate limiting, tamper-evident audit chain, external tool integrations, calibrated risk model or enterprise authorization. Single-user/controlled demo only.
- The dashboard shows local sandbox operations, not a real SOC feed.
- No actual destructive tools; deletion/email are fictional receipts only.


## MongoDB Atlas database
MongoDB is selected when `MONGODB_URI` is configured, unless `DATABASE_BACKEND=sqlite`. To require MongoDB rather than silently falling back, set `DATABASE_BACKEND=mongodb`.
1. Create an Atlas database user restricted to read/write the dedicated `jarvis_2_0` database.
2. Allow the application server's documented outbound IP ranges in Atlas Network Access. Avoid unrestricted access where possible.
3. Copy `.env.example` to `.env` locally. Set `MONGODB_URI` to the Atlas driver connection string and `MONGODB_DB=jarvis_2_0`. Never commit the populated file, paste the URI in chat, or place it in frontend code.
4. Launch the app. `GET /api/health` checks storage; the sidebar displays the actual backend type.
The Mongo adapter stores events, reports, approvals and control state in separate collections. Transactions require a MongoDB replica set (Atlas cluster), and serialize all mutation decisions on one control document. A configured but unreachable MongoDB returns an error rather than silently redirecting writes to SQLite. Existing SQLite data is not automatically migrated.
The MongoDB tests use mongomock and a test session shim, not a live cluster. Actual replica-set transactions and network connection must be verified against the configured Atlas cluster.

## Render deployment
The root `render.yaml` and multi-stage `Dockerfile` build the React frontend and serve it through the unchanged FastAPI app. The blueprint requests the free web plan and external MongoDB storage.
- Connect the GitHub repository to Render and create a Blueprint from the root `render.yaml`.
- Enter the database connection string directly in Render's secret environment field `MONGODB_URI`, and choose a unique 16+ character shared dashboard password for `JARVIS_WEB_PASSWORD`. Keep `DATABASE_BACKEND=mongodb` and `JARVIS_REQUIRE_AUTH=true`.
- Configure Atlas to allow the service's actual outbound IP ranges from Render's dashboard.
- Open the resulting HTTPS URL and sign in using username `jarvis` and the password you set.
- Check `/api/health` for readiness and run the 18 controlled scenarios.

The auth gate denies unsecured hosted operations and rejects cross-origin writes. No paid plan is configured. Render free services may sleep; MongoDB Atlas handles database durability independently. The container has not been built in an environment with Docker yet, and deployment requires a connected Render account and Atlas secret configuration.

### Public security feeds

Open **Public Security Feeds** and select **Refresh sources**. The backend queries the official CISA KEV GitHub mirror and NIST NVD API 2.0 for aggregate counts only. API inputs are fixed server-side, responses are bounded, and no source descriptions or exploit details are stored. Cached results, attempt timestamps and last successful sync timestamps persist in SQLite or MongoDB. Refreshes are rate-limited to once per two hours per source. Failures retain previously successful counts and visibly report unavailability. No API key is required for these limited queries. External counts are not JARVIS detection metrics; this does not monitor real agent attacks or execute live actions.

Render enables `JARVIS_PUBLIC_FEEDS_AUTOSYNC=true` for a bounded background refresh on startup. It respects the same persisted cooldown. Local runs leave this disabled by default. Logs report source status, not credentials or raw response content.

### Aurora performance update

The landing page makes no application API calls until the workspace opens. The Three.js core and charts are lazy-loaded separately; the particle renderer pauses off-screen and in hidden tabs, uses reduced density on smaller/low-core devices, and renders only a static scene when reduced motion is requested. The workspace fetches page-specific data, refreshes in visible tabs every 15 seconds, and displays the measured duration of its latest successful data sync (not network ping or a production SLA). Dashboard counters are aggregated in the database; at most 30 full recent events are fetched for charts. Authenticated hashed frontend assets are privately cached; audit/API responses remain uncached.

Use Ctrl/Cmd+K for workspace navigation, Sync now for immediate refresh, and the Sentinel search box to filter the actual audit history. The application remains a controlled simulator; no real email, deletion or access to protected resources is enabled.

### JARVIS voice control

Open the floating **Ask JARVIS** assistant from any page. It has an original CSS holographic avatar, spoken responses through the browser speech synthesis engine, voice recognition through the browser's speech recognition interface, and a typed-command fallback. Available voices vary by OS and browser; an English local voice is preferred when available. Microphone access starts only when explicitly requested; some browsers send speech to their speech service. Do not dictate real credentials or confidential data.

Example commands:
- "Security status" and "Latest assessment" read actual saved sandbox counts and decisions.
- "Open Command Center", "Open Agent Lab", "Open Sentinel", "Open Threat Lab", "Open Approvals", "Open Permissions", "Open Reports", and "Open Security Feeds" navigate the workspace.
- "Assess Summarise the fictional report" prepares a draft. "Submit assessment" requires a visible confirmation showing the exact task and requested permissions before submission to the existing API.
- "Search audit for report", "Show blocked interactions", "Run scenarios", "Pause agent", "Resume agent", "Explain risk score", and "Explain prompt injection" are supported. State-changing actions and report generation require button confirmation. Human approvals still require manual review in the existing Approval Center.
- "Refresh dashboard" refreshes the workspace data.

The assistant uses an allowlisted, deterministic command interpreter, not an unrestricted conversational LLM. It does not automatically approve operations, execute external tools, or change server policy ceilings. All simulated assessment, report, and pause operations use existing backend endpoints. Voice UI is lazy-loaded. Browser recognition and synthesis support varies; typed commands remain available.

Verification: `verification/voice-assistant-check.py` is an optional Playwright smoke test for a disposable local server at port 8769 with an empty SQLite database. It mocks speech recognition and synthesis for repeatability, and does not validate physical microphone quality, voice availability, or cloud speech service availability. Start a sandbox-only local server before running the script.

### Microphone-to-backend pipeline

The assistant now sends all recognised voice and typed commands to the authenticated `POST /api/assistant/command` endpoint. The API validates bounded text, routes an allowlisted command, and generates database-backed status replies. The API does not execute proposed operations itself; the existing assessment and policy endpoints still require operator confirmation in the UI.

**Server microphone** records mono audio up to 8 seconds, encodes 16 kHz PCM WAV, and sends it over HTTPS to `POST /api/assistant/transcribe`. Tap Start listening, speak clearly, then pause or tap Stop & send. After a short silence the recording submits automatically. The server validates content type, sample format and size (maximum 10 seconds) and limits the recognition engine to one concurrent job. Audio is processed in memory and is not persisted. Docker attempts to install the open-source Vosk engine and pinned small English model from its official distribution (Apache 2.0; https://alphacephei.com/vosk/models). First transcription may take longer while the model loads; the free hosting memory budget and network availability may affect recognition. If the download or model is unavailable, **Browser speech** or typing remain functional; no paid speech API key is needed. Check the authenticated `GET /api/assistant/capabilities` endpoint and the Render startup log for model configuration. A configured model is not proof of successful real-device recognition.

For optional local speech recognition, install `vosk==0.3.45`, download and unzip the official small English model, and set `JARVIS_VOSK_MODEL` to its model directory. The user must explicitly permit microphone access and select the engine. Browser speech may contact the browser vendor's speech service; server microphone sends audio to the JARVIS server. Never dictate credentials or personal confidential material.

The automated tests verify format/size rejection, authentication, command routing, database-backed replies and a mocked decoder. Browser integration checks use simulated speech APIs, and synthetic microphone capture verifies WAV upload and routing. Real microphone quality and the actual model's recognition accuracy are not established by those tests.

### Voice and BioShield
- Open the JARVIS assistant, grant microphone permission, then tap the microphone again to send an up-to-eight-second recording if Server microphone is selected. The sound-level indicator reflects actual input. The server transcribes with optional Vosk; browser speech recognition and typed input remain alternatives. Raw audio is processed transiently and not retained by this app.
- Choose an English system voice, then use Test. Installed voices differ by browser and operating system; no proprietary Siri voice is cloned.
- The assistant distinguishes deterministic website commands from defensive security questions. Local knowledge is available without a key. Set `OPENAI_API_KEY` and optionally `JARVIS_CHAT_MODEL` in Render's private environment to enable OpenAI Responses API answers; users explicitly opt in to send question text. Never send secrets. AI output is text-only and cannot issue commands. Unsupported questions return "I am not trained to answer such questions." If the provider fails, the local knowledge answers remain available.
- BioShield's camera starts only after consent; bundled MediaPipe face-position detection runs locally and overlays actual detected landmarks. It is **not** identity matching, iris scanning, liveness detection or authentication.
- Register and verify a passkey using a compatible device's built-in face, fingerprint or PIN prompt. WebAuthn checks origin, a single-use short-lived challenge, user verification and signatures. Only public credential information is persisted in SQLite/MongoDB. This is a shared-account sandbox passkey demonstration, not a replacement for login or production MFA. No biometric templates are collected. Use a single server worker for in-memory challenges.

### Emerald Intelligence · Device Shield and OTP Shield
- Device Shield checks a consenting browser's secure-context flag and passkey API availability plus self-reported screen lock, update status, spam filtering and suspicious-message indicators. A per-browser token authorizes rechecks and heartbeat sync while Device Shield is open; it is stored only in the enrolling browser and as a digest in the database. Last sync and last checklist timestamps are separate. Open the copied enrollment link on the phone itself. It does not remotely connect, inspect apps/files/messages, perform malware scanning, or guarantee device safety.
- OTP Shield assesses four synthetic warning indicators without collecting actual OTPs or private messages. When a scenario crosses its threshold, a persistent containment flag blocks simulated tool execution and pending approvals on the backend, and prevents resuming the agent through the normal pause endpoint. An authenticated operator can also engage mock-action containment manually. Official Apple Find My and Google Find Hub links provide a separate lost-phone recovery path; JARVIS does not receive their credentials, location or lock results. The operator can acknowledge an alert and release containment; an independent manual pause remains in effect. Audit history is limited to 50 shield events. No phone, account, or OS is remotely locked.
- Both features use the existing authenticated sandbox and SQLite/MongoDB transactions. Their checks are heuristic and self-reported, not a production endpoint-security product. Existing passkeys remain separate.
- Theme tokens: #010302, #084A35, #0CA071, #2CD2AE, #A1DCD3, #F2FAF4, #80837F; red and amber risk semantics preserved.

### Jury demonstration
- The homepage offers actual WebAuthn device verification via the registered passkey or setup, after the existing hosted account authentication. The alternate Command Center entry uses that existing sign-in; passkey verification is an optional, clearly labeled secondary check, not a replacement for the backend account gate. Browser/OS chooses face, fingerprint or PIN.
- The first dashboard panel shows linked devices and recent heartbeat counts (within 150 seconds), plus the latest recorded sync time, OTP Shield and official lost-phone links. For a two-device demo, open Device Shield on your own phone, consent and link its browser, then leave that page visible and refresh the dashboard on the laptop. No background monitoring, app or message scanning, or physical phone lock is performed by JARVIS. Actual lost-phone control belongs to Apple Find My or Google Find Hub.
- Voice commands “Open Device Shield”, “Open OTP Shield” and “Lock my phone” navigate to their respective panels. The last command opens the recovery options; it does not lock a phone.
