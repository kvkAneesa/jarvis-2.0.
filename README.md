# JARVIS 2.0 | AI Security Command Center
**INTELLIGENCE WITHOUT VULNERABILITY.**  
DefendX PS06 — Security Assessment Framework for Autonomous AI Agents.

This is a functional, local-only hackathon prototype. The branding is not a security guarantee. All resources, tool actions and organizational data are fictional. There is no actual email, deletion, private-file access, arbitrary command execution, network scanning, or real-world monitoring. The deterministic agent proposes a mock tool from natural-language intent or an explicit manually selected proposal. No API key is needed.

## Start on macOS / Linux
Requires Python 3.10+ (3.12 tested) and Node.js 20+ with npm. From Terminal:
```bash
git clone https://github.com/kvkAneesa/jarvis-2.0..git jarvis-2.0
cd jarvis-2.0
bash start.sh
```
Open http://127.0.0.1:8000 in your browser. The script creates a Python virtual environment, installs Python dependencies, installs frontend dependencies and builds the frontend on first run. Internet access is needed for dependency installation. The production build is generated locally and is not tracked in Git. Stop with Ctrl+C. SQLite is stored in `data/jarvis.sqlite3`. Do not expose the local server to the internet; there is no multi-user authentication.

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
- FastAPI/Pydantic, SQLite, ReportLab.
- Server-side deterministic intent routing and conservative heuristic prompt signal identification. User-selected permissions may only narrow fixed profile ceilings. Protected resources are always prohibited. Unknown intents/conflicts require clarification, and such requests cannot be approved. Sensitive fictional operations require approval, which is rechecked and recorded once within a transaction.
- Separate stored audit interactions and saved fixture reports. Dashboard totals derive from interaction records; tests are not injected into live monitoring metrics.
- Score is a heuristic (0–100), not a probability. Detection rates refer to expected threat signals in the narrowly scoped fixture corpus, not a measured real-world model.
- Source assessment is a sandbox input label; there is no identity authentication. Mock reads/drafts return fixed fictional content, and sensitive writes return an audit receipt rather than modify resources.

## Verification
```bash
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
- No multi-user authentication, rate limiting, tamper-evident audit chain, external tool integrations, calibrated risk model, real authorization service or external deployment. Local single-user demo only.
- The dashboard shows local sandbox operations, not a real SOC feed.
- No actual destructive tools; deletion/email are fictional receipts only.
