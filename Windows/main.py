# -*- coding: utf-8 -*-
"""
盯帧·素材总览报告工具
批量扫描视频、图片和音频素材，提取元数据与缩略图，生成 PDF 报告。
"""

import os
import sys
import re
import math
import json
import subprocess
import threading
import queue
import sqlite3
from contextlib import closing
import tempfile
import shutil
import atexit
import hashlib
import datetime
import time
from fractions import Fraction
from dataclasses import dataclass, field
from collections import Counter
from typing import List, Optional, Tuple, Dict

# ============================================================
# Section 01: 常量与配置
# ============================================================

APP_NAME = "盯帧·素材总览报告工具"
# 正式版本号不含前缀。界面、PDF 页脚和发行包统一显示大写 V。
APP_VERSION = "1.0.6"
APP_DISPLAY_VERSION = f"V{APP_VERSION}"
APP_BUNDLE_ID = "app.dingzhen.materialreport"

# 支持的视频格式（内置基线白名单；实际扫描会再合并 ffmpeg 动态名单，见 get_scan_extensions）
SUPPORTED_EXTENSIONS = {'.mov', '.mp4', '.mxf', '.mts', '.m2ts', '.mkv', '.avi', '.wmv',
                        '.mpg', '.mpeg', '.ts', '.m2p', '.vob', '.3gp', '.webm',
                        '.rmvb', '.rm', '.flv', '.y4m', '.m2v', '.m4v'}
# 支持的纯音频格式
AUDIO_EXTENSIONS = {'.mp3', '.wav', '.aac', '.flac', '.ogg', '.wma', '.m4a', '.ac3', '.dts'}
# 支持的图片格式（可直接预览；Pillow 已验证可打开）
PREVIEW_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif', '.bmp',
                            '.gif', '.apng', '.avif', '.tga', '.psd', '.pcx', '.xbm',
                            '.xpm', '.sgi', '.qoi', '.j2k', '.jp2', '.fits'}
# RAW格式（不可预览，仅标记）
RAW_EXTENSIONS = {'.cr2', '.cr3', '.nef', '.arw', '.dng', '.raf', '.rw2', '.raw', '.orf', '.sr2', '.pef', '.tif', '.tiff'}
# 所有图片格式
IMAGE_EXTENSIONS = PREVIEW_IMAGE_EXTENSIONS | RAW_EXTENSIONS

# ---- ffmpeg 动态扩展名名单 ----
# 以 ffmpeg/ffprobe 自身支持的格式为准（运行时查询并缓存），macOS 能直接预览的媒体
# 绝大多数都在 ffmpeg 可解封装范围内；查询失败时回退到上面的内置白名单。
_FFMPEG_EXTENSIONS_CACHE = None
# ffmpeg -formats 中"格式名"不是文件扩展名的项（协议/设备/管道/纯编解码流名/字幕/文本/数据）
_NON_MEDIA_EXTENSION_NAMES = {
    # 协议/设备/管道/合成源
    'concat', 'lavfi', 'null', 'pipe', 'file', 'data', 'fifo', 'tee', 'crc', 'md5',
    'hash', 'framecrc', 'framehash', 'framemd5', 'metadata', 'sdp', 'rtp', 'rtsp',
    'srtp', 'tcp', 'udp', 'http', 'https', 'tls', 'unix', 'gopher', 'hls',
    'image2', 'image2pipe', 'rawvideo', 'yuv4mpegpipe', 'mpegvideo', 'mpegtsraw',
    'webm_dash_manifest', 'ffmetadata', 'msnwctcp', 'live_flv', 'mpjpeg', 'smjpeg',
    'mpegts', 'vobsub', 'd', 'daud',
    # 纯编解码/流名（非文件扩展名）
    '3dostr', '4xm', 'alias_pix', 'amrnb', 'amrwb', 'argo_asf', 'argo_brp', 'argo_cvg',
    'asf_o', 'avs2', 'avs3', 'bethsoftvid', 'binka', 'bit', 'bitpacked', 'brender_pix',
    'cri_pipe', 'derf', 'dfpwm', 'dhav', 'dirac', 'dnxhd', 'ea_cdata',
    'f32be', 'f32le', 'f64be', 'f64le', 'g722', 'g723_1', 'g726', 'g726le',
    'g728', 'g729', 'ingenient', 'ipu', 'jpeg_pipe', 'jpegls_pipe', 'jpegxs_pipe',
    'jpegxl_pipe', 'jpegxl_anim', 'mjpeg_2000', 'nistsphere', 'obu', 's337m',
    'simbiosis_imx', 'tiertexseq', 'v210', 'v210x', 'vc1test',
    's16be', 's16le', 's24be', 's24le', 's32be', 's32le', 's8',
    'u16be', 'u16le', 'u24be', 'u24le', 'u32be', 'u32le', 'u8',
    'wc3movie', 'mpsub', 'tedcaptions', 'truehd', 'sap', 'sbg', 'scc', 'spdif',
    'tty', 'xbin', 'ea', 'filmstrip', 'gdv', 'idcin', 'ipmovie', 'pmp',
    'psxstr', 'smush', 'thp', 'txd', 'usm', 'vividas', 'xwd_pipe', 'ffmetadata',
    # 图片/流管道名（真实扩展名由 PREVIEW_IMAGE_EXTENSIONS 覆盖）
    'pam_pipe', 'pbm_pipe', 'pgm_pipe', 'pgmyuv_pipe', 'pgx_pipe', 'phm_pipe',
    'photocd_pipe', 'pictor_pipe', 'png_pipe', 'ppm_pipe', 'psd_pipe', 'qdraw_pipe',
    'qoi_pipe', 'sgi_pipe', 'sunrast_pipe', 'svg_pipe', 'tiff_pipe', 'webp_pipe',
    'xbm_pipe', 'xpm_pipe', 'bmp_pipe', 'dpx_pipe', 'exr_pipe', 'pcx_pipe',
    'gem_pipe', 'hdr_pipe', 'j2k_pipe',
    # 字幕/文本类
    'aqtitle', 'ass', 'jacosub', 'microdvd', 'mpl2', 'pjs', 'realtext', 'sami',
    'srt', 'stl', 'subviewer', 'subviewer1', 'sup', 'webvtt', 'lrc', 'ttml',
    # 无媒体内容的二进制/数据容器
    'bin', 'dat', 'nut',
}


def get_ffmpeg_extensions() -> set:
    """运行时查询 ffprobe -formats，返回 ffmpeg 全部可解封装的扩展名集合（含.前缀）。
    结果全局缓存；查询失败返回空集（调用方回退内置白名单）。"""
    global _FFMPEG_EXTENSIONS_CACHE
    if _FFMPEG_EXTENSIONS_CACHE is not None:
        return _FFMPEG_EXTENSIONS_CACHE
    exts = set()
    try:
        ffprobe = get_binary_path('ffprobe.exe' if sys.platform == 'win32' else 'ffprobe')
        _rc, out, _err = run_subprocess([ffprobe, '-formats'], timeout=15)
        for line in out.splitlines():
            if len(line) < 5 or line[0] != ' ':
                continue  # 跳过标题行（Formats: / D.. / .E. / ..d / ---）
            flags = line[1:4]
            if flags[0] != 'D' or flags[2] == 'd':
                continue  # 只要可解封装(D)，排除设备(d)
            name = line[4:].strip().split(None, 1)[0]
            for token in name.split(','):
                token = token.strip().lower().lstrip('.')
                if len(token) >= 2 and token not in _NON_MEDIA_EXTENSION_NAMES:
                    exts.add('.' + token)
    except Exception:
        exts = set()
    _FFMPEG_EXTENSIONS_CACHE = exts
    return exts


def get_scan_extensions() -> set:
    """扫描文件时使用的全部扩展名：内置基线 + ffmpeg 动态名单（排除图片，走图片通道）+ 音频 + 图片。"""
    ff = get_ffmpeg_extensions()
    extra = {e for e in ff if e not in IMAGE_EXTENSIONS}
    return SUPPORTED_EXTENSIONS | extra | AUDIO_EXTENSIONS | IMAGE_EXTENSIONS

# 缩略图规格（提高分辨率保证5cm宽度清晰度）
THUMB_WIDTH = 320  # 像素宽度，高度等比自适应（对应5cm@160dpi）

# 无索引容器（AVCHD/HDV 摄像机写出的 .MTS/.M2TS/.TS 等，V70）：
# 这类流没有索引，ffmpeg 只能按字节估算 seek。文件末尾一带估算容易偏，落到"缺少参考帧"
# 的位置，解码出来就是大块绿——**这个绿是我们 seek 出来的，不是素材本身的问题**。
# 故：尾帧对这类文件改为"从头解码到该时间点"（慢 ~0.8s/条，但这些文件通常只有几十秒）。
# 首帧/中间帧仍用快速精确 seek（实测绿占比 0/0）。
NO_INDEX_EXTENSIONS = {'.mts', '.m2ts', '.ts', '.m2p'}

# PDF 颜色配置（Apple 风格 macOS 配色）
COLOR_TITLE = None      # 后初始化
COLOR_SUBTITLE = None
COLOR_SECTION = None
COLOR_BODY = None
COLOR_NOTE = None
COLOR_ACCENT = None
COLOR_BG_CARD = None
COLOR_BG_ANOMALY = None
COLOR_BORDER = None
COLOR_WHITE = None
COLOR_BLACK = None
COLOR_TEXT_3 = None  # 三级文字

# 语义色 Hex 字符串（用于 Paragraph 内联 HTML 标签，如 <font color="...">）
HEX_RED        = '#FF3B30'   # 系统红（异常字段/统计）
HEX_BLUE_BADGE = '#2563eb'   # 徽章蓝（Proxy/待确认/RAW）
HEX_RED_DARK   = '#dc2626'   # 深红（读取失败/特殊标记）

# PDF 字号（Apple 风格：大标题 + 充足留白 + 大行距）
TITLE_SIZE = 52             # 封面大标题
SUBTITLE_SIZE = 28            # 封面副标题
SECTION_SIZE = 16             # 分区大标题（总览概况等）
COVER_NOTE_SIZE = 16
FILENAME_SIZE = 13            # 文件名（放大，更醒目）
PROXY_BADGE_SIZE_DELTA = 3.0  # 代理徽章字号比文件名小多少（V57：长文件名+徽章文字易过长，徽章单独缩小）
PARAM_LABEL_SIZE = 9          # 参数标签浅灰
PARAM_VALUE_SIZE = 10         # 参数值
ROOT_FOLDER_SIZE = 13         # 根文件夹标题加粗
SUB_FOLDER_SIZE = 10         # 子文件夹标题灰色
NOTE_SIZE = 9
CARD_NUM_SIZE = 26            # 总览卡片数字放大
CARD_LABEL_SIZE = 10          # 卡片标签放大
BODY_SIZE = PARAM_VALUE_SIZE

# 文件明细分页策略（V69，用户 2026-11-13 彻底决定）：
#   **每个素材文件夹一律独立起页**，包括「文件夹结构」之后的第一个素材文件夹；
#   详细（参数）模式与缩略图模式统一执行。
#   V60 曾为"小文件夹很多"的素材（A机 → A001C001/A001C002… 每个 1 个文件）做过
#   "连续排版 + CondPageBreak" 的折中，导致素材文件夹在同一页中间接连出现、边界不清，
#   现已移除：素材被拆成 N 个小文件夹时，页数即约等于 N（每个文件夹从新页开始）。

# 中文字体候选（跨平台）。ReportLab / PIL 直读字体文件（不走系统字体系统），故需文件实际存在。
# macOS 26 已从文件系统移除 PingFang.ttc，主选 Hiragino Sans GB（W3 常规 subfont0 / W6 粗体 subfont2），
# 回退 STHeiti Light/Medium（簡体 subfont1）；Windows 用微软雅黑。
# 注：GUI 的 Tk 字体另用字体名 'PingFang SC'（Core Text 仍提供，见 run_gui 里的 FONT），无需文件。
if sys.platform == 'win32':
    _YH = os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts')
    FONT_CANDIDATES_REG  = [(_YH + '/msyh.ttc', 0)]
    FONT_CANDIDATES_BOLD = [(_YH + '/msyhbd.ttc', 0), (_YH + '/msyh.ttc', 0)]
else:  # macOS / Linux 兜底
    _F = '/System/Library/Fonts'
    _S = '/System/Library/Fonts/Supplemental'
    # 注意：PingFang.ttc / Hiragino Sans GB.ttc 均为 CFF(PostScript) 轮廓，reportlab 的 TTFont
    # 仅支持 TrueType(glyf) 轮廓无法加载；且 macOS 26 已从文件系统移除 PingFang.ttc。
    # 故 PDF 只用 TrueType 轮廓的系统字体（STHeiti / Arial Unicode / Songti）。
    # GUI 的 Tk 字体另走 Core Text 按名解析 'PingFang SC'，仍可用（见 run_gui 里的 FONT）。
    FONT_CANDIDATES_REG = [
        (_F + '/STHeiti Light.ttc', 1),         # 主选：簡体细体（weight 300，作常规）
        (_F + '/STHeiti Medium.ttc', 1),        # 回退：簡体中黑（weight 400）
        (_S + '/Arial Unicode.ttf', 0),         # 再退：Arial Unicode MS（全语种覆盖）
        (_S + '/Songti.ttc', 6),                # 最后回退：宋體-簡 標準體（weight 400）
    ]
    FONT_CANDIDATES_BOLD = [
        (_F + '/STHeiti Medium.ttc', 1),        # 主选：簡体中黑（weight 400，比 Light 重，作粗体）
        (_F + '/STHeiti Light.ttc', 1),         # 回退：细体（无更重字重时）
        (_S + '/Songti.ttc', 1),                # 再退：宋體-簡 粗體（weight 700）
    ]


def _first_cjk_font_path() -> Optional[str]:
    """返回首个存在的中文 TTF/TTC 路径，供 PIL 等需直读文件的场合使用。"""
    for path, _idx in FONT_CANDIDATES_REG:
        if os.path.exists(path):
            return path
    return None

# 编码名称简化映射
CODEC_SIMPLIFY = {
    'h264': 'H.264/AVC',
    'hevc': 'H.265/HEVC',
    'prores': 'Apple ProRes',
    'mpeg2video': 'MPEG-2 Video',
    'dnxhd': 'DNxHD',
    'dnxhr': 'DNxHR',
    'mjpeg': 'Motion JPEG',
    'av1': 'AV1',
    'vp9': 'VP9',
    'vp8': 'VP8',
    'mpeg4': 'MPEG-4 Visual',
    'msmpeg4v3': 'WMV3',
    'wmv3': 'Windows Media Video 9',
    'vc1': 'VC-1',
    'avchd': 'AVCHD',
}

# ProRes 等级映射 (profile_int, fourcc) -> 显示名
PRORES_PROFILES = {
    0: 'Apple ProRes 422 Proxy',
    1: 'Apple ProRes 422 LT',
    2: 'Apple ProRes 422',
    3: 'Apple ProRes 422 HQ',
    4: 'Apple ProRes 4444',
    5: 'Apple ProRes 4444 XQ',
}

PRORES_FOURCC = {
    'apco': 'Apple ProRes 422 Proxy',
    'apcs': 'Apple ProRes 422 LT',
    'apcn': 'Apple ProRes 422',
    'apch': 'Apple ProRes 422 HQ',
    'ap4h': 'Apple ProRes 4444',
    'ap4x': 'Apple ProRes 4444 XQ',
}

# 声道映射
CHANNEL_LAYOUTS = {
    1: '单声道',
    2: '立体声',
    6: '5.1 环绕声',
    8: '7.1 环绕声',
}

# 色彩空间映射
COLOR_SPACES = {
    'bt709': 'BT.709',
    'bt2020nc': 'BT.2020',
    'bt2020c': 'BT.2020 (常量)',
    'smpte170m': 'BT.601 (SMPTE 170M)',
    'smpte240m': 'SMPTE 240M',
}

# 伽马/传递函数映射（用于识别S-Log/C-Log/HLG/PQ等）
TRANSFER_FUNCTIONS = {
    # 标准
    'bt709': 'BT.709',
    'bt1886': 'BT.1886',
    'bt470m': 'BT.470M',
    'bt470bg': 'BT.470BG',
    'smpte170m': 'BT.601',
    'smpte240m': 'SMPTE 240M',
    'smpte2084': 'PQ (HDR10)',
    'smpte428': 'SMPTE 428',
    'arib-std-b67': 'HLG',
    'iec61966-2-1': 'sRGB',
    'iec61966-2-4': 'sRGB (BT.601)',
    'linear': 'Linear',
    'log100': 'Log 100:1',
    'log316': 'Log 316:1',
    # 索尼 S-Log
    'slog': 'S-Log',
    'slog2': 'S-Log2',
    'slog3': 'S-Log3',
    'log3g10': 'S-Log3',
    # 佳能 C-Log
    'clog': 'Canon Log',
    'clog2': 'C-Log2',
    'clog3': 'C-Log3',
    'logc2': 'ARRI LogC2',
    'logc3': 'ARRI LogC3',
    'logc': 'ARRI LogC',
    # 松下 V-Log
    'vlog': 'V-Log',
    'v-log': 'V-Log',
    # 大疆 D-Log
    'dlog': 'D-Log',
    'd-log': 'D-Log',
    'dlogm': 'D-Log M',
    # RED
    'redlog3g10': 'RED Log3G10',
    'redlogfilm': 'RED LogFilm',
    # BMDFilm
    'bmdfilm': 'BMD Film',
    # FUJIFILM F-Log
    'flog': 'F-Log',
    'flog2': 'F-Log2',
}


_RL_COLORS = None

def _init_colors():
    """初始化 ReportLab 颜色对象，Apple 风格 macOS 配色"""
    global COLOR_TITLE, COLOR_SUBTITLE, COLOR_SECTION, COLOR_BODY, COLOR_NOTE, COLOR_TEXT_3
    global COLOR_ACCENT, COLOR_BG_CARD, COLOR_BG_ANOMALY, COLOR_BORDER
    global COLOR_WHITE, COLOR_BLACK, COLOR_RED, COLOR_BLUE_BADGE, COLOR_RED_DARK, _RL_COLORS
    from reportlab.lib import colors as _rl_colors
    _RL_COLORS = _rl_colors
    COLOR_TITLE      = _rl_colors.HexColor('#1D1D1F')   # 近黑
    COLOR_SUBTITLE   = _rl_colors.HexColor('#86868B')   # 次要文字灰
    COLOR_SECTION    = _rl_colors.HexColor('#1D1D1F')   # 分区标题同主文字
    COLOR_BODY       = _rl_colors.HexColor('#37373A')   # 正文略浅
    COLOR_NOTE       = _rl_colors.HexColor('#86868B')
    COLOR_TEXT_3     = _rl_colors.HexColor('#A1A1A6')   # 三级文字
    COLOR_ACCENT     = _rl_colors.HexColor('#007AFF')   # 系统蓝
    COLOR_BG_CARD    = _rl_colors.HexColor('#F5F5F7')   # 浅灰底
    COLOR_BG_ANOMALY = _rl_colors.HexColor('#FFF5F5')
    COLOR_BORDER     = _rl_colors.HexColor('#E5E5EA')
    COLOR_WHITE      = _rl_colors.white
    COLOR_BLACK      = _rl_colors.black
    # 语义色（原散落硬编码，集中管理）
    COLOR_RED        = _rl_colors.HexColor('#FF3B30')   # 系统红（异常字段/统计）
    COLOR_BLUE_BADGE = _rl_colors.HexColor('#2563eb')   # 徽章蓝（Proxy/待确认/RAW）
    COLOR_RED_DARK   = _rl_colors.HexColor('#dc2626')   # 深红（读取失败/特殊标记）


# ============================================================
# Section 02: 工具函数
# ============================================================

def format_file_size(size_bytes: int) -> str:
    """格式化文件大小，自动适配单位"""
    if size_bytes is None:
        return "未知"
    size = float(size_bytes)
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024.0:
            if unit == 'B':
                return f"{int(size)} {unit}"
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PB"


def format_duration(seconds: float) -> str:
    """格式化总时长为 中文 小时/分钟/秒 格式（总览页用）"""
    if seconds is None or seconds <= 0:
        return "0秒"
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    parts = []
    if hours > 0:
        parts.append(f"{hours}小时")
    if minutes > 0:
        parts.append(f"{minutes}分钟")
    if secs > 0 or (hours == 0 and minutes == 0):
        parts.append(f"{secs}秒")
    return "".join(parts)


def format_duration_detail(seconds: float, fps: float = 25.0) -> str:
    """格式化单个视频文件时长为 HH:MM:SS:FF（共XX帧）格式"""
    if seconds is None or seconds <= 0:
        return "00:00:00:00 (共0帧)"
    if fps <= 0:
        fps = 25.0
    fps_int = int(round(fps))
    if fps_int <= 0:
        fps_int = 25
    total_frames = int(round(seconds * fps))
    frames = total_frames % fps_int
    total_secs = total_frames // fps_int
    secs = total_secs % 60
    total_mins = total_secs // 60
    mins = total_mins % 60
    hours = total_mins // 60
    return f"{hours:02d}:{mins:02d}:{secs:02d}:{frames:02d} (共{total_frames}帧)"


def format_duration_audio(seconds: float) -> str:
    """格式化音频时长为 HH:MM:SS 格式"""
    if seconds is None or seconds <= 0:
        return "00:00:00"
    total_secs = int(seconds)
    secs = total_secs % 60
    total_mins = total_secs // 60
    mins = total_mins % 60
    hours = total_mins // 60
    return f"{hours:02d}:{mins:02d}:{secs:02d}"


def format_bitrate(bps: int) -> str:
    """格式化码率"""
    if bps is None:
        return "未知"
    kbps = bps / 1000.0
    if kbps >= 1000:
        return f"{kbps/1000:.1f} Mbps"
    return f"{kbps:.0f} kbps"


def format_sample_rate(hz: int) -> str:
    """格式化采样率"""
    if hz is None:
        return "未知"
    khz = hz / 1000.0
    if khz == int(khz):
        return f"{int(khz)} kHz"
    return f"{khz:.1f} kHz"


def format_audio_codec(meta) -> str:
    """音频编码短名（V71，音频明细表用）。

    ffprobe 的 codec_long_name 又长又不统一：
    `PCM 32-bit floating point` / `PCM signed 16-bit little-endian` / `AAC (Advanced Audio Coding)`。
    10pt 卡片里旧代码只能硬截成 `PCM 32-BIT FLOATIN`（还丢了字），这里按"位深 + 类型"重写：
      PCM 32-bit floating point        → PCM 32bit float
      PCM signed 16-bit little-endian  → PCM 16bit int
      AAC (Advanced Audio Coding)      → AAC
    """
    long_name = (getattr(meta, 'audio_codec', '') or '').strip()
    low = long_name.lower()
    bit_depth = (getattr(meta, 'bit_depth', '') or '').strip()

    if 'pcm' in low:
        bits = ''
        m = re.search(r'(\d+)\s*-?\s*bit', low)
        if m:
            bits = f"{m.group(1)}bit"
        elif bit_depth:
            bits = bit_depth.replace(' ', '')          # "32bit float" → 32bit fl…
        is_float = ('float' in low) or ('float' in bit_depth.lower())
        kind = 'float' if is_float else 'int'
        return f"PCM {bits} {kind}".replace('  ', ' ').strip()

    # 非 PCM（AAC / AC-3 / ALAC …）：codec_name 通常就是最简洁的名字
    name = (getattr(meta, 'codec_name', '') or '').upper()
    if not name:
        name = re.sub(r'\b(little|big)[- ]endian\b', '', long_name, flags=re.I).strip(' ,-')
    if len(name) > 24:
        name = name[:23] + '…'
    return name or '—'


def format_timestamp(ts: float) -> str:
    """格式化时间戳"""
    return datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M')


def parse_frame_rate(rate_str: str) -> Tuple[str, float]:
    """解析帧率分数字符串，返回 (显示字符串, 浮点值)"""
    if not rate_str or rate_str == '0/0':
        return "未知", 0.0
    try:
        # 处理 "24000/1001" 或 "25/1" 等
        frac = Fraction(rate_str)
        fps = float(frac)
        if fps <= 0:
            return "未知", 0.0
        # 判断是否接近整数帧
        if abs(fps - round(fps)) < 0.01:
            return f"{int(round(fps))} fps", float(round(fps))
        return f"{fps:.3f} fps".rstrip('0').rstrip('.'), fps
    except (ValueError, ZeroDivisionError):
        return rate_str, 0.0


def format_fps_short(fps: float) -> str:
    """帧率简短形式（用于代理参数不一致标注）：50.0→'50'，23.976→'23.976'，无效→'?'"""
    try:
        fps = float(fps)
    except (TypeError, ValueError):
        return "?"
    if fps <= 0:
        return "?"
    if abs(fps - round(fps)) < 0.01:
        return str(int(round(fps)))
    return f"{fps:.3f}".rstrip('0').rstrip('.')


def proxy_badge_html(meta, base_size: float) -> str:
    """代理徽章 HTML 片段（无代理时返回空串）。

    V57：徽章字号比文件名小 PROXY_BADGE_SIZE_DELTA pt——文件名普遍很长，再加徽章文字
    容易过长折行；参数不一致时还要列出具体差异项（如"帧率50→25、声道1→2"），故单独缩小。
    base_size 为当前文件名实际字号（pt），两种报告模式各自传入。
    """
    if not getattr(meta, 'has_proxy', False):
        return ""
    badge_size = max(7.0, float(base_size) - PROXY_BADGE_SIZE_DELTA)
    if getattr(meta, 'proxy_param_mismatch', False):
        detail = (getattr(meta, 'proxy_mismatch_detail', '') or '').strip()
        text = '【另有Proxy代理-参数不一致' + (f'：{detail}' if detail else '') + '】'
    else:
        text = '[另有Proxy代理]'
    return f' <font color="{HEX_BLUE_BADGE}" size="{badge_size:g}"><b>{text}</b></font>'


def get_binary_path(name: str) -> str:
    """获取 ffmpeg/ffmpeg 路径，支持 PyInstaller 打包；找不到时回退系统 PATH（macOS 源码运行常用）"""
    # 1) 打包资源目录 或 源码 bin/ 目录
    if getattr(sys, 'frozen', False):
        # PyInstaller onedir + .app bundle 模式下：
        #   sys._MEIPASS = ...app/Contents/Frameworks  (放 dylib/Python 库)
        #   sys.executable = ...app/Contents/MacOS/程序名
        # 我们把 ffmpeg/ffprobe 放在 MacOS/bin/，所以用 executable 目录定位更准确
        base = os.path.dirname(sys.executable)
        if sys.platform == 'win32':
            base = getattr(sys, '_MEIPASS', base)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, 'bin', name)
    if os.path.exists(path):
        return path
    # 2) 系统 PATH 回退（例如 macOS 用 brew install ffmpeg 装在 /opt/homebrew/bin）
    found = shutil.which(name.replace('.exe', ''))
    if found:
        return found
    if sys.platform == 'win32':
        raise FileNotFoundError(f"找不到 {name}，请确认已完整解压程序目录，且 bin 文件夹内有该文件。")
    raise FileNotFoundError(
        f"找不到二进制文件: {name}\n"
        f"请把 {name} 放到 bin/ 目录，或通过 brew install ffmpeg 安装到系统 PATH 后重试。"
    )


def run_subprocess(args: List[str], timeout: int = 30) -> Tuple[int, str, str]:
    """运行子进程，Windows 下隐藏控制台窗口；macOS/Linux 直接运行"""
    kwargs = dict(capture_output=True, text=True, timeout=timeout,
                  encoding='utf-8', errors='replace')
    if sys.platform == 'win32':
        kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
    try:
        proc = subprocess.run(args, **kwargs)
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return -1, '', 'Timeout'
    except Exception as e:
        return -1, '', str(e)


# ============================================================
# Section 03: 数据结构
# ============================================================

@dataclass
class VideoMetadata:
    """单个视频文件的元数据"""
    full_path: str = ""
    root_folder: str = ""      # 所属根文件夹
    rel_path: str = ""        # 相对路径（含文件名）
    filename: str = ""

    # 文件基础
    file_size: int = 0
    created_time: float = 0.0
    modified_time: float = 0.0

    # 视频参数
    container: str = ""
    codec_name: str = ""      # 内部编码名（h264, prores 等）
    codec_display: str = ""   # 显示名称（如 Apple ProRes 422 HQ）
    width: int = 0
    height: int = 0
    resolution: str = ""
    rotation: float = 0.0     # 旋转元数据（度，如 -90/90/180）
    is_portrait: bool = False # 竖屏（旋转 90/270，如手机竖拍）
    sar: str = ""             # 像素宽高比 sample_aspect_ratio（如 64:45）
    dar: str = ""             # 显示宽高比 display_aspect_ratio（如 16:9）
    frame_rate_str: str = ""
    frame_rate_val: float = 0.0
    duration: float = 0.0
    chroma_subsampling: str = ""  # 色度采样（4:2:0/4:2:2/4:4:4）

    # 音频参数
    audio_tracks: int = 0
    audio_codec: str = ""
    sample_rate: int = 0
    channels: int = 0            # 第一条音轨的声道数（用于"声道"列显示）
    total_channels: int = 0      # 全部音轨声道数合计（V58）：B机 MXF 8轨×1ch=8声道。
                                 # 只比第一条会把"8声道被压成2声道"误写成"1→2"，故核验用合计值
    channel_config: str = ""
    is_audio_only: bool = False # 是否纯音频文件
    is_image: bool = False      # 是否图片文件
    is_raw: bool = False        # 是否RAW格式图片
    has_raw: bool = False       # 是否存在同名RAW文件

    # 码率
    total_bitrate: int = 0

    # 缩略图
    thumbnail_path: str = ""
    thumbnail_failed: bool = False
    thumb_width: int = 0
    thumb_height: int = 0
    # 简洁模式四帧缩略图路径 [first, 33%, 66%, last]
    multi_thumbs: List[str] = field(default_factory=list)

    # 状态标记
    error: bool = False
    error_msg: str = ""
    is_anomaly: bool = False
    anomaly_reasons: List[str] = field(default_factory=list)
    anomaly_fields: set = field(default_factory=set)  # {'resolution','framerate','codec'}
    need_verify: bool = False
    verify_mismatches: List[str] = field(default_factory=list)
    is_proxy: bool = False       # 是否为代理文件
    has_proxy: bool = False      # 原素材是否存在对应代理
    proxy_meta: Optional['VideoMetadata'] = None  # 对应的代理文件元数据（原素材持有）
    proxy_param_mismatch: bool = False  # 代理与源参数不一致（帧率/声道数），徽章改"参数不一致"
    proxy_mismatch_detail: str = ""     # 具体不一致项（V57），如"帧率50→25、声道1→2"，徽章内标出

    @property
    def folder_group(self) -> str:
        """返回所属文件夹分组（相对于根目录）"""
        dirname = os.path.dirname(self.rel_path)
        if not dirname:
            return "(根目录)"
        return dirname

    @property
    def display_ratio(self) -> float:
        """显示比例（高/宽），考虑像素宽高比 SAR：B机 720×576 SAR64:45 → 0.5625 (16:9)。
        竖屏（旋转90/270）返回竖版比例。"""
        if not self.width or not self.height:
            return 9 / 16
        sw = sh = 1.0
        if self.sar and self.sar != 'N/A' and ':' in self.sar:
            try:
                sw, sh = (float(x) for x in self.sar.split(':'))
            except (ValueError, ZeroDivisionError):
                pass
        if self.is_portrait:
            return (self.width * sw) / (self.height * sh)   # 竖屏：高/宽 > 1
        return (self.height * sh) / (self.width * sw)       # 横屏：高/宽 < 1


