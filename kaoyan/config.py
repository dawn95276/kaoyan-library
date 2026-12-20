# -*- coding: utf-8 -*-
"""全局配置：路径、科目种子、枚举常量。"""

import os

# 项目根目录（kaoyan 包的上一级），所有数据都放在这里
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "kaoyan.db")
LOGS_DIR = os.path.join(BASE_DIR, "logs")

# 无窗口运行时的退出策略：页面全部关闭后，超过该秒数没有心跳就退出服务
AUTO_EXIT_TAB_TTL = 20      # 单个标签页超过这么久没心跳，视为已关闭
AUTO_EXIT_POLL = 2          # 服务端检查间隔（秒）

SECRET_KEY = "kaoyan-local-only"
MAX_UPLOAD_SIZE = 4 * 1024 * 1024 * 1024  # 单次上传上限 4GB

CATEGORIES = ["讲义", "教材", "真题", "习题", "视频", "音频", "课件", "笔记", "其他"]

STATUS_LABEL = {"todo": "未开始", "learning": "学习中", "done": "已完成"}

SORT_OPTIONS = {
    "new": "m.created_at DESC, m.id DESC",
    "old": "m.created_at ASC, m.id ASC",
    "updated": "m.updated_at DESC, m.id DESC",
    "title": "m.title ASC",
    "size": "m.file_size DESC",
    "progress": "m.progress DESC, m.created_at DESC",
}

SUBJECT_SEED = [
    {
        "slug": "math",
        "name": "数学（一）",
        "short_name": "数学",
        "color": "#3457d5",
        "icon": "math",
        "exam_info": "高等数学 · 线性代数 · 概率论与数理统计",
        "description": "考研数学一，150 分。重基础、重计算，配套讲义、真题与错题整理。",
        "sort_order": 1,
        "children": [],
    },
    {
        "slug": "english",
        "name": "英语（一）",
        "short_name": "英语",
        "color": "#0e9f6e",
        "icon": "english",
        "exam_info": "完型 · 阅读 · 新题型 · 翻译 · 写作",
        "description": "考研英语一，100 分。词汇、长难句、真题精读与作文模板。",
        "sort_order": 2,
        "children": [],
    },
    {
        "slug": "politics",
        "name": "政治",
        "short_name": "政治",
        "color": "#c2410c",
        "icon": "politics",
        "exam_info": "马原 · 毛中特 · 史纲 · 思修法基 · 时政",
        "description": "考研政治，100 分。选择题靠刷题，分析题靠背诵与框架。",
        "sort_order": 3,
        "children": [],
    },
    {
        "slug": "cs408",
        "name": "408 计算机学科专业基础",
        "short_name": "408",
        "color": "#7c3aed",
        "icon": "chip",
        "exam_info": "数据结构 · 计算机组成原理 · 操作系统 · 计算机网络",
        "description": "408 综合，150 分。四门专业课各占 45 / 45 / 35 / 25 分左右。",
        "sort_order": 4,
        "children": [
            {
                "slug": "ds",
                "name": "数据结构",
                "short_name": "数据结构",
                "color": "#6d28d9",
                "icon": "tree",
                "exam_info": "约 45 分",
                "description": "线性表、栈队列、串、树与二叉树、图、查找、排序，以及算法设计大题。",
                "sort_order": 1,
            },
            {
                "slug": "co",
                "name": "计算机组成原理",
                "short_name": "组成原理",
                "color": "#7c3aed",
                "icon": "chip",
                "exam_info": "约 45 分",
                "description": "数据表示、运算器、存储系统、指令系统、CPU、总线与 IO。",
                "sort_order": 2,
            },
            {
                "slug": "os",
                "name": "操作系统",
                "short_name": "操作系统",
                "color": "#8b5cf6",
                "icon": "layers",
                "exam_info": "约 35 分",
                "description": "进程与线程、内存管理、文件系统、IO 管理，重在原理串联。",
                "sort_order": 3,
            },
            {
                "slug": "net",
                "name": "计算机网络",
                "short_name": "计算机网络",
                "color": "#a855f7",
                "icon": "network",
                "exam_info": "约 25 分",
                "description": "体系结构、物理层、数据链路层、网络层、传输层、应用层。",
                "sort_order": 4,
            },
        ],
    },
]

DEFAULT_SETTINGS = {
    "user_name": "同学",
    "exam_name": "考研初试",
    "exam_date": "2027-12-19",
    "daily_goal": "180",
    "theme": "light",
    "school": "目标院校",
    "scheme": "11408",
    "auto_exit_enabled": "1",     # 关闭网页后自动退出
    "auto_exit_seconds": "60",    # 无心跳多少秒后退出
}

