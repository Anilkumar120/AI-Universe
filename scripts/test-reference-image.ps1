param(
    [Parameter(Mandatory = $true)]
    [ValidateScript({ Test-Path -LiteralPath $_ -PathType Leaf })]
    [string]$ImagePath,
    [string]$ImagePrompt = "Use my uploaded reference image as the source. Apply a cinematic blue-and-gold color grade, sharper details, subtle vignette and keep the original subject unchanged.",
    [string]$VideoPrompt = "Animate my uploaded reference image as the source with a slow camera push-in, floating flower petals, soft golden light beams and gentle cinematic motion. Keep the original subject unchanged."
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$apiBase = "http://127.0.0.1:8000"
$envFile = Join-Path $root ".env"
$headers = @{}

if (Test-Path -LiteralPath $envFile) {
    $tokenLine = Get-Content -LiteralPath $envFile | Where-Object { $_ -match '^\s*API_AUTH_TOKEN\s*=' } | Select-Object -Last 1
    if ($tokenLine) {
        $token = ($tokenLine -split "=", 2)[1].Trim().Trim('"').Trim("'")
        if ($token) { $headers.Authorization = "Bearer $token" }
    }
}

function Wait-GenerationJob {
    param([string]$JobId, [string]$Label, [int]$TimeoutSeconds = 1800)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        $job = Invoke-RestMethod -Uri "$apiBase/api/jobs/$JobId" -Headers $headers -TimeoutSec 20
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

$downloadDir = Join-Path $root "reference-test-downloads"
New-Item -ItemType Directory -Force -Path $downloadDir | Out-Null

Write-Host "Checking API health..." -ForegroundColor Cyan
$health = Invoke-RestMethod -Uri "$apiBase/health" -Headers $headers
if (!$health.ok) { throw "Backend health check failed." }

Write-Host "Uploading your reference image..." -ForegroundColor Cyan
Add-Type -AssemblyName System.Net.Http
$client = New-Object System.Net.Http.HttpClient
$multipart = New-Object System.Net.Http.MultipartFormDataContent
$fileStream = [System.IO.File]::OpenRead((Resolve-Path -LiteralPath $ImagePath).Path)
$fileContent = New-Object System.Net.Http.StreamContent($fileStream)
$extension = [System.IO.Path]::GetExtension($ImagePath).ToLowerInvariant()
$mimeType = switch ($extension) {
    ".png" { "image/png" }
    ".jpg" { "image/jpeg" }
    ".jpeg" { "image/jpeg" }
    ".webp" { "image/webp" }
    default { throw "Use a PNG, JPG, JPEG or WEBP reference image." }
}
$fileContent.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse($mimeType)
$multipart.Add($fileContent, "file", [System.IO.Path]::GetFileName($ImagePath))
if ($headers.Authorization) { $client.DefaultRequestHeaders.Authorization = [System.Net.Http.Headers.AuthenticationHeaderValue]::new("Bearer", $headers.Authorization.Substring(7)) }
try {
    $uploadResponse = $client.PostAsync("$apiBase/api/uploads", $multipart).GetAwaiter().GetResult()
    $uploadText = $uploadResponse.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    if (!$uploadResponse.IsSuccessStatusCode) { throw "Upload failed ($([int]$uploadResponse.StatusCode)): $uploadText" }
    $uploaded = $uploadText | ConvertFrom-Json
}
finally {
    $fileStream.Dispose()
    $multipart.Dispose()
    $client.Dispose()
}

Write-Host "Reference uploaded: $($uploaded.id)" -ForegroundColor Green

Write-Host "Creating image from the uploaded source..." -ForegroundColor Cyan
$imageBody = @{
    kind = "image"
    prompt = $ImagePrompt
    width = 768
    height = 768
    input_asset_id = $uploaded.id
    generation_mode = "image-to-image"
    platform = "general"
    aspect_ratio = "1:1"
    quality = "sd"
} | ConvertTo-Json -Depth 6
$imageJob = Invoke-RestMethod -Method Post -Uri "$apiBase/api/jobs" -Headers $headers -ContentType "application/json" -Body $imageBody
$imageJob | ConvertTo-Json -Depth 8
$imageJob = Wait-GenerationJob -JobId $imageJob.id -Label "Reference image render"
Invoke-WebRequest -Uri "$apiBase/api/jobs/$($imageJob.id)/assets/0?download=true" -Headers $headers -OutFile (Join-Path $downloadDir "reference-edited.png")

Write-Host "Creating video from the same uploaded source..." -ForegroundColor Cyan
$videoBody = @{
    kind = "video"
    prompt = $VideoPrompt
    width = 640
    height = 360
    input_asset_id = $uploaded.id
    generation_mode = "image-to-video"
    platform = "youtube-shorts"
    aspect_ratio = "9:16"
    quality = "sd"
    duration_seconds = 5
    fps = 5
    output_format = "mp4"
} | ConvertTo-Json -Depth 6
$videoJob = Invoke-RestMethod -Method Post -Uri "$apiBase/api/jobs" -Headers $headers -ContentType "application/json" -Body $videoBody
$videoJob | ConvertTo-Json -Depth 8
$videoJob = Wait-GenerationJob -JobId $videoJob.id -Label "Reference video render"
Invoke-WebRequest -Uri "$apiBase/api/jobs/$($videoJob.id)/assets/1?download=true" -Headers $headers -OutFile (Join-Path $downloadDir "reference-animation.mp4")

Write-Host "Reference-image test completed." -ForegroundColor Green
Write-Host "Files saved in: $downloadDir"
Get-ChildItem -LiteralPath $downloadDir | Select-Object Name,Length
