# Local backup schedule target. Use a stopped local profile and separate restricted trust directory.
param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][string]$Service,
    [Parameter(Mandatory)][string]$Sink,
    [Parameter(Mandatory)][string]$Trust
)
$ErrorActionPreference = 'Stop'
foreach ($Action in 'dry-run', 'backup', 'verify', 'age') {
    & $Python -B -m scripts.pilot_backup $Action $Service $Sink $Trust
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
