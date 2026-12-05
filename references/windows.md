# Windows 版：怎么跑、差在哪、哪些还没验证

> 目标：让 `SKILL.md` 里那套流程在 Windows 10/11 上**原样执行**，不用重学一套。
> 做法：用一个同名子命令的兼容层 `scripts/win/cua_driver_win.py`（包装成 `cua-driver.cmd`）顶替 macOS 的 `cua-driver`。

## 0. 状态：Beta，已部分真机验证

诚实交代边界，别当成 macOS 版那样成熟：

| 项目 | 状态 |
|---|---|
| 坐标模型 / DPI 感知 / 截图 / 点击 / 置前 的代码逻辑 | 已按 Win32 + DWM + SendInput 规范实现 |
| Python 语法与模块自洽性 | 已在 macOS 上通过 `py_compile` + 静态检查 |
| **在真实 Windows 上端到端跑通** | 部分验证（2026-12-05：Win11 25H2；100% 与 125% 缩放均通过；仅 Defender；Trae CN / WorkBuddy / MiniMax Code 领取状态读取通过）；v1.0.0 已修 2 个实测 bug 并回归通过。**150% 缩放、火绒/360 仍未测** |
| 各 App 的 Windows 入口是否与 macOS 一致 | Trae CN、WorkBuddy、MiniMax Code 已确认同构（2026-12-05）；豆包为普通版，CodeArts/AStudio/库库AI/商汤小浣熊未安装 |

首次使用请按底下「§8 上手自检清单」一步步走，别直接全自动跑一遍。

## 1. 安装（三步）

```powershell
# 1) 装依赖（Pillow 必需；uiautomation 可选，装了才有元素树）
powershell -ExecutionPolicy Bypass -File .\scripts\win\setup.ps1

# 2) 让 `cua-driver` 这个名字可用：把 scripts\win 加入 PATH
#    或直接把 cua-driver.cmd 复制到一个已在 PATH 的目录
$env:PATH = "C:\path\to\daily-claim\scripts\win;" + $env:PATH

# 3) 验证
cua-driver call list_windows --json "{}"
```

自检两条命令（对应 macOS README 里的「一条命令验证环境」）：

```powershell
python -c "import PIL; print('Pillow', PIL.__version__)"
cua-driver call list_windows --json "{}"   # 能列出窗口 = 权限就绪
```

> PowerShell 里 JSON 用**单引号**包更省事：`cua-driver call click --json '{"pid":123,"window_id":456,"x":300,"y":420}'`
> 在 `cmd.exe` 里双引号要转义，麻烦，建议一律用 PowerShell。

## 2. 与 macOS 的差异（只有这五条，其余照抄 SKILL.md）

| 维度 | macOS | Windows |
|---|---|---|
| 驱动 | `cua-driver`（系统组件） | `scripts/win/cua_driver_win.py`（Python 兼容层，`cua-driver.cmd` 包装） |
| 坐标 | 截图像素 → 屏幕点，`desktop_factor` 实测 ≈2 | **全链路物理像素**，DPI 感知下 `scale` 恒为 1.0，无系数换算 |
| 投递方式 | 本机 `foreground` / 远端 `background` 有讲究 | **没有这个区分**，`delivery_mode` 参数被忽略；统一「置前 + SendInput」 |
| 校准脚本 | `scripts/calibrate.py` | `scripts/win/calibrate_win.py`（JSON 契约完全一致，多一个 `front_ok`） |
| 元素树 | AX（`AXButton` / `AXPopUpButton`） | UIA（`ButtonControl` / `ComboBoxControl`），需装 `uiautomation`；没装就只走像素 |

**不变的**：铁律、点击前校准、点一步核一步、绝不点付费入口、只关自己启动的 App、成功只看 UI 状态。这些是方法论，与平台无关。

## 3. 坐标模型（Windows 版）

进程启动时立刻 `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)`，所以：

- 截图 = 物理像素；窗口 `bounds` = 物理像素；鼠标坐标 = 物理像素。
- `scale = 截图宽 / 窗口宽`，**正常必须等于 1.0**。
- `scale ≠ 1.0` 只有一种原因：DPI 感知没生效（被宿主进程强制、或老系统）。此时截图与点击不在同一空间，**禁止点击**，`calibrate_win.py` 会直接返回 `ok:false`。

窗口 bounds 用的是 `DwmGetWindowAttribute(DWMWA_EXTENDED_FRAME_BOUNDS)`，比 `GetWindowRect` 少了 Win11 的圆角与投影误差；取不到才回退。

多显示器时坐标为虚拟屏幕坐标，**左边/上边的副屏可能是负数**，脚本已按有符号处理。

## 4. 找窗口：先发现，别硬编码路径

装的路径人人不同，第一步永远是让机器告诉你：

