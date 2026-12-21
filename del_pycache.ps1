# Define target path relative to script location (or fallback to .\backend)
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }
$backendPath = Join-Path $scriptDir "backend"

if (Test-Path $backendPath) {
    $folders = Get-ChildItem -Path $backendPath -Directory -Recurse -Filter "__pycache__" -Force
    
    if ($folders.Count -gt 0) {
        $folders | Remove-Item -Recurse -Force
        Write-Host "Deleted $($folders.Count) __pycache__ folder(s) from $backendPath" -ForegroundColor Green
    } else {
        Write-Host "No __pycache__ folders found in $backendPath" -ForegroundColor Yellow
    }
} else {
    Write-Host "Backend folder not found at $backendPath" -ForegroundColor Red
}
