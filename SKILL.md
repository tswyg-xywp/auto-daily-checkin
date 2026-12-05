---
name: daily-claim
description: 领取桌面 App 的每日签到/积分/权益。三种场景：本机 macOS 三个主 App（Trae CN / WorkBuddy / MiniMax Code）、本机扩展 App（豆包工作 / CodeArts / AStudio / 库库AI / 商汤小浣熊）、向日葵远程的 Win11（三个主 App）。Windows 原生支持见 scripts/win（Beta）：同一套命令与判定，差异只有投递方式、DPI 坐标模型、校准脚本三处。Qoder 与 UTM 虚拟机已暂停（官方取消签到领积分，不再打开）。当用户说「每日签到」「领取每日积分」「远程也领一下」「帮我点领取」，或需要周期性重复领取时使用。默认顺序：本机主 App → 本机扩展 App → 向日葵远程；收尾只关闭本次自己启动的 App。
---

# 每日权益领取

三种场景共用同一节奏：**校准 → 点一步 → 截图核对 → 再点下一步**。

- **流程 A 本机 macOS 主 App**：`cua-driver` 直接驱动 Trae CN / WorkBuddy / MiniMax Code。
- **流程 C 向日葵远程**：`cua-driver` 驱动本机向日葵客户端里的 Win11 桌面（Trae / WorkBuddy / MiniMax 三个主 App）。
- **流程 D 本机扩展 App**：豆包工作 / CodeArts / AStudio / 库库AI 逐个领取；商汤小浣熊无手动签到（自动发积分），跳过即可。

默认按 A → D → C 的顺序跑（用户习惯）。**Qoder（本机/VM/远端）与 UTM 虚拟机已暂停**：2026-11-20 起官方取消签到领积分，不再打开。

## 平台分支：Windows（Beta）

下面所有命令在 Windows 上**照抄可用**，只要把 `cua-driver` 换成 `scripts/win/` 里的兼容层（`cua-driver.cmd` 包装了 `cua_driver_win.py`，子命令同名同参数）。细节见 `references/windows.md`，**Windows 首次使用必须先读那一篇**。

三处差异，其余不变：

1. **投递方式没有 foreground/background 之分** —— `delivery_mode` 参数被忽略，统一「置前 + SendInput」。铁律 3 在 Windows 上不适用。
2. **坐标全链路物理像素** —— 进程声明 Per-Monitor DPI Aware，`desktop_factor` 恒为 1.0、`scale` 必须为 1.0。**`scale ≠ 1.0` 说明 DPI 感知失效，此时禁止点击**。
3. **校准脚本换成 `scripts/win/calibrate_win.py`** —— JSON 契约与 `scripts/calibrate.py` 完全一致，`ok` 额外要求 `front_ok`（置前失败 = 目标以管理员权限运行，被 UIPI 拦截）。

找不到 App 装在哪：先 `cua-driver call list_windows --json "{}"`，返回的 `pid` / `window_id`(HWND) / `app_name`(exe) 就是后续所有命令的定位依据，不要硬编码路径。

## 全局铁律（都是真踩过的坑）

