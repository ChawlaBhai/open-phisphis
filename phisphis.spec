# -*- mode: python ; coding: utf-8 -*-
# Builds dist/phisphis.app: python -m PyInstaller phisphis.spec --clean -y

a = Analysis(
    ['phisphis.py'],
    pathex=[],
    binaries=[],
    datas=[('dashboard.html', '.'), ('notch.html', '.'), ('assets', 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='phisphis',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='phisphis',
)
app = BUNDLE(
    coll,
    name='phisphis.app',
    icon='assets/logo.icns',
    bundle_identifier='org.example.phisphis',  # change this to your own
    version='0.1.0',
    info_plist={
        'NSMicrophoneUsageDescription': 'phisphis needs microphone access to record voice dictation.',
        'NSAccessibilityUsageDescription': 'phisphis needs accessibility permission to paste dictations directly at the cursor.',
        'LSUIElement': True,
    }
)
