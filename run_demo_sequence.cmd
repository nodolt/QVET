@echo off
REM QVET.AI demo sequence  -  use CMD from repo root (not PowerShell $env: syntax)
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [QVET.AI] Create venv first: py -3.11 -m venv .venv
  exit /b 1
)

call ".venv\Scripts\activate.bat"
pip install -q colorama rich ultralytics opencv-python eclipse-sumo traci sumolib 2>nul

set QVET_FORCE_COLOR=1
python -m qvet_demo.cli.qvet demo-sequence --video .\sample_videos\street.mp4 --camera-profile qvet_demo\config\camera_profiles\street.yaml %*
exit /b %ERRORLEVEL%