# ============================================================
# Section 04: 元数据提取器
# ============================================================

class MetadataExtractor:
    """使用 ffprobe 提取视频元数据"""

    # 类级诊断：MediaInfo 兜底失败的原因（最多留 10 条）。
    # 这些异常以前被静默吞掉，导致"报告里分辨率是未知"无从定位；现在会汇总进 GUI 日志。
    mediainfo_errors: List[str] = []

    def __init__(self):
        self.ffprobe_path = get_binary_path('ffprobe.exe' if sys.platform == 'win32' else 'ffprobe')

    @classmethod
    def _record_mediainfo_error(cls, msg: str):
        try:
            cls.mediainfo_errors.append(msg)
            del cls.mediainfo_errors[:-10]
        except Exception:
            pass

    def extract(self, file_path: str, root_folder: str) -> VideoMetadata:
        """提取单个文件的元数据"""
        meta = VideoMetadata()
        meta.full_path = file_path
        meta.root_folder = root_folder
        meta.filename = os.path.basename(file_path)
        meta.rel_path = os.path.relpath(file_path, root_folder)

        ext = os.path.splitext(file_path)[1].lower()

        # 图片文件特殊处理
        if ext in IMAGE_EXTENSIONS:
            meta.is_image = True
            meta.is_audio_only = False
            meta.is_raw = ext in RAW_EXTENSIONS
            meta.duration = 0
            meta.audio_tracks = 0
            meta.container = ext[1:].upper() + " 图片"
            meta.codec_display = "静态图片" if not meta.is_raw else "RAW 图片"
            meta.frame_rate_str = "—"
            meta.chroma_subsampling = "—"
            meta.channel_config = "—"
            try:
                meta.file_size = os.path.getsize(file_path)
                meta.created_time = os.path.getctime(file_path)
                meta.modified_time = os.path.getmtime(file_path)
            except OSError:
                pass
            # 可预览图片读取分辨率，RAW不读取
            if not meta.is_raw:
                try:
                    from PIL import Image
                    resample = getattr(Image, 'Resampling', Image).LANCZOS
                    with Image.open(file_path) as img:
                        meta.width, meta.height = img.size
                        meta.resolution = f"{meta.width}x{meta.height}"
                except Exception:
                    meta.resolution = "未知"
            else:
                meta.resolution = "RAW"
            return meta

        try:
            meta.file_size = os.path.getsize(file_path)
            meta.created_time = os.path.getctime(file_path)
            meta.modified_time = os.path.getmtime(file_path)
        except OSError:
            pass

        try:
            self._run_ffprobe(meta)
        except Exception as e:
            meta.error = True
            meta.error_msg = str(e)[:100]

        return meta

    def _run_ffprobe(self, meta: VideoMetadata):
        """运行 ffprobe 并解析结果"""
        args = [
            self.ffprobe_path, '-v', 'quiet', '-print_format', 'json',
            '-show_format', '-show_streams',
            meta.full_path
        ]
        ret, stdout, stderr = run_subprocess(args, timeout=30)
        if ret != 0 or not stdout:
            raise RuntimeError(f"ffprobe 失败: {stderr[:80]}")

        data = json.loads(stdout)
        fmt = data.get('format', {})
        streams = data.get('streams', [])

        # 容器格式（结合文件扩展名精确判断）
        fmt_name = fmt.get('format_name', '')
        ext = os.path.splitext(meta.full_path)[1].lower()
        meta.container = self._simplify_container(fmt_name, ext)

        # 时长
        duration_str = fmt.get('duration', '0')
        try:
            meta.duration = float(duration_str)
        except (ValueError, TypeError):
            meta.duration = 0.0

        # 总码率
        br = fmt.get('bit_rate')
        if br:
            try:
                meta.total_bitrate = int(br)
            except (ValueError, TypeError):
                pass

        # 视频流
        video_streams = [s for s in streams if s.get('codec_type') == 'video']
        audio_streams = [s for s in streams if s.get('codec_type') == 'audio']

        if video_streams:
            self._parse_video_stream(video_streams[0], meta)
            meta.is_audio_only = False
            # ffprobe 认不出的编码（如 Sony X-OCN MXF）时的兜底链：
            # ① 相机边车 XML（纯 Python 读，最可靠）→ 补分辨率 + 编码
            # ② MediaInfo（通用，覆盖无 XML 的其他厂商/格式）→ 只补分辨率
            # 正常 H.264/ProRes 两者都不会触发（零开销）。
            if meta.width <= 0 or meta.height <= 0 or not meta.codec_name:
                self._sidecar_fill(meta)
            if meta.width <= 0 or meta.height <= 0:
                self._mediainfo_fill_video(meta)
        else:
            # 纯音频文件
            meta.is_audio_only = True
            meta.codec_display = "(纯音频)"
            meta.resolution = "—"
            meta.frame_rate_str = "—"
            meta.chroma_subsampling = "—"
            ext_audio = os.path.splitext(meta.full_path)[1].lower()
            meta.container = self._simplify_container(fmt.get('format_name', ''), ext_audio)

        # 音频流
        meta.audio_tracks = len(audio_streams)
        # 合计声道数（V58）：源常由多条单声道音轨组成（B机 MXF = 8轨×1ch = 8声道），
        # 只取第一条会误报（8声道被压成2声道却显示"1→2"）；这里对全部音轨求和
        total_ch = 0
        for _s in audio_streams:
            try:
                total_ch += int(_s.get('channels') or 0)
            except (TypeError, ValueError):
                pass
        meta.total_channels = total_ch
        if audio_streams:
            self._parse_audio_stream(audio_streams[0], meta)
            # 多条音轨时"声道"列只显示首轨会误导（B机 8轨×单声道 会显示成"单声道"），
            # 补出合计（V58）：如 "8声道 (8×单声道)"；单轨保持原样
            if meta.audio_tracks > 1 and meta.total_channels > 0:
                meta.channel_config = f"{meta.total_channels}声道 ({meta.audio_tracks}×{meta.channel_config})"
            # 提取位深（音频文件）
            bd = audio_streams[0].get('bits_per_raw_sample') or audio_streams[0].get('bits_per_sample')
            if bd:
                meta.bit_depth = f"{bd}bit"
            else:
                sample_fmt = audio_streams[0].get('sample_fmt', '')
                if 'fltp' in sample_fmt:
                    meta.bit_depth = "32bit float"
                elif 'flt' in sample_fmt:
                    meta.bit_depth = "32bit float"
                elif 's16' in sample_fmt:
                    meta.bit_depth = "16bit"
                elif 's24' in sample_fmt:
                    meta.bit_depth = "24bit"
                elif 's32' in sample_fmt:
                    meta.bit_depth = "32bit"
                elif 'u8' in sample_fmt:
                    meta.bit_depth = "8bit"

    def _parse_video_stream(self, stream: dict, meta: VideoMetadata):
        """解析视频流信息"""
        codec_name = stream.get('codec_name', '').lower()
        meta.codec_name = codec_name

        # 编码显示名称
        if codec_name == 'prores':
            # ProRes 等级检测
            profile = stream.get('profile', -1)
            fourcc = stream.get('codec_tag_string', '').lower()
            display = None
            if isinstance(profile, int) and profile in PRORES_PROFILES:
                display = PRORES_PROFILES[profile]
            elif fourcc in PRORES_FOURCC:
                display = PRORES_FOURCC[fourcc]
            else:
                display = 'Apple ProRes'
            meta.codec_display = display
        elif codec_name in CODEC_SIMPLIFY:
            meta.codec_display = CODEC_SIMPLIFY[codec_name]
        else:
            long_name = stream.get('codec_long_name', codec_name)
            # 简化冗长名称
            meta.codec_display = long_name.split('/')[0].strip()[:40]

        # 分辨率
        meta.width = int(stream.get('width', 0))
        meta.height = int(stream.get('height', 0))

        # 旋转元数据（手机竖拍等；ffprobe 放在 side_data 的 Display Matrix 里）
        rotation = 0.0
        for sd in stream.get('side_data_list', []) or []:
            if sd.get('side_data_type') == 'Display Matrix':
                try:
                    rotation = float(sd.get('rotation', 0))
                except (TypeError, ValueError):
                    rotation = 0.0
                break
        meta.rotation = rotation % 360.0
        meta.is_portrait = abs(meta.rotation - 90.0) < 1.0 or abs(meta.rotation - 270.0) < 1.0

        # 像素宽高比 / 显示宽高比（B机等 MPEG 素材像素非 1:1，如 720×576 实际显示 16:9）
        meta.sar = stream.get('sample_aspect_ratio', '') or ''
        dar_raw = stream.get('display_aspect_ratio', '') or 'N/A'
        if dar_raw and dar_raw != 'N/A':
            meta.dar = dar_raw
        elif meta.width and meta.height and meta.sar and meta.sar != 'N/A' and ':' in meta.sar:
            # 无 DAR 时按 SAR 推算：DAR = (W×SARw) : (H×SARh)
            try:
                sw, sh = (int(x) for x in meta.sar.split(':'))
                from math import gcd
                num, den = meta.width * sw, meta.height * sh
                g = gcd(num, den)
                meta.dar = f"{num // g}:{den // g}"
            except (ValueError, ZeroDivisionError):
                meta.dar = ""

        # 分辨率展示：竖屏写 高×宽（如 2160×3840）；像素非1:1时追加单像素比例
        # （如 B机 720×576 SAR 64:45 → "720x576 (单像素比例64:45)"，直观说明像素不是正方形）
        self._apply_resolution(meta)

        # 帧率
        r_frame = stream.get('r_frame_rate', '0/0')
        avg_frame = stream.get('avg_frame_rate', '0/0')
        frame_rate_src = r_frame if r_frame != '0/0' else avg_frame
        meta.frame_rate_str, meta.frame_rate_val = parse_frame_rate(frame_rate_src)

        # 色度采样（从像素格式解析）
        pix_fmt = stream.get('pix_fmt', '').lower()
        meta.pix_fmt = pix_fmt
        # 归一化：去掉 j 前缀（yuvj420p = yuv420p JPEG范围）和位深后缀
        normalized = pix_fmt.replace('yuvj', 'yuv')
        if any(k in normalized for k in ['yuv444', 'gbrp', 'rgb', 'yuva444', 'bgra', 'rgba']):
            meta.chroma_subsampling = '4:4:4'
        elif any(k in normalized for k in ['yuv422', 'nv16', 'nv20', 'yuvj422']):
            meta.chroma_subsampling = '4:2:2'
        elif any(k in normalized for k in ['yuv420', 'nv12', 'nv21', 'yuvj420']):
            meta.chroma_subsampling = '4:2:0'
        elif 'yuv411' in normalized:
            meta.chroma_subsampling = '4:1:1'
        elif 'yuv410' in normalized:
            meta.chroma_subsampling = '4:1:0'
        elif 'gray' in normalized or 'pal8' in normalized:
            meta.chroma_subsampling = '灰度'
        elif not pix_fmt:
            meta.chroma_subsampling = '未知'
        else:
            # 其他不常见格式直接显示pix_fmt
            meta.chroma_subsampling = pix_fmt

    def _apply_resolution(self, meta: VideoMetadata):
        """按 width/height/竖屏/SAR 生成 meta.resolution。
        ffprobe 路径与 MediaInfo 兜底路径共用，避免两处逻辑不一致。"""
        if meta.width and meta.height:
            if meta.is_portrait:
                meta.resolution = f"{meta.height}x{meta.width} (竖屏)"
            else:
                meta.resolution = f"{meta.width}x{meta.height}"
                if meta.sar and meta.sar != 'N/A' and meta.sar != '1:1':
                    meta.resolution += f" (单像素比例{meta.sar})"
        else:
            meta.resolution = "未知"

    def _mediainfo_fill_video(self, meta: VideoMetadata) -> bool:
        """ffprobe 兜底：当它认不出编码/宽高时，用项目已内置的 MediaInfo 补齐分辨率。

        典型场景：**Sony X-OCN**（ILME-FX5 等）的 MXF——ffmpeg 不支持该编码，
        ffprobe 只给出 codec_name=unknown / width=0 / height=0 / codec_tag=0x0000，
        报告因此显示"分辨率: 未知"；而 MediaInfo 能正确报出 4992x2808。
        仅在 ffprobe 拿不到宽高时调用（正常的 H.264/ProRes 等不会走这里，无性能损失）。
        """
        if meta.width > 0 and meta.height > 0:
            return False
        try:
            from pymediainfo import MediaInfo
        except Exception as e:
            self._record_mediainfo_error(f"import pymediainfo 失败: {type(e).__name__}: {e}")
            return False
        try:
            minfo = MediaInfo.parse(meta.full_path)
        except Exception as e:
            self._record_mediainfo_error(f"MediaInfo.parse 失败({os.path.basename(meta.full_path)}): {type(e).__name__}: {e}")
            return False
        for t in minfo.tracks:
            if getattr(t, 'track_type', None) != 'Video':
                continue
            try:
                w = int(t.width or 0)
                h = int(t.height or 0)
            except (TypeError, ValueError):
                continue
            if w <= 0 or h <= 0:
                continue
            meta.width, meta.height = w, h
            # MediaInfo 的像素宽高比是 3 位小数（如 "1.422"），转成 ffprobe 风格的 "n:m"。
            # 分母限制 50：标准 SAR 的分母都很小（64:45 / 40:33 / 16:15 / 4:3…），
            # 放宽到 100 会把 64:45 近似成 91:64（精度反而更差）。
            par = str(getattr(t, 'pixel_aspect_ratio', '') or '').strip()
            if par and par not in ('1.000', '1.0', '1', '1:1'):
                try:
                    frac = Fraction(par).limit_denominator(50)
                    if frac.numerator > 0 and frac.denominator > 0 and frac != 1:
                        meta.sar = f"{frac.numerator}:{frac.denominator}"
                except (ValueError, ZeroDivisionError):
                    pass
            self._apply_resolution(meta)
            return True
        self._record_mediainfo_error(f"MediaInfo 未给出宽高({os.path.basename(meta.full_path)})")
        return False

    def _sidecar_fill(self, meta: VideoMetadata) -> bool:
        """从**相机边车 XML** 补分辨率与编码（ffprobe 认不出的格式，如 Sony X-OCN）。

        Sony 无机内命名 `<文件名去扩展>M01.xml`，内含：
            <VideoFrame videoCodec="X-OCN_H_LT_5K_16:9" .../>
            <VideoLayout pixel="4992" numOfVerticalLine="2808" pixelAspect="1:1" .../>
        实现是**纯 Python 读 XML**（无原生库依赖），比 MediaInfo 更可靠，故优先使用
        （V63 实测：某环境下 MediaInfo 兜底整体失败，而边车 XML 每次都成功）。
        仅在 ffprobe 给不出宽高/编码时启用（正常 H.264/ProRes 不会走到这里）。
        """
        need_res = meta.width <= 0 or meta.height <= 0
        need_codec = not meta.codec_name
        if not (need_res or need_codec):
            return False
        directory = os.path.dirname(meta.full_path)
        stem = os.path.splitext(os.path.basename(meta.full_path))[0]
        try:
            names = os.listdir(directory)
        except OSError:
            return False
        candidates = [n for n in names
                      if n.lower().endswith('.xml') and n.lower().startswith(stem.lower())]
        if not candidates:
            return False
        # 优先 <stem>M01.xml（Sony 惯例），其余同前缀 xml 作为兜底
        candidates.sort(key=lambda n: (not n.lower().endswith('m01.xml'), n.lower()))
        import xml.etree.ElementTree as ET
        for n in candidates[:3]:
            try:
                root = ET.parse(os.path.join(directory, n)).getroot()
            except Exception:
                continue
            got = False
            for el in root.iter():
                if need_codec and el.tag.endswith('VideoFrame'):
                    codec = (el.get('videoCodec') or '').strip()
                    if codec:
                        meta.codec_name = codec
                        meta.codec_display = codec[:40]
                        need_codec = False
                        got = True
                if need_res and el.tag.endswith('VideoLayout'):
                    try:
                        w = int(el.get('pixel') or 0)
                        h = int(el.get('numOfVerticalLine') or 0)
                    except (TypeError, ValueError):
                        continue
                    if w > 0 and h > 0:
                        meta.width, meta.height = w, h
                        par = (el.get('pixelAspect') or '').strip()
                        if par and par not in ('1:1', '1.000', '1', '1.0'):
                            meta.sar = par
                        self._apply_resolution(meta)
                        need_res = False
                        got = True
            if got:
                return True
        return False

    def _parse_audio_stream(self, stream: dict, meta: VideoMetadata):
        """解析音频流信息"""
        acodec = stream.get('codec_name', '').lower()
        acodec_long = stream.get('codec_long_name', acodec)
        meta.audio_codec = acodec_long.split('/')[0].strip()[:40]

        # 采样率
        sr = stream.get('sample_rate')
        if sr:
            try:
                meta.sample_rate = int(sr)
            except (ValueError, TypeError):
                pass

        # 声道
        ch = stream.get('channels', 0)
        meta.channels = int(ch) if ch else 0
        layout = stream.get('channel_layout', '')
        if meta.channels in CHANNEL_LAYOUTS:
            meta.channel_config = CHANNEL_LAYOUTS[meta.channels]
        elif layout:
            meta.channel_config = layout
        else:
            meta.channel_config = f"{meta.channels}声道" if meta.channels else "未知"

    def _simplify_container(self, fmt_name: str, ext: str = '') -> str:
        """简化容器格式名称，优先通过文件扩展名精确判断"""
        # 首先通过扩展名精确判断（这是最可靠的）
        ext_map = {
            '.mp4': 'MP4',
            '.mov': 'QuickTime MOV',
            '.m4v': 'MP4',
            '.m4a': 'M4A',
            '.mxf': 'MXF',
            '.mkv': 'Matroska MKV',
            '.webm': 'WebM',
            '.avi': 'AVI',
            '.wmv': 'WMV',
            '.asf': 'ASF/WMV',
            '.mts': 'MPEG-TS (MTS)',
            '.m2ts': 'M2TS (BDAV)',
            '.mpg': 'MPEG',
            '.mpeg': 'MPEG',
            '.ts': 'MPEG-TS',
            '.mp3': 'MP3',
            '.wav': 'WAV',
            '.flac': 'FLAC',
            '.ogg': 'OGG',
            '.aac': 'AAC',
            '.ac3': 'AC3',
            '.dts': 'DTS',
            '.wma': 'WMA',
        }
        if ext in ext_map:
            return ext_map[ext]

        # 扩展名未知时，回退到 ffprobe format_name
        if not fmt_name:
            return "未知"
        names = [n.strip().lower() for n in fmt_name.split(',')]
        mapping = {
            'mp4': 'MP4',
            'mov': 'QuickTime MOV',
            'mxf': 'MXF',
            'mkv': 'Matroska MKV',
            'webm': 'WebM',
            'avi': 'AVI',
            'wmv': 'WMV',
            'asf': 'ASF/WMV',
            'mpegts': 'MPEG-TS',
            'm2ts': 'M2TS',
        }
        for n in names:
            if n in mapping:
                return mapping[n]
        return names[0].upper() if names else "未知"


# ============================================================
# Section 05: 缩略图生成器
# ============================================================

def _summary_counts(counts, limit=12):
    items = counts.most_common(limit)
    text = '、'.join(f'{label} {n}' for label, n in items)
    rest = sum(counts.values()) - sum(n for _, n in items)
    if rest:
        text += f'、其他 {rest}'
    return text or '无'


def _decode_failure(rc, error):
    if error == 'Timeout':
        return '超时'
    if not error.strip() and rc == 0:
        return '无有效输出'
    lower = error.lower()
    for token, label in (('no space left', '磁盘空间不足'), ('permission denied', '无权限'),
                         ('no device', '设备不可用'), ('not supported', '不支持'),
                         ('invalid data', '数据无效'), ('out of memory', '内存不足')):
        if token in lower:
            return label
    return f'解码异常(返回码 {int(rc)})'


def _codec_label(meta):
    # 只认常见编码，不回显来自容器标签、相机备注、文件名的任意文字。
    code = (meta.codec_name or '').lower()
    return code if code in ('h264', 'hevc', 'prores', 'dnxhd', 'mjpeg', 'mpeg2video',
                             'mpeg4', 'av1', 'vp9', 'vp8', 'rawvideo', 'jpeg2000', 'dvvideo',
                             'h265', 'xavc', 'cfhd', 'ffv1', 'h263', 'v210', 'r210') else '其他/未知'


