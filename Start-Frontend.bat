@echo off
cd /d "%~dp0frontend"
where npm >nul 2>&1
if errorlevel 1 goto fail
call npm ci --no-audit --no-fund
if errorlevel 1 goto fail
call npm run dev
if errorlevel 1 goto fail
exit /b 0
:fail
echo React setup failed. Check Node.js 22.12+ and internet connection.
echo You can still use the Python-powered Agent Lab at http://localhost:8000/demo once the backend is ready.
pause
exit /b 1
