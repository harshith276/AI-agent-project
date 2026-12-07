@echo off
cd /d "%~dp0"
start "VoltVision Backend" cmd /k call "%~dp0Start-Backend.bat"
start "VoltVision React Frontend" cmd /k call "%~dp0Start-Frontend.bat"
echo Both terminals started. When they are ready, open http://localhost:5173
echo For the no-Node AI Agent Lab, open http://localhost:8000/demo
pause
