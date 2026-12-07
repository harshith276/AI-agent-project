# CIA-3 Project Report

## VoltVision AI – Autonomous Intelligent Energy Management Agent

**Course:** BTAM531 – Artificial Intelligence  
**Assessment:** Practical / Software Development Assignment  
**Student name and USN:** Harshith.N 2102408015  
**GitHub repository:** https://github.com/harshith276/AI-agent-project.git  
**Submission date:** 7 December 2026

### Abstract
VoltVision AI is a Python-based intelligent energy management system that monitors a simulated household and optimizes appliance load. It uses a model-based utility-driven agent to evaluate possible appliance shutdown combinations and select a feasible action that minimizes power overload and interruption. FastAPI exposes the agent to a React dashboard and lightweight web interface, while SQLite stores appliance states, usage logs and agent decisions. The system provides a feedback loop that verifies the simulated outcome and adapts to changing power demand. No physical devices or paid AI APIs are required.

### Problem statement and objectives
Unnecessary simultaneous appliance use can overload a household power budget. A fixed rule may turn off a device even when another device would meet the power target with less excess reduction. This project implements an agent that observes the environment, represents active devices and permissions, compares alternatives, applies an optimal permitted action and records the result. The objectives are to minimize overload, preserve user control, demonstrate state tracking and make AI decisions explainable.

### System architecture
The React application communicates with FastAPI through authenticated REST endpoints and WebSockets. A Python simulator generates a base household power reading every five seconds. Appliance states, household agent settings, explicit control permissions and priorities are retrieved from SQLite. The agent generates candidate actions, evaluates utility, switches off selected virtual appliances, re-reads the resulting database state and stores the decision. The standalone Agent Lab exposes the same backend without a separate frontend build. Optional Ollama chat provides text advice but does not control devices.

### Classical AI theory
**Agent type:** Model-based utility-based agent. It has a goal (a specified power threshold), an internal appliance/load model, and a utility function for comparing possible successor states. It is not a learning agent; it adapts through replanning rather than model training.

| PEAS | Description |
|---|---|
| Performance | Minimize remaining overload, interruption cost, excess reduction and number of interrupted devices |
| Environment | Simulated household, base load, virtual appliances and household settings |
| Actuators | Turn off permitted virtual appliances, persist actions and display alerts/results |
| Sensors | Simulated base wattage, active appliance states, wattage, household target, permissions and priorities |

Environment: observable current modeled state, uncertain future readings; stochastic in live simulation and deterministic with fixed inputs; sequential; dynamic; discrete appliance states and continuous-valued power; single decision-making agent per household.

### Methodology and algorithm
1. Observe base load and user-owned appliance states.
2. Form an internal state model, read the configured household target and identify permitted active devices. Essential devices are protected. When disabled, monitoring continues but the agent does not shut down appliances.
3. Enumerate all subsets of eligible active appliances, including no action, up to a limit of sixteen devices.
4. Predict resulting watts as base load plus remaining active appliance wattage.
5. Minimize the lexicographic utility loss: (remaining overload, total interruption cost, unnecessary reduction below target, device count). Exact ties are resolved by appliance IDs.
6. Apply the selected shutdowns only to authorized virtual appliances.
7. Re-read the resulting database state, compare it with the predicted result, persist the decision and repeat on the next cycle.

The algorithm has O(n × 2^n) worst-case time for n eligible appliances. The limit ensures bounded computation. A goal that cannot be reached is recorded explicitly. Users choose Low (1), Medium (3) or High (9) interruption cost; Essential devices are always protected.

### Implementation
Python, FastAPI, SQLAlchemy, SQLite, React, Vite and WebSockets. Main files: `energy_agent.py` (reasoning), `simulation.py` (environment), `agent.py` (controls/history), `main.py` (autonomous loop), `EnergyAgent.jsx` (React UI) and `agent_demo.html` (standalone web UI). SQLite stores users, appliances, legacy automation rules, explicit agent settings and permissions, usage logs, refresh tokens and agent decisions. No existing private records were copied into the submission.

### Experimental results
The verified experiment uses manually created virtual appliances with Low priority and explicit shutdown permission. Base load 500 W, heater 1,500 W and washer 700 W produce 2,700 W against a 2,000 W target. Four alternatives are evaluated:

| Action | Predicted W | Utility loss (overload, interruption, excess, count) |
|---|---:|---|
| No action | 2700 | (700, 0, 0, 0) |
| Heater off | 1200 | (0, 1, 800, 1) |
| Washer off | 2000 | (0, 1, 0, 1) |
| Both off | 500 | (0, 2, 1500, 2) |

The agent selects washer off and verifies 2,000 W, a simulated 700 W instantaneous reduction (25.9% of the initial load). This is not a measured bill saving. A subsequent 900 W base load causes the heater to be switched off; a 2,500 W base load produces an unreachable-goal result. Twelve automated tests, including authenticated API and WebSocket tests, SQLite integrity checks and Chromium Agent Lab interaction tests passed. The full React runtime could not be verified in the QA environment. See verification notes for remaining checks.

### Application screenshots
The `screenshots/` folder contains actual Chromium screenshots of the Agent Lab configured appliance experiment and unreachable-goal scenario, captured with the real backend through an in-process QA transport. Add screenshots of the React dashboard after running it locally. See `screenshots/README.md`.

### Conclusion and future scope
VoltVision demonstrates classical AI through state representation, search, utility evaluation, autonomous action and feedback. It solves a simulated energy management problem without requiring hardware or an LLM. Future extensions include real smart-meter integration with proper safety controls, time-series forecasting, cost-aware scheduling, production security hardening.