```powershell
cua-driver call list_windows --json "{}"
# → windows: [{window_id, pid, title, app_name, bounds, layer}, ...]
```

- `window_id` 就是 Win32 HWND（整数），`pid` 是进程号，后续命令都用这两个定位。
- `app_name` 是 exe 文件名（如 `Trae CN.exe`），比窗口标题稳；标题常带文档名会变。
- 找不到想要的窗口：先确认 App 真的开着、且不在最小化到托盘的状态。

启动 App 时给路径最稳（`name` 走 `shell` 解析，容易被别名坑）：

```powershell
cua-driver call launch_app --json '{"path":"C:\\Users\\<你>\\AppData\\Local\\Programs\\Trae CN\\Trae CN.exe"}'
```

## 5. 校准（每个窗口第一下点击前必做，和 macOS 同规矩）

```powershell
python scripts\win\calibrate_win.py --pid 1234 --window-id 56789 --point 300,420 --out "$env:TEMP\cal_trae"
```

判定（四条都过才允许点击）：

1. `ok: true` —— 综合了下面三条；
2. `delta_pt ≤ 1.5`：指针真的到了你算出的位置；
3. `scale ≈ 1.0`：截图与点击在同一像素空间；
4. `front_ok: true`：窗口真的到前台了（UIPI 拦截会在这里失败）。

然后 Read `<out>.crop.png`，红十字必须压在目标按钮上 —— 这一步不能省，`ok:true` 只管「指针到位」，不管「你量的是不是那个按钮」。

`exit code 2` = 不许点。先看 `hint` 字段，它直接告诉你卡在哪一条。

## 6. 点击与回读

```powershell
# 按元素点（需要 uiautomation；token 一次快照一换）
cua-driver call get_window_state --json '{"pid":1234,"window_id":56789,"screenshot_out_file":"C:\\Temp\\a.png","query":"签到"}'
cua-driver call click --json '{"pid":1234,"window_id":56789,"element_token":"uia:12"}'

# 按像素点
cua-driver call click --json '{"pid":1234,"window_id":56789,"x":300,"y":420}'

# 回读
cua-driver call get_window_state --json '{"pid":1234,"window_id":56789,"screenshot_out_file":"C:\\Temp\\b.png","query":"已签到"}'
```

- `click` 的 `x,y` 是**截图上的像素**，脚本内部换算成屏幕坐标（DPI 感知下等于原值）。
- `stale_element_token`：UIA token 只在一次 `get_window_state` 内有效，重取再点，别复用。
- Electron 在 Windows 上和 macOS 一样，**有时不响应 UIA 的 Invoke**（CodeArts 的「每日领取」就是），回退像素点击 + 回读验证。
- **`query` 只过滤返回结果，不剪枝遍历（v1.0.0 已修）**：早期版本遇到不匹配 `query` 的节点直接弃掉子树，而 Electron 的内容几乎都挂在没有 Name 的 Pane 下，于是带 `query` 常常返回空 —— 2026-12-05 Win11 实测踩到。现在不论是否命中都继续下钻，`query` 只影响哪些元素被返回。
- Trae CN 3.4.28 更极端：整棵 UIA 树只有关闭/恢复/最大化/最小化 4 个按钮，没有 Web 内容元素，**只能走像素**（这不是 bug，是它没做 UIA 暴露）。

## 7. 各 App 的 Windows 入口

原则：这些 App 绝大多数是 Electron，**同一套前端代码**，所以「账号菜单 → 加油站/签到卡 → 领取按钮」的结构和 macOS 一致，`references/<app>.md` 里的「相对特征」描述照样可用；要重新量的只有像素坐标。

| App | Windows 客户端 | 入口（与 macOS 同构） | 成功判据 |
|---|---|---|---|
| Trae CN | 有 | 左下账号行 → 每日领 100 积分 | 按钮变「已领取」/ 文案「今日已领」 |
| WorkBuddy | 有 | 左下账号 → **Buddy加油站** → 卡片「立即领取」 | 「今日已领取」 |
| MiniMax Code | 以官网为准 | 账号菜单 → 每日签到 | 「今日已签到」/ 连签天数 +1 |
| 豆包（工作版） | 有 | 头像 → 今日签到领 200 额度 | 「今日已签到」 |
| CodeArts | 有 | 侧栏 / 首页卡 → 每日签到领 100 积分 | 按钮「今日已领」 |
| AStudio | 以官网为准 | 限时每日福利 → 领取 | 卡片消失 / 「已领取」 |
| 库库AI（GenFlowPro） | 以官网为准 | 签到得网盘 SVIP | 签到成功 toast |
| 商汤小浣熊 | 以官网为准 | **无手动签到**，每天开一次即自动发积分 | 跳过 |

