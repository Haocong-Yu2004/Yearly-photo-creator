# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve()

datas = [
    (str(ROOT / "frontend" / "dist"), "frontend/dist"),
    (str(ROOT / "resources" / "fonts"), "resources/fonts"),
    (str(ROOT / "resources" / "icons"), "resources/icons"),
    (str(ROOT / "resources" / "demo_photos"), "resources/demo_photos"),
]
binaries = []
hiddenimports = [
    "pythonnet",
    "clr_loader",
    "proxy_tools",
    "bottle",
    "webview.platforms.edgechromium",
]
webview_data, webview_bins, webview_hidden = collect_all("webview")
datas += webview_data
binaries += webview_bins
hiddenimports += webview_hidden

a = Analysis(
    [str(ROOT / "desktop.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PyQt5",
        "PyQt6",
        "PySide2",
        "PySide6",
        "tkinter",
        "pandas",
        "matplotlib",
        "pytest",
        "IPython",
        "torch",
        "torchvision",
        "torchaudio",
        "torchtext",
        "tensorflow",
        "sklearn",
        "sympy",
        "transformers",
        "onnxruntime",
        "notebook",
        "jupyter",
        "xonsh",
        "pygame",
    ],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="YearlyPhoto",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "resources" / "icons" / "app.ico"),
)

collection = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="YearlyPhoto",
)
