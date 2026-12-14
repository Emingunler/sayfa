$ErrorActionPreference = 'Stop'

$RepoUrl = 'https://github.com/Emingunler/sayfa.git'
$ArchiveUrl = 'https://github.com/Emingunler/sayfa/archive/refs/heads/main.zip'
$InstallDir = Join-Path $env:LOCALAPPDATA 'Sayfa'

Write-Host 'Sayfa kurulumu baslatiliyor...' -ForegroundColor Cyan

# 1. Depoyu indir veya guncelle (recent.json gibi kullanici verilerini koruyarak)
$gitCmd = Get-Command git -ErrorAction SilentlyContinue
if ($gitCmd) {
    if (Test-Path (Join-Path $InstallDir '.git')) {
        Write-Host 'Mevcut kurulum guncelleniyor...'
        & $gitCmd.Source -C $InstallDir pull --ff-only
        if ($LASTEXITCODE) { throw 'Git guncellemesi basarisiz oldu.' }
    } elseif ((Test-Path $InstallDir) -and (Get-ChildItem -Force $InstallDir | Select-Object -First 1)) {
        Write-Host 'Sayfa dosyalari indiriliyor...'
        & $gitCmd.Source -C $InstallDir init -b main
        & $gitCmd.Source -C $InstallDir remote add origin $RepoUrl
        & $gitCmd.Source -C $InstallDir fetch --depth 1 origin main
        & $gitCmd.Source -C $InstallDir reset --hard origin/main
        if ($LASTEXITCODE) { throw 'Depo indirme islemi basarisiz oldu.' }
    } else {
        Write-Host 'Sayfa deposu klonlaniyor...'
        & $gitCmd.Source clone --depth 1 $RepoUrl $InstallDir
        if ($LASTEXITCODE) { throw 'Depo klonlama islemi basarisiz oldu.' }
    }
} else {
    Write-Host 'Git bulunamadi, ZIP arsivi indiriliyor...'
    New-Item -ItemType Directory -Force $InstallDir | Out-Null
    $tempDir = Join-Path $env:TEMP ("sayfa-kur-" + [Guid]::NewGuid().ToString('N'))
    $zipPath = Join-Path $tempDir 'sayfa.zip'
    New-Item -ItemType Directory -Force $tempDir | Out-Null
    try {
        Invoke-WebRequest -Uri $ArchiveUrl -OutFile $zipPath -UseBasicParsing
        Expand-Archive -Path $zipPath -DestinationPath $tempDir -Force
        $extracted = Get-ChildItem -Path $tempDir -Directory | Where-Object { $_.Name -like 'sayfa*' } | Select-Object -First 1
        if (-not $extracted) { throw 'Indirilen arsiv icerigi okunamadi.' }
        Copy-Item -Path (Join-Path $extracted.FullName '*') -Destination $InstallDir -Recurse -Force
    } finally {
        Remove-Item -Path $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

# 2. Python bul ve .venv olustur
$pyExe = $null
$pyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) {
    try {
        & py -3.12 -c "import sys" 2>$null
        if ($LASTEXITCODE -eq 0) {
            $pyExe = 'py'
            $pyArgs = @('-3.12')
        }
    } catch {}
    if (-not $pyExe) {
        try {
            & py -3 -c "import sys" 2>$null
            if ($LASTEXITCODE -eq 0) {
                $pyExe = 'py'
                $pyArgs = @('-3')
            }
        } catch {}
    }
}
if (-not $pyExe -and (Get-Command python -ErrorAction SilentlyContinue)) {
    $pyExe = 'python'
}
if (-not $pyExe) {
    throw 'Python 3 bulunamadi. Lutfen Python 3.12 kurup tekrar deneyin.'
}

$venvDir = Join-Path $InstallDir '.venv'
$venvPython = Join-Path $venvDir 'Scripts\python.exe'
$venvPythonW = Join-Path $venvDir 'Scripts\pythonw.exe'

if (-not (Test-Path $venvPython)) {
    Write-Host 'Sanal ortam (.venv) olusturuluyor...'
    & $pyExe @pyArgs -m venv $venvDir
    if ($LASTEXITCODE) { throw '.venv olusturulamadi.' }
}

Write-Host 'Bagimliliklar yukleniyor...'
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r (Join-Path $InstallDir 'requirements.txt')
if ($LASTEXITCODE) { throw 'Paket kurulumu basarisiz oldu.' }

# 3. Masaustu kisayolu olustur
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcutPath = Join-Path $desktop 'Sayfa.lnk'
$mainPy = Join-Path $InstallDir 'main.py'
$iconPath = Join-Path $InstallDir 'assets\app.ico'

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $venvPythonW
$shortcut.Arguments = "`"$mainPy`""
$shortcut.WorkingDirectory = $InstallDir
$shortcut.IconLocation = "$iconPath,0"
$shortcut.Description = 'Sayfa'
$shortcut.Save()

Write-Host "Kurulum tamamlandi: $InstallDir" -ForegroundColor Green
Write-Host "Masaustu kisayolu olusturuldu: $shortcutPath" -ForegroundColor Green

# 4. Uygulamayi baslat
Start-Process -FilePath $venvPythonW -ArgumentList "`"$mainPy`"" -WorkingDirectory $InstallDir