# 预设方案之外的科目：切换方案时按需创建，不影响已有数据
EXTRA_SUBJECTS = [
    {
        "slug": "math2",
        "name": "数学（二）",
        "short_name": "数学二",
        "color": "#2563eb",
        "icon": "math",
        "exam_info": "高等数学 · 线性代数",
        "description": "考研数学二，150 分。不考概率论与数理统计，重基础与计算。",
        "sort_order": 1,
        "children": [],
        # 首次创建时从数学一复制章节，跳过概率论
        "chapter_seed_from": {"slug": "math", "exclude": ["概率论与数理统计"]},
    },
    {
        "slug": "english2",
        "name": "英语（二）",
        "short_name": "英语二",
        "color": "#0d9488",
        "icon": "english",
        "exam_info": "完型 · 阅读 · 新题型 · 翻译 · 写作",
        "description": "考研英语二，100 分。题型与英语一接近，翻译与写作要求略有不同。",
        "sort_order": 2,
        "children": [],
        "chapter_seed_from": {"slug": "english", "exclude": []},
    },
    {
        "slug": "major",
        "name": "专业课（自命题）",
        "short_name": "专业课",
        "color": "#0f766e",
        "icon": "book",
        "exam_info": "院校自命题科目",
        "description": "自命题专业课，可在「考试方案」里自定义子板块，在「章节体系」里维护章节。",
        "sort_order": 4,
        "children": [],
    },
]

# 常见考试方案：subjects 按显示顺序排列，切换时只增不删
SCHEME_PRESETS = [
    {
        "key": "11408",
        "name": "11408 标准方案",
        "short": "11408 · 数学一 / 英语一 / 政治 / 408",
        "desc": "计算机统考标准组合：数学一、英语一、政治、408。",
        "subjects": ["math", "english", "politics", "cs408"],
    },
    {
        "key": "22408",
        "name": "数二英二 + 408",
        "short": "22408 · 数学二 / 英语二 / 政治 / 408",
        "desc": "数学二、英语二、政治，专业课仍考 408。",
        "subjects": ["math2", "english2", "politics", "cs408"],
    },
    {
        "key": "major",
        "name": "数学一 / 英语一 / 政治 / 自命题",
        "short": "学硕组合 · 数学一 / 英语一 / 政治 / 自命题",
        "desc": "公共课按学硕组合，专业课为院校自命题，可自定义子板块。",
        "subjects": ["math", "english", "politics", "major"],
    },
    {
        "key": "custom",
        "name": "完全自定义",
        "short": "自定义科目与子板块",
        "desc": "不套用预设，自行增删科目、子板块与章节。",
        "subjects": [],
    },
]

SCHEME_INDEX = {item["key"]: item for item in SCHEME_PRESETS}
SUBJECT_LIBRARY = {item["slug"]: item for item in SUBJECT_SEED + EXTRA_SUBJECTS}


