# 自动每日签到 · 桌面 App AI Skill（macOS / Windows）

> 把「每天点一下领积分」这类重复操作，变成 AI 能独立执行的标准化流程。
> 适用平台：**macOS（原生）** + **Windows 10/11（Beta，见 `references/windows.md`）**。执行者：任意能跑 shell 的 AI Agent。
> MIT 协议，免费使用、可自由修改与分发。

一个可直接被 AI Agent 加载的 skill 包：读完 `SKILL.md` 即可按固定节奏完成 Trae CN / WorkBuddy / MiniMax Code / 豆包工作 / CodeArts / AStudio / 库库AI 等桌面 App 的每日签到。核心是 **校准 → 点一步 → 截图回读** 的循环——每次点击前先验证指针真的落在目标上，点完立刻截图确认，避免点错、误触付费页或「退出登录」。

## 平台支持

| 平台 | 状态 | 驱动 | 入口 |
|---|---|---|---|
| macOS | ✅ 主要维护 | `cua-driver`（系统级 GUI 自动化 CLI） | `SKILL.md` 全流程 |
| Windows 10/11 | ⚠️ Beta，部分真机验证（Win11 25H2 / 100% 缩放；Trae CN、WorkBuddy 已跑通） | `scripts/win/cua_driver_win.py`（同名子命令兼容层） | 先读 `references/windows.md` |

Windows 版不是另一套流程：命令、判定、铁律全部沿用，差异只有三处 —— **投递方式无 foreground/background 之分**、**坐标全链路物理像素（`scale` 必须为 1.0）**、**校准脚本换 `calibrate_win.py`**（多一个 `front_ok` 判定）。

## 快速开始

**macOS**

```bash
# 1) 依赖：cua-driver 在 PATH + 宿主程序已获「辅助功能」「屏幕录制」权限
cua-driver list_windows          # 能列出窗口 = 权限就绪
/usr/bin/python3 -c "import PIL; print('PIL', PIL.__version__)"

# 2) 作为 skill 目录：把本仓库复制到目标 Agent 的 skills 目录并命名为 daily-claim
cp -R . ~/.workbuddy/skills/daily-claim
```

**Windows（PowerShell）**

```powershell
# 1) 装依赖并自检
powershell -ExecutionPolicy Bypass -File .\scripts\win\setup.ps1

# 2) 把 scripts\win 加进 PATH，让 cua-driver 这个名字可用
$env:PATH = "$PWD\scripts\win;" + $env:PATH
cua-driver call list_windows --json "{}"

# 3) 按 references\windows.md 的「上手自检清单」走一遍再正式使用
```

## 平台差异速查（移植/排错时看）

| 依赖 | macOS | Windows |
|---|---|---|
| 驱动 | `cua-driver` CLI | `scripts/win/cua_driver_win.py`（纯 ctypes + Pillow，UIA 可选） |
| 窗口置前 | `osascript` / AX | `SetForegroundWindow` + `AttachThreadInput`（失败=UIPI 拦截） |
| 坐标模型 | 截图像素 → 屏幕点，`desktop_factor` 实测 ≈2 | 全程物理像素，DPI 感知下 `scale` 恒 1.0 |
| 投递方式 | `foreground` / `background` 有讲究 | 无需区分，统一置前 + `SendInput` |
| 元素 | AX（`AXButton` / `AXPopUpButton`） | UIA（`ButtonControl` / `ComboBoxControl`） |
| 权限 | TCC：辅助功能 + 屏幕录制授权 | 无授权弹窗，但目标以管理员运行脚本需同权限 |

> 三平台都需要「先校准再点」。Windows 上的 `scale ≠ 1.0`、`front_ok=false` 都意味着**禁止点击**，`calibrate_win.py` 会直接返回 `ok:false` 和 `hint`。

---

# 交接给 AI 的说明书

> 版本：2026-11-21。本文件是给「接手的 AI」看的：读完这一篇即可独立执行；细节都指向本目录内的 `SKILL.md` 与 `references/`。

## 1. 这是什么

一套用 `cua-driver`（macOS 系统级 GUI 自动化 CLI；Windows 上由 `scripts/win` 提供同名兼容层）代替人在桌面完成**每日签到/领积分**的标准流程。覆盖三块：

| 场景 | App | 刷新时间 |
|---|---|---|
| 本机主 App | Trae CN、WorkBuddy、MiniMax Code | 每日 00:00 |
| 本机扩展 App | 豆包工作、CodeArts、AStudio、库库AI（含免费抽奖抽到 0） | 按自然日 |
| 向日葵远程 Win11 | 远端桌面里的 Trae CN、WorkBuddy、MiniMax Code | 每日 00:00 |

两个常见误解，先说清：

- **没有 API**。所有操作都是「截全分辨率图 → 量坐标 → 校准 → 点击 → 截图回读」。
- **Qoder 与 UTM 虚拟机已暂停**（2026-11-20 起官方取消签到领积分），默认不打开、不操作。只有用户明确要求时才走 `SKILL.md` 里的历史流程 B。