1. **坐标只认最新全分辨率截图**：窗口内截图像素，左上原点。窗口移动、卡片轮播后旧坐标立即作废；**禁止在缩放后的预览图目测**（会偏 20~30px），量点一律用 1:1 裁图。
2. **每步必回读**：一次点击后立刻截图确认出现预期变化（菜单/弹窗/成功文案），**禁止连续盲点**——曾盲点到「退出登录」把用户账号登出。
3. **弹层、菜单、弹窗按钮：本机 `foreground`、远端 `background`**：本机 Mac 上账号菜单/签到卡/权益弹窗的按钮用 `background` 合成点击会被当成「点外面」，表现是菜单/弹窗整个消失但什么也没发生。**向日葵远程会话里相反**：`background` 合成事件会被转发成真实输入，菜单/浮层/子菜单都可用；`foreground` 的「恢复先前前台」会让远端 hover 型子菜单开后立即关闭（11-20 MiniMax「每日签到 >」foreground 两次只到 hover 态）。点主界面控件才用默认 `background`。
4. **弹窗消失要分清类型**：点菜单/导航项后整块消失但没进功能 = 没点上，重开重点；**点的是签到/领取按钮，且该小窗本来就点完即收（初次打开浮出的「今日积分/每日签到」卡）→ 整窗消失就是成功**，不要重开重领。普通活动弹窗（如 Qoder 权益中心）消失但按钮没变，仍按没点上处理。
5. **绝不点**：`退出登录`、`开通会员/VIP`、`升级套餐`、`去订阅`、`首次订阅福利`、`升级计划`。误入付费页立即关闭。
6. **已领判断**：只看界面状态——按钮变灰、文案「已领取/已签到/今日已签到/今日已领取」、卡片/小窗消失、连续签到天数 +1。任一成立即今日已领，直接跳过，不重复点。**不记、不核余额**。
7. **不碰登录**：出现欢迎页/登录页就停下，凭据由用户本人输入。
8. **只关自己开的**：开跑前先记录哪些 App 已在运行，收尾只 `quit` 本次启动的；原本开着的只领取、不退出、不动窗口。**Qoder 是当前会话宿主，永远不关。**
9. **远端只碰要签到的四个 App**：用户自己的浏览器、交易软件等一律不点、不关。
10. **按刷新时间判断「今天」**：Trae / WorkBuddy / MiniMax 按 **00:00** 刷新。凌晨领过的当天不可再领。Qoder 已暂停。
11. **element_token 一次快照一换**：报 `stale_element_token` 就重新 `get_window_state`，别复用旧 token。
12. **退出失败先截图找确认框**，不要 `pkill`。
13. **未确认前台不点击**：窗口不在前台时点击会被系统吞掉，表现是「点了没反应」，看着像坐标错、其实是焦点错。每窗口第一次点击前先走「点击前校准」。
14. **落点先画十字**：`scripts/aim.py` 标出落点并看 1:1 局部图，确认压在目标上再 `click`。2026-11-09 就是因为跳过这步，往下偏 25px 点到了「首次订阅福利」卡片。
15. **自绘弹层里点「行」可能只关菜单**：商汤小浣熊的账号菜单是自绘的，合成点击会被当成「点外面」，表现为菜单整块消失但没跳转。遇到就改走别的入口（首页卡片/header 按钮），最多试两次，别连点。
16. **每进一个新窗口，先跑校准脚本再点第一下**（2026-11-19 用户硬性要求：差之毫厘谬以千里）。`calibrate.py` 返回 `ok:true` 且 `.crop.png` 十字压在目标上，才允许点击；`ok:false`（退出码 2）禁止点击，先排查。
17. **指针够不到就别点**：`calibrate.py` 的 `expected_screen_pt` 超出屏幕（本机 1728×1117 点）时会报大偏差（本次 VM 窗口底部出屏，delta 76pt）。先把窗口挪回屏内，再校准。
18. **菜单/弹层每次重开位置都会漂**：同窗口两次打开账号菜单，菜单项 y 可能差 ~25px。**每次从最新截图/最新 AX frame 重新量**，不复用上一次的点。

## 点击前校准（流程 A/B/C/D 通用，每个窗口第一次点击前必做）

**标准动作：`scripts/calibrate.py` 一次跑完「置前 → 取缩放 → 真实移动指针 → 回读偏差 → 裁 1:1 十字图」。**

```bash
/usr/bin/python3 ~/.workbuddy/skills/daily-claim/scripts/calibrate.py \
  --pid P --window-id W --point <截图像素x,y> [--no-front] --out /private/tmp/cal_xxx

# 输出关键字段：scale / desktop_factor / expected_screen_pt / actual_screen_pt / delta_pt / ok
# 同时写 <out>.png（整窗）和 <out>.crop.png（3× 放大 70px 区域 + 红十字）
```

判定顺序（两个都过才点）：

1. `ok: true`（delta ≤ 1.5pt）——证明「指针真的能到你算出的屏幕位置」。`ok:false` 退出码 2，**禁止点击**。
2. Read `<out>.crop.png`，红十字必须压在目标行/按钮上——证明「你量的截图像素就是目标」。2026-11-19 就出现过 delta 0.8 但十字偏高 15px（量的行不对）。

> **`ok:true` 不等于「量对了」**：它只管指针到没到你算的那个屏幕点。2026-12-02 Trae「签到」把换算写成了**除**缩放，delta 0.9 照样 ok，crop 一看落在空白处。两条都过才点，crop 不对就重算，别原地连点第三次。

