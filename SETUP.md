# Setup

Follow the Quick Start in [README.md](README.md). All integration changes are already included; no source code modifications are required.

If port 8000 or 5173 is occupied, stop the previous VoltVision server before starting the new project. Use a new synthetic account. The original private database and environment files are intentionally not supplied. To avoid dependency installation issues, use Python 3.11/3.12 and Node 22.12+. If the React install fails, use the same Python backend and its built-in Agent Lab at http://localhost:8000/agent-lab. If the backend cannot start, read the first error in its terminal and verify that pip installed requirements successfully.
