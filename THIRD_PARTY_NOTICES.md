# 盯帧 · 第三方依赖声明

盯帧在本机使用第三方工具读取媒体、生成预览并排版 PDF。各组件的版权归原权利人，适用各自的许可。盯帧自有代码适用的 [GPL-3.0-only](LICENSE) 不改变这些许可。本仓库包含盯帧的程序源码和构建说明。各平台预编译的 FFmpeg 和 ffprobe 需另行准备。

- [许可及版权原文汇编](THIRD_PARTY_LICENSES.txt) 包含 42 份去重文本。下表数字对应汇编编号，多个来源共享一份文本时逐项列出。汇编统一使用 LF 换行。
- [构建记录](THIRD_PARTY_BUILDS.txt) 列出 V1.0.7 三个安装包、六个媒体工具的 SHA-256，以及各平台的构建配置、FFmpeg 上游源码摘要、原生库和字体文件。文件存在不代表每次运行都会加载。

## 核对范围

版本信息取自[官网提供的三个发行包](https://www.tingyunlai.top/)内的 `third_party/environment.txt`。Mac 工具信息已与程序的 `-version` 输出比对，Windows 工具的版本与配置已对照 ZIP 内的可执行文件和随包记录核实。

| 组件及用途 | Mac M 系列 | Mac Intel 测试版 | Windows x64 | 许可及原文编号 |
| --- | --- | --- | --- | --- |
| CPython，运行时 | 3.11.15 | 3.11.11 | 3.12.10 | PSF 及随附条款 06、36 |
| ReportLab，生成 PDF | 5.0.0 | 5.0.0 | 5.1.3 | BSD 三条款 28 |
| Pillow，图像处理 | 12.3.0 | 12.3.0 | 13.0.0 | MIT-CMU 及随附图像库许可 23、37 |
| pymediainfo，媒体元数据接口 | 7.0.1 | 7.0.1 | 7.0.1 | MIT 26 |
| MediaInfoLib，媒体解析 | dylib | dylib | DLL | MediaArea.net SARL，BSD 两条款及可选条款 27 |
| tkinterdnd2，窗口拖放接口 | 0.6.2 | 0.6.2 | 0.7.0 | MIT 30 |
| TkDND，拖放库 | 2.10.1 等 | 2.9.4 | 2.10.3 | George Petasis 等的许可声明 31 |
| Tcl/Tk，图形界面 | Tcl/Tk | Tcl/Tk | Tcl/Tk | 随附的 Tcl/Tk 许可 29、39 |
| charset-normalizer，字符编码处理 | 3.4.9 | 3.5.3 | 3.5.3 | MIT 20 |
| certifi 提供的 CA 证书集合，更新检查 | 随包 | 随包 | 随包 | MPL 2.0 声明 19 |
| PyInstaller，应用打包 | 6.21.0 | 6.21.0 | 6.22.3 | GPL 第 2 版或以后版本，含引导程序例外及其他条款 25、38 |

M 系列环境还记录了 fontTools 4.63.0 和 psutil 7.2.2，原文见 21、22、24。环境记录本身不证明已将完整程序库打入应用。Windows 随 Python 提供的其他声明见 36。PyInstaller 的引导程序例外见[官方说明](https://pyinstaller.org/en/stable/license.html)。

## 视频和音频处理

盯帧通过独立进程调用 FFmpeg 和 ffprobe。FFmpeg 和 ffprobe 的版权归 FFmpeg 开发者。三套工具均启用了 `--enable-gpl` 和 `--enable-version3`。相关 GNU 许可证和各版本的 FFmpeg 说明见 01–05、35。请同时参阅 [FFmpeg 许可说明](https://ffmpeg.org/legal.html)。

| 平台 | 二进制来源 | FFmpeg 官方上游源码 |
| --- | --- | --- |
| Mac M 系列 | [Homebrew 8.1.2_1](https://formulae.brew.sh/formula/ffmpeg) | [8.1.2](https://ffmpeg.org/releases/ffmpeg-8.1.2.tar.xz) |
| Mac Intel 测试版 | [evermeet 9.1-tessus](https://evermeet.cx/ffmpeg/) | [9.1](https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz) |
| Windows x64 | [Gyan 8.1.1 essentials](https://www.gyan.dev/ffmpeg/builds/) | [8.1.1](https://ffmpeg.org/releases/ffmpeg-8.1.1.tar.xz) |

M 系列随包声明还包括 dav1d、[LAME](https://lame.sourceforge.io/)、libvmaf、libvpx、mpg123、OpenSSL、Opus、SVT-AV1、x264、x265，见 07–18。补充参考的 mpdecimal 和 XZ 文本见 40–42。其他平台启用的外部编解码库和系统硬件接口详见构建记录。启用某个接口并不表示分发了相应设备的驱动程序。

## 字体与其他资源

两个 Mac 构建的 ReportLab 字体目录中含 Bitstream Vera、Dark Garden 及相应声明，见 32–34。Dark Garden 包含文档嵌入例外，具体适用条件见 33。字体、图片、商标与软件代码的权利分别处理。

## 第三方源码范围

本仓库提供盯帧程序源码。上表的 FFmpeg 链接指向上游发行源码。Apple 芯片构建使用的 [Homebrew 配方与许可](macOS/third_party/brew/) 随源码提供。Intel 和 Windows 的供应商构建包含额外依赖，三个平台的供应商补丁、静态库源码及完整构建脚本尚未全部核齐。上游源码和构建记录本身不能代替完整对应源码。

如需分发含这些组件的二进制文件，请按实际使用的组件核对许可和对应源码的提供方式，参见 [GNU GPL 第 6 条](https://www.gnu.org/licenses/gpl-3.0.html#section6)和 [FFmpeg 许可说明](https://ffmpeg.org/legal.html)。

组件许可及源码问题可联系 [cloudrise@foxmail.com](mailto:cloudrise@foxmail.com)。
