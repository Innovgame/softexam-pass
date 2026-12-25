# server — FastAPI + PostgreSQL (`pgvector`) 服务端

软考通关（`softexam-pass`）后端服务，采用 **一库双适配** 设计：
- **生产 / Docker 模式**：PostgreSQL 16 + `pgvector` (HNSW 向量索引) + `pg_trgm` / `TSVECTOR` (GIN 全文索引) + Alembic 迁移。
- **本地零 Docker 开发 / CI 模式**：当 `DATABASE_URL` 为 SQLite（默认 `sqlite:///../data/processed/softexam_dev.db`）时，自动切换至 SQLAlchemy SQLite + 进程内余弦相似度 + 中文 Bigram/专业缩写混合 RRF 检索，本机零依赖即可完整跑通全部导入、API 与 `pytest`。

---

## 快速启动（本地零 Docker 模式）

```bash
cd server
cp .env.example .env          # 按需修改本地 PDF 路径或 API Key（.env 已被 .gitignore 忽略）
uv sync --extra dev

# 1. 初始化数据库并预置 1..15 五阶段黄金通关序章节
uv run softexam-server init-db

# 2. 幂等导入 Step 1 静态题包（ch04 / ch10 / vocab / manifest.json）
uv run softexam-server import-packs

# 3. 全量解析 128 页合并页码笔记 PDF 入库 RAG 向量库
uv run softexam-server ingest-notes

# 4. 断点续跑官方扫描教材 PDF（不传 --max-pages 即全书 12 章 p.12-687 离线 Vision OCR 入库，缓存于 data/processed/ocr_cache_textbook/）
uv run softexam-server ingest-textbook --batch-size 16

# 5. 艾宾浩斯每日 20:00 订阅提醒预演（默认 --dry-run，生产加 --live）
uv run softexam-server send-reminders --dry-run

# 6. 启动 FastAPI 开发服务器（含 /admin 左右分屏校对发布台）
uv run softexam-server serve --reload
```

服务启动后访问：
- OpenAPI 交互文档：`http://127.0.0.1:8000/docs`
- 左右分屏 PDF 校对与灰度发布台：`http://127.0.0.1:8000/admin`（使用 `.env` 中 `ADMIN_API_KEY` 登录）

---

## Docker Compose 一键部署（PostgreSQL 16 `pgvector` + FastAPI）

```bash
cd server
docker compose up -d --build
```

容器首次启动会自动执行 `migrations/sql/001_pg16_schema.sql`（开启 `vector` 与 `pg_trgm` 扩展并建表与 HNSW/GIN 索引），也可随时使用 Alembic：

```bash
DATABASE_URL=postgresql+psycopg://softexam:softexam@localhost:5432/softexam uv run alembic upgrade head
```

---

## 核心 REST API（`/api/v1`）

