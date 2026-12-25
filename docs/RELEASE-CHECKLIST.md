# 软考通关 (`softexam-pass`) — 生产部署、微信提审合规与真机压测清单

> 本清单覆盖 Step 4 收官上线前的全部工程核验项：微信审核红线自查、正式 AppID 与 HTTPS 域名切换、云端 PostgreSQL 16 (`pgvector`) + COS/OSS 部署、每日 20:00 艾宾浩斯订阅消息定时任务、以及 iOS/Android 真机 60fps 性能核对。

---

## 一、微信小程序审核合规自查（硬性红线）

| 核查项 | 合规要求 | 代码与自动化门禁状态 |
|---|---|---|
| **禁用 Skyline / glass-easel** | `miniprogram/app.json` 及全部页面/组件 JSON 严禁启用 `renderer: "skyline"` 或 `glass-easel`，强制标准 WebView | ✅ 已由 `miniprogram/tests/static_compliance.test.mjs` 自动拦截 |
| **WebView 模糊降级** | Liquid Glass 仅用于悬浮导航/控制层（同屏活跃模糊层 `≤ 3`），提供 `@supports not (backdrop-filter: blur(1px))` 实底高对比降级 | ✅ 已在 `styles/tokens.wxss` 与 `custom-tab-bar/index.wxss` 强制校验 |
| **无开放式 AI 自由聊天框** | V1 严禁出现任意文本输入的 AI 对话框（规避生成式 AI 算法备案）；仅提供预生成缓存的教材溯源精讲 + 固定预设追问键（`default`/`pitfall`/`example`）+ 站内「一搜三得」检索 | ✅ 前端 `rag-sheet` 无 `<input>`/`<textarea>`；后端 `RagExplainRequest` 设置 `extra="forbid"` |
| **冷启动禁止强制登录** | 冷启动必须直接以**游客免登录态**进入摸底、刷题、草稿板、模考与本地热力图；仅用户在「我的」点击「微信云同步」时按需静默 `wx.login` | ✅ `app.js` 零 `wx.login` 调用；已由静态合规测试锁定 |
| **无社区评论区与非法外链** | 不设开放式 UGC 社区评论区；零 B 站/第三方非法导流外链 | ✅ 静态扫描全仓库无 `bilibili.com` |
| **订阅消息轻引导与节制发送** | 仅在结算页/交卷页温和引导授权；服务端每人每天最多推 1 次（`last_sent_at` 防重发） | ✅ 已实现 `softexam-server send-reminders` 每日上限校验 |
| **零版权素材入库** | 开源仓库与小程序主包不含任何第三方 PDF 原件或版权扫描图 | ✅ `.gitignore` 与 `git status` 双重校验 |

---

## 二、切换正式 AppID 与小程序后台配置（人工操作）

`miniprogram/project.config.json` 已绑定正式 AppID `wxb15341f6cd7ed9fb`（开源复用者可替换为自己的 AppID）。正式提审前请依次核对以下 5 步：

1. **确认正式 AppID（已完成）**：
   - `miniprogram/project.config.json` 已更新为 `"appid": "wxb15341f6cd7ed9fb"`。
2. **配置生产 API 地址**：
   - 将 `miniprogram/services/config.js` 中的 `DEFAULT_API_BASE_URL` 指向已备案的 HTTPS 域名（如 `https://api.your-domain.com`）。
   - 将 `DEFAULT_SUBSCRIBE_TEMPLATE_ID` 替换为微信公众平台申请的「学习计划 / 错题复习提醒」一次性订阅消息模板 ID。
3. **微信公众平台「开发管理 → 开发设置 → 服务器域名」**：
   - **`request` 合法域名**：`https://api.your-domain.com`（及若直连 CDN 的 `https://cdn.your-domain.com`）
   - **`downloadFile` 合法域名**：`https://cdn.your-domain.com`（若后续开启离线导图/题图下载）
   - 确保所有域名均启用 **TLS 1.2+ 有效 HTTPS 证书**（不可使用 IP 地址或自签名证书）。
4. **隐私保护指引声明**：
   - 在微信公众平台《小程序用户隐私保护指引》中仅勾选实际用到的最小能力（无地理位置、无相册、无通讯录，仅基础登录态标识）。
