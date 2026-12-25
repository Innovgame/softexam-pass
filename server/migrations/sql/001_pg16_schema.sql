-- ============================================================================
-- softexam-pass — PostgreSQL 16 + pgvector + pg_trgm Production Schema
-- Aligned with design-system/backend-rag-architecture.md
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- 1. 章节表（严守 1..15 五阶段黄金通关序）
CREATE TABLE IF NOT EXISTS chapters (
    id              SMALLINT PRIMARY KEY CHECK (id BETWEEN 1 AND 15),
    stage_no        SMALLINT NOT NULL CHECK (stage_no BETWEEN 1 AND 5),
    stage_name      VARCHAR(32) NOT NULL,
    name            VARCHAR(64) NOT NULL,
    score_label     VARCHAR(32) NOT NULL,
    mindmap_url     TEXT,
    pack_version    INT NOT NULL DEFAULT 1,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. 微考点表
CREATE TABLE IF NOT EXISTS topics (
    id              SERIAL PRIMARY KEY,
    chapter_id      SMALLINT NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    name            VARCHAR(128) NOT NULL,
    importance      VARCHAR(16) NOT NULL DEFAULT '必背',
    cheat_sheet_md  TEXT,
    sort_order      INT NOT NULL DEFAULT 0,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (chapter_id, name)
);
CREATE INDEX IF NOT EXISTS idx_topics_chapter ON topics(chapter_id, sort_order);
CREATE INDEX IF NOT EXISTS idx_topics_name_trgm ON topics USING gin (name gin_trgm_ops);

-- 3. 题库主表（兼容单选 + 一材多问连选题 + 2x2 公式网格 + 不可变 question_uid）
CREATE TABLE IF NOT EXISTS questions (
    uid                 VARCHAR(64) PRIMARY KEY,
    chapter_id          SMALLINT NOT NULL REFERENCES chapters(id),
    topic_id            INT REFERENCES topics(id) ON DELETE SET NULL,
    topic_name          VARCHAR(128) NOT NULL DEFAULT '',
    importance          VARCHAR(16) NOT NULL DEFAULT '必背',
    source_name         VARCHAR(64) NOT NULL DEFAULT '语雀核心库',
    exam_session        VARCHAR(32),
    exam_no             SMALLINT,
    is_multi_blank      BOOLEAN NOT NULL DEFAULT FALSE,
    grid2x2             BOOLEAN NOT NULL DEFAULT FALSE,
    shared_stem         TEXT NOT NULL,
    code_block          TEXT,
    diagram_urls        JSONB NOT NULL DEFAULT '[]'::jsonb,
    sub_questions       JSONB NOT NULL,
    quality_flags       JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_pages        JSONB NOT NULL DEFAULT '[]'::jsonb,
    analysis_image_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
    merged_sessions     JSONB NOT NULL DEFAULT '[]'::jsonb,
    ai_explain_cache    TEXT,
    stem_hash           CHAR(64) NOT NULL UNIQUE,
    status              VARCHAR(16) NOT NULL DEFAULT 'published',
    version             INT NOT NULL DEFAULT 1,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_q_topic ON questions(chapter_id, topic_id) WHERE status = 'published';
CREATE INDEX IF NOT EXISTS idx_q_session ON questions(exam_session, exam_no) WHERE status = 'published';
CREATE INDEX IF NOT EXISTS idx_q_stem_trgm ON questions USING gin (shared_stem gin_trgm_ops);

-- 4. 第 15 章计算机专业英语词卡表
CREATE TABLE IF NOT EXISTS vocab_cards (
    uid             VARCHAR(64) PRIMARY KEY,
    chapter_id      SMALLINT NOT NULL DEFAULT 15 REFERENCES chapters(id),
    en              VARCHAR(256) NOT NULL,
    zh              VARCHAR(256) NOT NULL,
    category        VARCHAR(64) NOT NULL DEFAULT '核心高频词',
    source_page     INT NOT NULL DEFAULT 1,
    version         INT NOT NULL DEFAULT 1,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_vocab_en_trgm ON vocab_cards USING gin (en gin_trgm_ops);

-- 5. 教材 & 笔记 RAG 向量知识库表（HNSW 向量 + GIN 全文 + pg_trgm）
CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id              BIGSERIAL PRIMARY KEY,
    chunk_uid       VARCHAR(64) NOT NULL UNIQUE,
    source_type     VARCHAR(24) NOT NULL,          -- 'textbook' | 'chapter_note' | 'cheat_100'
    source_priority SMALLINT NOT NULL DEFAULT 2,   -- 1=官方教材, 2=考点笔记, 3=速记
    book_title      VARCHAR(128) NOT NULL,
    chapter_id      SMALLINT REFERENCES chapters(id),
    section_path    VARCHAR(256) NOT NULL DEFAULT '',
    page_no         INT,
    content         TEXT NOT NULL,
    content_hash    CHAR(64) NOT NULL,
    embedding       VECTOR(1024),
    tsv             TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chunks_chapter ON knowledge_chunks(chapter_id, source_priority);
CREATE INDEX IF NOT EXISTS idx_chunks_vec ON knowledge_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_chunks_tsv ON knowledge_chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS idx_chunks_content_trgm ON knowledge_chunks USING gin (content gin_trgm_ops);

-- 6. 用户表（按需 wx.login 绑定，跨考季保留薄弱画像）
CREATE TABLE IF NOT EXISTS users (
    id                      VARCHAR(64) PRIMARY KEY,
    openid                  VARCHAR(128) NOT NULL UNIQUE,
    nickname                VARCHAR(64) NOT NULL DEFAULT '软考备考者',
    exam_target_date        DATE,
    study_mode              VARCHAR(16) NOT NULL DEFAULT 'normal',
    weak_chapter_profile    JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. 用户做题进度、错题与艾宾浩斯复习状态表
CREATE TABLE IF NOT EXISTS user_question_progress (
    user_id         VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question_uid    VARCHAR(64) NOT NULL REFERENCES questions(uid) ON DELETE CASCADE,
    wrong_count     INT NOT NULL DEFAULT 0,
    correct_streak  INT NOT NULL DEFAULT 0,
    next_review_at  TIMESTAMPTZ,
    is_flagged      BOOLEAN NOT NULL DEFAULT FALSE,
    is_mastered     BOOLEAN NOT NULL DEFAULT FALSE,
    last_answer     JSONB,
    last_is_correct BOOLEAN,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, question_uid)
);
CREATE INDEX IF NOT EXISTS idx_uqp_review ON user_question_progress(user_id, next_review_at)
    WHERE is_mastered = FALSE;

-- 8. 每日备考热力图聚合表（支撑 365 天绿格子与模考金框日）
CREATE TABLE IF NOT EXISTS user_daily_activity (
    user_id         VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    study_date      DATE NOT NULL,
    solved_count    INT NOT NULL DEFAULT 0,
    correct_count   INT NOT NULL DEFAULT 0,
    mock_score      SMALLINT,
    top_chapter_id  SMALLINT REFERENCES chapters(id),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, study_date)
);

-- 9. 离线队列幂等去重表
CREATE TABLE IF NOT EXISTS sync_events (
    client_event_id VARCHAR(128) PRIMARY KEY,
    user_id         VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_type      VARCHAR(32) NOT NULL,
    question_uid    VARCHAR(64),
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_sync_events_user ON sync_events(user_id, created_at DESC);

-- 10. 跨考季二战归档快照表
CREATE TABLE IF NOT EXISTS season_archives (
    id                      BIGSERIAL PRIMARY KEY,
    user_id                 VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    season_label            VARCHAR(64) NOT NULL,
    archived_at             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    summary_stats           JSONB NOT NULL DEFAULT '{}'::jsonb,
    weak_chapter_profile    JSONB NOT NULL DEFAULT '{}'::jsonb,
    progress_snapshot       JSONB NOT NULL DEFAULT '[]'::jsonb,
    activity_snapshot       JSONB NOT NULL DEFAULT '[]'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_season_archives_user ON season_archives(user_id, archived_at DESC);

-- 11. 教材溯源精讲预生成缓存表
CREATE TABLE IF NOT EXISTS rag_explain_cache (
    question_uid    VARCHAR(64) NOT NULL REFERENCES questions(uid) ON DELETE CASCADE,
    followup_key    VARCHAR(24) NOT NULL DEFAULT 'default',
    answer_markdown TEXT NOT NULL,
    citations       JSONB NOT NULL DEFAULT '[]'::jsonb,
    provider        VARCHAR(32) NOT NULL DEFAULT 'local',
    model_name      VARCHAR(64) NOT NULL DEFAULT 'grounded-template-v1',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (question_uid, followup_key)
);

-- 12. 题库纠错回流表
CREATE TABLE IF NOT EXISTS feedback_reports (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             VARCHAR(64) REFERENCES users(id) ON DELETE SET NULL,
    question_uid        VARCHAR(64) NOT NULL,
    report_type         VARCHAR(32) NOT NULL,
    detail              TEXT NOT NULL,
    suggested_answer    VARCHAR(32),
    status              VARCHAR(24) NOT NULL DEFAULT 'pending',
    resolution_note     TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at         TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_feedback_status ON feedback_reports(status, created_at DESC);

-- 13. 用户站内致谢/热更通知表
CREATE TABLE IF NOT EXISTS user_notifications (
    id                  BIGSERIAL PRIMARY KEY,
    user_id             VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    notif_type          VARCHAR(32) NOT NULL DEFAULT 'errata_resolved',
    title               VARCHAR(128) NOT NULL,
    message             TEXT NOT NULL,
    question_uid        VARCHAR(64),
    feedback_id         BIGINT,
    is_read             BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    read_at             TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_user_notif_user_read
    ON user_notifications(user_id, is_read, created_at DESC);

-- 14. 微信一次性订阅消息授权配额表（含每日防重发时间戳）
CREATE TABLE IF NOT EXISTS subscribe_quotas (
    user_id             VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    template_id         VARCHAR(128) NOT NULL,
    remaining_count     INT NOT NULL DEFAULT 0,
    last_authorized_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_sent_at        TIMESTAMPTZ,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, template_id)
);

-- 15. 灰度与生产发布记录表（canary / production / rollback）
CREATE TABLE IF NOT EXISTS publish_releases (
    id                  BIGSERIAL PRIMARY KEY,
    channel             VARCHAR(24) NOT NULL,      -- 'canary' | 'production'
    global_version      VARCHAR(32) NOT NULL,
    min_client_version  VARCHAR(32) NOT NULL DEFAULT '1.0.0',
    release_notes       TEXT NOT NULL DEFAULT '',
    manifest_payload    JSONB NOT NULL,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_publish_channel_active ON publish_releases(channel, is_active, created_at DESC);
