#!/usr/bin/env python3
"""cua-driver 的 Windows 兼容实现（Windows 10/11）。

目的：让 SKILL.md 里那套 `cua-driver call <tool> --json '{...}'` 的命令在 Windows 上照抄能用。
实现了 SKILL 用到的子命令子集：

  list_windows                        列出可见窗口（pid / window_id(hwnd) / title / bounds / app_name）
  launch_app   {"path"|"exe"|"name"}  启动 App
  bring_to_front {"pid","window_id"}  置前，并把「是否真的到前台」写回 front_ok
  get_window_state {"pid","window_id","screenshot_out_file","query"}
                                      截图 + 可选 UIA 元素树（需要 uiautomation）
  click        {"pid","window_id","x","y"|"element_token","delivery_mode"}
                                      点击（坐标 = 窗口截图像素，与 Mac 版同契约）
  move_cursor  {"x","y"}              移动指针（屏幕物理像素）
  get_cursor_position                 读指针位置
  press_key    {"pid","window_id","key","times"}

依赖：Python 3.9+，Pillow（截图）。UIA 元素树需可选安装 uiautomation；没装就退回纯像素操作。

设计要点（与 macOS 版的差异）：
  * 进程启动即声明 Per-Monitor DPI Aware，于是「截图坐标 / 窗口 bounds / 鼠标坐标」全在同一个
    物理像素空间，缩放恒为 1.0 —— 不存在 Mac 那套「屏幕点 × 2」的 desktop_factor 换算。
  * 窗口 bounds 用 DWM_EXTENDED_FRAME_BOUNDS（Win11 圆角/阴影下比 GetWindowRect 准）。
  * 没有 foreground/background 之分：统一「置前 → SendInput」，delivery_mode 参数只为兼容而接受。
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys
import tempfile
import time

_IS_WIN = sys.platform == "win32"

if _IS_WIN:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
    except OSError:  # pragma: no cover - 极老系统
        dwmapi = None
else:
    # 在 macOS/Linux 上 import 本模块不应崩（便于静态检查与 --help），实际调用会先被 main() 挡住
    user32 = kernel32 = dwmapi = None

# ---------------------------------------------------------------- DPI / 基础

DPI_MODE = "unknown"


def _enable_dpi_awareness() -> str:
    """必须在任何截图/取坐标之前调用，否则截图是拉伸后的逻辑像素、点击位置全错。"""
    global DPI_MODE
    if not _IS_WIN:
        DPI_MODE = "n/a"
        return DPI_MODE
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
            DPI_MODE = "per-monitor-v2"
            return DPI_MODE
    except Exception:
        pass
    try:
        shcore = ctypes.WinDLL("shcore")
        if shcore.SetProcessDpiAwareness(2) == 0:  # PER_MONITOR_AWARE
            DPI_MODE = "per-monitor"
            return DPI_MODE
    except Exception:
        pass
    try:
        if user32.SetProcessDPIAware():  # SYSTEM_AWARE
            DPI_MODE = "system"
            return DPI_MODE
    except Exception:
        pass
    DPI_MODE = "none"
    return DPI_MODE


_enable_dpi_awareness()

WS_EX_TOOLWINDOW = 0x00000080
GWL_EXSTYLE = -20
SW_RESTORE = 9
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
DWMWA_EXTENDED_FRAME_BOUNDS = 9

WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM) if _IS_WIN else None


def window_rect(hwnd: int) -> dict:
    """窗口外框（屏幕物理像素）。优先 DWM 扩展边界，去掉阴影/圆角误差。"""
    rect = wt.RECT()
    got = False
    if dwmapi is not None:
        try:
            hr = dwmapi.DwmGetWindowAttribute(
                wt.HWND(hwnd), DWMWA_EXTENDED_FRAME_BOUNDS,
                ctypes.byref(rect), ctypes.sizeof(rect))
            got = hr == 0
        except Exception:
            got = False
    if not got:
        user32.GetWindowRect(wt.HWND(hwnd), ctypes.byref(rect))
    return {
        "x": rect.left,
        "y": rect.top,
        "width": max(0, rect.right - rect.left),
        "height": max(0, rect.bottom - rect.top),
    }


def _proc_name(pid: int) -> str:
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
        return ""
    finally:
        kernel32.CloseHandle(h)


def _window_title(hwnd: int) -> str:
    n = user32.GetWindowTextLengthW(wt.HWND(hwnd))
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(wt.HWND(hwnd), buf, n + 1)
    return buf.value


def list_windows() -> list:
    wins = []

    def _cb(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(wt.HWND(hwnd)):
                return True
            ex = user32.GetWindowLongW(wt.HWND(hwnd), GWL_EXSTYLE)
            if ex & WS_EX_TOOLWINDOW:
                return True
            title = _window_title(hwnd)
            if not title:
                return True
            r = window_rect(hwnd)
            if r["width"] < 100 or r["height"] < 50:
                return True
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
            wins.append({
                "window_id": int(hwnd),
                "pid": int(pid.value),
                "title": title,
                "app_name": _proc_name(int(pid.value)),
                "bounds": r,
                "layer": 0,
            })
        except Exception:
            pass
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    wins.sort(key=lambda w: (w["app_name"], w["title"]))
    return wins


def find_window(pid=None, window_id=None, title=None, app_name=None):
    for w in list_windows():
        if pid is not None and w["pid"] != pid:
            continue
        if window_id is not None and w["window_id"] != window_id:
            continue
        if title and title not in (w["title"] or ""):
            continue
        if app_name and app_name.lower() not in (w["app_name"] or "").lower():
            continue
        return w
    return None


# ---------------------------------------------------------------- 置前 / 截图


def bring_to_front(hwnd: int, verify: bool = True) -> bool:
    """置前并回报是否成功。失败多半是：窗口被 UAC 提权保护，或调用的进程不在交互桌面。"""
    h = wt.HWND(hwnd)
    if user32.IsIconic(h):
        user32.ShowWindow(h, SW_RESTORE)
    fg = user32.GetForegroundWindow()
    tid_cur = kernel32.GetCurrentThreadId()
    tid_fg = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    if tid_fg and tid_fg != tid_cur:
        attached = bool(user32.AttachThreadInput(tid_cur, tid_fg, True))
    try:
        user32.BringWindowToTop(h)
        user32.SetForegroundWindow(h)
        try:
            user32.SetFocus(h)
        except Exception:
            pass
    finally:
        if attached:
            user32.AttachThreadInput(tid_cur, tid_fg, False)
    if not verify:
        return True
    deadline = time.time() + 1.5
    while time.time() < deadline:
        if user32.GetForegroundWindow() == hwnd:
            return True
        time.sleep(0.05)
    return False


def grab_window(hwnd: int, out_file: str) -> dict:
    """截窗口所在屏幕区域（调用前请先置前，否则截到遮挡物）。"""
    from PIL import ImageGrab

    r = window_rect(hwnd)
    bbox = (r["x"], r["y"], r["x"] + r["width"], r["y"] + r["height"])
    img = ImageGrab.grab(bbox=bbox, all_screens=True)
    os.makedirs(os.path.dirname(os.path.abspath(out_file)) or ".", exist_ok=True)
    img.save(out_file)
    return {"shot": out_file, "width": img.width, "height": img.height, "bounds": r}


def scale_of(bounds: dict, shot_w: int) -> float:
    """截图宽 / 窗口宽。DPI 感知正常时应为 1.0；明显偏离说明 DPI 感知失效。"""
    return round(shot_w / bounds["width"], 4) if bounds.get("width") else 1.0


def px_to_screen(bounds: dict, scale: float, px: float, py: float) -> tuple:
    s = scale or 1.0
    return bounds["x"] + px / s, bounds["y"] + py / s


# ---------------------------------------------------------------- 指针 / 输入

MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


def set_cursor(x: int, y: int) -> None:
    user32.SetCursorPos(int(round(x)), int(round(y)))


def get_cursor() -> dict:
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return {"x": p.x, "y": p.y}


def mouse_click(x: int, y: int) -> None:
    set_cursor(x, y)
    time.sleep(0.02)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.03)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK = {
    "return": 0x0D, "enter": 0x0D, "tab": 0x09, "escape": 0x1B, "esc": 0x1B,
    "space": 0x20, "backspace": 0x08, "delete": 0x2E, "del": 0x2E,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74,
    "f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79,
    "f11": 0x7A, "f12": 0x7B,
}


def _key_event(vk: int, up: bool = False) -> None:
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP if up else 0, 0)
    time.sleep(0.01)


# keybd_event 的 bScan 是 BYTE（8 位），装不下 Unicode 码位，所以非 ASCII 必须走 SendInput。
# KEYBDINPUT.wScan 才是 WORD（16 位），这才是输入中文/emoji 的正路（2026-12-05 Win11 实测踩到 #2）。
# 注意：这里不用 ctypes.wintypes 的 DWORD/WORD —— 它们底层是 c_ulong，而 c_ulong 在非 Windows 上
# 是 8 字节，会让结构体尺寸在 mac 上算成 56 而实际应为 40。用定宽类型，布局才可跨平台验证。
_DWORD = ctypes.c_uint32
_WORD = ctypes.c_uint16
_LONG = ctypes.c_int32
_ULONG_PTR = ctypes.c_size_t      # 指针宽度：Win x64 与 mac x64/arm64 都是 8


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", _LONG), ("dy", _LONG), ("mouseData", _DWORD),
                ("dwFlags", _DWORD), ("time", _DWORD), ("dwExtraInfo", _ULONG_PTR)]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", _WORD), ("wScan", _WORD), ("dwFlags", _DWORD),
                ("time", _DWORD), ("dwExtraInfo", _ULONG_PTR)]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", _DWORD), ("wParamL", _WORD), ("wParamH", _WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", _DWORD), ("u", _INPUTUNION)]


INPUT_KEYBOARD = 1


def send_unicode(text: str) -> int:
    """用 SendInput 逐码元直投文本（不经输入法、不受键盘布局影响）。"""
    data = text.encode("utf-16-le")      # 中文/emoji 自动展开成代理对，逐码元投递
    units = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
    buf = (_INPUT * (len(units) * 2))()
    i = 0
    for u in units:
        for up in (False, True):
            inp = buf[i]
            i += 1
            inp.type = INPUT_KEYBOARD
            inp.u.ki.wVk = 0
            inp.u.ki.wScan = u
            inp.u.ki.dwFlags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0)
            inp.u.ki.time = 0
            inp.u.ki.dwExtraInfo = 0
    sent = user32.SendInput(len(buf), ctypes.byref(buf), ctypes.sizeof(_INPUT))
    if sent != len(buf):
        raise RuntimeError(f"SendInput 只投递了 {sent}/{len(buf)} 个事件（可能被 UIPI 或安全软件拦截）")
    return len(units)


def _vk_of(name: str):
    """名字或单字符 → 虚拟键码。单字符按大写字母/数字处理（'a' → 0x41）。"""
    if name in VK:
        return VK[name]
    if len(name) == 1 and name.isascii() and name.isalnum():
        return ord(name.upper())
    return None


def press_key(key: str, times: int = 1) -> list:
    """三种调用方式：

    press_key("Return")      单键名（或任意 VK 名字）
    press_key("ctrl+a")      组合键，最后一段是主键
    press_key("签到")         文本直投（中文/emoji 走 SendInput，绕开输入法）
    """
    done = []
    n = max(1, times)
    parts = [p.strip().lower() for p in key.replace("-", "+").split("+") if p.strip()]
    vks = [_vk_of(p) for p in parts] if parts else []

    if len(key) == 1 and ord(key) < 128:          # 单个 ASCII 字符
        for _ in range(n):
            user32.keybd_event(0, ord(key), KEYEVENTF_UNICODE, 0)
            user32.keybd_event(0, ord(key), KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0)
            done.append(key)
    elif parts and all(v is not None for v in vks):   # 键名 / 组合键
        mods = vks[:-1]
        target = vks[-1]
        for _ in range(n):
            for m in mods:
                _key_event(m)
            _key_event(target)
            _key_event(target, up=True)
            for m in reversed(mods):
                _key_event(m, up=True)
            done.append("+".join(parts))
    else:                                          # 其余当文本直投
        for _ in range(n):
            send_unicode(key)
            done.append(key)
    return done


# ---------------------------------------------------------------- UIA（可选）

_TOKEN_CACHE: dict = {}
_LAST_SHOT: dict = {}   # hwnd -> 上一次 get_window_state 的截图宽（换算 scale 用，避免每次点击都重截）

# 每条命令都是独立进程，所以 token 与截图尺寸必须落盘才能跨命令复用
STATE_FILE = os.path.join(tempfile.gettempdir(), "cua_driver_win_state.json")


def _state_load() -> dict:
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            st = json.load(f)
        st.setdefault("shot", {})
        st.setdefault("tokens", {})
        return st
    except Exception:
        return {"shot": {}, "tokens": {}}


def _state_save(st: dict) -> None:
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False)
    except Exception:
        pass


def uia_elements(hwnd: int, query: str | None = None,
                 max_nodes: int = 800, max_depth: int = 14):
    """返回（elements, warning）。没装 uiautomation 就返回 None + 说明，调用方退回像素点击。

    `query` 只决定**返回**哪些元素，不决定**遍历**哪些：不匹配的节点仍要继续下钻。
    Electron 的内容几乎全长在没有 Name 的 Pane 底下，一旦在 query 不匹配处剪枝，
    带 query 的查询就会永远返回空（2026-12-05 Win11 实测踩到，见 references/windows.md #1）。
    """
    try:
        import uiautomation as auto  # type: ignore
    except Exception as e:
        return None, f"uiautomation 未安装（{e.__class__.__name__}），本窗口只支持像素点击"

    try:
        auto.SetGlobalSearchTimeout(0.3)
        root = auto.ControlFromHandle(wt.HWND(hwnd))
        if root is None:
            return None, "ControlFromHandle 返回 None，该窗口可能不支持 UIA"
        out, n = [], 0
        stack = [(root, 0)]
        while stack and n < max_nodes:
            ctl, depth = stack.pop()
            if depth >= max_depth:
                continue
            try:
                kids = ctl.GetChildren()
            except Exception:
                kids = []
            for c in kids:
                n += 1
                try:
                    r = c.BoundingRectangle
                    name = c.Name or ""
                    ctype = c.ControlTypeName or ""
                    aid = c.AutomationId or ""
                except Exception:
                    continue
                if not query or query in name:
                    token = f"uia:{len(out)}"
                    out.append({
                        "element_token": token,
                        "control_type": ctype,
                        "name": name,
                        "automation_id": aid,
                        "frame": {"x": r.left, "y": r.top,
                                  "width": max(0, r.right - r.left),
                                  "height": max(0, r.bottom - r.top)},
                    })
                    _TOKEN_CACHE[token] = {"hwnd": hwnd,
                                           "rect": (r.left, r.top, r.right, r.bottom)}
                if n >= max_nodes:
                    break
                stack.append((c, depth + 1))     # 不论是否命中都要下钻，否则会漏掉深层元素
        return out, None
    except Exception as e:
        return None, f"UIA 遍历失败：{e.__class__.__name__}: {e}"


# ---------------------------------------------------------------- 命令分发


def _resolve_win(payload: dict):
    w = find_window(pid=payload.get("pid"),
                    window_id=payload.get("window_id"),
                    title=payload.get("title"),
                    app_name=payload.get("app_name"))
    return w


def cmd_list_windows(_payload: dict) -> dict:
    return {"dpi_awareness": DPI_MODE, "windows": list_windows()}


def cmd_launch_app(payload: dict) -> dict:
    target = payload.get("path") or payload.get("exe") or payload.get("name")
    if not target:
        raise ValueError("launch_app 需要 path / exe / name")
    if os.path.exists(target):
        proc = subprocess.Popen([target], close_fds=True)
    else:
        proc = subprocess.Popen(target, shell=True, close_fds=True)
    return {"launched": target, "pid": proc.pid}


def cmd_bring_to_front(payload: dict) -> dict:
    w = _resolve_win(payload)
    if not w:
        return {"ok": False, "error": "WINDOW_NOT_FOUND"}
    ok = bring_to_front(w["window_id"])
    time.sleep(0.15)
    return {"ok": ok, "front_ok": ok, "window_id": w["window_id"], "pid": w["pid"],
            "note": "" if ok else "置前失败：目标窗口可能以管理员权限运行（UIPI 拦截），请用同样的权限跑脚本"}


def cmd_get_window_state(payload: dict) -> dict:
    w = _resolve_win(payload)
    if not w:
        raise RuntimeError("WINDOW_NOT_FOUND")
    hwnd = w["window_id"]
    if not payload.get("no_front") and not payload.get("_skip_front"):
        bring_to_front(hwnd)
        time.sleep(0.12)
    out = payload.get("screenshot_out_file") or os.path.join(
        tempfile.gettempdir(), f"cua_win_{hwnd}.png")
    shot = grab_window(hwnd, out)
    _LAST_SHOT[hwnd] = shot["width"]
    # 截图后再读一次 bounds：置前/还原可能改变窗口位置
    b = window_rect(hwnd)
    elements, warning = uia_elements(hwnd, payload.get("query"))

    st = _state_load()
    st["shot"][str(hwnd)] = shot["width"]
    if elements:
        # 只保留本次窗口的 token，避免堆积；rect 是屏幕物理像素，供后续进程直接像素点击
        st["tokens"] = {t: v for t, v in st["tokens"].items() if v.get("hwnd") != hwnd}
        for e in elements:
            st["tokens"][e["element_token"]] = {
                "hwnd": hwnd,
                "name": e.get("name", ""),
                "rect": list(_TOKEN_CACHE[e["element_token"]]["rect"]),
            }
    _state_save(st)
    return {
        "window_id": hwnd,
        "pid": w["pid"],
        "title": _window_title(hwnd),
        "bounds": b,
        "screenshot_width": shot["width"],
        "screenshot_height": shot["height"],
        "scale": scale_of(b, shot["width"]),
        "dpi_awareness": DPI_MODE,
        "elements": elements or [],
        "warning": warning,
        "screenshot_out_file": out,
    }


def cmd_click(payload: dict) -> dict:
    w = _resolve_win(payload)
    if not w:
        raise RuntimeError("WINDOW_NOT_FOUND")
    hwnd = w["window_id"]
    front_ok = bring_to_front(hwnd)
    time.sleep(0.1)

    token = payload.get("element_token")
    if token:
        hit = _TOKEN_CACHE.get(token)
        if not hit:                      # 跨进程：从落盘快照里找
            hit = _state_load()["tokens"].get(token)
        if not hit or hit["hwnd"] != hwnd:
            raise RuntimeError(f"stale_element_token: {token}（重新 get_window_state）")
        l, t, r, b = hit["rect"]
        sx, sy = (l + r) / 2, (t + b) / 2
    else:
        px, py = float(payload["x"]), float(payload["y"])
        b = window_rect(hwnd)
        w_px = _LAST_SHOT.get(hwnd) or _state_load()["shot"].get(str(hwnd))
        if not w_px:   # 没先截过图就拿不到 scale，现截一张（多一次 IO，正常流程不会走到这里）
            probe = grab_window(hwnd, os.path.join(tempfile.gettempdir(), "_cua_probe.png"))
            w_px = probe["width"]
        sx, sy = px_to_screen(b, scale_of(b, w_px), px, py)

    mouse_click(sx, sy)
    return {"ok": True, "front_ok": front_ok, "clicked_at": [round(sx, 1), round(sy, 1)],
            "element_token": token}


def cmd_move_cursor(payload: dict) -> dict:
    set_cursor(payload["x"], payload["y"])
    return {"ok": True, "cursor": get_cursor()}


def cmd_get_cursor_position(_payload: dict) -> dict:
    return get_cursor()


def cmd_press_key(payload: dict) -> dict:
    w = _resolve_win(payload) if (payload.get("pid") or payload.get("window_id")) else None
    if w:
        bring_to_front(w["window_id"])
        time.sleep(0.1)
    done = press_key(payload["key"], int(payload.get("times", 1)))
    return {"ok": True, "sent": done}


TOOLS = {
    "list_windows": cmd_list_windows,
    "launch_app": cmd_launch_app,
    "bring_to_front": cmd_bring_to_front,
    "get_window_state": cmd_get_window_state,
    "click": cmd_click,
    "move_cursor": cmd_move_cursor,
    "get_cursor_position": cmd_get_cursor_position,
    "press_key": cmd_press_key,
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="cua-driver 的 Windows 兼容实现")
    ap.add_argument("verb", choices=["call", "list_windows", "tools"])
    ap.add_argument("tool", nargs="?")
    ap.add_argument("--json", dest="payload", default="{}")
    ap.add_argument("--json-file", dest="payload_file")
    a = ap.parse_args(argv)

    if not _IS_WIN:
        print("这个脚本只在 Windows 上工作；macOS 请直接用 cua-driver + scripts/calibrate.py。",
              file=sys.stderr)
        return 3

    if a.verb == "tools":
        print(json.dumps(sorted(TOOLS), ensure_ascii=False))
        return 0
    if a.verb == "list_windows":
        print(json.dumps(cmd_list_windows({}), ensure_ascii=False, indent=2))
        return 0
    if not a.tool or a.tool not in TOOLS:
        print(f"unknown tool: {a.tool}. 可用：{', '.join(sorted(TOOLS))}", file=sys.stderr)
        return 2
    payload = {}
    if a.payload_file:
        with open(a.payload_file, "r", encoding="utf-8") as f:
            payload = json.load(f)
    elif a.payload:
        payload = json.loads(a.payload)
    try:
        print(json.dumps(TOOLS[a.tool](payload), ensure_ascii=False, indent=2))
        return 0
    except Exception as e:
        print(f"{a.tool} failed: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
