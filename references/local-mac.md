# 本机 macOS App — cua-driver 通用手法

适用：直接驱动本机桌面 App（Qoder CN / Trae CN / WorkBuddy / MiniMax Code）。全部为 2026-11-06 实测。

## 基本命令

```bash
cua-driver list_windows                       # app_name / pid / window_id / bounds / is_on_screen
cua-driver call bring_to_front --json '{"pid":P,"window_id":W}'
cua-driver call get_window_state --json '{"pid":P,"window_id":W,"screenshot_out_file":"/private/tmp/a.png","query":"关键词"}'
cua-driver call click --json '{"pid":P,"window_id":W,"element_token":"s........:N","delivery_mode":"foreground"}'
cua-driver call launch_app --json '{"bundle_id":"cn.trae.app"}'
```

- 截图路径必须是 `/private/tmp/...`；写 `/tmp/...` 会报 `protected_resource_scope_invalid`。
- `bring_to_front` 不带 `window_id` 只会返回候选列表，不会真正置前。
- `get_window_state` 同时返回 `elements`（结构化，带 `element_token`）和截图；`query` 只过滤返回内容，不改变 token 编号。

## 坐标与缩放

- `click` 的 `x,y` 是**窗口内截图像素**，不是屏幕点。窗口 1320×800 → 截图 1568×950 时缩放 1.1879；1200×800 → 1568×1045 时 1.3067；1400×900 → 1568×1008 时 1.12。
- 每次以最新截图的像素为准；窗口移动或卡片轮播后旧坐标立即作废。
- 用 `debug_image_out` 让驱动在落点画十字，一眼确认有没有点偏。
- `scope:"desktop"` 的坐标是**屏幕物理像素**（本机 2×），不是点，换算错会落到半屏之外。

## AX 与弹层

- 账号菜单、签到面板、权益弹窗都是**弹层**：`delivery_mode:"foreground"` 最稳；后台合成点击可能只把菜单/弹窗整块关掉。
- 弹窗整个消失但功能没进去 = 没点上：重新打开 → 截图 → 再点，别当成「已领取」。
- Electron 的 `element_token` 一次快照一换；报 `stale_element_token` 就重新 `get_window_state`，别复用。
- 找不到 AX 控件的自绘卡片（如 WorkBuddy 轮播卡）再退回像素点击。

## 环境异常

| 现象 | 处理 |
|---|---|
| AX 全空、截图全黑、所有 App 都 `degraded` | 先查锁屏：`python3 -c "from Quartz import CGSessionCopyCurrentDictionary; print(CGSessionCopyCurrentDictionary().get('CGSSessionScreenIsLocked'))"`；为 1 就请用户本人解锁，**不要尝试绕过**。 |
| 窗口存在但一直 `degraded` / `ax_window_unresolved` | 用像素点击；必要时截图报告。 |
| 点击后无反应 | 依次排查：窗口是否最前 → token 是否过期 → 坐标是否漂移 → 是否需要 foreground。 |

## 开关 App 规则

- 开跑前记录哪些 App 已在运行（`pgrep -f "/Applications/<name>.app/Contents/MacOS"`）。
- 只 `launch_app` 没运行的那几个；只对这几个负责收尾。
- 收尾 `osascript -e 'tell application id "<bundle>" to quit'`，然后用 `pgrep` 确认。
- 原本就在运行的 App：**只领积分，不退出、不移动窗口**。
- Qoder 是当前会话宿主，永远不关。