## 2. 运行前提（缺一个都别开工）

下面按 macOS 写；**Windows 的对应前提见 `references/windows.md` §1**（Python 3.9+ / Pillow，无 TCC 授权，但管理员权限的 App 需同权限运行脚本）。

1. `cua-driver` 在 PATH 里：`cua-driver --version` 能出结果。常用子命令：`list_windows`、`launch_app`、`bring_to_front`、`get_window_state`、`click`、`press_key`、`get_cursor_position`，统一用 `cua-driver call <tool> --json '{...}'`。
2. 宿主程序（终端/你的 Agent App）已获得 **辅助功能 + 屏幕录制** 权限（系统设置 → 隐私与安全性）。
3. **脚本一律用 `/usr/bin/python3`**：只有它自带 PIL。`/opt/homebrew` 的 python3 没有 PIL，`aim.py`/`calibrate.py` 会直接 ModuleNotFoundError。
4. 目标 App 都已安装且**已登录**。看到欢迎页/登录页立刻停，凭据由用户本人输入，不代为登录。
5. 本机是 Apple Silicon 实测环境；坐标一律运行时测量，与屏幕尺寸无关。

## 3. 如何安装到别的 AI 上

任选其一：

- **作为 skill 目录**：把整个 `自动 每日签到` 目录复制到目标 Agent 的 skills 目录并改名 `daily-claim`（如 `~/.qoder-cn/skills/daily-claim`、Claude Code 的 `~/.claude/skills/daily-claim`）。入口是 `SKILL.md`。
- **直接读取**：不支持 skill 机制的 AI，把本 README + `SKILL.md` 全文读进上下文，按其中步骤执行；脚本路径换成该目录的实际路径。

文中示例路径写的是 `~/.qoder-cn/skills/daily-claim`，装到别处就把这个前缀替换掉。下文记作 `$SKILL_DIR`。

## 4. 一条命令验证环境

```bash
/usr/bin/python3 -c "import PIL; print('PIL', PIL.__version__)"   # 预期 PIL 11.x
cua-driver list_windows                                            # 能列出窗口 = 权限就绪
```

Windows（PowerShell）：

```powershell
python -c "import PIL; print('Pillow', PIL.__version__)"
cua-driver call list_windows --json "{}"
```

## 5. 执行主循环（整个 skill 只有这一种节奏）

```
校准 → 点一步 → 截图回读 → 再点下一步
```

**每个窗口第一下点击前，必须跑校准脚本**：

```bash
/usr/bin/python3 $SKILL_DIR/scripts/calibrate.py \
  --pid <PID> --window-id <WID> --point <截图像素x,y> --out /private/tmp/cal_xxx
```

- 输出 JSON 里 `ok:true`（偏差 ≤1.5 屏幕点）**并且** Read `/private/tmp/cal_xxx.crop.png` 确认红十字压在目标按钮上，两个都过才允许点击。
- `ok:false`（退出码 2）禁止点击，先排查：窗口不在前台、窗口出屏、坐标量错。
- 之后每次按像素点之前，用 `aim.py` 出 1:1 裁图再看一眼落点：

```bash
/usr/bin/python3 $SKILL_DIR/scripts/aim.py /private/tmp/a.png <x> <y> --bounds <宽x高>
```

这是用户反复强调的硬性要求（「差之毫厘谬以千里」）：**不做校准、凭记忆坐标盲点，视为违规**。

## 6. 十条铁律（摘要，全文见 `SKILL.md` 顶部）

1. 坐标只认**最新全分辨率截图**；禁止在缩放预览图目测；窗口移动/内容轮播后旧坐标作废。
2. 每点一下必须截图回读，禁止连续盲点（历史上盲点曾误触「退出登录」）。
3. **弹层/菜单/弹窗按钮的投递方式：本机 macOS 用 `foreground`，向日葵远程会话内用 `background`**。本机用 background 会被当成「点外面」；远端 foreground 的焦点恢复会把 hover 子菜单立刻关掉。
4. 「点了小窗整块消失」分两种：菜单消失没进功能 = 没点上；签到卡点完自动收起 = **成功**，别重领。
5. **绝不点**：退出登录、开通会员/VIP、升级套餐/计划、去订阅、首次订阅福利、查看详情（付费页）、补签、分享换次数、认证充值类。
6. **成功只看 UI 状态**：按钮变灰「已签到/已领取/今日已签到/今日已领取」、toast「签到成功/领取成功」、连签天数 +1、设计上点完即收的小窗消失。**不记余额、不核积分差额**。
7. 不碰登录、支付、订阅；误入付费页立即关闭。
8. **只关自己开的**：开跑前 `pgrep` 记录哪些 App 原本就在运行，收尾只 quit 本次启动的；用户原有窗口不动。Qoder 宿主永不关。
9. 远端只碰要签到的三个 App；用户的浏览器、表格、聊天等一律不点不关。
10. 退出失败先截图找确认框，不要 `pkill`。