坐标模型（2026-11-19 实测）：

- `click` 的 x,y = **窗口截图像素**（左上原点）。
- `move_cursor(scope:"desktop")` 收到的是**原生像素**，本机实测为屏幕点 × 2（脚本用运行时探针自动推导 `desktop_factor`）。
- `get_cursor_position` 返回屏幕点。
- 缩放 = 截图宽 / bounds 宽；窗口 resize 后旧值作废。
- **AX 元素 `frame` = 屏幕逻辑点**（不是截图像素）。口诀：**先减原点，再乘缩放**——
  `px = (frame − 窗口 bounds 原点) × 缩放`，反推屏幕点才用除。11-20 把 frame 当截图像素用过，12-02 又把乘写成过除，两次都点了空。
  乘错成除 = 把「离窗口原点的距离」压扁（本例系数 0.337），**越靠右下偏得越狠**；「上面的控件好使、下面的点不到」先怀疑换算方向。

- **脚本一律 `/usr/bin/python3`**（自带 PIL 11.2.1）；`/opt/homebrew` 的 `python3` 没有 PIL，aim/calibrate 会直接 ModuleNotFoundError。

其余三件事：

1. **置前并确认**：`bring_to_front`（必带 pid + window_id）→ 窗口左上角红黄绿按钮仍是灰色 = 还没前台，别点。`--no-front` 只用于菜单已打开/不愿再激活时，前提是前面已经验证过前台。
2. **1:1 量点 + 画十字**（没有 calibrate 时的旧方法）：
   ```bash
   /usr/bin/python3 ~/.workbuddy/skills/daily-claim/scripts/aim.py /private/tmp/a.png <x> <y> --bounds 1320x800
   ```
3. **能 AX 就 AX**：有 `element_token` 按 token 点；但 **Electron 有时不响应 AX action**（2026-11-19 CodeArts「每日领取」token 点击无效），回退像素点击并回读验证。菜单打开时 Electron 才会暴露 `AXMenu/AXMenuItem`。

**窗口出屏**：`expected_screen_pt` 超出屏幕时指针被系统钳住，delta 会异常大。先挪窗口：

```bash
osascript -e 'tell application "System Events" to tell process "UTM" to set position of window "<标题>" to {82, 240}'
```

## 流程 A：本机 macOS App

### 步骤 0：先分清哪些 App 是「我打开的」

```bash
for b in "Qoder CN" "Trae CN" "WorkBuddy" "MiniMax Code"; do
  pgrep -f "/Applications/$b.app/Contents/MacOS" >/dev/null \
    && echo "$b: 已在运行（只领，不关）" || echo "$b: 未运行（我启动，我负责关）"
done
```

- 把「未运行」的名单记下来，收尾只关这些。Qoder 无论如何不关。
- 同时最多开两个 App，领完一个关一个，别把四个一起摊在桌面。

### 步骤 1：启动（只启动没开的）

```bash
cua-driver call launch_app --json '{"bundle_id":"cn.trae.app"}'          # Electron 冷启动约 5~10s
cua-driver list_windows                                                  # 拿 pid + window_id
cua-driver call bring_to_front --json '{"pid":P,"window_id":W}'
```

- `bring_to_front` 必须带 pid + window_id，否则只返回候选列表、不置前。
- 新窗口等 1~2 秒再截，避免截到空白首帧。
- 窗口标题可能只是通用名（Trae 是 `Agent`、WorkBuddy 是 `WorkBuddy`），按 app_name + 尺寸认。

### 步骤 2：领取（点一步核一步）

```bash
# 截 AX 树 + 截图（截图必须写 /private/tmp）
cua-driver call get_window_state --json '{"pid":P,"window_id":W,"screenshot_out_file":"/private/tmp/a.png","query":"签到"}'

# 点 AX 元素（账号菜单/弹层/弹窗按钮统一 foreground）
cua-driver call click --json '{"pid":P,"window_id":W,"element_token":"s........:N","delivery_mode":"foreground"}'

# 复查（新截图 + 关键文案）
cua-driver call get_window_state --json '{"pid":P,"window_id":W,"screenshot_out_file":"/private/tmp/b.png","query":"已签到"}'
```

