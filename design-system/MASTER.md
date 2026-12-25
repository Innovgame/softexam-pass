# 软考通关 (softexam-pass) — iOS 26 Liquid Glass 完整 Design System 手册（工程交付终稿）

> **设计语言**：**iOS 26 Liquid Glass（光学折射悬浮控制层）** × **Apple Fitness（三环与 OLED 纯黑能量感）** × **Apple Health（分类 Bento 摘要与数据可视化）** × **Apple App Store（大标题编辑感与 Today 主推卡）** × **GitHub（全年 365 天绿格子热力图）**。  
> **渲染目标**：**原生微信小程序标准 WebView 渲染（明确禁用 Skyline，因其不稳定）**，CSS Token 沿用 `--rk-*` / `--lg-*` 命名体系。  
> **配套源文件**：[tokens.json](./tokens.json) ｜ [tokens.css](./tokens.css) ｜ [prototype.html](./prototype.html) ｜ [ds-catalog.html](./ds-catalog.html) ｜ [backend-rag-architecture.md](./backend-rag-architecture.md)

---

## 01 · 主题与色彩体系（Color & Theme Architecture）

严格采用 **三层 Token 架构（Primitive → Semantic → Component）**，支持 **Apple Health 透亮浅色** 与 **Apple Fitness 纯黑 OLED 深色** 零破坏切换；正文文本全部满足 WCAG AA（≥ 4.5:1），关键数字与题干达到 AAA（≥ 7:1）。

### 1.1 表面与文本中性色阶
| 语义 Token | 浅色 (Health Luminous) | 深色 (Fitness OLED) | 使用场景 |
|---|---|---|---|
| `--rk-bg-canvas` | `#F2F2F7` + 6% 顶部柔光 | `#000000`（纯黑 OLED） | 页面大画布（让三环与玻璃控件通透发光） |
| `--rk-bg-card` | `#FFFFFF` | `#1C1C1E` | 一级实体内容卡片（题干、Bento、分组列表） |
| `--rk-bg-nested` | `#F5F5FA` | `#262629` | 二级嵌套块（选项默认态、微考点行、详情卡） |
| `--rk-bg-code` | `#EFEFF5` | `#141416` | SQL / 伪代码 / 关系代数公式块 |
| `--rk-text-primary` | `#111114` (17.6:1) | `#F5F5F7` (16.4:1) | 大标题、题干正文、核心数字 |
| `--rk-text-secondary` | `#52525B` (7.4:1) | `#AEAEB2` (8.1:1) | 解析详情、卡片描述、非选中图标 |
| `--rk-text-tertiary` | `#6E6E73` (5.0:1) | `#8E8E93` (5.4:1) | 年份题号、辅助提示、坐标刻度 |
| `--rk-border-hairline` | `rgba(17,17,20,0.08)` | `rgba(255,255,255,0.09)` | 卡片细边、iOS 列表内部分隔线 |

### 1.2 品牌主色、语义色与 Apple Health 分类色
| 语义角色 | CSS 变量 | 浅色 | 深色 (OLED) | 业务语义 |
|---|---|---|---|---|
| **品牌主色** | `--rk-brand` | `#007AFF` (文字 `#0062CC`) | `#0A84FF` | 主 CTA、激活 Tab、教材 RAG 溯源 |
| **成功 / 过线** | `--rk-success` | `#1B9A3D` (亮 `#28CD41`) | `#30D158` | 答对、突破 45 分线、掌握度 ≥75% |
| **警告 / 标疑** | `--rk-warning` | `#C96A00` (亮 `#FF9500`) | `#FF9F0A` | 待巩固提醒、机考标疑 Flag、选项乱序 |
| **错误 / 必背** | `--rk-danger` | `#D91E48` (亮 `#FA114F`) | `#FF453A` | 错选反馈、`【必背】` 徽标、掌握度 `<50%` |
| **主动回忆紫** | `--rk-purple` | `#9734CB` (亮 `#AF52DE`) | `#BF5AF2` | 挖空自测对比卡、第 15 章专业英语 |