## 7. 执行顺序与收尾

1. 本机主 App（Trae → WorkBuddy → MiniMax；WorkBuddy 走**账号行 → 菜单「Buddy加油站」→ 读卡片按钮**，见 `references/workbuddy.md`；轮播秒点/像素模板两条只作兜底）
2. 本机扩展 App（豆包工作 → CodeArts → AStudio → 库库AI；小浣熊无手动签到直接跳过）
3. 向日葵远程（连上 → 远端三个主 App → 断开 → 按规则关客户端）
4. 收尾记一条当日结果到工作区 `.workbuddy/memory/YYYY-MM-DD.md`（append，不覆盖；没复核成功的项标「未复核」）

同一时间最多开两个 App，领完一个关一个。每段的具体入口、成功文案、异常分支、实测坐标都在 `references/` 对应文件里。

## 8. 目录地图

| 路径 | 用途 |
|---|---|
| `SKILL.md` | 主入口：铁律、校准标准动作、流程 A/C/D 分步、App 总表 |
| `scripts/calibrate.py` | 每窗口第一下点击前必跑：置前 + 缩放推导 + 真实指针回读 + 3× 十字裁图 |
| `scripts/aim.py` | 画十字 + 1:1 局部裁图（复量落点用） |
| `scripts/vmctl.sh` | UTM 虚拟机驱动（**流程已暂停**，仅用户点名时使用） |
| `scripts/win/cua_driver_win.py` | **Windows 兼容层**：同名子命令，纯 ctypes + Pillow，UIA 可选 |
| `scripts/win/calibrate_win.py` | Windows 版校准，契约同 `scripts/calibrate.py`，多 `front_ok` |
| `scripts/win/setup.ps1` · `cua-driver.cmd` | 一键装依赖 · 把兼容层映射成 `cua-driver` 这个名字 |
| `references/windows.md` | **Windows 必读**：安装、坐标模型、各 App 入口、UIPI 拦截、自检清单、待验证项 |
| `references/calibration.md` | 坐标模型、前台判定、无反应排查顺序 |
| `references/local-mac.md` | 本机 cua-driver 通用手法 |
| `references/trae-cn.md` / `workbuddy.md` / `minimax-code.md` | 三个主 App 的分步说明 |
| `references/doubao-work.md` / `codearts.md` / `astudio.md` / `kuku-genflowpro.md` / `auto-credit-apps.md` | 扩展 App 说明 |
| `references/sunlogin-remote.md` | 向日葵远程：连接、远端操作法、更新器处理、异常恢复 |
| `references/qoder-cn.md` | Qoder（**已暂停**，历史参考） |

## 9. 判定「今天做完了」的标准

- 每个目标 App 都满足第 6 节第 6 条的任一 UI 判据，并且有截图证据；
- 本机 = 7 个 App（3 主 + 4 扩展），远端 = 3 个 App；
- 本次自己启动的 App 全部已退出（`pgrep` 复核），用户原有程序与 Qoder 未受影响。

## 10. 汇报格式（交给人看时）

用编号短结论，逐 App 一行：`App 名：✅/⏭️（账号、看到的成功文案）`。另附：

- 异常与意外（例如远端 App 自动更新、弹窗挡路）必须如实写，不美化；
- 没签上的写清原因（例如「今日已签」属正常，不是失败）；
- 不写没有亲眼见到的结论。

## 11. 排错速查

| 现象 | 先查 |
|---|---|
| 点击没反应 | 窗口在前台吗？先 calibrate；`ok:false` 时绝不点 |
| 菜单开了、点了没进功能 | 投递方式反了：本机 foreground / 远端 background |
| 十字画对了但点偏 | 是否把 AX `frame`（屏幕逻辑点）当截图像素用了：截图像素 = (frame − bounds 原点) × 缩放 |
| 远端键盘打不出字 | `press_key` 逐字 + `delivery_mode:"foreground"`；中文先空格上屏 |
| 远端画面越点越偏 | 远端内容会整体漂几像素，旧坐标作废，从最新截图重测 |
| 关 Trae 弹出更新安装器 | 「准备安装」阶段取消无效属正常；进入安装后让官方走完，事后复连核实新版本并如实汇报 |
| WorkBuddy 总是点错卡 | 轮播在动，改用同链像素模板法（`references/workbuddy.md`） |

---

有任何本文件没覆盖的细节，以 `SKILL.md` 与 `references/` 为准（它们包含全部实测记录与踩坑过程）。

---

## 免责声明

- 本技能通过**模拟人类点击**操作本机 App 完成签到，不修改应用数据、不调用私有接口、不代你登录。
- 各 App 的签到规则、界面布局与文案随时可能变动，坐标必须在**当时的最新截图上重新测量**；照抄旧坐标会点偏。
- 仅限个人在遵守各平台用户协议的前提下使用，使用风险自负。

## 许可

[MIT License](LICENSE) © 2026 tswyg-xywp —— 可自由使用、修改、分发，保留版权声明即可。