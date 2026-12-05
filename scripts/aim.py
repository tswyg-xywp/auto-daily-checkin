#!/usr/bin/env python3
"""点击前校准：在整窗截图上标出落点，并裁出 1:1 局部图。

用法:
  python3 aim.py <shot.png> <x> <y> [--bounds 1320x800] [--crop 220] [--out PATH]
  python3 aim.py <shot.png> --points "116,904 420,300" [...]

输出:
  <out>              带红色十字的整窗图（缩略预览一眼看落点）
  <out>.crop-N.png   以落点为中心、不缩放的 1:1 局部图（量点、核对目标）

exit code 非 0 表示图片不存在或坐标越界。
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont


def _font(size=18):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _parse_points(args):
    pts = []
    if args.points:
        for chunk in args.points.replace(";", " ").split():
            if not chunk.strip():
                continue
            x, y = chunk.split(",")
            pts.append((int(float(x)), int(float(y))))
    if args.x is not None and args.y is not None:
        pts.insert(0, (int(args.x), int(args.y)))
    return pts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shot")
    ap.add_argument("x", nargs="?", type=float)
    ap.add_argument("y", nargs="?", type=float)
    ap.add_argument("--points", help='额外落点，如 "116,904 420,300"')
    ap.add_argument("--bounds", help="窗口逻辑尺寸 WxH，用于打印缩放比")
    ap.add_argument("--crop", type=int, default=220, help="局部图边长（1:1 像素）")
    ap.add_argument("--out", help="标注图输出路径")
    a = ap.parse_args()

    if not os.path.exists(a.shot):
        print(f"no such image: {a.shot}", file=sys.stderr)
        return 2
    im = Image.open(a.shot).convert("RGB")
    W, H = im.size
    pts = _parse_points(a)
    if not pts:
        print("give x y or --points", file=sys.stderr)
        return 2

    out = a.out or os.path.splitext(a.shot)[0] + ".aim.png"
    crop = max(40, a.crop)
    half = crop // 2

    draw = ImageDraw.Draw(im)
    font = _font(18)
    for i, (x, y) in enumerate(pts, 1):
        if not (0 <= x < W and 0 <= y < H):
            print(f"point {i} ({x},{y}) outside image {W}x{H}", file=sys.stderr)
            return 3
        draw.line([(x - 40, y), (x + 40, y)], fill=(255, 0, 0), width=2)
        draw.line([(x, y - 40), (x, y + 40)], fill=(255, 0, 0), width=2)
        draw.ellipse([x - 9, y - 9, x + 9, y + 9], outline=(255, 0, 0), width=2)
        tag = f"{i}:{int(x)},{int(y)}"
        tx = min(max(4, x + 14), W - 8 * len(tag) - 6)
        ty = max(4, y - 34)
        draw.rectangle([tx - 3, ty - 2, tx + 8 * len(tag), ty + 20], fill=(255, 255, 255))
        draw.text((tx, ty), tag, fill=(200, 0, 0), font=font)

        box = (max(0, x - half), max(0, y - half), min(W, x + half), min(H, y + half))
        cpath = f"{out}.crop-{i}.png"
        im.crop(box).save(cpath)
        print(f"point {i}: screenshot px ({int(x)},{int(y)}) -> crop {box} -> {cpath}")

    im.save(out)
    scale = ""
    if a.bounds:
        try:
            bw, bh = (float(v) for v in a.bounds.lower().split("x"))
            scale = f"; window {int(bw)}x{int(bh)} pt; scale {W / bw:.4f}x{H / bh:.4f}"
        except ValueError:
            print(f"bad --bounds {a.bounds!r}, want WxH", file=sys.stderr)
    print(f"image {W}x{H}{scale}")
    print(f"annotated -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