def _file_type(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in SUPPORTED_EXTENSIONS or ext in AUDIO_EXTENSIONS or ext in IMAGE_EXTENSIONS:
        return ext[1:].upper()
    return '其他'


def _media_summary(items):
    videos = [m for m in items if not m.is_image and not m.is_audio_only]
    raw = sum(bool(m.is_raw) for m in items)
    yield (f'视频 {len(videos)}，音频 {sum(m.is_audio_only for m in items)}，'
           f'图片 {sum(m.is_image for m in items)}（含 RAW 图片 {raw}），'
           f'读取异常 {sum(m.error for m in items)}，分辨率未知 {sum(not (m.width and m.height) for m in videos)}')
    if videos:
        profiles = Counter()
        for m in videos:
            fmt = getattr(m, 'pix_fmt', '')
            pix = fmt if re.fullmatch(r'(?:yuva?[j]?|gbrap?|gray|p0|nv|rgb|bgr)[0-9pleba]{1,12}', fmt or '') else '其他'
            profiles[f'{_codec_label(m)} {m.width}×{m.height} {m.frame_rate_val:.2f}fps {pix}'] += 1
        yield '视频规格：' + _summary_counts(profiles)
        yield (f'视频合计 {sum(m.duration for m in videos):.1f}s，竖屏 {sum(m.is_portrait for m in videos)}，'
               f'无音轨 {sum(not m.audio_tracks for m in videos)}，多音轨 {sum(m.audio_tracks > 1 for m in videos)}')


def _sample_details(tasks, elapsed, report_mode):
    videos = [m for m in tasks if not m.is_image and not m.is_audio_only]
    target = 3 if report_mode == 'simple' else 1

    def frames(m):
        if m.thumbnail_failed or not m.thumbnail_path:
            return 0
        return len(m.multi_thumbs) if target == 3 else 1

    missing = Counter(frames(m) for m in videos)
    if videos:
        yield f'每条目标 {target} 帧；' + '，'.join(f'取到 {n} 帧 {k} 条' for n, k in sorted(missing.items()))
    ranks = sorted(enumerate(videos, 1), key=lambda pair: elapsed.get(id(pair[1]), 0), reverse=True)
    # 给慢任务和不完整任务保留规格。编号仅在本轮有效，避免每个文件都刷一行日志。
    samples = ranks[:3] + [pair for pair in ranks[3:] if frames(pair[1]) < target][:5]
    for i, m in samples:
        source = '代理' if m.is_proxy else '原片'
        yield (f'样本 #{i} · {source} {_file_type(m.filename)} {_codec_label(m)} '
               f'{m.width}×{m.height}，时长 {m.duration:.1f}s，取到 {frames(m)}/{target} 帧，'
               f'用时 {elapsed.get(id(m), 0):.2f}s')


def _layout_summary(builder):
    """目录编号仅在本轮有效。按实际渲染出的 Table 记录页码，不猜算页容量。"""
    groups = builder._detail_groups
    pages = builder._card_pages
    per_page = Counter()
    for counts in pages.values():
        per_page.update(counts)
    singles = sum(n == 1 for n in per_page.values())
    single_dirs = sum(n == 1 for _, n, _, _ in groups)
    yield (f'PDF 共 {builder._page_count} 页。明细按文件夹独立起页 {len(groups)} 次，'
           f'仅 1 条视频的目录 {single_dirs} 个。')
    yield (f'实际视频卡片 {sum(per_page.values())} 张，分布于 {len(per_page)} 页，'
           f'仅 1 张视频卡片的页 {singles} 页（同页可能有图片或音频）。')
    if per_page:
        yield '每页视频卡片分布：' + _summary_counts(Counter(f'{n} 张的页数' for n in per_page.values()))
    if single_dirs >= 2:
        yield '排查提示：多个目录各含 1 条视频。请先核对独立起页规则，再排查同目录卡片拆页。'
    # 编号按本轮遍历分配。保留父子关系，不写出路径、文件名或跨报告可追踪的哈希。
    ids = {}
    rows = []
    for group, nv, na, ni in groups:
        root, sub = group
        parts = [root] + ([] if sub == '(根目录)' else sub.split(os.sep))
        branch = []
        for i in range(len(parts)):
            key = tuple(parts[:i + 1])
            branch.append(str(ids.setdefault(key, len(ids) + 1)))
        mapping = pages.get(group, {})
        loc = '，'.join(f'P{page}×{count}' for page, count in sorted(mapping.items()))
        rows.append(f'目录 {"/".join(branch)} · 视频 {nv} / 音频 {na} / 图片 {ni} · 视频卡片 {loc or "无"}')
    if rows:
        yield '匿名目录层级（P 为 PDF 实际页码）\n' + '\n'.join(rows)



class ThumbnailGenerator:
    """使用 ffmpeg 提取视频中间帧"""

    # V1.0.1 性能：每个 ffmpeg 进程的解码线程上限。
    # 原来不限制 → 8 个并发 ffmpeg 各自吃满全核（CPU/内存带宽过度订阅）。
    # 每个进程限 2 线程，跨视频并发数由调用方降到 2–4（见 process 的 th_workers）。
    DECODE_THREADS = 2

    def __init__(self, temp_dir: str, report_mode: str = "detailed"):
        self.ffmpeg_path = get_binary_path('ffmpeg.exe' if sys.platform == 'win32' else 'ffmpeg')
        self.temp_dir = temp_dir
        self.report_mode = report_mode
        self._apple_silicon = sys.platform == 'darwin' and os.uname().machine == 'arm64'
        self._nvdec = False
        if sys.platform == 'win32':
            from win_support import has_nvdec_driver
            self._nvdec = has_nvdec_driver()
        # 仅在本次报告内记住解码失败的编码与像素格式，避免反复启动不支持的硬解。
        self._unsupported = set()
        self._d3d_devices = None
        self._hardware_attempts = Counter()
        self._fallbacks = set()
        self._fallback_lock = threading.Lock()
        self._decode_counts = Counter()
        self._standard_counts = Counter()
        self._sampled = {}

    def _windows_decoder(self, meta: VideoMetadata) -> str:
        # 本轮首次需要非 CUDA 路径时才测试 D3D11 设备。不要依赖主显示器或 GPU 编号。
        from win_support import d3d11_options
        fmt = (meta.codec_name, getattr(meta, 'pix_fmt', ''))
        with self._fallback_lock:
            if self._nvdec and ('cuda', *fmt) not in self._unsupported:
                return 'cuda'
            if self._d3d_devices is None:
                devices = []
                for vendor in ('amd', 'intel'):
                    # 只用生成的 16 像素色块初始化设备，不读取素材。
                    probe = [self.ffmpeg_path, '-nostdin', '-loglevel', 'error',
                             *d3d11_options(vendor)[:2], '-f', 'lavfi', '-i', 'color=size=16x16',
                             '-frames:v', '1', '-f', 'null', '-']
                    rc, _, err = run_subprocess(probe, timeout=3)
                    if rc == 0 and not err.strip():
                        devices.append(vendor)
                self._d3d_devices = tuple(devices)
            for vendor in self._d3d_devices:
                if (vendor, *fmt) not in self._unsupported:
                    return vendor
        return 'software'

    def fast_decoder(self, meta: VideoMetadata) -> str:
        """只加速已经探明的 4K MP4 原片。"""
        if ((self._apple_silicon or sys.platform == "win32") and not meta.is_proxy and not meta.is_audio_only
                and not meta.is_image and meta.codec_name in ('hevc', 'h264')
                and max(meta.width, meta.height) == 3840 and min(meta.width, meta.height) == 2160
                and meta.full_path.lower().endswith('.mp4')):
            if self._apple_silicon:
                return 'videotoolbox' if meta.codec_name == 'hevc' else 'software'
            return self._windows_decoder(meta)
        return ''

    def _thumb_vf(self, meta: VideoMetadata) -> str:
        """构建缩略图缩放滤镜：像素宽高比非 1:1 时（如 B机 720×576 SAR 64:45），
        按显示比例输出方形像素（320×180 而非 320×256），否则 JPEG 会以存储比例展示。"""
        vf = f'scale={THUMB_WIDTH}:-2'
        sar = getattr(meta, 'sar', '') or ''
        if sar and sar != 'N/A' and sar != '1:1' and not meta.is_portrait:
            out_h = int(round(THUMB_WIDTH * meta.display_ratio / 2) * 2)
            if 0 < out_h <= THUMB_WIDTH * 3:
                vf = f'scale={THUMB_WIDTH}:{out_h},setsar=1'
        return vf

    def _generate_single_thumb(self, meta: VideoMetadata, seek_point: float, suffix: str,
                               output_seek: bool = False, mode: str = None) -> str:
        """在指定时间点生成一张缩略图（V1.0.1 加了 mode）。

        mode（都给 ffmpeg 保证"解码到目标时刻"）：
          None/accurate —— `-ss t -i file`：输入前 seek，解码到目标时刻（有索引容器首选）
          sseof         —— `-sseof -0.5 -i file`：从文件末尾相对定位（无索引 TS 尾帧首选）
          coarse        —— 两段式：`-noaccurate_seek -ss (t-8) -i file -ss delta`
                           前端只做粗定位（不精确），后端 `-ss delta` 解码到目标帧
          linear        —— `-i file -ss t`：从头解码到 t（最后兜底，很慢）

        每条命令都加 `-threads:v 2`（见 DECODE_THREADS）和 `-loglevel error`。
        ⚠️ V70 教训：`-noaccurate_seek` 不能直接作为最终取帧方式（会落在
        缺参考帧的位置、输出绿块）；两段式里它只是粗定位，精确由后端的 -ss 完成。
        """
        name_hash = hashlib.md5((meta.full_path + suffix).encode('utf-8')).hexdigest()[:12]
        thumb_path = os.path.join(self.temp_dir, f"{name_hash}.jpg")
        if meta.duration <= 0:
            return ""
        if mode is None:
            mode = 'linear' if output_seek else 'accurate'
        head = [self.ffmpeg_path, '-nostdin', '-y', '-loglevel', 'error']
        if self.DECODE_THREADS:
            head += ['-threads:v', str(self.DECODE_THREADS)]
        tail = ['-vframes', '1', '-vf', self._thumb_vf(meta), '-q:v', '5', thumb_path]
        if mode == 'linear':
            args = head + ['-i', meta.full_path, '-ss', str(seek_point)] + tail
        elif mode == 'sseof':
            args = head + ['-sseof', '-0.5', '-i', meta.full_path] + tail
        elif mode == 'coarse':
            coarse = max(0.0, seek_point - 8.0)
            args = head + ['-noaccurate_seek', '-ss', str(coarse), '-i', meta.full_path,
                           '-ss', str(max(0.0, seek_point - coarse))] + tail
        else:
            args = head + ['-ss', str(seek_point), '-i', meta.full_path] + tail
        # 已经用 ffprobe 读过元数据。只在首次精确定位时减少重复探测。
        # 10-bit 4:2:2 H.264 在部分 Mac 上无法硬解，仍用软件解码。
        decoder = self.fast_decoder(meta) if mode == 'accurate' else ''
        while decoder:
            with self._fallback_lock:
                if meta.full_path in self._fallbacks:
                    break
                if decoder != 'software':
                    self._hardware_attempts[decoder] += 1
            opts = ['-an', '-sn', '-dn', '-probesize', '65536', '-analyzeduration', '100000']
            if decoder in ('videotoolbox', 'cuda'):
                opts += ['-hwaccel', decoder]
            elif decoder in ('amd', 'intel'):
                from win_support import d3d11_options
                opts += d3d11_options(decoder)
            fast = head + opts + args[len(head):]
            if self._run_fast(fast, decoder, meta, thumb_path):
                return thumb_path
            # 删除本次失败的输出，不能把残图当成下一次重试的结果。
            if os.path.exists(thumb_path):
                os.remove(thumb_path)
            if decoder in ('cuda', 'amd', 'intel'):
                with self._fallback_lock:
                    self._unsupported.add((decoder, meta.codec_name, getattr(meta, 'pix_fmt', '')))
                # 每次失败至少排除一个设备。没有下一块卡时直接按旧版精确软解。
                decoder = self._windows_decoder(meta)
                if decoder != 'software':
                    continue
            with self._fallback_lock:
                self._fallbacks.add(meta.full_path)
            break
        ret, stdout, stderr = run_subprocess(args, timeout=30)
        ok = ret == 0 and os.path.exists(thumb_path) and os.path.getsize(thumb_path) > 0
        seek = {'accurate': '精确', 'linear': '线性', 'sseof': '尾定位', 'coarse': '粗定位'}.get(mode, '其他')
        with self._fallback_lock:
            self._standard_counts[seek + ('成功' if ok else _decode_failure(ret, stderr))] += 1
        return thumb_path if ok else ''

    def _run_fast(self, cmd, decoder, meta, thumb_path):
        """仅在每类硬解首次调用时读取 get_format 证据，不多跑一次解码。"""
        codec = _codec_label(meta)
        key = (decoder, codec)
        with self._fallback_lock:
            sample = decoder != 'software' and key not in self._sampled
            if sample:
                self._sampled[key] = None
        if sample:
            cmd = list(cmd)
            cmd[cmd.index('-loglevel') + 1] = 'level+debug'
        rc, _, errors = run_subprocess(cmd, timeout=10)
        formats = []
        if sample:
            formats = re.findall(r'\[debug\] Format (\w+) chosen by get_format\(\)', errors)
            # 恢复原 -loglevel error 的失败判定；不保留调试文本（其中可能有客户路径）。
            if '[debug]' in errors or '[info]' in errors:
                errors = '\n'.join(s for s in errors.splitlines()
                                   if re.search(r'\[(?:error|fatal|panic)\]', s)
                                   and not re.search(r'\[(?:debug|verbose|info|warning)\].*\[(?:error|fatal|panic)\]', s))
        success = (rc == 0 and not errors.strip() and os.path.isfile(thumb_path)
                   and os.path.getsize(thumb_path) > 0)
        with self._fallback_lock:
            self._decode_counts[key, '请求'] += 1
            if success:
                self._decode_counts[key, '出图'] += 1
            else:
                self._decode_counts[key, _decode_failure(rc, errors)] += 1
            if sample:
                expected = {'videotoolbox': ('videotoolbox_vld', 'videotoolbox'),
                            'cuda': ('cuda',), 'amd': ('d3d11', 'd3d11va_vld'),
                            'intel': ('d3d11', 'd3d11va_vld')}
                if success and formats and formats[-1] in expected.get(decoder, ()):
                    self._sampled[key] = formats[-1]
                else:
                    self._sampled[key] = '未确认' if success else '本次失败'
        return success

    def decoder_summary(self):
        names = {'videotoolbox': 'Apple VideoToolbox', 'cuda': 'NVIDIA NVDEC',
                 'intel': 'Intel D3D11VA', 'amd': 'AMD D3D11VA', 'software': '快速软解'}
        with self._fallback_lock:
            counts = self._decode_counts.copy()
            sampled = self._sampled.copy()
            standard = self._standard_counts.copy()
        result = []
        if not sampled:
            result.append('本轮未请求硬件解码')
        for key in sorted({k for k, event in counts}):
            backend, codec = key
            attempts, ok = counts[key, '请求'], counts[key, '出图']
            label = f'{names.get(backend, "其他")} · {codec}：请求 {attempts} 次，出图 {ok} 次'
            failures = [f'{event} {n}' for (k, event), n in counts.items()
                        if k == key and event not in ('请求', '出图')]
            if failures:
                label += '，失败转重试（' + '、'.join(failures) + '）'
            if key in sampled:
                label += '，首次抽样格式 ' + (sampled[key] or '未完成')
            result.append(label)
        if sampled:
            result.append('抽样格式来自 FFmpeg 的解码器选择，不代表每帧都由硬件执行。')
        if standard:
            result.append('常规软解：' + _summary_counts(standard))
        return result


    def _thumb_at(self, meta: VideoMetadata, seek_point: float, suffix: str,
                  linear_seek: bool = False) -> str:
        """取指定时间点的缩略图（V1.0.1 性能改造）。

        优先级：精确 seek →（无索引 TS 尾帧先试 sseof -0.5）→ 两段式粗定位 → 从头解码兜底。
        最后一步才走 linear（很慢）。V70 里 mpegts 尾帧无条件 linear，
        是"只有原素材时 10–20 分钟"的头号嫌疑。
        """
        ext = os.path.splitext(meta.full_path)[1].lower()
        if linear_seek and ext in NO_INDEX_EXTENSIONS:
            p = self._generate_single_thumb(meta, seek_point, suffix, mode='sseof')
            if p:
                return p
        p = self._generate_single_thumb(meta, seek_point, suffix, mode='accurate')
        if p:
            return p
        if seek_point > 10:
            p = self._generate_single_thumb(meta, seek_point, suffix, mode='coarse')
            if p:
                return p
        return self._generate_single_thumb(meta, seek_point, suffix, mode='linear')

    def generate(self, meta: VideoMetadata) -> bool:
        """为视频生成缩略图，纯音频生成音乐图标占位，可预览图片直接缩放生成缩略图，RAW生成占位图。简洁模式生成4帧缩略图"""
        if meta.is_image:
            if meta.is_raw:
                self._make_placeholder(meta, "RAW", color=(240, 244, 248), text_color=(37, 99, 235))
                return True
            return self._make_image_thumb(meta)
        if meta.is_audio_only:
            self._make_placeholder(meta, "♪ 音频", color=(240, 244, 248), text_color=(37, 99, 235))
            return True
        if meta.error or meta.duration <= 0:
            self._make_placeholder(meta, "无法预览")
            return False

        dur = meta.duration
        # 详细模式：只需要1张中间缩略图；如果是被原素材引用的代理文件，也只需要1张
        # 简洁模式下的视频才生成4帧
        need_multi = (self.report_mode == "simple") and (not meta.is_audio_only) and ((not getattr(meta, 'is_proxy', False)) or getattr(meta, '_need_multi', False))

        if need_multi:
            # 简洁模式：3帧缩略图（首帧、中间帧、尾帧）
            # V70：尾帧从 `dur-0.3` 改为 `dur-0.5`——无索引的 mpegts 末尾约 0.4 秒 seek 必落空
            # （`dur-0.3` 抽不出帧 → 只剩 2 张 → 报告里三格变同一张图）。
            no_index = os.path.splitext(meta.full_path)[1].lower() in NO_INDEX_EXTENSIONS
            seek_points = [
                (0.02 * dur, "first", False),
                (0.5 * dur, "mid", False),
                # 尾帧：无索引容器改用"从头解码"，避免 seek 落在缺参考帧的位置抽出绿块
                (max(0.02 * dur, dur - 0.5), "last", no_index),
            ]
            meta.multi_thumbs = []
            # 同一条视频的 3 帧串行抽即可——跨视频的并行已由 process() 的外层线程池负责，
            # 这里若再开线程池会与外层嵌套、造成超订阅（核数×3 个 ffmpeg 进程）。
            meta.multi_thumbs = [p for p in (
                self._thumb_at(meta, sp[0], sp[1], linear_seek=sp[2]) for sp in seek_points) if p]
            # 用中间帧作为主缩略图
            if len(meta.multi_thumbs) >= 2:
                meta.thumbnail_path = meta.multi_thumbs[1]
            elif meta.multi_thumbs:
                meta.thumbnail_path = meta.multi_thumbs[0]
            else:
                self._make_placeholder(meta, "无法预览")
                return False
            try:
                from PIL import Image
                with Image.open(meta.thumbnail_path) as img:
                    meta.thumb_width, meta.thumb_height = img.size
            except Exception:
                meta.thumb_width = THUMB_WIDTH
                meta.thumb_height = int(THUMB_WIDTH * meta.display_ratio) if meta.width else 180
            return True
        else:
            # 详细模式 / 代理文件：单帧缩略图，节省时间
            # 如果是代理文件，用第一帧就行，不用找中间点
            if getattr(meta, 'is_proxy', False):
                seek_point = 0.1 * dur
                suffix = "proxy"
                thumb_path = self._thumb_at(meta, seek_point, suffix)
                if thumb_path:
                    meta.thumbnail_path = thumb_path
                    try:
                        from PIL import Image
                        with Image.open(thumb_path) as img:
                            meta.thumb_width, meta.thumb_height = img.size
                    except Exception:
                        meta.thumb_width = THUMB_WIDTH
                        meta.thumb_height = int(THUMB_WIDTH * meta.display_ratio) if meta.width else 180
                    return True
                else:
                    self._make_placeholder(meta, "无法预览")
                    return False
            else:
                # 原视频：第一帧（0.1秒避免黑屏）
                # V70：改走 _thumb_at（精确解码 + 取不到时从头解码兜底），与简洁模式统一
                thumb_path = self._thumb_at(meta, 0.1, "")
                meta.thumbnail_path = thumb_path

                if thumb_path and os.path.exists(thumb_path) and os.path.getsize(thumb_path) > 0:
                    try:
                        from PIL import Image
                        with Image.open(thumb_path) as img:
                            meta.thumb_width, meta.thumb_height = img.size
                    except Exception:
                        meta.thumb_width = THUMB_WIDTH
                        meta.thumb_height = int(THUMB_WIDTH * meta.display_ratio) if meta.width else 180
                    return True
                else:
                    self._make_placeholder(meta, "无法预览")
                    return False

    def _make_image_thumb(self, meta: VideoMetadata) -> bool:
        """为图片文件生成缩略图（直接缩放原图）"""
        try:
            from PIL import Image
            name_hash = hashlib.md5(meta.full_path.encode('utf-8')).hexdigest()[:12]
            thumb_path = os.path.join(self.temp_dir, f"{name_hash}.jpg")
            meta.thumbnail_path = thumb_path

            with Image.open(meta.full_path) as img:
                # 转RGB处理带alpha通道的图片
                if img.mode in ('RGBA', 'P', 'LA'):
                    img = img.convert('RGB')
                # 计算缩放比例
                w, h = img.size
                ratio = max(THUMB_WIDTH / w, THUMB_WIDTH / h) if w > 0 and h > 0 else 1
                new_w = int(w * ratio) if ratio < 1 else w
                new_h = int(h * ratio) if ratio < 1 else h
                # 兼容新旧Pillow版本
                resample = getattr(Image, 'Resampling', Image).LANCZOS
                img.thumbnail((new_w, new_h), resample)
                img.save(thumb_path, 'JPEG', quality=85)
                meta.thumb_width = new_w
                meta.thumb_height = new_h
            return True
        except Exception:
            self._make_placeholder(meta, "无法预览图片")
            return False

    def _make_placeholder(self, meta: VideoMetadata, text: str,
                          color=(230, 230, 230), text_color=(150, 150, 150)):
        """生成占位图"""
        try:
            from PIL import Image, ImageDraw, ImageFont
            name_hash = hashlib.md5(meta.full_path.encode('utf-8')).hexdigest()[:12]
            thumb_path = os.path.join(self.temp_dir, f"{name_hash}.jpg")
            meta.thumbnail_path = thumb_path
            w, h = THUMB_WIDTH, 180
            img = Image.new('RGB', (w, h), color=color)
            draw = ImageDraw.Draw(img)
            try:
                _pf = _first_cjk_font_path()
                font = ImageFont.truetype(_pf, 20) if _pf else ImageFont.load_default()
            except Exception:
                font = ImageFont.load_default()
            bbox = draw.textbbox((0, 0), text, font=font)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            draw.text(((w - tw) / 2, (h - th) / 2), text, fill=text_color, font=font)
            img.save(thumb_path, 'JPEG', quality=80)
            meta.thumb_width = w
            meta.thumb_height = h
        except Exception:
            meta.thumbnail_failed = True


# ============================================================
# Section 06: 一致性分析 & 双引擎校验
# ============================================================

class ConsistencyAnalyzer:
    """分析素材参数一致性，标记异常文件"""

    def analyze(self, metadatas: List[VideoMetadata]) -> List[VideoMetadata]:
        """分析并标记异常文件，返回异常文件列表。同时记录每个异常字段到 m.anomaly_fields"""
        # 仅对视频文件做一致性检测（跳过音频和图片）
        valid = [m for m in metadatas if not m.error and not m.is_audio_only and not m.is_image]
        if len(valid) < 3:
            return []

        # 统计三个维度的主流值
        res_counter = Counter(m.resolution for m in valid)
        fps_counter = Counter(m.frame_rate_str for m in valid)
        codec_counter = Counter(m.codec_display for m in valid)

        main_res = res_counter.most_common(1)[0][0]
        main_fps = fps_counter.most_common(1)[0][0]
        main_codec = codec_counter.most_common(1)[0][0]

        anomalies = []
        anomaly_threshold = 0.15  # 占比低于15%才标记为异常
        for m in valid:
            reasons = []
            m.anomaly_fields = set()
            res_ratio = res_counter[m.resolution] / len(valid)
            fps_ratio = fps_counter[m.frame_rate_str] / len(valid)
            codec_ratio = codec_counter[m.codec_display] / len(valid)

            if m.resolution != main_res and res_ratio < anomaly_threshold:
                reasons.append(f"<font color='{HEX_RED_DARK}'>{m.resolution}</font> 分辨率差异（主流{main_res}）")
                m.anomaly_fields.add('resolution')
            if m.frame_rate_str != main_fps and fps_ratio < anomaly_threshold:
                reasons.append(f"<font color='{HEX_RED_DARK}'>{m.frame_rate_str}</font> 帧率差异（主流{main_fps}）")
                m.anomaly_fields.add('framerate')
            if m.codec_display != main_codec and codec_ratio < anomaly_threshold:
                reasons.append(f"<font color='{HEX_RED_DARK}'>{m.codec_display}</font> 编码差异（主流{main_codec}）")
                m.anomaly_fields.add('codec')
            if reasons:
                m.is_anomaly = True
                m.anomaly_reasons = reasons
                anomalies.append(m)
            else:
                m.anomaly_fields = set()

        # V70：「一致性异常」列表按文件名排序。
        # 之前按 metadatas 顺序（= 磁盘扫描顺序）渲染，报告里就是乱序，很扎眼；
        # 这里按**文件名**排（跨 Card/文件夹也按名连续，00000→00097 那样），忽略大小写。
        anomalies.sort(key=lambda m: m.filename.lower())
        return anomalies


class DualEngineVerifier:
    """双引擎校验（ffprobe + pymediainfo）"""

    def __init__(self):
        self.available = False
        try:
            from pymediainfo import MediaInfo
            self.MediaInfo = MediaInfo
            self.available = True
        except Exception:
            # macOS 若未装 libmediainfo，import 可能抛非 ImportError；这里宽口径兜底，双引擎自动停用
            pass

    def verify(self, meta: VideoMetadata):
        """使用 pymediainfo 校验关键字段"""
        if not self.available:
            return
        try:
            minfo = self.MediaInfo.parse(meta.full_path)
            video_tracks = [t for t in minfo.tracks if t.track_type == 'Video']
            if not video_tracks:
                return
            vt = video_tracks[0]

            mismatches = []

            # 编码比对（简化）
            mi_codec = (vt.codec_name or '').lower().replace(' ', '')
            fp_codec = meta.codec_name.lower().replace(' ', '')
            if mi_codec and fp_codec and mi_codec not in fp_codec and fp_codec not in mi_codec:
                mismatches.append("编码")

            # 分辨率
            mi_w = vt.width or 0
            mi_h = vt.height or 0
            if mi_w and mi_h and (abs(mi_w - meta.width) > 4 or abs(mi_h - meta.height) > 4):
                mismatches.append("分辨率")

            # 帧率
            mi_fps = vt.frame_rate or 0
            if mi_fps and meta.frame_rate_val > 0 and abs(float(mi_fps) - meta.frame_rate_val) > 0.5:
                mismatches.append("帧率")

            # 时长
            mi_dur = vt.duration / 1000.0 if vt.duration else 0
            if mi_dur > 0 and meta.duration > 0 and abs(mi_dur - meta.duration) > 2.0:
                mismatches.append("时长")

            if mismatches:
                meta.need_verify = True
                meta.verify_mismatches = mismatches
        except Exception:
            pass


# ============================================================
# Section 07: PDF 报告生成器
# ============================================================

class PDFReportBuilder:
    """使用 ReportLab 生成 PDF 报告"""

    def __init__(self, report_title: str, root_folders: List[str], report_mode: str = "detailed"):
        _init_colors()
        self.report_title = report_title
        self.root_folders = root_folders
        self.report_mode = report_mode
        self._register_fonts()

    def _register_fonts(self):
        """注册中文字体。ReportLab 直读字体文件：macOS 26 已无 PingFang.ttc，
        主选 Hiragino Sans GB（W3 常规 / W6 粗体），回退 STHeiti；Windows 用微软雅黑。
        全部失败回退 Helvetica（中文将无法显示，仅兜底）。同时注册 fontFamily 使 <b> 内联粗体生效。"""
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        def _try_register(font_name, candidates):
            for path, idx in candidates:
                if not os.path.exists(path):
                    continue
                try:
                    pdfmetrics.registerFont(TTFont(font_name, path, subfontIndex=idx))
                    return True
                except Exception:
                    continue
            return False

        reg_ok = _try_register('YaHei', FONT_CANDIDATES_REG)
        bold_ok = _try_register('YaHei-Bold', FONT_CANDIDATES_BOLD) if reg_ok else False
        if reg_ok:
            self.font_reg = 'YaHei'
            self.font_bold = 'YaHei-Bold' if bold_ok else 'YaHei'
            # 注册字体族，使 Paragraph 中的 <b>...</b> 内联粗体真正切换到粗体字重
            pdfmetrics.registerFontFamily(
                'YaHei',
                normal='YaHei',
                bold=self.font_bold,
                italic='YaHei',
                boldItalic=self.font_bold,
            )
        else:
            # 回退到 Helvetica（中文将无法显示，仅作兜底）
            self.font_reg = 'Helvetica'
            self.font_bold = 'Helvetica-Bold'

    def build(self, metadatas: List[VideoMetadata], anomalies: List[VideoMetadata],
              output_path: str, enable_consistency: bool, proxy_stats: dict = None,
              all_metadatas: List[VideoMetadata] = None, progress_cb=None):
        """构建 PDF 报告，all_metadatas用于文件夹结构展示（包含所有文件）
        progress_cb: 可选进度回调，PDF 构建阶段分步更新百分比"""
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import cm, mm
        from reportlab.platypus import (
            BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer,
            Table, TableStyle, Image, KeepTogether, PageBreak, NextPageTemplate
        )
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

        self.cm = cm
        self.mm = mm
        self.A4 = A4
        self.PageBreak = PageBreak
        self.NextPageTemplate = NextPageTemplate
        self.Spacer = Spacer
        self.Paragraph = Paragraph
        self.Image = Image
        self.KeepTogether = KeepTogether
        self.Table = Table
        self.TableStyle = TableStyle
        self.styles = self._build_styles(ParagraphStyle, TA_CENTER, TA_LEFT)

        # 用于文件夹结构展示的完整文件列表（包含所有文件）
        self.all_metadatas = all_metadatas if all_metadatas is not None else metadatas

        doc = BaseDocTemplate(
            output_path, pagesize=A4,
            leftMargin=1.5*cm, rightMargin=1.5*cm,
            topMargin=1.5*cm, bottomMargin=1.2*cm,
            title=self.report_title, creator=f"{APP_NAME} {APP_DISPLAY_VERSION}"
        )

        # 保留原有排版与分页。仅观察 ReportLab 在页面上实际放置的视频表格。
        self._detail_groups = []
        self._card_pages = {}
        original_after = doc.afterFlowable

        def observe_card(flowable):
            original_after(flowable)
            group = getattr(flowable, '_dz_video_group', None)
            if group is not None:
                self._card_pages.setdefault(group, Counter())[doc.page] += 1

        doc.afterFlowable = observe_card

        # 封面页模板（无页眉）
        cover_frame = Frame(1.5*cm, 1.2*cm, A4[0]-3.0*cm, A4[1]-2.7*cm, id='cover')
        # 正文页模板（有页眉页脚）
        content_frame = Frame(1.5*cm, 1.0*cm, A4[0]-3.0*cm, A4[1]-2.8*cm, id='content')

        doc.addPageTemplates([
            PageTemplate(id='cover', frames=cover_frame, onPage=self._draw_cover_bg),
            PageTemplate(id='content', frames=content_frame, onPage=self._draw_header_footer),
        ])

        elements = []
        # 计算统计数据
        stats = self._compute_stats(metadatas)

        # 1. 封面
        elements.extend(self._build_cover(stats, metadatas))
        elements.append(NextPageTemplate('content'))
        elements.append(PageBreak())
        if progress_cb:
            progress_cb(88)

        if proxy_stats is None:
            proxy_stats = {'proxy_count': 0, 'proxy_size': 0, 'proxy_video_duration': 0.0}
        # 2. 总览页
        elements.extend(self._build_overview(metadatas, anomalies, stats, enable_consistency, proxy_stats))
        if progress_cb:
            progress_cb(92)

        # 3. 文件明细
        elements.append(self.Spacer(1, 0.3*self.cm))
        elements.extend(self._build_details(metadatas, stats))
        if progress_cb:
            progress_cb(96)

        # 4. 渲染 PDF（耗时步骤，提前到 98 让用户感知）
        if progress_cb:
            progress_cb(98)
        try:
            doc.build(elements)
        finally:
            del doc.afterFlowable
        self._page_count = doc.page
        return output_path

    def _build_styles(self, ParagraphStyle, TA_CENTER, TA_LEFT):
        """构建段落样式（Apple 风格：大行距、充足留白、清晰层级）"""
        LS = 1.65  # 全局行间距倍数增大
        return {
            'title': ParagraphStyle('title', fontName=self.font_bold, fontSize=TITLE_SIZE,
                                    textColor=COLOR_TITLE, alignment=TA_CENTER, leading=TITLE_SIZE*1.25),
            'subtitle': ParagraphStyle('subtitle', fontName=self.font_reg, fontSize=SUBTITLE_SIZE,
                                       textColor=COLOR_SUBTITLE, alignment=TA_CENTER, leading=SUBTITLE_SIZE*1.4),
            'cover_note': ParagraphStyle('cover_note', fontName=self.font_reg, fontSize=COVER_NOTE_SIZE,
                                         textColor=COLOR_NOTE, alignment=TA_CENTER, leading=COVER_NOTE_SIZE*LS),
            'section': ParagraphStyle('section', fontName=self.font_bold, fontSize=SECTION_SIZE,
                                      textColor=COLOR_TITLE, alignment=TA_LEFT, leading=SECTION_SIZE*1.4,
                                      spaceBefore=16, spaceAfter=10),
            'root_folder': ParagraphStyle('rootfolder', fontName=self.font_bold, fontSize=ROOT_FOLDER_SIZE,
                                          textColor=COLOR_TITLE, alignment=TA_LEFT, leading=ROOT_FOLDER_SIZE*LS,
                                          spaceBefore=12, spaceAfter=6),
            'sub_folder': ParagraphStyle('subfolder', fontName=self.font_reg, fontSize=SUB_FOLDER_SIZE,
                                         textColor=COLOR_TEXT_3, alignment=TA_LEFT, leading=SUB_FOLDER_SIZE*LS,
                                         spaceBefore=6, spaceAfter=3),
            'sub_section': ParagraphStyle('sub_section', fontName=self.font_bold, fontSize=SECTION_SIZE-2,
                                          textColor=COLOR_TITLE, alignment=TA_LEFT, leading=(SECTION_SIZE-2)*1.4,
                                          spaceBefore=8, spaceAfter=6),
            'body': ParagraphStyle('body', fontName=self.font_reg, fontSize=PARAM_VALUE_SIZE,
                                   textColor=COLOR_BODY, alignment=TA_LEFT, leading=PARAM_VALUE_SIZE*LS),
            'body_center': ParagraphStyle('body_c', fontName=self.font_reg, fontSize=PARAM_VALUE_SIZE,
                                          textColor=COLOR_BODY, alignment=TA_CENTER, leading=PARAM_VALUE_SIZE*LS),
            'note': ParagraphStyle('note', fontName=self.font_reg, fontSize=NOTE_SIZE,
                                   textColor=COLOR_NOTE, alignment=TA_LEFT, leading=NOTE_SIZE*LS),
            'note_center': ParagraphStyle('note_c', fontName=self.font_reg, fontSize=NOTE_SIZE,
                                          textColor=COLOR_NOTE, alignment=TA_CENTER, leading=NOTE_SIZE*LS),
            'filename': ParagraphStyle('filename', fontName=self.font_bold, fontSize=FILENAME_SIZE,
                                       textColor=COLOR_TITLE, alignment=TA_LEFT, leading=FILENAME_SIZE*1.12),  # 行间距缩小30%
            'param_label': ParagraphStyle('plabel', fontName=self.font_reg, fontSize=PARAM_LABEL_SIZE,
                                          textColor=COLOR_TEXT_3, alignment=TA_LEFT, leading=PARAM_VALUE_SIZE*LS),
            'param_value': ParagraphStyle('pvalue', fontName=self.font_reg, fontSize=PARAM_VALUE_SIZE,
                                          textColor=COLOR_BODY, alignment=TA_LEFT, leading=PARAM_VALUE_SIZE*LS),
            'param_value_red': ParagraphStyle('pvaluered', fontName=self.font_bold, fontSize=PARAM_VALUE_SIZE,
                                              textColor=_RL_COLORS.HexColor(HEX_RED), alignment=TA_LEFT,
                                              leading=PARAM_VALUE_SIZE*LS),
            'card_num': ParagraphStyle('cardnum', fontName=self.font_bold, fontSize=CARD_NUM_SIZE,
                                       textColor=COLOR_ACCENT, alignment=TA_CENTER, leading=CARD_NUM_SIZE*1.2),
            'card_num_dur': ParagraphStyle('cardnumdur', fontName=self.font_bold, fontSize=18,
                                           textColor=COLOR_ACCENT, alignment=TA_CENTER, leading=20),
            'card_label': ParagraphStyle('cardlabel', fontName=self.font_reg, fontSize=CARD_LABEL_SIZE,
                                         textColor=COLOR_TEXT_3, alignment=TA_CENTER, leading=CARD_LABEL_SIZE*1.4),
            'dist_header': ParagraphStyle('disthead', fontName=self.font_bold, fontSize=SECTION_SIZE-3,
                                          textColor=COLOR_TITLE, alignment=TA_LEFT, leading=(SECTION_SIZE-3)*LS),
            'pie_label': ParagraphStyle('pielabel', fontName=self.font_reg, fontSize=PARAM_LABEL_SIZE,
                                        textColor=COLOR_BODY, alignment=TA_LEFT, leading=PARAM_LABEL_SIZE*LS),
        }

    def _draw_cover_bg(self, canvas, doc):
        """封面页（Apple 风格：纯净、居中、无装饰线）"""
        canvas.saveState()
        w, h = self.A4
        # 无装饰线，完全留白
        canvas.restoreState()

    def _draw_header_footer(self, canvas, doc):
        """正文页页眉页脚（Apple 风格：简洁细线、灰字、居中页码）"""
        canvas.saveState()
        w, h = self.A4
        # 页眉线（极细浅灰）
        canvas.setStrokeColor(COLOR_BORDER)
        canvas.setLineWidth(0.4)
        canvas.line(1.5*self.cm, h - 1.2*self.cm, w - 1.5*self.cm, h - 1.2*self.cm)
        # 页眉文字（左对齐、浅灰小字）
        canvas.setFont(self.font_reg, 8)
        canvas.setFillColor(COLOR_TEXT_3)
        canvas.drawString(1.5*self.cm, h - 1.0*self.cm, self.report_title)
        # 页脚页码（无短横线、居中、浅灰）
        canvas.drawCentredString(w/2, 0.8*self.cm, str(doc.page))
        # 页脚右下角：生成此报告的软件版本（便于确认"报告是哪一版生成的"，
        # 避免重打包后仍用旧实例跑出来的报告被误认为新版，V61）
        canvas.setFont(self.font_reg, 7)
        canvas.setFillColor(COLOR_TEXT_3)
        canvas.drawRightString(w - 1.5*self.cm, 0.8*self.cm, APP_DISPLAY_VERSION)
        canvas.restoreState()

    def _compute_stats(self, metadatas: List[VideoMetadata]) -> dict:
        """计算统计数据"""
        valid = [m for m in metadatas if not m.error]
        videos = [m for m in valid if not m.is_audio_only and not m.is_image]
        audios = [m for m in valid if m.is_audio_only]
        images = [m for m in valid if m.is_image]
        total_files = len(metadatas)
        valid_count = len(valid)
        video_duration = sum(m.duration for m in videos)
        audio_duration = sum(m.duration for m in audios)
        total_size = sum(m.file_size for m in valid)

        # 格式分布（仅视频用于编码/分辨率/帧率分布）
        def _short_res(r: str) -> str:
            """分辨率饼图用短标签：去掉 (单像素比例..) / (竖屏) 等括号后缀，仅保留基础分辨率"""
            if not r:
                return r
            for ch in ('(', '（'):
                idx = r.find(ch)
                if idx > 0:
                    return r[:idx]
            return r

        codec_dist = Counter(m.codec_display for m in videos)
        res_dist = Counter(_short_res(m.resolution) for m in videos)
        fps_dist = Counter(m.frame_rate_str for m in videos)
        container_dist = Counter(m.container for m in valid)

        return {
            'total_files': total_files,
            'video_count': len(videos),
            'audio_count': len(audios),
            'image_count': len(images),
            'valid_count': valid_count,
            'error_count': total_files - valid_count,
            'video_duration': video_duration,
            'audio_duration': audio_duration,
            'total_size': total_size,
            'codec_dist': codec_dist,
            'res_dist': res_dist,
            'fps_dist': fps_dist,
            'container_dist': container_dist,
            'images': images,
        }

    def _build_cover(self, stats: dict, metadatas: List[VideoMetadata]) -> list:
        """构建封面页：大标题 + 底部扫描概览卡片组"""
        elements = []
        mode_text = "参数模式" if self.report_mode != "simple" else "缩略图模式"
        elements.append(self.Spacer(1, 4.5*self.cm))
        elements.append(self.Paragraph(self.report_title, self.styles['title']))
        elements.append(self.Spacer(1, 0.8*self.cm))
        elements.append(self.Paragraph("素材技术参数报告", self.styles['subtitle']))
        elements.append(self.Spacer(1, 0.3*self.cm))
        elements.append(self.Paragraph(f"当前报告模式：{mode_text}", self.styles['cover_note']))
        elements.append(self.Spacer(1, 6.5*self.cm))

        # 底部：扫描概览卡片组（圆角白卡，提升设计感）
        cover_w = self.A4[0] - 3.0*self.cm
        item_w = cover_w / 3 - 0.15*self.cm

        def _cover_stat(num_text, label):
            num_p = self.Paragraph(str(num_text), self.styles['card_num'])
            lab_p = self.Paragraph(label, self.styles['card_label'])
            t = self.Table([[num_p], [lab_p]], colWidths=[item_w])
            t.setStyle(self.TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), COLOR_WHITE),
                ('BOX', (0, 0), (-1, -1), 0.7, COLOR_BORDER),
                ('ROUNDEDCORNERS', [8, 8, 8, 8]),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 2),
                ('TOPPADDING', (0, 1), (-1, 1), 0),
                ('BOTTOMPADDING', (0, 1), (-1, 1), 10),
            ]))
            return t

        cover_cards = [
            _cover_stat(stats['valid_count'], "素材文件"),
            _cover_stat(stats['video_count'], "视频"),
            _cover_stat(stats['image_count'], "图片"),
        ]
        cover_row = self.Table([cover_cards], colWidths=[item_w, item_w, item_w])
        cover_row.setStyle(self.TableStyle([
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]))
        elements.append(cover_row)
        elements.append(self.Spacer(1, 0.8*self.cm))

        # 生成时间
        now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        elements.append(self.Paragraph(
            f"生成时间：{now}", self.styles['cover_note']))
        elements.append(self.Spacer(1, 0.3*self.cm))
        elements.append(self.Paragraph(
            f"扫描目录数：{len(self.root_folders)} 个", self.styles['cover_note']))
        return elements

    def _build_overview(self, metadatas, anomalies, stats, enable_consistency, proxy_stats):
        """构建总览页（Apple 风格：圆角白底卡片、充足留白、大数字突出）"""
        from reportlab.graphics.shapes import Drawing
        from reportlab.graphics.charts.piecharts import Pie

        elements = []
        w = self.A4[0] - 3.0*self.cm

        elements.append(self.Paragraph("总览", self.styles['section']))
        elements.append(self.Spacer(1, 0.6*self.cm))

        # 统计数据
        valid_originals = [m for m in metadatas if not m.error]
        error_count = stats['error_count']
        original_count = len(valid_originals)
        proxy_count = proxy_stats['proxy_count']
        total_count = original_count + proxy_count + error_count
        original_size = sum(m.file_size for m in valid_originals)
        proxy_size = proxy_stats['proxy_size']
        total_size = original_size + proxy_size
        video_dur_text = format_duration(stats['video_duration']) if stats['video_count'] > 0 else "—"
        audio_dur_text = format_duration(stats['audio_duration']) if stats['audio_count'] > 0 else "—"

        # Apple 风格统计卡片：6张白底圆角卡片，2行×3列
        card_w = w / 3 - 0.25*self.cm

        def _stat_card(num, label):
            """单张统计卡片：大数字、下方小字标签（圆角）"""
            num_para = self.Paragraph(str(num), self.styles['card_num'])
            label_para = self.Paragraph(label, self.styles['card_label'])
            t = self.Table([[num_para], [label_para]], colWidths=[card_w])
            t.setStyle(self.TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), COLOR_WHITE),
                ('BOX', (0, 0), (-1, -1), 0.7, COLOR_BORDER),
                ('ROUNDEDCORNERS', [8, 8, 8, 8]),  # 圆角卡片
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 2),
                ('TOPPADDING', (0, 1), (-1, 1), 0),
                ('BOTTOMPADDING', (0, 1), (-1, 1), 12),
                ('LEFTPADDING', (0, 0), (-1, -1), 8),
                ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ]))
            return t

        # 第一行
        row1_data = [
            _stat_card(total_count, "总文件数"),
            _stat_card(original_count, "原文件"),
            _stat_card(proxy_count, "代理文件"),
        ]
        row1 = self.Table([row1_data], colWidths=[card_w, card_w, card_w])
        row1.setStyle(self.TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]))
        elements.append(row1)
        elements.append(self.Spacer(1, 0.35*self.cm))

        # 第二行
        row2_data = [
            _stat_card(format_file_size(total_size), "总大小"),
            _stat_card(format_file_size(original_size), "原文件大小"),
            _stat_card(format_file_size(proxy_size), "代理文件大小"),
        ]
        row2 = self.Table([row2_data], colWidths=[card_w, card_w, card_w])
        row2.setStyle(self.TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]))
        elements.append(row2)
        elements.append(self.Spacer(1, 0.35*self.cm))

        # 时长卡片：2张大卡
        big_card_w = w / 2 - 0.18*self.cm

        def _dur_card(dur_text, label):
            num_para = self.Paragraph(dur_text, self.styles['card_num_dur'])
            label_para = self.Paragraph(label, self.styles['card_label'])
            t = self.Table([[num_para], [label_para]], colWidths=[big_card_w])
            t.setStyle(self.TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), COLOR_WHITE),
                ('BOX', (0, 0), (-1, -1), 0.7, COLOR_BORDER),
                ('ROUNDEDCORNERS', [8, 8, 8, 8]),  # 圆角卡片
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING', (0, 0), (-1, 0), 14),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 2),
                ('TOPPADDING', (0, 1), (-1, 1), 0),
                ('BOTTOMPADDING', (0, 1), (-1, 1), 14),
                ('LEFTPADDING', (0, 0), (-1, -1), 8),
                ('RIGHTPADDING', (0, 0), (-1, -1), 8),
            ]))
            return t

        dur_row = [_dur_card(video_dur_text, "视频总时长"),
                   _dur_card(audio_dur_text, "音频总时长")]
        dur_table = self.Table([dur_row], colWidths=[big_card_w, big_card_w])
        dur_table.setStyle(self.TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]))
        elements.append(dur_table)
        elements.append(self.Spacer(1, 0.5*self.cm))

        # 格式分布饼图
        elements.append(self.Paragraph("格式分布", self.styles['sub_section']))
        elements.append(self.Spacer(1, 0.3*self.cm))

        pie_colors = [
            COLOR_ACCENT,
            _RL_COLORS.HexColor('#35C7F0'),
            _RL_COLORS.HexColor('#34C7A0'),
            _RL_COLORS.HexColor('#A0C759'),
            _RL_COLORS.HexColor('#FFB340'),
            _RL_COLORS.HexColor('#FF9500'),
        ]

        def make_pie_card(title: str, counter: Counter, total: int):
            items = counter.most_common()
            if not items or total == 0:
                return self.Paragraph("无数据", self.styles['note'])

            pie_size = 2.6*self.cm
            max_slices = 4
            if len(items) > max_slices:
                others_count = sum(c for _, c in items[max_slices-1:])
                display_items = items[:max_slices-1] + [("其他", others_count)]
            else:
                display_items = items

            d = Drawing(pie_size, pie_size)
            pie = Pie()
            pie.x = 0; pie.y = 0
            pie.width = pie_size; pie.height = pie_size
            pie.labels = None
            pie.slices.strokeWidth = 1.2
            pie.slices.strokeColor = COLOR_WHITE
            pie.sideLabels = 0
            pie.simpleLabels = 1
            pie.data = [c for _, c in display_items]
            for i, _ in enumerate(display_items):
                pie.slices[i].fillColor = pie_colors[i % len(pie_colors)]
            d.add(pie)

            # 图例
            legend_rows = []
            for i, (name, count) in enumerate(display_items):
                pct = count / total * 100
                display_name = str(name) if len(str(name)) <= 14 else str(name)[:12] + "…"
                col = pie_colors[i % len(pie_colors)]
                hex_col = '#%02x%02x%02x' % (int(col.red * 255), int(col.green * 255), int(col.blue * 255))
                legend_rows.append(self.Paragraph(
                    f'<font color="{hex_col}">●</font> {display_name} '
                    f'<font color="#86868B">{count}个 {pct:.0f}%</font>',
                    self.styles['pie_label']))
            head = self.Paragraph(title, self.styles['dist_header'])
            legend_inner = self.Table([[r] for r in legend_rows])
            legend_inner.setStyle(self.TableStyle([
                ('LEFTPADDING', (0,0), (-1,-1), 2),
                ('RIGHTPADDING', (0,0), (-1,-1), 2),
                ('TOPPADDING', (0,0), (-1,-1), 2),
                ('BOTTOMPADDING', (0,0), (-1,-1), 2),
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ]))
            content = self.Table([[d, legend_inner]])
            content.setStyle(self.TableStyle([
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                ('ALIGN', (0,0), (0,0), 'CENTER'),
                ('LEFTPADDING', (0,0), (-1,-1), 6),
                ('RIGHTPADDING', (0,0), (-1,-1), 6),
                ('TOPPADDING', (0,0), (-1,-1), 4),
                ('BOTTOMPADDING', (0,0), (-1,-1), 4),
            ]))
            outer = self.Table([[head], [content]])
            outer.setStyle(self.TableStyle([
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
                ('LEFTPADDING', (0,0), (-1,-1), 10),
                ('RIGHTPADDING', (0,0), (-1,-1), 10),
                ('TOPPADDING', (0,0), (-1,0), 10),
                ('BOTTOMPADDING', (0,0), (0,0), 4),
                ('TOPPADDING', (0,1), (-1,1), 4),
                ('BOTTOMPADDING', (0,1), (-1,1), 10),
                ('SPAN', (0,0), (-1,0)),
                ('BACKGROUND', (0,0), (-1,-1), COLOR_WHITE),
                ('BOX', (0,0), (-1,-1), 0.7, COLOR_BORDER),
                ('ROUNDEDCORNERS', [8, 8, 8, 8]),  # 圆角卡片
            ]))
            return outer

        col_w = w / 2 - 0.18*self.cm
        dist_data = [
            [make_pie_card("视频编码", stats['codec_dist'], stats['video_count'] or stats['valid_count']),
             make_pie_card("分辨率", stats['res_dist'], stats['video_count'] or stats['valid_count'])],
            [self.Spacer(1, 0.35*self.cm), self.Spacer(1, 0.35*self.cm)],
            [make_pie_card("帧率", stats['fps_dist'], stats['video_count'] or stats['valid_count']),
             make_pie_card("封装格式", stats['container_dist'], stats['valid_count'])],
        ]
        dist_table = self.Table(dist_data, colWidths=[col_w, col_w])
        dist_table.setStyle(self.TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]))
        elements.append(dist_table)
        elements.append(self.Spacer(1, 0.4*self.cm))

        # 异常/错误提示（浅红卡片）
        if anomalies:
            elements.append(self.Paragraph("一致性异常", self.styles['sub_section']))
            elements.append(self.Spacer(1, 0.2*self.cm))
            anomaly_rows = []
            for m in anomalies:
                reasons_text = "、".join(m.anomaly_reasons)
                anomaly_rows.append(self.Paragraph(
                    f'<font color="{HEX_RED}">●</font> <b>{m.filename}</b> — {reasons_text}',
                    self.styles['body']))
            anomaly_table = self.Table([[r] for r in anomaly_rows], colWidths=[w])
            anomaly_table.setStyle(self.TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), COLOR_BG_ANOMALY),
                ('BOX', (0, 0), (-1, -1), 0.7, COLOR_BORDER),
                ('ROUNDEDCORNERS', [8, 8, 8, 8]),
                ('LEFTPADDING', (0, 0), (-1, -1), 12),
                ('RIGHTPADDING', (0, 0), (-1, -1), 12),
                ('TOPPADDING', (0, 0), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ]))
            elements.append(anomaly_table)
            elements.append(self.Spacer(1, 0.4*self.cm))

        if stats['error_count'] > 0:
            err_row = self.Paragraph(
                f'<font color="{HEX_RED_DARK}">⚠</font> 读取失败文件：{stats["error_count"]} 个',
                self.styles['body'])
            err_table = self.Table([[err_row]], colWidths=[w])
            err_table.setStyle(self.TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), COLOR_BG_ANOMALY),
                ('BOX', (0, 0), (-1, -1), 0.7, COLOR_BORDER),
                ('ROUNDEDCORNERS', [8, 8, 8, 8]),
                ('LEFTPADDING', (0, 0), (-1, -1), 12),
                ('RIGHTPADDING', (0, 0), (-1, -1), 12),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ]))
            elements.append(err_table)

        return elements

    def _build_folder_tree(self, by_root: Dict[str, List[VideoMetadata]]) -> list:
        """构建文件夹结构树，灰色字体，正确体现嵌套层级，Proxy文件夹标记[Proxy文件夹]"""
        elements = []
        # 文件夹结构字号加大 2 号（note 9pt → 11pt）
        from reportlab.lib.styles import ParagraphStyle
        tree_style = ParagraphStyle('tree', parent=self.styles['note'],
                                    fontSize=NOTE_SIZE + 2,
                                    leading=(NOTE_SIZE + 2) * 1.65)

        for root_folder, files in by_root.items():
            root_name = os.path.basename(root_folder.rstrip('/\\')) or root_folder

            # 收集所有目录（包括根目录）的文件，用于判断哪些文件夹是Proxy文件夹
            all_dir_files = {}
            for m in files:
                grp = m.folder_group
                if grp not in all_dir_files:
                    all_dir_files[grp] = []
                all_dir_files[grp].append(m)

            # 判断一个文件夹是否是Proxy文件夹：
            # 1. 文件夹里大部分文件都是is_proxy标记的
            # 2. 或者文件夹名称包含"proxy"、"Proxy"、"PROXY"等关键词
            def is_proxy_folder(dir_path, dir_files_list):
                if not dir_files_list:
                    return False

                # 检查文件夹名称是否包含proxy/代理关键词
                dir_name = os.path.basename(dir_path) if dir_path != "(根目录)" else root_name
                if 'proxy' in dir_name.lower() or '代理' in dir_name:
                    return True

                # 统计文件夹里proxy文件的比例
                proxy_count = sum(1 for m in dir_files_list if getattr(m, 'is_proxy', False))
                total_count = len(dir_files_list)

                # 如果超过一半是proxy文件，认为是Proxy文件夹
                if total_count > 0 and proxy_count / total_count >= 0.5:
                    return True
                return False

            # 判断根目录是否是Proxy文件夹
            root_files = all_dir_files.get("(根目录)", [])
            is_root_proxy_folder = is_proxy_folder("(根目录)", root_files)

            # 根文件夹标题
            root_display = f'📁 {root_name}'
            if is_root_proxy_folder:
                root_display += f' <font color="{HEX_BLUE_BADGE}"><b>[Proxy文件夹]</b></font>'
            elements.append(self.Paragraph(root_display, tree_style))

            # 收集所有子目录路径（相对根目录），构建层级树
            dir_set = set()
            # 同时记录每个目录的文件和是否是Proxy文件夹
            dir_info = {}

            for m in files:
                grp = m.folder_group
                if grp != "(根目录)":
                    norm = grp.replace(chr(92), "/")
                    dir_set.add(norm)
                    # 记录这个目录的文件
                    if norm not in dir_info:
                        dir_info[norm] = []
                    dir_info[norm].append(m)

            # 补全磁盘上"完整目录结构"（含空目录、仅临时文件的目录）：
            # 素材拷贝未完成时，目标目录往往是空的——把它显示出来，用户就能凭目录树判断"有没有拷完"
            try:
                for r, dnames, _ in os.walk(root_folder):
                    rel = os.path.relpath(r, root_folder)
                    if rel == '.':
                        continue  # 根目录本身用于标题，不重复作为节点
                    rel = rel.replace(chr(92), "/")
                    dir_set.add(rel)
                    if rel not in dir_info:
                        dir_info[rel] = []
            except OSError:
                pass  # 无法读取时回退到仅素材目录

            if dir_set:
                # 构建树形结构 {dirname: {children...}}
                tree = {}
                for path in dir_set:
                    parts = path.split("/")
                    node = tree
                    for p in parts:
                        if p not in node:
                            node[p] = {}
                        node = node[p]

                # 递归渲染：每层缩进4个空格（一个全角宽度），子级比父级多缩进
                def render_node(node: dict, depth: int, parent_path: str = ""):
                    indent = "&nbsp;&nbsp;&nbsp;&nbsp;" * depth  # 每层4个HTML空格，ReportLab可识别
                    for name in sorted(node.keys()):
                        connector = "└─ "
                        current_full_path = f"{parent_path}{name}" if parent_path else name

                        # 获取当前目录的文件列表
                        current_dir_files = dir_info.get(current_full_path, [])

                        # 检查这个目录是否是Proxy文件夹
                        is_proxy = is_proxy_folder(current_full_path, current_dir_files)

                        display_name = f'{name}'
                        if is_proxy:
                            display_name += f' <font color="{HEX_BLUE_BADGE}"><b>[Proxy文件夹]</b></font>'

                        elements.append(self.Paragraph(
                            f'{indent}{connector}{display_name}', tree_style))
                        render_node(node[name], depth + 1, f"{current_full_path}/")

                render_node(tree, 1)  # 第一层子目录缩进1级，子目录逐级增加

            elements.append(self.Spacer(1, 0.1*self.cm))
        return elements

    def _get_image_pair_sets(self):
        """跨文件夹收集所有图片的基础名：(raw_names, preview_names)。
        摄影师常把 JPG（预览）与 RAW 分开放置（如 JPG/ 与 RAW/），本函数让分散在
        不同文件夹的同名图能互相配对：JPG 找到同名 RAW 则标 [含RAW]，同名 RAW 交给 JPG 展示、不再单独显示。结果缓存。"""
        if not hasattr(self, '_img_pair_cache'):
            raw = set()
            prev = set()
            for m in getattr(self, 'all_metadatas', []) or []:
                if getattr(m, 'is_image', False) and not getattr(m, 'error', False):
                    base = os.path.splitext(os.path.basename(m.filename))[0].lower()
                    if getattr(m, 'is_raw', False):
                        raw.add(base)
                    else:
                        prev.add(base)
            self._img_pair_cache = (raw, prev)
        return self._img_pair_cache

    def _process_images_for_subdir(self, images: List[VideoMetadata]) -> List[VideoMetadata]:
        """处理子文件夹内图片：按基础文件名去重，优先jpg/heic预览图，同名RAW只标记[含RAW]，不重复展示。
        支持 JPG 与 RAW 分属不同文件夹（如 JPG/ 与 RAW/）时的全局配对。"""
        if not images:
            return []
        raw_names, preview_names = self._get_image_pair_sets()
        # 按基础文件名（不含后缀）分组
        groups: Dict[str, List[VideoMetadata]] = {}
        for img in images:
            if img.error:
                continue
            name_no_ext = os.path.splitext(img.filename)[0].lower()
            if name_no_ext not in groups:
                groups[name_no_ext] = []
            groups[name_no_ext].append(img)

        result = []
        for name_no_ext, imgs in groups.items():
            # 优先选择可预览格式（jpg/jpeg/heic/heif/png/webp/bmp）
            preview_imgs = [i for i in imgs if not i.is_raw]
            raw_imgs = [i for i in imgs if i.is_raw]
            if preview_imgs:
                # 选第一个可预览图
                selected = preview_imgs[0]
                # 本组有同名RAW，或全项目其它文件夹存在同名RAW → 标 [含RAW]
                if raw_imgs or name_no_ext in raw_names:
                    selected.has_raw = True
                result.append(selected)
            elif raw_imgs:
                # 只有RAW：若全项目存在同名可预览图，则该RAW由预览图展示，此RAW隐藏；否则展示RAW占位
                if name_no_ext not in preview_names:
                    result.append(raw_imgs[0])
        result.sort(key=lambda x: x.filename.lower())
        return result

    def _record_group(self, root, sub, items):
        videos = sum(not (m.is_audio_only or m.is_image) for m in items)
        self._detail_groups.append(((root, sub), videos, sum(m.is_audio_only for m in items),
                                    sum(m.is_image for m in items)))

    def _build_details(self, metadatas: List[VideoMetadata], stats: dict):
        """构建文件明细页（紧凑版），按子文件夹分组展示，视频后接图片，纯图片文件夹单独展示"""
        elements = []
        elements.append(self.Paragraph("文件夹结构", self.styles['section']))
        elements.append(self.Spacer(1, 0.15*self.cm))

        # 文件夹结构使用完整文件列表（包含所有文件）
        all_by_root: Dict[str, List[VideoMetadata]] = {}
        for m in self.all_metadatas:
            root = m.root_folder
            if root not in all_by_root:
                all_by_root[root] = []
            all_by_root[root].append(m)

        # 展示文件夹结构树（使用完整文件列表）
        elements.extend(self._build_folder_tree(all_by_root))
        elements.append(self.Spacer(1, 0.2*self.cm))

        # V69：文件夹结构之后不再做"剩余空间够就接着排"的折中——
        # 第一个素材文件夹一律从新页开始（由下方各子文件夹循环的 PageBreak 保证）。

        avail_w = self.A4[0] - 3.0*self.cm  # 页面可用宽度

        # 文件卡片使用过滤后的文件列表（只包含需要展示的非proxy文件）
        by_root: Dict[str, List[VideoMetadata]] = {}
        for m in metadatas:
            root = m.root_folder
            if root not in by_root:
                by_root[root] = []
            by_root[root].append(m)

        if self.report_mode == "simple":
            # 简洁模式：使用四帧布局
            elements.extend(self._build_details_simple(by_root, avail_w))
            return elements

        # 详细模式参数
        thumb_col_w = 5.0 * self.cm  # 视频缩略图宽度5cm
        info_col_w = avail_w - thumb_col_w - 0.1*self.cm  # 右侧内容区

        # 图片缩略图4cm宽度
        image_thumb_size = 4.0 * self.cm
        image_padding = 0.2 * self.cm
        cols_per_row = max(1, int(avail_w / (image_thumb_size + image_padding)))

        for root_folder, files in by_root.items():
            # 根文件夹标题（灰色字体，和子文件夹一致）
            root_name = os.path.basename(root_folder.rstrip('/\\')) or root_folder
            root_para = self.Paragraph(f'📁 {root_name}', self.styles['note'])

            # 按子文件夹分组，所有文件都按子文件夹归类
            by_subdir: Dict[str, List[VideoMetadata]] = {}
            for m in files:
                grp = m.folder_group
                if grp not in by_subdir:
                    by_subdir[grp] = []
                by_subdir[grp].append(m)

            # 所有子文件夹按名称排序
            sorted_subs = sorted(by_subdir.items())

            def add_subdir_header(items: list, subdir_name: str, depth: int = 1):
                """添加子文件夹标题到列表，带缩进。
                V69 起显示**相对路径**（如 A机/REEL_0007）——每个素材文件夹独立起页后，
                只看叶子名（REEL_0007 / Card1）会分不清是哪个机位的文件夹。"""
                if subdir_name != "(根目录)":
                    items.append(self.Spacer(1, 0.08*self.cm))
                    indent = "&nbsp;&nbsp;&nbsp;&nbsp;" * depth
                    # 处理多层路径（路径含/表示嵌套）
                    parts = subdir_name.replace(chr(92), "/").split("/")
                    display_name = "/".join(parts)
                    items.append(self.Paragraph(
                        f'{indent}└ {display_name}', self.styles['note']))
                    items.append(self.Spacer(1, 0.05*self.cm))

            def add_subdir_content(items: list, dir_files: list, is_first: bool = False):
                """添加子文件夹内容（媒体+图片）到列表"""
                # 分离媒体和图片
                media_files = sorted([m for m in dir_files if not m.is_image], key=lambda x: x.filename.lower())
                image_files = sorted([m for m in dir_files if m.is_image], key=lambda x: x.filename.lower())

                # 先展示媒体文件（V71：音频不再逐条出卡片，改用紧凑明细表）
                video_files = [m for m in media_files if not m.is_audio_only]
                audio_files = [m for m in media_files if m.is_audio_only]
                for m in video_files:
                    items.append(self._build_file_record(m, thumb_col_w, info_col_w))
                    items.append(self.Spacer(1, 0.1*self.cm))

                if audio_files:
                    items.extend(self._build_audio_table(audio_files, avail_w))

                # 处理图片去重和RAW标记
                processed_images = self._process_images_for_subdir(image_files)
                if processed_images:
                    if media_files:
                        # 同文件夹有媒体，先加一个小间距
                        items.append(self.Spacer(1, 0.15*self.cm))
                    items.append(self.Paragraph(f"📷 图片（{len(processed_images)}张）", self.styles['note']))
                    items.append(self.Spacer(1, 0.08*self.cm))
                    items.extend(self._build_image_grid(processed_images, image_thumb_size, cols_per_row, avail_w))

            # V69：**每个素材文件夹一律独立起页**（含"文件夹结构"之后的第一个）
            root_header_done = False
            for subdir, dir_files in sorted_subs:
                # 先产出正文，正文为空则该素材文件夹不占一页
                # （如 RAW 已被同名 JPG 收编、或全部素材无法抽取——否则会出现"只有标题"的半空页）
                body = []
                add_subdir_content(body, dir_files)
                if not body:
                    continue
                sub_items = []
                if not root_header_done:
                    # 根文件夹标题只出现在该根的第一页
                    sub_items.append(root_para)
                    sub_items.append(self.Spacer(1, 0.05*self.cm))
                    root_header_done = True
                add_subdir_header(sub_items, subdir)
                sub_items.extend(body)
                self._record_group(root_folder, subdir, dir_files)
                elements.append(self.PageBreak())
                # 子文件夹标题和第一条内容不被拆分
                elements.append(self.KeepTogether(sub_items))
            if not root_header_done:
                # 该根下没有任何可展示的子文件夹，只放根标题
                elements.append(root_para)

            elements.append(self.Spacer(1, 0.15*self.cm))

        return elements

    def _build_image_grid(self, images: List[VideoMetadata], thumb_size: float, cols: int, avail_w: float) -> list:
        """构建图片平铺网格，指定宽度缩略图"""
        elements = []
        if not images:
            return elements

        # 计算单元格宽度
        cell_w = avail_w / cols
        img_rows = []
        current_row = []

        for img_meta in images:
            if img_meta.thumbnail_path and os.path.exists(img_meta.thumbnail_path) and not img_meta.error:
                # 读取图片尺寸，按比例缩放
                if img_meta.thumb_width > 0 and img_meta.thumb_height > 0:
                    ratio = img_meta.thumb_height / img_meta.thumb_width
                else:
                    ratio = 3/4  # 默认比例
                display_w = thumb_size
                display_h = display_w * ratio
                max_h = thumb_size
                if display_h > max_h:
                    display_h = max_h
                    display_w = display_h / ratio
                try:
                    img_obj = self.Image(img_meta.thumbnail_path, width=display_w, height=display_h)
                except Exception:
                    img_obj = self.Paragraph("无法预览", self.styles['note_center'])
            else:
                img_obj = self.Paragraph("无法预览", self.styles['note_center'])

            # 文件名标签，同名RAW添加蓝色[含RAW]标记
            base_name = os.path.splitext(img_meta.filename)[0]
            label_text = base_name
            if getattr(img_meta, 'has_raw', False):
                label_text += f' <font color="{HEX_BLUE_BADGE}"><b>[含RAW]</b></font>'
            if len(base_name) > 16:
                label_text = base_name[:14] + "…"
                if getattr(img_meta, 'has_raw', False):
                    label_text += f' <font color="{HEX_BLUE_BADGE}"><b>[含RAW]</b></font>'
            label = self.Paragraph(label_text, self.styles['note_center'])

            cell_content = [[img_obj], [label]]
            cell_table = self.Table(cell_content, colWidths=[cell_w - 4])
            cell_table.setStyle(self.TableStyle([
                ('ALIGN', (0,0), (-1,-1), 'CENTER'),
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
                ('TOPPADDING', (0,0), (-1,-1), 2),
                ('BOTTOMPADDING', (0,0), (-1,-1), 2),
            ]))
            current_row.append(cell_table)

            if len(current_row) == cols:
                img_rows.append(current_row)
                current_row = []

        if current_row:
            # 补全最后一行
            while len(current_row) < cols:
                current_row.append("")
            img_rows.append(current_row)

        # 构建表格
        for row in img_rows:
            row_table = self.Table([row], colWidths=[cell_w]*cols)
            row_table.setStyle(self.TableStyle([
                ('VALIGN', (0,0), (-1,-1), 'TOP'),
                ('ALIGN', (0,0), (-1,-1), 'CENTER'),
                ('TOPPADDING', (0,0), (-1,-1), 3),
                ('BOTTOMPADDING', (0,0), (-1,-1), 3),
            ]))
            elements.append(row_table)

        return elements

    @staticmethod
    def _pad_thumbs_to3(paths, fallback: str = None) -> list:
        """把缩略图路径补足 3 张（V70）。

        抽帧失败时可能只有 1~2 张；旧逻辑会整组退化成「同一张重复 3 次」，
        在报告里表现为"前中后帧都是一张图"。这里改为**用现有的几张铺满 3 格**：
        2 张 → [首, 中, 中]；1 张 → 重复该张。
        """
        seq = [p for p in (paths or []) if p]
        if not seq and fallback:
            seq = [fallback]
        if not seq:
            return [None, None, None]
        while len(seq) < 3:
            seq.append(seq[-1])
        return seq[:3]

    def _build_audio_table(self, audios: List[VideoMetadata], avail_w: float) -> list:
        """音频区紧凑明细表（V71，方案 A）。

        音频没有画面，原来每条占一张卡片（3 个「♪ 音频」占位 + 4 行参数），一页只有 8 条；
        现改为五列表格：文件名 / 时长 / 大小 / 编码 / 声道，一页约 42 条（235 个音频 30 页 → 6 页）。
        表头每页重复（repeatRows=1），斑马纹便于横向追行，数字列右对齐便于竖着扫。
        """
        from reportlab.lib import colors as _colors
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.enums import TA_RIGHT, TA_CENTER
        from reportlab.platypus import CondPageBreak

        elements = []
        if not audios:
            return elements

        cell = ParagraphStyle('audio_cell', fontName=self.font_reg, fontSize=8.3,
                              leading=10.5, textColor=COLOR_BODY)
        cell_r = ParagraphStyle('audio_cell_r', parent=cell, alignment=TA_RIGHT)
        cell_c = ParagraphStyle('audio_cell_c', parent=cell, alignment=TA_CENTER)
        head = ParagraphStyle('audio_head', fontName=self.font_bold, fontSize=7.6,
                              leading=9.4, textColor=COLOR_NOTE)
        head_r = ParagraphStyle('audio_head_r', parent=head, alignment=TA_RIGHT)
        head_c = ParagraphStyle('audio_head_c', parent=head, alignment=TA_CENTER)

        # 列宽比例：文件名 34% / 时长 13.5% / 大小 15.5% / 编码 22.5% / 声道 14.5%
        widths = [avail_w * r for r in (0.34, 0.135, 0.155, 0.225, 0.145)]

        rows = [[self.Paragraph('文件名', head), self.Paragraph('时长', head_r),
                 self.Paragraph('大小', head_r), self.Paragraph('编码', head),
                 self.Paragraph('声道', head_c)]]
        for m in sorted(audios, key=lambda x: x.filename.lower()):
            rows.append([
                self.Paragraph(m.filename, cell),
                self.Paragraph(format_duration_audio(m.duration), cell_r),
                self.Paragraph(format_file_size(m.file_size), cell_r),
                self.Paragraph(format_audio_codec(m), cell),
                self.Paragraph(m.channel_config or '—', cell_c),
            ])

        table = self.Table(rows, colWidths=widths, repeatRows=1)
        table.setStyle(self.TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 5),
            ('RIGHTPADDING', (0, 0), (-1, -1), 5),
            ('TOPPADDING', (0, 0), (-1, -1), 2.6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2.6),
            ('LINEBELOW', (0, 0), (-1, 0), 0.7, COLOR_BORDER),
            ('LINEBELOW', (0, -1), (-1, -1), 0.7, COLOR_BORDER),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [COLOR_WHITE, _colors.HexColor('#F7F7F9')]),
        ]))

        elements.append(CondPageBreak(2.6 * self.cm))   # 别让标题落单在页底
        elements.append(self.Paragraph(f"♪ 音频（{len(audios)} 个）", self.styles['note']))
        elements.append(self.Spacer(1, 0.12 * self.cm))
        elements.append(table)
        elements.append(self.Spacer(1, 0.15 * self.cm))
        return elements

    def _build_details_simple(self, by_root: Dict[str, List[VideoMetadata]], avail_w: float):
        """简洁模式视频布局：3帧缩略图+右侧参数布局，每个素材文件夹一律独立起页（V69）"""
        from reportlab.lib.styles import ParagraphStyle
        elements = []

        # 缩略图尺寸4cm，4个均匀分布
        thumb_size = 4.0 * self.cm
        thumb_padding = (avail_w - thumb_size * 4) / 5  # 间距

        # 图片缩略图4cm宽度
        image_thumb_size = 4.0 * self.cm
        image_padding = 0.2 * self.cm
        cols_per_row = max(1, int(avail_w / (image_thumb_size + image_padding)))

        # 3张缩略图+右侧参数的布局，计算尺寸
        thumb_count = 3
        col_w = avail_w / (thumb_count + 1)  # 3张缩略图 + 1列参数 = 4列
        actual_thumb_size = col_w - 0.15*self.cm

        def make_thumb_cell(thumb_path: str, img_source):
            """生成单个缩略图单元格"""
            if not thumb_path or not os.path.exists(thumb_path):
                return self.Paragraph("无法预览", self.styles['note_center'])
            try:
                if img_source.thumb_width > 0 and img_source.thumb_height > 0:
                    ratio = img_source.thumb_height / img_source.thumb_width
                else:
                    ratio = getattr(img_source, 'display_ratio', 9/16)
                dw = actual_thumb_size
                dh = dw * ratio
                max_h = actual_thumb_size * 0.62  # 卡片高度再缩减5%（原0.66）
                if dh > max_h:
                    dh = max_h
                    dw = dh / ratio
                return self.Image(thumb_path, width=dw, height=dh)
            except Exception:
                return self.Paragraph("无法预览", self.styles['note_center'])

        def make_media_block(meta: VideoMetadata):
            """生成3张缩略图+右侧参数的内容块"""
            proxy_meta = getattr(meta, 'proxy_meta', None)
            has_proxy = getattr(meta, 'has_proxy', False) and proxy_meta is not None and not meta.is_audio_only

            if meta.is_audio_only:
                ph = self.Paragraph("♪ 音频", self.styles['note_center'])
                audio_row = [ph, ph, ph]
                # 音频参数
                param_rows = [
                    [self.Paragraph(f"大小: {format_file_size(meta.file_size)}", self.styles['body'])],
                    [self.Paragraph(f"时长: {format_duration_audio(meta.duration)}", self.styles['body'])],
                    [self.Paragraph(f"编码: {meta.audio_codec[:18].upper()}", self.styles['body'])],
                    [self.Paragraph(f"声道: {meta.channel_config}", self.styles['body'])],
                ]
            else:
                # 缩略图路径：原视频3帧，代理用3张代理图
                # V70：不足 3 张时**用现有的几张铺满**，不再整组退化成"同一张重复 3 次"——
                # 旧写法 len>=3 不成立就 [thumbnail_path]*3，DV 素材只抽到 2 张时会显示三格同图。
                if has_proxy:
                    src_thumbs = getattr(proxy_meta, 'multi_thumbs', None)
                    thumb_paths = self._pad_thumbs_to3(src_thumbs, proxy_meta.thumbnail_path)
                    img_source = proxy_meta
                else:
                    src_thumbs = getattr(meta, 'multi_thumbs', None)
                    thumb_paths = self._pad_thumbs_to3(src_thumbs, meta.thumbnail_path)
                    img_source = meta

                audio_row = [
                    make_thumb_cell(thumb_paths[0], img_source),
                    make_thumb_cell(thumb_paths[1], img_source),
                    make_thumb_cell(thumb_paths[2], img_source),
                ]
                # 参数：竖排，右侧（行距 1.5 倍）；异常字段标红。
                # V67：默认 4 行（分辨率/大小/帧率/时长）；**编码异常时补一行**——
                # 否则"编码差异"在缩略图模式里完全看不出来（只有 [特殊] 徽章、没有红字，
                # 表现为"多个特殊参数只标红一个"）。竖屏本身也是特殊 → 分辨率标红。
                small_body = ParagraphStyle('small_body', parent=self.styles['body'],
                                           fontSize=8.5, leading=8.5*1.5)  # 行距放大到正常值 1.5 倍
                red_small_body = ParagraphStyle('red_small_body', parent=small_body,
                                                textColor=COLOR_RED)
                af = getattr(meta, 'anomaly_fields', set())
                res_special = ('resolution' in af) or getattr(meta, 'is_portrait', False)
                # 缩略图模式时长不显示帧数，用简化格式
                dur_text = format_duration(meta.duration) if meta.duration > 0 else "—"
                param_rows = [
                    [self.Paragraph(f"分辨率: {meta.resolution}",
                                    red_small_body if res_special else small_body)],
                    [self.Paragraph(f"大小: {format_file_size(meta.file_size)}", small_body)],
                    [self.Paragraph(f"帧率: {meta.frame_rate_str}",
                                    red_small_body if 'framerate' in af else small_body)],
                ]
                if 'codec' in af:
                    param_rows.append(
                        [self.Paragraph(f"编码: {meta.codec_display}", red_small_body)])
                param_rows.append([self.Paragraph(f"时长: {dur_text}", small_body)])

            param_table = self.Table(param_rows, colWidths=[col_w])
            param_table.setStyle(self.TableStyle([
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                ('ALIGN', (0,0), (-1,-1), 'LEFT'),
                ('TOPPADDING', (0,0), (-1,-1), 0),
                ('BOTTOMPADDING', (0,0), (-1,-1), 0),
                ('LEFTPADDING', (0,0), (-1,-1), 4),
                ('RIGHTPADDING', (0,0), (-1,-1), 2),
            ]))

            # 3张图 + 参数 = 1行4列
            media_row = audio_row + [param_table]
            media_table = self.Table([media_row], colWidths=[col_w]*4)
            media_table.setStyle(self.TableStyle([
                ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
                ('ALIGN', (0,0), (-1,-1), 'CENTER'),
                ('TOPPADDING', (0,0), (-1,-1), 1),
                ('BOTTOMPADDING', (0,0), (-1,-1), 1),
            ]))
            return media_table

        def make_simple_card(meta: VideoMetadata):
            """简洁模式卡片：文件名 + 3缩略图+右侧参数（高度缩小约10%）"""
            badges = ""
            if meta.is_anomaly or meta.is_portrait:
                badges += f' <font color="{HEX_RED_DARK}"><b>[特殊]</b></font>'
            if getattr(meta, 'has_proxy', False):
                # V57：代理徽章字号比文件名小（见 proxy_badge_html），参数不一致时附具体差异项
                badges += proxy_badge_html(meta, self.styles['filename'].fontSize)
            name_text = f"<b>{meta.filename}</b>{badges}"
            name_para = self.Paragraph(name_text, self.styles['filename'])

            media_block = make_media_block(meta)
            card = self.Table([[name_para], [media_block]], colWidths=[avail_w])
            bg = COLOR_BG_ANOMALY if meta.is_anomaly else COLOR_WHITE
            card.setStyle(self.TableStyle([
                ('BACKGROUND', (0,0), (-1,-1), bg),
                ('BOX', (0,0), (-1,-1), 0.4, COLOR_BORDER),
                ('TOPPADDING', (0,0), (0,0), 2),
                ('BOTTOMPADDING', (0,0), (0,0), 4),  # 卡片高度再缩减5%（原5）
                ('TOPPADDING', (0,1), (0,1), 0),
                ('BOTTOMPADDING', (0,1), (0,1), 2),
                ('LEFTPADDING', (0,0), (-1,-1), 4),
                ('RIGHTPADDING', (0,0), (-1,-1), 4),
            ]))
            card._dz_video_group = (meta.root_folder, meta.folder_group)
            return self.KeepTogether(card)

        # 按子文件夹遍历（V69 分页策略）：**每个素材文件夹一律独立起页**，
        # 包括「文件夹结构」之后的第一个素材文件夹。
        # V60 的"小文件夹连续排版 + CondPageBreak"折中已移除（素材文件夹会在同一页中间接连出现、边界不清）。
        for root_folder, files in by_root.items():
            root_name = os.path.basename(root_folder.rstrip('/\\')) or root_folder

            by_subdir: Dict[str, List[VideoMetadata]] = {}
            for m in files:
                grp = m.folder_group
                if grp not in by_subdir:
                    by_subdir[grp] = []
                by_subdir[grp].append(m)

            sorted_subs = sorted(by_subdir.items())

            root_header_done = False
            for subdir, dir_files in sorted_subs:
                dir_files.sort(key=lambda x: x.filename.lower())
                # 分离媒体和图片
                media_files = [m for m in dir_files if not m.is_image and not m.error]
                image_files = self._process_images_for_subdir([m for m in dir_files if m.is_image])
                if not media_files and not image_files:
                    continue  # 该素材文件夹没有可展示内容 → 不单独占一页（避免只有标题的半空页）

                self._record_group(root_folder, subdir, media_files + image_files)
                elements.append(self.PageBreak())  # V69：每个素材文件夹独立起页

                # 直接追加到 elements，不再用 KeepTogether 包"整个子文件夹块"——
                # V60 实测：外层 KeepTogether 套内层 KeepTogether（卡片）会让 reportlab
                # 每个块强制独占一页（wrap 返回 0xffffff 强制 split），这正是"一页一张卡"的真凶。
                # 现在只保留卡片自身的单层 KeepTogether（保证卡片不被拦腰截断），块级不再包。
                # 根文件夹标题只在第一个子文件夹块出现，避免单独一页
                if not root_header_done:
                    elements.append(self.Paragraph(f'📁 {root_name}', self.styles['note']))
                    elements.append(self.Spacer(1, 0.05*self.cm))
                    root_header_done = True

                if subdir != "(根目录)":
                    elements.append(self.Spacer(1, 0.08*self.cm))
                    indent = "&nbsp;&nbsp;&nbsp;&nbsp;"
                    # V69：显示相对路径（A机/REEL_0007、B机/Card1），独立起页后仍能分辨是哪个机位
                    display_name = "/".join(subdir.replace(chr(92), "/").split("/"))
                    elements.append(self.Paragraph(f'{indent}└ {display_name}', self.styles['note']))
                    elements.append(self.Spacer(1, 0.05*self.cm))

                # 媒体文件
                # V71：音频不再走卡片（3 个「♪ 音频」占位纯属浪费），改用紧凑明细表
                video_files = [m for m in media_files if not m.is_audio_only]
                audio_files = [m for m in media_files if m.is_audio_only]
                for m in video_files:
                    elements.append(make_simple_card(m))
                    elements.append(self.Spacer(1, 0.10*self.cm))

                # 音频明细表（每个素材文件夹内的音频集中一张表）
                if audio_files:
                    elements.extend(self._build_audio_table(audio_files, avail_w))

                # 图片（沿用详细模式逻辑）
                if image_files:
                    if media_files:
                        elements.append(self.Spacer(1, 0.12*self.cm))
                    elements.append(self.Paragraph(f"📷 图片（{len(image_files)}张）", self.styles['note']))
                    elements.append(self.Spacer(1, 0.08*self.cm))
                    elements.extend(self._build_image_grid(image_files, image_thumb_size, cols_per_row, avail_w))

                elements.append(self.Spacer(1, 0.15*self.cm))

        return elements

    def _val_para(self, text: str, is_anomaly_field: bool = False):
        """创建参数值段落，异常字段用红色"""
        style = self.styles['param_value_red'] if is_anomaly_field else self.styles['param_value']
        return self.Paragraph(str(text), style)

    def _build_file_record(self, meta: VideoMetadata, thumb_w: float, info_w: float):
        """构建单个文件的记录卡片（紧凑版，目标:每页≥7条）"""
        af = getattr(meta, 'anomaly_fields', set())

        # 左侧缩略图
        compact_thumb_w = 5.0 * self.cm
        actual_thumb_col = compact_thumb_w + 0.15 * self.cm
        proxy_meta = getattr(meta, 'proxy_meta', None)
        has_proxy = getattr(meta, 'has_proxy', False) and proxy_meta is not None and not meta.is_audio_only

        if meta.error:
            # 错误文件
            full_table = self.Table([[
                self.Paragraph("无法预览", self.styles['note_center']),
                self.Paragraph(
                    f'<b>{meta.filename}</b> <font color="{HEX_RED_DARK}">读取失败：{meta.error_msg}</font>',
                    self.styles['body'])
            ]], colWidths=[actual_thumb_col, info_w])
            full_table.setStyle(self.TableStyle([
                ('BACKGROUND', (0, 0), (-1, -1), COLOR_BG_ANOMALY),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('BOX', (0, 0), (-1, -1), 0.4, COLOR_BORDER),
                ('TOPPADDING', (0, 0), (-1, -1), 2),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
                ('LEFTPADDING', (0, 0), (0, 0), 3),
                ('LEFTPADDING', (1, 0), (1, 0), 12),
                ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                ('LINEAFTER', (0, 0), (0, 0), 0.3, COLOR_BORDER),
            ]))
            full_table._dz_video_group = (meta.root_folder, meta.folder_group)
            return self.KeepTogether(full_table)

        # 优先使用代理文件的缩略图
        thumb_source = proxy_meta if has_proxy else meta
        if thumb_source.thumbnail_path and os.path.exists(thumb_source.thumbnail_path):
            if thumb_source.thumb_width > 0 and thumb_source.thumb_height > 0:
                ratio = thumb_source.thumb_height / thumb_source.thumb_width
            else:
                ratio = getattr(thumb_source, 'display_ratio', 9/16)
            display_w = compact_thumb_w
            display_h = display_w * ratio
            max_h = 4.0 * self.cm  # 缩略图宽度5.0cm，最大高约0.8倍
            if display_h > max_h:
                display_h = max_h
                display_w = display_h / ratio
            try:
                thumb_img = self.Image(thumb_source.thumbnail_path, width=display_w, height=display_h)
            except Exception:
                thumb_img = self.Paragraph("无法预览", self.styles['note_center'])
        else:
            thumb_img = self.Paragraph("无法预览", self.styles['note_center'])

        # 文件名 + 徽章
        badges = ""
        if meta.is_anomaly or meta.is_portrait:
            badges += f' <font color="{HEX_RED_DARK}"><b>[特殊]</b></font>'
        if meta.need_verify:
            badges += f' <font color="{HEX_BLUE_BADGE}"><b>[待确认]</b></font>'

        # 参数区使用更紧凑的行间距（卡片整体压缩）
        from reportlab.lib.styles import ParagraphStyle
        compact_label = ParagraphStyle('cl', parent=self.styles['param_label'],
                                        fontSize=9, leading=11)
        compact_value = ParagraphStyle('cv', parent=self.styles['param_value'],
                                        fontSize=9.5, leading=12)
        # 文件名字号缩小 2pt（V2 调整）；代理徽章再小一档（V57，见 proxy_badge_html）
        compact_filename = ParagraphStyle('cfn', parent=self.styles['filename'],
                                          fontSize=FILENAME_SIZE - 2,
                                          leading=(FILENAME_SIZE - 2) * 1.12)
        compact_value_red = ParagraphStyle('cvr', parent=self.styles['param_value_red'],
                                            fontSize=9.5, leading=12)

        # V57：代理徽章字号比文件名小，参数不一致时附具体差异项
        if getattr(meta, 'has_proxy', False):
            badges += proxy_badge_html(meta, compact_filename.fontSize)

        L = compact_label
        name_row = self.Paragraph(f"<b>{meta.filename}</b>{badges}", compact_filename)

        # 参数标签宽度（紧凑）
        col_w = info_w / 2
        lbl_w = col_w * 0.25
        val_w = col_w * 0.75 - 2

        def make_value_para(text, anomaly_key=None, force_red=False):
            """创建参数值段落，支持蓝字追加代理信息。
            force_red：不依赖 anomaly_fields 强制标红（用于竖屏这类"本身就是特殊"的参数）。"""
            is_red = force_red or (anomaly_key in af if anomaly_key else False)
            style = compact_value_red if is_red else compact_value
            return self.Paragraph(str(text), style)

        # 构建带代理信息的参数值
        if meta.is_audio_only:
            size_text = format_file_size(meta.file_size)
            param_rows = [
                [self.Paragraph("创建", L), make_value_para(format_timestamp(meta.created_time)),
                 self.Paragraph("大小", L), make_value_para(size_text)],
                [self.Paragraph("时长", L), make_value_para(format_duration_audio(meta.duration)),
                 self.Paragraph("容器", L), make_value_para(meta.container)],
                [self.Paragraph("音频编码", L), make_value_para(meta.audio_codec.upper() if meta.audio_tracks > 0 else "—"),
                 self.Paragraph("采样率", L), make_value_para(format_sample_rate(meta.sample_rate) if meta.sample_rate else "—")],
                [self.Paragraph("声道", L), make_value_para(meta.channel_config if meta.audio_tracks > 0 else "—"),
                 self.Paragraph("位深", L), make_value_para(meta.bit_depth or "—")],
                [self.Paragraph("音轨数", L), make_value_para(f"{meta.audio_tracks}条"),
                 self.Paragraph("类型", L), make_value_para("纯音频")],
            ]
        else:
            # 大小：追加代理大小（蓝字括号）
            size_text = format_file_size(meta.file_size)
            res_text = meta.resolution
            if has_proxy:
                size_text += f' <font color="{HEX_BLUE_BADGE}">({format_file_size(proxy_meta.file_size)})</font>'
                res_text += f' <font color="{HEX_BLUE_BADGE}">({proxy_meta.resolution})</font>'

            param_rows = [
                [self.Paragraph("创建", L), make_value_para(format_timestamp(meta.created_time)),
                 self.Paragraph("分辨率", L), make_value_para(
                     res_text, 'resolution', force_red=getattr(meta, 'is_portrait', False))],
                [self.Paragraph("大小", L), make_value_para(size_text),
                 self.Paragraph("帧率", L), make_value_para(meta.frame_rate_str, 'framerate')],
                [self.Paragraph("时长", L), make_value_para(format_duration_detail(meta.duration, meta.frame_rate_val)),
                 self.Paragraph("色度", L), make_value_para(meta.chroma_subsampling)],
                [self.Paragraph("容器", L), make_value_para(meta.container),
                 self.Paragraph("音轨", L), make_value_para(f"{meta.audio_tracks}条")],
                [self.Paragraph("编码", L), make_value_para(meta.codec_display, 'codec'),
                 self.Paragraph("声道", L), make_value_para(meta.channel_config if meta.audio_tracks > 0 else "—")],
            ]

        param_table = self.Table(param_rows, colWidths=[lbl_w, val_w, lbl_w, val_w])
        param_table.setStyle(self.TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 1),
            ('TOPPADDING', (0, 0), (-1, -1), 0.25),  # 行间距再缩减50%
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0.25),
        ]))

        info_content = [[name_row], [param_table]]
        info_table = self.Table(info_content, colWidths=[info_w - 4])
        info_table.setStyle(self.TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (0, 0), 0),
            ('BOTTOMPADDING', (0, 0), (0, 0), 3),  # 文件名与参数表间距
            ('TOPPADDING', (0, 1), (0, 1), 0),
            ('BOTTOMPADDING', (0, 1), (0, 1), 0),
        ]))

        # 外框
        bg_color = COLOR_BG_ANOMALY if meta.is_anomaly else COLOR_WHITE
        full_table = self.Table([[thumb_img, info_table]], colWidths=[actual_thumb_col, info_w])
        full_table.setStyle(self.TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), bg_color),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ALIGN', (0, 0), (0, 0), 'CENTER'),
            ('BOX', (0, 0), (-1, -1), 0.4, COLOR_BORDER),
            ('TOPPADDING', (0, 0), (-1, -1), 1.5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
            ('LEFTPADDING', (0, 0), (0, 0), 2),
            ('LEFTPADDING', (1, 0), (1, 0), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('LINEAFTER', (0, 0), (0, 0), 0.3, COLOR_BORDER),
        ]))

        full_table._dz_video_group = (meta.root_folder, meta.folder_group)
        return self.KeepTogether(full_table)