5. **体验版 Canary 灰度验收**：
   - 将开发者及测试人员微信 OpenID 填入服务端 `.env` 的 `CANARY_OPENIDS`；
   - 在 `/admin` 分屏发布台点击 **发布 Canary 测试灰度**，用测试微信号在体验版点击「我的 → 检查更新」，确认拉取灰度版本、SHA-256 校验通过后，再点击 **发布 Production 全量**。

---

## 三、云端生产部署清单（PostgreSQL 16 `pgvector` + COS/OSS）

推荐配置：单台 2C4G 云服务器（或微信云托管）+ 对象存储 COS/OSS + CDN。

1. **准备生产环境变量（`server/.env`，严禁提交 Git）**：
   ```dotenv
   DATABASE_URL=postgresql+psycopg://softexam:<STRONG_PASSWORD>@db:5432/softexam
   PACKS_DIR=/var/data/softexam/packs
   PACK_PUBLIC_BASE_URL=https://cdn.your-domain.com/rk/packs
   ADMIN_API_KEY=<32+位高强度随机管理员密钥>
   JWT_SECRET=<32+位高强度随机JWT密钥>
   ALLOW_DEV_LOGIN=false
   WX_APPID=wx_your_production_appid
   WX_SECRET=your_production_wx_secret
   WX_SUBSCRIBE_TEMPLATE_ID=your_template_id
   WX_MINIPROGRAM_STATE=formal
   CANARY_OPENIDS=openid_tester_1,openid_tester_2
   ```
2. **启动容器与数据库迁移**：
   ```bash
   cd server
   docker compose up -d --build
   # 或针对托管 PostgreSQL 16 执行 Alembic 迁移：
   uv run alembic upgrade head
   ```
3. **同步静态题包与思维导图至 COS/OSS CDN**：
   - 将 `data/processed/packs/*.json.gz`（含 `releases/` 快照）及 `data/processed/assets/**/*.webp` 上传至 COS/OSS，配置 `Cache-Control: public, max-age=31536000, immutable`（版本化文件名天然支持强缓存）。
4. **验证分屏校对台与 3 秒回滚**：
   - 建议将 `/admin` 与 `/api/v1/admin/*` 额外置于 Nginx IP 白名单或 BasicAuth 后；
   - 演练一次 `POST /api/v1/admin/publish`（`mode="rollback"`），确认 `< 3s` 切回历史版本且用户 `user_question_progress` 零丢失。
5. **配置每日 20:00 艾宾浩斯订阅消息 Cron（CST UTC+8）**：
   ```cron
   # 先用 --dry-run 人工确认输出无误后，再开启 --live
   0 20 * * * cd /opt/softexam-pass/server && /usr/local/bin/uv run softexam-server send-reminders --live >> /var/log/softexam_reminders.log 2>&1
   ```

---

## 四、真机性能压测与提审前最终核对清单

- [ ] **主包体积**：`miniprogram/` 主包体积远小于 2 MB 微信规范上限（当前源码 `311.6 KB`）
- [ ] **首屏渲染**：冷启动 1 秒内渲染「备考摘要」三环与今日任务卡，无白屏、无强制登录弹窗
- [ ] **60fps 交互压测（iOS + Android 真机）**：
  - [ ] 4-Tab 悬浮 Liquid Glass TabBar 切换流畅无抖动，顶部避让微信原生胶囊无遮挡
  - [ ] 刷题页翻题、选项乱序、一材多问切换、2×2 公式网格渲染稳定 60fps
  - [ ] Canvas 手写草稿板连续涂鸦、橡皮擦、清屏、横竖/深浅切换无闪烁、无内存泄漏
  - [ ] 365 天 GitHub 绿格子热力图横向滑动跟手，点击任意日期气泡响应即时
- [ ] **低端安卓降级核验**：在不支持 `backdrop-filter` 的 WebView 机型上，悬浮 TabBar 与 Quiz Dock 自动回退至高对比实底表面，文字清晰可读
- [ ] **弱网 / 断网容灾核验**：开启飞行模式完成 3 题刷题 + 1 条纠错上报 + 打开缓存教材溯源精讲，零弹窗阻断；恢复网络后静默补传并校验队列清零
- [ ] **二战跨考季重置核验**：在「我的」执行跨考季重置，确认已归档旧记录且保留 15 章薄弱章节画像
- [ ] **提交微信审核**：上传代码包、填写版本更新说明与测试账号说明（免登录直接体验），等待审核上线
