/**
 * P0 Offline Starter Bundle (< 60 KB) for softexam-pass.
 * Guarantees 100% zero-network first-run usability (Day 0 diagnostic, topic drills,
 * multi-blank SQL, 2x2 relational algebra formula grid, scratchpad math, mock exam,
 * textbook-cited RAG cache, and Chapter 15 vocab flashcards + exam SOP).
 */

const STARTER_TOPICS_BY_CHAPTER = {
  1: [
    { name: 'CPU 运算器 / 控制器 / 程序计数器', importance: '必背', cheatSheet: 'PC 存放下一条指令地址；IR 存当前指令；AR 存主存地址；DR 存数据缓冲。' },
    { name: '流水线吞吐率与加速比', importance: '必背', cheatSheet: '流水线执行时间 = 首条指令时间 + (n-1)×最长段周期；吞吐率 = n / 总时间。' }
  ],
  2: [
    { name: '编译程序与解释程序', importance: '必背', cheatSheet: '编译生成目标代码独立运行；解释边翻译边执行不生成目标程序。词法分析用有限自动机，语法分析用上下文无关文法。' },
    { name: '文法与正规式 / 有限自动机', importance: '了解', cheatSheet: 'NFA 与 DFA 等价，均识别正规语言（3型文法）。' }
  ],
  3: [
    { name: '著作权保护期与职务作品', importance: '必背', cheatSheet: '自然人软件著作权保护期：终生+死后50年；法人/单位：首次发表后50年。职务作品一般归单位，但署名权归作者。' }
  ],
  4: [
    { name: '三级模式与两级映像', importance: '必背', cheatSheet: '口诀「外视、中表、内文件」。外模式/模式映像保证逻辑独立性；模式/内模式映像保证物理独立性。' },
    { name: '关系代数与查询优化', importance: '必背', cheatSheet: 'σ 选行，π 选列，⋈ 自然连接（去重同名列）。查询优化铁律：尽早执行选择 σ 和投影 π。' },
    { name: 'SQL 查询与分组聚合', importance: '必背', cheatSheet: 'WHERE 过滤分组前元组（禁止聚集函数）；HAVING 过滤 GROUP BY 后的分组；ORDER BY ... DESC 降序。' },
    { name: '范式分解（1NF / 2NF / 3NF / BCNF）', importance: '必背', cheatSheet: '2NF 消非主属性对码的部分函数依赖；3NF 消传递依赖；BCNF 消主属性对码的部分与传递依赖。' }
  ],
  5: [
    { name: '封装、继承、多态与绑定', importance: '必背', cheatSheet: '动态绑定（运行时多态）基于继承与方法重写；静态绑定（编译时）对应方法重载。' },
    { name: 'SOLID 面向对象设计原则', importance: '必背', cheatSheet: '开闭原则（对扩展开放、对修改关闭）；里氏替换（子类可替换父类）；依赖倒置（依赖抽象不依赖细节）。' }
  ],
  6: [
    { name: 'UML 类图关系（聚合 / 组合 / 依赖）', importance: '必背', cheatSheet: '依赖：虚线箭头；关联：实线；聚合：空心菱形（生命周期独立）；组合：实心菱形（同生共死）；泛化：空心三角实线。' }
  ],
  7: [
    { name: '创建型与结构型设计模式', importance: '必背', cheatSheet: '工厂方法（子类决定实例化）；适配器（接口转换）；装饰器（动态增强职责）；代理（控制访问）。' },
    { name: '行为型设计模式（观察者 / 策略）', importance: '必背', cheatSheet: '观察者：一对多状态联动通知；策略：封装可互换算法族；状态：内部状态改变行为。' }
  ],
  8: [
    { name: '死锁必要条件与最小临界资源计算', importance: '必背', cheatSheet: '死锁四条件：互斥、请求与保持、不可剥夺、环路等待。不死锁公式：M >= n × (k - 1) + 1。' },
    { name: '进程状态转换与 PV 信号量', importance: '必背', cheatSheet: 'P(S) 申请资源 S--（S<0 阻塞）；V(S) 释放资源 S++（S<=0 唤醒）。' }
  ],
  9: [
    { name: '模块内聚与耦合强度排序', importance: '必背', cheatSheet: '耦合由低(好)到高(坏)：非直接 < 数据 < 标记 < 控制 < 外部 < 公共 < 内容。内聚由高(好)到低(坏)：功能 > 顺序 > 通信 > 过程 > 时间 > 逻辑 > 偶然。' }
  ],
  10: [
    { name: 'CMM / CMMI 能力成熟度分级', importance: '必背', cheatSheet: '1初始级(无序) → 2可重复/已管理级(项目级进度跟踪) → 3已定义级(组织级标准过程) → 4已管理/量化级(度量) → 5优化级(持续改进)。' },
    { name: '软件测试（白盒覆盖与黑盒等价类）', importance: '必背', cheatSheet: '白盒逻辑覆盖由弱到强：语句 < 判定 < 条件 < 判定/条件 < 条件组合 < 路径覆盖。McCabe 环路复杂度 V(G)=E-N+2=判定节点+1。' },
    { name: '软件开发过程模型（瀑布 / 敏捷 / 螺旋）', importance: '必背', cheatSheet: '瀑布模型适合需求明确；螺旋模型核心是引入风险分析；敏捷宣言强调个体与交互、可工作软件。' }
  ],
  11: [
    { name: '对称 / 非对称加密与数字签名', importance: '必背', cheatSheet: '对称加密（AES/DES）快、密钥共享；非对称（RSA）公钥加密私钥解密；数字签名用发送方私钥签名、公钥验证（抗抵赖）。' }
  ],
  12: [
    { name: 'CIDR 子网划分与 TCP/IP 协议', importance: '必背', cheatSheet: '主机数 = 2^(32-前缀) - 2。TCP 面向连接可靠（三次握手），UDP 无连接高效；DNS 端口 53，HTTPS 443，SSH 22。' }
  ],
  13: [
    { name: '二叉树遍历与哈夫曼树', importance: '必背', cheatSheet: '先序(根左右)、中序(左根右)、后序(左右根)；n0 = n2 + 1；哈夫曼树带权路径长度 WPL 最小。' }
  ],
  14: [
    { name: '分治、动态规划与贪心算法', importance: '了解', cheatSheet: '动态规划：最优子结构 + 重叠子问题；贪心：贪心选择性质；归并排序稳定 O(n log n)，快排最坏 O(n^2)。' }
  ],
  15: [
    { name: '专业英语答题要领与 503 高频词表', importance: '必背', cheatSheet: '先看首句定技术领域，再扫选项词性与专业术语，结合软工/数据库/网络常识 4 分钟稳拿 5 分。' }
  ]
};

