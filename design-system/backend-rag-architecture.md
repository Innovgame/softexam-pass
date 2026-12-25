# 软考通关 (softexam-pass) — 服务端架构设计（教材 RAG 服务 + 题库热更新系统）

> **设计目标**：以个人/小团队最低运维成本，将「47 份语雀核心资料 +《软件设计师教程》官方教材 PDF + 外部搜集题库」统一托管至服务端，同时提供 **权威可溯源的教材 RAG 答疑** 与 **小程序免发版题库增量热更新**。

---

## 一、整体技术架构（极简高性价比单栈方案）

强烈推荐 **Python 全栈统一（FastAPI） + PostgreSQL (`pgvector`) 一库双用 + 对象存储 CDN**，避免引入复杂的微服务和独立向量数据库运维：

```mermaid
flowchart LR
    subgraph WXM["微信小程序客户端 (标准 WebView · 禁用 Skyline)"]
        UI["4-Tab 小程序 UI"]
        CACHE["本地 Storage 分章缓存<br/>(manifest 版本比对)"]
        SSE["AI 助教分块流式面板<br/>(enableChunked)"]
    end

    subgraph CDN["对象存储 COS / OSS + CDN"]
        IMG["思维导图 / UML·ER 题图 (WebP)"]
        PACK["分章静态题包 JSON (Gzip)"]
    end

    subgraph SRV["应用服务器 (FastAPI · Python 3.11+)"]
        API["REST API 网关<br/>(微信 OpenID 鉴权 + 限流)"]
        SYNC["题库热更新服务<br/>(Manifest / Delta Diff)"]
        RAG["RAG 问答引擎<br/>(混合检索 + 重排 + 溯源生成)"]
        ETL["离线导入与清洗管线<br/>(PDF切片 / 题库去重 / 发布)"]
    end

    subgraph DB["PostgreSQL 16 (一库双用)"]
        REL["关系表：章节/考点/题库/版本/用户错题"]
        VEC["pgvector 向量表：教材+笔记切片<br/>(HNSW 索引 + 全文倒排)"]
    end

    UI -->|检查版本 ~2KB| SYNC
    CACHE -->|拉取变更分包| PACK
    UI -->|加载高清配图| IMG
    SSE -->|POST /rag/ask 流式| RAG
    API --> REL
    SYNC --> REL
    SYNC -->|发布构建静态包| PACK
    RAG --> VEC
    RAG --> REL
    ETL -->|教材PDF/新题库入库| DB
```

### 选型理由（个人/小团队最优解）
- **FastAPI (Python)**：PDF 解析（PyMuPDF / MinerU）、题库清洗脚本、RAG 检索编排、小程序 API 全部用 Python 写在一个仓库里，零跨语言割裂。
- **PostgreSQL 16 + `pgvector` + `pg_trgm`（或 jieba 分词）**：一份数据库同时承担「结构化题库 + 用户进度 + 向量检索 + 关键词全文检索」，支持**按章节元数据硬过滤**（如 `WHERE chapter_id = 4`），部署一台 2C4G 云服务器（或微信云托管）即可流畅运行。
- **COS / OSS + CDN**：将发布的分章题库打包为静态 JSON + Gzip 放 CDN，小程序拉题走 CDN 几乎不消耗应用服务器 CPU 与数据库 QPS。

---

## 二、教材 RAG 服务设计（权威可溯源、杜绝考试口径幻觉）

软考备考最怕大模型“一本正经地胡说八道”（例如把 CMM 与 CMMI 级别混为一谈，或给出现代工程观点而非**软考官方教材口径**）。因此 RAG 必须做到 **「强元数据约束 + 混合检索 + 原文页码溯源」**：

### 1. 知识源分层与切片策略
| 知识源 | 权重 (`source_priority`) | 切片策略 | 必须保留的元数据 |
|---|---|---|---|
| **《软件设计师教程（第5版）》官方教材 PDF** | `1`（最高权威口径） | 按「章 → 节 → 小节标题」结构化切分，每块 400–600 字，相邻块重叠 80 字，**表格与代码块不截断** | `book_name`, `chapter_no`, `section_title`, `page_no` |
| **15 章核心考点笔记 PDF** | `2`（考场速记口诀） | 按微考点标题切片，显式提取 `必背 / 了解` 标记 | `chapter_id`, `topic_name`, `importance_level` |
| **历年真题与权威解析库** | `3`（真题例证） | 单题（或一材多问整组）作为独立文档入库 | `question_id`, `exam_session`, `knowledge_tags` |

