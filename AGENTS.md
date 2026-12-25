# AGENTS.md — 软考通关 (`softexam-pass`)

面向软考中级（软件设计师 · 上午综合知识 75 分）的开源备考套件：原生微信小程序 + FastAPI/`pgvector` 教材 RAG 与热更新服务端 + Python PDF 清洗 ETL + 开发者分屏校对台。

## Monorepo 结构

| 目录 | 职责 |
|---|---|
| `miniprogram/` | 原生微信小程序客户端（标准 WebView，4-Tab + 沉浸刷题 + 离线队列） |
| `server/` | FastAPI + PostgreSQL (`pgvector`) 一库双用后端与左右分屏校对/灰度发布台 |
| `etl/` | Python PDF 解析、结构化清洗、查重去重、WebP 切图与分章静态包构建 |
| `design-system/` | iOS 26 Liquid Glass × Apple Health/Fitness 设计令牌、交互原型与后端架构契约 |
| `docs/` | 分步路线图 (`ROADMAP.md`) 与本地原始资料映射 (`DATA-SOURCES.md`) |
| `scripts/` | 测试门禁与微信小程序体验版发布脚本 (`release-miniprogram.sh`) |

## 硬性工程约束（Guardrails）

1. **强制标准 WebView 渲染**：`miniprogram/` 一律使用微信原生标准 WebView，`app.json` 禁止配置 `renderer: "skyline"`（Skyline 不稳定）。Liquid Glass 仅用于悬浮导航与控制层，同屏活跃模糊层 `≤ 3`，并保留 `@supports not (backdrop-filter: blur(1px))` 实底高对比降级。
2. **锁定 `1→15` 五阶段黄金通关序**：数据库与前端主序严格保持原资料 `1..15` 编号及 5 阶段分组（`13 数据结构`、`14 算法` 后置至阶段五）；高性价比/薄弱排序仅作视图过滤，不改动章节主键与默认通关序。
3. **微信审核与合规红线**：
   - V1 仅提供预生成缓存的「教材溯源精讲」+ 固定预设追问键（`pitfall` / `example`）+ 站内「一搜三得」混合检索；不设开放式 AI 自由聊天框，不做社区评论区。
   - 冷启动强制进入**游客免登录模式**直接可用；仅在用户主动开启云同步时静默 `wx.login` 并原子合并本地进度。
4. **不可变业务主键 `question_uid`**：所有做题记录、错题本、标疑 Flag 与估分均绑定 `question_uid`；题库热更新与勘误只修订内容或状态，绝不破坏用户历史进度。
5. **仓库零版权/零密钥污染**：所有原始 `.pdf`、清洗产物（`data/raw/`、`data/processed/`）、`.env` 密钥与用户隐私数据严禁入 Git，ETL 统一通过 `.env` 的 `RAW_DATA_DIR` 只读引用本地资料。
6. **小程序标准 WebView 样式对齐铁律与发版门禁**：
   - WXML 内 `<text>` 标签及 `white-space: pre*` 节点**严禁**出现首尾换行缩进（微信 WebView 会将 `\n` 渲染为空行撑畸胶囊或错行）；
   - 全部自定义组件（含 `custom-tab-bar`）必须声明 `styleIsolation: 'apply-shared'`、`:host` 布局规则及显式 `box-sizing: border-box`；禁止 WXSS 通配符 `*` 与旧 WebView 不兼容的 `inset:` 简写；
   - `app.json` 开启 `"style": "v2"` 时，必须以 `button:not([size='mini'])` 覆盖默认 `184px` 宽度与居中外边距；自定义顶栏须直接对齐 `capsuleTop` / `capsuleHeight`；
   - 任何 UI 改动在上传体验版前，必须通过 `node --test miniprogram/tests/*.test.mjs` 并在微信开发者工具模拟器完成**浅色 + OLED 深色双主题截图核验**，统一通过 `scripts/release-miniprogram.sh` 上传（详规见 `design-system/MASTER.md` 第 08 节）。

## 上下文指针（按任务分支按需加载）

| 任务分支 | 必读文档 |
|---|---|
| **UI 样式、令牌、组件与 WebView 降级** | `design-system/MASTER.md`、`design-system/tokens.css`、`design-system/tokens.json` |
| **页面交互、状态流转与视觉基准** | `design-system/prototype.html`、`design-system/ds-catalog.html` |
| **服务端 API、PostgreSQL DDL、教材 RAG、热更新与分屏校对台** | `design-system/backend-rag-architecture.md` |
| **原始 47 份本地 PDF 盘点、章节权重与外部教材/题库路径** | `docs/DATA-SOURCES.md` |
| **当前阶段进度、下步目标与验收门禁** | `docs/ROADMAP.md` |

## 协作与提交规范

- **提交信息**：使用 Conventional Commits（`feat:` / `fix:` / `docs:` / `refactor:` / `chore:` / `test:`）。
- **进度同步**：每完成一个 Roadmap Step 及其全部验收项后，必须在同一提交中勾选 `docs/ROADMAP.md` 对应状态项。
- **只读源原则**：`/Users/recholee/Documents/GitHub/ruankao` 为只读本地资料源，ETL 脚本不得修改或写入该目录。
