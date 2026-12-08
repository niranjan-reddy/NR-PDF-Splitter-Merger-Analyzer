$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')

$version = (Get-Content -Raw 'VERSION').Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') {
    throw "Invalid semantic version in VERSION: $version"
}
Write-Host "Building NR PDF Workshop $version..."
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --clean build_windows\app.spec
python -m PyInstaller --noconfirm --clean --onefile --windowed --icon build_windows\app-icon.ico --name 'Uninstall NR PDF Workshop' build_windows\uninstaller.py

if (-not (Test-Path 'dist\NR PDF Workshop')) {
    throw 'PyInstaller did not create dist\NR PDF Workshop.'
}

$iscc = $env:ISCC
if (-not $iscc) {
    $iscc = Get-ChildItem 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe', 'C:\Program Files\Inno Setup 6\ISCC.exe', "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty FullName
}

if (-not $iscc) {
    Write-Host 'Inno Setup was not found. Install it with:'
    Write-Host '  winget install --id JRSoftware.InnoSetup -e'
    Write-Host 'Then rerun this script.'
    exit 2
}

New-Item -ItemType Directory -Force dist\installer | Out-Null
& $iscc "/DMyAppVersion=$version" 'build_windows\setup.iss'

Get-ChildItem dist\installer\*.exe | Select-Object Name, Length, FullName
