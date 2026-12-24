$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$api = Join-Path $root "services\api"
$llama = Join-Path $root "local-ai\bin\llama-server.exe"
$model = Join-Path $root "local-ai\models\Qwen3-4B-Q4_K_M.gguf"
$logs = Join-Path $root "local-ai\logs"
$python = Join-Path $api ".venv\Scripts\python.exe"

New-Item -ItemType Directory -Force -Path $logs | Out-Null
if (!(Test-Path $python)) { throw "Python virtual environment missing. Run scripts\setup-cpu.ps1 first." }
& $python -c "import PIL, imageio_ffmpeg" 2>$null
if ($LASTEXITCODE -ne 0) { throw "CPU renderer dependencies are missing. Run scripts\setup-cpu.ps1 first." }

$apiListener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($apiListener) {
    throw "Port 8000 is already in use. Stop the existing Super-Fast AI Agent backend before running this script."
}

$modelListener = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue
$llmReady = $false
if ($modelListener) {
    try {
        $loaded = Invoke-RestMethod "http://127.0.0.1:8080/v1/models" -TimeoutSec 3
        $ids = @($loaded.data | ForEach-Object { $_.id })
        $llmReady = $ids -contains "qwen3-4b-local"
        if (!$llmReady) { Write-Warning "Port 8080 is serving a different model: $($ids -join ', '). Update .env to match the model, or stop that server before switching." }
    } catch { Write-Warning "Port 8080 is occupied but the model API did not respond: $($_.Exception.Message)" }
}
if (!$modelListener) {
    if ((Test-Path $llama) -and (Test-Path $model)) {
        Write-Host "Starting Qwen3-4B local model in background..." -ForegroundColor Cyan
        Start-Process -FilePath $llama -ArgumentList @(
            "-m", $model,
            "-a", "qwen3-4b-local",
            "--host", "127.0.0.1",
            "--port", "8080",
            "-c", "1024",
            "-t", "2",
            "-ngl", "0"
        ) -WindowStyle Hidden `
          -RedirectStandardOutput (Join-Path $logs "llama-output.log") `
          -RedirectStandardError (Join-Path $logs "llama-error.log")

        for ($i = 0; $i -lt 90; $i++) {
            try {
                $loaded = Invoke-RestMethod "http://127.0.0.1:8080/v1/models" -TimeoutSec 3
                $ids = @($loaded.data | ForEach-Object { $_.id })
                $llmReady = $ids -contains "qwen3-4b-local"
                if ($llmReady) { break }
            } catch { Start-Sleep -Seconds 2 }
        }
    }
}

if ($llmReady) {
    Write-Host "Local LLM is ready." -ForegroundColor Green
} else {
    Write-Warning "Local LLM is unavailable. Chat/coding responses need Qwen, but CPU image and short-video rendering can still run."
}

Write-Host "Starting FastAPI with CPU media renderer enabled..." -ForegroundColor Green
Set-Location $api
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