「以官网为准」= 作者没确认过有没有 Windows 客户端。**没有客户端就跳过这一项**，本技能只驱动桌面 App，不操作网页版。

入口路径以 `references/` 对应文件为准；Windows 上先用 `get_window_state` 的 `query` 找按钮文案，比在截图里肉眼找快得多。

## 8. 上手自检清单（第一次务必走完）

1. `cua-driver call list_windows` 能列出窗口 → 基础权限 OK。
2. 随便挑一个 App，`get_window_state` 出图 → 图不是全黑、尺寸与窗口差不多。
3. `calibrate_win.py` 在**那个窗口的任意已知按钮**上跑一次 → `ok:true` 且 crop 十字压准。
4. 点一下那个**无副作用**的按钮（比如打开一个菜单），回读确认菜单开了 → 点击链路 OK。
5. 再按 `SKILL.md` 正式跑一个 App，**只跑一个**，确认成功判据能读出来，再批量。

## 9. Windows 特有的坑

| 现象 | 原因与处理 |
|---|---|
| 点击完全没反应，`front_ok:false` | 目标 App **以管理员权限运行**（UIPI 拦截低权限进程的合成输入）。用管理员身份启动 PowerShell / 你的 Agent 再跑 |
| `scale` 不是 1.0 | DPI 感知失效。确认是**直接**跑 `python cua_driver_win.py`（不要经由会改 DPI 上下文的中间进程）；系统缩放 125%/150% 本身没问题 |
| 截图里内容偏移/被裁 | 窗口被别的窗口挡住 → 必须先 `bring_to_front` 再截，脚本已内置，但置前失败时会截到遮挡物 |
| 指针动了但点不到 | 杀软/安全软件的「模拟点击防护」（火绒、360 等）会拦 `SendInput`。把 Python 加入信任 |
| 刚切完缩放 / 窗口未置前时 UIA 只剩窗口级节点 | Chromium 可访问性树与前台状态相关。实测切到 125% 后首次遍历 WorkBuddy 只有 8 个节点，`bring_to_front` 并等 ~2s 后恢复到 318 个。取元素前先置前再等 1~2s |
| `press_key` 打不出中文 | v1.0.0 已修：非 ASCII 改走 `SendInput` + `KEYBDINPUT.wScan`（WORD 16 位），中文与 emoji（代理对）都能直投，不经输入法。若仍失败，多半是前台窗口不对或目标控件不接受合成输入 |
| Win11 圆角导致边缘差几像素 | 已用 `DWMWA_EXTENDED_FRAME_BOUNDS`；若仍偏，以校准 crop 的实际十字为准重算 |
| 多屏副屏坐标为负 | 正常，脚本按有符号处理；`calibrate` 的 `expected_screen_pt` 为负即说明在第一块屏左侧 |
| 托盘应用没有窗口 | `list_windows` 看不到 = 窗口没创建。先从托盘图标唤起，再列窗口 |
| UWP / 商店版 App 子窗口点不到 | 这类是独立 `ApplicationFrameWindow`，`window_id` 可能不是你以为的那个；挑 `bounds` 与截图一致的那个 |

## 10. 排错顺序（和 macOS 同一套思路）

1. `front_ok` 是不是 false → 权限问题，先解决置前。
2. `scale` 是不是 1.0 → 坐标空间问题。
3. `delta_pt` 是不是超了 → 指针没到位（被钳住 / 屏幕外 / 多屏坐标算错）。
4. crop 里十字压的位置对不对 → 你量错了，重新从最新截图量。
5. 前四条都对但界面没变化 → 点到了但目标不响应，换 UIA token 或换入口。

**前一条不过，不要往下试第二条**。历史上所有点错，都是跳过了其中某一步。

## 11. 待验证清单（欢迎提 issue / PR）

实测环境（2026-12-05）：Windows 11 专业版 `10.0.26200`（25H2）、双屏 1920×1080、Python 3.14.3 / Pillow 12.1.1 / uiautomation 2.0.29、仅 Microsoft Defender。第二轮把 DISPLAY1 临时切到 **125%**（`GetDpiForMonitor` = 120）验证后已改回 **100%**（96）。

- [x] 各 App 在 Windows 上是否真有客户端、版本号
  - 已装：Trae CN **3.4.28**（FileVersion 2.3.110868）、WorkBuddy **5.12.3**、MiniMax Code **3.1.23**、Qoder CN 0.5.17（已暂停）。
  - 豆包：`%LOCALAPPDATA%\Doubao\Application\Doubao.exe`，ProductName = Doubao Launcher，版本 **2.31.4**（Beijing Chuntian Zhiyun）—— 是**普通豆包，不是豆包工作版**，未做签到验证。
  - **未安装**（注册表 Uninstall、`%LOCALAPPDATA%\Programs`、Program Files、下载、桌面均未找到）：CodeArts、AStudio、库库AI（GenFlowPro）、商汤小浣熊，无法验证入口与判据。
