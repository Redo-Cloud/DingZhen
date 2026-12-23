# 运行与构建盯帧 V1.0.7

请在独立的工作副本中构建。下列命令从仓库根目录开始。[软件、演示和样例](https://www.tingyunlai.top/)由盯帧官网提供。两个平台各有自己的入口、更新模块和测试。在系统 Python 中先确认能导入 tkinter。

## 图标资源

Windows 构建直接复制 assets/app_icon_source.ico 的十档图标，保留同版 PNG 供源码启动使用。Mac 构建从 dmg_design/B2 校验并复制定稿资源，应用图标和安装盘共用同一份 ICNS。仓库首页的 icon.png 使用同版 512 像素图。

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

退出窗口后，在同一目录执行 `FORCE_ADHOC=1 bash build_mac.sh`。应用、ZIP 和 DMG 会写入 dist。生成安装盘涉及 Finder 排版和预览截图，系统可能要求允许自动化或录屏。示例使用临时签名。即使环境中已指定签名身份，`FORCE_ADHOC=1` 也会强制临时签名。使用自己的 Developer ID 时，请在本机配置 `SIGN_IDENTITY` 和钥匙串公证配置 `NOTARY_PROFILE`。只签名可设置 `SKIP_NOTARIZE=1`。脚本的公证步骤只针对应用，DMG 需单独处理。不要把凭据写入仓库。

## Mac · Intel 测试版

两种芯片共用 `main.py` 和 `dz_updates.py`，程序按运行架构选择平台。Intel 包使用 x86_64 Python 3.11、Tcl/Tk 8.6、TkDND 2.9.4 和 evermeet 的 FFmpeg 9.1-tessus。请在独立 x86_64 环境中使用匹配的二进制依赖。上面的脚本、随附指南与 `macOS/third_party` 是 M 系列构建用的材料。Intel 包的实际配置和文件摘要见[构建记录](THIRD_PARTY_BUILDS.txt)，此流程没有复刻 Intel 安装盘。

## Windows x64

准备 Python 3.12 x64 和 Windows x64 版 FFmpeg。可从 [FFmpeg 下载页](https://ffmpeg.org/download.html) 选择提供方。把来自同一构建的 ffmpeg.exe 和 ffprobe.exe 放进 Windows 目录下的 bin 文件夹。使用 PowerShell 运行以下命令。

```powershell
Set-Location Windows
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest test_updates test_win_decode test_video_cards
.\.venv\Scripts\python.exe test_proxy_detect.py
.\.venv\Scripts\python.exe prepare_win.py
.\.venv\Scripts\python.exe main.py
```

退出窗口后执行以下命令。分发时保留整个 dist 下的应用文件夹，包括 _internal。

```powershell
$env:Path = "$PWD\.venv\Scripts;" + $env:Path
.\build_win.bat
```

## 组件和验证

两个平台的版本检查实现位于 `dz_updates.py`。可用本地模拟清单运行测试。Windows 解码测试需要 Windows 平台环境，测试本身使用模拟设备。报告测试请使用自行生成或有权使用的素材。

构建记录中的依赖版本取自 V1.0.7 各安装包。系统库、FFmpeg 的来源和签名环境都会影响产物。请查阅[组件声明](THIRD_PARTY_NOTICES.md)和[构建记录](THIRD_PARTY_BUILDS.txt)，按实际使用的组件准备许可材料和对应源码。仓库不包含预编译 FFmpeg、签名凭据、私有素材或网站配置。
