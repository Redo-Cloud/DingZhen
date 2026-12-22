# 运行与构建盯帧 V1.0.6

请在独立的工作副本中构建。下列命令从仓库根目录开始。两个平台各有自己的入口、更新模块和测试。在系统 Python 中先确认能导入 tkinter。

## Mac · Apple 芯片

准备 Python 3.11、Homebrew、Xcode 命令行工具和可用的图形桌面。使用 Homebrew 的 Python 时，另装与版本匹配的 python-tk。以下命令在终端中运行。

```sh
cd macOS
brew install ffmpeg dylibbundler
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest test_updates
.venv/bin/python test_proxy_detect.py
.venv/bin/python main.py
```

退出窗口后，在同一目录执行 `FORCE_ADHOC=1 bash build_mac.sh`。应用、ZIP 和 DMG 会写入 dist。生成安装盘涉及 Finder 排版和预览截图，系统可能要求允许自动化或录屏。默认示例使用临时签名，不包含 Apple 公证。安装指南面向 M 系列。本次未验证 Intel Mac。

## Windows x64

准备 Python 3.12 x64 和 Windows x64 版 FFmpeg。可从 [FFmpeg 下载页](https://ffmpeg.org/download.html) 选择提供方。把来自同一构建的 ffmpeg.exe 和 ffprobe.exe 放进 Windows 目录下的 bin 文件夹。使用 PowerShell 运行以下命令。

```powershell
Set-Location Windows
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest test_updates test_win_decode
.\.venv\Scripts\python.exe test_proxy_detect.py
.\.venv\Scripts\python.exe prepare_win.py
.\.venv\Scripts\python.exe main.py
```

退出窗口后执行以下命令。分发时保留整个 dist 下的应用文件夹，包括 _internal。

```powershell
$env:Path = "$PWD\.venv\Scripts;" + $env:Path
.\build_win.bat
```

## 组件与版本

启动时仅向 [官网版本清单](https://tingyunlai.top/updates/latest.json) 查询公开版本信息。更新逻辑及测试见各平台的 dz_updates.py 和 test_updates.py。使用本地生成的测试数据或获准使用的素材验证报告。

Python 依赖版本来自 V1.0.6 的构建环境。系统库、FFmpeg 的来源和签名会影响成品。请查阅[组件声明](THIRD_PARTY_NOTICES.md)和[历史构建记录](THIRD_PARTY_BUILDS.txt)，按实际使用的组件更新许可材料。仓库不包含签名凭据、私有素材或网站运维配置。
