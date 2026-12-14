# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs, copy_metadata

root = Path(SPECPATH).parent

analysis = Analysis(
    [str(root / "run_aircontrol.py")],
    pathex=[str(root)],
    binaries=collect_dynamic_libs("mediapipe"),
    datas=[
        (str(root / "aircontrol/models"), "aircontrol/models"),
        (str(root / "aircontrol/assets"), "aircontrol/assets"),
    ] + sum((copy_metadata(name) for name in
             ("mediapipe", "opencv-contrib-python", "PySide6-Essentials", "shiboken6", "numpy")), []),
    hiddenimports=[],
    excludes=["tkinter", "PyQt5", "PyQt6", "PySide2", "pytest", "IPython", "scipy", "psutil",
              "charset_normalizer"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, [],
    exclude_binaries=True, name="KAASHIFY-AirControl",
    debug=False, strip=False, upx=False, console=False,
    icon=str(root / "aircontrol/assets/icon.ico"),
    version=str(root / "packaging/version.txt"),
)
distribution = COLLECT(
    exe, analysis.binaries, analysis.datas,
    strip=False, upx=False, name="KAASHIFY-AirControl",
)
