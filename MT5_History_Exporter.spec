# -*- mode: python ; coding: utf-8 -*-
# PyInstaller one-file GUI application for Windows.
# MetaTrader5 is a compiled extension; collect its package data and binaries.
from PyInstaller.utils.hooks import collect_all

mt5_datas, mt5_binaries, mt5_hiddenimports = collect_all("MetaTrader5")

a = Analysis(
    ["mt5_history_exporter.py"],
    pathex=[],
    binaries=mt5_binaries,
    datas=mt5_datas,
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
    name="MT5_History_Exporter",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)
