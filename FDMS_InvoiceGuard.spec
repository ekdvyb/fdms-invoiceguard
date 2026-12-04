# -*- mode: python ; coding: utf-8 -*-
# Keep this legacy entry point aligned with the active v4.5 Windows build spec.
import os

ROOT = os.path.abspath(SPECPATH)
APP = os.path.join(ROOT, "app")

a = Analysis(
    [os.path.join(APP, "fdms_guard.py")],
    pathex=[APP],
    binaries=[],
    datas=[
        (os.path.join(APP, "branches.json"), "."),
        (os.path.join(APP, "assets", "fdms.ico"), "."),
        (os.path.join(APP, "assets", "fdms.png"), "."),
    ],
    hiddenimports=["pyodbc", "xlsxwriter", "requests", "fdms_core"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pandas", "numpy", "matplotlib", "PIL"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FDMS_InvoiceGuard",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.join(APP, "assets", "fdms.ico")],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="FDMS_InvoiceGuard",
)
