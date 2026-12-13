@echo off
setlocal
cd /d "%~dp0.."
where qcc >nul 2>nul
if errorlevel 1 (
  echo ERROR: QNX SDP environment is not configured. Run qnxsdp-env.bat first.
  exit /b 2
)
python scripts\build.py --qnx
exit /b %ERRORLEVEL%