# 知识点章节体系：科目 → 章节 → 小节，keywords 用于图片识别后的自动归类
CHAPTER_SEED = {
    "math": [
        {
            "name": "高等数学",
            "keywords": "高等数学,高数,极限,导数,微分,积分,级数,微分方程,多元函数,重积分,曲线积分,曲面积分,空间解析几何",
            "sections": [
                {"name": "函数、极限与连续", "keywords": "极限,无穷小,无穷大,等价无穷小,连续,间断点,渐近线,洛必达,夹逼准则"},
                {"name": "一元函数微分学", "keywords": "导数,求导,高阶导数,隐函数,参数方程求导,微分中值定理,罗尔,拉格朗日,柯西,单调性,极值,最值,凹凸,拐点"},
                {"name": "一元函数积分学", "keywords": "不定积分,定积分,原函数,换元积分,分部积分,反常积分,积分上限函数,定积分应用"},
                {"name": "向量代数与空间解析几何", "keywords": "向量,数量积,向量积,平面方程,直线方程,曲面,空间曲线"},
                {"name": "多元函数微分学", "keywords": "偏导数,全微分,多元函数,方向导数,梯度,条件极值,拉格朗日乘数"},
                {"name": "多元函数积分学", "keywords": "二重积分,三重积分,曲线积分,曲面积分,格林公式,高斯公式,斯托克斯"},
                {"name": "无穷级数", "keywords": "级数,收敛,发散,幂级数,傅里叶级数,泰勒级数,敛散性"},
                {"name": "常微分方程", "keywords": "微分方程,通解,特解,齐次,非齐次,一阶线性,二阶常系数"},
            ],
        },
        {
            "name": "线性代数",
            "keywords": "线性代数,线代,行列式,矩阵,向量组,秩,线性方程组,特征值,特征向量,二次型,相似,正交",
            "sections": [
                {"name": "行列式", "keywords": "行列式,余子式,代数余子式,范德蒙德"},
                {"name": "矩阵及其运算", "keywords": "矩阵,逆矩阵,伴随矩阵,初等变换,分块矩阵,矩阵的秩"},
                {"name": "向量组的线性相关性", "keywords": "向量组,线性相关,线性无关,极大无关组,秩,施密特正交化"},
                {"name": "线性方程组", "keywords": "线性方程组,齐次,非齐次,基础解系,通解,克拉默"},
                {"name": "特征值与特征向量", "keywords": "特征值,特征向量,相似对角化,实对称矩阵,正交矩阵"},
                {"name": "二次型", "keywords": "二次型,标准形,规范形,正定,惯性定理"},
            ],
        },
        {
            "name": "概率论与数理统计",
            "keywords": "概率,随机变量,分布,期望,方差,协方差,大数定律,中心极限定理,数理统计,估计,假设检验",
            "sections": [
                {"name": "随机事件与概率", "keywords": "随机事件,概率,条件概率,全概率,贝叶斯,独立性"},
                {"name": "一维随机变量及其分布", "keywords": "随机变量,分布函数,概率密度,离散型,连续型,正态分布,二项分布,泊松分布"},
                {"name": "多维随机变量及其分布", "keywords": "二维随机变量,联合分布,边缘分布,条件分布,独立性"},
                {"name": "随机变量的数字特征", "keywords": "期望,方差,协方差,相关系数,矩"},
                {"name": "大数定律与中心极限定理", "keywords": "大数定律,中心极限定理,切比雪夫"},
                {"name": "数理统计的基本概念", "keywords": "样本,统计量,样本均值,样本方差,三大分布,卡方分布,t分布,F分布"},
                {"name": "参数估计与假设检验", "keywords": "矩估计,最大似然估计,置信区间,假设检验,显著性水平"},
            ],
        },
    ],
    "english": [
        {
            "name": "词汇",
            "keywords": "词汇,单词,词义,词根,词缀,辨析,熟词僻义,高频词,背单词",
            "sections": [
                {"name": "高频词汇", "keywords": "高频词,核心词,必考词,词汇表"},
                {"name": "熟词僻义与词根词缀", "keywords": "熟词僻义,词根,词缀,构词法,近义词辨析"},
            ],
        },
        {
            "name": "语法与长难句",
            "keywords": "语法,从句,长难句,非谓语,倒装,虚拟语气,句子成分,定语从句,状语从句,名词性从句",
            "sections": [
                {"name": "句子成分与简单句", "keywords": "主语,谓语,宾语,定语,状语,补语,简单句"},
                {"name": "从句", "keywords": "定语从句,状语从句,名词性从句,主语从句,宾语从句,同位语从句"},
                {"name": "非谓语与特殊结构", "keywords": "非谓语,不定式,动名词,分词,独立主格,倒装,强调句,虚拟语气"},
            ],
        },
        {
            "name": "阅读理解",
            "keywords": "阅读,真题阅读,主旨题,细节题,推理题,态度题,例证题,篇章结构",
            "sections": [
                {"name": "题型方法", "keywords": "主旨题,细节题,推理题,态度题,词义句意题,例证题"},
                {"name": "真题精读", "keywords": "真题,精读,长难句分析,段落主旨"},
            ],
        },
        {
            "name": "翻译",
            "keywords": "翻译,英译汉,长句翻译,拆分,意译",
            "sections": [],
        },
        {
            "name": "写作",
            "keywords": "作文,写作,小作文,大作文,书信,通知,图表,模板,范文",
            "sections": [
                {"name": "小作文", "keywords": "小作文,书信,通知,告示,应用文"},
                {"name": "大作文", "keywords": "大作文,图画作文,图表作文,范文,模板"},
            ],
        },
        {
            "name": "新题型与完型",
            "keywords": "新题型,七选五,排序题,小标题,完型,完形填空",
            "sections": [],
        },
    ],
    "politics": [
        {
            "name": "马克思主义基本原理",
            "keywords": "马原,马克思主义,唯物论,辩证法,认识论,唯物史观,政治经济学,科学社会主义",
            "sections": [
                {"name": "唯物论", "keywords": "物质,意识,实践,物质与意识"},
                {"name": "辩证法", "keywords": "联系,发展,矛盾,对立统一,质量互变,否定之否定,五对范畴"},
                {"name": "认识论", "keywords": "实践,认识,真理,价值,感性认识,理性认识"},
                {"name": "唯物史观", "keywords": "社会存在,社会意识,生产力,生产关系,经济基础,上层建筑,人民群众"},
                {"name": "政治经济学与科学社会主义", "keywords": "商品,价值,剩余价值,资本,垄断,社会主义,共产主义"},
            ],
        },
        {"name": "毛泽东思想和中国特色社会主义理论体系概论", "keywords": "毛中特,毛泽东思想,新民主主义,社会主义改造,邓小平理论,三个代表,科学发展观,新时代", "sections": []},
        {"name": "中国近现代史纲要", "keywords": "史纲,近代史,鸦片战争,辛亥革命,五四运动,抗日战争,新中国成立,改革开放", "sections": []},
        {"name": "思想道德与法治", "keywords": "思修,思想道德,法治,人生观,价值观,道德,法律", "sections": []},
        {"name": "形势与政策", "keywords": "时政,形势与政策,会议,重要讲话,热点", "sections": []},
    ],
    "ds": [
        {"name": "绪论", "keywords": "数据结构,算法,时间复杂度,空间复杂度,逻辑结构,存储结构", "sections": []},
        {"name": "线性表", "keywords": "线性表,顺序表,链表,单链表,双链表,循环链表,静态链表", "sections": []},
        {"name": "栈、队列和数组", "keywords": "栈,队列,循环队列,双端队列,数组,特殊矩阵,稀疏矩阵", "sections": []},
        {"name": "串", "keywords": "串,字符串,模式匹配,KMP,next数组", "sections": []},
        {"name": "树与二叉树", "keywords": "树,二叉树,遍历,先序,中序,后序,层序,线索二叉树,哈夫曼,并查集", "sections": []},
        {"name": "图", "keywords": "图,邻接矩阵,邻接表,广度优先,深度优先,最小生成树,最短路径,拓扑排序,关键路径", "sections": []},
        {"name": "查找", "keywords": "查找,顺序查找,折半查找,二叉排序树,平衡二叉树,散列表,哈希,红黑树,B树", "sections": []},
        {"name": "排序", "keywords": "排序,插入排序,希尔排序,冒泡排序,快速排序,选择排序,堆排序,归并排序,基数排序,稳定性", "sections": []},
    ],
    "co": [
        {"name": "计算机系统概述", "keywords": "计算机系统,冯诺依曼,层次结构,性能指标,CPI,MIPS", "sections": []},
        {"name": "数据的表示和运算", "keywords": "原码,反码,补码,移码,浮点数,IEEE754,定点数,运算器,ALU,溢出", "sections": []},
        {"name": "存储系统", "keywords": "存储器,主存,Cache,虚拟存储器,页表,TLB,RAID,闪存", "sections": []},
        {"name": "指令系统", "keywords": "指令,寻址方式,指令格式,CISC,RISC,汇编", "sections": []},
        {"name": "中央处理器", "keywords": "CPU,控制器,数据通路,流水线,指令周期,中断,异常,微程序", "sections": []},
        {"name": "总线", "keywords": "总线,总线仲裁,总线定时,带宽", "sections": []},
        {"name": "输入输出系统", "keywords": "IO,输入输出,中断方式,DMA,通道,磁盘,RAID", "sections": []},
    ],
    "os": [
        {"name": "操作系统概述", "keywords": "操作系统,内核,系统调用,用户态,内核态,中断,异常", "sections": []},
        {"name": "进程与线程", "keywords": "进程,线程,调度,同步,互斥,信号量,PV操作,死锁,银行家算法,管程", "sections": []},
        {"name": "内存管理", "keywords": "内存管理,分页,分段,页表,虚拟内存,页面置换,缺页,局部性原理,段页式", "sections": []},
        {"name": "文件管理", "keywords": "文件,目录,索引节点,inode,文件分配,磁盘调度,文件系统", "sections": []},
        {"name": "输入输出管理", "keywords": "IO管理,设备管理,缓冲区,SPOOLing,设备驱动,中断处理", "sections": []},
    ],
    "net": [
        {"name": "计算机网络体系结构", "keywords": "OSI,七层,五层,TCP/IP,协议,分层,封装,解封装", "sections": []},
        {"name": "物理层", "keywords": "物理层,编码,调制,信道,带宽,奈奎斯特,香农,传输介质", "sections": []},
        {"name": "数据链路层", "keywords": "数据链路层,帧,差错检测,CRC,海明码,滑动窗口,CSMA/CD,以太网,交换机,VLAN", "sections": []},
        {"name": "网络层", "keywords": "网络层,IP,IP地址,子网划分,CIDR,路由,OSPF,RIP,BGP,ICMP,ARP,NAT", "sections": []},
        {"name": "传输层", "keywords": "传输层,TCP,UDP,三次握手,四次挥手,拥塞控制,流量控制,端口", "sections": []},
        {"name": "应用层", "keywords": "应用层,HTTP,DNS,FTP,SMTP,POP3,DHCP,URL,电子邮件", "sections": []},
    ],
}

