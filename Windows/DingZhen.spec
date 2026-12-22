# -*- mode: python ; coding: utf-8 -*-
# DingZhen.spec — 盯帧·素材总览报告工具 · Windows 打包配置
#
# 实测环境：Python 3.12 x64 + PyInstaller 6.22.3。
# 模式：onedir、console=False（窗口化）、upx=False、依赖和 bin 放在 PyInstaller 的 _internal 目录。
# 前置（由维护者提供，本文件不生成）：
#   - build_win.bat 先运行 prepare_win.py；
#   - assets/app.ico、assets/version.txt、assets/win.manifest；
#   - 构建环境已安装 reportlab / Pillow / tkinterdnd2 / pymediainfo。

from PyInstaller.utils.hooks import collect_dynamic_libs, collect_data_files

# Tcl 8.6 / Windows x64，保留原生 tkdnd 库及 Tcl 文件。
_tk_datas = collect_data_files('tkinterdnd2', includes=['tkdnd/win-x64/*'], include_py_files=False)
binaries = collect_dynamic_libs('pymediainfo')

datas = [('third_party','third_party'),
    ('bin/ffmpeg.exe', 'bin'),    # 原样打进包内 bin/
    ('bin/ffprobe.exe', 'bin'),
    ('assets/app.ico', 'assets'),      # 与 win_support.style_window 约定一致
] + _tk_datas

hiddenimports = ['PIL.ImageTk', 'tkinterdnd2', 'pymediainfo']

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
# Windows 10/11 provides UCRT. Use the installed Microsoft VC++ x64 runtime.
from pathlib import Path
def use_system_runtime(entry):
    name = Path(entry[0]).name.lower()
    return name.startswith('api-ms-win-crt-') or name in {
        'ucrtbase.dll', 'vcruntime140.dll', 'vcruntime140_1.dll',
    }

a.binaries = [entry for entry in a.binaries if not use_system_runtime(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='盯帧·素材总览报告工具',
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
    icon='assets/app.ico',
    version='assets/version.txt',
    manifest='assets/win.manifest',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='盯帧·素材总览报告工具',
)