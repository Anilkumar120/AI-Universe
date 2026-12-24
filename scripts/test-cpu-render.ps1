$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$base = "http://127.0.0.1:8000"
$envFile = Join-Path $root ".env"
$headers = @{}

if (Test-Path $envFile) {
    $line = Get-Content $envFile | Where-Object { $_ -match '^\s*API_AUTH_TOKEN\s*=' } | Select-Object -Last 1
    if ($line) {
        $token = ($line -split "=", 2)[1].Trim().Trim('"').Trim("'")
        if ($token) { $headers.Authorization = "Bearer $token" }
    }
}

function Wait-GenerationJob {
    param([string]$JobId, [string]$Label, [int]$TimeoutSeconds = 1800)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        $job = Invoke-RestMethod -Uri "$base/api/jobs/$JobId" -Headers $headers -TimeoutSec 20
        $progressValue = 0
        if ($null -ne $job.progress) { $progressValue = [int]$job.progress }
        Write-Host ("{0}: {1} · {2}%" -f $Label, $job.status, $progressValue)
        if ($job.status -eq "completed") { return $job }
        if ($job.status -in @("failed", "needs_configuration")) {
            throw "$Label failed: $($job.error)"
        }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    throw "$Label did not finish within $TimeoutSeconds seconds. Job ID: $JobId"
}

$downloadDir = Join-Path $root "cpu-test-downloads"
New-Item -ItemType Directory -Force -Path $downloadDir | Out-Null

Write-Host "Creating CPU Hanuman Ji image..." -ForegroundColor Cyan
$imageJob = Invoke-RestMethod -Method Post -Uri "$base/api/jobs" -Headers $headers -ContentType "application/json" -Body (@{
    kind = "image"
    generation_mode = "text-to-image"
    prompt = "Create a respectful devotional cartoon illustration of Hanuman Ji with a golden crown, gada, temple and sunrise"
    platform = "general"
    aspect_ratio = "1:1"
    quality = "sd"
    width = 768
    height = 768
} | ConvertTo-Json -Depth 6)
$imageJob = Wait-GenerationJob -JobId $imageJob.id -Label "Image render"
Invoke-WebRequest -Uri "$base/api/jobs/$($imageJob.id)/assets/0?download=true" -Headers $headers -OutFile (Join-Path $downloadDir "hanuman-ji.png")

Write-Host "Creating short CPU cartoon MP4..." -ForegroundColor Cyan
$videoJob = Invoke-RestMethod -Method Post -Uri "$base/api/jobs" -Headers $headers -ContentType "application/json" -Body (@{
    kind = "video"
    generation_mode = "text-to-video"
    prompt = "A devotional cartoon scene of Hanuman Ji with a warm sunrise, slow cinematic zoom and glowing flower petals"
    platform = "youtube-shorts"
    aspect_ratio = "9:16"
    quality = "sd"
    duration_seconds = 5
    fps = 5
    output_format = "mp4"
} | ConvertTo-Json -Depth 6)
$videoJob = Wait-GenerationJob -JobId $videoJob.id -Label "Video render"
Invoke-WebRequest -Uri "$base/api/jobs/$($videoJob.id)/assets/1?download=true" -Headers $headers -OutFile (Join-Path $downloadDir "hanuman-ji-cartoon.mp4")

Write-Host "CPU generation test completed. Files saved to: $downloadDir" -ForegroundColor Green
Get-ChildItem $downloadDir | Select-Object Name,Length
