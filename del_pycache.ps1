# clean-pycache.ps1
# Recursively deletes all __pycache__ directories in the current folder, excluding virtual environments.

$excludedDirs = @('env', 'venv', '.venv', 'node_modules', '.git')

Get-ChildItem -Path . -Directory -Recurse -Force -Filter "__pycache__" | Where-Object {
    $pathParts = $_.FullName.Split([IO.Path]::DirectorySeparatorChar)
    -not ($pathParts | Where-Object { $excludedDirs -contains $_ })
} | ForEach-Object {
    Write-Host "Deleting: $($_.FullName)" -ForegroundColor Yellow
    Remove-Item -Path $_.FullName -Recurse -Force
}

Write-Host "Cleanup complete." -ForegroundColor Green