# ============================================================
# Section 08: 主处理器（工作线程逻辑）
# ============================================================

class ReportProcessor:
    """报告处理流程：扫描 -> 提取元数据 -> 生成缩略图 -> 分析 -> 生成 PDF"""

    def __init__(self, progress_queue: queue.Queue, cancel_flag: threading.Event):
        self.progress_queue = progress_queue
        self.cancel_flag = cancel_flag
        self.temp_dir = None
        self.extractor = None
        self.thumb_gen = None
        self.consistency = ConsistencyAnalyzer()
        self.verifier = DualEngineVerifier()

    def _progress(self, cur: int, total: int, msg: str):
        self.progress_queue.put(('progress', cur, total, msg))

    def _progress_pct(self, pct: int):
        """只发送百分比进度（0-100）；ETA 由各阶段用移动平均单独发送"""
        self.progress_queue.put(('progress_pct', pct))

    def _done(self, pdf_path: str):
        self.progress_queue.put(('done', pdf_path))

    def _error(self, msg: str):
        self.progress_queue.put(('error', msg))

    def _diagnose(self, label, lines):
        # 诊断不能阻断报告。只接收上面由计数和预设短语生成的行。
        try:
            for line in lines:
                self._log(Diagnostic(f'【{label}】{line}'))
        except Exception:
            self._log(Diagnostic(f'【{label}】部分统计不可用'))

    def _log(self, msg: str):
        self.progress_queue.put(('log', msg))

    @staticmethod
    def cleanup_stale_temp():
        """清理上次异常退出（强制退出/被杀进程）遗留的 dit_report_* 临时目录。
        正常退出的临时目录已由 process() 的 finally/atexit 删除；这里只兜底清掉
        超过 1 小时的残留，保证软件"绿色版"无任何运行残留。"""
        try:
            temp_root = tempfile.gettempdir()
            now = time.time()
            for name in os.listdir(temp_root):
                if name.startswith('dit_report_'):
                    p = os.path.join(temp_root, name)
                    try:
                        # 只删超过 1 小时的（避免删到同时运行的另一个实例的活动目录）
                        if os.path.isdir(p) and now - os.path.getmtime(p) > 3600:
                            shutil.rmtree(p, ignore_errors=True)
                    except OSError:
                        pass
        except Exception:
            pass

    def process(self, folders: List[str], output_path: str,
                project_name: str, enable_consistency: bool, enable_dual: bool,
                report_mode: str = "detailed"):
        """执行完整处理流程"""
        stage = '初始化'
        t_proc0 = time.time()
        try:
            # 兜底清理上次异常退出可能遗留的临时目录
            self.cleanup_stale_temp()
            # 创建临时目录（缩略图等运行时文件，结束自动删除）
            self.temp_dir = tempfile.mkdtemp(prefix='dit_report_')
            atexit.register(shutil.rmtree, self.temp_dir, ignore_errors=True)
            self.report_mode = report_mode

            self.extractor = MetadataExtractor()
            MetadataExtractor.mediainfo_errors.clear()  # 清空上一轮的兜底诊断
            self.thumb_gen = ThumbnailGenerator(self.temp_dir, report_mode=report_mode)

            # 步骤1: 扫描文件 (0-5%)
            self._progress_pct(2)
            stage = '扫描'
            scan_start = time.perf_counter()
            video_files = self._scan_folders(folders)
            scan_elapsed = time.perf_counter() - scan_start
            self._diagnose('扫描', [
                f'{scan_elapsed:.2f}s，遍历 {self._scan_dirs} 个目录，无法访问 {self._scan_denied} 个，'
                f'匹配 {len(video_files)} 个文件，重复 {self._scan_duplicates}，其他 {self._scan_skipped}',
                '文件类型：' + _summary_counts(Counter(_file_type(f) for f, _ in video_files))])
            if video_files:
                depths = Counter(len(os.path.relpath(f, root).split(os.sep)) - 1 for f, root in video_files)
                self._diagnose('结构', [
                    f'最深 {max(depths)} 层，最长文件路径 {max(len(f) for f, _ in video_files)} 字符，'
                    f'文件名最长 {max(len(os.path.basename(f)) for f, _ in video_files)} 字符'])
            stage = '元数据'
            if not video_files:
                self._error("未找到任何支持的视频/音频文件")
                return

            total = len(video_files)

            # 步骤2: 提取元数据 (5-40%) —— 多进程并行（ffprobe 子进程吃满多核）
            self._progress_pct(5)
            metadatas = []
            from concurrent.futures import ThreadPoolExecutor, as_completed
            xp_workers = min((os.cpu_count() or 2), 8)
            with ThreadPoolExecutor(max_workers=xp_workers) as xpool:
                futs = {xpool.submit(self.extractor.extract, fpath, root): i
                        for i, (fpath, root) in enumerate(video_files)}
                results = [None] * total
                done_x = 0
                for fut in as_completed(futs):
                    if self.cancel_flag.is_set():
                        for f in futs:
                            f.cancel()
                        self._diagnose('取消', [f'{stage}阶段，已用 {time.time()-t_proc0:.1f}s'])
                        self._error("已取消")
                        return
                    try:
                        meta = fut.result()
                    except Exception:
                        meta = None
                    results[futs[fut]] = meta
                    done_x += 1
                    pct = 5 + int(done_x / total * 35)
                    self._progress_pct(pct)
            metadatas = [m for m in results if m is not None]
            t_meta = time.time()
            self._diagnose('元数据', [f'并发上限 {xp_workers}，未返回 {total-len(metadatas)}，'
                                      f'输入共 {sum(m.file_size for m in metadatas)/1048576:.1f} MiB'])
            self._diagnose('元数据', _media_summary(metadatas))
            self._log(f"⏱ 元数据提取：{t_meta - t_proc0:.1f}s（{len(metadatas)} 个文件）")

            # 元数据兜底诊断：若有文件 MediaInfo 兜底失败，把原因写进 GUI 日志，
            # 避免再次出现"报告里分辨率是未知却查不出原因"（V63）。
            if MetadataExtractor.mediainfo_errors:
                for _e in dict.fromkeys(MetadataExtractor.mediainfo_errors):
                    self._log(f"元数据兜底提示：{_e}")

            # 步骤3: 检测代理文件，标记代理，保留原素材对代理的引用 (40-45%)
            self._progress_pct(40)
            # 保存完整文件列表用于文件夹结构展示
            stage = '代理判断'
            all_metadatas = list(metadatas)
            proxy_start = time.perf_counter()
            metadatas, proxy_stats = self._detect_proxies(metadatas)
            self._log(f"⏱ 代理检测：{time.perf_counter() - proxy_start:.1f}s")
            self._log(f"⏱ 缩略图阶段开始：{len(metadatas)} 个展示条目")

            self._diagnose('代理', [
                f"识别代理 {proxy_stats['proxy_count']}，关联代理的原片 {sum(m.has_proxy for m in metadatas)}，"
                f"代理参数不一致 {sum(m.proxy_param_mismatch for m in metadatas)}，展示条目 {len(metadatas)}"])
            pairs = [(m, m.proxy_meta) for m in metadatas if m.proxy_meta is not None]
            if pairs:
                self._diagnose('代理', [
                    f'跨目录匹配 {sum(os.path.dirname(m.full_path) != os.path.dirname(pm.full_path) for m, pm in pairs)}，'
                    f'不可用代理 {sum(pm.error for m, pm in pairs)}，'
                    f'帧率差异 {sum("帧率" in m.proxy_mismatch_detail for m, _ in pairs)}，'
                    f'声道差异 {sum("声道" in m.proxy_mismatch_detail for m, _ in pairs)}'])
            stage = '缩略图'
            # 步骤4: 生成缩略图 (45-82%)。
            # 关键优化1：有代理的源文件显示的是【代理】的缩略图，自己那张（最慢的 4K 大文件）从不展示，
            #           因此不再给"有代理的源"抽帧只给代理抽；无代理的文件才抽自己的。
            self._progress_pct(45)
            need_thumbs_set = set()
            need_thumbs = []
            def add_thumb(m):
                if id(m) not in need_thumbs_set and not m.error:
                    need_thumbs.append(m)
                    need_thumbs_set.add(id(m))

            for m in metadatas:
                if m.error:
                    continue
                pm = getattr(m, 'proxy_meta', None)
                if pm is not None and not pm.error:
                    # 源有代理 → 只给代理生成缩略图（源显示代理缩略图，无需源自己的帧）
                    if report_mode == "simple" and not m.is_audio_only:
                        pm._need_multi = True
                    add_thumb(pm)
                else:
                    # 无代理 → 源自己的缩略图
                    add_thumb(m)

            # 关键优化2：跨视频并行抽帧（多核，每条视频一个线程，视频间同时进行）
            valid_count = len(need_thumbs)
            done = 0
            # 让硬解与软件抽帧并行，不因文件目录排序而先后等待。
            cores = os.cpu_count() or 4
            th_workers = max(2, min(4, cores // 2))
            hw_workers = max(1, min(5, cores // 2))
            t_thumbs = time.perf_counter()
            slow_files = []
            thumb_exceptions = 0
            thumb_elapsed = {}
            hw_count = 0

            def timed_generate(item):
                started = time.perf_counter()
                self.thumb_gen.generate(item)
                return time.perf_counter() - started

            with ThreadPoolExecutor(max_workers=th_workers) as tpool, \
                    ThreadPoolExecutor(max_workers=hw_workers) as hwpool:
                fut_map = {}
                for m in need_thumbs:
                    use_hw = self.thumb_gen.fast_decoder(m) not in ('', 'software')
                    hw_count += int(use_hw)
                    pool = hwpool if use_hw else tpool
                    fut_map[pool.submit(timed_generate, m)] = m
                for fut in as_completed(fut_map):
                    if self.cancel_flag.is_set():
                        for f in fut_map:
                            f.cancel()
                        self._diagnose('取消', [f'{stage}阶段，已用 {time.time()-t_proc0:.1f}s'])
                        self._error("已取消")
                        return
                    try:
                        el = fut.result()
                    except Exception as exc:
                        thumb_exceptions += 1
                        self._log(f"缩略图失败：{fut_map[fut].filename}（{exc}）")
                        el = 0
                    done += 1
                    thumb_elapsed[id(fut_map[fut])] = el
                    if el > 10:
                        slow_files.append((el, fut_map[fut].filename))
                    pct = 45 + int(done / valid_count * 37) if valid_count > 0 else 82
                    self._progress_pct(pct)
            self._diagnose('抽帧', [
                f'代理任务 {sum(m.is_proxy for m in need_thumbs)}，预览失败 {sum(m.thumbnail_failed for m in need_thumbs)}，'
                f'异常 {thumb_exceptions}，超过 10s {len(slow_files)} 条'])
            self._diagnose('抽帧', _sample_details(need_thumbs, thumb_elapsed, report_mode))
            self._diagnose('解码', self.thumb_gen.decoder_summary())
            for el, fn in sorted(slow_files, reverse=True)[:3]:
                self._log(f"⏱ 慢素材：{fn}（{el:.0f}s）")
            if hw_count or self.thumb_gen._fallbacks:
                names = {'cuda': 'NVIDIA NVDEC', 'amd': 'AMD D3D11VA',
                         'intel': 'Intel D3D11VA', 'videotoolbox': 'VideoToolbox'}
                attempts = '、'.join(f"{names[k]} {v} 次" for k, v in
                                     self.thumb_gen._hardware_attempts.items())
                if attempts:
                    self._log(f"硬解请求：{attempts}")
                self._log(f"计划硬解 {hw_count} 条（最多 {hw_workers} 路），"
                          f"快速抽帧回退 {len(self.thumb_gen._fallbacks)} 条")
            self._log(f"⏱ 缩略图阶段：{time.perf_counter() - t_thumbs:.1f}s，{valid_count} 条，"
                      f"常规处理 {th_workers} 路 × {self.thumb_gen.DECODE_THREADS} 线程")

            # 步骤5: 一致性分析（默认开启）
            self._progress_pct(83)
            stage = '一致性分析'
            anomalies = self.consistency.analyze(metadatas) if enable_consistency else []

            # 步骤6: 生成 PDF (85-100%)，构建阶段细分进度
            self._progress_pct(85)
            stage = 'PDF 排版'
            self._diagnose('校验', [f'一致性异常 {len(anomalies)} 条，待核验 {sum(m.need_verify for m in metadatas)} 条'])
            pdf_start = time.perf_counter()
            builder = PDFReportBuilder(project_name, folders, report_mode=report_mode)
            builder.build(metadatas, anomalies, output_path, enable_consistency, proxy_stats,
                          all_metadatas, progress_cb=self._progress_pct)
            pdf_elapsed = time.perf_counter() - pdf_start
            self._diagnose('分页', _layout_summary(builder))
            self._diagnose('输出', [f'PDF 构建 {pdf_elapsed:.2f}s，元数据提取计时含扫描'])
            self._log(f"⏱ 总耗时：{time.time() - t_proc0:.1f}s")

            self._progress_pct(100)
            self._done(output_path)

        except Exception as e:
            self._diagnose('出错', [f'{stage}阶段中断，已用 {time.time()-t_proc0:.1f}s'])
            self._diagnose('出错', [type(e).__name__ if type(e).__name__ in
                                     ('LayoutError', 'PermissionError', 'OSError', 'FileNotFoundError',
                                      'AttributeError', 'ValueError', 'TypeError', 'MemoryError', 'IndexError',
                                      'KeyError', 'RuntimeError', 'UnicodeEncodeError') else '其他异常'])
            self._error(f"处理出错: {str(e)}")
        finally:
            # 清理临时目录
            if self.temp_dir and os.path.exists(self.temp_dir):
                try:
                    shutil.rmtree(self.temp_dir, ignore_errors=True)
                except Exception:
                    pass

    def _detect_proxies(self, metadatas: List[VideoMetadata]) -> Tuple[List[VideoMetadata], dict]:
        """检测代理文件——以"文件名匹配"为核心（不写死后缀），文件夹结构只作辅助信号。

        匹配思路（按你的要求，灵活不僵化）：
          从文件名"从前往后数"，能匹配上、大体相同的，就是同一素材的源/代理；后缀（S03/S02/_Proxy/任意）
          不写死，一律由"公共前缀占比"判断。文件夹名含「代理」「proxy」的路径视作代理文件夹，
          优先匹配结构对应的源文件夹（去掉「-代理/proxy」段），结构不同（如源 Card2/CLIP、代理 Card2）
          也能靠唯一的文件名匹配。

        规则D（核心，跨文件夹）：路径任意一级含 代理/proxy → 视为代理候选，按文件名匹配源，
            优先结构对应的源文件夹；同名前缀重合度高且唯一即判定。
        规则A+C（同文件夹）：同文件夹去掉扩展名后同名（或 _proxy 关键词结尾）→ 规格大的是源、其余代理。
        规则C2（跨文件夹 _proxy 关键词）：如 Proxy/A001_Proxy.mov 对根目录 A001.mp4。
        规则B（同文件夹前缀）：同文件夹内一个文件名是另一个的前缀（从前往后大体相同）→ 判定代理。

        展示用 proxy_meta = 该素材所有代理中规格最高的一个。
        返回 (过滤后的元数据列表, 代理统计字典)"""
        proxy_stats = {
            'proxy_count': 0,
            'proxy_size': 0,
            'proxy_video_duration': 0.0,
        }

        if not metadatas:
            return metadatas, proxy_stats

        def get_sort_key(m):
            """排序权重：分辨率面积大 → 文件体积大 的在前"""
            if m.is_audio_only:
                return (0, m.file_size)
            else:
                resolution_area = m.width * m.height
                return (resolution_area, m.file_size)

        proxy_pattern = re.compile(r'[_\-\s]+proxy$', re.IGNORECASE)

        def has_proxy_keyword(name_no_ext_lower: str) -> bool:
            """文件名是否以 _proxy / -proxy / _Proxy 等关键词结尾"""
            return bool(proxy_pattern.search(name_no_ext_lower))

        def name_no_ext_lower(m) -> str:
            return os.path.splitext(m.filename)[0].lower()

        def rel_dir(m) -> str:
            """相对所选根目录的目录路径（posix 分隔符）"""
            return os.path.dirname(m.rel_path).replace('\\', '/')

        # 记录每个代理归属的最终原素材（用于代理的代理向上归并）
        owner = {}

        def total_channels_of(m) -> int:
            """声道核验用值（V58）：全部音轨声道数合计（B机 MXF 8轨×1ch = 8声道）。
            仅比第一条音轨会把"8声道被压成2声道"误写成"1→2"；老数据无该字段时回退首轨。"""
            return getattr(m, 'total_channels', 0) or getattr(m, 'channels', 0)

        def register_proxy(original, proxy_file):
            """标记一对代理关系：original 是原素材，proxy_file 是代理"""
            if original.has_proxy:
                # 已有代理：展示用 proxy_meta 保留规格最高的那个
                existing = original.proxy_meta
                if get_sort_key(proxy_file) > get_sort_key(existing):
                    original.proxy_meta = proxy_file
            else:
                original.has_proxy = True
                original.proxy_meta = proxy_file
                proxy_stats['proxy_count'] += 1
            proxy_stats['proxy_size'] += proxy_file.file_size
            if not proxy_file.is_audio_only:
                proxy_stats['proxy_video_duration'] += proxy_file.duration
            proxy_file.is_proxy = True
            owner[id(proxy_file)] = original
            # 参数核验（V56 判定 / V57 记录具体项）：转码若不认真（如全部按 50fps 转、音频统一转 stereo），
            # 帧率/声道数可能和源不一致 → 徽章标"参数不一致"并列出具体差异（如"声道1→2"）
            mismatch_items = []
            f_orig, f_proxy = getattr(original, 'frame_rate_val', 0.0), getattr(proxy_file, 'frame_rate_val', 0.0)
            if f_orig > 0 and f_proxy > 0 and abs(f_orig - f_proxy) > 0.5:
                mismatch_items.append(f"帧率{format_fps_short(f_orig)}→{format_fps_short(f_proxy)}")
            # 声道核验用"全部音轨合计"（V58）：见 total_channels_of
            ch_orig, ch_proxy = total_channels_of(original), total_channels_of(proxy_file)
            if ch_orig > 0 and ch_proxy > 0 and ch_orig != ch_proxy:
                mismatch_items.append(f"声道{ch_orig}→{ch_proxy}")
            for item in mismatch_items:
                kind = item[:2]  # '帧率' / '声道'：同类只记第一次命中，避免多次转码刷屏
                existing = getattr(original, 'proxy_mismatch_detail', '') or ''
                if kind in existing:
                    continue
                original.proxy_mismatch_detail = f"{existing}、{item}" if existing else item
                original.proxy_param_mismatch = True

        # ---- 文件名相似度：从前往后数，公共前缀占比 ----
        MIN_PREFIX = 6

        def name_similarity(a: str, b: str) -> float:
            """a、b 为去掉扩展名的小写文件名。返回 [0,1] 相似度。
            核心：短名是长名的前缀（代理 = 源名 + 任意后缀, 如 S03/S02/_Proxy）占比高；
            或两名字几乎相同、仅尾部极少分叉。"""
            n = min(len(a), len(b))
            if n == 0:
                return 0.0
            pre = 0
            while pre < n and a[pre] == b[pre]:
                pre += 1
            if a == b:                            # 完全相同（忽略大小写/扩展名后）→ 同一素材，不设长度门槛
                return 1.0                        # （老机器短名如 c0001/IMG_0001 也能配对，时长再决胜）
            if pre < MIN_PREFIX:
                return 0.0                        # 非完全相同且前缀太短，避免偶然匹配
            if pre == n:                          # 短名完整是长名的前缀（代理=源名+后缀）
                longer = a if len(a) >= len(b) else b
                suffix = longer[pre:]             # 长名多出的一段
                # 规避"数字续号"误判：c0001 → c0001023 的 c0001 是 c0001023 的前缀，
                # 但后缀 023 是纯数字——这是更长的编号素材，不是代理（真代理后缀如 S03/S02/_Proxy 都含字母或分隔符）
                if suffix and suffix.isdigit():
                    return 0.0
                return pre / max(len(a), len(b))
            return 0.0                            # 中途分叉（不同素材），不判代理

        # ---- 是否代理路径：相对根目录的任意一级目录名含 代理/proxy ----
        def is_proxy_path(m) -> bool:
            return any(('代理' in seg or 'proxy' in seg.lower())
                       for seg in rel_dir(m).split('/') if seg)

        # ---- 去掉代理段，得到源侧应对应的目录 ----
        def proxy_core_dir(m) -> str:
            segs = rel_dir(m).split('/')
            out = []
            for seg in segs:
                if '代理' in seg or 'proxy' in seg.lower():
                    core = re.sub(r'[_\-\s]*(代理|proxy)$', '', seg, flags=re.I).strip('_-\s ')
                    out.append(core if core else seg)
                else:
                    out.append(seg)
            return '/'.join(out)

        # ---- 源文件夹与代理"核心文件夹"的对应度 ----
        def folder_score(s_dir: str, p_core: str) -> float:
            if s_dir == p_core:
                return 1.0
            if p_core and s_dir.startswith(p_core + '/'):
                return 0.8                      # 源在更深处（如源 Card2/CLIP）
            if s_dir and p_core.startswith(s_dir + '/'):
                return 0.7                      # 代理在更深处
            return 0.0

        # ---------- 规则D（核心）：跨文件夹，文件名优先 + 结构辅助 ----------
        proxy_files = [m for m in metadatas
                       if not m.error and not m.is_image and is_proxy_path(m)]
        source_pool = [m for m in metadatas
                       if not m.error and not m.is_image and not is_proxy_path(m)]

        def duration_match(proxy, source) -> float:
            """代理与原素材的时长一致性。正常代理时长与原素材完全一致（=源转码），
            只有不正常的（小监自带录制等）才有细微差异；容差取"15 帧 或 0.5 秒"中更严者。
            返回 [0,1]，容差内=1.0，超出按比例衰减。"""
            dp = proxy.duration
            ds = source.duration
            if dp <= 0 or ds <= 0:
                return 0.0
            fps = proxy.frame_rate_val or source.frame_rate_val or 25.0
            tolerance = min(0.5, 15.0 / fps)
            diff = abs(dp - ds)
            if diff <= tolerance:
                return 1.0
            return max(0.0, 1.0 - (diff - tolerance) / 5.0)

        for p in proxy_files:
            if p.is_proxy or p.has_proxy:
                continue
            sp = name_no_ext_lower(p)
            p_core = proxy_core_dir(p)
            candidates = []
            for s in source_pool:
                if s.is_proxy or s.has_proxy:
                    continue
                sim = name_similarity(sp, name_no_ext_lower(s))
                if sim <= 0.0:
                    continue
                fs = folder_score(rel_dir(s), p_core)
                dm = duration_match(p, s)
                candidates.append((s, fs, sim, dm))
            if not candidates:
                continue
            # 决策优先级（用户指定）：①结构(文件夹对应) ②文件名 ③时长——按 (fs, sim, dm) 降序排
            candidates.sort(key=lambda c: (c[1], c[2], c[3]), reverse=True)
            best = candidates[0]
            second = candidates[1] if len(candidates) > 1 else None
            # 置信度：结构强对应>文件名明显领先>时长领先；否则拿不准则跳过
            if best[1] >= 0.6:
                confident = True            # 结构对应明确（一致/更深处）
            elif second is None:
                confident = True            # 唯一候选
            elif best[1] > second[1]:
                confident = True            # 结构更接近者胜
            elif (best[2] - second[2]) >= 0.05:
                confident = True            # 文件名唯一/明显领先
            elif (best[3] - second[3]) > 0.01:
                confident = True            # 时长更接近者胜（拿不准时比对时长）
            else:
                confident = False
            if confident:
                register_proxy(best[0], p)

        # ---------- 同文件夹配对（同名不同扩展名 / _proxy 关键词） ----------
        by_dir = {}
        for meta in metadatas:
            if meta.error or meta.is_image:
                continue
            by_dir.setdefault(os.path.dirname(meta.full_path), []).append(meta)

        for files in by_dir.values():
            groups = {}
            for meta in files:
                base_name = proxy_pattern.sub('', name_no_ext_lower(meta)).strip()
                if not base_name:
                    continue
                groups.setdefault(base_name, []).append(meta)

            for items in groups.values():
                if len(items) < 2:
                    continue
                # 组里必须有不带 _proxy 关键词的"明确源文件"，否则全是代理文件不配对
                plain = [it for it in items if not has_proxy_keyword(name_no_ext_lower(it))]
                if not plain:
                    continue
                original = max(plain, key=get_sort_key)
                for proxy in items:
                    if proxy is original or proxy.is_proxy:
                        continue
                    register_proxy(original, proxy)

        # ---------- 跨文件夹 _proxy 关键词（如 Proxy/A001_Proxy.mov 对根目录 A001.mp4） ----------
        unmarked = [m for m in metadatas
                    if not m.error and not m.is_image
                    and not m.is_proxy and not m.has_proxy]
        kw_files = [m for m in unmarked if has_proxy_keyword(name_no_ext_lower(m))]
        for k in kw_files:
            k_base = proxy_pattern.sub('', name_no_ext_lower(k)).strip()
            if not k_base:
                continue
            best = None
            for m in unmarked:
                if m is k or has_proxy_keyword(name_no_ext_lower(m)):
                    continue  # 源文件本身不能是 _proxy 关键词文件
                if os.path.dirname(m.full_path) == os.path.dirname(k.full_path):
                    continue  # 同一文件夹已在上面处理过
                if proxy_pattern.sub('', name_no_ext_lower(m)).strip() != k_base:
                    continue
                if get_sort_key(m) <= get_sort_key(k):
                    continue  # 代理必须比源小
                if best is None or get_sort_key(m) > get_sort_key(best):
                    best = m
            if best is not None:
                register_proxy(best, k)

        # ---------- 同文件夹前缀匹配（S03/S02/任意后缀，从前往后大体相同） ----------
        for files in by_dir.values():
            n = len(files)
            for i in range(n):
                a = files[i]
                if a.error or a.is_image:
                    continue
                name_a = name_no_ext_lower(a)
                len_a = len(name_a)
                if len_a < 4:
                    continue  # 文件名太短，避免偶然匹配
                for j in range(i + 1, n):
                    b = files[j]
                    if b.error or b.is_image:
                        continue
                    name_b = name_no_ext_lower(b)
                    len_b = len(name_b)
                    if len_b < 4:
                        continue
                    sim = name_similarity(name_a, name_b)
                    if sim <= 0.0:
                        continue  # 相似度不够，不是源/代理
                    # 判定大小：规格(分辨率面积, 体积)大的当原素材
                    if get_sort_key(a) >= get_sort_key(b):
                        big, small = a, b
                    else:
                        big, small = b, a
                    if small.is_proxy:
                        continue  # 小的一侧已是代理，无需重复处理
                    if big.is_proxy:
                        # 代理的代理（如 CLIP001_Proxy_Low 对 CLIP001_Proxy）：向上归并到最终原素材
                        cur = big
                        while cur.is_proxy and id(cur) in owner:
                            cur = owner[id(cur)]
                        if cur.is_proxy:
                            continue  # 链条断裂（孤立代理），不处理
                        register_proxy(cur, small)
                    elif has_proxy_keyword(name_a if big is a else name_b):
                        continue  # 大的一侧是未配对的 _proxy 孤立文件，不能当原素材
                    else:
                        register_proxy(big, small)

        # 过滤掉代理文件（只在明细中保留原素材）
        filtered = [m for m in metadatas if not m.is_proxy]
        return filtered, proxy_stats

    def _scan_folders(self, folders: List[str]) -> List[Tuple[str, str]]:
        """递归扫描文件夹，返回 [(full_path, root_folder), ...]"""
        seen = set()
        result = []
        self._scan_dirs = self._scan_denied = self._scan_duplicates = self._scan_skipped = 0

        def on_error(_error):
            self._scan_denied += 1

        all_exts = get_scan_extensions()  # 内置基线 + ffmpeg 动态名单
        for folder in folders:
            if self.cancel_flag.is_set():
                break
            for root, dirs, files in os.walk(folder, onerror=on_error):
                self._scan_dirs += 1
                # V70：排序，让扫描顺序稳定。os.walk 返回的是文件系统顺序（APFS 下近似哈希序），
                # 不排序的话 metadatas 顺序不稳定，"一致性异常"列表等直接按它渲染的地方就是乱序。
                dirs.sort()
                files.sort()
                for f in files:
                    # 忽略 macOS 资源分叉临时文件
                    if f.startswith('._') or f.startswith('.DS_Store'):
                        continue
                    ext = os.path.splitext(f)[1].lower()
                    if ext in all_exts:
                        full_path = os.path.join(root, f)
                        norm = os.path.normcase(os.path.abspath(full_path))
                        if norm not in seen:
                            seen.add(norm)
                            result.append((full_path, folder))
                        else:
                            self._scan_duplicates += 1
                    else:
                        self._scan_skipped += 1
        return result


# ============================================================
# Section 09: 轻量单窗 GUI（V72 · 设计稿 A）
# ============================================================
# 设计依据：界面设计/A-轻量单窗.png（474 宽，浅灰蓝 / 炭黑两套跟随 macOS）
# 只重写界面层：扫描 / 代理 / 元数据 / 缩略图 / PDF / 输出命名全部复用原逻辑。


FEEDBACK_EMAIL = 'cloudrise@foxmail.com'


def _history_path():
    """不依赖启动目录或安装位置，绿色版也只写当前用户的应用数据。"""
    if sys.platform == 'win32':
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~/AppData/Local')
    elif sys.platform == 'darwin':
        base = os.path.expanduser('~/Library/Application Support')
    else:
        base = os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state')
    return os.path.join(base, APP_BUNDLE_ID, 'history.sqlite3')


@dataclass
class ReportLog:
    number: int
    mode: str
    started: str
    header: str
    lines: List[str] = field(default_factory=list)


class LogHistory:
    """仅存已脱敏的本机记录。选中的标签和本轮写入目标相互独立。"""
    LIMIT = 5

    def __init__(self, path=None):
        self.runs = []
        self.selected = None
        self._number = 0
        self._path = os.fspath(path) if path is not None else None
        self._dirty = False
        self._current = None
        self.unavailable = False
        # 未生成过报告时不创建任何文件。
        if self._path and os.path.isfile(self._path):
            try:
                with closing(sqlite3.connect(self._path, timeout=0.3)) as db:
                    rows = db.execute(
                        'SELECT id, mode, started, header, lines FROM runs ORDER BY id DESC LIMIT ?',
                        (self.LIMIT,))
                    for number, mode, started, header, payload in rows:
                        try:
                            lines = json.loads(payload)
                            if (mode not in ('缩略图模式', '参数模式') or not isinstance(header, str)
                                    or not isinstance(started, str) or not isinstance(lines, list)
                                    or not lines or not all(isinstance(v, str) for v in lines)):
                                continue
                            self.runs.append(ReportLog(number, mode, started, header, lines))
                        except (ValueError, TypeError, RecursionError):
                            continue
                if self.runs:
                    self.selected = self.runs[0]
                    self._number = self.selected.number
            except (OSError, sqlite3.Error, UnicodeError):
                self.unavailable = True

    def start(self, mode):
        self.save()
        self._number += 1
        now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.selected = ReportLog(self._number, mode, now, _feedback_header())
        self.runs.insert(0, self.selected)
        del self.runs[self.LIMIT:]
        self._current = None

    def select(self, index):
        self.selected = self.runs[index]

    def append(self, line):
        if self.runs:
            self.runs[0].lines.append(line)
            self._dirty = True

    def save(self):
        """同批进度消息只写一次。插入、淘汰共用事务，出错时继续使用内存。"""
        if not self._path or not self._dirty:
            return
        run = self.runs[0]
        self._dirty = False
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self._path)), mode=0o700, exist_ok=True)
            payload = json.dumps(run.lines, ensure_ascii=False)
            with closing(sqlite3.connect(self._path, timeout=0.3)) as db, db:
                db.execute('PRAGMA secure_delete=ON')
                db.execute('CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY AUTOINCREMENT, '
                           'mode TEXT NOT NULL, started TEXT NOT NULL, header TEXT NOT NULL, lines TEXT NOT NULL)')
                row_id = self._current
                if row_id is None:
                    row_id = db.execute('INSERT INTO runs(mode, started, header, lines) VALUES (?,?,?,?)',
                                        (run.mode, run.started, run.header, payload)).lastrowid
                    db.execute('DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY id DESC LIMIT ?)',
                               (self.LIMIT,))
                else:
                    db.execute('UPDATE runs SET lines=? WHERE id=?', (payload, row_id))
            self._current = row_id
            self.unavailable = False
        except (OSError, sqlite3.Error, UnicodeError, ValueError):
            self.unavailable = True



class Diagnostic(str):
    """仅用于内部构造的匿名统计，禁止传入文件名、任意元数据或外部报错原文。"""



def _feedback_line(line: str) -> str:
    """入内存前隐藏外部描述和素材名，窗口与附件共用同一份安全文本。"""
    stamp, _, msg = line.partition('] ')
    if not re.fullmatch(r'\[\d\d:\d\d:\d\d', stamp):
        return '未识别的日志（内容已隐藏）'
    if msg.startswith('已保存:'):
        msg = '报告已保存（路径已隐藏）'
    elif msg.startswith('⏱ 慢素材：'):
        duration = re.search(r'（\d+s）\Z', msg)
        msg = '⏱ 慢素材：名称已隐藏' + (duration.group() if duration else '')
    elif msg.startswith(('元数据兜底提示：', '缩略图失败：', '错误:')):
        category = msg.split('：', 1)[0] if not msg.startswith('错误:') else '生成失败'
        known = ('未找到任何支持的视频/音频文件', 'MediaInfo 未给出宽高',
                 'MediaInfo.parse 失败', '导入 pymediainfo 失败', 'Permission denied',
                 'No space left on device', 'No such file or directory', 'timed out')
        details = [reason for reason in known if reason in msg]
        code = re.search(r'\[(?:WinError|Errno) \d+\]', msg)
        if code:
            details.append(code.group())
        kind = re.search(r'\b(?:PermissionError|TimeoutExpired|FileNotFoundError|OSError|TypeError|ValueError|LayoutError|RuntimeError|KeyError|IndexError|MemoryError|UnicodeError|AttributeError|UnidentifiedImageError)\b', msg)
        if kind:
            details.append(kind.group())
        msg = category + '：' + (' · '.join(details) or '详细信息已隐藏')
    elif not msg.startswith(('开始生成 · ', '已取消', '⏱ 元数据提取：', '⏱ 代理检测：',
                             '⏱ 缩略图阶段', '⏱ 总耗时：', 'VideoToolbox 计划处理 ',
                             '计划硬解 ', '硬解请求：')):
        msg = '未识别的日志（内容已隐藏）'
    return stamp + '] ' + msg


def _feedback_header() -> str:
    import platform
    system = ('macOS ' + platform.mac_ver()[0] if sys.platform == 'darwin'
              else platform.system() + ' ' + platform.version())
    header = (f'{APP_NAME} {APP_DISPLAY_VERSION} · 运行日志\n'
              f'{system} · {platform.machine()} · 逻辑处理器 {os.cpu_count() or "未知"}\n'
              f'反馈邮箱：{FEEDBACK_EMAIL}\n\n')
    return header


def _feedback_text(run: ReportLog) -> str:
    # 跨版本回看时保留生成当时的版本、平台和时间。
    return (run.header + f'生成时间：{run.started} · {run.mode}\n\n'
            + '\n'.join(run.lines) + '\n')


def _write_feedback(folder: str, text: str) -> str:
    """以独占模式创建，连续点击不会覆盖已有文件。"""
    base = '盯帧-运行日志-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    for n in range(1, 1001):
        path = os.path.join(folder, base + (f'-{n}' if n > 1 else '') + '.md')
        try:
            stream = open(path, 'x', encoding='utf-8', newline='\n')
        except FileExistsError:
            continue
        try:
            with stream:
                stream.write('# 盯帧问题反馈\n\n请简述操作步骤、预期结果和实际情况。\n\n')
                stream.write('    ' + text.rstrip().replace('\n', '\n    ') + '\n')
        except OSError:
            try:
                os.unlink(path)
            except OSError:
                pass
            raise
        return path
    raise FileExistsError('同名日志文件过多')


class UiPalette:
    """设计稿 A 配色（取自 design.html 的 CSS 变量）"""
    LIGHT = {'bg': '#F9FAFE', 'surface': '#FFFFFF', 'fg': '#171B24', 'muted': '#656D7C',
             'soft': '#EDF1F7', 'rule': '#DFE3EB', 'tint': '#E9F1FF', 'accent': '#166AF2',
             'on': '#FFFFFF', 'drop': '#A9C7F8', 'danger': '#E5484D'}
    DARK = {'bg': '#202229', 'surface': '#30323A', 'fg': '#F5F6FB', 'muted': '#AEB6C4',
            'soft': '#2D3039', 'rule': '#40434C', 'tint': '#263956', 'accent': '#559BFF',
            'on': '#06192E', 'drop': '#3C5A8A', 'danger': '#FF6B6B'}


def _ui_dark_mode() -> bool:
    """只读取系统深浅色，不修改系统主题。macOS 走 defaults；Windows 只读注册表。"""
    if sys.platform == 'win32':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize',
                                access=winreg.KEY_READ) as key:
                value, _type = winreg.QueryValueEx(key, 'AppsUseLightTheme')
            return value == 0
        except Exception:
            return False
    if sys.platform != 'darwin':
        return False
    try:
        out = subprocess.run(['defaults', 'read', '-g', 'AppleInterfaceStyle'],
                             capture_output=True, text=True, timeout=2)
        return out.stdout.strip().lower() == 'dark'
    except Exception:
        return False


