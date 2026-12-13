# -*- mode: python ; coding: utf-8 -*-
# PyInstaller one-file GUI application for Windows.
# MetaTrader5 is a compiled extension; collect its package data and binaries.
import os
from PyInstaller.utils.hooks import collect_all

mt5_datas, mt5_binaries, mt5_hiddenimports = collect_all("MetaTrader5")

icon_path = os.path.join("assets", "mt5_history_exporter.ico")

smoke_test_build = os.environ.get("MT5_EXPORTER_SMOKE_TEST") == "1"
executable_name = "MT5_History_Exporter_SmokeTest" if smoke_test_build else "MT5_History_Exporter"

a = Analysis(
    ["mt5_history_exporter.py"],
    pathex=[],
    binaries=mt5_binaries,
    datas=mt5_datas + [(icon_path, "assets")],
    hiddenimports=mt5_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name=executable_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=smoke_test_build,
    disable_windowed_traceback=False,
    icon=icon_path,
)