- 优先 `element_token`；只有 AX 里找不到控件（canvas、自绘卡片）时才按截图坐标点。
- 任何一次点击后都要看到成功文案或按钮/卡片状态变化才算完成，不靠「应该成功了」。

| App | Bundle ID | 入口 | 成功判据 |
|---|---|---|---|
| Trae CN | `cn.trae.app` | 左下角用户名 → 「每日领 100 积分」→「签到」 | 按钮变「已签到」 |
| WorkBuddy | `com.tencent.workbuddy.mac` | **左下角账号行 → 菜单「Buddy加油站」→ 卡片按钮**（首选） | 卡片变「今日已领取」或 toast「领取成功」 |
| MiniMax Code | `com.minimax.agent.cn` | 左下角账号 → 每日签到 → 「签到得 N」 | 点后卡片自动收起/消失，或重开显示「今日已签到」 |

WorkBuddy 专项（2026-11-21 更新，**优先第一条**）：

- **首选：账号行 → 菜单「Buddy加油站」→ 读卡片按钮**。进面板后轮播会被重置并停在每日卡上，慢慢截图再点也不会换卡；本机与远端各一次成功。按钮灰「今日已领取」即收工，仍是「立即领取」才点。
- **轮播卡已变 4 张，按钮文案不再唯一**（查看详情 / 立即使用 / 立即前往 / 立即领取）：按坐标点或按「立即前往」找按钮会误点成活动卡（2026-11-21 就点进过「成长计划」页）。**看到「立即前往 / 查看详情 / 立即使用」= 不是每日卡，别点**。
- 以下两条只在账号菜单路径失效时兜底：11-19 的「秒点法」、11-20 的「同链像素模板法」（`references/workbuddy.md`）。
- 卡片已变「今日已领取」即成功（即使没截到 toast）。
- 窗口最小化后 `bring_to_front` 返回 partial、AXMinimized 设置报 -10006：用 `open -a /Applications/WorkBuddy.app` 恢复。

### 步骤 3：收尾（只关本次启动的）

```bash
osascript -e 'tell application id "cn.trae.app" to quit'
osascript -e 'tell application id "com.tencent.workbuddy.mac" to quit'
osascript -e 'tell application id "com.minimax.agent.cn" to quit'
sleep 3
pgrep -fl "Trae CN|WorkBuddy|MiniMax Code" || echo "本次启动的 App 已全部退出"
```

## 流程 B：UTM 虚拟机（Qoder CN）— 已暂停

> **已暂停（2026-11-20）**：Qoder 官方取消签到领积分，默认流程不再启动 UTM 虚拟机；以下内容仅作历史保留，用户明确要求时才执行。

### 步骤 0：打开 UTM，启动两台 Ubuntu

```bash
S=~/.workbuddy/skills/daily-claim/scripts/vmctl.sh
$S open                                     # 打开 UTM app，等进程起来（≤15s）
$S up "Ubuntu 24.04 VM-A" "Ubuntu VM-B"   # 启动并等每台窗口出现（≤180s/台）
$S list                                     # 确认窗口标题（后续命令要用）
```

- 已开着的 VM 会被 `up` 识别为 `already running`，不会重复启动。
- `up` 只保证窗口出现，不保证进入桌面：接着对每台 `shot` 看到桌面/任务栏后再开始点。开机瞬间可能读到「Display output is not active.」，等 10~15 秒再截。
- 窗口尺寸会变（开机时可能 800×640，进桌面后恢复 1280×840），**每次点击前都以最新 `shot` 的分辨率和坐标为准**。
- 启动慢超过 180s 时报错属正常，用 `$S status "<VM>"` / `$S list` 轮询，不要重复 `start`。
- 进桌面时若弹「Ubuntu 24.04 出现了内部错误」，点「不发送」关掉，不要提交报告。

### 步骤 1：逐台领取

```bash
$S vms                       # utmctl：哪些 guest 在跑
$S list                      # 哪些 VM 窗口可见（拿标题做参数）
$S raise "<窗口标题>"        # 抬到最前（必做，两台窗口几乎完全重叠）
$S shot  "<窗口标题>" /tmp/v.png   # 然后 Read /tmp/v.png 量坐标
```

每台 VM 内：

