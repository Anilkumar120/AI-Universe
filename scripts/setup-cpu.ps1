$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$api = Join-Path $root "services\api"
$venvPython = Join-Path $api ".venv\Scripts\python.exe"

if (!(Test-Path $venvPython)) {
    Write-Host "Creating Python 3.13 virtual environment..." -ForegroundColor Cyan
    py -3.13 -m venv (Join-Path $api ".venv")
}

if (!(Test-Path $venvPython)) {
    throw "Python virtual environment was not created. Check that Python 3.13 is installed."
}

Write-Host "Installing CPU renderer and API dependencies..." -ForegroundColor Cyan
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r (Join-Path $api "requirements.txt")

if ($LASTEXITCODE -ne 0) {
    throw "Python dependency installation failed. Review the pip error above."
}

Write-Host "CPU renderer setup completed." -ForegroundColor Green
Write-Host "No remote ComfyUI, dedicated NVIDIA GPU server, or Docker is required for procedural CPU media and browser-based low-poly 3D demo. Browser 3D needs WebGL 2 support on the visitor device."
