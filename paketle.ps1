param(
    [string]$WriterRoot = $(if ($env:SAYFA_WRITER) { $env:SAYFA_WRITER } else { $env:STUDIOPDF_WRITER }),
    [string]$DistDir = 'dist'
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Önce .venv ortamına requirements.txt paketlerini kurun.'
}

Get-Process | Where-Object { $_.ProcessName -match '^(Sayfa|StudioPDF)$' } | Stop-Process -Force -ErrorAction SilentlyContinue

$buildWork = Join-Path $PSScriptRoot 'build\Sayfa'
if (Test-Path -LiteralPath $buildWork) { Remove-Item -LiteralPath $buildWork -Recurse -Force }

$distTarget = if ([System.IO.Path]::IsPathRooted($DistDir)) { $DistDir } else { Join-Path $PSScriptRoot $DistDir }
if (Test-Path -LiteralPath $distTarget) { Remove-Item -LiteralPath $distTarget -Recurse -Force }

if (-not $WriterRoot) {
    $WriterRoot = @("$env:ProgramFiles\LibreOffice", "$env:TEMP\StudioPDF-Writer-25.2.7") |
        Where-Object { Test-Path -LiteralPath (Join-Path $_ 'program\soffice.com') } |
        Select-Object -First 1
}

$writerDir = Join-Path $PSScriptRoot 'build\tools'
$writerZip = Join-Path $writerDir 'writer.zip'
$writerSource = Join-Path $env:LOCALAPPDATA 'Sayfa\Packaging\writer.zip'
New-Item -ItemType Directory -Force -Path $writerDir | Out-Null
if ($WriterRoot) {
    & $python build_writer.py $WriterRoot $writerZip
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
} elseif (Test-Path -LiteralPath $writerSource -PathType Leaf) {
    Copy-Item -LiteralPath $writerSource -Destination $writerZip -Force
} elseif (-not (Test-Path -LiteralPath $writerZip -PathType Leaf)) {
    throw 'LibreOffice klasörünü -WriterRoot ile belirtin.'
}

$specPath = Join-Path $PSScriptRoot 'Sayfa.spec'
& $python -m PyInstaller --clean --noconfirm --distpath $distTarget --workpath $buildWork $specPath
if ($LASTEXITCODE) { exit $LASTEXITCODE }

$exe = Join-Path $distTarget 'Sayfa.exe'
if (-not (Test-Path -LiteralPath $exe -PathType Leaf) -or (Get-Item -LiteralPath $exe).Length -le 30MB) {
    throw 'Sayfa.exe 30 MB sınırını geçemedi.'
}
& $python -c "from PyInstaller.archive.readers import CArchiveReader; import sys; a = CArchiveReader(sys.argv[1]); assert {'main','writer.zip'} <= set(a.toc); a.extract('main')" $exe
exit $LASTEXITCODE