const STARTER_QUESTIONS = [
  {
    uid: 'q_ch04_starter_3schema',
    chapter_id: 4,
    topic_name: '三级模式与两级映像',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2015年下半年',
    exam_no: 51,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '口诀：外视 · 中表 · 内文件',
    recall_cue: '回忆三级模式（外模式 / 概念模式 / 内模式）在关系数据库中分别对应的对象名称，以及两级映像分别保证哪类独立性。',
    shared_stem: '数据库系统通常采用三级模式结构：外模式、模式和内模式。在关系数据库中，这三级模式分别对应数据库的（51）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '51',
        options: [
          '基本表、存储文件和视图',
          '视图、基本表和存储文件',
          '基本表、视图和存储文件',
          '视图、存储文件和基本表'
        ],
        option_images: [],
        answer: 'B',
        analysis: '关系数据库的三级模式映射关系固定为：外模式对应「视图（View）」，概念模式对应「基本表（Base Table）」，内模式对应「存储文件」。外模式/模式映像保证逻辑独立性，模式/内模式映像保证物理独立性。'
      }
    ]
  },
  {
    uid: 'q_ch04_starter_sql_multi',
    chapter_id: 4,
    topic_name: 'SQL 查询与分组聚合',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2023年上半年',
    exam_no: 54,
    is_multi_blank: true,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: 'GROUP BY 分组后聚合筛选必用 HAVING',
    recall_cue: '对比 WHERE 与 HAVING 在 SQL 执行顺序中的区别，以及降序排列的固定关键字。',
    shared_stem: '【共享题干】现有选课表 SC(Sno, Cno, Grade)，查询选修课程超过 3 门且平均成绩不低于 85 分的学生学号及平均分，并按平均分降序输出。请补全 SQL 语句中的（54）和（55）两处空缺：',
    code_block: 'SELECT Sno, AVG(Grade) AS AvgG\nFROM SC\nGROUP BY Sno\n(54)______ COUNT(Cno) > 3 AND AVG(Grade) >= 85\n(55)______ AvgG DESC;',
    diagram_urls: [],
    sub_questions: [
      {
        label: '54',
        options: ['WHERE', 'HAVING', 'DISTINCT', 'UNION'],
        option_images: [],
        answer: 'B',
        analysis: 'WHERE 作用于分组前的基表元组，不能包含 COUNT/AVG 等聚集函数；HAVING 短语作用于 GROUP BY 分组之后，用于筛选满足聚集条件的分组。'
      },
      {
        label: '55',
        options: ['GROUP BY', 'SORT BY', 'ORDER BY', 'RANK BY'],
        option_images: [],
        answer: 'C',
        analysis: 'SQL 标准排序子句为 ORDER BY，DESC 表示降序，ASC 表示升序（默认）。'
      }
    ]
  },
  {
    uid: 'q_ch04_starter_relalg_2x2',
    chapter_id: 4,
    topic_name: '关系代数与查询优化',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2009年上半年',
    exam_no: 55,
    is_multi_blank: false,
    grid2x2: true,
    option_layout: 'grid2x2',
    formula_hint: 'σ(选择行) · π(投影列) · ⋈(自然连接)',
    recall_cue: '回忆查询优化启发式规则：选择与投影应尽早执行，且投影时不能丢弃连接所需的公共属性列。',
    shared_stem: '设有关系模式 R(A, B, C) 和 S(B, C, D)，若要查询满足 R.A = \'1\' 且与 S 自然连接后仅保留属性 A、D 的最优等价关系代数表达式为（55）。',
    code_block: 'R(A, B, C) ⋈ S(B, C, D)   WHERE R.A = \'1\'',
    diagram_urls: [],
    sub_questions: [
      {
        label: '55',
        options: [
          'π_{A,D}(σ_{A=\'1\'}(R) ⋈ S)',
          'σ_{A,D}(π_{A=\'1\'}(R) ⋈ S)',
          'π_{A,D}(R × S)',
          'σ_{A=\'1\'}(π_{A,D}(R) ⋈ S)'
        ],
        option_images: [],
        answer: 'A',
        analysis: '先对 R 执行行选择 σ_{A=\'1\'}(R) 缩减元组数，再与 S 按公共属性 B、C 自然连接 ⋈，最后投影 π_{A,D}。选项 B 混淆了 σ 与 π；选项 C 漏掉条件；选项 D 提前投影丢弃了 B、C 且 R 中不含 D。'
      }
    ]
  },
  {
    uid: 'q_ch04_starter_3nf_bcnf',
    chapter_id: 4,
    topic_name: '范式分解（1NF / 2NF / 3NF / BCNF）',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2022年下半年',
    exam_no: 53,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: 'BCNF：每个非平凡函数依赖的决定因素都包含候选码',
    recall_cue: '回忆 2NF、3NF 与 BCNF 依次消除的函数依赖类型。',
    shared_stem: '若关系模式 R 属于 3NF，且不存在主属性对候选码的部分函数依赖和传递函数依赖，则 R 必然属于（53）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '53',
        options: ['1NF', '2NF', 'BCNF', '4NF'],
        option_images: [],
        answer: 'C',
        analysis: '3NF 仅消除了非主属性对码的部分和传递依赖；若进一步消除主属性对码的部分和传递依赖（即所有决定因素均为超码），则达到 BCNF。'
      }
    ]
  },
  {
    uid: 'q_ch10_starter_cmmi',
    chapter_id: 10,
    topic_name: 'CMM / CMMI 能力成熟度分级',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2021年上半年',
    exam_no: 29,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '2级项目级 · 3级组织级标准过程 · 4级量化 · 5级优化',
    recall_cue: '区分 CMM/CMMI 第 2 级与第 3 级的核心特征关键词。',
    shared_stem: '能力成熟度模型（CMM）将软件过程成熟度划分为 5 个等级。其中，达到第 3 级（已定义级）的核心特征是（29）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '29',
        options: [
          '建立了基本项目管理过程来跟踪费用、进度和功能特性',
          '组织级标准软件过程已文档化、标准化并集成到所有项目中',
          '收集软件过程和产品质量的详细度量并进行定量控制',
          '通过过程定量反馈与创新思想实现过程的持续优化'
        ],
        option_images: [],
        answer: 'B',
        analysis: 'A 为第 2 级（可重复级/已管理级）；B 为第 3 级（已定义级），核心是组织级标准过程；C 为第 4 级（量化管理级）；D 为第 5 级（优化级）。'
      }
    ]
  },
  {
    uid: 'q_ch10_starter_mccabe',
    chapter_id: 10,
    topic_name: '软件测试（白盒覆盖与黑盒等价类）',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2023年下半年',
    exam_no: 33,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: 'McCabe 环路复杂度 V(G) = E - N + 2 = 判定节点数 + 1',
    recall_cue: '回忆白盒测试中各种逻辑覆盖强弱关系及 McCabe 复杂度计算公式。',
    shared_stem: '在白盒测试技术中，以下逻辑覆盖准则按检错能力从弱到强排序正确的是（33）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '33',
        options: [
          '语句覆盖 < 判定覆盖 < 条件组合覆盖 < 路径覆盖',
          '判定覆盖 < 语句覆盖 < 条件覆盖 < 路径覆盖',
          '路径覆盖 < 条件组合覆盖 < 判定覆盖 < 语句覆盖',
          '语句覆盖 < 条件组合覆盖 < 判定覆盖 < 路径覆盖'
        ],
        option_images: [],
        answer: 'A',
        analysis: '白盒逻辑覆盖由弱到强依次为：语句覆盖 < 判定（分支）覆盖 < 判定/条件覆盖 < 条件组合覆盖 < 路径覆盖。'
      }
    ]
  },
  {
    uid: 'q_ch10_starter_spiral',
    chapter_id: 10,
    topic_name: '软件开发过程模型（瀑布 / 敏捷 / 螺旋）',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2022年上半年',
    exam_no: 28,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '螺旋模型 = 瀑布 + 演化原型 + 风险分析',
    recall_cue: '思考瀑布模型、原型模型、螺旋模型和敏捷开发各自的适用场景。',
    shared_stem: '在常见软件开发过程模型中，将瀑布模型与快速原型模型相结合，并特别强调了其他模型所忽视的「风险分析」的模型是（28）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '28',
        options: ['V 模型', '喷泉模型', '螺旋模型', '增量模型'],
        option_images: [],
        answer: 'C',
        analysis: '螺旋模型沿螺线旋转，每个周期均包含制定计划、风险分析、实施工程和客户评估四个象限，特别适合大型高风险软件项目。'
      }
    ]
  },
  {
    uid: 'q_ch08_starter_deadlock',
    chapter_id: 8,
    topic_name: '死锁必要条件与最小临界资源计算',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2023年上半年',
    exam_no: 25,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '最小不死锁公式：M >= n × (k - 1) + 1',
    recall_cue: '先写出“每个进程先拿 k-1 个仍不够，只要再多 1 个就能打破死锁”的极限推导式，可用草稿板演算。',
    shared_stem: '某系统中有 4 个同类临界资源供若干并发进程共享，若每个进程最多需要申请 2 个该类资源，为保证系统绝不发生死锁，最多允许（25）个进程并发执行。',
    code_block: '已知 M = 4，k = 2，求最大整数 n 满足 n × (k - 1) + 1 <= M',
    diagram_urls: [],
    sub_questions: [
      {
        label: '25',
        options: ['2 个', '3 个', '4 个', '5 个'],
        option_images: [],
        answer: 'B',
        analysis: '代入不死锁充分条件 n × (2 - 1) + 1 <= 4，解得 n <= 3。若并发 4 个进程，每人各持 1 个资源并等待第 2 个，则会发生死锁。'
      }
    ]
  },
  {
    uid: 'q_ch01_starter_pipeline',
    chapter_id: 1,
    topic_name: '流水线吞吐率与加速比',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2021年下半年',
    exam_no: 4,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: 'T = (t1 + t2 + ... + tk) + (n - 1) × max(ti)',
    recall_cue: '先计算单条指令总耗时，再找出瓶颈段（最长周期），最后代入公式计算 100 条指令耗时。',
    shared_stem: '某指令流水线由取指（2ns）、分析（2ns）、执行（3ns）三个子过程组成，采用流水线方式连续执行 100 条指令，所需总时间为（4）。',
    code_block: 't1 = 2ns, t2 = 2ns, t3 = 3ns, n = 100',
    diagram_urls: [],
    sub_questions: [
      {
        label: '4',
        options: ['300 ns', '304 ns', '307 ns', '700 ns'],
        option_images: [],
        answer: 'B',
        analysis: '首条指令耗时 2 + 2 + 3 = 7ns，此后每经过瓶颈周期 3ns 完成 1 条指令，共 7 + (100 - 1) × 3 = 7 + 297 = 304ns。'
      }
    ]
  },
  {
    uid: 'q_ch02_starter_compiler',
    chapter_id: 2,
    topic_name: '编译程序与解释程序',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2020年下半年',
    exam_no: 20,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '词法分析→有限自动机 · 语法分析→上下文无关文法',
    recall_cue: '回忆编译器前端各阶段（词法、语法、语义）分别检测哪类错误。',
    shared_stem: '在高级语言编译器的前端处理阶段中，能够检查出“变量未声明即使用”或“运算对象类型不匹配”错误的阶段是（20）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '20',
        options: ['词法分析', '语法分析', '语义分析', '代码优化'],
        option_images: [],
        answer: 'C',
        analysis: '词法分析识别非法字符/单词拼写；语法分析识别括号不匹配等结构错误；语义分析执行类型检查、作用域与变量声明校验。'
      }
    ]
  },
  {
    uid: 'q_ch03_starter_copyright',
    chapter_id: 3,
    topic_name: '著作权保护期与职务作品',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2022年下半年',
    exam_no: 11,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '单位软件著作权：首次发表后 50 年（截至第50年12月31日）',
    recall_cue: '区分自然人软件著作权与法人软件著作权的保护期计算起点。',
    shared_stem: '根据我国《计算机软件保护条例》，法人或者其他组织的软件著作权保护期为（11）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '11',
        options: [
          '25 年，截止于软件首次发表后第 25 年的 12 月 31 日',
          '50 年，截止于软件首次发表后第 50 年的 12 月 31 日',
          '50 年，截止于软件开发完成后第 50 年的 12 月 31 日',
          '永久保护，不受时间限制'
        ],
        option_images: [],
        answer: 'B',
        analysis: '法人或其他组织的软件著作权保护期为 50 年，截止于软件首次发表后第 50 年的 12 月 31 日；但自开发完成之日起 50 年内未发表的不再保护。'
      }
    ]
  },
  {
    uid: 'q_ch06_starter_uml',
    chapter_id: 6,
    topic_name: 'UML 类图关系（聚合 / 组合 / 依赖）',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2023年上半年',
    exam_no: 42,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '聚合=空心菱形(弱拥有) · 组合=实心菱形(同生共死)',
    recall_cue: '回想公司与部门（组合）vs 社团与成员（聚合）在 UML 类图中的箭头符号。',
    shared_stem: '在 UML 类图中，若整体对象的销毁必然导致其所有部分对象同时销毁，这种强拥有关系应采用（42）表示。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '42',
        options: [
          '带空心菱形的实线（聚合）',
          '带实心菱形的实线（组合）',
          '带空心三角形的虚线（实现）',
          '带普通箭头的虚线（依赖）'
        ],
        option_images: [],
        answer: 'B',
        analysis: '组合（Composition）用带实心菱形的实线表示，表示部分与整体共命运、同生命周期；聚合（Aggregation）用空心菱形，部分可独立存在。'
      }
    ]
  },
  {
    uid: 'q_ch07_starter_pattern',
    chapter_id: 7,
    topic_name: '行为型设计模式（观察者 / 策略）',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2022年下半年',
    exam_no: 46,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '一对多状态自动通知 = 观察者模式 (Observer)',
    recall_cue: '区分观察者模式、策略模式、装饰器模式和适配器模式的意图。',
    shared_stem: '当一个目标对象的状态发生改变时，需要自动通知并更新所有依赖于它的多个视图对象，最适合采用的设计模式是（46）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '46',
        options: ['适配器模式 (Adapter)', '装饰器模式 (Decorator)', '观察者模式 (Observer)', '单例模式 (Singleton)'],
        option_images: [],
        answer: 'C',
        analysis: '观察者模式定义了对象间一对多的依赖关系，当一个对象状态变化时，所有依赖者都会收到通知并自动更新。'
      }
    ]
  },
  {
    uid: 'q_ch09_starter_cohesion',
    chapter_id: 9,
    topic_name: '模块内聚与耦合强度排序',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2021年下半年',
    exam_no: 31,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '高内聚（功能内聚最强）· 低耦合（数据耦合最优）',
    recall_cue: '默背内聚 7 个等级与耦合 7 个等级的先后顺序。',
    shared_stem: '在结构化软件设计中，若一个模块内部的所有元素都为完成同一个单一功能而紧密协作，则该模块的内聚类型属于（31）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '31',
        options: ['逻辑内聚', '时间内聚', '通信内聚', '功能内聚'],
        option_images: [],
        answer: 'D',
        analysis: '功能内聚是最高等级的内聚，模块中所有元素共同完成一个单一且明确的功能，最符合高内聚低耦合原则。'
      }
    ]
  },
  {
    uid: 'q_ch11_starter_signature',
    chapter_id: 11,
    topic_name: '对称 / 非对称加密与数字签名',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2023年上半年',
    exam_no: 7,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '数字签名：发送方私钥签、发送方公钥验（保证不可否认性）',
    recall_cue: '区分“加密通信（用接收方公钥）”与“数字签名（用发送方私钥）”的密钥方向。',
    shared_stem: '甲向乙发送一份重要电子合同，为确保合同内容未被篡改且甲事后无法抵赖，甲对合同摘要进行数字签名时应使用（7）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '7',
        options: ['甲的私钥', '甲的公钥', '乙的私钥', '乙的公钥'],
        option_images: [],
        answer: 'A',
        analysis: '数字签名由发送方（甲）使用自己的私钥对报文摘要加密生成，接收方（乙）使用甲的公钥验证，从而保证完整性与抗抵赖性。'
      }
    ]
  },
  {
    uid: 'q_ch12_starter_cidr',
    chapter_id: 12,
    topic_name: 'CIDR 子网划分与 TCP/IP 协议',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2022年下半年',
    exam_no: 67,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '可用主机数 = 2^(32 - 前缀长度) - 2',
    recall_cue: '用 32 减去掩码前缀长度得到主机位，再减掉网络地址和广播地址 2 个保留地址。',
    shared_stem: '某公司分配到一个 CIDR 地址块 192.168.10.0/26，该子网中最多可分配给主机的有效 IP 地址数量为（67）。',
    code_block: '前缀 = 26 → 主机位 = 32 - 26 = 6',
    diagram_urls: [],
    sub_questions: [
      {
        label: '67',
        options: ['30', '62', '64', '126'],
        option_images: [],
        answer: 'B',
        analysis: '主机位为 32 - 26 = 6 位，总地址数 2^6 = 64 个，除去全 0 网络地址和全 1 广播地址，可用主机数为 64 - 2 = 62 个。'
      }
    ]
  },
  {
    uid: 'q_ch13_starter_btree',
    chapter_id: 13,
    topic_name: '二叉树遍历与哈夫曼树',
    importance: '必背',
    source_name: '历年真题精选',
    exam_session: '2021年上半年',
    exam_no: 59,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '二叉树恒等式：叶子数 n0 = 度为2的节点数 n2 + 1',
    recall_cue: '回忆二叉树度与节点数恒等式 n0 = n2 + 1。',
    shared_stem: '一棵非空二叉树中，若度为 2 的结点个数为 15，度为 1 的结点个数为 8，则该二叉树的叶子结点个数为（59）。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '59',
        options: ['14', '15', '16', '23'],
        option_images: [],
        answer: 'C',
        analysis: '由二叉树性质 n0 = n2 + 1，与度为 1 的结点数无关，故叶子结点数 n0 = 15 + 1 = 16。'
      }
    ]
  },
  {
    uid: 'q_ch14_starter_dp',
    chapter_id: 14,
    topic_name: '分治、动态规划与贪心算法',
    importance: '了解',
    source_name: '历年真题精选',
    exam_session: '2023年上半年',
    exam_no: 63,
    is_multi_blank: false,
    grid2x2: false,
    option_layout: 'list',
    formula_hint: '动态规划两大特征：最优子结构 + 重叠子问题',
    recall_cue: '对比分治法（子问题相互独立）与动态规划（子问题重叠、自底向上填表）。',
    shared_stem: '与分治法相比，动态规划算法更适用于求解子问题之间存在（63）特征的最优化问题。',
    code_block: null,
    diagram_urls: [],
    sub_questions: [
      {
        label: '63',
        options: ['完全独立性', '重叠子问题', '贪心选择性', '随机分布性'],
        option_images: [],
        answer: 'B',
        analysis: '动态规划通过保存已求解子问题的解避免重复计算，其核心前提是问题具备最优子结构与重叠子问题特征。'
      }
    ]
  }
];

