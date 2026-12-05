#!/usr/bin/env python3
"""开窗前落点校准：验证 窗口截图像素 -> 屏幕点 -> 真实指针 这条链。必须用 /usr/bin/python3 跑（带 PIL）。

用法:
  /usr/bin/python3 calibrate.py --pid 34899 --window-id 6758 --point 124,560 [--no-front] [--json-out /tmp/c.json]

做的事:
  0. list_windows 校验 pid/window_id 的 bounds 与截图尺寸（缩放比）
  1. bring_to_front（可 --no-front 跳过）
  2. 经验推导 move_cursor(desktop) 的像素系数（实测本机 = 屏幕点 x2）
  3. 把真实指针移到 --point 对应的屏幕点，get_cursor_position 回读，算偏差 delta（pt）
  4. 输出 3x 放大的 1:1 局部裁图 + 十字，人工确认压在目标上
  5. delta > --tol（默认 1.5pt）退出码 2，别点。

--point 是 get_window_state 截图的像素坐标（和 click 的 x,y 同一空间）。
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw


def call(tool, payload, parse=True):
    p = subprocess.run(["cua-driver", "call", tool, "--json", json.dumps(payload)],
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{tool} failed: {p.stderr.strip() or p.stdout.strip()}")
    if not parse:
        return None
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"{tool} returned non-json: {p.stdout[:200]}")


def find_window(pid=None, window_id=None, title=None):
    wins = call("list_windows", {})["windows"]
    for w in wins:
        if w.get("layer", 0) != 0:
            continue
        if pid is not None and w["pid"] != pid:
            continue
        if window_id is not None and w["window_id"] != window_id:
            continue
        if title and title not in (w.get("title") or ""):
            continue
        if w.get("bounds", {}).get("width", 0) < 100:
            continue
        return w
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int)
    ap.add_argument("--window-id", type=int)
    ap.add_argument("--title", help="窗口标题子串（配合 --pid 或单独用）")
    ap.add_argument("--point", required=True, help="窗口截图像素 x,y")
    ap.add_argument("--no-front", action="store_true")
    ap.add_argument("--tol", type=float, default=1.5, help="允许偏差（屏幕点）")
    ap.add_argument("--out", default=None, help="标注图前缀，默认 /private/tmp/calib")
    ap.add_argument("--json-out", default=None)
    a = ap.parse_args()

    px, py = [float(v) for v in a.point.split(",")]
    out = a.out or "/private/tmp/calib"

    win = find_window(a.pid, a.window_id, a.title)
    if not win:
        print("WINDOW_NOT_FOUND", file=sys.stderr)
        return 3
    pid, wid = win["pid"], win["window_id"]
    b = win["bounds"]

    if not a.no_front:
        call("bring_to_front", {"pid": pid, "window_id": wid})

    shot = f"{out}.png"
    st = call("get_window_state", {"pid": pid, "window_id": wid,
                                   "screenshot_out_file": shot})
    W, H = st["screenshot_width"], st["screenshot_height"]
    clean = call("list_windows", {})
    for w in clean["windows"]:
        if w["window_id"] == wid:
            b = w["bounds"]

    sx, sy = W / b["width"], H / b["height"]
    exp_x, exp_y = b["x"] + px / sx, b["y"] + py / sy

    # 经验系数：desktop 坐标 = 屏幕点 x factor
    orig = call("get_cursor_position", {})
    call("move_cursor", {"x": 500, "y": 500, "scope": "desktop"})
    probe = call("get_cursor_position", {})
    factor = 500.0 / probe["x"] if probe.get("x") else None

    actual = {"x": None, "y": None}
    delta = None
    if factor:
        call("move_cursor", {"x": exp_x * factor, "y": exp_y * factor,
                             "scope": "desktop"})
        actual = call("get_cursor_position", {})
        delta = ((actual["x"] - exp_x) ** 2 + (actual["y"] - exp_y) ** 2) ** 0.5

    # 1:1 裁图 + 十字（放大 3x 便于看）
    im = Image.open(shot).convert("RGB")
    pad = 70
    x0, y0 = max(0, int(px) - pad), max(0, int(py) - pad)
    x1, y1 = min(im.width, int(px) + pad), min(im.height, int(py) + pad)
    crop = im.crop((x0, y0, x1, y1))
    d = ImageDraw.Draw(crop)
    cx, cy = int(px) - x0, int(py) - y0
    d.line([(cx - 30, cy), (cx + 30, cy)], fill=(255, 0, 0), width=1)
    d.line([(cx, cy - 30), (cx, cy + 30)], fill=(255, 0, 0), width=1)
    d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], outline=(255, 0, 0), width=2)
    crop3 = crop.resize((crop.width * 3, crop.height * 3), Image.NEAREST)
    crop_path = f"{out}.crop.png"
    crop3.save(crop_path)

    summary = {
        "pid": pid, "window_id": wid, "title": win.get("title"),
        "bounds": b, "screenshot": [W, H],
        "scale": round(sx, 4),
        "scale_uniform": abs(sx - sy) / sx < 0.005,
        "desktop_factor": factor,
        "point_px": [px, py],
        "expected_screen_pt": [round(exp_x, 2), round(exp_y, 2)],
        "actual_screen_pt": [actual.get("x"), actual.get("y")],
        "delta_pt": None if delta is None else round(delta, 2),
        "tol_pt": a.tol,
        "ok": bool(delta is not None and delta <= a.tol and abs(sx - sy) / sx < 0.005),
        "shot": shot, "crop": crop_path,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if a.json_out:
        with open(a.json_out, "w") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
    return 0 if summary["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())