- [x] `uiautomation` 的 `BoundingRectangle` 在高 DPI 下是否为物理像素
  - 100% 下已核对（WorkBuddy「收起侧边栏 / 搜索 / 筛选」三点裁图，零误差）。
  - **125% 下验证通过**：WorkBuddy `bounds` 1711×1020 == 截图，UIA「搜索」frame 换算后与截图一致；以「小玉」文本中心校准，crop 十字压在文字上。
  - **150% 缩放未测**。
- [ ] Win11 24H2 上 `DWMWA_EXTENDED_FRAME_BOUNDS` 与截图尺寸的一致性
  - 100% 与 125% 均在 **25H2（26200）** 下验证：截图尺寸 == `bounds`（1440×900、1369×933、1711×1020），`scale = 1.0`。**24H2 本身未测**，故保持未勾选。
- [ ] 火绒 / 360 / Defender 对 `SendInput` 的拦截表现
  - 本机**未安装火绒 / 360**（`SecurityCenter2` 仅 Windows Defender，进程仅 `MsMpEng` 等）→ **未测**。
  - Defender 未拦截：置前、菜单点击、账号行点击均一次成功。
- [x] `Trae CN` / `WorkBuddy` / `MiniMax Code` 在 Windows 上的账号菜单层级是否与 macOS 完全同构
  - WorkBuddy：左下账号「小玉」→ `Buddy加油站 / 去邀约 / 成长计划 / 设置 / 外观 / 检查更新 / 退出登录`，进入后读回「今日已领取」。
  - Trae CN：左下账号「用户…」→ `每日领 100 积分`，按钮读回「已签到」。
  - MiniMax Code：左下账号 → `每日签到 >` → 面板「本轮已连续签到 7 天」，按钮「今日已签到」。
  - 结论：三者层级与 macOS 一致，入口与成功判据可读。

### 高 DPI（125%）实测

- 切换后 `GetDpiForMonitor(DISPLAY1) = 120`，无需注销/重启，屏幕短暂闪烁后生效。
- `get_window_state`：WorkBuddy `bounds` 1711×1020 == 截图 1711×1020，`scale = 1.0`。
- `calibrate_win.py`（WorkBuddy）：
  - 「搜索」按钮中心：`scale = 1.0`、`delta_pt = 0.71`、`front_ok = true`、`ok = true`；
  - 「小玉」文本中心：`scale = 1.0`、`delta_pt = 0.5`、`front_ok = true`、`ok = true`，crop 红十字压在「小玉」上。
- 验证后已改回 100%（`GetDpiForMonitor = 96`）。
- **150% 未测**。

### 两个 bug 的回归（v1.0.0）

- **#1 `query` 剪枝**：WorkBuddy `get_window_state --query 搜索` 返回 2 个元素（`uia:0 ButtonControl 搜索`、`uia:1 ButtonControl 对话内搜索`）→ 修复生效。
  - 但 **Trae CN `--query 签到` 只返回 1 个 `PaneControl`（窗口标题命中「签到」）**，没有 Web 内容按钮；这是 Trae CN 不暴露 UIA 内容树，与 query 无关。
- **#2 中文输入**：记事本窗口 `press_key "签到"` 后，标题变为 `*签到 - Notepad`，正文显示「签到」，状态栏「2 个字符」→ 修复生效。

### §8 自检的关键数字（100% 首轮）

- `calibrate_win.py` 在 Trae CN、WorkBuddy 两个窗口均为 `scale = 1.0`、`scale_uniform = true`、`delta_pt = 0.0`（≤ 1.5）、`front_ok = true`、`ok = true`。
- `get_window_state` 的 `scale` 同为 1.0，截图尺寸等于窗口 `bounds`。

### 第一轮发现并已修复的问题

Windows 实测查出两个真 bug，均在 v1.0.0 修复：

- **#1 `query` 剪枝遍历** → Electron 窗口按文案查元素恒为空。修法：不匹配也继续下钻，`query` 只过滤返回结果；另加 `max_depth=14` 兜底，避免深树遍历卡死。
- **#2 无法输入中文** → `keybd_event` 的 `bScan` 是 BYTE，装不下 Unicode 码位。修法：非 ASCII 改走 `SendInput` + `KEYBDINPUT.wScan`（WORD），并按 UTF-16 码元投递，emoji 代理对也能发。ASCII 单字符仍走原路径（已验证可用，缩小影响面）。
  - 顺带修正结构体定义：不用 `ctypes.wintypes.DWORD`（其底层 `c_ulong` 在非 Windows 上是 8 字节，会把 `INPUT` 算成 56 字节），改用定宽类型，`sizeof(INPUT)` 才是正确的 40。
