<p align="center"><img src="icon.png" width="88" alt="盯帧图标"></p>
<h1 align="center">盯帧 · 素材总览报告工具</h1>
<p align="center"><strong>完全免费 · 开源 · 本地运行</strong></p>
<p align="center">三帧看一条，一份看一天。</p>

收工后，导演想知道今天拍到了什么，剪辑师想核对素材的帧率和分辨率。把当天的素材文件夹拖进盯帧，选好报告模式，就能生成一份可以发到剧组群里的 PDF。

**没有专职 DIT 的小团队，也能把一天的拍摄交代清楚。**

**V1.0.7 首次正式发布**　[下载软件、观看演示和查看完整样例](https://www.tingyunlai.top/)

## 先看一份报告

<table>
  <tr>
    <th width="33%">缩略图模式</th>
    <th width="33%">参数模式</th>
    <th width="33%">照片页</th>
  </tr>
  <tr>
    <td align="center"><a href="contact-sheet-3.webp"><img width="244" alt="视频头、中、尾画面" src="contact-sheet-3.webp"></a></td>
    <td align="center"><a href="parameters-3.webp"><img width="244" alt="单帧与详细技术参数" src="parameters-3.webp"></a></td>
    <td align="center"><a href="contact-sheet-37.webp"><img width="244" alt="花絮、现场照和剧照" src="contact-sheet-37.webp"></a></td>
  </tr>
  <tr>
    <td align="center">快速回顾拍了什么</td>
    <td align="center">核对技术参数</td>
    <td align="center">浏览当天的照片</td>
  </tr>
</table>

点击图片可以放大。《海岸线 · DAY 03》用模拟拍摄数据和 AI 生成的演示画面制作。7 页报告收录了 24 条视频、38 条录音和 24 张照片。

缩略图模式用头、中、尾三帧回顾镜头。参数模式把一帧画面和分辨率、帧率、编码、音轨等信息排在一起。两种模式下，常规横屏视频每页都能排 8 条，长文件名和参数会自动换行。

## 选择适合电脑的版本

| 电脑 | 安装包 |
| --- | --- |
| Apple M 系列芯片的 Mac | [macOS 正式版 · DMG](https://www.tingyunlai.top/) |
| Windows x64 电脑 | [Windows 正式版 · ZIP](https://www.tingyunlai.top/) |
| Intel 处理器的 Mac | [macOS Intel 测试版 · DMG](https://www.tingyunlai.top/) |

Mac 应用使用本地临时签名，尚未经过 Apple 公证，系统可能拦截首次启动。M 系列包的部分依赖标记最低系统为 macOS 26。Intel 版已通过 Rosetta 启动测试，尚未在 Intel 真机上验证。Windows 包未签名，请完整解压后运行。

[macOS 源码](macOS/) · [Windows 源码](Windows/) · [运行与构建说明](BUILD.md) · [安装包 SHA-256 校验清单](https://github.com/Redo-Cloud/DingZhen/releases/download/v1.0.7/SHA256SUMS.txt)

## 生成第一份 PDF

1. 拖入一个或多个素材文件夹。视频、照片和同期录音可以一起放进去。
2. 有代理文件就把代理目录也拖进来。盯帧会尝试匹配原片，匹配成功后优先用代理抽帧。只有原片也能生成报告。
3. 填写项目名称。给全组看，选「缩略图模式」。给后期核对，选「参数模式」。
4. 点击「生成报告」。PDF 默认保存到桌面，生成后可直接打开。

## 素材与隐私

启动时会在后台读取官网的公开版本清单，当天自动检查成功后不再重复请求。也可以在「说明」中点击「检查更新」。软件不会自动安装。断网也能生成报告。盯帧在你的电脑上读取素材、提取画面并生成 PDF，无需上传原片。报告中包含画面、文件名和项目资料，转发前请确认分享范围。素材备份和完整性校验仍需单独完成。

## 开源许可

Copyright © 2026 江苏听云来影业有限公司（Cloudrise）

盯帧自有程序代码采用 [GNU 通用公共许可证第 3 版](LICENSE)，仅限第 3 版（`SPDX-License-Identifier: GPL-3.0-only`）。你可以使用、研究、修改和分发程序，包括商业使用。分发受该许可约束的修改版时，请保留许可及版权声明，标明改动，并按 GPL 第 3 版向接收者提供相应源码。本程序不提供任何担保，具体以许可证全文为准。

第三方组件按各自许可使用，详见[第三方依赖声明](THIRD_PARTY_NOTICES.md)、[许可原文](THIRD_PARTY_LICENSES.txt)与[构建记录](THIRD_PARTY_BUILDS.txt)。上述代码许可不授予品牌或商标使用权，也不对示例照片另行授权。

## 反馈问题

在 Issues 里告诉我们你用的系统、盯帧版本、报告模式、复现步骤和实际结果。如果是速度问题，也请写一下素材数量、是否带代理、使用的硬盘和生成耗时。

盯帧会在本机保留最近 5 次报告的运行日志。需要进一步排查时，打开「运行日志」，选中对应记录，点击「导出 MD」。检查内容后，可私下发到 [cloudrise@foxmail.com](mailto:cloudrise@foxmail.com)。请勿在公开问题中附上客户素材、完整报告或私人路径。

---

江苏听云来影业有限公司（Cloudrise）出品
