# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

project = Path(SPECPATH).parent

block_cipher = None


a = Analysis(
    [str(project / 'build_windows' / 'launcher.py')],
    pathex=[str(project)],
    binaries=[],
    datas=[
        (str(project / 'templates'), 'templates'),
        (str(project / 'static'), 'static'),
        (str(project / 'VERSION'), '.'),
    ],
    hiddenimports=['pythoncom', 'pywintypes', 'win32com.client', 'endesive.pdf.cms', 'cryptography.hazmat.bindings._rust'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='NR PDF Workshop',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project / 'build_windows' / 'app-icon.ico'),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='NR PDF Workshop',
)
