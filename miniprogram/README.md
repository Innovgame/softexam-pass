# miniprogram — 原生微信小程序客户端（标准 WebView 版）

软考通关（`softexam-pass`）原生微信小程序客户端，采用 **WXML + WXSS + JS + JSON** 与**标准 WebView 渲染（严格禁用 Skyline）**，1:1 对齐 `design-system/prototype.html` 与 `design-system/MASTER.md` 的 iOS 26 Liquid Glass × Apple Health / Fitness / App Store 视觉与交互规范。

## 架构与合规红线
- **渲染引擎**：严格使用标准 **WebView** 渲染，`app.json` 与所有页面/组件 `.json` 均禁止配置 `renderer: "skyline"`、`rendererOptions` 或 `componentFramework: "glass-easel"`。
- **Liquid Glass 性能与降级**：悬浮导航与控制层使用 `.lg-surface` / `.lg-prominent`，同屏活跃 `backdrop-filter` 层严格 `≤ 3`，并在 `styles/tokens.wxss` 与 `custom-tab-bar/index.wxss` 同步 `@supports not ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px)))` 实底高对比降级。
- **顶部安全区与胶囊避让**：通过 `utils/safeArea.js` 动态读取 `wx.getMenuButtonBoundingClientRect()` 与 `wx.getWindowInfo()`（兼容降级 `wx.getSystemInfoSync()`），右侧强制预留 `≥ 96px` 避让微信原生胶囊。
- **微信审核合规**：
  - **免登录可用**：冷启动强制进入游客本地态（内置 P0 离线首发包），仅在「我的」主动点击「微信云同步」时按需触发 `wx.login` + `POST /api/v1/auth/wx-login` 原子合并。
  - **无开放式 AI 聊天框**：`components/rag-sheet/` 仅提供 `default`（教材精讲）/ `pitfall`（易错对比）/ `example`（通俗举例）固定预设按钮，对齐 `POST /api/v1/rag/explain`。
  - **无 B 站外链、无评论区/社区功能**。

## 微信开发者工具导入与联调步骤

### 1. 导入项目
1. 打开 **微信开发者工具** → 选择「导入项目」。
2. **项目目录** 选择本仓库下的 `miniprogram/` 目录（内含 `project.config.json`）。
3. **AppID**：当前已配置为正式 AppID `"wxb15341f6cd7ed9fb"`（开源二次开发可替换为自己的 AppID 或 `"touristappid"` 离线预览）。
4. 在开发者工具右上角「详情 → 本地设置」中，勾选 **「不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书」**，以便本地联调 FastAPI 后端。

### 2. 连接本地 FastAPI 服务端（Step 2）
1. 在仓库 `server/` 目录启动后端：
   ```bash
   cd server
   uv run uvicorn softexam_server.main:app --reload --port 8000
   ```
2. 小程序默认后端地址配置在 `miniprogram/services/config.js` 的 `DEFAULT_API_BASE_URL`（默认 `http://127.0.0.1:8000`）。
3. 若需真机预览联调，可将 `DEFAULT_API_BASE_URL` 改为局域网 IP（如 `http://192.168.x.x:8000`）或已备案 HTTPS 域名，或在运行时通过 `services/storage.js` 的 `setApiBaseUrl(url)` 覆写。
4. 未启动后端或处于地铁断网环境时，小程序会自动使用 `services/starterBundle.js` 内置离线题包、本地检索与预置教材精讲，刷题/模考/纠错自动写入 `pending_sync_queue`，恢复联网后静默补传。

### 3. 替换为正式微信小程序 AppID（提审上线前）
申请到正式小程序 AppID 后，仅需修改以下 2 处：
1. 编辑 `miniprogram/project.config.json`：将 `"appid"` 替换为你的正式 AppID（当前默认已绑定 `"wxb15341f6cd7ed9fb"`）。
2. 在 `server/.env` 中同步配置 `WX_APPID`、`WX_SECRET`，并将 `ALLOW_DEV_LOGIN=false`；同时在微信公众平台配置 `request` 合法域名及订阅消息模板 ID（更新 `miniprogram/services/config.js` 的 `DEFAULT_SUBSCRIBE_TEMPLATE_ID`）。

## 目录结构

| 路径 | 职责 |
|---|---|
| `app.json` / `app.js` / `app.wxss` | 应用入口、主题监听（浅色/OLED 纯黑/跟随系统）、断网重连静默补传、全局样式 |
| `styles/tokens.wxss` | 1:1 移植自 `design-system/tokens.css` 的三层 Design Tokens 与 WebView 实底降级 |
| `custom-tab-bar/` | 悬浮 Liquid Glass 4-Tab 胶囊栏（矢量几何图标、错题红点、安全区底距） |
| `components/nav-bar/` | 胶囊避让自定义导航栏（支持返回钮、正常/冲刺双模式分段切换） |
| `components/fitness-rings/` | Canvas 2D 高清 Apple Fitness 通关三环 |
| `components/heatmap-365/` | 365 天全年可横滑 GitHub 热力图（年份切换、4 档健康绿 + 金框模考日、点击钻取） |
| `components/scratchpad-modal/` | Canvas 2D 手写草稿板（黑/蓝/红笔色、撤回、清空） |
| `components/rag-sheet/` | 合规教材页码溯源精讲 Bottom Sheet（`[1]` 引用卡片 + 3 预设键） |
| `pages/summary/` | Tab 1 备考摘要（Day 0 摸底、通关三环、Health Bento、Today 主推、五阶段进度） |
| `pages/topics/` | Tab 2 知识考点（一搜三得检索、排序过滤、1→15 展开微考点、速记口诀、思维导图） |
| `pages/exam/` | Tab 3 全真机考（240m 时间分配滑块、断点续考、诊断报告与隐性风险回收） |
| `pages/profile/` | Tab 4 我的（365 天热力图、按需微信云同步合并、SHA-256 增量热更新、主题/考季/二战重置） |
| `pages/quiz/` | 沉浸刷题页（6 种模式、防背 ABCD 乱序、一材多问、`2×2` 公式网格、主动回忆、结算订阅） |
| `pages/vocab/` | 第 15 章计算机专业英语分类闪卡 + 3 条考场 SOP 与 3 步做题流程 |
| `services/` & `utils/` | 离线存储、P0 首发包、API 封装、纯 JS SHA-256 增量热更新、弱网同步队列、刷题/热力图引擎 |
| `tests/` | 零依赖 `node --test` 自动化静态合规、核心单测与服务端契约测试 |

## 运行自动化测试

```bash
node --test miniprogram/tests/*.test.mjs
```
