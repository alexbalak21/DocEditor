# Remove existing archive if present
if (Test-Path "DocEditor.zip") {
    Remove-Item "DocEditor.zip" -Force
}

# Build ZIP archive with 7-Zip
7z a "DocEditor.zip" `
    "backend" `
    "frontend" `
    "scripts" `
    ".gitignore" `
    "DEPLOY.md" `
    "README.md" `
    "-xr!node_modules" `
    "-xr!__pycache__" `
    "-xr!.pytest_cache" `
    "-xr!dist" `
    "-xr!build" `
    "-xr!.env"

Write-Host "Archive created: DocEditor.zip"