| 端点 | 方法 | 鉴权 | 说明 |
|---|---|---|---|
| `/health` | `GET` | 无需 | 健康检查与库内章节/题库/RAG 切片计数 |
| `/api/v1/auth/wx-login` | `POST` | 无需 | `wx.login` 换 HS256 JWT（支持 `dev_*` 本地开发码）+ **游客进度与每日活跃原子合并**（支持 `merge_id` 幂等防重） |
| `/api/v1/sync/manifest` | `GET` | 可选 | 免发版题库热更新清单（`< 3 KB`），支持 `channel` / `CANARY_OPENIDS` 自动灰度分流 |
| `/api/v1/sync/packs/{filename}` | `GET` | 无需 | 本地/联调静态分章 Gzip 题包下载 |
| `/api/v1/progress/sync` | `POST` | Bearer JWT | 按 `client_event_id` 严格幂等批量同步刷题/标疑/模考事件，维护艾宾浩斯复习计划与每日活跃 |
| `/api/v1/progress/reset-season` | `POST` | Bearer JWT | 跨考季二战重置：归档历史快照，**保留 15 章薄弱章节画像**，清零待巩固队列 |
| `/api/v1/progress/heatmap` | `GET` | Bearer JWT | 全年 365 天（`range=rolling_365`）或指定年份（`year=YYYY`）热力图，满 365 天 Gzip 后 `< 3 KB` |
| `/api/v1/rag/explain` | `POST` | 无需 | **合规型教材溯源精讲**：仅接受 `question_uid` + 预设 `followup`（`default`/`pitfall`/`example`），禁止自由聊天，带 `[1]` 页码引用与 `rag_explain_cache` 缓存 |
| `/api/v1/search/unified` | `GET` | 无需 | **一搜三得**混合检索：并行返回 `textbook_chunks`、`topics` 与 `questions`，支持 `chapter_id` 过滤 |
| `/api/v1/feedback/report` | `POST` | 可选 | 题库错字/答案争议/解析不清纠错回流 |
| `/api/v1/notify/subscribe` | `POST` | Bearer JWT | 记录微信一次性订阅消息授权余量 |
| `/api/v1/notifications` | `GET` | Bearer JWT | 拉取用户未读纠错修复致谢与热更新通知 |
| `/api/v1/notifications/{id}/read` | `POST` | Bearer JWT | 标记指定站内通知已读 |
| `/admin` | `GET` | 控制台内填 Key | 零前端构建的**左右分屏 PDF 校对 & 灰度/回滚发布台**（支持 `Enter`/`E`/`S` 快捷键） |
| `/api/v1/admin/questions` | `GET` | `X-Admin-Key` | 按 `status`/`chapter_id`/关键词分页检索待校对与已发布题目 |
| `/api/v1/admin/questions/{uid}/source-preview` | `GET` | `X-Admin-Key` | 从只读源 PDF 按页实时渲染高清 PNG/WebP（缺失时优雅回退插图或提示） |
| `/api/v1/admin/questions/{uid}` | `PATCH` | `X-Admin-Key` | 校对修订题干/选项/答案/解析并切换 `published`/`draft`/`archived` |
| `/api/v1/admin/import` | `POST` | `X-Admin-Key` | 批量导入标准/ETL/外部题库：`stem_hash` 精确去重 + 向量余弦 `> 0.93` 疑似重复自动进 `draft` |
| `/api/v1/admin/publish` | `POST` | `X-Admin-Key` | `canary` 测试号灰度 / `production` 全量发布（保留最近 5 版磁盘快照）/ 3 秒原子 `rollback` |
| `/api/v1/admin/releases` | `GET` | `X-Admin-Key` | 查看历史发布版本与当前 `canary`/`production` 指针 |
| `/api/v1/admin/feedback` | `GET` | `X-Admin-Key` | 查看用户题库纠错待处理队列 |
| `/api/v1/admin/feedback/{id}/resolve` | `POST` | `X-Admin-Key` | 标记纠错已修正并自动向提报人发送站内致谢通知 |

---

## 每日 20:00 艾宾浩斯订阅消息提醒（Cron 配置样例）

`softexam-server send-reminders` 会扫描存在到期艾宾浩斯复习题（`next_review_at <= now` 且未掌握）且 `subscribe_quotas.remaining_count > 0` 的用户，严格通过 `last_sent_at` 限制**每人每天最多推送 1 次**。

```bash
# 安全预演（不调用微信接口、不扣减配额）
cd server && uv run softexam-server send-reminders --dry-run

# 真实推送（需在 .env 配置 WX_APPID / WX_SECRET / WX_SUBSCRIBE_TEMPLATE_ID）
cd server && uv run softexam-server send-reminders --live
```

Linux / macOS 服务器 `crontab -e` 每日北京时间 20:00 配置样例：

```cron
CRON_TZ=Asia/Shanghai
0 20 * * * cd /opt/softexam-pass/server && /usr/local/bin/uv run softexam-server send-reminders --live >> /var/log/softexam_reminders.log 2>&1
```

---

## 测试验证

```bash
cd server
uv run pytest -v
```
