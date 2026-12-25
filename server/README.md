# server — FastAPI + PostgreSQL (`pgvector`) 服务端

软考通关（softexam-pass）后端服务与开发者校对台目录（Step 2 / Step 4 实施）。

## 核心职责
- **一库双用存储**：PostgreSQL 16 + `pgvector` + `pg_trgm`，统一承载结构化题库、用户进度、365 天热力图聚合表与教材 RAG 向量切片。
- **核心接口**：
  - `/api/v1/sync/manifest`：免发版题库增量热更新与 CDN 分章静态包清单
  - `/api/v1/rag/explain`：预生成缓存的教材页码溯源精讲与预设追问
  - `/api/v1/search/unified`：教材切片 + 必背口诀 + 关联真题「一搜三得」混合检索
  - `/api/v1/auth/wx-login` & `/api/v1/progress/sync`：游客进度合并、幂等离线同步与跨考季重置
- **内部运维台**：左右分屏 PDF 校对审核与 `canary → production → rollback` 灰度发布闭环。

详见 [design-system/backend-rag-architecture.md](../design-system/backend-rag-architecture.md)。
