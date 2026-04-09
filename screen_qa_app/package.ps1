Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$distDir = Join-Path $scriptDir "dist"
$releaseDir = Join-Path $distDir "Box"
$installerDir = Join-Path $distDir "installer"
$innoSetup = Get-Command iscc -ErrorAction SilentlyContinue

function Stop-RunningBoxFromPath([string]$targetPath) {
    $normalizedTarget = [System.IO.Path]::GetFullPath($targetPath)
    $processes = Get-Process Box, python, pythonw -ErrorAction SilentlyContinue
    foreach ($process in $processes) {
        $processPath = $null
        try {
            $processPath = $process.Path
        }
        catch {
            continue
        }
        if (-not $processPath) {
            continue
        }
        $normalizedProcessPath = [System.IO.Path]::GetFullPath($processPath)
        if ($normalizedProcessPath.StartsWith($normalizedTarget, [System.StringComparison]::OrdinalIgnoreCase)) {
            Write-Host "Stopping running Box process: $($process.ProcessName) ($($process.Id))"
            Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
        }
    }
}

Push-Location $scriptDir
try {
    if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
        throw "Virtual environment not found at .venv. Create it first with python -m venv .venv"
    }

    & ".\.venv\Scripts\python.exe" -m pip install --upgrade pip pyinstaller

    Stop-RunningBoxFromPath $releaseDir

    if (Test-Path ".\build") {
        Remove-Item ".\build" -Recurse -Force
    }
    if (Test-Path $releaseDir) {
        Remove-Item $releaseDir -Recurse -Force
    }
    if (Test-Path $installerDir) {
        Remove-Item $installerDir -Recurse -Force
    }

    & ".\.venv\Scripts\pyinstaller.exe" `
        --noconfirm `
        --clean `
        --windowed `
        --onedir `
        --name Box `
        --icon ".\box_toolbox.ico" `
        --add-data ".\box_toolbox.ico;." `
        --add-data "..\AI Agent Factory.jpg;." `
        --add-data "..\profitpoint\househasson-knowledge-base.md;." `
        app.py

    Copy-Item ".\.env.example" (Join-Path $releaseDir ".env.example") -Force
    Copy-Item ".\box_toolbox.ico" (Join-Path $releaseDir "box_toolbox.ico") -Force
    Copy-Item "..\AI Agent Factory.jpg" (Join-Path $releaseDir "AI Agent Factory.jpg") -Force
    Copy-Item "..\profitpoint\househasson-knowledge-base.md" (Join-Path $releaseDir "househasson-knowledge-base.md") -Force
    Copy-Item ".\app_settings.json" (Join-Path $releaseDir "app_settings.json") -Force
    Copy-Item ".\session_memory.json" (Join-Path $releaseDir "session_memory.json") -Force
    Copy-Item ".\README-distribution.md" (Join-Path $releaseDir "README-distribution.md") -Force

    if ($innoSetup) {
        New-Item -ItemType Directory -Path $installerDir -Force | Out-Null
        & $innoSetup.Source "/O$installerDir" ".\BoxInstaller.iss"
    }
}
finally {
    Pop-Location
}
