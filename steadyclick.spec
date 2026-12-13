# PyInstaller spec:  pyinstaller steadyclick.spec  ->  dist\SteadyClick\
from PySide6 import __version__ as _pyside_version  # noqa: F401  (ensures venv sanity)

a = Analysis(
    ["src/steadyclick/main.py"],
    pathex=["src"],
    binaries=[],
    datas=[
        ("src/steadyclick/ui/theme.py", "steadyclick/ui"),
        ("src/steadyclick/assets/fonts/*.ttf", "steadyclick/assets/fonts"),
        ("src/steadyclick/assets/fonts/OFL.txt", "steadyclick/assets/fonts"),
    ],
    hiddenimports=["steadyclick.ui.main_window", "steadyclick.ui.settings_dialog"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "numpy",
        # Qt modules SteadyClick never imports (keeps the bundle leaner).
        "PySide6.QtNetwork",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtMultimedia",
        "PySide6.QtBluetooth",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtSql",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SteadyClick",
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
    icon="assets/steadyclick.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="SteadyClick",
)
