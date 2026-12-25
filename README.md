# 软考通关 · softexam-pass

> 面向 **软考中级（软件设计师 · 上午综合知识 75 分）** 的开源全栈备考套件。  
> 以 **iOS 26 Liquid Glass × Apple Fitness / Health / App Store × GitHub 365 天热力图** 打造极致学习体验，结合 **教材 RAG 权威页码溯源** 与 **免发版题库增量热更新**，助考生高效冲过 45 分及格线。

---

## 核心特性

- **iOS 26 Liquid Glass × Apple 生态美学**
  - 三层 W3C DTCG 设计令牌，支持 **Apple Health 透亮浅色** 与 **Apple Fitness 纯黑 OLED 深色** 双主题切换。
  - **Apple Fitness 通关三环**（45 分估分冲刺 / 今日微考点时长 / 艾宾浩斯巩固）+ **GitHub 全年 365 天绿格子热力图**（含 75 题全真模考金框日）。
  - 专为原生微信小程序 **标准 WebView 渲染** 调优（明确禁用不稳定的 Skyline），同屏活跃模糊层 `≤ 3`，内置 `@supports not (backdrop-filter: blur(1px))` 实底高对比降级。
- **科学通关路径与防背答案刷题引擎**
  - 严格遵循 `1→15` **五阶段黄金通关序**（先拿高频高 ROI 章节，数据结构与算法难章后置）。
  - 支持 **A/B/C/D 选项乱序**、**一材多问连选题**、**`2×2` 关系代数/公式网格**、**手写 Canvas 草稿板**、**主动回忆挖空对比卡**、**艾宾浩斯错题巩固**。
- **权威教材 RAG 溯源（微信审核友好）**
  - 基于 PostgreSQL `pgvector` + 关键词混合检索，将官方教材与考点笔记切片入库，提供带精确书名、章节与页码的「教材溯源精讲」与「一搜三得」站内检索。
  - 预生成服务端缓存秒开，零开放式 AI 聊天框风险，大幅压低 LLM 成本。
- **免发版题库热更新 & 开发者分屏校对台**
  - 每题绑定不可变业务主键 `question_uid`，勘误与新增考季真题经 CDN 分章 Gzip 包增量热更新，**绝不丢失用户错题与学习进度**。
  - 内置左右分屏 PDF 校对台，支持 `Canary 测试号灰度 → Production 全量 → 3 秒一键回滚`。
- **弱网离线容灾 & 游客免登录先用**
  - 冷启动直接以游客态体验摸底、刷题与模考，按需静默 `wx.login` 原子合并上云；地铁断网自动写入本地离线队列，恢复联网静默幂等补传。

---

## 技术栈

| 模块 | 技术选型 |
|---|---|
| **微信小程序客户端** | 原生微信小程序（强制标准 **WebView** 渲染，禁用 Skyline）+ 三层 CSS Variables Design System |
| **服务端与检索** | Python 3.11+ · FastAPI · PostgreSQL 16 (`pgvector` + `pg_trgm`) · 对象存储 COS/OSS + CDN |
| **离线清洗管线** | Python PDF 解析与切片 · 归一化哈希 + 向量相似度查重 · WebP 导图/题图裁切 · Gzip 静态包构建 |
| **设计系统** | W3C DTCG (`tokens.json`) · CSS Tokens (`tokens.css`) · 单文件可交互原型与组件目录 |

---

## Monorepo 结构

```text
softexam-pass/
├── AGENTS.md                  # AI 接管单一路由入口（工程约束与上下文指针）
├── miniprogram/               # 原生微信小程序客户端（标准 WebView）
├── server/                    # FastAPI + PostgreSQL (pgvector) 服务端与分屏校对台
├── etl/                       # PDF 清洗、查重与分章静态题包构建管线
├── design-system/             # iOS 26 Liquid Glass 设计系统手册、令牌、原型与架构文档
│   ├── MASTER.md              # 设计系统工程手册
│   ├── tokens.json / .css     # 三层 Design Tokens（含 WebView 降级）
│   ├── prototype.html         # 可交互 4-Tab 小程序原型（直接用浏览器打开预览）
│   ├── ds-catalog.html        # 组件库与状态矩阵目录
│   └── backend-rag-architecture.md # 服务端 DDL、RAG 管线与热更新协议
└── docs/
    ├── ROADMAP.md             # 分步实施蓝图与验收门禁（Step 0 ~ Step 4）
    ├── DATA-SOURCES.md        # 本地只读原始资料库映射与边界规范
    └── RELEASE-CHECKLIST.md   # 生产部署、微信提审合规自查与真机 60fps 核对清单
```

---

## 快速预览设计系统与原型

无需安装任何依赖，直接在浏览器打开以下文件即可体验完整双主题交互原型与设计系统目录：

- 交互原型：[design-system/prototype.html](design-system/prototype.html)
- 组件目录：[design-system/ds-catalog.html](design-system/ds-catalog.html)
- 设计规范：[design-system/MASTER.md](design-system/MASTER.md)
- 架构文档：[design-system/backend-rag-architecture.md](design-system/backend-rag-architecture.md)

---

## 开发路线图

详细交付项与验收标准见 [docs/ROADMAP.md](docs/ROADMAP.md)：

- **Step 0**（已完成）：初始化 Monorepo 骨架、`AGENTS.md`、修订版 Liquid Glass（标准 WebView）设计系统与项目文档
- **Step 1**（已完成）：Python ETL 清洗管线（现已全量跑通 `1→15` 全部 15 章语雀 PDF）
- **Step 2**（已完成）：FastAPI + PostgreSQL (`pgvector`) 服务端骨架、核心 API 与 687 页官方教材 + 128 页笔记 RAG 管线
- **Step 3**（已完成）：原生微信小程序（标准 WebView）4-Tab 核心体验与离线热更新闭环
- **Step 4**（工程收官 · 待填入正式 AppID 提审）：左右分屏 PDF 校对发布台（`/admin`）、`Canary → Production → Rollback` 5 版快照保留、纠错致谢通知、每日 20:00 艾宾浩斯订阅提醒与 [docs/RELEASE-CHECKLIST.md](docs/RELEASE-CHECKLIST.md) 提审自查清单

---

## 版权与免责声明

1. **零版权资料原则**：本开源仓库**仅包含开源程序代码、设计系统令牌、交互原型与技术架构文档**，不包含、也不分发任何第三方受版权保护的教材 PDF、辅导机构讲义或真题原件。
2. **本地自备数据源**：开发者与学习者部署运行时，需合法自备学习资料并在本地通过 `.env` 配置只读路径（详见 [docs/DATA-SOURCES.md](docs/DATA-SOURCES.md)），所有 `.pdf` 与 `data/` 目录均已被 `.gitignore` 严格忽略。
3. **非官方声明**：本项目为社区开源备考工具，与全国计算机技术与软件专业技术资格（水平）考试官方机构无隶属关系。

---

## License

本项目基于 [MIT License](LICENSE) 开源。
