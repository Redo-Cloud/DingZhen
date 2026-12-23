#!/usr/bin/env python3
"""使用 B2 静态母版的已批准导出，不从历史预览图反推图标。"""
import hashlib
from pathlib import Path
import os
import shutil
import sys
import subprocess
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))


ROOT = Path(HERE)
KIT = ROOT / 'B2'
MASTER_SHA256 = 'd901a569f07471ec4dacf34f7985ad8ecc979f3148a1a3e4f39be11cf7db1688'
EXPORTS = {
    'app_icon_source.png': 'DingZhen-B2-2048.png',
    'app_icon_512.png': 'DingZhen-B2-512.png',
    'app_icon_1024.png': 'DingZhen-B2-1024.png',
    'app_icon.icns': 'DingZhen.icns',
}


def check_kit():
    hashes = {}
    for row in (KIT / 'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
        digest, name = row.split('  ', 1)
        hashes[name] = digest
    if hashes.get('DingZhen-B2.svg') != MASTER_SHA256:
        raise ValueError('B2 静态母版版本不符')
    for name in ('DingZhen-B2.svg', 'parameters.json', *EXPORTS.values()):
        if hashlib.sha256((KIT / name).read_bytes()).hexdigest() != hashes[name]:
            raise ValueError(f'B2 资源校验失败 {name}')


def make_icon():
    check_kit()
    for name, source in EXPORTS.items():
        shutil.copyfile(KIT / source, ROOT / name)
    # 直接拆出定稿 ICNS 各档，保持与应用打包文件一致。
    with tempfile.TemporaryDirectory() as temp:
        iconset = Path(temp) / 'B2.iconset'
        subprocess.run(['iconutil', '-c', 'iconset', KIT / 'DingZhen.icns', '-o', iconset],
                       check=True)
        target = ROOT / 'app_icon.iconset'
        target.mkdir(exist_ok=True)
        for img in iconset.glob('*.png'):
            shutil.copyfile(img, target / img.name)


def build_background():
    check_kit()
    for name, source in EXPORTS.items():
        if (ROOT / name).read_bytes() != (KIT / source).read_bytes():
            raise ValueError(f'图标与定稿不一致 {name}，请先重新生成图标')
    # 保留每个分辨率各自的 DPI，两层的逻辑尺寸必须相同。
    sys.path.insert(0, os.path.dirname(HERE))
    from main import APP_NAME, APP_DISPLAY_VERSION
    out = os.path.join(HERE, ".bg.tiff")
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run(["swift", os.path.join(HERE, "render_background.swift"), temp, APP_NAME, APP_DISPLAY_VERSION, str(ROOT / "app_icon_512.png")], check=True)
        layers = [os.path.join(temp, f"bg-{i}.tiff") for i in (1, 2)]
        subprocess.run(["tiffutil", "-catnosizecheck", *layers, "-out", out], check=True)
    with Image.open(out) as bg:
        if bg.n_frames != 2:
            raise ValueError("安装背景必须同时包含标准和 Retina 图层")
        for i in (1, 2):
            bg.seek(i - 1)
            if bg.size != (700*i, 476*i) or bg.info["dpi"] != (72*i, 72*i):
                raise ValueError(f"第 {i} 层分辨率不匹配")
    subprocess.run(['sips', '-s', 'format', 'png', out, '--out', ROOT / '.bg.png'],
                   check=True, stdout=subprocess.DEVNULL)
    print("✅", out)


if __name__ == "__main__":
    if "--background-only" not in sys.argv:
        make_icon()
    if "--icons-only" not in sys.argv:
        build_background()
