$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$api = Join-Path $root "services\api"
$llama = Join-Path $root "local-ai\bin\llama-server.exe"
$model = Join-Path $root "local-ai\models\Qwen3-4B-Q4_K_M.gguf"
$logs = Join-Path $root "local-ai\logs"
$python = Join-Path $api ".venv\Scripts\python.exe"
$envFile = Join-Path $root ".env"

$localLlmApiKey = ""
if (Test-Path $envFile) {
    $keySetting = Get-Content $envFile | Where-Object { $_ -match '^\s*LOCAL_LLM_API_KEY\s*=' } | Select-Object -First 1
    if ($keySetting -match '^\s*LOCAL_LLM_API_KEY\s*=\s*(.*?)\s*$') {
        $localLlmApiKey = $matches[1]
        if ($localLlmApiKey.Length -ge 2 -and
            (($localLlmApiKey.StartsWith('"') -and $localLlmApiKey.EndsWith('"')) -or
             ($localLlmApiKey.StartsWith("'") -and $localLlmApiKey.EndsWith("'")))) {
            $localLlmApiKey = $localLlmApiKey.Substring(1, $localLlmApiKey.Length - 2)
        }
    }
}
$localLlmApiKeyConfigured = $localLlmApiKey -and $localLlmApiKey.ToLowerInvariant() -notin @("not-needed", "none", "null")
$localLlmApiKeyFile = Join-Path $env:LOCALAPPDATA "Super-Fast-AI-Agent\llama-api-keys.txt"
$llmHeaders = @{}

if ($localLlmApiKeyConfigured) {
    $keyDirectory = Split-Path -Parent $localLlmApiKeyFile
    New-Item -ItemType Directory -Force -Path $keyDirectory | Out-Null
    [System.IO.File]::WriteAllText($localLlmApiKeyFile, $localLlmApiKey, [System.Text.Encoding]::ASCII)

    $identitySid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    & icacls.exe $localLlmApiKeyFile /inheritance:r /grant:r `
        "*${identitySid}:(F)" "*S-1-5-18:(F)" "*S-1-5-32-544:(F)" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Unable to restrict permissions on the local model API key file." }
    $llmHeaders.Authorization = "Bearer $localLlmApiKey"
} else {
    Write-Warning "LOCAL_LLM_API_KEY is missing or a placeholder. Do not expose the local model through a tunnel."
}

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
        $loaded = Invoke-RestMethod "http://127.0.0.1:8080/v1/models" -Headers $llmHeaders -TimeoutSec 3
        $ids = @($loaded.data | ForEach-Object { $_.id })
        $llmReady = $ids -contains "qwen3-4b-local"
        if ($llmReady -and $localLlmApiKeyConfigured) {
            try {
                Invoke-RestMethod "http://127.0.0.1:8080/v1/models" -TimeoutSec 3 | Out-Null
                $llmReady = $false
                Write-Warning "The model on port 8080 accepts unauthenticated requests. Stop it and rerun this script to enable API-key protection."
            } catch {
                $statusCode = 0
                if ($_.Exception.Response -and $_.Exception.Response.StatusCode) {
                    $statusCode = [int]$_.Exception.Response.StatusCode
                }
                if ($statusCode -notin @(401, 403)) {
                    $llmReady = $false
                    Write-Warning "Could not verify API-key protection on the model: $($_.Exception.Message)"
                }
            }
        }
        if (!$llmReady) { Write-Warning "Port 8080 is serving a different model: $($ids -join ', '). Update .env to match the model, or stop that server before switching." }
    } catch { Write-Warning "Port 8080 is occupied but the model API did not respond: $($_.Exception.Message)" }
}
if (!$modelListener) {
    if ((Test-Path $llama) -and (Test-Path $model)) {
        Write-Host "Starting Qwen3-4B local model in background..." -ForegroundColor Cyan
        $llamaArguments = @(
            "-m", $model,
            "-a", "qwen3-4b-local",
            "--host", "127.0.0.1",
            "--port", "8080",
            "-c", "1024",
            "-t", "2",
            "-ngl", "0"
        )
        if ($localLlmApiKeyConfigured) {
            $llamaArguments += @("--api-key-file", $localLlmApiKeyFile)
        }
        Start-Process -FilePath $llama -ArgumentList $llamaArguments -WindowStyle Hidden `
          -RedirectStandardOutput (Join-Path $logs "llama-output.log") `
          -RedirectStandardError (Join-Path $logs "llama-error.log")

        for ($i = 0; $i -lt 180; $i++) {
            try {
                $loaded = Invoke-RestMethod "http://127.0.0.1:8080/v1/models" -Headers $llmHeaders -TimeoutSec 2
                $ids = @($loaded.data | ForEach-Object { $_.id })
                $llmReady = $ids -contains "qwen3-4b-local"
                if ($llmReady) { break }
            } catch { Start-Sleep -Seconds 2 }
        }
    }
}

if ($llmReady) {
    if ($localLlmApiKeyConfigured) {
        Write-Host "Local LLM is ready with API-key authentication enabled." -ForegroundColor Green
    } else {
        Write-Host "Local LLM is ready on loopback. Do not expose it through a public tunnel without an API key." -ForegroundColor Green
    }
} else {
    Write-Warning "Local LLM is unavailable. Chat/coding responses need Qwen, but CPU image and short-video rendering can still run."
}

Write-Host "Starting FastAPI with CPU media renderer enabled..." -ForegroundColor Green
Set-Location $api
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