### 2. 检索与生成管线（Query Pipeline）
1. **上下文注入（Question-Aware Query）**：
   - 当用户在刷题页点「问教材 AI 助教」时，小程序直接传 `question_id` + `user_selected_option` + `user_query`。
   - 服务端从 DB 取出该题的 `chapter_id`、`topic_name`、`stem`、`analysis`，避免用户自己打字描述题目。
2. **双路混合检索 + Rerank**：
   - **向量检索（Dense）**：使用中文强表现模型（如 `bge-m3` 或阿里云 `text-embedding-v3`）在 `pgvector` HNSW 索引召回 Top-15（可优先加权同 `chapter_id` 切片）。
   - **关键词检索（Sparse / BM25）**：精准命中专业术语缩写（如 `CORBA`、`CIDR`、`BCNF`、`PV操作`、`CMMI`——纯向量容易漏掉精确英文缩写！）。
   - **RRF 融合 + Reranker（如 `bge-reranker-v2-m3`）**：精排取 Top-5 证据片段喂给 LLM。
3. **严格溯源 Prompt 与流式返回**：
   - System Prompt 强制约束：**“必须以提供的《软件设计师教程》及考点笔记原文为准作答；若证据不足请明示；每个关键结论后以 `[1]`、`[2]` 标明引用出处。”**
   - 微信小程序端通过 `wx.request({ enableChunked: true })` 接收 SSE 分块流，实现打字机效果，底部附带可展开的 **原文引用卡片（书名 + 章节 + 页码）**。
4. **高频问题语义缓存（降本 70%+）**：
   - 同一道真题的默认「AI 深度精讲」结果按 `question_id` 缓存到数据库/Redis，首人触发生成后，后续所有考生秒开且零 LLM Token 费用！

---

## 三、题库热更新与多源题库合并机制（小程序免发版更新）

### 1. 多源题库入库与去重工作流
你手头既有仓库里的 14 章语雀真题，又有额外搜集的外部题库（可能存在年份重合、题干标点差异）。入库管线如下：
1. **统一标准格式（Canonical JSON）**：兼容单选题与「一材多问连选题（`group_id` + `sub_questions[]`）」。
2. **自动查重（防重复题）**：
   - 计算题干清洗后的归一化哈希（去空格/标点/题号）做**精确查重**；
   - 再用 `pgvector` 计算题干向量余弦相似度（`> 0.93` 标为疑似重复题进入待审核队列），合并更优解析而非重复入库。
3. **草稿 → 校验 → 发布（Draft → Published）**：
   - 每次修改解析、勘误错题、导入新搜集题库，均先写入草稿态，确认无误后执行 **Publish**，系统自动生成新版本号（如 `v2026.05.2`）并重新打包变更章节的静态 JSON 上传至 CDN。

### 2. 小程序增量同步协议（Delta Sync）
小程序无需重新提审即可秒级更新题库：

1. **检查清单 `GET /api/v1/sync/manifest`**（响应体积仅 ~1.5 KB）：
```json
{
  "globalVersion": "2026.05.2",
  "minClientVersion": "1.0.0",
  "releaseNotes": "新增2025下半年真题75道；勘误数据库第52题解析",
  "chapters": [
    {
      "chapterId": 4,
      "version": 12,
      "questionCount": 152,
      "sha256": "a9f3...c81e",
      "bundleUrl": "https://cdn.example.com/rk/packs/ch04_v12.json.gz"
    }
  ],
  "vocab": {
    "version": 3,
    "bundleUrl": "https://cdn.example.com/rk/packs/vocab_v3.json.gz"
  }
}
```
2. **客户端比对与静默更新**：
   - 小程序对比本地 `localManifest.chapters[id].version` 与服务端 `version`；
   - 仅下载版本号发生变化的章节静态包（单章仅 40–120 KB），校验 `sha256` 后原子替换本地缓存；
   - 用户的 **答题记录、错题本、标疑 Flag** 以稳定的 `question_uid` 关联，题库勘误/新增**绝不丢失用户学习进度**！

---

## 四、PostgreSQL 核心数据表设计（DDL 骨架）

