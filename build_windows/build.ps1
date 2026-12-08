$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')

Write-Host 'Building NR PDF Workshop...' 
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --clean build_windows\app.spec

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
& $iscc 'build_windows\setup.iss'

Get-ChildItem dist\installer\*.exe | Select-Object Name, Length, FullName
