# LobsterAI — 每日积分礼（每日可领 N 积分）

App：`/Applications/LobsterAI.app`，Bundle `com.lobsterai.app`（2026-11-18 实测 2026.11.16）。
主窗口 1280×800（`get_window_state` 出图 1568×980，缩放 1.225）。左下角账号行 label 是「我的」。

## 入口（服务端活动槽决定有没有）

代码里签到卡由 `window.electron.activity.getSlot({placement: ActivityPlacement.DesktopSidebar})`
下发，文案键 `dailyCheckInEntry:"每日积分礼"`。两个入口**二选一出现**：

1. **首页顶部右侧「每日积分礼」**（header 入口）：条件 `startupCreditEntry.resolved && !startupCreditEntry.available`。
2. **账号菜单「每日积分礼」行**（在「免费 / 升级」之后）：同一条件，`showClaimedToday` 打开。
   - 若「用户回馈活动」正在跑（`startupCreditEntry.available`），header 入口被抑制，改用账号菜单。
   - 企业账号（`isEnterpriseAccount`）不出现。

**账号被临时封禁时活动槽不下发 → 两个入口都没有**（2026-11-18 实测，账号菜单只剩 免费/升级、积分额度、用量概览、去充值、邀请好友、意见反馈、退出登录）。这种情况不要硬找，直接跳过并报告。

## 领取与判据

- 卡片文案「每日可领 {N} 积分」+ 按钮「立即领取」。
- 成功：toast「已领取 N 积分」，按钮变「已领取」，再次打开显示「今日已领」；活动期整体领完显示「本期已完成」。

## 已知坑

| 现象 | 处理 |
|---|---|
| 点账号菜单里的行，菜单直接关闭、没跳转 | 该弹层是自绘的，合成点击被当成「点外面」。本次点「积分额度」就这样。改用 header 入口；或 `foreground` 点行内更靠中的位置。 |
| 冷启动先弹「专家广场」推广层 | 点右上角圆形 × 关掉，再找签到入口。 |
| 无法退出 | `osascript quit` 无效；Cmd+Q 会弹自绘确认框「退出 LobsterAI? 退出后，定时任务和 IM 回复将暂停」，合成 click 无效。实测有效：`osascript -e 'tell application "System Events" to tell process "LobsterAI" to key code 36'`（回车 = 确认退出）。 |

## 不要点

- 账号菜单里的「升级」、「去充值」、「退出登录」。
- 首页 banner 里的付费/订阅类入口。

## 收尾

```bash
osascript -e 'tell application "System Events" to tell process "LobsterAI" to key code 36'
sleep 3; pgrep -f "/Applications/LobsterAI.app/Contents/MacOS" || echo "LobsterAI 已退出"
```

## 状态备注

- 2026-11-18：账号被封禁一天，无入口；当天由用户本人下午自行领取。
- 2026-11-19 起：恢复按本文件自动领取。首次真正点「立即领取」时如与上面判据不符，以界面实际为准并更新本文件。