```sql
CREATE EXTENSION IF NOT EXISTS vector;

-- 1. 章节与微考点表（严格保留 1->15 通关顺序与阶段）
CREATE TABLE chapters (
  id              SMALLINT PRIMARY KEY,          -- 1..15 严循原顺序
  stage_no        SMALLINT NOT NULL,             -- 1..5 通关阶段
  name            VARCHAR(64) NOT NULL,
  score_label     VARCHAR(32) NOT NULL,          -- 如 '固定6分' / '10分左右'
  mindmap_url     TEXT,                          -- WebP 导图 CDN 地址
  pack_version    INT NOT NULL DEFAULT 1,        -- 热更新版本号
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE topics (
  id              SERIAL PRIMARY KEY,
  chapter_id      SMALLINT REFERENCES chapters(id),
  name            VARCHAR(128) NOT NULL,         -- 如 'CMM / CMMI 成熟度分级'
  importance      VARCHAR(16) NOT NULL DEFAULT '必背', -- '必背' | '了解'
  cheat_sheet_md  TEXT,                          -- 1屏速记口诀 Markdown
  sort_order      INT NOT NULL DEFAULT 0
);

-- 2. 题库主表（同时支持单选 & 一材多问连选题 + 纵向考点/横向套卷双轴索引）
CREATE TABLE questions (
  uid             VARCHAR(64) PRIMARY KEY,       -- 稳定业务ID，更新不丢用户进度
  chapter_id      SMALLINT REFERENCES chapters(id),
  topic_id        INT REFERENCES topics(id),
  source_name     VARCHAR(64) NOT NULL,          -- '语雀核心库' | '外部搜集库' | '2025下真题'
  exam_session    VARCHAR(32),                   -- 如 '2023下半年'（支撑套卷模考）
  exam_no         SMALLINT,                      -- 原卷题号 1..75
  is_multi_blank  BOOLEAN NOT NULL DEFAULT FALSE,
  shared_stem     TEXT NOT NULL,                 -- 题干（或共享背景）
  code_block      TEXT,
  diagram_urls    JSONB DEFAULT '[]',            -- 配图 CDN 列表
  sub_questions   JSONB NOT NULL,                -- [{label, options[], answer, analysis}]
  ai_explain_cache TEXT,                         -- 缓存的教材 RAG 精讲，省 Token
  stem_hash       CHAR(64) UNIQUE,               -- 归一化查重指纹
  status          VARCHAR(16) NOT NULL DEFAULT 'published', -- draft|published|archived
  version         INT NOT NULL DEFAULT 1,
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_q_topic ON questions(chapter_id, topic_id) WHERE status = 'published';
CREATE INDEX idx_q_session ON questions(exam_session, exam_no) WHERE status = 'published';

-- 3. 教材 & 考点笔记 RAG 向量知识库表
CREATE TABLE knowledge_chunks (
  id              BIGSERIAL PRIMARY KEY,
  source_type     VARCHAR(24) NOT NULL,          -- 'textbook' | 'chapter_note' | 'cheat_100'
  book_title      VARCHAR(128) NOT NULL,         -- 如 '软件设计师教程（第5版）'
  chapter_id      SMALLINT,                      -- 关联 1..15 章，支持按章加权过滤
  section_path    VARCHAR(256),                  -- 如 '第8章 数据库技术 > 8.4 规范化'
  page_no         INT,                           -- 原教材页码（精准溯源！）
  content         TEXT NOT NULL,
  embedding       VECTOR(1024),                  -- bge-m3 / text-embedding-v3
  tsv             TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED
);
CREATE INDEX idx_chunks_vec ON knowledge_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_chunks_tsv ON knowledge_chunks USING gin (tsv);

-- 4. 用户刷题、错题与标疑表
CREATE TABLE user_question_progress (
  user_id         VARCHAR(64) NOT NULL,          -- 微信 OpenID 映射
  question_uid    VARCHAR(64) REFERENCES questions(uid),
  wrong_count     INT NOT NULL DEFAULT 0,
  is_flagged      BOOLEAN NOT NULL DEFAULT FALSE,
  is_mastered     BOOLEAN NOT NULL DEFAULT FALSE,
  last_answer     JSONB,
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (user_id, question_uid)
);

-- 5. 每日备考热力图聚合表（支撑全年 365 天/跨年 GitHub 绿格子，整年 JSON 压缩后 <3KB）
CREATE TABLE user_daily_activity (
  user_id         VARCHAR(64) NOT NULL,
  study_date      DATE NOT NULL,
  solved_count    INT NOT NULL DEFAULT 0,
  correct_count   INT NOT NULL DEFAULT 0,
  mock_score      SMALLINT,                      -- 非空即标为「全真模考金框日」
  top_chapter_id  SMALLINT,                      -- 当日主攻章节
  PRIMARY KEY (user_id, study_date)
);
```

---

## 五、核心接口契约（Mini Program ↔ Server）