0. **先跑校准**：`calibrate.py --pid <UTM pid> --window-id <该 VM 的 window_id> --point <用户名行>`，`ok:true` + crop 十字压住用户名才点。窗口底部出屏时（本机屏高 1117 点、窗口 @y380 高 840 → 底边 1220）会报 delta ~76pt，先用 System Events 把窗口 position 挪到 y≈240 再校准。
1. `raise` → `shot`，确认 Qoder 主界面可见（没启动就先在 guest 里打开 Qoder）。
2. 点左下角**用户名文字**（不要点头像：头像贴着 Dock 边缘，x 偏 1px 就命中 Dock）。
3. `shot` 确认账号菜单出现 → **重新量「权益中心」坐标**（菜单每次重开 y 会漂 ~25px）→ `click "<窗口>" x y foreground`。
4. `shot` 确认弹窗「专属活动权益 / 立即查收」→ `foreground` 点「领取」。若按钮已是灰色「已领取」+ 倒计时 → 今日已领，跳到第 6 步。**若弹窗只有「首次订阅福利 / 查看详情」→ 今日无领取入口，不点查看详情，直接关 ×。**
5. `shot` 确认出现「领取成功，Credits 已到账」且按钮变灰打勾。没出现就重开权益中心复查后再点，最多两次。
6. 点弹窗右上角 × 关闭（同样先校准）。

### 步骤 2：关机收尾（三步，顺序不能乱）

```bash
$S shutdown "Ubuntu 24.04 VM-A"
$S shutdown "Ubuntu VM-B"          # 默认 --request：走 guest 的 ACPI 正常关机
$S vms                              # 确认全部是 stopped 再往下走

$S closewin "Ubuntu 24.04 VM-A"   # 先关 VM 窗口（VM 仍留在 UTM 列表里）
$S closewin "Ubuntu VM-B"
$S list                                  # 确认 VM 窗口都没了

$S quit                                  # 最后退出 UTM app（有 guest 还在跑会拒绝执行）
pgrep -x UTM || echo "UTM 已退出"         # 收尾确认只用 pgrep
```

- **先关机，再关窗口，最后退 app**：VM 还跑着就关窗口会让 guest 后台继续跑或弹确认框。
- `closewin` 只关窗口，不删除虚拟机；下次 `up` 仍能正常启动。
- 退 app 失败（10 秒仍在跑）通常是还有弹窗/确认框，截图报告用户，不要 `pkill`。
- **`quit` 之后不要再跑 `vms`/`status`/`shutdown`/`closewin`**：`utmctl` 在 UTM 未运行时会把 app 自动拉起来（2026-11-05 实测）。
- 关机优先 `--request`（实测 4 秒完成）；60 秒仍未停 → 报告用户确认后再 `--force`/`--kill`。

## 流程 C：向日葵远程 Win11

客户端 `贝锐向日葵`（引擎名 AweSun），Bundle `com.oray.sunlogin.macclient`。远端是 Win11（居中任务栏；旧文写 Win10 系沿用，操作无差别），同样三个主 App（Trae / WorkBuddy / MiniMax；Qoder 已暂停）。细节与实测坐标见 `references/sunlogin-remote.md`。

### 步骤 0：打开客户端并连上

```bash
cua-driver call launch_app --json '{"bundle_id":"com.oray.sunlogin.macclient"}'
cua-driver list_windows        # 客户端窗口「向日葵远程控制」+ 已连接时的会话窗口（标题=设备名，如 Administrator）
```

- 客户端窗口可能在屏幕外：若所有窗口 `is_on_screen=false`、`set_window_frame` 报 `window_id … has no matching AXWindow`，**退出客户端再重开**（唯一实测有效的恢复手段）。`osascript quit` 可能返回 `-128 用户已取消`，但主进程确实会退出——用 `ps -p <pid>` 判断，别信退出码。
- `AweSun_Helper -m server` 是安装时就常驻的后台服务，不是本次开的客户端，不用管。
- 设备卡片右侧两个圆形图标：**左边是「远程桌面」，右边是「远程文件」**。点右边会打开文件管理，按 AX 右上角关掉再点左边。
- 客户端还会弹居中大广告（「全球会员低至 188 元/月」，1568×1004 截图 × ≈ (1101,341)）：点连接后会话窗口没出现时先看是不是广告挡着，关掉再点一次图标（11-20 实测）。

### 步骤 1：在远端领取

