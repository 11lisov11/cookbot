param([int]$Device=-1, [switch]$Sample, [switch]$List, [int]$Port=8767)
$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING="utf-8"
Set-Location (Split-Path $PSScriptRoot)
if (Test-Path .venv/Scripts/python.exe) {
    $env:PATH = (Resolve-Path .venv/Scripts).Path + ";" + $env:PATH
}
$env:COOKBOT_MODE="simulator"
$env:COOKBOT_MEGA_TRANSPORT="fake"
$env:COOKBOT_AI="mock"
$env:COOKBOT_HARDWARE_CONFIGURED="false"
$env:COOKBOT_BIND="127.0.0.1"
$env:COOKBOT_PORT="$Port"
if ($Sample) {
    $env:COOKBOT_CAMERA="sample"
} else {
    python -c "import cv2; from cv2_enumerate_cameras import enumerate_cameras; devices=enumerate_cameras(cv2.CAP_DSHOW); print(*[(d.index,d.name) for d in devices] or ['No DirectShow cameras'], sep='\n')"
    if ($LASTEXITCODE) { throw "Install requirements-vision.txt" }
    if ($List) { return }
    if ($Device -lt 0) {
        $choice = Read-Host "External camera index"
        if ($choice -notmatch '^\d+$') { throw "Camera index required" }
        $Device = [int]$choice
    }
    $env:COOKBOT_CAMERA="usb"
    $env:COOKBOT_CAMERA_DEVICE="$Device"
}
if (!(Test-Path web/dist/index.html)) { throw "Build web/dist first" }
Write-Host "CookBot http://127.0.0.1:$Port/"
python -m unoq_backend
if ($LASTEXITCODE) { throw "Backend failed" }
