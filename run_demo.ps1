Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-QvetMessage {
    param(
        [Parameter(Mandatory = $true)][string]$Message,
        [ConsoleColor]$Color = [ConsoleColor]::Cyan
    )
    Write-Host "[QVET.AI Demo] $Message" -ForegroundColor $Color
}

function Invoke-QvetStep {
    param(
        [Parameter(Mandatory = $true)][string]$Label,
        [Parameter(Mandatory = $true)][string]$Command,
        [Parameter()][string[]]$Arguments = @()
    )

    Write-QvetMessage -Message $Label -Color Yellow
    & $Command @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Step failed: $Label (exit code $exitCode)."
    }
    Write-QvetMessage -Message "Completed: $Label" -Color Green
}

try {
    Set-Location -Path $PSScriptRoot
    Write-QvetMessage -Message "Starting QVET.AI end-to-end demo run..." -Color Magenta

    $activateScript = Join-Path $PSScriptRoot ".venv\Scripts\Activate.ps1"
    if (-not (Test-Path $activateScript)) {
        throw "Virtual environment not found at '$activateScript'. Create it first."
    }

    Write-QvetMessage "Activating Python virtual environment (.venv)..."
    . $activateScript
    Write-QvetMessage "Virtual environment active."

    Invoke-QvetStep -Label "Running fixed-time baseline simulation" -Command "python" -Arguments @(
        "-m", "qvet_demo.run_fixed_time", "--gui"
    )

    Invoke-QvetStep -Label "Running adaptive QVET controller simulation" -Command "python" -Arguments @(
        "-m", "qvet_demo.run_qvet_ai", "--gui"
    )

    Invoke-QvetStep -Label "Generating demo technical report" -Command "python" -Arguments @(
        "-m", "qvet_demo.cli.qvet", "report"
    )

    Write-QvetMessage -Message "Launching Streamlit dashboard at http://localhost:8501 ..." -Color Yellow
    & streamlit run qvet_demo/dashboard.py
    $streamlitExit = $LASTEXITCODE
    if ($streamlitExit -ne 0) {
        throw "Dashboard failed to start (exit code $streamlitExit)."
    }
}
catch {
    Write-QvetMessage -Message "Demo stopped: $($_.Exception.Message)" -Color Red
    exit 1
}
