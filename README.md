# VoltVisionAI ⚡

**Autonomous Intelligent Energy Management Agent**  
BTAM531 – Artificial Intelligence | CIA-3 | Python + FastAPI + React + SQLite

VoltVisionAI is a software-only household energy management platform that continuously observes simulated electrical load and virtual appliances, searches authorized shutdown combinations, evaluates utility and performs the best permitted action. It verifies the resulting state and stores a persistent decision history. A separate optional local LLM, Qwen2.5-Coder through Ollama, provides contextual energy advice.

> **Scope:** All electrical measurements and appliance actions are simulated. Tariffs are illustrative. The decision engine uses classical AI search, not trained ML or an LLM.

## Features

- Real-time simulated power monitoring and daily/weekly analytics
- User-defined household power limit; live or manual base load
- Autonomous optimization when enabled, plus immediate optimization on demand
- Explicit shutdown permissions and appliance priorities; essential devices protected
- Explainable alternative actions, utility scores, result verification and decision history
- Account authentication and account-scoped telemetry
- Local Ollama energy advisor (optional)
- Standalone Agent Lab using the same Python backend

## Screenshots

### Live dashboard
![Dashboard](screenshots/01-dashboard.png)

### Intelligent Energy Agent
![Agent configuration](screenshots/05-agent-settings.png)

### Actual controlled optimization
![Decision #45](screenshots/06-agent-reasoning.png)

### Permissions and priorities
![Appliance permissions](screenshots/12-permissions.png)

### Persistent memory and local LLM
![Decision history](screenshots/09-decision-history.png)
![Local assistant](screenshots/10-llm-assistant.png)

## Architecture

```text
React UI <--- REST / WebSocket ---> FastAPI
                                      |
             Simulator --> Observe --> State
                                      |
                     Search --> Utility --> Act
                                      |
                         Verify --> SQLite history
                                      |
                           Next autonomous cycle

Optional advisory path: FastAPI /api/ai/chat --> Ollama / Qwen
```

## Classical AI

**Agent type:** Model-based utility-based intelligent agent.

| PEAS | Implementation |
| --- | --- |
| Performance | Minimize overload, interruption cost, unnecessary reduction and shutdown count |
| Environment | Simulated home, virtual appliances, user target |
| Actuators | Switch off authorized virtual appliances, persist outcomes |
| Sensors | Base watts, appliance state and rating, permissions, priorities, target |

The environment is currently observable within the simulation, sequential, dynamic, stochastic in live mode, and hybrid discrete/continuous. Manual mode holds base load constant until the user changes it.

For a candidate shutdown subset S, compute:

```text
before = base + sum(active appliance watts)
after = before - sum(watts in S)
loss = (max(0, after - target),
        sum(interruption costs in S),
        max(0, target - after),
        len(S))
```

The planner minimizes this tuple lexicographically. Low = 1, Medium = 3, High = 9; essential devices are excluded. Bounded exhaustive subset search evaluates at most 2^n combinations when overloaded, with worst-case time O(n × 2^n). At more than 16 eligible devices, the agent records `search_limit` without executing a shutdown. Within-limit states require no shutdown. Unreachable targets are reported explicitly, with the best permitted reduction when available. The agent never automatically switches appliances back on.

## Actual local experiment — Decision #45

5 December 2026. Manual base load 500 W; AC 1,500 W (Low) and Microwave 1,000 W (High) both ON and authorized; target 2,500 W.

| Candidate shutdown | Expected W | Loss |
| --- | ---: | --- |
| None | 3,000 | (500, 0, 0, 0) |
| AC | 1,500 | (0, 1, 1000, 1) |
| Microwave | 2,000 | (0, 9, 500, 1) |
| Both | 500 | (0, 10, 2000, 2) |

**Result:** AC OFF, Microwave ON; 4 alternatives evaluated; 1,500 W after action; target met and simulated state verified. This is a 50% instantaneous simulated power reduction, not measured kWh or bill savings.

## Quick start (Windows PowerShell)

Prerequisites: Python 3.11 or 3.12, Node.js 22.12+ on a compatible release line, npm, Git (to clone). Initial package installation requires internet. Ollama is optional.

Open the project root in VS Code. For a fresh installation, run in Terminal 1:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Keep it running. In Terminal 2, starting at the project root:

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

| Service | Local address |
| --- | --- |
| React app | http://localhost:5173 |
| API docs | http://127.0.0.1:8000/docs |
| Standalone Agent Lab | http://127.0.0.1:8000/agent-lab |

Create a synthetic account and complete onboarding. The backend creates a clean SQLite database automatically. No private database, `.env`, paid key or Ollama is required for optimization. With default configuration, the signing key changes on backend restart, so sign in again if needed.

If the dependencies are already installed, skip virtual environment creation and installation. The Windows batch launchers are optional.

### Optional local LLM

Install Ollama for Windows, then in another terminal:

```powershell
ollama list
ollama pull qwen2.5-coder:1.5b
```

If the service is not running, use `ollama serve` (do not start a second instance if port 11434 is in use). Check http://127.0.0.1:11434/api/tags and open Volt AI in the application. The backend defaults to this local Ollama address and model. Chat is stateless and advisory only; it does not execute appliance actions.

## Reproduce the controlled experiment

1. Disable the Energy Agent and save settings before arranging the experiment.
2. Create or use a 1,500 W AC and a 1,000 W Microwave; turn both ON and all other appliances OFF.
3. In Automations, allow shutdown for both. Set AC Low and Microwave High.
4. Select Manual Load, enter 500 W base load and target 2,500 W. Enable the agent and save.
5. The background cycle may optimize immediately; inspect decision history for the four-alternative decision. If needed, use Optimize Energy Now. AC should switch OFF and Microwave remain ON.
6. To test impossible goals, set base load above the target. To test no action, set a target at or above the current load.

## Repository layout

```text
VoltVisionAI/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── models/
│   │   ├── services/energy_agent.py
│   │   └── main.py
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   ├── src/
│   ├── package.json
│   └── package-lock.json
├── docs/
├── screenshots/
├── README.md
├── SETUP.md
└── .gitignore
```

The API exposes authenticated agent state, settings, permissions, optimize and decisions endpoints under `/api/agent`. SQLite stores usage, settings, permissions and decision history; no personal database is distributed.

## Testing

From `backend`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

From `frontend`:

```powershell
npm run build
```

The included QA logs record 8 planner/database tests and 4 API integration tests passing. The student's subsequent local run reported 12/12 passing in 15.255 s; the local Vite build reported 2,764 modules transformed and completed in 2.38 s. The recorded local controlled experiment and LLM screenshots provide additional acceptance evidence. These are scoped tests, not a guarantee of zero bugs.

## Limitations and future work

- No physical smart-meter/IoT integration; virtual appliances only.
- Current accumulated cost and projected monthly cost use illustrative slabs.
- Exponential search is bounded; larger installations need another optimizer.
- LLM output can be inaccurate; the deterministic decision engine is independent of it.
- Future work: forecasting, scheduling, hardware safety controls and production hardening.

## Documentation

- [Project report (PDF)](docs/VoltVisionAI_Project_Report.pdf)
- [Editable project report (Word)](docs/VoltVisionAI_Project_Report.docx)
- [Viva preparation](docs/VOLT_VIVA.md)
- [QA verification](docs/VERIFICATION.md)
- [Test outputs](docs/test-results.txt)

This project was developed for an academic software assignment. Do not commit private `.env` files, databases, tokens, virtual environments, `node_modules`, build artifacts or personal screenshots. The supplied screenshots have visible account identifiers masked.