const STARTER_RAG_EXPLANATIONS = {
  q_ch04_starter_3schema: {
    default: {
      answer_markdown: '官方教材固定映射：外模式 = 视图（View），概念模式 = 基本表（Base Table），内模式 = 存储文件 [1]。记忆口诀：「外视、中表、内文件」。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 4,
          section_path: '第9章 数据库技术基础 · 9.1.3 三级模式结构',
          page_no: 412,
          excerpt: '在关系数据库中，概念模式对应于基本表，外模式对应于视图，内模式对应于存储文件；外模式/模式映像保证数据的逻辑独立性。',
          score: 0.96
        }
      ]
    },
    pitfall: {
      answer_markdown: '高频易错对比：不要把两级映像的独立性记反！外模式/模式映像 → 逻辑独立性（改表结构不动应用视图）；模式/内模式映像 → 物理独立性（改索引或存储位置不动逻辑表）[1]。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 4,
          section_path: '第9章 数据库技术基础 · 9.1.3 两级映像',
          page_no: 413,
          excerpt: '当数据的物理存储结构改变时，只需调整模式/内模式映像，使模式保持不变，从而保证了数据的物理独立性。',
          score: 0.94
        }
      ]
    },
    example: {
      answer_markdown: '通俗举例：把数据库想象成一栋公寓楼——外模式（视图）是发给不同租客的“户型看房单”；模式（基本表）是整栋楼的“建筑结构蓝图”；内模式（存储文件）则是地基里钢筋水泥和管线的实际堆放方式 [1]。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 4,
          section_path: '第9章 数据库技术基础 · 9.1.3 三级模式结构',
          page_no: 412,
          excerpt: '外模式也称用户模式或子模式，是用户与数据库系统的接口，一个数据库可以有多个外模式，但只有一个模式和内模式。',
          score: 0.92
        }
      ]
    }
  },
  q_ch04_starter_sql_multi: {
    default: {
      answer_markdown: 'SQL 分组查询固定流水线：FROM → WHERE（分组前行过滤）→ GROUP BY（分组）→ HAVING（分组后聚集条件过滤）→ SELECT → ORDER BY（排序）[1]。因此（54）选 HAVING，（55）选 ORDER BY。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 4,
          section_path: '第9章 数据库技术基础 · 9.3.2 SQL 数据查询',
          page_no: 438,
          excerpt: 'HAVING 短语作用于组，从中选择满足条件的组；WHERE 子句作用于基表或视图，不能使用聚集函数作为条件表达式。',
          score: 0.97
        }
      ]
    },
    pitfall: {
      answer_markdown: '高频陷阱：题目中只要看到 COUNT / AVG / SUM / MAX / MIN 出现在条件判断里，一律排除 WHERE，直接锁死 HAVING [1]；另外标准 SQL 排序是 ORDER BY，没有 SORT BY。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 4,
          section_path: '第9章 数据库技术基础 · 9.3.2 SQL 数据查询',
          page_no: 438,
          excerpt: 'ORDER BY 子句对查询结果按一个或多个属性列的升序（ASC）或降序（DESC）排列，默认值为升序。',
          score: 0.93
        }
      ]
    },
    example: {
      answer_markdown: '通俗举例：统计各班平均分时，WHERE 是先剔除缺考同学（分组前筛人），GROUP BY 按班级站队，HAVING 是挑出平均分≥85的优秀班级（分组后筛班），ORDER BY 按名次从高到低排榜 [1]。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 4,
          section_path: '第9章 数据库技术基础 · 9.3.2 SQL 数据查询',
          page_no: 439,
          excerpt: '将元组按指定列的值分组，值相等的元组为一组，然后在每一组中作用聚集函数。',
          score: 0.91
        }
      ]
    }
  },
  q_ch04_starter_relalg_2x2: {
    default: {
      answer_markdown: '查询优化核心原则：尽早执行选择运算 σ 以大幅减少连接前的元组数 [1]。先对 R 执行 σ_{A=\'1\'}(R)，再与 S 自然连接 ⋈，最后投影 π_{A,D}。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 4,
          section_path: '第9章 数据库技术基础 · 9.2.2 关系代数与查询优化',
          page_no: 425,
          excerpt: '查询优化的启发式规则要求尽可能早地执行选择（σ）与投影（π）运算，以减少中间结果关系的大小。',
          score: 0.95
        }
      ]
    },
    pitfall: {
      answer_markdown: '高频陷阱：投影 π 可以提前，但绝不能把自然连接所需的公共属性列（本题的 B、C）提前丢掉，也不能对 R 投影不属于 R 的属性 D [1]。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 4,
          section_path: '第9章 数据库技术基础 · 9.2.2 自然连接',
          page_no: 423,
          excerpt: '自然连接要求两个关系中进行比较的分量必须是相同的属性组，并在结果中把重复的属性列去掉。',
          score: 0.93
        }
      ]
    },
    example: {
      answer_markdown: '通俗举例：两张十万行 Excel 表做 VLOOKUP 连接前，先把表 R 里 A=\'1\' 的 50 行筛出来（σ），再去和表 S 对接（⋈），最后只复制 A、D 两列交差（π），速度提升百倍 [1]。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 4,
          section_path: '第9章 数据库技术基础 · 9.2.2 关系代数与查询优化',
          page_no: 425,
          excerpt: '选择运算从行的角度进行筛选，投影运算从列的角度抽取若干属性。',
          score: 0.90
        }
      ]
    }
  },
  q_ch10_starter_cmmi: {
    default: {
      answer_markdown: 'CMM/CMMI 第 3 级（已定义级）的核心标志是「组织级标准软件过程」[1]。全组织所有项目统一剪裁和使用标准文档化过程。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 10,
          section_path: '第5章 软件工程基础知识 · 5.2 软件过程成熟度',
          page_no: 256,
          excerpt: '第3级已定义级：所有项目都使用经批准、剪裁的组织标准软件过程来开发和维护软件，过程已文档化、标准化。',
          score: 0.96
        }
      ]
    },
    pitfall: {
      answer_markdown: '高频易混：2级（项目级管理，各项目管各自的进度和成本） vs 3级（组织级标准过程，公司统一标准） vs 4级（定量/量化度量） vs 5级（持续优化）[1]。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 10,
          section_path: '第5章 软件工程基础知识 · 5.2 CMMI分级',
          page_no: 257,
          excerpt: '第2级已管理级重点在于项目级的计划、跟踪与控制，而第3级已定义级上升到组织级的标准过程资产。',
          score: 0.94
        }
      ]
    },
    example: {
      answer_markdown: '通俗举例：2级像“每家分店自己记账、能按时出餐”；3级像“总部出台统一 SOP 手册，所有门店按同一套标准流程做菜”[1]。',
      citations: [
        {
          index: 1,
          source_type: 'official_textbook',
          book_title: '《软件设计师教程（第5版）》',
          chapter_id: 10,
          section_path: '第5章 软件工程基础知识 · 5.2 软件过程成熟度',
          page_no: 256,
          excerpt: '标准过程被集成到组织级过程库中，新项目可按指南进行裁减复用。',
          score: 0.90
        }
      ]
    }
  }
};

