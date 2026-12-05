#!/usr/bin/env python3
"""点击前落点校准（Windows 版）：输出契约与 macOS 的 calibrate.py 完全一致。

用法:
  python calibrate_win.py --pid 1234 --window-id 56789 --point 124,560 [--no-front] [--out C:\\Temp\\cal]

做的事:
  0. 找到窗口，取 bounds
  1. 置前（可 --no-front 跳过）
  2. 截图，算 scale（Windows 上 DPI 感知正常时恒为 1.0；偏离说明 DPI 感知失效）
  3. 把指针移到 --point 对应的屏幕位置，回读实际位置，算 delta
  4. 输出 3x 放大的 1:1 局部裁图 + 红十字，人工确认压在目标上
  5. delta > --tol（默认 1.5px）退出码 2，禁止点击

--point 是 get_window_state 截图的像素坐标（和 click 的 x,y 同一空间）。
"""

import argparse
import json
import os
import sys
import time

if sys.platform != "win32":
    print("这是 Windows 专用脚本；macOS 请用 scripts/calibrate.py", file=sys.stderr)
    sys.exit(3)

try:
    from PIL import Image, ImageDraw
except ImportError:
    print("需要 Pillow：python -m pip install Pillow", file=sys.stderr)
    sys.exit(3)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cua_driver_win import (  # noqa: E402
    find_window, bring_to_front, grab_window, window_rect,
    scale_of, px_to_screen, set_cursor, get_cursor,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int)
    ap.add_argument("--window-id", type=int)
    ap.add_argument("--title", help="窗口标题子串")
    ap.add_argument("--app-name", help="exe 文件名子串，如 Trae.exe")
    ap.add_argument("--point", required=True, help="窗口截图像素 x,y")
    ap.add_argument("--no-front", action="store_true")
    ap.add_argument("--tol", type=float, default=1.5, help="允许偏差（像素）")
    ap.add_argument("--out", default=None, help="标注图前缀")
    ap.add_argument("--json-out", default=None)
    a = ap.parse_args()

    px, py = [float(v) for v in a.point.split(",")]
    out = a.out or os.path.join(os.environ.get("TEMP", "."), "calib")

    win = find_window(pid=a.pid, window_id=a.window_id,
                      title=a.title, app_name=a.app_name)
    if not win:
        print("WINDOW_NOT_FOUND", file=sys.stderr)
        return 3

    pid, wid = win["pid"], win["window_id"]
    front_ok = True
    if not a.no_front:
        front_ok = bring_to_front(wid)
        time.sleep(0.15)

    shot = f"{out}.png"
    st = grab_window(wid, shot)
    b = window_rect(wid)          # 置前后重读，窗口可能被还原改变了位置
    W, H = st["width"], st["height"]
    scale = scale_of(b, W)

    exp_x, exp_y = px_to_screen(b, scale, px, py)

    set_cursor(exp_x, exp_y)
    time.sleep(0.08)
    actual = get_cursor()
    delta = ((actual["x"] - exp_x) ** 2 + (actual["y"] - exp_y) ** 2) ** 0.5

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

    scale_ok = abs(scale - 1.0) <= 0.01
    summary = {
        "pid": pid, "window_id": wid, "title": win.get("title"),
        "bounds": b, "screenshot": [W, H],
        "scale": scale,
        "scale_uniform": scale_ok,
        "desktop_factor": 1.0,          # Windows 上无需系数换算，留字段对齐 Mac 契约
        "front_ok": front_ok,
        "point_px": [px, py],
        "expected_screen_pt": [round(exp_x, 2), round(exp_y, 2)],
        "actual_screen_pt": [actual["x"], actual["y"]],
        "delta_pt": round(delta, 2),
        "tol_pt": a.tol,
        # 三条都过才允许点击
        "ok": bool(delta <= a.tol and scale_ok and front_ok),
        "shot": shot, "crop": crop_path,
    }
    if not front_ok:
        summary["hint"] = "置前失败：目标可能以管理员权限运行（UIPI），请同权限启动脚本"
    elif not scale_ok:
        summary["hint"] = f"scale={scale} 不是 1.0，DPI 感知失效；截图与点击坐标不同空间，禁止点击"

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
    return 0 if summary["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