| 接口 | 方法 | 说明 |
|---|---|---|
| `/api/v1/auth/wx-login` | `POST` | 按需登录（支持游客态免登录先体验）：`wx.login` 换 JWT，并原子合并客户端上传的本地游客进度 |
| `/api/v1/sync/manifest` | `GET` | 获取全局及 15 章最新版本号与 CDN 题包地址（热更新入口） |
| `/api/v1/progress/sync` | `POST` | 幂等批量上报/拉取离线队列做题记录（`client_event_id` 去重）、艾宾浩斯连对次数、模考断点与标疑 Flag |
| `/api/v1/progress/reset-season` | `POST` | **跨考季二战重置**：保留 15 章薄弱热力画像，一键归档并重置刷题与模考记录 |
| `/api/v1/notify/subscribe` | `POST` | 记录用户一次性微信订阅消息授权（用于艾宾浩斯复习到期 / 考前关键节点提醒） |
| `/api/v1/rag/explain` | `POST` | **微信审核友好型教材溯源**：按 `question_uid` + 预设追问键（`pitfall` / `example`）返回预生成缓存的教材页码精讲与易混淆对比表 |
| `/api/v1/search/unified` | `GET` | **一搜三得站内检索**：混合检索教材切片 + 必背口诀 + 关联历年真题（标准站内搜索，规避开放 AI 聊天框资质审核风险） |
| `/api/v1/feedback/report` | `POST` | **题库纠错回流**：收集题干错字/答案争议/解析不清，进入后台待审队列，修正后通知提报人并触发热更新 |
| `/api/v1/admin/import` | `POST` | 管理端批量导入新题库（JSON/Excel/PDF 解析结果），自动哈希+向量查重 |
| `/api/v1/admin/publish` | `POST` | 支持 **`canary`（仅测试 OpenID 灰度）→ `production`（全量）→ `rollback`（一键回滚历史版本）** |

---

## 六、微信小程序合规与上线关键防坑

1. **规避开放式 AI 聊天框审核红线（V1 稳过审核心策略）**：
   - 个人/小主体小程序若出现“自由输入的 AI 聊天框”，极易被要求提供生成式 AI 算法备案。
   - **V1 上线态**将服务端 RAG 封装为 **① 题下预生成缓存的「教材溯源精讲」+ 固定预设追问按钮（易错对比/通俗举例）**，以及 **② 考点页「一搜三得」站内语义检索**，既完整释放教材 RAG 价值，又彻底规避聊天机器人审核风险，同时把 LLM Token 费用压至接近于零。
2. **强制游客态免登录先体验**：
   - 微信审核禁止冷启动强制登录。首次打开直接以本地游客态使用摸底、刷题、草稿板、模考断点续考；仅用户点击「开启云端同步」时按需静默 `wx.login` 并合并本地进度。
3. **域名与低成本部署**：
   - API 域名与 COS/OSS CDN 域名配置 HTTPS 加入小程序 `request` 合法域名；单台 2C4G 云服务器（FastAPI + PostgreSQL `pgvector`）+ COS/OSS 按量付费即可承载初期日活，月均成本约 **¥80–150**。

---

## 七、内容运维工作流、订阅提醒与弱网容灾规范

### 1. 开发者专属「左右分屏校对 & 灰度发布台」
为避免维护 1,600+ 道多源题库成为负担，后端提供轻量单页 Admin 审核台：
- **左右分屏快捷键校对**：左侧展示原 PDF 对应裁剪图，右侧展示结构化 JSON（题干 / 选项 / 答案 / 考点标签），支持键盘快捷键一键 `Approve (Enter)` / `Edit (E)` / `Skip (S)`。
- **灰度发布与一键回滚**：发布新题包时先选 `canary` 模式（仅 `whitelist_openids` 测试号拉到新 `manifest`），真机实测通过后再一键切 `production` 全量；CDN 保留最近 5 个历史版本包，异常时 3 秒回滚。
- **纠错修复正反馈**：审核台标记某条用户纠错 `resolved` 时，自动写入 `user_notifications`，用户下次打开「我的」收到轻量致谢提示（“你反馈的第 52 题已修正并热更新，感谢共建”）。

### 2. 微信订阅消息（艾宾浩斯跨天召回）
- **触发时机**：仅在用户首次完成「微考点通关结算」或「模考交卷」时轻引导授权 1 次（绝不冷启动弹窗）。
- **发送节制**：服务端每日 20:00 定时扫描存在到期艾宾浩斯复习题且有授权余量的用户，单次推送（模板含待巩固题数 + 距考天数），点击消息卡片直达巩固刷题页。

### 3. 弱网离线队列与跨考季二战重置
- **离线容灾**：小程序端维护 `pending_sync_queue`（每条记录带 UUID `client_event_id`），地铁断网时刷题、草稿、看本地解析与缓存教材精讲 100% 可用，绝不弹网络错误阻断；联网后静默幂等补传。
- **跨考季二战**：调用 `/api/v1/progress/reset-season` 将上考季记录归档为快照，**保留 15 章薄弱章节画像**，清零已刷计数与错题待巩固队列，零门槛开启 5 月 / 11 月新一轮备考。