- 会话窗口出现后**先跑 `calibrate.py`**（pid=向日葵 pid、window_id=会话窗口）再点第一下；每个新窗口/新弹层都按「校准 → 点一步 → 回读」走。
- 三个 App 的入口和成功判据与本机一致；**远端会话内菜单/浮层/子菜单一律 `background`**（见铁律 3）；**Qoder 已暂停，不启动**。
- **不要凭任务栏图标猜 App**：远端任务栏是 Win11 居中样式，图标随开关 App 增减会左右移动。但 2026-11-19 复核 8 张会话截图，开始按钮稳定在 x≈468（1568 宽截图），**此前记的「整体右移 200px」未复现**，当时多半是把桌面图标/不同缩放混在一起比了。仍优先用桌面快捷方式图标启动：单击图标 → `press_key Return`。CLI 两次 click 间隔 > 双击阈值，永远拼不成双击；`click_count:2` 也不生效。图标位置相对稳定（左下 3 列：Qoder CN/WorkBuddy 在第一排，MiniMax/TRAE CN/Hermes 在第二排），每次以新截图为准。
- **不要用 `type_text` 做开始菜单搜索**：会话窗口有同进程的客户端兄弟窗口，`type_text` 直接报 `same_pid_keyboard_ambiguity` 拒绝；强加 `foreground` 会打出乱码。**键入用 `press_key` 逐字 + `delivery_mode:"foreground"`**（background 键投递进不了远端：11-20 搜索框只有光标没有字符）；远端中文输入法处于候选态时先按空格上屏再点结果。11-20 trae / minimax 均此法成功。
- **hover 型子菜单必须 `background` 展开**：MiniMax「每日签到 >」foreground 点只到 hover 态或开后即关（焦点恢复）；background 点开即展开且保持，卡内「签到得 N」按钮也可 background 点。**远端不要用 `move_cursor` 悬停战术**（指针不一定落到远端对应位置）。
- **远端画面会整体漂几个像素**：两张截图之间 bounds/缩放不变但内容整体位移（11-20 菜单行 681→687），旧坐标一律从最新截图重测。
- Electron 冷启动要等 8~12 秒再截图，别对着白屏点。
- **远端剪贴板不同步**：`clipboard_write` + Ctrl+V 粘贴不进去，直接键盘输入。
- 启动 Trae 可能带出 `wsl.exe` 控制台窗口，点它右上角 ✕ 关掉。
- 关闭 App 点 Windows 风格 ✕（窗口右上角三键「— □ ✕」的最后一个），别点 □。多窗口叠加时先裁右上角 1:1 图分清两个 ✕（前面窗口的 ✕ 在黄/白标题条里）。
- **关 TRAE CN 可能触发待更新安装器**（「安装 - TRAE CN (User)」）：「正在准备安装」阶段「取消」**灰置无效**（11-20 实测点了没反应）；一旦进入「正在安装/Extracting files」就**让官方流程走完**，硬取消有半装风险；装完自动退出、不一定拉起 App。会话还在时建议启动一次核实新版本能正常打开再关（11-20 曾专门复连核实：主界面/账号行/当日积分均正常）；这次意外更新要如实报告用户。
- 右下角会反复弹向日葵 VIP 提示（「免费通道现在有点挤」/「开通会员」/「免费版偶尔会有卡顿」）：**不点开通会员**，点「取消」；弹窗位置会在右下角小幅漂移，每次重新量。
- 每次领取完用账号菜单核对当前账号，远端可能登录着和本机不同的账号。

### 步骤 2：收尾

1. 逐个关掉本次打开的远端 App（只点各自 ✕），保留用户自己的程序（本次保留已开着的 WorkBuddy 与表格窗口）。
2. 断开远程会话：点会话窗口顶部向日葵标签栏的 ×（1481×866 窗口 → 截图 1568×916，× 在截图 ≈ (321,22)；先 calibrate）→ 会话窗口消失。
3. **本机向日葵客户端**：开跑前若已在运行（用户自己的），**保持运行不退出**（用户历史要求「远程签到后不要关闭本机的向日葵」）；只有本次自己启动的才 quit：`osascript -e 'tell application id "com.oray.sunlogin.macclient" to quit'`（返回 -128 正常），`ps -p <pid>` 确认。

## 流程 D：本机扩展 App