const CLOZE_COMPARE_CARDS = [
  {
    id: 'cmp_cmm',
    title: 'CMM 2级 vs 3级',
    leftLabel: '2级（已管理）',
    leftAnswer: '项目级进度与成本',
    rightLabel: '3级（已定义）',
    rightAnswer: '组织级标准过程'
  },
  {
    id: 'cmp_schema',
    title: '数据库两级映像',
    leftLabel: '逻辑独立性',
    leftAnswer: '外模式 / 模式映像',
    rightLabel: '物理独立性',
    rightAnswer: '模式 / 内模式映像'
  },
  {
    id: 'cmp_uml',
    title: 'UML 聚合 vs 组合',
    leftLabel: '聚合（弱拥有）',
    leftAnswer: '空心菱形',
    rightLabel: '组合（同生命周期）',
    rightAnswer: '实心菱形'
  },
  {
    id: 'cmp_sql',
    title: 'SQL 过滤子句',
    leftLabel: '分组前过滤元组',
    leftAnswer: 'WHERE',
    rightLabel: '分组后过滤聚集',
    rightAnswer: 'HAVING'
  }
];

const STARTER_VOCAB_PACK = {
  chapter_id: 15,
  name: '计算机专业英语',
  score_label: '固定5分',
  version: 1,
  intro_notes: '上午第 71–75 题固定 5 分完形填空，机考顺序随机，掌握高频专业术语与三步 SOP 可在 4 分钟内稳拿 4–5 分。',
  sop_tips: [
    '通过首句或出现的核心词汇来推断全文信息。短文首句往往是主题句，先定位文章属于数据库、软件工程、网络还是架构领域。',
    '把握文章发展基本线索。重点关注 however、therefore、whereas、such as 等逻辑连接词，快速判断转折、因果或举例关系。',
    '借助语法知识和专业背景知识确定正确的词汇选项。优先匹配固定专业搭配（如 relational database、design pattern、access control）与词性。'
  ],
  sop_steps: [
    '第一步 · 通读全文：利用 40 秒快速浏览段落抓主题与技术领域，跳过生词不纠结细节。',
    '第二步 · 复读答题：结合空白前后半句语境、语法词性与计算机专业常识逐空锁定答案。',
    '第三步 · 重读检查：将所选 5 词代入全文通读核验逻辑与语法连贯性，确认无误后交卷。'
  ],
  cards: [
    { uid: 'vocab_en_001', en: 'abstract class', zh: '抽象类', category: '面向对象与UML', example: 'An abstract class cannot be instantiated directly.' },
    { uid: 'vocab_en_002', en: 'aggregation', zh: '聚合关系', category: '面向对象与UML', example: 'Aggregation denotes a whole-part relationship with independent lifecycles.' },
    { uid: 'vocab_en_003', en: 'polymorphism', zh: '多态性', category: '面向对象与UML', example: 'Polymorphism allows objects of different classes to respond to the same message.' },
    { uid: 'vocab_en_004', en: 'encapsulation', zh: '封装', category: '面向对象与UML', example: 'Encapsulation hides internal implementation details behind public interfaces.' },
    { uid: 'vocab_en_005', en: 'inheritance', zh: '继承', category: '面向对象与UML', example: 'Inheritance promotes code reuse between base classes and subclasses.' },
    { uid: 'vocab_en_006', en: 'design pattern', zh: '设计模式', category: '面向对象与UML', example: 'Design patterns capture proven solutions to recurring architectural problems.' },
    { uid: 'vocab_en_007', en: 'boundary class', zh: '边界类', category: '面向对象与UML', example: 'A boundary class mediates interaction between actors and the system.' },
    { uid: 'vocab_en_008', en: 'use case diagram', zh: '用例图', category: '面向对象与UML', example: 'Use case diagrams model functional requirements from the user perspective.' },
    { uid: 'vocab_en_009', en: 'relational schema', zh: '关系模式', category: '数据库与SQL', example: 'A relational schema defines the attributes and constraints of a table.' },
    { uid: 'vocab_en_010', en: 'referential integrity', zh: '参照完整性', category: '数据库与SQL', example: 'Foreign keys enforce referential integrity across related tables.' },
    { uid: 'vocab_en_011', en: 'normalization', zh: '规范化', category: '数据库与SQL', example: 'Normalization reduces data redundancy and update anomalies.' },
    { uid: 'vocab_en_012', en: 'transaction', zh: '事务', category: '数据库与SQL', example: 'Database transactions satisfy ACID properties: atomicity, consistency, isolation, durability.' },
    { uid: 'vocab_en_013', en: 'concurrency control', zh: '并发控制', category: '数据库与SQL', example: 'Two-phase locking is a classic concurrency control protocol.' },
    { uid: 'vocab_en_014', en: 'query optimization', zh: '查询优化', category: '数据库与SQL', example: 'Query optimization rewrites expressions to minimize intermediate tuples.' },
    { uid: 'vocab_en_015', en: 'software architecture', zh: '软件体系结构', category: '软件工程', example: 'Software architecture defines high-level components and connectors.' },
    { uid: 'vocab_en_016', en: 'maintainability', zh: '可维护性', category: '软件工程', example: 'High cohesion and low coupling significantly improve maintainability.' },
    { uid: 'vocab_en_017', en: 'regression testing', zh: '回归测试', category: '软件工程', example: 'Regression testing verifies that recent code changes did not break existing features.' },
    { uid: 'vocab_en_018', en: 'agile methodology', zh: '敏捷方法论', category: '软件工程', example: 'Agile methodology emphasizes iterative delivery and customer collaboration.' },
    { uid: 'vocab_en_019', en: 'configuration management', zh: '配置管理', category: '软件工程', example: 'Software configuration management tracks version histories and baselines.' },
    { uid: 'vocab_en_020', en: 'beta testing', zh: 'Beta 测试', category: '软件工程', example: 'Beta testing is conducted by end users in a real production-like environment.' },
    { uid: 'vocab_en_021', en: 'deadlock avoidance', zh: '死锁避免', category: '操作系统与架构', example: 'The Banker algorithm is used for dynamic deadlock avoidance.' },
    { uid: 'vocab_en_022', en: 'virtual memory', zh: '虚拟存储器', category: '操作系统与架构', example: 'Paging enables virtual memory larger than physical RAM.' },
    { uid: 'vocab_en_023', en: 'asynchronous action', zh: '异步动作', category: '操作系统与架构', example: 'An asynchronous action sends a request without blocking the caller.' },
    { uid: 'vocab_en_024', en: 'pipeline hazard', zh: '流水线冲突/冒险', category: '操作系统与架构', example: 'Data forwarding mitigates pipeline hazards in modern CPUs.' },
    { uid: 'vocab_en_025', en: 'cache coherence', zh: '缓存一致性', category: '操作系统与架构', example: 'Multicore processors implement protocols to maintain cache coherence.' },
    { uid: 'vocab_en_026', en: 'middleware', zh: '中间件', category: '操作系统与架构', example: 'Middleware decouples distributed services across heterogeneous platforms.' },
    { uid: 'vocab_en_027', en: 'digital signature', zh: '数字签名', category: '网络与信息安全', example: 'A digital signature ensures authenticity, integrity, and non-repudiation.' },
    { uid: 'vocab_en_028', en: 'asymmetric encryption', zh: '非对称加密', category: '网络与信息安全', example: 'RSA is a widely adopted asymmetric encryption algorithm.' },
    { uid: 'vocab_en_029', en: 'access control', zh: '访问控制', category: '网络与信息安全', example: 'Role-based access control restricts system resources by user roles.' },
    { uid: 'vocab_en_030', en: 'firewall', zh: '防火墙', category: '网络与信息安全', example: 'A firewall filters incoming and outgoing network traffic based on security rules.' },
    { uid: 'vocab_en_031', en: 'packet switching', zh: '分组交换', category: '网络与信息安全', example: 'The Internet relies on packet switching for resilient data delivery.' },
    { uid: 'vocab_en_032', en: 'bandwidth', zh: '带宽', category: '网络与信息安全', example: 'Higher network bandwidth allows greater data throughput per second.' },
    { uid: 'vocab_en_033', en: 'time complexity', zh: '时间复杂度', category: '数据结构与算法', example: 'Merge sort guarantees O(n log n) worst-case time complexity.' },
    { uid: 'vocab_en_034', en: 'dynamic programming', zh: '动态规划', category: '数据结构与算法', example: 'Dynamic programming stores subproblem results to avoid redundant computation.' },
    { uid: 'vocab_en_035', en: 'binary search tree', zh: '二叉排序树', category: '数据结构与算法', example: 'In-order traversal of a binary search tree yields sorted keys.' },
    { uid: 'vocab_en_036', en: 'hash collision', zh: '哈希冲突', category: '数据结构与算法', example: 'Chaining and open addressing are common methods to resolve hash collisions.' }
  ]
};

