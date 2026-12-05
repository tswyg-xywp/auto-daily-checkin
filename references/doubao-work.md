# 豆包工作 — 每日签到领额度

App：`/Applications/DoubaoWork.app`，Bundle `com.work.pc.doubao`（2026-11-18 实测 2.37.3）。
主窗口标题「豆包工作」，1200×800。原生壳 + DoubaoWork Browser 子进程，任务栏外还有 `豆包工作浏览器` 辅助进程，**不用管**。

## 入口

1. 冷启动会先弹「豆包工作上线 21 个专业『工作台』」引导层：点右上角 **×** 关闭（别点「去体验」）。
2. 左侧栏最底部（账号行上方）卡片：**「今日签到领 200 额度」** + 蓝色 **「立即签到」** 按钮。
3. 点「立即签到」→ 顶部 toast **「签到成功」**，卡片整块消失。

## 成功判据

- toast「签到成功」，且左下签到卡消失（两个同时出现）。
- 硬证据（可选）：`~/Library/Application Support/DoubaoWork/sdk_storage/log/saman_frontend_<yyyy.mmdd>.0.log` 里搜
  `sidebar_card_popup_action`，能看到 `"cardCode":"daily_signin" ... "interactionType":"CheckIn"`；
  随后 `sidebar_popup_push_refresh` → `kind":"none""shown":false` 表示卡片已收。

## 账号核对

- 账号行在左下角（本次 `用户47926208608`，user_id `2323739655287076`，「免费体验」）。
- 界面昵称可能先显示旧名（本次先显示 `用户916916`）再刷新成当前昵称，**不要当成切号**。
  以 `~/Library/Application Support/DoubaoWork/Local State` 里
  `saman.local_storage_app_for_web` → `samantha-web-multi-user-profile-store.multiUserProfiles` 为准（只有一条即单账号）。
- 当天日志 `saman_<yyyy.mmdd>.0.log` 搜 `restore login state from pref` 可确认启动时登录的 user_id。

## 异常

| 现象 | 处理 |
|---|---|
| 卡片没有出现 | 可能今日已领（重启后卡片也不会回来）；查日志有无当天 CheckIn。 |
| 点击后只关掉卡片没 toast | 没命中按钮；重新截图量蓝色按钮中心再点一次。 |
| 引导弹层挡住卡片 | 先点引导层右上 ×。 |

## 收尾

```bash
osascript -e 'tell application id "com.work.pc.doubao" to quit'
```

本次实测 osascript 直接退出，无确认框。
