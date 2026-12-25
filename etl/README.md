# etl — PDF 清洗、Vision OCR、去重与静态题包构建管线

软考通关（`softexam-pass`）离线数据清洗与打包工具链（Step 1 交付）。

## 核心特性
- **严格只读源目录**：通过 `.env` 中 `RAW_DATA_DIR` 只读访问本地语雀 PDF 资料库，零改动源目录，产物输出至已被 `.gitignore` 忽略的 `data/processed/`。
- **零付费 API 离线跑通**：结合 `PyMuPDF`（版面块提取 + 语雀全页水印/页眉页脚过滤 + 黄色答案高亮向量矩形解析）与 macOS 原生 `Vision` 框架（`VNRecognizeTextRequest`，离线中英双语 OCR + SHA-256 磁盘缓存），并预留 `VLMRefinerHook` 供后续疑难公式页精修。
- **Canonical JSON Schema（Pydantic v2）**：完整兼容单选题、一材多问连选题（`is_multi_blank` + `sub_questions[]`）、`2×2` 公式图网格（`grid2x2` + `option_images[]`）、不可变主键 `uid`、归一化查重指纹 `stem_hash` 及第 15 章专业英语 `VocabBundle`。
- **自动查重、质量审计与静态打包**：归一化哈希精确去重合并 + 相似度疑似重复检测 + 完整性审计（自动路由异常题至 `draft`），输出 `etl_report.json`、分章 `.json.gz` 静态包与含 SHA-256 校验值的 `manifest.json`。

## 目录结构

```text
etl/
├── pyproject.toml
├── .env.example
├── src/softexam_etl/
│   ├── config.py                  # .env 加载与 1..15 五阶段黄金通关序注册表
│   ├── schemas.py                 # Pydantic v2 Canonical Schema（Question / ChapterBundle / VocabBundle / SyncManifest）
│   ├── uid.py                     # 稳定不可变 question_uid 与归一化 stem_hash
│   ├── dedup.py                   # 精确去重合并、疑似重复检测与质量审计
│   ├── packager.py                # 分章 .json.gz 静态包、SHA-256 校验与 manifest.json 构建器
│   ├── cli.py                     # `softexam-etl` 命令行入口
│   └── parsers/
│       ├── pdf_blocks.py          # PyMuPDF 版面提取、水印过滤、高亮检测与 WebP 导出
│       ├── ocr.py                 # macOS Vision 离线 OCR 后端（带缓存）+ 可选 VLM 钩子
│       ├── note_parser.py         # 章节笔记思维导图 WebP 与 必背/了解 标签提取
│       ├── question_parser.py     # 真题 PDF 解析（单选 / 一材多问 / 2×2 公式图 / SQL）
│       ├── analysis_aligner.py    # 解析 PDF 答案（高亮+OCR）与精讲对齐
│       └── english_vocab_parser.py# 第 15 章专业英语 SOP 与双栏双语词表解析
└── tests/                         # pytest 自动化测试套件
```

## 快速使用

```bash
cd etl
cp .env.example ../.env  # 如仓库根目录尚无 .env，可按需调整 RAW_DATA_DIR

# 1. 创建虚拟环境并安装依赖（推荐 uv）
uv venv --python 3.12
uv pip install -e ".[dev]"

# 2. 运行 P0 三章（4 数据库、10 软件工程、15 计算机专业英语）完整 ETL
.venv/bin/softexam-etl run --chapters 4 10 15

# 3. 校验生成的 manifest.json 与全部 .json.gz SHA-256 及 Schema 完整性
.venv/bin/softexam-etl validate

# 4. 运行自动化单元测试
.venv/bin/pytest -v
```

输出目录（均已被 `.gitignore` 忽略，不入 Git）：
- `data/processed/chapters/`：可读 JSON（`ch04.json`、`ch10.json`、`vocab.json`）
- `data/processed/packs/`：CDN 分发 Gzip 静态包（`ch04_v1.json.gz`、`ch10_v1.json.gz`、`vocab_v1.json.gz`、`manifest.json`）
- `data/processed/assets/`：去水印 WebP 思维导图、题目配图与解析校对原图
- `data/processed/reports/etl_report.json`：章节量化统计与 `draft` 质量审计报告

原始数据源映射详见 [docs/DATA-SOURCES.md](../docs/DATA-SOURCES.md)。