顺序：豆包工作 → CodeArts → AStudio → 库库AI →（小浣熊无手动签到，自动到账，跳过即可）。
节奏同流程 A：`pgrep` 记谁原本开着 → `launch_app` → `bring_to_front` → 截图 → 点一步核一步。
逐个领完立刻退，同一时间最多开两个。

| App | 路径 / Bundle ID | 入口 | 成功判据 |
|---|---|---|---|
| 豆包工作 | `/Applications/DoubaoWork.app` `com.work.pc.doubao` | 左侧栏底部卡「今日签到领 200 额度」→「立即签到」 | toast「签到成功」+ 卡片消失 |
| CodeArts | `~/Downloads/CodeArts.app` `com.codearts.work` | 左下账号 →「活动福利 ›」→「每日签到领100积分 · 每日领取」 | toast「领取成功」+ 按钮「今日已领」 |
| AStudio | `/Applications/AStudio.app` `cn.xfyun.acode` | 左下卡「限时每日福利」→「领取」 | 福利卡消失（无 toast） |
| 库库AI | `/Applications/GenFlowPro.app` `com.baidu.GenFlowPro` | 账号行右侧「签到」/ 浮卡「立即签到」→ 再点「去抽会员 (N)」把今日次数抽完 | 今天格「已签」+ 抽奖次数 N 归 0 |
| 商汤小浣熊 | `/Applications/商汤小浣熊.app` `com.sensetime.desktop.raccoon` | 无手动签到；登录即发 300/日 | 无需操作，不核余额 |

- 冷启动常见推广层/引导层（豆包引导页等）：先点 × 关掉再找入口。
- 宁可不领也不点：升级/开通会员/去充值/认证/补签/分享换次数。
- **库库AI 的抽奖是签到的下一步**：已获用户长期授权（2026-11-18「以后的由你负责」），签完立刻把「去抽会员 (N)」的次数抽到 0，只消耗已有次数、不做任务换次数。
- 细节见 `references/` 下各 App 文件。

## 刷新时间与「今天」的判断

| App | 刷新时间 | 备注 |
|---|---|---|
| Trae CN / WorkBuddy / MiniMax Code | 每日 00:00 | 凌晨领过，当天再来就是「已签到」 |
| 商汤小浣熊 | 每日 00:00 | 代码文案实测；自动发积分，不用点 |
| 豆包工作 / CodeArts / AStudio / 库库AI | 未单独实测 | 按自然日处理：当天看到「今日已领/已签/已签到」就跳过 |

## 收尾：记一条当日结果（默认执行，失败不影响领取结论）

三个流程都跑完后，往**当天的工作日志追加一小段结果**，方便下次对账（例如「昨天 Trae 是已领还是没领」）。

- 目标文件：当前工作区的 `.workbuddy/memory/YYYY-MM-DD.md`；**已存在就 append，不存在就 `mkdir -p` 后新建**，绝不覆盖。
- 没有工作区（或用户明确不要记录）就跳过，不另建目录、不写别处。
- 一条流水账即可，**只写可回读的事实**，不写推测：

```markdown
## HH:MM 每日签到（daily-claim）
- 流程 A 本机：Trae CN +100（领完退出）；WorkBuddy 今日已领取；MiniMax 今日已签到（连续 N 天）
- 流程 D：豆包 +200 额度；CodeArts 每日领取；AStudio 福利卡消失；库库 签到 + 抽奖 N 次归 0；小浣熊跳过
- 流程 C 远端：TRAE / WorkBuddy / MiniMax 三个均「今日已领/已签」；会话已断开，向日葵已退出
- 异常与经验：<顺手记一条今天新踩的坑，没有就省略>
```

- 结果里有**没复核成功的项**（点了但没回读到「已领」文案）要在这里如实标「未复核」，别写成已完成。

## 多 App 扩展

- 每个 App 的分步说明放 `references/<app>.md`：入口路径、菜单项顺序、关键文案、成功判据、异常分支。
- 坐标一律写「相对特征」（如「用户名文字行」「底部输入框上方第一行按钮」），不写死像素；每次从新截图量。
- 领取属于低影响、可重复的常规操作，用户明确要求时可直接执行；涉及登录、支付、订阅一律停下确认。

### 遇到没见过的新 App：按通用流程类推，不用先逐个实测

