param([string]$WriterRoot = $(if ($env:SAYFA_WRITER) { $env:SAYFA_WRITER } else { $env:STUDIOPDF_WRITER }), [string]$DistDir = 'dist')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Önce .venv ortamına requirements.txt paketlerini kurun.' }

Get-Process | Where-Object { $_.ProcessName -match '^(Sayfa|StudioPDF)$' } | Stop-Process -Force -ErrorAction SilentlyContinue

$buildWork = Join-Path $PSScriptRoot 'build\Sayfa'
if (Test-Path $buildWork) { Remove-Item -Recurse -Force $buildWork }

$distTarget = Join-Path $PSScriptRoot $DistDir
if (Test-Path $distTarget) { Remove-Item -Recurse -Force $distTarget }

if (-not $WriterRoot) {
    $WriterRoot = @("$env:ProgramFiles\LibreOffice", "$env:TEMP\StudioPDF-Writer-25.2.7") |
        Where-Object { Test-Path (Join-Path $_ 'program\soffice.com') } | Select-Object -First 1
}

$writerDir = Join-Path $PSScriptRoot 'build\tools'
New-Item -ItemType Directory -Force $writerDir | Out-Null
$writerZip = Join-Path $writerDir 'writer.zip'

if ($WriterRoot) {
    & $python build_writer.py $WriterRoot $writerZip
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
} elseif (-not (Test-Path $writerZip)) {
    throw 'LibreOffice klasörünü -WriterRoot ile belirtin.'
}

$specPath = Join-Path $PSScriptRoot 'Sayfa.spec'
& $python -m PyInstaller --clean --noconfirm --distpath $DistDir --workpath $buildWork $specPath
exit $LASTEXITCODE
