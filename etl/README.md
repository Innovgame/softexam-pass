# etl — PDF 清洗、去重与静态题包构建管线

软考通关（softexam-pass）离线数据清洗与打包工具链目录（Step 1 实施）。

## 核心职责
- 从本地只读原始资料库（由 `.env` 中 `RAW_DATA_DIR` 指定，绝不入 Git）解析 15 章考点笔记、历年真题、解析与官方教材 PDF。
- 生成稳定业务主键 `question_uid` 与归一化 `stem_hash`（精确去重 + `pgvector` 相似度查重），保留「一材多问」连选组结构。
- 裁切思维导图与 UML / ER 题图为无水印 WebP，并构建分章 Gzip 静态题包（含 SHA-256 校验）供 CDN 分发。

原始数据源映射详见 [docs/DATA-SOURCES.md](../docs/DATA-SOURCES.md)。
