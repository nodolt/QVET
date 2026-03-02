# QVET.AI demo sequence - automated end-to-end corridor run
Set-Location $PSScriptRoot

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Error "[QVET.AI] Create venv first: py -3.11 -m venv .venv"
    exit 1
}

& ".\.venv\Scripts\Activate.ps1"
pip install -q colorama rich ultralytics opencv-python eclipse-sumo traci sumolib 2>$null

$env:QVET_FORCE_COLOR = "1"
python -m qvet_demo.cli.qvet demo-sequence `
    --video .\sample_videos\street.mp4 `
    --camera-profile qvet_demo\config\camera_profiles\street.yaml `
    @args
exit $LASTEXITCODE