### 1.3 Apple Fitness 三环 & GitHub 365 天热力色阶
- **通关三环**：外环估分 `--ring-score` (`#FA114F → #FF375F`) ｜ 中环今日时长 `--ring-daily` (`#28CD41 → #A4FF00`) ｜ 内环艾宾浩斯 `--ring-review` (`#00A3E0 → #00D4FF`)
- **GitHub 5 阶绿格子**：
  - 浅色：`Lv0 #E9EBF0` → `Lv1 #B8F2C4` → `Lv2 #5CD879` → `Lv3 #28CD41` → `Lv4 #148532`
  - OLED 深色：`Lv0 #262629` → `Lv1 rgba(48,209,88,0.28)` → `Lv2 rgba(48,209,88,0.56)` → `Lv3 #30D158` → `Lv4 #A4FF00`
  - **全真模考日标记**：`--gh-mock-rim` (`#FF9500 / #FF9F0A`) 内描边 `1.5px` 金框

---

## 02 · Liquid Glass 光学材质与海拔阴影（Materials & Elevation）

> **铁律**：微信小程序**强制采用标准 WebView 渲染（明确禁用 Skyline，因其不稳定）**。Liquid Glass 仅用于 **悬浮导航与控制层**，内容卡片保持高对比实底；同屏活跃模糊元素 `≤ 3` 处，并强制提供 `@supports not (backdrop-filter: blur(1px))` 实底高对比降级，保障中低端安卓 WebView 同样 60fps 清晰稳定。

| 材质层级 | CSS 类 / 变量 | Blur / Saturate | 背景透明度 (Light / Dark) | Specular Rim 高光缘 | 适用组件 |
|---|---|---|---|---|---|
| **Regular Glass** | `.lg-surface` | `24px / 190%` | `rgba(255,255,255,0.66)` / `rgba(36,36,40,0.62)` | `inset 0 1px 0.5px` 顶部白光 | 顶部胶囊分段器、搜索胶囊、圆形返回钮 |
| **Prominent Glass** | `.lg-prominent` | `32px / 200%` | `rgba(255,255,255,0.78)` / `rgba(42,42,46,0.74)` | 同上 + 深层悬浮投影 | 悬浮胶囊 TabBar、刷题悬浮工具坞、Modal Sheet |
| **Editorial Footer** | `.today-glass-foot` | `18px / 180%` | `rgba(12,18,32,0.30)` | `1px solid rgba(255,255,255,0.22)` | App Store Today 卡片底部操作条 |
| **WebView / Reduced Transparency Fallback** | `@supports not (backdrop-filter: blur(1px))` & `@media (prefers-reduced-transparency)` | `none` | `#FFFFFF` / `#1C1C1E`（Prominent 深色 `#262629` 实底降级） | 保留 `--rk-border-strong` 强轮廓边 | 不支持 `backdrop-filter` 的安卓 WebView 及无障碍模式实底兜底 |

---

## 03 · 同心圆角、间距韵律与微信安全区（Radius, Spacing & Grid）

### 3.1 同心圆角阶梯（`R_outer = R_inner + Padding`）
| Token | px / rpx | 几何层级 | 典型组件 |
|---|---|---|---|
| `--rk-radius-xl` | `26px / 52rpx` | 外层视觉大卡 | Fitness 三环主卡、App Store Today 大卡 |
| `--rk-radius-lg` | `22px / 44rpx` | 标准内容容器 | Apple Health Bento 摘要卡、iOS 分组列表、Modal 顶圆角(`28px`) |
| `--rk-radius-md` | `16px / 32rpx` | 嵌套交互卡片 | 刷题单选选项、`2×2` 公式网格卡、解析面板、微考点行 |
| `--rk-radius-sm` | `12px / 24rpx` | 小容器与图标 | SF 渐变 Squircle 图标(`9px`–`12px`)、公式提示条、代码块 |
| `--rk-radius-xs` | `6px–8px` | 微型几何元素 | 挖空遮罩块(`6px`)、GitHub 热力方格(`3px`–`3.5px`) |
| `--rk-radius-pill` | `9999px` | 完整胶囊 | 悬浮 TabBar、悬浮工具坞、按钮、徽标、搜索胶囊、进度条 |

