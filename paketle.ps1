param([string]$WriterRoot = $(if ($env:SAYFA_WRITER) { $env:SAYFA_WRITER } else { $env:STUDIOPDF_WRITER }), [string]$DistDir = 'dist')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Önce .venv ortamına requirements.txt paketlerini kurun.' }

Get-Process | Where-Object { $_.ProcessName -match '^(Sayfa|StudioPDF)$' } | Stop-Process -Force -ErrorAction SilentlyContinue

$buildWork = Join-Path $PSScriptRoot 'build\Sayfa'
if (Test-Path $buildWork) { Remove-Item -Recurse -Force $buildWork }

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

$iconPath = Join-Path $PSScriptRoot 'assets\app.ico'
$logoPath = Join-Path $PSScriptRoot 'assets\logo.png'
$parameters = @('--noconsole','--onefile',"--icon=$iconPath",'--name=Sayfa','--noconfirm',
    "--add-data=$iconPath;assets","--add-data=$logoPath;assets",'--add-data',"$writerZip;.",
    '--collect-data=imageio_ffmpeg','--collect-data=pypandoc','--collect-all=pillow_heif',
    '--hidden-import=PySide6.QtSvg','--hidden-import=pyarrow.parquet','--hidden-import=openpyxl','--hidden-import=xlrd',
    '--hidden-import=lxml.etree','--hidden-import=lxml._elementpath','--hidden-import=docx',
    '--hidden-import=PIL.AvifImagePlugin','--copy-metadata=py7zr','--log-level=WARN')
foreach ($module in @('cv2','torch','torchvision','torchaudio','tensorflow','jax','sklearn',
    'scipy','matplotlib','numba','IPython','jupyter','pytest','tkinter','PyQt5','PyQt6',
    'PySide2','PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets','PySide6.QtQml','PySide6.QtQuick',
    'fastapi','uvicorn','webview','flask','django','pymupdf_layout','pymupdf4llm','pdf2docx',
    'huggingface_hub','sqlalchemy','tables','fsspec','pyarrow.flight','pyarrow.cuda','pyspark',
    'boto3','distributed','dask','sphinx','transformers','notebook','setuptools.tests')) {
    $parameters += "--exclude-module=$module"
}
& $python -m PyInstaller @parameters --distpath $DistDir --specpath build main.py
exit $LASTEXITCODE
