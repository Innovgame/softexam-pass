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

# 4. 断点续跑官方扫描教材 PDF（支持按教材章号与页数分批 OCR，缓存于 data/processed/ocr_cache_textbook/）
uv run softexam-server ingest-textbook --textbook-chapters 5,9 --max-pages 16

# 5. 启动 FastAPI 开发服务器
uv run softexam-server serve --reload
```

服务启动后访问 `http://127.0.0.1:8000/docs` 查看交互式 OpenAPI 文档。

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

---

## 测试验证

```bash
cd server
uv run pytest -v
```