### 3.2 间距阶梯（4px / 8rpx 基准）与微信安全区
- **间距阶梯**：`space-1: 4px (8rpx)` ｜ `space-2: 8px (16rpx)` ｜ `space-3: 12px (24rpx)` ｜ `space-4: 16px (32rpx)` ｜ `space-5: 20px (40rpx)` ｜ `space-6: 24px (48rpx)` ｜ `space-8: 32px (64rpx)`
- **微信原生安全区**：基准 `375px = 750rpx`；页面左右边距 `14px–16px`；顶部自定义导航右侧严格预留 `96px (192rpx)` 避让微信原生胶囊；滚动内容区底部预留 `96px` 避让悬浮 Liquid Glass TabBar 与 Home Indicator；所有可点热区 `≥ 44×44pt`。

---

## 04 · 字体与排版阶梯（Typography Scale）

- **字体族**：Display/Text 采用 `-apple-system, "SF Pro Display", "PingFang SC", sans-serif`；代码/公式采用 `"SF Mono", "JetBrains Mono", monospace`；**所有分数、倒计时、题号、百分比强制 `font-variant-numeric: tabular-nums`**。

| 层级 | 字号 (px / rpx) | 字重 | 行高 / 字距 | 用途 |
|---|---|---|---|---|
| **Large Title** | `28–30px / 56–60rpx` | `800` | `1.08 / -0.03em` | 4 大 Tab 顶部大标题（备考摘要/知识考点/全真机考/我的） |
| **Ring / KPI Metric** | `24–28px / 48–56rpx` | `800` | `1.05 / -0.03em` | 估分、模考分、Health Bento 核心指标 |
| **Title 2** | `19px / 38rpx` | `800` | `1.2 / -0.02em` | App Store Today 卡片标题、Sheet 主标题 |
| **Headline / Stem** | `15–16px / 30–32rpx` | `500–600` | `1.65 / 0` | 刷题题干正文（护眼大字模式升至 `17px / 34rpx`） |
| **Body** | `13.5–14.5px / 27–29rpx` | `400` | `1.5 / 0` | 选项正文、解析文本 |
| **Footnote / Meta** | `11–12px / 22–24rpx` | `600` | `1.4 / 0` | 章节分值、年份题号、辅助说明 |
| **Caption 2** | `9.5–10.5px / 19–21rpx` | `600–700` | `1.1 / 0` | 悬浮底栏/工具坞图标标签、热力图坐标 |

---

## 05 · 图标与动效规范（Iconography & Motion）

- **图标规范**：严禁 Emoji 充当 UI 图标；统一使用线性矢量 SVG（`stroke-width: 2px`，`linecap: round`）。业务入口采用 **Apple Settings/Health 渐变 Squircle 容器（`30×30px`，圆角 `9px`，内嵌 `15×15px` 纯白线性图标 + 顶部内高光）**。
- **动效曲线**：
  - 按压反馈：`140ms ease-out`（微缩放 `scale(0.985)` 或透明度过渡，禁止引发周围布局位移）
  - 导航/Sheet/胶囊切换：`260ms cubic-bezier(0.32, 0.72, 0, 1)`（iOS 原生 Snappy Spring）
  - Fitness 三环闭环扫描：`520ms cubic-bezier(0.22, 1, 0.36, 1)`
  - 响应 `@media (prefers-reduced-motion: reduce)` 自动降级为 `1ms`。

---

## 06 · 核心组件规格与全状态矩阵（Component Catalog）