def _ui_mix(c1: str, c2: str, t: float) -> str:
    """按比例混合两个 #RRGGBB 颜色（t=0 → c1，t=1 → c2）"""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return '#%02X%02X%02X' % tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def run_gui():
    """启动 GUI（V72 设计稿 A：轻量单窗，按可用屏幕空间放大）"""
    if sys.platform == 'win32':
        import win_support
        win_support.prepare_tk(APP_BUNDLE_ID)
    import tkinter as tk
    from tkinter import filedialog, messagebox
    from tkinter import font as tkfont

    try:
        from tkinterdnd2 import TkinterDnD, DND_FILES
        use_dnd = True
    except ImportError:
        TkinterDnD = None
        DND_FILES = None
        use_dnd = False

    FONT = 'Microsoft YaHei UI' if sys.platform == 'win32' else 'PingFang SC'
    MONO = 'Consolas' if sys.platform == 'win32' else 'SF Mono'
    # Windows 的 Tk 不认识 'pointinghand'（TclError: bad cursor spec），改用 'hand2'；其他平台保留原值
    HAND_CURSOR = 'hand2' if sys.platform == 'win32' else 'pointinghand'

    # 界面用设计尺寸，坐标和字体在绘制前转换一次，避免对整窗位图插值。
    scale = 1.0

    def px(value):
        return round(value * scale)

    def fs(size):
        # Tk 负字号指定设备像素；Mac 保留原生点数和 Retina 绘制。
        return -round(size * scale * 1.06) if sys.platform == 'win32' else px(size)

    def rr(cv, x1, y1, x2, y2, r, **kw):
        """圆角矩形：沿四个 1/4 圆弧取点，避免 smooth 插值造成的边缘毛刺"""
        r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
        pts = []
        for cx, cy, a0 in ((x2 - r, y1 + r, -90), (x2 - r, y2 - r, 0),
                           (x1 + r, y2 - r, 90), (x1 + r, y1 + r, 180)):
            for i in range(9):
                a = math.radians(a0 + 90 * i / 8)
                pts.extend([cx + r * math.cos(a), cy + r * math.sin(a)])
        return cv.create_polygon(pts, smooth=False, **kw)

    def rounded_photo(w, h, radius, fill, outline, bg, outline_w=1, ss=4):
        """Pillow 超采样绘制圆角底板+描边，Lanczos 缩到目标尺寸（V72）：消除 Canvas 多边形圆角在 Retina 上的锯齿与描边断口。
        四角用 bg 填充（Canvas 无 alpha），故 bg 必须与背后颜色一致；返回 ImageTk.PhotoImage，不可用时返回 None。"""
        try:
            from PIL import Image, ImageDraw, ImageTk
        except Exception:
            return None
        try:
            W, H = max(2, int(round(w * ss))), max(2, int(round(h * ss)))
            img = Image.new('RGB', (W, H), bg)
            d = ImageDraw.Draw(img)
            ow = max(1, int(round(outline_w * scale * ss)))
            pad = ow / 2.0
            d.rounded_rectangle([pad, pad, W - 1 - pad, H - 1 - pad],
                                radius=max(1, int(round(radius * ss))),
                                fill=fill, outline=outline, width=ow)
            img = img.resize((max(2, int(round(w))), max(2, int(round(h)))), Image.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception:
            return None

    def folder_icon(cv, x, y, w, h, accent):
        """清爽蓝色文件夹（纯图形，不含任何素材画面）"""
        light = _ui_mix(accent, '#FFFFFF', 0.62)
        mid = _ui_mix(accent, '#FFFFFF', 0.30)
        if sys.platform == 'win32':
            win_support.draw_symbol(cv, 'folder', x, y, w, h, light, mid, accent,
                                    _ui_mix(accent, '#FFFFFF', 0.45))
            return
        rad = max(2, int(w * 0.06))
        # 背板（含左上标签页）
        rr(cv, x, y + h * 0.06, x + w * 0.44, y + h * 0.34, rad, fill=light, outline='')
        rr(cv, x, y + h * 0.20, x + w, y + h * 0.84, rad, fill=mid, outline='')
        # 前板（略矮、带高光，形成文件夹层次）
        rr(cv, x, y + h * 0.44, x + w, y + h * 0.98, rad, fill=accent, outline='')
        cv.create_line(x + w * 0.09, y + h * 0.49, x + w * 0.91, y + h * 0.49,
                       fill=_ui_mix(accent, '#FFFFFF', 0.45), width=max(1, int(h * 0.035)))

    def frames_icon(cv, x, y, s, color):
        cv.create_rectangle(x, y, x + s, y + s * 0.72, outline=color, width=px(1.6))
        cv.create_line(x + s / 3, y, x + s / 3, y + s * 0.72, fill=color, width=px(1.4))
        cv.create_line(x + 2 * s / 3, y, x + 2 * s / 3, y + s * 0.72, fill=color, width=px(1.4))

    def spec_icon(cv, x, y, s, color):
        cv.create_rectangle(x, y, x + s, y + s * 0.72, outline=color, width=px(1.6))
        cv.create_line(x + s * 0.42, y, x + s * 0.42, y + s * 0.72, fill=color, width=px(1.4))
        cv.create_line(x + s * 0.52, y + s * 0.22, x + s * 0.86, y + s * 0.22, fill=color, width=px(1.4))
        cv.create_line(x + s * 0.52, y + s * 0.44, x + s * 0.76, y + s * 0.44, fill=color, width=px(1.4))

    def screen_icon(cv, x, y, s, color):
        cv.create_rectangle(x, y, x + s, y + s * 0.68, outline=color, width=px(1.5))
        cv.create_line(x + s * 0.5, y + s * 0.68, x + s * 0.5, y + s * 0.92, fill=color, width=px(1.5))
        cv.create_line(x + s * 0.20, y + s * 0.92, x + s * 0.80, y + s * 0.92, fill=color, width=px(1.5))

    def close_icon(cv, x, y, s, color):
        m = s * 0.26
        cv.create_line(x + m, y + m, x + s - m, y + s - m, fill=color, width=px(1.5), capstyle='round')
        cv.create_line(x + s - m, y + m, x + m, y + s - m, fill=color, width=px(1.5), capstyle='round')

    def pdf_icon(cv, x, y, s, color):
        cv.create_line(x + s * 0.18, y + s * 0.10, x + s * 0.62, y + s * 0.10,
                       x + s * 0.82, y + s * 0.30, x + s * 0.82, y + s * 0.92,
                       x + s * 0.18, y + s * 0.92, x + s * 0.18, y + s * 0.10,
                       fill=color, width=px(1.4), joinstyle='round')
        cv.create_line(x + s * 0.62, y + s * 0.10, x + s * 0.62, y + s * 0.30,
                       x + s * 0.82, y + s * 0.30, fill=color, width=px(1.4))
        cv.create_line(x + s * 0.32, y + s * 0.56, x + s * 0.68, y + s * 0.56, fill=color, width=px(1.3))

    def tick_icon(cv, cx, cy, r, color):
        cv.create_line(cx - r * 0.42, cy + r * 0.02, cx - r * 0.08, cy + r * 0.36,
                       cx + r * 0.46, cy - r * 0.34, fill=color, width=max(1.6, r * 0.20),
                       capstyle='round', joinstyle='round')

    class Tooltip:
        """悬停提示（用于查看完整路径）"""
        def __init__(self, widgets, text_fn, app):
            self.widgets = list(widgets) if isinstance(widgets, (list, tuple)) else [widgets]
            self.widget, self.text_fn, self.app = self.widgets[0], text_fn, app
            self.tip = None
            self._after = None
            for w in self.widgets:
                w.bind('<Enter>', self._schedule, add='+')
                w.bind('<Leave>', self.hide, add='+')
                w.bind('<ButtonPress>', self.hide, add='+')

        def _schedule(self, _e=None):
            self._cancel()
            self._after = self.widget.after(420, self.show)

        def _cancel(self):
            if self._after:
                try:
                    self.widget.after_cancel(self._after)
                except Exception:
                    pass
                self._after = None

        def show(self):
            text = self.text_fn()
            if not text or self.tip is not None:
                return
            p = self.app.palette
            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tip.configure(bg=p['rule'])
            tk.Label(tip, text=text, font=(FONT, fs(11)), bg=p['surface'], fg=p['fg'],
                     padx=px(9), pady=px(6), wraplength=px(520), justify='left').pack(padx=1, pady=1)
            tip.update_idletasks()
            x = self.widget.winfo_rootx()
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            tip.geometry(f"+{x}+{y}")
            self.tip = tip

        def hide(self, _e=None):
            self._cancel()
            if self.tip is not None:
                try:
                    self.tip.destroy()
                except Exception:
                    pass
                self.tip = None

    class UiButton(tk.Canvas):
        """圆角按钮。保留 V68「只收到抬起也算一次点击」的首次点击修复。"""
        def __init__(self, master, app, text, command, kind='primary', width=144, height=42,
                     radius=11, font_size=14, icon=False):
            super().__init__(master, width=px(width), height=px(height), bd=0, highlightthickness=0,
                             bg=master['bg'])
            self.app, self.text, self.command = app, text, command
            self.kind, self.radius, self.font_size, self.icon = kind, px(radius), font_size, icon
            self._bw, self._bh = px(width), px(height)
            self._hover = self._pressed = self._saw_press = False
            self._disabled = False
            self.configure(cursor=HAND_CURSOR)
            self.bind('<Enter>', self._on_enter)
            self.bind('<Leave>', self._on_leave)
            self.bind('<ButtonPress-1>', self._on_press)
            self.bind('<ButtonRelease-1>', self._on_release)
            self._draw()

        def _colors(self):
            p = self.app.palette
            if self.kind == 'primary':
                base = p['accent']
                if self._disabled:
                    base = _ui_mix(p['accent'], p['surface'], 0.58)
                elif self._pressed:
                    base = _ui_mix(p['accent'], '#000000', 0.16)
                elif self._hover:
                    base = _ui_mix(p['accent'], '#000000', 0.08)
                return base, p['on']
            base = p['soft']
            if self._hover:
                base = _ui_mix(p['soft'], p['fg'], 0.07)
            if self._pressed:
                base = _ui_mix(p['soft'], p['fg'], 0.13)
            return base, p['fg']

        def _draw(self):
            self.delete('all')
            bg, fg = self._colors()
            # V72：圆角底板改 Pillow 超采样绘制（Canvas 多边形在 Retina 上会有锯齿）
            canvas_bg = self['bg']
            key = (bg, canvas_bg)
            cache = getattr(self, '_img_cache', None)
            if cache is None:
                cache = self._img_cache = {}
            img = cache.get(key)
            if img is None:
                img = rounded_photo(self._bw, self._bh, self.radius, bg, bg, canvas_bg)
                if img is not None:
                    cache[key] = img
            if img is not None:
                self._img_ref = img          # 保持 ImageTk 引用，避免被 GC
                self.create_image(0, 0, image=img, anchor='nw')
            else:
                rr(self, 0.5, 0.5, self._bw - 0.5, self._bh - 0.5, self.radius, fill=bg, outline='')
            font = tkfont.Font(family=FONT, size=fs(self.font_size), weight='bold')
            tw = font.measure(self.text)
            icon_w = px(21) if self.icon else 0
            x = (self._bw - (tw + icon_w)) / 2
            if self.icon:
                pdf_icon(self, x, (self._bh - px(17)) / 2, px(17), fg)
                x += icon_w
            self.create_text(x, self._bh / 2, text=self.text, fill=fg, font=font, anchor='w')

        def _on_enter(self, _e):
            if self._disabled:
                return
            self._hover = True
            self._saw_press = False
            self._draw()

        def _on_leave(self, _e):
            self._hover = False
            self._draw()

        def _on_press(self, _e):
            if self._disabled:
                return
            self._pressed = True
            self._saw_press = True
            self._draw()

        def _on_release(self, e):
            if self._disabled:
                return
            inside = 0 <= e.x <= self._bw and 0 <= e.y <= self._bh
            clicked = self._pressed or (not self._saw_press and inside)
            self._pressed = False
            self._saw_press = False
            self._draw()
            if clicked and inside and self.command:
                self.command()

        def set_state(self, state):
            self._disabled = (state == 'disabled')
            self.configure(cursor='arrow' if self._disabled else HAND_CURSOR)
            self._draw()

        def config(self, **kw):
            state = kw.pop('state', None)
            if state is not None:
                self.set_state(state)
            if kw:
                super().config(**kw)

        configure = config

        def restyle(self):
            self.configure(bg=self.master['bg'])
            self._draw()

    class ModeCard(tk.Canvas):
        """报告模式卡片（缩略图三帧 / 参数单帧）"""
        def __init__(self, master, app, title, subtitle, value, on_pick):
            super().__init__(master, width=px(208), height=px(62), bd=0, highlightthickness=0,
                             bg=app.palette['bg'])
            self.app, self.title, self.subtitle, self.value = app, title, subtitle, value
            self.on_pick = on_pick
            self.selected = False
            self._hover = False
            self._locked = False
            self.configure(cursor=HAND_CURSOR)
            self.bind('<Button-1>', self._click)
            self.bind('<Enter>', lambda e: self._set_hover(True))
            self.bind('<Leave>', lambda e: self._set_hover(False))
            self._draw()

        def _click(self, _e=None):
            if not self._locked:
                self.on_pick(self.value)

        def _set_hover(self, v):
            self._hover = v and not self._locked
            self._draw()

        def set_locked(self, locked):
            self._locked = locked
            self._hover = False
            self.configure(cursor='arrow' if locked else HAND_CURSOR)
            self._draw()

        def set_selected(self, v):
            self.selected = v
            self._draw()

        def restyle(self):
            self.configure(bg=self.master['bg'])
            self._draw()

        def _draw(self):
            self.delete('all')
            p = self.app.palette
            fill = p['tint'] if self.selected else p['surface']
            if self._hover and not self.selected:
                fill = _ui_mix(p['surface'], p['soft'], 0.8)
            border = p['accent'] if self.selected else p['rule']
            # V72：模式卡片圆角/描边用 Pillow 超采样（Canvas 多边形在 Retina 上有锯齿、
            # 底边描边还可能断口）。四角用卡片背后的 bg 填充。
            canvas_bg = self['bg']
            key = (fill, border, canvas_bg)
            cache = getattr(self, '_img_cache', None)
            if cache is None:
                cache = self._img_cache = {}
            img = cache.get(key)
            if img is None:
                img = rounded_photo(px(208), px(62), px(11), fill, border, canvas_bg)
                if img is not None:
                    cache[key] = img
            if img is not None:
                self._img_ref = img
                self.create_image(0, 0, image=img, anchor='nw')
            else:
                rr(self, 0.5, 0.5, px(208) - 0.5, px(62) - 0.5, px(11), fill=fill, outline=border, width=1)
            icon_color = p['accent'] if self.selected else p['muted']
            if self.value == 'simple':
                frames_icon(self, px(12), px(14), px(24), icon_color)
            else:
                spec_icon(self, px(12), px(14), px(24), icon_color)
            self.create_text(px(46), px(21), text=self.title, anchor='w', font=(FONT, fs(13), 'bold'), fill=p['fg'])
            self.create_text(px(46), px(42), text=self.subtitle, anchor='w', font=(FONT, fs(11)), fill=p['muted'])
            cx, cy = px(192), px(31)
            if sys.platform == 'win32':
                r = px(7.5)
                if self.selected:
                    win_support.draw_symbol(self, 'check', cx-r, cy-r, 2*r, 2*r, p['accent'], p['on'])
                else:
                    win_support.draw_symbol(self, 'ring', cx-r, cy-r, 2*r, 2*r, p['rule'])
            elif self.selected:
                self.create_oval(cx - px(7.5), cy - px(7.5), cx + px(7.5), cy + px(7.5), fill=p['accent'], outline='')
                tick_icon(self, cx, cy, px(7), p['on'])
            else:
                self.create_oval(cx - px(7.5), cy - px(7.5), cx + px(7.5), cy + px(7.5), outline=p['rule'], width=1)

    class DropZone(tk.Canvas):
        """虚线拖放区：蓝色文件夹图形 + 提示文案"""
        def __init__(self, master, app, on_click):
            super().__init__(master, width=px(426), height=px(95), bd=0, highlightthickness=0,
                             bg=app.palette['bg'])
            self.app, self.on_click = app, on_click
            self._hover = False
            self.enabled = True
            self.configure(cursor=HAND_CURSOR)
            self.bind('<Button-1>', self._click)
            self.bind('<Enter>', lambda e: self._set_hover(True))
            self.bind('<Leave>', lambda e: self._set_hover(False))
            self._draw()

        def _click(self, _e=None):
            if self.enabled:
                self.on_click()

        def _set_hover(self, v):
            self._hover = v and self.enabled
            self._draw()

        def set_enabled(self, enabled):
            self.enabled = enabled
            self._hover = False
            self.configure(cursor=HAND_CURSOR if enabled else 'arrow')
            self._draw()

        def restyle(self):
            self.configure(bg=self.master['bg'])
            self._draw()

        def _draw(self):
            self.delete('all')
            p = self.app.palette
            tint = _ui_mix(p['tint'], p['accent'], 0.06 if self._hover else 0.0)
            w = max(200, self.winfo_width())
            rr(self, 1, 1, w - 1, px(95) - 1, px(11), fill=tint, outline=p['drop'], width=1, dash=(px(4), px(3)))
            folder_icon(self, px(30), px(19), px(62), px(56), p['accent'])
            self.create_text(px(118), px(37), anchor='w', text='拖入文件夹，或点击添加',
                             font=(FONT, fs(15), 'bold'), fill=p['fg'])
            self.create_text(px(118), px(61), anchor='w', text='可同时添加多个素材目录',
                             font=(FONT, fs(12)), fill=p['muted'])

    class FolderRow(tk.Frame):
        """目录行：蓝色文件夹图标 + 名称 + 父路径 + 移除；悬停显示完整路径"""

        def __init__(self, master, app, path, on_remove, width):
            p = app.palette
            self.H = px(55)
            super().__init__(master, bg=p['bg'], height=self.H)
            self.app = app
            self.path = path
            self._on_remove = on_remove
            self._locked = False
            self.pack_propagate(False)
            self.configure(width=width)

            self.icon = tk.Canvas(self, width=px(26), height=px(26), bg=p['bg'], bd=0, highlightthickness=0)
            self.icon.pack(side='left', padx=(px(8), px(10)))

            self.texts = tk.Frame(self, bg=p['bg'])
            self.texts.pack(side='left', fill='both', expand=True)
            name = os.path.basename(path.rstrip('/\\')) or path
            parent = os.path.dirname(path.rstrip('/\\'))
            self.name_label = tk.Label(self.texts, text='', font=(FONT, fs(14), 'bold'),
                                       bg=p['bg'], fg=p['fg'], anchor='w')
            self.name_label.pack(fill='x', pady=(px(6), 0))
            self.path_label = tk.Label(self.texts, text='', font=(FONT, fs(11)),
                                       bg=p['bg'], fg=p['muted'], anchor='w')
            self.path_label.pack(fill='x')

            self.remove = tk.Canvas(self, width=px(24), height=px(24), bg=p['bg'], bd=0,
                                    highlightthickness=0, cursor=HAND_CURSOR)
            self.remove.pack(side='right', padx=(px(4), px(6)))
            self.remove.bind('<Button-1>', self._remove_clicked)
            self.remove.bind('<Enter>', lambda e: self._draw_remove(True))
            self.remove.bind('<Leave>', lambda e: self._draw_remove(False))

            self.line = tk.Frame(self, height=1, bg=p['rule'])

            self._name_font = tkfont.Font(family=FONT, size=fs(14), weight='bold')
            self._path_font = tkfont.Font(family=FONT, size=fs(11))
            self._name, self._parent = name, parent
            self._width = width
            self._tooltip = Tooltip([self, self.texts, self.name_label, self.path_label],
                                    lambda: self.path, app)
            for w in (self, self.icon, self.texts, self.name_label, self.path_label):
                w.bind('<MouseWheel>', app._on_wheel)
            self.bind('<Configure>', lambda e: self._layout_text())
            self.after(10, self._layout_text)
            self.after(10, self.restyle)

        def _remove_clicked(self, _e=None):
            if not self._locked:
                self._on_remove(self.path)

        def set_locked(self, locked):
            """生成期间锁定：不允许移除（避免改动本次生成的来源列表）"""
            self._locked = locked
            self.remove.configure(cursor='arrow' if locked else HAND_CURSOR)
            self._draw_remove(False)

        def _layout_text(self):
            avail = max(80, self.winfo_width() - px(84))
            self.name_label.config(text=self._ellipsis(self._name, self._name_font, avail))
            shown = self._format_parent()
            self.path_label.config(text=self._ellipsis(shown, self._path_font, avail))
            self.line.place(x=0, y=self.H - 1, relwidth=1, height=1)

        def _format_parent(self):
            """父路径：保留盘名 + 末尾两级（卡号/日期），中间用 … 截断。
            完整路径仍可悬停查看（Tooltip）。"""
            parts = [x for x in self._parent.split(os.sep) if x]
            if not parts:
                return ''
            if len(parts) >= 2 and parts[0] == 'Volumes':
                vol, rest = parts[1], parts[2:]        # /Volumes/素材盘/... → 盘名
            else:
                vol, rest = parts[0], parts[1:]
            if len(rest) <= 2:
                return ' / '.join([vol] + rest)
            return ' / '.join([vol, '…'] + rest[-2:])

        @staticmethod
        def _ellipsis(text, font, max_w, tail_ratio=0.68):
            """度量宽度后**中间省略**：头尾都保留，尾部（卡号/文件名结尾）优先。
            V72 修正：旧版只留头部，长同名目录的区分字符（末尾卡号）会被整段截掉。"""
            if font.measure(text) <= max_w:
                return text
            ell = '…'
            lo, hi, best = 1, len(text) - 1, ell
            while lo <= hi:
                keep = (lo + hi) // 2
                tail_n = max(1, min(len(text) - 1, int(round(keep * tail_ratio))))
                head_n = keep - tail_n
                cand = text[:head_n] + ell + text[-tail_n:]
                cand = cand.replace('……', '…')      # 原文里已有省略号时不叠加
                if font.measure(cand) <= max_w:
                    best = cand
                    lo = keep + 1
                else:
                    hi = keep - 1
            return best

        def _draw_remove(self, hover=False):
            p = self.app.palette
            self.remove.delete('all')
            if hover:
                rr(self.remove, 1, 1, px(22), px(22), px(6), fill=p['soft'], outline='')
            close_icon(self.remove, 1, 1, px(22), p['muted'] if not hover else p['fg'])

        def restyle(self):
            p = self.app.palette
            self.configure(bg=p['bg'])
            for w in (self.icon, self.texts, self.name_label, self.path_label, self.remove):
                w.configure(bg=p['bg'])
            self.name_label.configure(fg=p['fg'])
            self.path_label.configure(fg=p['muted'])
            self.line.configure(bg=p['rule'])
            self.icon.delete('all')
            folder_icon(self.icon, px(2), px(3), px(22), px(20), p['accent'])
            self._draw_remove(False)
            self._layout_text()

    class App(TkinterDnD.Tk if use_dnd else tk.Tk):

        def __init__(self):
            super().__init__()
            if sys.platform == 'win32':
                win_support.style_window(self)
            nonlocal scale
            dpi, available_w, available_h = win_support.display_metrics(self)
            # 先缩短可滚动的列表，再在小屏幕上等比收紧，给工具栏留足空间。
            scale = min(1.25 * dpi, available_w / 474, available_h / 565)
            self.W = max(px(474), 2 * px(208) + px(10) + 2 * px(24))
            self.H = min(px(643), available_h)
            self.dark = _ui_dark_mode()
            self.palette = UiPalette.DARK if self.dark else UiPalette.LIGHT
            self.title(f"{APP_NAME} {APP_DISPLAY_VERSION}")
            self.geometry(f"{self.W}x{self.H}")
            # 宽度固定、高度可拉伸：默认高度完整容纳状态栏/模式卡/按钮，多出来的高度给目录列表
            self.minsize(self.W, min(self.H, px(565)))
            self.maxsize(self.W, available_h)
            self.resizable(False, True)
            self.configure(bg=self.palette['bg'])

            self.folders: List[str] = []
            self._rows: List['FolderRow'] = []
            self._restylers = []
            self._themed = []
            self._history = LogHistory(_history_path())
            self._log_win = None
            self._info_win = None
            self._generating = False
            self._locked = False
            self.progress_queue = queue.Queue()
            self.cancel_flag = threading.Event()
            self.processor: Optional[ReportProcessor] = None
            self.worker_thread: Optional[threading.Thread] = None
            self.report_mode_var = tk.StringVar(value='simple')
            self.project_name_var = tk.StringVar(value='未命名项目')

            self._build_ui()
            self._apply_mode_selection()
            self._update_count()
            self.after(100, self._poll_progress)
            self.after(2000, self._watch_theme)
            self._update_win = None
            self.after(1200, self._start_updates)

            if use_dnd:
                self.drop_target_register(DND_FILES)
                self.dnd_bind('<<Drop>>', self._on_drop)
                self.drop.drop_target_register(DND_FILES)
                self.drop.dnd_bind('<<Drop>>', self._on_drop)

            self.after(150, self._ensure_window_active)

        # ---------- 主题 ----------
        def _t(self, widget, bg_role='bg', fg_role=None):
            self._themed.append((widget, bg_role, fg_role))
            p = self.palette
            widget.configure(bg=p[bg_role])
            if fg_role:
                widget.configure(fg=p[fg_role])
            return widget

        def _watch_theme(self):
            try:
                dark = _ui_dark_mode()
                if dark != self.dark:
                    self.dark = dark
                    self.palette = UiPalette.DARK if dark else UiPalette.LIGHT
                    self._apply_theme()
            except Exception:
                pass
            self.after(2000, self._watch_theme)

        def _apply_theme(self):
            p = self.palette
            self.configure(bg=p['bg'])
            for widget, bg_role, fg_role in self._themed:
                try:
                    widget.configure(bg=p[bg_role])
                    if fg_role:
                        widget.configure(fg=p[fg_role])
                except Exception:
                    pass
            for widget in self._restylers:
                try:
                    widget.restyle()
                except Exception:
                    pass
            for row in self._rows:
                row.restyle()
            self._draw_info_icon()
            self._draw_log_icon()
            self._draw_dot()
            self._draw_meter()
            self.project_entry.configure(insertbackground=p['fg'])
            self._style_entry()
            self._update_count()

        # ---------- 界面 ----------
        def _build_ui(self):
            p = self.palette

            bar = tk.Frame(self, height=px(44))
            self._t(bar, 'bg')
            bar.pack(side='top', fill='x')
            bar.pack_propagate(False)
            self.title_label = tk.Label(bar, text=APP_NAME, font=(FONT, fs(17), 'bold'))
            self._t(self.title_label, 'bg', 'fg')
            self.title_label.place(relx=0.5, rely=0.5, anchor='center')
            # 底部固定栏
            self.bottom = tk.Frame(self, height=px(77))
            self._t(self.bottom, 'surface')
            self.bottom.pack(side='bottom', fill='x')
            self.bottom.pack_propagate(False)
            self.bottom_line = tk.Frame(self.bottom, height=1)
            self._t(self.bottom_line, 'rule')
            self.bottom_line.pack(fill='x', side='top')

            self.bottom_inner = tk.Frame(self.bottom)
            self._t(self.bottom_inner, 'surface')
            self.bottom_inner.pack(fill='both', expand=True, padx=px(24))

            self.dest = tk.Frame(self.bottom_inner)
            self._t(self.dest, 'surface')
            self.dest_icon = tk.Canvas(self.dest, width=px(18), height=px(18), bd=0, highlightthickness=0)
            self._t(self.dest_icon, 'surface')
            self.dest_icon.pack(side='left')
            self.dest_label = tk.Label(self.dest, text='PDF将默认保存到桌面', font=(FONT, fs(12)))
            self._t(self.dest_label, 'surface', 'muted')
            self.dest_label.pack(side='left', padx=(px(7), 0))
            self.dest.pack(side='left', pady=px(27))

            self.generate_btn = UiButton(self.bottom_inner, self, '生成报告', self._on_generate,
                                         kind='primary', width=144, height=42, icon=True)
            self.generate_btn.pack(side='right', pady=px(17))
            self._restylers.append(self.generate_btn)

            self.meter = tk.Frame(self.bottom_inner)
            self._t(self.meter, 'surface')
            self.meter_top = tk.Frame(self.meter)
            self._t(self.meter_top, 'surface')
            self.meter_top.pack(fill='x', side='top')
            self.meter_label = tk.Label(self.meter_top, text='正在生成报告', font=(FONT, fs(12), 'bold'))
            self._t(self.meter_label, 'surface', 'fg')
            self.meter_label.pack(side='left')
            self.meter_pct = tk.Label(self.meter_top, text='0%', font=(MONO, fs(11)))
            self._t(self.meter_pct, 'surface', 'muted')
            self.meter_pct.pack(side='right')
            self.meter_bar = tk.Canvas(self.meter, height=px(6), bd=0, highlightthickness=0)
            self._t(self.meter_bar, 'surface')
            self.meter_bar.pack(fill='x', pady=(px(8), 0))
            self._meter_value = 0
            self.cancel_btn = UiButton(self.bottom_inner, self, '取消生成', self._on_cancel,
                                       kind='ghost', width=104, height=42, font_size=13)
            self._restylers.append(self.cancel_btn)

            # 正文
            body = tk.Frame(self)
            self._t(body, 'bg')
            body.pack(side='top', fill='both', expand=True)
            wrap = tk.Frame(body)
            self._t(wrap, 'bg')
            wrap.pack(fill='both', expand=True, padx=px(24), pady=(px(4), px(10)))

            self.lbl_project = tk.Label(wrap, text='项目名称', font=(FONT, fs(13), 'bold'), anchor='w')
            self._t(self.lbl_project, 'bg', 'fg')
            self.lbl_project.pack(fill='x', pady=(0, px(8)))

            # 输入框外套一层 40px 高的"字段框"，内部留 10px 内边距（Tk Entry 本身没有 padding）
            self.field = tk.Frame(wrap, height=px(40), bd=0, highlightthickness=1)
            self._t(self.field, 'surface')
            self.field.configure(highlightbackground=p['rule'], highlightcolor=p['accent'])
            self.field.pack(fill='x')
            self.field.pack_propagate(False)
            self.project_entry = tk.Entry(self.field, textvariable=self.project_name_var,
                                          font=(FONT, fs(15)), relief='flat', bd=0,
                                          highlightthickness=0, insertwidth=px(2))
            self._t(self.project_entry, 'surface', 'fg')
            self.project_entry.configure(insertbackground=p['fg'])
            self.project_entry.pack(fill='both', expand=True, padx=px(10))
            self.project_entry.bind('<FocusIn>', lambda e: self._style_entry())
            self.project_entry.bind('<FocusOut>', lambda e: self._style_entry())
            self.project_name_var.trace_add('write', lambda *a: self._style_entry())
            self._style_entry()

            head = tk.Frame(wrap)
            self._t(head, 'bg')
            head.pack(fill='x', pady=(px(14), px(8)))
            self.lbl_folders = tk.Label(head, text='素材文件夹', font=(FONT, fs(13), 'bold'))
            self._t(self.lbl_folders, 'bg', 'fg')
            self.lbl_folders.pack(side='left')
            self.count_label = tk.Label(head, text='0 个目录', font=(FONT, fs(12)))
            self._t(self.count_label, 'bg', 'muted')
            self.count_label.pack(side='right')

            self.drop = DropZone(wrap, self, self._add_folder)
            self.drop.pack(fill='x')
            self._restylers.append(self.drop)
            self.drop.bind('<Configure>', self._resize_drop)

            # 目录列表：占满"拖放区"与"报告模式"之间的剩余高度（拉伸窗口时只长这里）
            self.list_wrap = tk.Frame(wrap, height=px(120))
            self._t(self.list_wrap, 'bg')
            self.list_wrap.pack_propagate(False)
            self.list_canvas = tk.Canvas(self.list_wrap, bd=0, highlightthickness=0)
            self._t(self.list_canvas, 'bg')
            self.list_canvas.pack(side='left', fill='both', expand=True)
            self.list_inner = tk.Frame(self.list_canvas)
            self._t(self.list_inner, 'bg')
            self._list_win = self.list_canvas.create_window((0, 0), window=self.list_inner, anchor='nw')
            self.list_inner.bind('<Configure>', lambda e: self._refresh_list_scroll())
            self.list_canvas.bind('<Configure>', lambda e: (
                self.list_canvas.itemconfig(self._list_win, width=e.width),
                self._refresh_list_scroll()))
            self.list_canvas.bind('<MouseWheel>', self._on_wheel)
            self.list_inner.bind('<MouseWheel>', self._on_wheel)

            self.empty_label = tk.Label(self.list_inner, text='等待添加素材文件夹', font=(FONT, fs(13)))
            self._t(self.empty_label, 'bg', 'muted')
            self.empty_label.pack(pady=(px(18), 0))

            # 底部固定区（从下往上：状态行 → 模式卡 → 模式标题）
            self.status = tk.Frame(wrap, height=px(24))
            self._t(self.status, 'bg')
            self.status.pack_propagate(False)
            self.status.pack(side='bottom', fill='x', pady=(px(8), 0))
            self.dot = tk.Canvas(self.status, width=px(9), height=px(9), bd=0, highlightthickness=0)
            self._t(self.dot, 'bg')
            self.dot.pack(side='left', pady=px(7))
            self.status_label = tk.Label(self.status, text='等待添加素材', font=(FONT, fs(12)))
            self._t(self.status_label, 'bg', 'muted')
            self.log_btn = tk.Canvas(self.status, width=px(96), height=px(24), bd=0, highlightthickness=0,
                                     cursor=HAND_CURSOR)
            self._t(self.log_btn, 'bg')
            self.log_btn.pack(side='right')
            self.log_btn.bind('<Button-1>', lambda e: self._show_log())
            self.update_btn = tk.Label(self.status, text='新版本', cursor=HAND_CURSOR,
                                       font=(FONT, fs(12), 'bold'), bd=0, highlightthickness=0)
            self._t(self.update_btn, 'bg', 'accent')
            self.update_btn.bind('<Button-1>', self._show_update)
            self.status_label.pack(side='left', padx=(px(7), 0))

            self.modes = tk.Frame(wrap)
            self._t(self.modes, 'bg')
            self.modes.pack(side='bottom', fill='x')
            self.cards = {}
            for i, (value, title, sub) in enumerate((
                    ('simple', '缩略图模式', '三帧 · 核心参数'),
                    ('detailed', '参数模式', '单帧 · 详细参数'))):
                card = ModeCard(self.modes, self, title, sub, value, self._pick_mode)
                card.pack(side='left', padx=(0, px(10)) if i == 0 else 0)
                self.cards[value] = card
                self._restylers.append(card)

            # 最后 pack 的底部元素在最上方：标签要在卡片之上
            mode_header = tk.Frame(wrap, height=px(23))
            self._t(mode_header, 'bg')
            mode_header.pack(side='bottom', fill='x', pady=(0, px(5)))
            mode_header.pack_propagate(False)
            self.lbl_mode = tk.Label(mode_header, text='报告模式', font=(FONT, fs(13), 'bold'), anchor='w')
            self._t(self.lbl_mode, 'bg', 'fg')
            self.lbl_mode.pack(side='left')
            self.info_btn = tk.Canvas(mode_header, width=px(24), height=px(23), bd=0, highlightthickness=0,
                                      cursor=HAND_CURSOR)
            self.info_btn.pack(side='left', fill='y')
            self.info_btn.bind('<Configure>', self._draw_info_icon)
            self._t(self.info_btn, 'bg')
            self.info_btn.bind('<Button-1>', lambda e: self._show_info())

            self.list_wrap.pack(side='top', fill='both', expand=True, pady=(px(8), px(8)))

            self._resize_drop()
            self._draw_info_icon()
            self._draw_log_icon()
            self._draw_dot()
            self._draw_dest_icon()

        def _resize_drop(self, _e=None):
            w = max(200, self.drop.winfo_width())
            self.drop.configure(width=w)
            self.drop.delete('all')
            self.drop._draw()

        def _style_entry(self):
            """占位文案用灰色，真实输入用主文字色"""
            p = self.palette
            try:
                focused = self.focus_get() is self.project_entry
            except Exception:
                focused = False
            placeholder = self.project_name_var.get().strip() == '未命名项目'
            self.project_entry.configure(fg=p['muted'] if (placeholder and not focused) else p['fg'])
            self.field.configure(highlightbackground=p['accent'] if focused else p['rule'])

        def _draw_info_icon(self, _event=None):
            # 点击区域占满标题行，图形按实际画布中心绘制，避免缩放取整造成偏移。
            c = self.info_btn
            c.delete('all')
            x, y = c.winfo_width() / 2, c.winfo_height() / 2
            if min(x, y) <= 1:
                return
            color = self.palette['muted']
            if sys.platform == 'win32':
                size = px(14)
                win_support.draw_symbol(c, 'info', round(x-size/2), round(y-size/2),
                                        size, size, color)
                return
            r = 6.25 * scale
            c.create_oval(x-r, y-r, x+r, y+r, outline=color, width=max(1, 1.1*scale))
            c.create_line(x, y-3.0*scale, x, y+0.5*scale, fill=color,
                          width=max(1, 1.45*scale), capstyle='round')
            dot, d = y+2.9*scale, 0.86*scale
            c.create_oval(x-d, dot-d, x+d, dot+d, fill=color, outline='')

        def _draw_log_icon(self):
            p = self.palette
            c = self.log_btn
            c.delete('all')
            c.configure(width=px(96))
            for i, y in enumerate((6, 11, 16)):
                c.create_line(px(14), px(y), px(28 if i == 2 else 24), px(y), fill=p['muted'], width=px(1.5))
            c.create_text(px(32), px(12), text='运行日志', anchor='w', font=(FONT, fs(12)), fill=p['muted'])

        def _draw_dot(self):
            p = self.palette
            c = self.dot
            c.delete('all')
            color = p['accent'] if self.folders else p['muted']
            c.create_oval(1, 1, px(8), px(8), fill=color, outline='')

        def _draw_dest_icon(self):
            p = self.palette
            c = self.dest_icon
            c.delete('all')
            screen_icon(c, 1, px(2), px(16), p['muted'])

        def _update_count(self):
            n = len(self.folders)
            self.count_label.config(text=f'{n} 个目录')
            if self._generating:
                return
            if n:
                self.status_label.config(text=f'已添加 {n} 个文件夹')
            else:
                self.status_label.config(text='等待添加素材')
            self._draw_dot()
            if n:
                self.empty_label.pack_forget()
            elif not self.empty_label.winfo_ismapped():
                self.empty_label.pack(pady=(px(18), 0))
            self.generate_btn.set_state('normal' if n else 'disabled')

        # ---------- 交互 ----------
        def _ensure_window_active(self):
            try:
                self.lift()
                self.focus_force()
            except tk.TclError:
                pass

        def _reactivate(self):
            try:
                self.lift()
                self.focus_force()
            except tk.TclError:
                pass

        def _on_wheel(self, e):
            delta = e.delta
            step = int(-delta / 1.2) if sys.platform == 'darwin' else int(-delta / 120)
            self.list_canvas.yview_scroll(step, 'units')

        def _add_folder(self):
            if self._locked:
                return
            folder = filedialog.askdirectory(title='选择素材根文件夹')
            self.after(30, self._reactivate)
            if folder:
                self._add_folder_path(folder)

        def _add_folder_path(self, path: str):
            if self._locked:
                return
            if sys.platform == 'win32':
                path = os.path.normpath(path)
            norm = os.path.normcase(os.path.abspath(path))
            if norm in [os.path.normcase(os.path.abspath(f)) for f in self.folders]:
                return
            if not os.path.isdir(path):
                return
            self.folders.append(path)
            row = FolderRow(self.list_inner, self, path, self._delete_folder,
                            width=max(300, self.list_canvas.winfo_width()))
            row.pack(fill='x')
            self._rows.append(row)
            if self.project_name_var.get() == '未命名项目':
                name = os.path.basename(path.rstrip('/\\'))
                if name:
                    self.project_name_var.set(name)
            self._update_count()
            self.update_idletasks()
            self._refresh_list_scroll(to_bottom=True)

        def _delete_folder(self, path: str):
            if self._locked:
                return
            try:
                idx = self.folders.index(path)
            except ValueError:
                return
            self.folders.pop(idx)
            row = self._rows.pop(idx)
            row.destroy()
            self._update_count()
            self.update_idletasks()
            self._refresh_list_scroll()   # 删到不足一屏时回顶，保证剩下的行都可见

        def _refresh_list_scroll(self, to_bottom=False):
            """重算 scrollregion；内容不超过一屏时回顶，避免「删完看起来是空的」（V72 修正）"""
            bbox = self.list_canvas.bbox('all')
            if not bbox:
                return
            self.list_canvas.configure(scrollregion=bbox)
            content_h = bbox[3] - bbox[1]
            view_h = self.list_canvas.winfo_height()
            if content_h <= view_h + 1:
                self.list_canvas.yview_moveto(0)
            elif to_bottom:
                self.list_canvas.yview_moveto(1.0)

        def _on_drop(self, event):
            if self._locked:
                return
            for p in self.tk.splitlist(event.data):
                p = p.strip('{}')
                if os.path.isdir(p):
                    self._add_folder_path(p)

        def _pick_mode(self, value):
            if self._generating:
                return
            self.report_mode_var.set(value)
            self._apply_mode_selection()

        def _apply_mode_selection(self):
            cur = self.report_mode_var.get()
            for value, card in self.cards.items():
                card.set_selected(value == cur)

        # ---------- 生成 ----------
        def _on_generate(self):
            if self._generating:
                return
            if not self.folders:
                messagebox.showwarning('提示', '请先添加素材文件夹')
                return
            project_name = self.project_name_var.get().strip() or '未命名项目'
            if sys.platform == 'win32' and re.search(r'[<>:"/\\|?*\x00-\x1f]', project_name):
                messagebox.showwarning('项目名称', '项目名称包含 Windows 文件名不允许的字符，请修改后再生成。')
                return
            mode_name = '参数模式' if self.report_mode_var.get() != 'simple' else '缩略图模式'
            out_dir = win_support.desktop() if sys.platform == 'win32' else os.path.expanduser('~/Desktop')
            if not os.path.isdir(out_dir):
                out_dir = os.path.expanduser('~')
            if not os.path.isdir(out_dir) or not os.access(out_dir, os.W_OK):
                self._start_log(mode_name)
                self._append_log(Diagnostic('【检查】报告输出位置不存在或不可写'))
                self._save_history()
                messagebox.showerror('无法保存', f'输出目录不存在或没有写入权限：\n{out_dir}')
                return
            base_name = (f"{project_name}_{mode_name}_素材报告_"
                         f"{datetime.datetime.now().strftime('%Y%m%d_%H%M')}")
            output_path = os.path.join(out_dir, base_name + '.pdf')
            seq = 2
            while os.path.exists(output_path):
                output_path = os.path.join(out_dir, f"{base_name}_{seq}.pdf")
                seq += 1
            try:
                get_binary_path('ffmpeg.exe' if sys.platform == 'win32' else 'ffmpeg')
                get_binary_path('ffprobe.exe' if sys.platform == 'win32' else 'ffprobe')
            except FileNotFoundError as e:
                self._start_log(mode_name)
                self._append_log(Diagnostic('【检查】找不到 FFmpeg 或 FFprobe'))
                self._save_history()
                messagebox.showerror('缺少依赖', str(e))
                return

            if self.worker_thread and self.worker_thread.is_alive():
                self.cancel_flag.set()
                self.worker_thread.join(timeout=2)

            while not self.progress_queue.empty():
                try:
                    self.progress_queue.get_nowait()
                except queue.Empty:
                    break

            self.cancel_flag = threading.Event()
            self._start_log(mode_name)
            self._append_log(f'开始生成 · {mode_name} · {len(self.folders)} 个文件夹')
            self._save_history()
            self._enter_generating()
            report_mode = self.report_mode_var.get()
            self.processor = ReportProcessor(self.progress_queue, self.cancel_flag)
            self.worker_thread = threading.Thread(
                target=self.processor.process,
                args=(self.folders.copy(), output_path, project_name, True, False, report_mode),
                daemon=True)
            self.worker_thread.start()

        def _enter_generating(self):
            self._generating = True
            self._set_locked(True)      # 生成期间冻结来源列表（本次已拷贝到副本，界面也不许改）
            self.generate_btn.set_state('disabled')
            self._set_meter(0)
            self.dest.pack_forget()
            self.generate_btn.pack_forget()
            self.meter.pack(side='left', fill='both', expand=True, pady=px(17))
            self.cancel_btn.pack(side='right', pady=px(17))
            self.status_label.config(text='正在生成报告…')
            self.after(20, self._draw_meter)

        def _leave_generating(self):
            self._generating = False
            self._set_locked(False)
            self.meter.pack_forget()
            self.cancel_btn.pack_forget()
            self.dest.pack(side='left', pady=px(27))
            self.generate_btn.pack(side='right', pady=px(17))
            self.generate_btn.set_state('normal' if self.folders else 'disabled')
            self._draw_dot()

        def _set_locked(self, locked):
            """锁定/解锁"来源"编辑：拖放区、目录移除、模式卡、项目名"""
            self._locked = locked
            try:
                self.drop.set_enabled(not locked)
            except Exception:
                pass
            for row in self._rows:
                try:
                    row.set_locked(locked)
                except Exception:
                    pass
            for card in self.cards.values():
                try:
                    card.set_locked(locked)
                except Exception:
                    pass
            try:
                self.project_entry.configure(state='disabled' if locked else 'normal')
            except Exception:
                pass
            self._style_entry()

        def _set_meter(self, pct):
            self._meter_value = max(0, min(100, int(pct)))
            self.meter_pct.config(text=f'{self._meter_value}%')
            self._draw_meter()

        def _draw_meter(self):
            p = self.palette
            c = self.meter_bar
            c.delete('all')
            w = max(1, c.winfo_width())
            rr(c, 0, 0, w, px(6), px(3), fill=p['soft'], outline='')
            fill_w = max(0, int(w * self._meter_value / 100))
            if fill_w > 3:
                rr(c, 0, 0, fill_w, px(6), px(3), fill=p['accent'], outline='')

        def _on_cancel(self):
            self.cancel_flag.set()
            self.status_label.config(text='正在取消…')
            self.meter_label.config(text='正在取消…')

        def _poll_progress(self):
            try:
                while not self.progress_queue.empty():
                    msg = self.progress_queue.get_nowait()
                    if msg[0] == 'progress_pct':
                        self._set_meter(msg[1])
                        self.status_label.config(text=f'进度 {msg[1]}%')
                    elif msg[0] == 'log':
                        self._append_log(msg[1])
                    elif msg[0] == 'done':
                        self._on_done(msg[1])
                    elif msg[0] == 'error':
                        self._on_error(msg[1])
            except queue.Empty:
                pass
            self._save_history()
            self.after(100, self._poll_progress)

        def _save_history(self):
            old = self._history.unavailable
            self._history.save()
            if (old != self._history.unavailable and self._log_win is not None
                    and self._log_win.winfo_exists()):
                self._log_win.update_hint()

        def _start_log(self, mode):
            self._history.start(mode)
            if self._log_win is not None and self._log_win.winfo_exists():
                self._log_win.refresh()

        def _append_log(self, text: str):
            if not self._history.runs:
                return
            ts = datetime.datetime.now().strftime('%H:%M:%S')
            line = f'[{ts}] {text}'
            if not isinstance(text, Diagnostic):
                line = _feedback_line(line)
            self._history.append(line)
            if (self._log_win is not None and self._log_win.winfo_exists()
                    and self._history.selected is self._history.runs[0]):
                txt = self._log_win._text
                follow = txt.yview()[1] >= 0.999
                txt.config(state='normal')
                txt.insert('end', line + '\n')
                if follow:
                    txt.see('end')
                txt.config(state='disabled')


        def _on_done(self, pdf_path: str):
            self._leave_generating()
            self._set_meter(100)
            self.status_label.config(text='报告已生成')
            self.generate_btn.set_state('normal')
            self._append_log('已保存:')
            self._save_history()
            self.after(10, lambda: self._show_success(pdf_path))

        def _on_error(self, msg: str):
            self._leave_generating()
            if msg == '已取消':
                self._append_log('已取消')
                self._save_history()
                self.status_label.config(text='已取消')
                self._set_meter(0)
            else:
                self.status_label.config(text=f'出错: {msg}')
                self._append_log(f'错误: {msg}')
                self._save_history()
                messagebox.showerror('错误', msg)
            self.generate_btn.set_state('normal' if self.folders else 'disabled')

        # ---------- 弹窗 ----------
        def _place_center(self, win, w, h):
            win.update_idletasks()
            x = self.winfo_rootx() + (self.winfo_width() - w) // 2
            y = self.winfo_rooty() + max(40, (self.winfo_height() - h) // 2)
            win.geometry(f'{w}x{h}+{x}+{y}')

        def _show_success(self, pdf_path: str):
            p = self.palette
            win = tk.Toplevel(self)
            win.withdraw()
            win.title('生成成功')
            win.configure(bg=p['surface'])
            win.resizable(False, False)
            win.transient(self)
            try:
                win.tk.call('::tk::unsupported::MacWindowStyle', 'style', win._w, 'help', 'noActivates')
            except Exception:
                pass

            body = tk.Frame(win, bg=p['surface'])
            body.pack(fill='both', expand=True, padx=px(24), pady=px(20))

            mark = tk.Canvas(body, width=px(45), height=px(45), bg=p['surface'], bd=0, highlightthickness=0)
            mark.pack(pady=(0, px(10)))
            mark.create_oval(1, 1, px(44), px(44), fill=p['tint'], outline='')
            tick_icon(mark, px(22.5), px(23), px(11), p['accent'])

            tk.Label(body, text='报告已生成', font=(FONT, fs(18), 'bold'),
                     bg=p['surface'], fg=p['fg']).pack()
            display_file = os.path.basename(pdf_path)
            if sys.platform == 'win32':
                # 仅在弹窗中换行，避免混排时把扩展名裁掉。
                display_file = display_file.replace('_素材报告_', '_素材报告_\n', 1)
            tk.Label(body, text=display_file, font=(FONT, fs(12)),
                     bg=p['surface'], fg=p['muted'], wraplength=px(320),
                     justify='center').pack(pady=(px(7), px(18)), fill='x' if sys.platform == 'win32' else 'none')

            btns = tk.Frame(body, bg=p['surface'])
            btns.pack()

            def open_report():
                win.destroy()
                if sys.platform == 'darwin':
                    subprocess.Popen(['open', pdf_path])
                elif sys.platform == 'win32':
                    os.startfile(pdf_path)
                else:
                    subprocess.Popen(['xdg-open', pdf_path])

            def open_folder():
                d = os.path.dirname(pdf_path)
                win.destroy()
                if sys.platform == 'darwin':
                    subprocess.Popen(['open', d])
                elif sys.platform == 'win32':
                    os.startfile(d)
                else:
                    subprocess.Popen(['xdg-open', d])

            b1 = UiButton(btns, self, '关闭', win.destroy, kind='ghost', width=76, height=36, font_size=13)
            b1.configure(bg=p['surface'])
            b1.pack(side='left', padx=(0, px(8)))
            b2 = UiButton(btns, self, '打开文件夹', open_folder, kind='ghost', width=108, height=36, font_size=13)
            b2.configure(bg=p['surface'])
            b2.pack(side='left', padx=(0, px(8)))
            b3 = UiButton(btns, self, '打开报告', open_report, kind='primary', width=108, height=36, font_size=13)
            b3.configure(bg=p['surface'])
            b3.pack(side='left')

            win.update_idletasks()
            w = max(px(386), body.winfo_reqwidth() + px(48))
            h = body.winfo_reqheight() + px(40)
            self._place_center(win, w, h)
            win.deiconify()
            win.lift()
            try:
                win.grab_set()
            except tk.TclError:
                pass

        def _start_updates(self):
            result = queue.Queue()

            def worker():
                try:
                    import dz_updates
                    notice = dz_updates.check(os.path.dirname(_history_path()), APP_VERSION)
                except Exception:
                    notice = None
                result.put(notice)

            def receive():
                try:
                    release = result.get_nowait()
                except queue.Empty:
                    self.after(350, receive)
                    return
                if release:
                    self._release = release
                    self.update_btn.pack(side='right', before=self.status_label, padx=px(8))

            threading.Thread(target=worker, name='version-check', daemon=True).start()
            self.after(350, receive)

        def _show_update(self, event=None):
            import dz_updates
            import webbrowser
            if self._update_win is not None and self._update_win.winfo_exists():
                self._update_win.deiconify()
                self._update_win.lift()
                return
            p = self.palette
            win = self._update_win = tk.Toplevel(self)
            win.withdraw()
            win.title('新版本')
            win.configure(bg=p['surface'])
            win.transient(self)
            win.resizable(False, False)
            body = tk.Frame(win, bg=p['surface'])
            body.pack(fill='both', expand=True, padx=px(24), pady=px(22))

            def line(text, size=13, role='fg'):
                tk.Label(body, text=text, justify='left', wraplength=px(350), bg=p['surface'],
                         fg=p[role], font=(FONT, fs(size))).pack(anchor='w', pady=px(4))

            line('盯帧 V' + self._release['version'], 20, 'accent')
            line('当前版本 ' + APP_DISPLAY_VERSION, 12, 'muted')
            for change in self._release['changes']:
                line('•  ' + change)
            line('前往官网后可手动下载，不会自动安装。', 12, 'muted')
            row = tk.Frame(body, bg=p['surface'])
            row.pack(fill='x', pady=(px(14), 0))
            UiButton(row, self, '前往下载', lambda: webbrowser.open(dz_updates.page()),
                     kind='primary', width=112, height=36, font_size=13).pack(side='right')
            UiButton(row, self, '关闭', win.destroy, kind='ghost', width=80, height=36,
                     font_size=13).pack(side='right', padx=px(10))
            win.update_idletasks()
            self._place_center(win, px(408), body.winfo_reqheight() + px(46))
            win.deiconify()
            win.lift()

        def _show_info(self):
            if self._info_win is not None and self._info_win.winfo_exists():
                self._info_win.lift()
                return
            p = self.palette
            win = tk.Toplevel(self)
            win.withdraw()
            win.title('说明')
            win.configure(bg=p['surface'])
            win.resizable(False, False)
            win.transient(self)
            body = tk.Frame(win, bg=p['surface'])
            body.pack(fill='both', expand=True, padx=px(24), pady=px(20))
            tk.Label(body, text='报告模式', font=(FONT, fs(16), 'bold'),
                     bg=p['surface'], fg=p['fg']).pack(anchor='w')
            tk.Label(body, justify='left', wraplength=px(300), font=(FONT, fs(12)),
                     bg=p['surface'], fg=p['muted'],
                     text='缩略图模式：每条素材展示头 / 中 / 尾三帧 + 核心参数，适合快速回看当天拍摄。\n\n'
                          '参数模式：每条素材展示 1 张缩略图 + 详细技术参数，适合后期核对。\n\n'
                          '两种模式生成的都是同一份 PDF 报告，只是版式不同。'
                          '\n\n启动时会联网检查版本，每天成功一次。素材、报告和运行日志均不会上传。'
                     ).pack(anchor='w', pady=(px(10), px(18)))
            UiButton(body, self, '关闭', win.destroy, kind='ghost', width=88, height=36,
                     font_size=13).pack(anchor='e')
            self._info_win = win
            win.update_idletasks()
            self._place_center(win, px(352), body.winfo_reqheight() + px(40))
            win.deiconify()
            win.lift()

        def _show_log(self):
            if self._log_win is not None and self._log_win.winfo_exists():
                self._log_win.deiconify()
                self._log_win.lift()
                return
            p = self.palette
            win = tk.Toplevel(self)
            win.withdraw()
            win.title('运行日志')
            win.configure(bg=p['bg'])
            win.transient(self)
            win.minsize(px(504), px(378))
            win.bind('<Escape>', lambda _e: win.destroy())
            status = tk.StringVar(win, value='')
            history = self._history

            def copy_email(_event=None):
                try:
                    self.clipboard_clear()
                    self.clipboard_append(FEEDBACK_EMAIL)
                    status.set('邮箱地址已复制')
                except tk.TclError:
                    status.set('复制失败，请手动填写左下角的邮箱地址。')

            def export():
                run = history.selected
                if run is None:
                    return
                text = _feedback_text(run)
                folder = win_support.desktop() if sys.platform == 'win32' else os.path.expanduser('~/Desktop')
                try:
                    path = _write_feedback(folder, text)
                    status.set('已存到桌面：' + os.path.basename(path))
                except OSError:
                    folder = filedialog.askdirectory(parent=win, title='无法写入桌面，请选择其他文件夹')
                    if not folder:
                        status.set('已取消导出')
                        return
                    try:
                        path = _write_feedback(folder, text)
                        status.set('已存入所选文件夹：' + os.path.basename(path))
                    except OSError:
                        status.set('保存失败，请检查文件夹权限和可用空间。')

            tabs = tk.Frame(win, bg=p['bg'])
            tabs.pack(fill='x', padx=px(16), pady=(px(14), px(8)))
            footer = tk.Frame(win, bg=p['bg'])
            footer.pack(side='bottom', fill='x', padx=px(16), pady=(0, px(14)))
            help_text = ('日志用于向作者反馈 Bug，已隐藏素材名和路径。本机保留最近 5 次，退出后可回看。\n'
                         '若结果有误、生成过慢或遇到 Bug，请点「导出 MD」，将文件发到下方邮箱。')
            help_label = tk.Label(footer, text=help_text, font=(FONT, fs(12)), fg=p['muted'],
                                  bg=p['bg'], anchor='w', justify='left', wraplength=px(550),
                                  padx=0, pady=0)
            def update_hint():
                if history.unavailable:
                    help_label.configure(text='本机历史暂时无法读写，请在退出前导出需要的日志。\n'
                                         '已隐藏素材名和路径。反馈问题请将 MD 文件发到下方邮箱。',
                                         fg=p['danger'])
                else:
                    help_label.configure(text=help_text, fg=p['muted'])
            win.update_hint = update_hint
            update_hint()
            help_label.pack(fill='x')
            help_label.bind('<Configure>', lambda e: help_label.configure(wraplength=max(1, e.width-2)))
            tk.Label(footer, textvariable=status, font=(FONT, fs(12)), fg=p['accent'],
                     bg=p['bg'], anchor='w', padx=0, pady=0).pack(fill='x', pady=px(4))
            bar = tk.Frame(footer, bg=p['bg'])
            bar.pack(fill='x')
            email = tk.Label(bar, text=FEEDBACK_EMAIL, cursor=HAND_CURSOR, fg=p['accent'],
                             bg=p['bg'], font=(FONT, fs(13), 'bold'), padx=0, pady=0)
            email.pack(side='left')
            email.bind('<Button-1>', copy_email)
            save_btn = UiButton(bar, self, '导出 MD', export, width=90, height=34, font_size=13)
            save_btn.pack(side='right')
            UiButton(bar, self, '复制邮箱地址', copy_email, kind='ghost', width=112,
                     height=34, font_size=13).pack(side='right', padx=px(8))
            UiButton(bar, self, '关闭', win.destroy, kind='ghost', width=56,
                     height=34, font_size=13).pack(side='right')

            frame = tk.Frame(win, bg=p['bg'])
            frame.pack(fill='both', expand=True, padx=px(16), pady=(0, px(10)))
            txt = tk.Text(frame, font=(MONO, fs(12)), bg=p['surface'], fg=p['fg'],
                          relief='flat', bd=0, highlightthickness=1,
                          highlightbackground=p['rule'], wrap='char', padx=px(10), pady=px(8))
            scroll = tk.Scrollbar(frame, command=txt.yview)
            txt.configure(yscrollcommand=scroll.set)
            scroll.pack(side='right', fill='y')
            txt.pack(side='left', fill='both', expand=True)
            win._text = txt

            def refresh(index=None):
                if index is not None:
                    history.select(index)
                status.set('')
                for tab in tabs.winfo_children():
                    tab.destroy()
                for i, run in enumerate(history.runs):
                    active = run is history.selected
                    tab = tk.Label(tabs, text=f'#{run.number} {run.mode}\n{run.started[5:16]}',
                                   font=(FONT, fs(11), 'bold' if active else 'normal'),
                                   bg=p['accent'] if active else p['soft'],
                                   fg=p['on'] if active else p['muted'], cursor=HAND_CURSOR,
                                   padx=0, pady=px(5), takefocus=True)
                    tabs.columnconfigure(i, weight=1, uniform='runs')
                    tab.grid(row=0, column=i, sticky='ew', padx=(0, px(3)))
                    for event in ('<Button-1>', '<Return>', '<space>'):
                        tab.bind(event, lambda e, pos=i: refresh(pos))
                run = history.selected
                save_btn.set_state('normal' if run else 'disabled')
                txt.config(state='normal')
                txt.delete('1.0', 'end')
                txt.insert('end', f'{run.started} · {run.mode}\n' + '\n'.join(run.lines) + '\n' if run else
                           '暂无日志。生成报告后，可在这里查看最近 5 次的处理详情。')
                txt.see('end')
                txt.config(state='disabled')

            win.refresh = refresh
            self._log_win = win
            refresh()
            self._place_center(win, min(px(604), self.winfo_screenwidth()-32), px(448))
            win.deiconify()
            win.lift()


    app = App()
    app.mainloop()


# ============================================================
# Section 10: 入口点
# ============================================================

def _run_selftest(paths: List[str], out_path: str) -> int:
    """诊断入口（`--selftest <文件或目录…>`）：不进 GUI，直接跑元数据提取并写出结果。

    用途：确认**打包后的 .app** 里各引擎是否可用（ffprobe / MediaInfo / 边车 XML），
    排查"源码跑正常、打包后某字段未知"这类只在冻结环境出现的问题。
    传目录时会**按正式流程并行提取**（同样 8 线程），用于复现并行/冻结环境下的问题。
    """
    ex = MetadataExtractor()
    lines = [f"APP_VERSION={APP_VERSION}  frozen={getattr(sys, 'frozen', False)}",
             f"pymediainfo 可用: {DualEngineVerifier().available}"]
    try:
        from PIL import ImageTk  # noqa: F401
        _tkimg = "可用"
    except Exception as _e:
        _tkimg = f"不可用（{_e}）"
    lines.append(f"PIL.ImageTk（圆角底板）: {_tkimg}")

    targets = []
    for p in paths:
        if os.path.isdir(p):
            for dp, _, fns in os.walk(p):
                for fn in sorted(fns):
                    if not fn.startswith('._') and os.path.splitext(fn)[1].lower() in ('.mxf', '.mov', '.mp4'):
                        targets.append(os.path.join(dp, fn))
        else:
            targets.append(p)

    if len(targets) > 1:
        from concurrent.futures import ThreadPoolExecutor
        from collections import Counter
        workers = min((os.cpu_count() or 2), 8)
        with ThreadPoolExecutor(max_workers=workers) as tp:
            ms = list(tp.map(lambda p: ex.extract(p, os.path.dirname(p)), targets))
        dist = Counter(m.resolution for m in ms)
        codecs = Counter((m.codec_display or '(空)') for m in ms)
        lines.append(f"并行提取 {len(ms)} 个（{workers} 线程）")
        lines.append(f"  分辨率分布: {dist.most_common(6)}")
        lines.append(f"  编码分布:   {codecs.most_common(4)}")
        bad = [m.filename for m in ms if m.resolution in ('未知', '', '—')]
        lines.append(f"  仍未知/空: {len(bad)} 个 {bad[:5]}")
        if MetadataExtractor.mediainfo_errors:
            for _e in dict.fromkeys(MetadataExtractor.mediainfo_errors):
                lines.append(f"  MediaInfo 兜底失败: {_e}")
    else:
        for p in targets:
            try:
                m = ex.extract(p, os.path.dirname(p))
                lines.append(f"{os.path.basename(p)}\t分辨率={m.resolution}\t编码={m.codec_display or '(空)'}"
                             f"\t帧率={m.frame_rate_str}\t声道={m.total_channels}")
            except Exception as e:
                lines.append(f"{os.path.basename(p)}\t提取异常: {e!r}")
    text = "\n".join(lines)
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    except OSError:
        pass
    print(text)
    return 0


def main():
    # 诊断模式：--selftest <文件…> [--selftest-out=<路径>]
    if '--selftest' in sys.argv:
        args = sys.argv[sys.argv.index('--selftest') + 1:]
        out = next((a.split('=', 1)[1] for a in args if a.startswith('--selftest-out=')),
                   os.path.join(tempfile.gettempdir(), 'dit_selftest.txt'))
        files = [a for a in args if not a.startswith('--')]
        sys.exit(_run_selftest(files, out))
    # 启动 GUI
    run_gui()


if __name__ == '__main__':
    main()