签到这件事的**流程和道理是通用的**，换 App 只换入口坐标和判据文案，步骤不变。遇到 `references/` 里没有的新 App，直接按下面的固定套路走一遍即可，不需要先验每个 App：

1. **启动并识别窗口**：只启动没开的；按 app_name + 窗口尺寸认窗口（标题可能只是通用名）。
2. **找入口**：左下角头像 → 账号菜单 → 找「每日签到 / 领积分 / 加油站 / 权益中心」这类字样；菜单每次重开位置可能漂移，从最新截图量。
3. **校准**：这个窗口第一次点击前必跑 `calibrate.py`（或 Windows 的 `calibrate_win.py`），确认 `ok=true`、`delta_pt<=1.5`；失败就别点。
4. **点一步、核一步**：点入口 → 新截图 + AX 树 → 找到签到按钮 → 再校准（必要时）→ 点击 → 立刻截图回读。绝不连续盲点。
5. **认成功判据**：出现「今日已领取 / 已签到 / 连续 N 天 / 积分 +N」任一文案才算成功；找不到判据就如实标「未复核」，不要写成已完成。
6. **守住红线**：`退出登录 / 开通会员 / 升级套餐 / 去订阅` 一律不碰；遇到登录页、支付页停下交用户。
7. **收尾**：只关本次自己启动的 App；记一条当日结果。

要把新 App 固化进 skill 时，照 `references/<app>.md` 的格式补一份（入口路径 / 菜单顺序 / 关键文案 / 成功判据 / 异常分支），坐标写相对特征、每次从新截图量。这样积累的是方法论，而不是一串会过期的坐标——所以不必为了「全 App 覆盖」去逐个实测，流程在，遇到新的自然能类推。

## 资源

- `scripts/vmctl.sh` — UTM 全生命周期：`open` / `up` / `vms` / `status` / `shutdown` / `closewin` / `quit`，以及 `list` / `raise` / `shot` / `click` / `zoom` / `key` / `cursor` 驱动窗口。**UTM 流程已暂停，脚本保留。**
- `scripts/win/cua_driver_win.py` — **Windows 兼容层**：同名子命令（list_windows / launch_app / bring_to_front / get_window_state / click / move_cursor / get_cursor_position / press_key），纯 ctypes + Pillow，UIA 元素树可选。
- `scripts/win/calibrate_win.py` — Windows 版校准，契约与 `scripts/calibrate.py` 一致，多 `front_ok` 判定。
- `scripts/win/setup.ps1` / `cua-driver.cmd` — 一键装依赖 / 把兼容层映射成 `cua-driver` 这个名字。
- `references/windows.md` — Windows 安装、坐标模型差异、各 App 入口、UIPI 与杀软拦截、上手自检清单、待验证项。
- `scripts/calibrate.py` — **每个窗口第一下点击前必跑**：置前 → 算缩放 → 真实移动指针 → 回读 delta → 输出 3× 十字裁图；`ok:false` 退出码 2，禁止点击。
- `scripts/aim.py` — 纯画十字：在整窗截图上画十字、输出 1:1 局部裁图（没有 calibrate 的窗口/已校准后复量用）。
- `references/calibration.md` — 坐标源、前台判定、无反应排查顺序、各入口校准记录表。
- `references/local-mac.md` — 本机 cua-driver 通用手法：坐标/缩放、置前、stale token、锁屏检测、开关 App 规则。
- `references/qoder-cn.md` — Qoder CN 权益中心（**已暂停，仅历史参考**）。
- `references/trae-cn.md` — Trae CN「每日领 100 积分」签到。
- `references/workbuddy.md` — WorkBuddy「Buddy加油站」每日积分。
- `references/minimax-code.md` — MiniMax Code「每日签到」积分。
- `references/sunlogin-remote.md` — 向日葵远程 Win11：连接、远端 App 启动、收尾、异常恢复。
- `references/doubao-work.md` — 豆包工作「今日签到领 200 额度」。
- `references/codearts.md` — CodeArts「每日签到领100积分」。
- `references/astudio.md` — AStudio「限时每日福利」100 积分。
- `references/kuku-genflowpro.md` — 库库AI（GenFlowPro）每日签到得网盘 SVIP。
- `references/auto-credit-apps.md` — 商汤小浣熊：无手动签到，每日积分自动到账。