### 6.1 Button（按钮体系）
| 变体 | 背景 | 文字 | 圆角 | 适用场景 |
|---|---|---|---|---|
| **Primary Pill** | `--rk-brand` | `#FFFFFF` | `999px` | 主操作（去刷题 / 确认开启 / 微信云同步） |
| **Soft Pill** | `--rk-brand-soft` | `--rk-brand-text` | `999px` | 次操作（教材溯源 / 挖空对比 / 晒战报） |
| **Ghost Pill** | `--rk-bg-nested` | `--rk-text-secondary` | `999px` | 轻量辅助（纠错 / 问考友 / 上一题） |
| **Destructive** | `--rk-danger` | `#FFFFFF` | `999px` | 关闭草稿 / 危险重置确认 |
| **Circle Glass** | `.lg-surface` | `--rk-text-primary` | `999px` | 顶栏悬浮返回钮（`32×32px`） |

- **尺寸**：`sm (30px高 / 10.5px字)` ｜ `md (38px高 / 12px字)` ｜ `lg (46px高 / 14px字，满宽底栏确认)`
- **状态优先级**：`Disabled (opacity: 0.45, pointer-events: none)` > `Loading (居中旋转指示器 + 文案置灰)` > `Active (scale 0.97 + wx.vibrateShort)` > `Focus (--focus-ring)` > `Hover` > `Default`。

### 6.2 Quiz Option Card（刷题选项 — 单列 & `2×2` 公式网格）
| 状态 | 背景 | 边框 | 序号圆标 | 右侧状态标识 |
|---|---|---|---|---|
| **Default** | `--rk-bg-nested` | `1.5px solid --rk-border-hairline` | 实底卡片圆标 + 字母 | 无 |
| **Selected (模考未交)** | `--rk-brand-soft` | `1.5px solid --rk-brand` | `--rk-brand` 实心 + 白字母 | 蓝色选中态 |
| **Correct (判题正确)** | `--rk-success-soft` | `1.5px solid --rk-success` | `--rk-success` 实心 + `✓` | 绿色「正确」胶囊 |
| **Wrong (用户错选)** | `--rk-danger-soft` | `1.5px solid --rk-danger` | `--rk-danger` 实心 + `✕` | 红粉「错选」胶囊 |
| **Disabled (背题锁定)** | `--rk-bg-nested` | `--rk-border-hairline` | 降不透明度 | 仅高亮正确答案 |

### 6.3 特色业务组件规格
- **Floating Glass TabBar**：高度 `58px`，距底 `16px`，左右边距 `16px`，圆角 `999px`，选中项内部叠加 `--lg-active-pill` 发光胶囊；推入二级刷题页时向下平滑收起（`translateY(90px)`），替换为同位置 **Floating Glass Quiz Dock**（图标+标签）。
- **Active-Recall Cloze（主动回忆挖空胶囊）**：`Masked` 态为 `--rk-brand` 实心遮罩 + 白字「点此揭晓」；点击后切为 `Revealed` 态（`--rk-success-soft` 底 + `--rk-success` 粗体字）。
- **Badges（6 类语义徽标）**：统一 `border-radius: 999px`、`padding: 2.5px 7px`、`10px Bold`——`必背(Danger)` / `了解(Muted)` / `T1高分(Warning)` / `T2稳健(Brand)` / `过线(Success)` / `挖空英语(Purple)`。
- **Empty State（空态规范）**：图标 + 清晰状态文案 + **强制唯一主 CTA 下一跳**（如「今日艾宾浩斯已清零 → 进入下一微考点」），绝不允许死胡同空页面。
- **Form Controls**：iOS Switch（`44×26px` 胶囊轨 + 白色滑块，开 `--switch-track-on` / 关 `--switch-track-off`）、Slider（240m 机考时间分配轴）、Glass Search Pill（内含清除与搜索触发按钮）。

---

## 07 · 工程与合规实施总览

- **微信渲染引擎约束**：`miniprogram/app.json` 严格保持原生微信小程序**标准 WebView 渲染（明确禁止配置 `renderer: "skyline"`，因 Skyline 渲染不稳定）**；样式层直接引入 [tokens.css](./tokens.css)，自动获得 `@supports not (backdrop-filter: blur(1px))` 实底高对比降级。
- **架构与热更新细节**：详见 [backend-rag-architecture.md](./backend-rag-architecture.md)（FastAPI + PostgreSQL `pgvector` 一库双用 + `user_daily_activity` 全年热力表 + 左右分屏校对/Canary 灰度发布台 + 微信无开放 AI 聊天框合规策略 + 游客免登录先用后同步 + 地铁断网离线队列）。

