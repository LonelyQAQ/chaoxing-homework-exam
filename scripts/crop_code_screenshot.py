#!/usr/bin/env python3
"""
从 VSCode 窗口截图中裁剪出纯代码区域（按编辑器背景色检测非背景 bbox）

用法:
    python scripts/crop_code_screenshot.py <raw.png> <out.png> [--x0 360 --y0 78 --x1 1300 --y1 900]

示例:
    python scripts/crop_code_screenshot.py raw_q1.png q1.png
"""

import argparse
import sys
from pathlib import Path

from PIL import Image


def parse_args():
    parser = argparse.ArgumentParser(description="裁剪 VSCode 窗口截图为纯代码图片")
    parser.add_argument("raw", help="VSCode 窗口截图路径")
    parser.add_argument("out", help="裁剪后的输出图片路径")
    parser.add_argument("--x0", type=int, default=360, help="搜索区域左边界")
    parser.add_argument("--y0", type=int, default=78, help="搜索区域上边界")
    parser.add_argument("--x1", type=int, default=1300, help="搜索区域右边界")
    parser.add_argument("--y1", type=int, default=900, help="搜索区域下边界")
    parser.add_argument("--threshold", type=int, default=45, help="RGB 差之和阈值")
    parser.add_argument("--pad-left", type=int, default=7, help="左侧留白")
    parser.add_argument("--pad-right", type=int, default=24, help="右侧留白")
    parser.add_argument("--pad-top", type=int, default=8, help="上方留白")
    parser.add_argument("--pad-bottom", type=int, default=16, help="下方留白")
    parser.add_argument("--min-left", type=int, default=356, help="裁剪左边界下限，避开侧栏边线")
    parser.add_argument("--bg-x", type=int, default=1100, help="背景色采样点 x")
    parser.add_argument("--bg-y", type=int, default=700, help="背景色采样点 y")
    return parser.parse_args()


def main():
    args = parse_args()
    raw_path = Path(args.raw)
    out_path = Path(args.out)
    if not raw_path.exists():
        print(f"❌ 错误: 输入图片不存在: {raw_path}")
        sys.exit(1)
    if args.x1 <= args.x0 or args.y1 <= args.y0:
        print("❌ 错误: 搜索区域边界不合法")
        sys.exit(1)

    im = Image.open(raw_path).convert("RGB")
    px = im.load()
    w, h = im.size
    bx = min(max(args.bg_x, 0), w - 1)
    by = min(max(args.bg_y, 0), h - 1)
    bg = px[bx, by]
    x0 = max(args.x0, 0)
    y0 = max(args.y0, 0)
    x1 = min(args.x1, w)
    y1 = min(args.y1, h)

    minx = miny = 10**9
    maxx = maxy = -1
    for y in range(y0, y1):
        for x in range(x0, x1):
            r, g, b = px[x, y]
            if abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2]) > args.threshold:
                if x < minx: minx = x
                if x > maxx: maxx = x
                if y < miny: miny = y
                if y > maxy: maxy = y
    if maxx < 0:
        print("❌ 错误: 搜索区域内未找到代码像素，请检查区域与阈值")
        sys.exit(1)

    left = max(args.min_left, minx - args.pad_left)
    right = min(w, maxx + args.pad_right)
    top = max(0, miny - args.pad_top)
    bottom = min(h, maxy + args.pad_bottom)
    crop = im.crop((left, top, right, bottom))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    crop.save(out_path)
    print(f"✅ 已裁剪: {out_path} 尺寸 {crop.size}  bbox=({minx},{miny},{maxx},{maxy})")


if __name__ == "__main__":
    main()
