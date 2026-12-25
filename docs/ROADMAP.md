# 软考通关 (`softexam-pass`) — 分步实施路线图与验收标准

> 每次完成一个 Step 的全部验收项后，务必勾选对应状态并在同一 Git 提交中更新本文件。

---

## Step 0：仓库初始化与 AI 接管基建（已完成）

**目标**：建立轻量、无版权风险的 Monorepo 骨架、修订后的 iOS 26 Liquid Glass（标准 WebView）设计系统、AI 接管路由 `AGENTS.md` 与文档规范，并推送至 GitHub。

- [x] 初始化 Git (`main` 分支) 与 Monorepo 目录结构（`miniprogram/`、`server/`、`etl/`、`design-system/`、`docs/`）
- [x] 迁移并修订 `design-system/` 全部 6 份资产，明确锁定**原生微信小程序标准 WebView 渲染（禁用 Skyline）**，补齐 `tokens.css` `@supports not (backdrop-filter: blur(1px))` 实底高对比降级规则
- [x] 编写遵循 `writing-for-agents` 原则的 `AGENTS.md`
- [x] 编写 `docs/DATA-SOURCES.md` 与 `docs/ROADMAP.md`
- [x] 编写 `README.md`、`LICENSE`（MIT）、`.gitignore`（严禁 `.pdf` / `data/` / `.env` 入库）
- [x] 验证 `git status` 干净、无 `.pdf` 被跟踪，完成首次规范提交并推送 GitHub

---

## Step 1：Python ETL 清洗管线（P0 三章首发验证 · 已完成）

**目标**：在 `etl/` 建立可重复执行的 PDF 解析、结构化抽取、查重校验与静态包构建流水线，率先跑通 `4 数据库`（含单选 + 一材多问 + 公式题）、`15 计算机专业英语`（词表 + SOP）与 `10 软件工程`（最大体量章节）。

### 交付物
- [x] `etl/` Python 工程初始化（`pyproject.toml`、`.env.example`、只读读取 `RAW_DATA_DIR`）
- [x] 题库 Canonical JSON Schema（兼容单选题、一材多问连选题 `sub_questions[]`、公式块、配图清单、`question_uid`、`stem_hash`）
- [x] PDF 解析器（文本提取 + 题号/答案/解析对齐 + 题图/导图 WebP 无水印裁切）
- [x] 自动查重与完整性校验报告（缺失答案/选项数异常/疑似重复题自动标记为 `draft` 待校对）
- [x] 分章 Gzip 静态包构建器（输出至 `data/processed/packs/` 并计算 `sha256`）

### 验收标准
- [x] 成功解析并输出 `ch04`（数据库）、`ch10`（软件工程）标准 JSON 包及 `vocab`（第 15 章专业英语词表），零改动只读源目录
- [x] 抽检 `ch04` 的「一材多问连选题」与公式选项结构 100% 完整，每题具备稳定 `question_uid` 与归一化 `stem_hash`
- [x] 单元测试覆盖 `question_uid` 稳定性、归一化去重逻辑与一材多问解析，全部通过

---

## Step 2：FastAPI + PostgreSQL (`pgvector`) 服务端骨架（已完成）

**目标**：在 `server/` 落地一库双用后端，打通教材 RAG 溯源、免发版题库热更新、游客合并登录、幂等离线同步与全年 365 天热力图接口。

### 交付物
- [x] FastAPI 工程骨架 + Alembic/SQL DDL 迁移脚本（`chapters`、`topics`、`questions`、`knowledge_chunks`、`user_question_progress`、`user_daily_activity`）
- [x] Docker Compose 本地一键启动 PostgreSQL 16 (`pgvector` + `pg_trgm`)
- [x] 教材/笔记切片入库与混合检索服务（`pgvector` HNSW + 关键词全文检索 + RRF 融合）
- [x] 核心 API 路由：
  - `POST /api/v1/auth/wx-login`（游客进度原子合并）
  - `GET /api/v1/sync/manifest`（支持 `canary` / `production` 分流）
  - `POST /api/v1/progress/sync`（`client_event_id` 幂等去重） & `POST /api/v1/progress/reset-season`
  - `GET /api/v1/progress/heatmap`（365 天绿格子与模考金框日聚合）
  - `POST /api/v1/rag/explain`（预生成缓存教材页码精讲 + 预设追问）
  - `GET /api/v1/search/unified`（教材切片 + 必背口诀 + 关联真题一搜三得）
  - `POST /api/v1/feedback/report`（题库纠错回流）

### 验收标准
- [x] `pytest` 集成测试覆盖全部核心接口契约与幂等合并场景
- [x] `GET /api/v1/sync/manifest` 响应体积 `< 3 KB`，`GET /api/v1/progress/heatmap` 整年数据压缩后 `< 3 KB`
- [x] `/api/v1/rag/explain` 命中缓存秒级返回且强制附带 `[1]` 原文出处元数据