---

## 08 · 微信小程序标准 WebView 样式防坑手册与发版前自检清单

> 以下守则沉淀自 `v0.1.0 → v0.1.1` 真机与模拟器实测排障，已与 `miniprogram/tests/static_compliance.test.mjs` 自动化合规守门测试绑定。

### 8.1 高发对齐坑对照表（禁止写法 vs 推荐写法）

| 问题根因 | 常见现象 | 禁止写法 | 规范写法 |
|---|---|---|---|
| **多行 `<text>` 换行渲染** | 徽标被撑成高圆块、同行绿点与文字上下错行 | `<text class="badge">\n  {{label}}\n</text>` | `<text class="badge">{{label}}</text>`（单行零首尾换行） |
| **`white-space: pre*` 模板缩进** | 代码块上方多空行、首行莫名右移 8 格 | `<view class="quiz-code">\n  {{code}}\n</view>` | `<view class="quiz-code">{{code}}</view>` |
| **组件样式隔离与盒模型缺失** | 边框撑爆图标（如底栏 2×2 格子下溢压字）、Flex 子组件宽度塌陷、暗黑变量不生效 | 组件未设 `styleIsolation`，WXSS 无 `:host` / 无 `box-sizing: border-box` | `options: { styleIsolation: 'apply-shared' }` + `:host { display: block; width: 100%; box-sizing: border-box; }` + 组件内显式声明 `box-sizing: border-box` |
| **微信 `"style": "v2"` `<button>` 污染** | `<button class="btn-ios btn-full">` 强行变成 `184px` 宽并居中偏移 | 仅重置 `button { margin: 0; }`（权重 `(0,0,1)` 低于微信内置 `button:not([size='mini'])`） | 在 `app.wxss` 覆盖 `button, button:not([size='mini'])` 与 `button:not([size='mini']).btn-full`，并清除 `button::after { border: none; }` |
| **自定义顶栏未锁胶囊坐标** | 左侧返回钮/分段器相对右上角微信胶囊偏上或偏下 | 用 `statusBarHeight + 估算高度` 垂直居中 | 以 `capsuleTop` 作 `padding-top`、`capsuleHeight` 作 `.nav-inner` 高度，实现 0px 误差水平齐平 |
| **特殊字符箭头 / 嵌套同底按钮 / 控件碰撞** | `›` 与 `⌄` 基线高低不一、`--rk-bg-nested` 上放同底 `.btn-ghost` 隐身、`<slider>` 滑块压住左侧文字、Canvas 三环内弧压文字 | 直接写 `⌄`、`slider` 零外边距、`inset: 0` 简写 | 统一用纯 CSS `.css-chevron`、嵌套卡片内次按钮改用 `--rk-bg-card + hairline`、`slider` 留足左右 `margin`、用 `top/right/bottom/left: 0` 替代 `inset: 0`、三环内孔直径预留 `≥ 1.35×` 中心文案宽度 |

### 8.2 UI 改动发版前强制自检清单
1. **静态合规与回归守门**：运行 `node --test miniprogram/tests/*.test.mjs` 全部通过（覆盖 Skyline 禁令、组件隔离、`:host`、`box-sizing`、`v2` 按钮重置、顶栏胶囊绑定、零多行 `<text>` 与零 `pre*` 缩进换行）。
2. **双主题模拟器可视化验收**：在微信开发者工具模拟器中分别切换 **浅色（Health Luminous）** 与 **深色（Fitness OLED）**，逐页核查 6 个页面（含 `quiz` 单列 & `2×2` 公式题）的顶栏胶囊齐平度、底栏安全留白、热力图行列齐平度与按钮对比度。
3. **门禁式上传体验版**：统一通过 `./scripts/release-miniprogram.sh <版本号> "<更新说明>"` 上传，脚本会在上传前自动执行全量测试与 Git 工作区洁净检查。
