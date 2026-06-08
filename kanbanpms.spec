# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


block_cipher = None
PROJECT_ROOT = Path(__file__).resolve().parent
APP_ICON = PROJECT_ROOT / 'ui' / 'assets' / 'app_icon' / 'kanbanpms.ico'

a = Analysis(
    [str(PROJECT_ROOT / 'main.py')],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=[
        (str(PROJECT_ROOT / 'ui' / 'assets'), 'ui/assets'),
    ],
    hiddenimports=['markdown', 'PyQt5.QtSvg', 'PyQt5.sip'],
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
    name='KanbanPMS',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=[str(APP_ICON)] if APP_ICON.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='KanbanPMS',
)
