# miniprogram — 原生微信小程序客户端

软考通关（softexam-pass）原生微信小程序代码目录（Step 3 实施）。

## 架构约束
- **渲染引擎**：强制使用标准 **WebView** 渲染（`app.json` 禁止启用 `renderer: "skyline"`）。
- **设计系统**：严格复用 [design-system/tokens.css](../design-system/tokens.css) 与 [design-system/MASTER.md](../design-system/MASTER.md) 规范（375px = 750rpx、右上胶囊预留 96px、同屏活跃模糊层 `≤ 3`、带 `@supports not (backdrop-filter)` 实底降级）。
- **核心能力**：4-Tab 悬浮 Liquid Glass TabBar、Fitness 通关三环、GitHub 365 天绿格子热力图、沉浸刷题页（选项乱序、一材多问、`2×2` 公式网格、手写草稿板）、游客免登录先用 + 按需 `wx.login` 合并云端进度、地铁弱网离线队列。