/**
 * Generate a realistic seeded starter daily activity sample for first-time guest display
 * so the 365-day heatmap immediately demonstrates levels + mock gold-frame days.
 */
function buildStarterDailyActivity(todayStr) {
  const parts = String(todayStr || '2026-12-25').split('-').map(Number);
  const base = new Date(parts[0], parts[1] - 1, parts[2]);
  const map = {};
  const pad = (n) => String(n).padStart(2, '0');
  for (let offset = 120; offset >= 1; offset -= 1) {
    const d = new Date(base.getFullYear(), base.getMonth(), base.getDate() - offset);
    const key = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
    const wave = (offset * 17 + 7) % 11;
    if (wave <= 3) continue;
    const isMock = offset % 28 === 0;
    const solved = isMock ? 75 : (wave <= 5 ? 5 : wave <= 7 ? 12 : wave <= 9 ? 22 : 34);
    const correct = Math.round(solved * (0.64 + (wave % 4) * 0.06));
    map[key] = {
      study_date: key,
      solved_count: solved,
      correct_count: correct,
      mock_score: isMock ? Math.min(64, Math.max(44, correct)) : null,
      top_chapter_id: ((offset % 12) + 1)
    };
  }
  return map;
}

module.exports = {
  STARTER_TOPICS_BY_CHAPTER,
  STARTER_QUESTIONS,
  STARTER_RAG_EXPLANATIONS,
  CLOZE_COMPARE_CARDS,
  STARTER_VOCAB_PACK,
  buildStarterDailyActivity
};
