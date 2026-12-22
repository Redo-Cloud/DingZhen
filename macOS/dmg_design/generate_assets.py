#!/usr/bin/env python3
"""盯帧·素材总览报告工具 - DMG 视觉设计资产生成

产出（都在 dmg_design/ 下）：
  app_icon.icns        从 app_icon_source.png 生成应用及挂载卷图标
  app_icon_512.png     512px 预览
  .bg.tiff             700×476 pt，含 1× 和 2× 图层

用法：.venv/bin/python dmg_design/generate_assets.py
改设计后重跑本脚本即可，build_mac.sh 会取用这里的产物。
"""
import os
import shutil
import sys
import subprocess
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))


def make_icon():
    source = os.path.join(HERE, "app_icon_source.png")
    with Image.open(source) as master:
        if master.width != master.height or master.width < 1024:
            raise ValueError("图标源文件必须是至少 1024 像素的正方形")
    for size in (512, 1024):
        output = os.path.join(HERE, f"app_icon_{size}.png")
        subprocess.run(["sips", "-Z", str(size), source, "--out", output],
                       stdout=subprocess.DEVNULL, check=True)

    iconset = os.path.join(HERE, "app_icon.iconset")
    os.makedirs(iconset, exist_ok=True)
    mapping = {
        "icon_16x16.png": 16, "icon_16x16@2x.png": 32,
        "icon_32x32.png": 32, "icon_32x32@2x.png": 64,
        "icon_128x128.png": 128, "icon_128x128@2x.png": 256,
        "icon_256x256.png": 256, "icon_256x256@2x.png": 512,
        "icon_512x512.png": 512, "icon_512x512@2x.png": 1024,
    }
    for name, size in mapping.items():
        output = os.path.join(iconset, name)
        if size in (512, 1024):
            shutil.copyfile(os.path.join(HERE, f"app_icon_{size}.png"), output)
        else:
            subprocess.run(["sips", "-Z", str(size), source, "--out", output],
                           stdout=subprocess.DEVNULL, check=True)
    icns = os.path.join(HERE, "app_icon.icns")
    subprocess.run(["iconutil", "-c", "icns", iconset, "-o", icns], check=True)
    print("✅", icns)
    print("✅", os.path.join(HERE, "app_icon_512.png"))


def build_background():
    # 保留每个分辨率各自的 DPI，两层的逻辑尺寸必须相同。
    sys.path.insert(0, os.path.dirname(HERE))
    from main import APP_NAME, APP_DISPLAY_VERSION
    out = os.path.join(HERE, ".bg.tiff")
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run(["swift", os.path.join(HERE, "render_background.swift"), temp, APP_NAME, APP_DISPLAY_VERSION], check=True)
        layers = [os.path.join(temp, f"bg-{i}.tiff") for i in (1, 2)]
        subprocess.run(["tiffutil", "-catnosizecheck", *layers, "-out", out], check=True)
    with Image.open(out) as bg:
        if bg.n_frames != 2:
            raise ValueError("安装背景必须同时包含标准和 Retina 图层")
        for i in (1, 2):
            bg.seek(i - 1)
            if bg.size != (700*i, 476*i) or bg.info["dpi"] != (72*i, 72*i):
                raise ValueError(f"第 {i} 层分辨率不匹配")
    print("✅", out)


if __name__ == "__main__":
    if "--background-only" not in sys.argv:
        make_icon()
    build_background()
