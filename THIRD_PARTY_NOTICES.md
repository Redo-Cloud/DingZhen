# 盯帧 · 第三方依赖声明

盯帧在本机使用第三方工具读取媒体、生成预览并排版 PDF。各组件的版权归原权利人，适用各自的许可。盯帧自有代码适用的 [GPL-3.0-only](LICENSE) 不改变这些许可。本仓库包含盯帧的程序源码和构建说明。各平台预编译的 FFmpeg 和 ffprobe 需另行准备。

- [许可及版权原文汇编](THIRD_PARTY_LICENSES.txt) 包含 42 份去重文本。下表数字对应汇编编号，多个来源共享一份文本时逐项列出。汇编统一使用 LF 换行。
- [构建记录](THIRD_PARTY_BUILDS.txt) 列出六个候选或留档安装包的 SHA-256、三套 FFmpeg 和 ffprobe 配置、上游源码摘要，以及候选包中可识别的原生库与字体文件。文件存在不代表每次运行都会加载。

## 核对范围

逐一读取 V1.0.5 和 V1.0.6 内测候选的两份 macOS DMG 及一份 Windows ZIP。同一平台的 ffmpeg 与 ffprobe 在两版中的 SHA-256 分别一致。下表的 Python 环境版本取自 V1.0.6 候选包内的 `third_party/environment.txt`，仅代表该次构建。V1.0.5 没有同样的集中式声明目录。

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

## 公开分发前的核对状态

以上三个官方上游压缩包均已用 [FFmpeg 发布密钥](https://ffmpeg.org/download.html) 验证签名。签名核验只证明上游文件的来源。**目前尚未确认能为三套实际二进制提供完整对应源码。** 本页没有发布二进制或作出书面源码提供承诺。

- 逐个平台核对供应商补丁、外部库版本和构建脚本，尤其是 Intel 与 Windows 的静态构建。按 [GPL 第 6 条](https://www.gnu.org/licenses/gpl-3.0.html#section6) 为需要提供对应源码的组件安排可实际获取的交付方式。
- 继续核对各平台运行库、静态依赖、Tk 组件及 ReportLab 其他字体的许可与再分发范围。对没有必要且无法确认分发条件的资源，在打包时排除并重新测试。
- 最终包如有重建，应重新生成清单并复核安装包、随包许可与源码入口。此清单仅对应构建记录中标明的文件。

组件许可及源码问题可联系 [cloudrise@foxmail.com](mailto:cloudrise@foxmail.com)。