---

## Step 3：原生微信小程序（标准 WebView）核心体验落地（已完成）

**目标**：在 `miniprogram/` 1:1 复刻 `design-system/prototype.html` 精雕视觉与交互，严格使用标准 **WebView** 渲染（禁用 Skyline），实现核心学习闭环。

### 交付物
- [x] 小程序工程骨架（`app.json` 禁用 Skyline、引入 `tokens.css` 至 `app.wxss`、支持透亮浅色与纯黑 OLED 深色切换）
- [x] 4-Tab 页面与悬浮 Liquid Glass TabBar（避让微信原生胶囊 96px、同屏活跃模糊层 `≤ 3`）：
  1. **备考摘要**：Apple Fitness 通关三环 + Health Bento + Today 主推卡 + 正常/冲刺双模式 + 五阶段进度
  2. **知识考点**：`1→15` 五阶段清单 + 性价比/薄弱排序过滤 + 一搜三得搜索胶囊 + 思维导图预览 + 专业英语闪卡
  3. **全真机考**：240 分钟连考时间滑块 + 75 题模考断点续考 + 诊断报告与隐性风险（标疑蒙对）回收
  4. **我的**：GitHub 365 天绿格子热力图 + 游客免登录态/按需 `wx.login` 云同步 + 题库热更新检查 + 跨考季重置
- [x] 沉浸刷题页：悬浮 Liquid Glass Quiz Dock、选项乱序（防背 ABCD）、一材多问连选、`2×2` 公式网格、Canvas 手写草稿板、主动回忆挖空对比卡、教材溯源精讲 Sheet
- [x] 离线存储层：分章题包 SHA-256 增量热更新 + `pending_sync_queue` 地铁弱网零阻断补传

### 验收标准
- [x] 微信开发者工具编译零报错；`app.json` 无 `skyline` 配置；iOS 与安卓 WebView（含不支持 `backdrop-filter` 机型降级）表现一致流畅
- [x] 断网状态下可完整体验刷题、草稿板、查看已缓存解析与教材精讲，恢复联网后自动静默同步
- [x] 冷启动免登录完整走通 Day 0 摸底 → 微考点闯关 → 结算闭环 → 按需云同步合并

---

## Step 4：分屏校对发布台、全量 15 章入库与真机提审（工程交付已完成 · 待填入正式 AppID 提审）

**目标**：打通内容运维闭环，完成全部 15 章数据与官方教材 RAG 入库，并完成合规自查与提审就绪。

### 交付物
- [x] 开发者左右分屏 PDF 校对台（`GET /admin` 零前端构建单页：左侧只读源 PDF 实时渲染与缩放，右侧结构化 JSON 表单编辑，`Enter`/`E`/`S` 快捷键审核；`X-Admin-Key` / Bearer 鉴权）
- [x] 题库发布闭环：`POST /api/v1/admin/import`（`stem_hash` 精确去重 + 向量余弦 `> 0.93` 疑似重复入 `draft`）+ `POST /api/v1/admin/publish`（`canary` 测试号灰度 → `production` 全量 → `packs/releases/` 保留最近 5 版 3 秒原子 `rollback`）+ 纠错修复致谢通知（`/api/v1/notifications` 与小程序「我的」致谢通知条）
- [x] 全部 15 章语雀 PDF（1,196 题 + 241 考点 + 503 词卡）+ 本地 687 页官方教材全书 12 章离线 Vision OCR（p.12–686，1,418 切片）+ 128 页合并笔记（145 切片）完成全量清洗入库与跨章节 RAG 实测
- [x] 微信订阅消息（`softexam-server send-reminders` 艾宾浩斯每日 20:00 温和召回任务，支持 `--dry-run` / `--live` 与 `last_sent_at` 每人每天最多 1 次防重发）
- [x] 微信合规与真机压测自查手册（[docs/RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md)：无 Skyline、无开放式 AI 聊天框、无冷启动强登、HTTPS 合法域名清单、云端 PostgreSQL 16 + COS/OSS 部署、每日 20:00 cron 与真机 60fps 核对清单）

### 验收标准
- [x] 15 章全量题库与教材 RAG 切片通过 `Canary → Production → Rollback → Restore Production` 闭环演练（满 15 章 `manifest` 仅 `2,712 B < 3 KB`，回滚耗时 `< 2 ms`），跨 6 大章节 RAG 溯源精准命中官方教材页码且缓存响应 `~2 ms`
- [x] 全栈自动化门禁全部通过（`etl` 13/13、`server` 18/18、`miniprogram` 15/15），主包体积远小于 2 MB 微信规范，标准 WebView 与合规红线全绿
- [ ] 填入正式微信 AppID、完成真机 60fps 实测并提交微信小程序审核上线（**代码与合规就绪，待填入正式 AppID 提审**，详见 [docs/RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md)）
