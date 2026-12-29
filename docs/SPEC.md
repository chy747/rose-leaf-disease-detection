# 基于机器视觉的玫瑰花叶病虫害检测系统 —— 工程架构与功能设计规格书

> **文档角色**：甲方工程设计文档（直接作为目标仓库 `README.md` 使用，供研发实现方按 `Supervisor–Worker–Critic` 多代理体系直接接手开工）
> **选定方案**：方案三 —— 深度视觉特征提取与数据结构优化（创新型）
> **技术栈**：ISO C11（核心数据结构、高维精确索引、监督判别特征加权、核加权自主分类、有向混淆图与原生计时独立引擎 `rose_engine`） + Python 3.10+（花叶图像治理、仅训练集增强、深度度量表征微调与特征提取、子进程编排与实验可视化）
> **阶段声明**：本文档仅定义系统架构、深度学习与自主分类数学模型、数据结构规格、跨语言进程通信契约、数据 Schema、多代理编排与验收标准；具体仓库目录树、源码命名与运行时文件存放位置由实现方按本文档逻辑模块与参数化接口自主组织并在交付时补齐索引。

---

## 目录

1. [项目目标、任务边界与考核映射](#1-项目目标任务边界与考核映射)
2. [系统总体架构与 C11/Python 混合分工](#2-系统总体架构与-c11python-混合分工)
3. [花叶图像数据集领域分析、数据治理与仅训练集增强规范](#3-花叶图像数据集领域分析数据治理与仅训练集增强规范)
4. [深度主导的双轨视觉特征工程与数据集微调规范](#4-深度主导的双轨视觉特征工程与数据集微调规范)
5. [C11 核心数据结构设计规范](#5-c11-核心数据结构设计规范)
6. [训练集强化自主分类算法（FW-KkNN）、等价检索与追踪规范](#6-训练集强化自主分类算法fw-kknn等价检索与追踪规范)
7. [C11 引擎接口契约、跨进程通信协议与数据 Schema](#7-c11-引擎接口契约跨进程通信协议与数据-schema)
8. [对照实验、性能计时与评测演示协议](#8-对照实验性能计时与评测演示协议)
9. [逻辑 CLI 功能接口规范](#9-逻辑-cli-功能接口规范)
10. [Supervisor–Worker–Critic 多子代理编排与专职分工规范](#10-supervisorworker-critic-多子代理编排与专职分工规范)
11. [甲方验收标准与交付物清单](#11-甲方验收标准与交付物清单)

---

## 1. 项目目标、任务边界与考核映射

### 1.1 任务定义与硬性边界

| 设计维度 | 规格约束 |
| :--- | :--- |
| **输入输出** | 输入为单张或批量玫瑰花叶 RGB 图像；输出为标准整数类别编号（`0`–`4`）及对应中文类别名称，并附带可解释的核加权近邻得分与投票依据。 |
| **任务边界** | 整图单标签五分类任务，**不需要**病斑目标检测或像素级分割定位。 |
| **防信息泄露红线** | 预测阶段**严禁**任何文件路径、文件名、父目录名、EXIF 元数据或真实标签参与特征提取或分类判定；仅允许图像像素内容驱动推理。 |
| **预训练与训练合规红线** | 深度网络在**仅增强后的 `TRAIN` 集合**上进行监督度量表征微调以大幅提升花叶病害判别率，但在导出特征提取器前**必须永久剥离临时训练分类头**，推理阶段仅输出纯视觉嵌入向量；**严禁**直接使用预训练模型或神经分类头输出作为最终分类结果，**严禁**调用 `scikit-learn`/`FAISS` 等现成库替代核心分类器与自编数据结构。 |
| **跨语言边界决策** | 采用**“C11 静态核心库 `librosecore` + 独立原生 C11 可执行引擎 `rose_engine` + Python `subprocess` 二进制/JSON 编排”**，避免跨平台动态库 ABI 差异与 ASan 预加载冲突；原生测试、单步调试、内存体检与 3 次毫秒计时均在纯 C11 进程内零 Python 开销执行。 |
| **数据集训练强化定位** | 采用**“深度监督度量微调（`ConvNeXt-Tiny` + `ArcFace` / `SupCon` 度量学习）+ 仅训练集 5× 增强 + C11 监督 Fisher 特征加权与类均衡核加权近邻分类（`FW-KkNN`）”**双层训练强化路线：既大幅拉开“训练前冻结基线”与“数据集训练后模型”的识别率差距，又在超球面上形成紧致聚团以最大化 C11 精确索引剪枝加速比。 |

### 1.2 课程设计考核指标与系统模块映射矩阵

本架构严格对齐《数据结构》课程设计方案三的六大评分项（满分 100 分）及过程抽查要求：

| 考核项目 | 分值 | 课程核心要求 | 对应系统模块与交付证据 |
| :--- | :---: | :--- | :--- |
| **基础任务（第 2 章）** | 20 | 标签映射与划分（8）、样本组织（6）、特征处理（6） | Python 花叶数据治理（5 类映射与 `Black Sport` 拼写归一、原图与非原图子集严格隔离、同源聚类、`7:1:2` 分层划分、默认开启仅训练集 `5×` 增强且账目分列）+ C11 零 `malloc` `label_map`、`SampleSeqList` 与双计数数组 + C11 监督加权标准化器 |
| **数据结构综合应用（第 3 章）** | 20 | 至少两种自编非线/索引结构，各含选型（3）、核心操作（5）、测试（2）及 S1/S2 状态对比 | C11 主结构一 `MetricBallTree`（树，S1）+ C11 主结构二 `TopKMaxHeap`（堆，S2）+ 结构三 `SampleHashIndex`（拉链哈希表）+ 结构四 `ConfusionGraph`（邻接表有向带权图，支撑第 6.3 节）+ 原生 C11 单元测试与 JSON 状态快照 |
| **核心分类算法（第 4 章）** | 30 | 算法逻辑（15）、正确性与边界处理（10）、验证选参（5）及 A1/A2/A3 追踪 | 数据集微调去头 `ConvNeXt-Tiny` 256 维深度度量特征库 + C11 自主 `FW-KkNN` 分类器（Fisher 监督加权 + 类均衡平方反距离核投票 + 真实欧氏距离和三级破平）+ `VAL` 选参 `(K*, beta*)` + 规范化 A–E 堆验收与编号化逐步追踪日志 |
| **算法分析（第 4.3、5 章）** | 15 | 规定对照实验（5）、复杂度分析（5）、实验解释（5） | 实验一（传统 64 维 vs 数据集训练深度度量 256 维，附冻结预训练 768 维消融）+ 实验二（主测线性+大根堆 vs 度量球树+大根堆，辅测顺序扫描 vs 哈希查找及归并排序 vs 大根堆：100% 等价校验、3 次计时取中位数、统一 `OpsCounter`、字节级空间口径、多规模曲线） |
| **系统演示（第 6 章）** | 5 | 单图预测（2）、批量输出与 5×5 混淆矩阵核验（3） | 在线单图端到端推理与现场参数/检索方式切换 + 逐图预测 CSV + C11 零 `malloc` `confusion_matrix`（含易混类对筛选）+ `ConfusionGraph` 互混病害图分析与 Top 误分清单 |
| **报告与个人答辩（第 7 章、附录）** | 10 | 一键源码复现（4）、独立讲解与现场切换复核（6） | 参数化 CLI 一键复现 + 断网可用本地演示包规范 + 冻结向量双检索即时对比与 A–E 变参抽查命令 |

---

## 2. 系统总体架构与 C11/Python 混合分工

### 2.1 系统端到端架构与边界划分图

系统明确区分四大逻辑边界：**① 训练 / 验证 / 测试数据隔离边界**、**② 深度度量编码器训练与离线建库 / 在线单图推理边界**、**③ 仅训练集增强边界**、**④ Python 深度感知编排层 / 独立 C11 原生核心进程 `rose_engine`（物理防泄露隔离墙）**。

```mermaid
flowchart TD
    subgraph DATA["1. 花叶数据治理与仅训练集增强层（Python）"]
        RAW["玫瑰花叶原始图像源（严禁混入预处理残缺集与不可溯源外部增强集）"] --> AUDIT["Black Sport 拼写归一 + EXIF 校正 + SHA-256 去重与冲突隔离 + 感知哈希同源聚类"]
        AUDIT --> SPLIT["合并原图后分层划分（默认 7:1:2, seed=42）或导入统一划分清单"]
        SPLIT --> TR_O["TRAIN 有效原图"]
        SPLIT --> VA["VAL 有效原图（零增强，仅用于早停与选参）"]
        SPLIT --> TE["TEST 有效原图（零增强，终评严格隔离）"]
        TR_O --> AUG["仅训练集病理保真增强（默认开启：离线 5x 扩充 + 在线随机增强）"]
    end

    subgraph DEEP["2. 深度主导视觉表征训练与离线建库层（Python / PyTorch）"]
        AUG --> TRAIN_ENC["两阶段监督度量微调：ConvNeXt-Tiny + Projection Neck（768->256），ArcFace + SupCon 联合损失"]
        VA -.->|"仅监控验证集嵌入检索准确率，执行早停选优"| TRAIN_ENC
        TRAIN_ENC --> STRIP["永久剥离临时 ArcFace 训练头，导出纯 256 维度量编码器"]
        STRIP --> FE_DEEP["主轨道：微调深度度量特征（256 维，覆盖 TRAIN 5x / VAL / TEST）"]
        TR_O --> FE_FROZEN["消融对照：冻结预训练 ConvNeXt-Tiny（768 维，未微调基线）"]
        VA --> FE_FROZEN
        TE --> FE_FROZEN
        AUG --> FE_TRAD["实验一对标：传统花叶病理特征（64 维，纯像素计算）"]
        VA --> FE_TRAD
        TE --> FE_TRAD
        FE_DEEP --> FBANK["离线二进制特征库（4 字节对齐，零路径，含 5 项质量审计）"]
        FE_FROZEN --> FBANK
        FE_TRAD --> FBANK
    end

    subgraph ONLINE["3. 在线单图预测入口（Python）"]
        IMG["单张输入花叶图像（像素解码后立即丢弃路径与文件名）"] --> PRE_ON["统一 224x224 整叶保边 RGB 预处理"]
        PRE_ON --> FE_ON["已去头深度度量编码器单图前向（256 维纯向量）"]
    end

    subgraph C11["4. 独立原生 C11 引擎 rose_engine（静态链接 librosecore，物理不接触路径与文件名）"]
        direction TB
        SEQLIST["基础模块：label_map / confusion_matrix / SampleSeqList + 双计数数组"]
        HASH["结构三（特征库索引）：SampleHashIndex（链地址法哈希表，支持注入测试哈希函数）"]
        SCALER["监督特征变换器：FeatureScaler（TRAIN 拟合 Z-Score + 零方差保护 + Fisher 判别加权 + L2 归一化）"]
        TREE["核心结构一：MetricBallTree（环形边界度量球树，双边下界 + 叶内 O(1) 反三角精确剪枝）"]
        LINEAR["基准检索器：顺序线性扫描（严格复用同一双精度距离核）"]
        HEAP["核心结构二：TopKMaxHeap（定容大根堆，动态反馈紧致剪枝阈值 tau）"]
        VOTE["自主分类器：FW-KkNN（类均衡平方反距离核投票 + 真实欧氏距离和三级破平）"]
        GRAPH["结构四（误分拓扑分析）：ConfusionGraph（邻接表有向带权图，BFS 可达与互混病害对）"]
        TRACE["全量等价校验 / A-E 验收 / 编号追踪 / 原生单调时钟 3 次计时 + OpsCounter"]

        FBANK --> SEQLIST
        FBANK --> HASH
        SEQLIST --> SCALER
        SCALER --> TREE
        SCALER --> LINEAR
        FE_ON -->|"subprocess 仅传递 float[256] 纯二进制向量（物理防泄露）"| SCALER
        TREE <-->|"闭环协同：候选入堆 / 动态收紧剪枝阈值 tau"| HEAP
        LINEAR --> HEAP
        HEAP --> VOTE
        VOTE --> GRAPH
        TREE -.-> TRACE
        LINEAR -.-> TRACE
        HEAP -.-> TRACE
        HASH -.-> TRACE
    end

    VOTE -->|"UTF-8 JSON stdout"| OUT["Python 编排与出图：类别编号 + 中文名 + Top-K 证据 + 5x5 混淆矩阵 + 图 1/2/3/S1/S2/A1"]
    GRAPH --> OUT
```

### 2.2 C11 与 Python 混合分工契约

| 职责域 | 承载语言 | 核心职责 | 架构设计理由 |
| :--- | :---: | :--- | :--- |
| **花叶数据治理与增强** | Python | 多数据源源头隔离、拼写异常归一、图像完整性解码、EXIF 校正、SHA-256 精确去重、感知哈希同源聚类、分层划分与默认开启的仅训练集 `5×` 增强 | 图像编解码与变换生态完善，避免 C11 引入重型图像编解码库。 |
| **深度视觉表征学习与提取** | Python (PyTorch) | `ConvNeXt-Tiny` 监督度量微调（`ArcFace + SupCon`，支持 GPU 全微调与 CPU 投影颈兜底）、验证早停、永久去头导出、主轨 256 维 + 消融 768 维 + 对标 64 维传统特征提取 | 深度特征是高识别率的核心引擎，通过永久去头物理杜绝直接使用预训练分类输出。 |
| **全部数据结构与核心分类** | **ISO C11** | `label_map`、`confusion_matrix`、`SampleSeqList`、`SampleHashIndex`、`MetricBallTree`、`TopKMaxHeap`、`ConfusionGraph`、监督 Fisher 标准化、统一距离核与 `FW-KkNN` 分类判决 | 结点布局、下标关系、`OpsCounter` 精确操作计数与字节级额外空间完全透明可控；从进程与二进制协议边界物理阻断路径与标签泄露。 |
| **结构测试、体检与基准计时** | **ISO C11** | 独立可执行引擎 `rose_engine` 内置结构单元测试、A–E 验收、全量等价校验与单调时钟 3 次重复计时；支持直接运行 `-fsanitize=address,undefined` 与 `gdb` | 规避 `ctypes` 跨平台 `.so`/`.dll` ABI 与 ASan 预加载痛点，基准计时零 Python 解释器与 GC 污染。 |
| **跨进程编排与出版级出图** | Python (`subprocess`) | 通过标准子进程调用 `rose_engine`、统一参数化 CLI、防泄露改名对抗测试、实验一/二汇总与 300 DPI 中文无乱码图表生成 | 跨 Linux/Windows 编译部署最简，且离线/在线与原生 C11 入口复用完全一致的核心执行文件。 |

---

## 3. 花叶图像数据集领域分析、数据治理与仅训练集增强规范

### 3.1 数据集多源核查规范与标准五分类标签映射

数据集为 **Rose Leaf Disease Dataset**（Kaggle, DOI `10.34740/KAGGLE/DSV/16438706`），全部数据为玫瑰叶片彩色视觉图像。原始发布包通常包含三类不同子集，数据治理层必须执行**源头严格隔离与差异审计**：

| 数据子集类型 | 参考总量 | 处置策略 | 治理与报告第 2.1 节规范 |
| :--- | :---: | :--- | :--- |
| **原始原图子集（Original）** | **2,458** | **唯一正式数据源** | 与任务书五类参考数逐类吻合；合并其自带训练/测试子目录后统一执行全局清洗、去重、同源聚类与 `7:1:2` 分层划分。 |
| **预裁剪/预处理变体子集（如 Precessed）** | 2,445 | **不作主数据（仅做差异审计）** | 相对原图存在缺失样本与跨子集移动差异；`prepare-data` 可选对比导出缺失差异清单供报告 2.1 节审计说明，但严禁作为主数据源。 |
| **数据集自带预增强子集（Augmented）** | 12,991 | **彻底排除** | 无法追溯各增强图对应的原图编号，混入将引发严重跨集同源泄露且违反“原图与增强总数不能相加”的考核规定。 |

**标准五分类映射与异常拼写规范化表**（严禁依赖文件系统目录遍历顺序分配编号，必须按规范化英文名查表；未命中立即硬报错终止）：

| 类别编号 `label_id` | 英文标准名 | 中文标准名 | 参考原图数（张） | 大小写无关异常拼写兼容映射 | 典型花叶视觉病理特征 |
| :---: | :--- | :--- | :---: | :--- | :--- |
| `0` | `Black Spot` | `黑斑病` | 335 | `black spot`、`black sport`（兼容原数据集测试目录常见拼写错误） | 绿叶表面出现近圆形深褐/黑褐色病斑，常伴随黄色晕圈；局部多尺度暗斑纹理与黄绿过渡对比突出。 |
| `1` | `Downy Mildew` | `霜霉病` | 316 | `downy mildew` | 叶片呈紫红/暗红色不规则角斑与局部灰白霜霉斑片；色彩红紫偏移显著，病灶边缘弥散，且样本量最少（弱势类）。 |
| `2` | `Dry Leaf` | `干叶` | 712 | `dry leaf` | 叶片大面积失水枯黄/焦褐、卷曲皱缩；全局色相偏移绿色区、超绿指数低、高频干皱纹理丰富（样本量最大类）。 |
| `3` | `Healthy Leaf` | `健康叶` | 668 | `healthy leaf` | 叶片整体呈均匀翠绿色，表面光滑完整、无明显斑点或破损；绿度集中、局部纹理均一性高。 |
| `4` | `Insect Hole` | `虫孔` | 427 | `insect hole` | 叶片内部或叶缘存在虫蛀穿孔与不规则缺刻，背景透过孔洞形成锐利明暗/色彩突变；高梯度内部与边缘轮廓密度高。 |
| **合计** | **5 类** | **全部类别** | **2,458** | **未命中任何别名立即报错退出** | 存在约 `2.25 : 1` 的类不均衡（`干叶 712` vs `霜霉病 316`），需在度量微调与 C11 分类投票中联合处理。 |

### 3.2 样本清点、互斥排除与防同源泄露规范

为保证账目绝对可核对且零数据泄露，数据治理模块按以下**严格互斥优先级**审核每张原图（每张被排除图像仅归入首个命中的原因，**仅扣除一次**）：

1. **互斥排除优先级**：
   - `P1_UNMAPPED_LABEL`：目录/标签名经小写与空白归一化后无法命中表 3.1 任一标准名或兼容别名（单独列入标签不明表，不计入 5 类实收）。
   - `P2_CORRUPT_IMAGE`：文件损坏、零字节、Pillow `verify() + load()` 失败、无法转为 RGB、或宽/高 `< 16 px`。
   - `P3_SHA256_LABEL_CONFLICT`：内容 SHA-256 完全相同但标注类别冲突的副本；全部冲突副本一并排除，杜绝脏标签。
   - `P4_SHA256_EXACT_DUP`：同类别下 SHA-256 完全相同的重复图像；按规范相对键字典序保留首张，其余各排除一次。
2. **跨集合同源检查（Homology Guard）**：
   - 对全部有效原图计算 64-bit 感知哈希（`dHash`/`pHash`）；感知哈希汉明距离 $\le 4$ 的图像通过并查集聚合为同一**同源簇（Homology Group）**。
   - 若同一同源簇内出现跨类别标注冲突，审计记录并剔除冲突样本；同类别同源簇在分层划分时作为**不可拆分的原子单元**整体归入同一集合，彻底阻断 `TRAIN`、`VAL`、`TEST` 间的近重复同源泄露。
3. **账目强守恒断言与规范化编号**：
   - 划分完成后自动校验每一类别 $c \in \{0, 1, 2, 3, 4\}$ 严格满足：
     $$\text{Received}_c - \text{Excluded}_c = \text{TrainOrig}_c + \text{Val}_c + \text{Test}_c$$
   - 内部计算使用连续正整数 `uint32_t sample_id`（杜绝字符串数字序错乱）；对外展示编号采用定长补零格式（原图 `R00000`–`R02457`，增强图 `A00000_1`–`A00000_4`），确保展示字典序与内部数字序严格一致。

### 3.3 分层划分与默认开启的「仅训练集增强」策略

- **分层划分**：默认在固定种子 `seed = 42` 下按 **`7 : 1 : 2`**（训练原图 : 验证原图 : 测试原图）执行同源簇感知分层划分；同时支持通过 `--external-split` 导入全班统一外部划分清单并执行同源与账目校验。
- **仅训练集增强（默认开启，严禁增强 `VAL` 与 `TEST`）**：
  在**完成 7:1:2 划分之后、严格仅对 `TRAIN` 有效原图**启用双层级**病理保真增强（Pathology-Preserving Augmentation）**：
  1. **深度编码器训练期在线随机增强（Online Training Augmentation）**：
     - 水平翻转（$p = 0.5$）、垂直翻转（$p = 0.5$）；
     - 轻度随机仿射旋转（$\pm 25^\circ$，边界反射填充 `reflect` 避免引入黑色假斑块）；
     - 轻度尺度平移（`scale ∈ [0.90, 1.05]`，保留叶缘虫孔与叶尖干边）；
     - **受控光照微扰**：仅微调亮度（$\pm 12\%$）与对比度（$\pm 12\%$），**禁用大幅色相偏移（Hue Jitter $\le 0.02$）**，防止将健康叶绿调偏移成干叶黄或将黑斑误偏为霜霉紫红。
  2. **离线索引特征库确定性 `5×` 扩充（Deterministic `5×` Offline Train Bank Expansion）**：
     - 每张 `TRAIN` 有效原图（`ROSE_SPLIT_TRAIN_ORIG = 0`）确定性生成 4 张增强副本（`ROSE_SPLIT_TRAIN_AUG = 3`，记录 `parent_orig_id` 与固定种子 `42`）：
       - `aug_1`：水平翻转；
       - `aug_2`：垂直翻转；
       - `aug_3`：$+15^\circ$ 反射填充旋转 + 亮度 $+10\%$；
       - `aug_4`：$-15^\circ$ 反射填充旋转 + 对比度 $+10\%$。
     - 扩充后训练集总索引规模为 $N_{\text{train\_total}} = 5 \times N_{\text{train\_orig}}$（约 `8,600` 张量级），`VAL` 与 `TEST` 增强数严格为 `0`。报告第 2.1 节仅统计有效原图，第 2.2 节明示增强参数与扩充后训练集总数，绝不混淆口径。

---

## 4. 深度主导的双轨视觉特征工程与数据集微调规范

本项目大幅强化深度视觉特征占比，构建**“主线：数据集监督度量微调深度编码器（256 维）” + “消融参考：冻结预训练骨干（768 维）” + “实验一对标：纯像素传统花叶特征（64 维）”**三层可验证体系。

### 4.1 面向花叶图像的统一解码与整叶保边预处理

离线建库与在线单图预测必须调用**同一无路径预处理函数**：
1. **解码与剥离元数据**：读取图像字节流 → EXIF 方向校正（`exif_transpose`）→ 强制转 3 通道 `RGB`（剥离 Alpha/调色板）。解码完成即丢弃路径与文件名，后续所有视觉模块仅接受内存 RGB 像素数组。
2. **整叶保边缩放（`224 × 224`）**：采用双线性插值将完整叶片直接缩放至 `224 × 224`，**禁用中心裁剪（CenterCrop）**，确保叶缘虫孔缺刻、叶尖干边与边缘黑斑完整保留。

### 4.2 轨道 A（核心主线）：基于 `ConvNeXt-Tiny` 的数据集监督度量表征网络（256 维）

#### 骨干选型依据
选用 **`ConvNeXt-Tiny`**（`torchvision.models.convnext_tiny`，官方 `IMAGENET1K_V1` 权重，约 `28.6M` 参数）：
- 相比传统 ResNet-18，`ConvNeXt-Tiny` 采用 `7×7` 大感受野深度可分离卷积、倒残差瓶颈、LayerNorm 与 GELU，兼具 CNN 对细粒度病斑局部纹理的归纳偏置与 Vision Transformer 级的全局叶片形态建模能力，且参数紧凑。
- 其全局平均池化后特征维度为 `768` 维，接入轻量化度量投影颈后输出紧凑的 **`256` 维单位超球面嵌入**，在大幅提升五分类可分性的同时显著缓解高维维度灾难，使 C11 `MetricBallTree` 的精确三角不等式剪枝效率倍增。

#### 网络结构、两阶段监督度量微调与硬件自适应执行协议

| 模块 / 配置项 | 确定规格 |
| :--- | :--- |
| **骨干主干** | `ConvNeXt-Tiny`（`IMAGENET1K_V1` 预训练初始化），提取 `avgpool → LayerNorm → Flatten` 的 `768` 维骨干表征。 |
| **度量投影颈（Projection Neck）** | `Linear(768 → 512) → LayerNorm → GELU → Dropout(0.2) → Linear(512 → 256) → L2Normalize`（推理时 `Dropout` 关闭，输出严格位于单位超球面 $S^{255}$ 的 **256 维** `float32` 向量）。 |
| **联合度量训练目标（仅训练期存在）** | ① **类均衡加权 ArcFace（Additive Angular Margin Loss）**：在临时角度代理权重 $W \in \mathbb{R}^{5 \times 256}$ 上施加缩放因子 $s = 30.0$、角度间隔 $m = 0.30\text{ rad}$ 与逆类频平滑权重 $\alpha_c \propto N_{\text{train}, c}^{-0.5}$，迫使同类花叶嵌入紧密收敛于类中心锥内、异类间拉开显著角度间隔；② **监督对比损失（Supervised Contrastive Loss, `SupCon`，温度 $\tau_s = 0.10$）**：同批次内拉近同病害不同叶片（含增强视图）的余弦相似度、推远异病害样本，强化对易混淆类（黑斑病 vs 霜霉病）的细粒度边界区分；③ **总损失**：$\mathcal{L} = \mathcal{L}_{\text{ArcFace}} + 0.3 \cdot \mathcal{L}_{\text{SupCon}}$。 |
| **两阶段渐进微调（GPU 主模式）** | ① **Stage A（投影颈预热，5 Epoch）**：冻结 `ConvNeXt-Tiny` 主干，仅训练投影颈与临时 ArcFace 代理头（`AdamW`, `lr = 1e-3`, `weight_decay = 1e-4`）；② **Stage B（高层渐进解冻微调，25 Epoch + Early Stopping）**：解冻 `Stage-3`、`Stage-4` 与顶层 `LayerNorm`，采用分层学习率（主干 `lr = 1e-4`，投影颈 `lr = 5e-4`）+ 余弦退火（`CosineAnnealingLR`）+ 梯度裁剪（`max_norm = 2.0`）。 |
| **无独显硬件自适应兜底（CPU 模式）** | 若运行环境无可用 CUDA GPU（须以真实张量乘法冒烟验证内核可执行，不能仅查 `is_available()`），`train-encoder --train-mode neck-only` 支持先提取 `5×` 增强训练集的冻结 `768` 维骨干缓存，再在纯 CPU 上高效训练 `Projection Neck (768 → 256)` 的 `ArcFace + SupCon` 度量投影（数分钟内收敛，仍获显著数据集训练增益且零卡死风险）。 |
| **验证集早停与模型选择** | 每个 Epoch 结束后**不使用临时 ArcFace 代理头打分**，而是在无增强的 `VAL` 上直接计算基于 `TRAIN` 嵌入的余弦最近邻验证准确率与类间/类内间隔比，保留 `VAL` 检索准确率最高的权重；连续 `6` 个 Epoch 无提升触发早停。 |
| **永久去头导出（硬性合规门禁）** | 训练结束后**永久剥离并删除临时 ArcFace 代理头权重**，仅持久化 `ConvNeXt-Tiny 主干 + Metric Projection Neck` 与元数据（版本、预处理参数、SHA-256）为部署特征编码器权重包；部署模型中**物理不存在任何 5 类或 1000 类分类层**。 |
| **消融参考轨道（`deep-frozen`）** | 保留未经花叶数据集微调的原始冻结 `ConvNeXt-Tiny`（移去 `classifier` 线性层，输出 `768` 维 `avgpool` 特征）作为消融对照，用于量化证明“数据集微调 + 仅训练集增强”带来的识别率跃升。 |

#### 离线特征库质量审计与断网演示就绪
- 写入前强制通过 5 项质量审计：① 行数与划分清单严格一致；② `sample_id` 零重复；③ 维度恒等于标称值（`256` / `768` / `64`）；④ 零 `NaN` / `±Inf`；⑤ 零退化零向量（每行 $L_2$ 范数 $> 10^{-8}$），且微调深度嵌入范数在 $[0.999, 1.001]$ 内。
- **轻量化离线演示包规范**：禁止将原始 GB 级图像纳入版本库；仅持久化紧凑特征库、标准化参数、去头编码器权重（本地缓存支持完全断网推理）与每类抽样 5 张共 25 张代表性测试样例图供现场演示与回归集成测试。

### 4.3 轨道 B（实验一对标）：传统花叶视觉特征（64 维）

基于同一 `224 × 224` RGB 整叶图像（覆盖完全相同的 `TRAIN 5×` / `VAL` / `TEST` 样本集合），设计纯像素计算的 **64 维确定性传统花叶病理特征**：

| 特征组 | 维度 | 具体分量定义 | 面向花叶病虫害的物理意义 |
| :--- | :---: | :--- | :--- |
| **1. HSV 颜色直方图** | **24** | `H`（$[0^\circ, 360^\circ)$）12-bin + `S`（$[0, 1]$）6-bin + `V`（$[0, 1]$）6-bin 归一化直方图 | 区分翠绿健康叶、黄褐干叶、紫红霜霉与低亮度黑斑/虫孔。 |
| **2. CIE-Lab 颜色矩与病理指数** | **14** | 标准 D65 CIE-Lab（$L^*\in[0,100],\; a^*,b^*\in[-128,127]$）三通道均值、标准差、偏度（9 维）；超绿指数 `ExG = (2G - R - B)/255` 均值与标准差（2 维）；暗斑像素占比 `V < 0.25`（1 维）；黄褐病变占比 `H ∈ [15°, 65°] ∧ S > 0.20`（1 维）；紫红偏移占比 `a* > 7.0`（1 维） | 精准刻画绿叶退化、黑斑暗区、黄晕干枯与霜霉紫红变色。 |
| **3. 多尺度旋转不变 GLCM 纹理** | **10** | 灰度量化至 32 级，步长 $d=1$ 与 $d=3$ 各在 $0^\circ, 45^\circ, 90^\circ, 135^\circ$ 四个方向平均，各提取 `contrast`、`dissimilarity`、`homogeneity`、`energy`、`correlation` | 刻画健康叶光滑表面、黑斑点状高对比、霜霉弥散斑片与干叶皱缩纹理。 |
| **4. 旋转不变 Uniform LBP** | **10** | 灰度图邻域 $(P=8, R=1)$ 的旋转不变等价模式（`0`–`8` 均匀模式 + 第 `9` 非均匀杂项）归一化 10-bin 直方图 | 刻画叶脉微纹理、霉斑颗粒度与虫孔边缘局部结构。 |
| **5. 边缘与虫孔梯度形态** | **6** | 归一化灰度图（$[0,1]$）上 Sobel 梯度幅值均值、标准差、90% 分位数（3 维）；强边缘占比（幅值 $> \mu_g + \sigma_g$，1 维）；3×3 Laplacian 响应方差（1 维）；高反差局部突变占比（$|\text{Laplacian}| > 0.15$，1 维） | 强化对虫孔锐利穿孔轮廓与干叶卷曲折痕的判别能力。 |
| **总计** | **64** | 固定顺序拼接为 `float32[64]` | 与深度轨道共享同一 C11 监督标准化与 `FW-KkNN` 分类引擎。 |

### 4.4 C11 侧监督特征加权标准化与单图/批量一致性

全部特征轨道进入分类前，均在 **C11 引擎内**执行严格仅基于 `TRAIN` 集合拟合的三步确定性变换（持久化为 `SCALER_BIN`）：

1. **训练集 Z-Score 标准化与零方差保护**：严格仅在 `TRAIN`（`TRAIN_ORIG + TRAIN_AUG`）上双精度计算每维均值 $\mu_j$ 与标准差 $\sigma_j$；若 $\sigma_j < 10^{-8}$，令缩放分母 $\tilde{\sigma}_j = 1.0$ 且输出 $z_j = 0.0$，防止除零产生 `NaN`/`Inf`。
2. **训练集监督多类 Fisher 判别特征加权（C11 训练学习强化）**：
   $$F_j = \frac{\sum_{c=0}^{4} N_c (\mu_{c,j} - \bar{\mu}_j)^2}{\sum_{c=0}^{4} \sum_{i \in \mathcal{C}_c} (z_{i,j} - \mu_{c,j})^2 + 10^{-6}}, \qquad w_j = \sqrt{\frac{F_j + \gamma}{\frac{1}{D}\sum_{m=1}^{D}(F_m + \gamma)}}$$
   平滑常数固定 $\gamma = 0.25$，加权后 $z'_j = w_j \cdot z_j$。
3. **单位超球面 $L_2$ 归一化**：
   $$\hat{z} = \frac{z'}{\max(\|z'\|_2,\; 10^{-12})}$$
   由于 $w_j > 0$ 为固定正对角缩放，变换后的空间仍是**严格满足三角不等式的欧氏度量空间**（$\|\hat{u}-\hat{v}\|_2 = \sqrt{2 - 2\langle \hat{u}, \hat{v} \rangle}$），对 `MetricBallTree` 精确剪枝零额外开销。
4. **单图与批量一致性**：在线单图预测与离线批量评测加载同一 `SCALER_BIN` 并调用同一 C11 函数 `rose_scaler_transform_one`，验收断言在线提特征与离线库对应行的最大绝对误差 $< 10^{-5}$ 且预测 100% 一致。

---

## 5. C11 核心数据结构设计规范

全部数据结构严格采用 **ISO C11**（`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`）纯标准库自主实现，**禁用变长数组（VLA）、禁用 POSIX 专属头泄露、禁用第三方 C 数据结构库**。

本系统形成覆盖“**树 + 堆 + 哈希 + 图**”四大经典非线性/索引结构的完整 C11 体系：**主结构一 `MetricBallTree`（S1）+ 主结构二 `TopKMaxHeap`（S2）+ 结构三 `SampleHashIndex`（特征库索引）+ 结构四 `ConfusionGraph`（误分拓扑图分析）**，并引入统一细粒度操作计数器 `OpsCounter` 贯穿全引擎。

### 5.1 基础模块与统一遥测结构（对应第 2.2 与 6.2 节，不计入第 3 章）

- **零 `malloc` 静态标签映射模块（`label_map`）**：纯常量数组提供 `label_en(id)`、`label_cn(id)`（越界返回 `"UNKNOWN"`/`"未知"`）与大小写无关别名解析 `label_from_en(str)`（兼容 `"black sport"` → `0`，未识别返回 `-1`）。
- **零 `malloc` 混淆矩阵模块（`confusion_matrix`）**：纯二维数组 `cm[5][5]` 实现清零、越界保护累加、对角线准确率核算、CSV 导出及**易混类对筛选打印函数**（输入 `(true_id, pred_id)` 打印全部对应误分样本编号，便于现场改参演示）。
- **动态顺序表（`SampleSeqList`）与双定长计数数组**：连续保存样本逻辑记录（物理无路径字段），初始容量 `64`，倍增扩容；分别以 `class_counts_orig[5]` 与 `class_counts_aug[5]` 记录原图与增强数，并提供顺序线性查找 `sl_find_linear` 作为哈希辅实验基准。
- **统一操作计数器（`OpsCounter`）**：

```c
#define ROSE_NUM_CLASSES 5u
#define ROSE_DIST_EPS    1e-12

typedef enum {
    ROSE_SPLIT_TRAIN_ORIG = 0,
    ROSE_SPLIT_VAL        = 1,
    ROSE_SPLIT_TEST       = 2,
    ROSE_SPLIT_TRAIN_AUG  = 3,
    ROSE_SPLIT_ONLINE     = 255
} RoseSplit;

typedef struct {
    uint64_t dist_calcs;            /* D 维欧氏距离计算次数 */
    uint64_t comparisons;           /* 关键比较次数（树/堆/排序/哈希链） */
    uint64_t swaps_or_moves;        /* 元素交换或搬移次数 */
    uint64_t nodes_visited;         /* 球树访问结点数 */
    uint64_t nodes_pruned;          /* 球树整棵剪枝子树数 */
    uint64_t points_pruned_annular; /* 叶内 O(1) 反三角剪枝点数 */
    size_t   extra_bytes;           /* 结构自身额外分配字节数（不含共享特征库） */
} OpsCounter;

typedef struct {
    uint32_t sample_id;             /* 全局唯一正整数样本编号 */
    uint32_t feat_row;              /* 在连续特征矩阵中的行下标 */
    uint16_t feat_dim;              /* 特征维度（256 / 768 / 64） */
    uint8_t  split_id;              /* RoseSplit 枚举值 */
    int8_t   true_label;            /* 0..4；在线盲测时为 -1 */
} SampleRecord;

typedef struct {
    SampleRecord *data;
    uint32_t      size;
    uint32_t      capacity;
    uint32_t      class_counts_orig[ROSE_NUM_CLASSES];
    uint32_t      class_counts_aug[ROSE_NUM_CLASSES];
} SampleSeqList;
```

---

### 5.2 核心数据结构一（第 3.1 节 / 图 S1）：环形边界度量球树（`MetricBallTree`）

#### 选型理由与替代方案
- **与深层度量聚团的深度协同**：经 `ArcFace + SupCon` 微调后的 256 维玫瑰花叶嵌入在单位超球面上呈现极高类内紧致度（小 $r_{\max}$）与宽类间角间隔，且开启 `5×` 训练集增强后检索库扩大至约 `8,600` 条样本。度量球树沿全维最远对划分语义聚团，并结合外包半径 $r_{\max}$、内空心半径 $r_{\min}$ 与叶内点级 $O(1)$ 反三角不等式直接削减最耗时的 $O(N \cdot D)$ 距离计算瓶颈，同时通过按叶连续重排缓存提升 CPU 缓存局部性。
- **替代方案对比**：
  - *KD-Tree*：每层仅按单坐标轴切分，在 $D = 256 \gg \log_2 N$ 下几乎所有超平面均被查询球相交，退化为全扫描。
  - *HNSW / IVF-PQ / LSH*：属近似检索（ANN），无法满足实验二与现场抽查要求的 **100% 数学精确等价性**。
  - *仅对比 Full Sort vs MaxHeap*：两者均需完整计算 $N$ 次 $D$ 维距离，高维下距离计算占壁钟耗时绝对大头；引入 `MetricBallTree` 才能在保持 100% 等价前提下实质削减 `dist_calcs`。

#### 存储表示与三大结构不变量

```c
typedef struct {
    uint32_t node_id;       /* 结点池唯一数组下标 */
    int32_t  left_child;    /* 左子结点下标，叶结点为 -1 */
    int32_t  right_child;   /* 右子结点下标，叶结点为 -1 */
    uint32_t start_idx;     /* 在 perm / reordered_feats 中的起始偏移 */
    uint32_t count;         /* 本子树包含的样本总数 */
    uint32_t center_offset; /* 在 centers_pool 中的起始偏移（= node_id * dim） */
    double   radius_max;    /* 外包球半径：max_{p in node} d(p, center) */
    double   radius_min;    /* 内空心半径：min_{p in node} d(p, center) */
    uint16_t depth;         /* 根结点深度为 0 */
    uint8_t  is_leaf;       /* 1=叶结点，0=内部结点 */
} BallNode;

typedef struct {
    BallNode *nodes;           /* 连续结点池 */
    uint32_t  node_count;
    uint32_t  node_capacity;
    double   *centers_pool;    /* 连续质心池：node_capacity * dim */
    uint32_t *perm;            /* 样本行号重排映射：length = n_samples */
    uint32_t *sample_ids;      /* 重排后的 sample_id：length = n_samples */
    uint8_t  *labels;          /* 重排后的类别标签：length = n_samples */
    float    *reordered_feats; /* 按叶分区连续重排的标准化特征：n_samples * dim */
    double   *point_radii;     /* 叶内每个样本到所属叶质心的精确距离 r_p */
    uint32_t  n_samples;
    uint32_t  sample_capacity;
    uint16_t  dim;
    uint32_t  leaf_size;       /* 叶容量上限，默认 16（支持参数配置） */
} MetricBallTree;
```

**三大结构不变量**：
1. **分区完备与互斥不变量**：任意内部结点 $u$ 的左右子结点均非空且连续覆盖父区间：`left.start_idx == u.start_idx`、`right.start_idx == left.start_idx + left.count`、`left.count + right.count == u.count`。
2. **双边环形度量包围不变量**：对子树 $u$ 内任意样本 $p$，恒有：
   $$u.\text{radius\_min} - 10^{-12} \le d(p, c_u) \le u.\text{radius\_max} + 10^{-12}$$
3. **叶容量与退化终止不变量**：每个叶结点满足 $1 \le \text{count} \le \text{leaf\_size}$；仅当叶内所有样本重合（$r_{\max} \le 10^{-12}$）时停止分裂。

#### 核心自编操作与复杂度

| 自编函数名 | 核心逻辑与精确性保障 | 复杂度（$N$ 样本，$D$ 维度，$K$ 近邻，$L$ 叶上限，$H$ 树高，$M \le 2\lceil N/L \rceil$） |
| :--- | :--- | :--- |
| `bt_build` | 递归**两点最远对划分**：求质心 $c_u$ 与 $(r_{\min}, r_{\max})$；若 `count <= leaf_size` 或 $r_{\max} \le 10^{-12}$ 建叶并存 `point_radii`；否则取距 $c_u$ 最远点 $p_1$、距 $p_1$ 最远点 $p_2$（等距按较小 `sample_id` 破平），按 $d(x, p_1) \le d(x, p_2)$ 双指针就地分区并递归建树，最后生成按叶连续排列的 `reordered_feats`。 | 平衡建树 $O(N \cdot D \cdot \log(N/L))$；最坏 $O(N^2 \cdot D)$ |
| `bt_insert` | 沿根到叶下行（进入质心更近子球），**保持祖先质心不变**并仅更新 `radius_max`/`radius_min` 与 `count += 1`，以 $O(H \cdot D)$ 维护全部祖先包围不变量；叶尾插入并后移连续数组切片（同步维护所有 `start_idx >= pos` 偏移 `+1`）；超容且展布 $> 10^{-12}$ 时触发 `bt_split_leaf` 满叶分裂并重算新叶质心、半径与 `point_radii`（支撑**图 S1** 状态对照）。 | 沿路径维护 $O(H \cdot D)$，切片平移最坏 $O(N)$ |
| `bt_knn_search` | ① 双边下界 $\text{lb}(q, u) = \max\big(0,\; d(q, c_u) - u.r_{\max},\; u.r_{\min} - d(q, c_u)\big)$；② 堆满且 $\text{lb}(q, u) > \tau + 10^{-12}$ 整棵剪枝；③ 近子优先递归尽早压低 $\tau$，回溯后以最新 $\tau$ 复判另一子球；④ 叶内逐点先判 $|d(q, c_u) - r_p| > \tau + 10^{-12}$ 实现 $O(1)$ 反三角剪枝，其余调用 `rose_l2_distance` 与 `heap_offer` 并完整计入 `OpsCounter`。 | 聚团剪枝态 $O(D \cdot \log(N/L) + L \cdot D + K \log K)$；无剪枝最坏 $O((M+N)\cdot D + N \log K)$；额外空间 $O(M \cdot D + N \cdot D + H)$ |
| `bt_verify_invariants` / `bt_dump_state_json` | 递归全树核验三大不变量；导出结点拓扑、`[start_idx, count)`、`radius_min/max` 与成员 `sample_id` 供绘制**图 S1**。 | 遍历 $O(M + N)$ |

---

### 5.3 核心数据结构二（第 3.2 节 / 图 S2）：定容大根堆（`TopKMaxHeap`）

#### 选型理由、协作机制与不变量
- **与结构一闭环协同**：仅以 $O(K)$ 空间与 $O(1)$ 迭代栈维护当前前 $K$ 小近邻，持续向 `MetricBallTree` 输出单调不增的紧致剪枝阈值 $\tau = \text{items}[0].\text{dist}$，构成“球树近子优先 → 堆收紧 $\tau$ → 剪枝其余病害聚团”的闭环加速。
- **严格全序比较 `heap_item_worse(a, b, ops)`**（同步递增 `ops->comparisons`）：
  1. 若 $|a.\text{dist} - b.\text{dist}| > 10^{-12}$，比较 $a.\text{dist} > b.\text{dist}$；
  2. 否则（等距），比较 $a.\text{sample\_id} > b.\text{sample\_id}$（**等距时严格保留 `sample_id` 较小者**）。
- **核心操作与复杂度**：`heap_init`/`heap_reset`/`heap_free`（拒绝 `K == 0`）、迭代版 `heap_sift_up` 与 `heap_sift_down`（栈空间 $O(1)$）、`heap_offer`（最坏 $O(\log K)$，未替换 $O(1)$）、`heap_top_dist`、`heap_extract_sorted`（副本弹顶逆序输出严格按 `(dist asc, sample_id asc)` 排列序列，$O(K \log K)$）、`heap_verify_invariant` 与 `heap_dump_state_json`（支撑**图 S2** 满堆替换下沉与等距边界对照）。额外空间精确为 $K \times \text{sizeof}(\text{HeapItem})$ 字节。

```c
typedef struct {
    uint32_t sample_id; /* 样本唯一编号（等距破平键） */
    uint32_t row_idx;   /* 特征矩阵行号 */
    uint8_t  label;     /* 训练样本类别 0..4 */
    double   dist;      /* 真实欧氏距离 sqrt(sum (x-y)^2) */
} HeapItem;

typedef struct {
    HeapItem *items;    /* 0-indexed 完全二叉树数组 */
    uint32_t  size;     /* 0 <= size <= capacity */
    uint32_t  capacity; /* 定容上限 K */
} TopKMaxHeap;
```

---

### 5.4 核心数据结构三（特征库索引结构）：拉链法哈希表（`SampleHashIndex`）

面向含 `5×` 增强的约 `9,300+` 行特征库，提供 $O(1)$ 平均时间的 `sample_id → row_idx` 定位、重复编号冲突检测与第 4.4 节“图像编号 → 向量行号”追踪，并支持**注入自定义哈希函数指针**以在单测与冲突状态图中稳定构造双键/三键同桶冲突：

```c
typedef size_t (*RoseHashFn)(uint32_t key, size_t bucket_count);

typedef struct HashNode {
    uint32_t         sample_id;
    uint32_t         row_idx;
    struct HashNode *next;
} HashNode;

typedef struct {
    HashNode  **buckets;
    size_t      bucket_count;    /* 默认取 >= 2*n 的素数或 2 的幂（如 19997 / 16384） */
    size_t      size;
    uint64_t    collision_count; /* 插入时目标桶已非空的冲突次数 */
    uint32_t    max_chain_len;
    RoseHashFn  hash_fn;         /* NULL 时使用默认 SplitMix32 散列 */
} SampleHashIndex;
```

- **核心操作**：`hash_init(ht, bucket_count, hash_fn)`、`hash_put`（重复键返回 `ROSE_ERR_DUPLICATE_KEY`；负载因子 $\alpha > 0.75$ 时触发 2 倍扩容 `hash_rehash`）、`hash_get`（计入链遍历比较数 `ops->comparisons`，缺省键返回 `ROSE_ERR_NOT_FOUND`）、`hash_delete`（完整支持链头/链中/链尾/不存在键删除）、`hash_load_factor`、`hash_dump_buckets_json`。
- **复杂度**：平均查找/插入 $O(1)$，最坏 $O(N)$，额外空间 `bucket_count * sizeof(HashNode*) + size * sizeof(HashNode)`。

---

### 5.5 核心数据结构四（误分拓扑分析结构）：邻接表有向带权混淆图（`ConfusionGraph`）

直接服务第 6.3 节误分原因分析与第 3 章图结构展示：以五类病害为顶点（$V = 5$），对任意 $u \ne v$ 且混淆矩阵 `cm[u][v] > 0` 建立有向边 $u \to v$（边权 $w = \text{cm}[u][v]$，表示将真实类 $u$ 误判为 $v$ 的张数），以邻接表存储并维护出/入度与出/入权和：

```c
typedef struct GraphEdge {
    int               to;
    int               weight;
    struct GraphEdge *next;
} GraphEdge;

typedef struct {
    GraphEdge *adj[ROSE_NUM_CLASSES];
    int        vertex_correct[ROSE_NUM_CLASSES];
    int        out_degree[ROSE_NUM_CLASSES];
    int        in_degree[ROSE_NUM_CLASSES];
    int        out_weight[ROSE_NUM_CLASSES];
    int        in_weight[ROSE_NUM_CLASSES];
    int        num_edges;            /* E <= 20 */
    int        total_misclassified;  /* 所有非对角边权之和 */
} ConfusionGraph;
```

- **核心自编操作**：
  1. `cg_build_from_cm` / `cg_free` / `cg_dump_json`：从 `cm[5][5]` 建邻接表并导出结构化拓扑；
  2. `cg_verify_conservation`：校验边权守恒 `total_misclassified == total_samples - sum(diag)`；
  3. `cg_bfs_reachability`：定长队列 BFS 严格区分直接误判（`hop = 1`）、间接混淆链（`hop >= 2`，配合 `parent` 回溯路径）与不可达（`hop = -1`）；
  4. `cg_dfs_all_simple_paths`：使用 `visited[5]` + `path[5]` 回溯枚举无环简单混淆链（防环死循环）；
  5. `cg_top_edges` 与 `cg_mutual_pairs`：输出最重 Top-M 误判边及双向互混病害对（同时存在 $u \to v$ 与 $v \to u$，如黑斑病与霜霉病互混）。
- **复杂度**：建图 $O(V^2)$，BFS $O(V + E)$，额外空间 $O(V + E)$（$V = 5$ 为小常数级）。

---

### 5.6 数据结构单元测试规范（对应第 3.3 节）

| 目标结构 | 正常场景测试 | 边界与对抗冲突场景测试 |
| :--- | :--- | :--- |
| **`MetricBallTree`** | 建树后 `bt_verify_invariants` 全绿；二维与 256 维聚团集 Top-$K$ 与线性扫描 100% 一致；`bt_insert` 触发满叶分裂后不变量全成立。 | ① 空训练集建树报错；② 全重合零展布样本（$r_{\max}=0$）不死循环；③ 查询点与训练样本重合（$d=0$）；④ $K > N$ 安全截断；⑤ 球面临界点（$|d - \tau| < 10^{-11}$）不被误剪。 |
| **`TopKMaxHeap`** | 运行任务书经典 5 点 A–E 样例（$K=3$ 与 $K=1$）及现场抽查变体（`--e-dist 1.5`），核验每步堆内编号、堆序不变量与规范化导出。 | ① 等距且 `sample_id` 更小 → 替换下沉；等距且 `sample_id` 更大 → 拒绝保留；② $K=1$；③ `K=0` 返回错误码；④ 元素数 $< K$ 正确导出。 |
| **`SampleHashIndex`** | 全库 `sample_id -> row_idx` 批量插入与全量命中；跨 $\alpha > 0.75$ 触发 `hash_rehash` 后全量命中。 | ① 注入常值/小桶哈希函数稳定构造双键与三键同桶冲突链并逐一查回；② 分别删除链头、链中、链尾与不存在键后剩余节点仍可查回；③ 重复键返回 `ROSE_ERR_DUPLICATE_KEY`；④ 空表与不存在键返回 `ROSE_ERR_NOT_FOUND`。 |
| **`ConfusionGraph`** | 由非空 5×5 矩阵建图，验证出入度、边权守恒与 Top-M 误判边排序。 | ① 构造 `0→2(3), 2→4(1)` 验 `hop[2]=1, hop[4]=2, hop[1]=hop[3]=-1`；② 构造双向环 `0→2, 2→0` 验 DFS 不死循环且准确检出互混对；③ 全对角零误分矩阵验 `num_edges == 0` 安全不崩溃。 |

---

## 6. 训练集强化自主分类算法（FW-KkNN）、等价检索与追踪规范

### 6.1 统一距离核与多模式等价检索

- **唯一底层距离核 `rose_l2_distance(const float *a, const float *b, uint16_t dim, OpsCounter *ops)`**：
  使用 `double` 累加平方差并返回真实欧氏距离 $\sqrt{\sum_{j=0}^{D-1}(a_j - b_j)^2}$，同时递增 `ops->dist_calcs`。
  - **严格单变量控制红线**：所有等价检索后端**必须调用完全相同的 `rose_l2_distance` 函数**，严禁仅对比较组启用提前终止或独占指令优化。
- **支持的等价检索模式**：
  - `RETRIEVAL_LINEAR_HEAP`（**实验二主基准**）：顺序扫描全部训练样本，调用 `rose_l2_distance` 与 `heap_offer`。
  - `RETRIEVAL_BALLTREE_HEAP`（**实验二主比较与系统默认模式**）：调用 `bt_knn_search` 与 `TopKMaxHeap` 执行双边环形与叶内 $O(1)$ 反三角精确剪枝检索。
  - `RETRIEVAL_LINEAR_FULLSORT`（**实验二辅对照参考**）：顺序计算全部距离后调用手写归并排序（复用同一 `heap_item_worse` 与 `OpsCounter`，额外空间 $2N \cdot \text{sizeof}(\text{HeapItem}) + O(\log N)$ 递归栈）取前 $K$，与上述两者 100% 数学等价。

### 6.2 自主分类判决规则：类均衡平方反距离核投票（`FW-KkNN`）

经 C11 监督 Fisher 特征加权与单位球面归一化（第 4.4 节）并取得规范化有序前 $k_{\text{eff}} = \min(K, N_{\text{train}})$ 近邻 $\{(id_r, y_r, d_r)\}_{r=1}^{k_{\text{eff}}}$ 后，执行自主五分类判决：

1. **训练集类先验均衡因子**：在 `TRAIN` 上依据每类样本数 $N_{\text{train}, c}$ 计算平滑逆类频权重：
   $$\pi_c = \left(\frac{N_{\text{train}}}{5 \cdot N_{\text{train}, c}}\right)^{\beta}, \qquad c \in \{0, 1, 2, 3, 4\}$$
2. **平方反距离核加权与真实欧氏距离和累计**（均使用定长 5 元数组）：
   $$\text{score}[c] = \sum_{r:\, y_r = c} \frac{\pi_c}{d_r^2 + 10^{-6}}, \qquad \text{votes}[c] = \sum_{r:\, y_r = c} 1, \qquad \text{dist\_sum}[c] = \sum_{r:\, y_r = c} d_r$$
   - **关键数学约束**：`dist_sum[c]` **必须累加开方后的真实欧氏距离 $d_r = \sqrt{\sum (x_j-y_j)^2}$**，**严禁用平方和 $\sum d_r^2$ 替代**（因 $\sqrt{a}+\sqrt{b}$ 关于 $a+b$ 非单调，用平方和替代会改变同票破平结果）。
3. **三级确定性破平全序规则**：
   在全部至少获得 1 票的类别中：
   - **第一优先级**：加权核得分 `score[c]` 严格最大者胜出（容差 $10^{-12}$）；
   - **第二优先级（得分平局）**：同类真实欧氏距离和 `dist_sum[c]` 严格更小者胜出（容差 $10^{-12}$）；
   - **第三优先级（仍相等）**：类别编号 `c`（`0`–`4`）更小者胜出。
   *(注：在合成 A–E 规范化堆核验模式 `test-ae` 中，同步支持等权投票模式以严格对照任务书手算基准：标准 `e-dist=2.0` 输出 `1 霜霉病`，抽查变体 `e-dist=1.5` 触发三类各 1 票 → 距离和 `1.0` vs `1.0` 平局 → 取小编号输出 `1 霜霉病`)*。

### 6.3 验证集联合选参协议（对应第 4.2 节）

- 候选超参数网格：$K \in \{1, 3, 5, 7, 9, 11, 15\}$ × 类均衡指数 $\beta \in \{0.0, 0.5\}$。
- 严格在无增强的 **`VAL` 验证集**上评估全网格的五分类总体准确率与宏平均召回率（Macro-Recall）；主准则为 `VAL` 准确率最高，平局优先宏平均召回率更高者，仍平局取较小 $K$。选定最优 `(K*, beta*)` 后锁定，再对完全隔离的 **`TEST` 测试集**执行实验一、实验二与最终混淆矩阵评估。

### 6.4 编号化逐步追踪与现场切换核验（对应第 4.4 节与附录二）

`rose_engine trace-one` 对任意给定样本输出带全局步骤编号（`01, 02, ...`）的结构化 JSON 追踪流：
- `Step 01`：`sample_id` 经 `SampleHashIndex` 查表定位 `row_idx`（或在线模式输入去头编码器输出的 256 维向量），核验 `dim`。
- `Step 02`：执行 `FeatureScaler`（Z-Score + Fisher 监督加权 + $L_2$ 归一化），记录前 4 维摘要与范数校验值 `1.000000`。
- `Step 03..M`：记录检索关键分支（球树结点的 `node_id`、`d(q, center)`、`lb`、`tau`、`VISIT_LEFT_FIRST`/`VISIT_RIGHT_FIRST`/`PRUNED_SUBTREE` 与反三角剪枝点数；或线性扫描的堆替换轨迹）。
- `Step Final`：输出规范化有序 Top-$K$ 近邻表、五类 `score[0..4]`、`votes[0..4]`、`dist_sum[0..4]`、破平层级及最终 `(pred_label, zh_name)`。
- **现场切换模式（`--compare-modes`）**：固定同一特征向量与 `(K*, beta*)`，连续运行 `RETRIEVAL_LINEAR_HEAP` 与 `RETRIEVAL_BALLTREE_HEAP`，并排输出两者检索结果与 `EQUIVALENCE: PASS (0 diffs)`。

---

## 7. C11 引擎接口契约、跨进程通信协议与数据 Schema

### 7.1 C11 静态核心库（`librosecore`）与独立原生 CLI 协议（`rose_engine`）

C11 层编译为静态库 `librosecore` 并链接为唯一独立原生可执行程序 **`rose_engine`**（入口含 `#ifdef _WIN32` 调用 `SetConsoleOutputCP(CP_UTF8)` 保证 Windows 中文零乱码；跨平台单调时钟在 Linux 使用 `clock_gettime(CLOCK_MONOTONIC)`、在 Windows 使用 `QueryPerformanceCounter`）。Python 层统一通过 `subprocess` 调用 `rose_engine` 并解析其 UTF-8 JSON 标准输出，彻底规避跨平台动态库 ABI 与 ASan 预加载陷阱。

#### 统一状态码与核心数据结构契约（`librosecore` 内部冻结头文件）

```c
typedef enum {
    ROSE_OK                = 0,
    ROSE_ERR_INVALID_ARG   = 1,
    ROSE_ERR_IO            = 2,
    ROSE_ERR_BAD_FORMAT    = 3,
    ROSE_ERR_DIM_MISMATCH  = 4,
    ROSE_ERR_DUPLICATE_KEY = 5,
    ROSE_ERR_NOT_FOUND     = 6,
    ROSE_ERR_EMPTY_INDEX   = 7,
    ROSE_ERR_OUT_OF_MEMORY = 8,
    ROSE_ERR_INVARIANT     = 9,
    ROSE_ERR_EQUIVALENCE   = 10
} RoseStatus;

typedef enum {
    RETRIEVAL_LINEAR_HEAP     = 0,
    RETRIEVAL_BALLTREE_HEAP   = 1,
    RETRIEVAL_LINEAR_FULLSORT = 2
} RoseRetrievalMode;

typedef struct RoseEngine RoseEngine; /* 不透明引擎句柄 */
```

- **物理防泄露签名铁律**：`rose_engine_predict_vector(engine, raw_vec, dim, k, beta, mode, &result, neighbors, cap)` 及所有检索函数**严禁**在参数列表或 `SampleRecord` 中出现文件路径、文件名或查询样本真实标签。

#### `rose_engine` 原生 C11 子命令契约（供 Python `subprocess` 与独立调试/ASan 直接调用）

| 原生子命令 | 输入契约 | 标准输出 / 产出契约 |
| :--- | :--- | :--- |
| `rose_engine test-ds` | 无外部数据依赖 | 运行 `MetricBallTree`、`TopKMaxHeap`、`SampleHashIndex`、`ConfusionGraph`、`FeatureScaler`、`label_map`、`confusion_matrix` 全套单元与边界测试，输出结构化 JSON（含 S1/S2 快照）。 |
| `rose_engine test-ae [--e-dist 2.0] [--trace]` | 合成 5 点 A–E 样例 | 执行任务书 A–E 堆验收与现场抽查变体（`--e-dist 1.5`），输出每轮堆数组、近邻与判决 JSON。 |
| `rose_engine fit-scaler` | `--train-bank <FEATURE_BANK_BIN>` `[--include-aug 1]` `[--fisher 1]` `--out <SCALER_BIN>` | 仅在 `TRAIN` 上拟合监督 Fisher `FeatureScaler` 并序列化为 `SCALER_BIN`。 |
| `rose_engine select-k` | `--bank <FEATURE_BANK_BIN>` `--ks 1,3,5,7,9,11,15` `--betas 0.0,0.5` `[--include-aug 1]` | 在 `VAL` 上执行联合网格搜索，输出选参表 JSON/CSV 与推荐 `(K*, beta*)`。 |
| `rose_engine verify-equiv` | `--bank <FEATURE_BANK_BIN>` `--k <K>` `--beta <B>` `--modes linear,balltree[,fullsort]` | 逐样本核对全量 `TEST` 的预测类别、Top-$K$ 编号序列与距离（误差 $\le 10^{-9}$），发现任何差异返回非零退出码 `ROSE_ERR_EQUIVALENCE`。 |
| `rose_engine predict-one` | `--train-bank <FEATURE_BANK_BIN>` `--scaler <SCALER_BIN>` `--query-bin <QUERY_VEC_BIN>` `--k <K>` `--beta <B>` `--mode <balltree\|linear\|fullsort>` `[--compare-modes]` | 读取纯 `float32[D]` 查询二进制文件（或 `stdin`），输出完整预测结果、近邻表、`OpsCounter` 与可选双模式对比 JSON。 |
| `rose_engine predict-batch` | `--bank <FEATURE_BANK_BIN>` `--split test` `--k <K>` `--beta <B>` `--mode <balltree\|linear>` `--out-pred <PRED_CSV>` `--out-cm <CM_CSV>` `[--filter-pair <u,v>]` | 批量评测全量 `TEST`，输出逐图预测 CSV、5×5 混淆矩阵 CSV、误分清单及可选指定 `(u, v)` 易混样本筛选结果。 |
| `rose_engine bench` | `--bank <FEATURE_BANK_BIN>` `--k <K>` `--beta <B>` `--leaf-size 16` `--trials 3` `--out <BENCH_JSON>` | 先过 100% 等价门禁，再于纯 C11 内部执行 3 次重复计时取中位数（主实验 `Linear+Heap vs BallTree+Heap` + 辅实验 `SeqScan vs Hash` 与 `FullSort vs Heap` + 多规模 $N$ 曲线），输出完整 `BENCH_JSON`。 |
| `rose_engine trace-one` | `--bank <FEATURE_BANK_BIN>` `--sample-id <ID>`（或 `--query-bin`）`--k <K>` `--beta <B>` `--mode <...>` `--out <TRACE_JSON>` | 输出编号化步骤 `01..Final` 追踪 JSON（含哈希行号定位、标准化摘要、剪枝分支与投票明细）。 |
| `rose_engine dump-vec` | `--bank <FEATURE_BANK_BIN>` `--sample-id <ID>` `--lookup <hash\|scan>` | 通过哈希表或顺序表定位向量行号并打印前 8 维摘要，用于离线缓存核验。 |
| `rose_engine graph-analyze` | `--cm-csv <CM_CSV>` `--out <GRAPH_JSON>` | 构建 `ConfusionGraph`，执行边权守恒检验、BFS 跳数可达、DFS 简单混淆链、Top-M 误判边与双向互混对分析。 |

### 7.2 持久化数据契约（小端序 IEEE-754 与 UTF-8 LF 无 BOM）

| 逻辑构件 | 格式 | 规范字段与完整性要求 |
| :--- | :---: | :--- |
| **样本划分清单** (`SPLIT_MANIFEST_CSV`) | UTF-8 LF CSV（无 BOM） | 必填列：`sample_id, display_id, parent_orig_id, rel_image_key, label_id, label_en, label_zh, split, aug_tag, sha256, phash64, homology_group_id`（仅 Python 层读写，严禁传入 `rose_engine`）。另生成排除审计清单 CSV（`rel_image_key, raw_label, exclude_reason, detail`）。 |
| **离线特征库** (`FEATURE_BANK_BIN`) | 小端序二进制 | 固定 64 字节文件头：`magic[8] = "ROSEFEAT"`、`version(u32)=2`、`track_id(u32: 1=trad64, 2=deep_frozen768, 3=deep_trained256)`、`num_samples(u32)`、`feat_dim(u32)`、`dtype(u32: 1=float32)`、`reserved[36]`；紧随严格 4 字节对齐的 `uint32_t sample_ids[num_samples]` 与行连续 `float32 features[num_samples * feat_dim]`，末尾接 `int8_t labels[num_samples]` 与 `uint8_t splits[num_samples]`（`0=TRAIN_ORIG, 1=VAL, 2=TEST, 3=TRAIN_AUG`；不含任何路径字节）。 |
| **单图查询载荷** (`QUERY_VEC_BIN`) | 小端序二进制 | 16 字节头：`magic[8] = "ROSEQRY1"`、`feat_dim(u32)`、`dtype(u32)=1`，紧随 `float32 vec[feat_dim]`（仅用于单图在线传递，物理无路径/标签字段）。 |
| **监督标准化参数文件** (`SCALER_BIN`) | 小端序二进制 | 文件头 `magic[8] = "ROSESCAL"`、`version(u32)=2`、`feat_dim(u32)`、`eps_std(f64)`、`fisher_gamma(f64)`、`enable_fisher(u32)`、`l2_norm(u32)=1`，紧随 `double mean[feat_dim]`、`double inv_std[feat_dim]`、`double fisher_weight[feat_dim]` 及 `uint32_t train_class_counts[5]`。 |
| **去头深度编码器权重** (`METRIC_ENCODER_CKPT`) | PyTorch 权重包 | 仅含 `ConvNeXt-Tiny` 主干与 `Projection Neck (768→256)` 权重及元数据（版本、预处理参数、训练种子、验证早停轮次、SHA-256）；加载时断言键名中零 `classifier`/`arcface`/`fc` 分类头参数。 |
| **逐图预测结果表** (`PRED_CSV`) | UTF-8 LF CSV | 必填列：`sample_id, display_id, split, true_label, true_label_zh, pred_label, pred_label_zh, is_correct, k_used, beta_used, retrieval_mode, top1_neighbor_id, top1_dist, score_0..4, votes_0..4, tie_break_level, dist_evals`。 |
| **基准、图分析与追踪快照** (`BENCH_JSON` / `GRAPH_JSON` / `STATE_JSON` / `TRACE_JSON`) | UTF-8 JSON | 供 Python 绘图模块直接读取生成出版级高清图表（300 DPI），严禁手工抄数或虚构数值。 |

---

## 8. 对照实验、性能计时与评测演示协议

### 8.1 实验一：传统特征与深度特征对照 + 数据集训练增益消融（对应第 4.3 节）

- **单变量控制原则**：固定完全相同的 `TRAIN 5×` / `VAL` / `TEST` 划分、C11 监督标准化与 `FW-KkNN` 分类器参数 `(K*, beta*)`；**唯一自变量**为输入特征轨道。
- **两级报告证据产出**：
  1. **主对照表（严格对应第 4.3 节模板）**：对比 `传统特征（64 维）` 与 `数据集微调深度度量特征（256 维）` 在 `TEST` 上的参评数、正确数、五分类准确率（%）与宏平均召回率，产出传统特征完整 5×5 混淆矩阵及逐样本预测翻转表（自动筛选“传统错→深度对”及不变样本供看图归因）。
  2. **深度表征训练增益消融表**：在同一 C11 分类器下增列 `冻结预训练 ConvNeXt-Tiny（768 维，未微调基线）` 与 `仅原图微调 vs 5×增强微调（256 维）` 的对比，量化证明“数据集微调 + 仅训练集增强”对花叶病害识别率的大幅加强效果。

### 8.2 实验二：固定深度特征下等价数据结构多维对比（对应第 5 章）

- **主实验（高维近邻检索核心加速）**：固定 256 维数据集训练深度度量特征、全量 `5×` 增强训练索引（$N \approx 8,600$）、最优 `(K*, beta*)` 与统一 `rose_l2_distance`，对比 **`RETRIEVAL_LINEAR_HEAP`（基准）** vs **`RETRIEVAL_BALLTREE_HEAP`（比较）**。
- **辅助对照实验（完善第 5 章实测与理论闭环）**：
  - **辅实验 A（样本库索引查找）**：同库全量按 `sample_id` 批量查找，对比 `SampleSeqList` 顺序扫描（$O(N)$）vs `SampleHashIndex` 哈希查找（$O(1)$）；
  - **辅实验 B（Top-$K$ 维护结构）**：同特征库对比手写归并排序 `RETRIEVAL_LINEAR_FULLSORT`（$O(N \log N)$）vs 定容大根堆 `RETRIEVAL_LINEAR_HEAP`（$O(N \log K)$），同时在分析中明确拆解距离计算 $O(N \cdot D)$ 占比与比较/搬移次数差异。
- **强制门禁与计时规程**：
  1. **先 100% 等价校验，后计时**：所有对比对全量 `TEST` 先跑 `rose_engine verify-equiv` 确认 0 差异后才进入计时。
  2. **原生 C11 3 次重复计时取中位数**：单列 `preprocess_ms` 与 `index_build_ms`；整批查询在纯 C11 中独立计时 3 轮，记录第 1/2/3 次并取中位数（`ms`）。
  3. **统一 `OpsCounter` 与精确空间口径**：输出 `dist_calcs`、`comparisons`、`swaps_or_moves`、`nodes_visited`、`nodes_pruned`、`points_pruned_annular` 与剪枝率；字节级分列共享基础空间、纯索引元数据额外空间、含重排缓存索引总额外空间及查询栈/堆空间。
  4. **多规模趋势曲线（图 2）**：在 $N \in \{500, 1500, 4000, N_{\text{train\_total}}\}$ 下重复测量中位数耗时与距离计算次数，输出带横纵轴单位的对比曲线图，量化揭示结构切换拐点与时空权衡。

### 8.3 分类结果、混淆图分析与系统演示产出（对应第 6 章）

- **单图在线预测与现场切换（6.1 节）**：传入任意测试花叶图片，在线剥离路径 → 提取 256 维微调深度嵌入 → 调用 `rose_engine predict-one` 输出类别编号、中文名、Top-$K$ 近邻与加权得分（附复合演示图 3），支持现场即时切换 `--k`、`--beta` 或 `--retrieval-mode`。
- **批量预测与 5×5 混淆矩阵闭环核验（6.2 节）**：自动断言每行行合计严格等于第 2.1 节对应类别 `TEST` 原图数、参评总数等于 `TEST` 总数、准确率严格吻合对角线之和除以参评总数。
- **混淆图驱动的误分分析（6.3 节）**：调用 `rose_engine graph-analyze` 自动识别 Top-M 最重误判边、双向互混病害对与传递混淆链，并支持 `--filter-pair <u,v>` 一键导出对应误分样本编号清单供结合原图进行病理归因。

---

## 9. 逻辑 CLI 功能接口规范

实现方提供统一 Python 外围命令行入口（逻辑名 `rose-detect`，内部通过 `subprocess` 驱动原生 `rose_engine`），全部输入输出均通过显式参数传入，**严禁在源码中硬编码任何绝对路径或特定机器路径**。

| 子命令 | 核心参数（逻辑占位符） | 功能与输出交付物 |
| :--- | :--- | :--- |
| `prepare-data` | `--dataset-root <DATASET_ROOT>` `--out-dir <WORK_DIR>` `[--external-split <MANIFEST_CSV>]` `[--audit-variant-root <VARIANT_ROOT>]` `[--seed 42]` `[--ratios 0.7 0.1 0.2]` `[--aug-factor 5]` | 执行多源隔离、拼写归一（`Black Sport → 0`）、损坏/去重/同源聚类、账目守恒断言、默认仅训练集 `5×` 增强，输出划分清单 CSV、排除审计 CSV、可选变体差异审计与 25 张轻量演示样例集。 |
| `train-encoder` | `--dataset-root <DATASET_ROOT>` `--manifest <SPLIT_MANIFEST_CSV>` `--out-dir <WORK_DIR>` `[--seed 42]` `[--device auto\|cpu\|cuda]` `[--train-mode full\|neck-only]` `[--epochs-warmup 5]` `[--epochs-finetune 25]` | 在增强 `TRAIN` 上执行 `ConvNeXt-Tiny + Projection Neck (768→256)` 两阶段 `ArcFace + SupCon` 度量微调（含 GPU 冒烟与 CPU `neck-only` 兜底），按 `VAL` 检索准确率早停，永久剥离训练头并导出 `METRIC_ENCODER_CKPT`。 |
| `extract-features` | `--dataset-root <DATASET_ROOT>` `--manifest <SPLIT_MANIFEST_CSV>` `--track <deep-trained\|deep-frozen\|traditional\|all>` `--out-dir <WORK_DIR>` `[--encoder-ckpt <METRIC_ENCODER_CKPT>]` `[--device auto\|cpu\|cuda]` | 统一无路径预处理离线提取微调 256 维、冻结 768 维与传统 64 维特征，执行 5 项质量审计并写入 `FEATURE_BANK_BIN`。 |
| `validate` | `--feature-bank <FEATURE_BANK_BIN>` `--k-grid 1 3 5 7 9 11 15` `--beta-grid 0.0 0.5` `--out-dir <WORK_DIR>` | 驱动 `rose_engine select-k` 在无增强 `VAL` 上网格搜索 `(K, beta)`，输出第 4.2 节选参表与推荐 `(K*, beta*)`。 |
| `exp1-features` | `--trad-bank <TRAD_BANK_BIN>` `--deep-trained-bank <DEEP_TRAINED_BIN>` `[--deep-frozen-bank <DEEP_FROZEN_BIN>]` `--k <K_STAR>` `--beta <BETA_STAR>` `--out-dir <WORK_DIR>` | 执行实验一单变量对照与深度训练增益消融，输出精度对比表、传统特征 5×5 混淆矩阵及逐样本翻转表。 |
| `exp2-structures` | `--deep-trained-bank <DEEP_TRAINED_BIN>` `--k <K_STAR>` `--beta <BETA_STAR>` `--leaf-size 16` `--out-dir <WORK_DIR>` | 驱动 `rose_engine verify-equiv` 与 `rose_engine bench` 执行主/辅对照实验，输出第 5 章数据表与高清图 2。 |
| `predict-one` | `--image <IMAGE_FILE>` `--encoder-ckpt <METRIC_ENCODER_CKPT>` `--train-bank <DEEP_TRAINED_BIN>` `--scaler <SCALER_BIN>` `--k <K_STAR>` `--beta <BETA_STAR>` `--retrieval-mode <balltree\|linear\|fullsort>` `[--trace-out <TRACE_JSON>]` `[--compare-modes]` | 纯在线单图推理（像素解码后立即剥离路径），经 `QUERY_VEC_BIN` 调用 `rose_engine predict-one` 输出类别、中文名与核加权证据；支持 `--compare-modes` 一键执行附录二双检索等价核验。 |
| `predict-batch` | `--feature-bank <FEATURE_BANK_BIN>` `--manifest <SPLIT_MANIFEST_CSV>` `--k <K_STAR>` `--beta <BETA_STAR>` `--retrieval-mode <balltree\|linear>` `--out-dir <WORK_DIR>` `[--filter-pair <u,v>]` `[--verify-online-subset 20 --dataset-root <DATASET_ROOT> --encoder-ckpt <METRIC_ENCODER_CKPT>]` | 驱动 `rose_engine predict-batch` 与 `graph-analyze`，产出逐图预测 CSV、自动核验的 5×5 混淆矩阵、混淆图分析 JSON、误分摘要及在线/离线一致性校验报告。 |
| `export-evidence` | `--out-dir <WORK_DIR>` `[--deep-trained-bank <DEEP_TRAINED_BIN>]` `[--sample-id <ID>]` `[--e-dist 2.0]` | 驱动 `rose_engine test-ds`、`test-ae`、`trace-one` 与绘图器，生成第 3.3 节测试表、出版级高清图 S1/S2/A1/图 1/图 2/图 3/双混淆矩阵热力图及去头静态审计证明。 |

---

## 10. Supervisor–Worker–Critic 多子代理编排与专职分工规范

本节采用 **`Supervisor`（1 名主管）+ `Specialized Workers`（7 名专职执行代理）+ `Critic`（1 名独立对抗审查代理）** 三元治理架构。`Supervisor` 掌控全局契约与波次调度，7 名 `Worker` 按互斥模块并行专攻，`Critic` 在两个硬审查门禁（`Gate C1` 与 `Gate C2`）以**对抗证伪（Red-Team）**视角独立把关，拥有一票否决权。

### 10.1 Supervisor–Worker–Critic 编排拓扑与双门禁审查流

```mermaid
flowchart TD
    SUP["Supervisor（唯一主管）— Phase 0 冻结 C11 头文件 / 二进制与 JSON 协议 / 跨平台构建脚手架与派单"]

    subgraph W1["Wave 1：核心模块五路并行专职研发（互斥所有权，零写冲突）"]
        WK1["Worker-1（Python）：花叶多源治理、拼写归一与仅训练集 5x 增强"]
        WK2["Worker-2（Python / PyTorch）：ConvNeXt-Tiny 监督度量微调与深度特征库"]
        WK3["Worker-3（Python / NumPy）：64 维传统花叶病理特征库"]
        WK4["Worker-4（ISO C11）：label_map / SeqList / Fisher 标准化 / 哈希索引 / 距离核"]
        WK5["Worker-5（ISO C11）：核心树堆结构 MetricBallTree + TopKMaxHeap + A-E 验收"]
    end

    C1["Critic 门禁 C1（阶段性独立对抗审查）— 改名攻击 / Black Sport 畸形源 / 去头审计 / 临界剪枝 / 哈希冲突链 / ASan+UBSan"]

    subgraph W2["Wave 2：独立 C11 引擎总装与 Python 编排可视化（互斥接力）"]
        WK6["Worker-6（ISO C11）：RoseEngine / FW-KkNN / confusion_matrix / ConfusionGraph / rose_engine 原生 CLI 与计时"]
        WK7["Worker-7（Python）：subprocess 桥接 / 9 子命令 CLI / 实验一二 / 300 DPI 中文高清图表"]
    end

    C2["Critic 门禁 C2（全链路终审对抗验收）— 全量等价 0 差异 / 单图批量一致性 / 零库替代 / 混淆矩阵与图守恒 / 跨平台复现"]

    SIGN["Supervisor 最终签收与交付索引落盘"]

    SUP --> WK1
    SUP --> WK2
    SUP --> WK3
    SUP --> WK4
    SUP --> WK5

    WK1 --> C1
    WK2 --> C1
    WK3 --> C1
    WK4 --> C1
    WK5 --> C1

    C1 -.->|"REJECT：出具最小反例报告交 Supervisor 定向回派返工"| SUP
    C1 -->|"APPROVE"| WK6
    WK6 --> WK7
    WK1 -.-> WK7
    WK2 -.-> WK7
    WK3 -.-> WK7

    WK7 --> C2
    C2 -.->|"REJECT：出具缺陷归属工单交 Supervisor 定向回派"| SUP
    C2 -->|"APPROVE"| SIGN
```

### 10.2 三元角色矩阵与互斥所有权边界

| 代理编号 | 架构角色 | 专职领域 | 技术栈 | 执行阶段 | 独占模块范围 | 严禁越界红线 |
| :--- | :---: | :--- | :---: | :---: | :--- | :--- |
| **`Supervisor`** | **主管** | 架构总控、契约冻结、波次调度与仲裁 | C11 / Python | 全周期（Phase 0 & 终审） | 跨平台构建配置（`CMake >= 3.16`、`-Wpedantic -Wvla`、ASan+UBSan、UTF-8/LF 规范）、冻结的 C11 公共头文件与二进制/JSON 协议常量、派单与返工仲裁 | 不下场替 Worker 写业务代码；不得越过 `Critic` 单方面放行交付 |
| **`Worker-1`** | 专职 Worker | 花叶数据治理与仅训练集增强 | Python | Wave 1 | 第 3 章多源隔离、变体差异审计、`Black Sport` 拼写归一、图像完整性校验、SHA-256 去重与冲突隔离、感知哈希同源聚类、`7:1:2` 划分、`5×` 仅训练集增强、25 张演示样例集、`prepare-data` | 严禁修改特征提取模型、C11 源码与实验脚本 |
| **`Worker-2`** | 专职 Worker | 深度视觉特征训练、去头导出与深度建库 | Python (PyTorch) | Wave 1 | 第 4.1–4.2 节统一无路径预处理、`ConvNeXt-Tiny + Projection Neck (768→256)`、`ArcFace + SupCon` 两阶段微调（含 GPU 真内核冒烟与 CPU `neck-only` 兜底）、验证检索早停、永久去头导出、微调 256 维与冻结 768 维特征库写入、5 项质量审计、`train-encoder` 与深度轨道 `extract-features` | 严禁在导出权重中保留任何分类头；严禁触碰 `TEST` 参与训练/早停；严禁修改 C11 源码 |
| **`Worker-3`** | 专职 Worker | 传统花叶病理特征工程 | Python (NumPy) | Wave 1 | 第 4.3 节纯像素 64 维传统花叶特征（HSV / D65 CIE-Lab 病理指数 / 多尺度 GLCM / Uniform LBP / 梯度与孔洞形态）、传统轨道 `FEATURE_BANK_BIN` 写入与质量审计 | 严禁引入深度学习或路径信息；严禁修改数据划分与 C11 源码 |
| **`Worker-4`** | 专职 Worker | C11 基础底盘、监督标准化与哈希索引 | ISO C11 | Wave 1 | 跨平台单调时钟封装、零 `malloc` `label_map`、第 5.1 节 `SampleSeqList` 与线性查找、第 4.4 节监督 Fisher `FeatureScaler` 与 `SCALER_BIN`、第 5.4 节 `SampleHashIndex`（含可注入测试 `hash_fn`）、第 6.1 节 `rose_l2_distance`、`FEATURE_BANK_BIN` 加载器 | 严禁修改 `MetricBallTree`、`TopKMaxHeap`、`ConfusionGraph`、`RoseEngine` 编排与 Python 代码 |
| **`Worker-5`** | 专职 Worker | C11 核心树堆数据结构与 A–E 验收 | ISO C11 | Wave 1 | 第 5.2 节 `MetricBallTree`（建树、祖先定心扩径+连续切片偏移 `bt_insert`、双边环形+叶内 $O(1)$ 反三角剪枝、不变量校验与 S1 快照）、第 5.3 节 `TopKMaxHeap`（迭代上浮下沉、严格全序、S2 快照）及手写归并排序参考实现与 A–E 验收用例（支持 `--e-dist` 变参） | 严禁修改 `SampleHashIndex`、`FeatureScaler`、投票总装与 Python 代码 |
| **`Worker-6`** | 专职 Worker | C11 `rose_engine` 总装、混淆图与原生计时 | ISO C11 | Wave 2 | 第 5.5 节 `ConfusionGraph`、零 `malloc` `confusion_matrix`（含易混类对筛选）、第 6 章 `FW-KkNN`（真实开方 `dist_sum` 三级破平）、全量等价校验、编号化步骤追踪、3 次重复原生计时与主/辅基准、第 7.1 节 `rose_engine` 原生 CLI 分发器（含 Windows UTF-8 控制台适配） | 严禁修改 Python 层；发现 `Worker-4`/`5` 底库缺陷须上报 `Supervisor` 回派源头修复 |
| **`Worker-7`** | 专职 Worker | Python 子进程编排、全 CLI 与出版级可视化 | Python | Wave 2 | `subprocess` 跨进程调用与 JSON/二进制封装、`rose-detect` 全部 9 个子命令编排、实验一（含深度训练消融）与实验二驱动、300 DPI 中文无乱码全套图表渲染（图 1/2/3、S1/S2、A1、双 5×5 混淆矩阵热力图） | 严禁绕过 `rose_engine` 在 Python 侧重写分类、索引或计时；严禁修改 C11 算法 |
| **`Critic`** | **独立对抗审查** | 红队反例构造、合规审计与质量一票否决 | C11 / Python | Gate C1 & Gate C2 | 独立对抗测试集、泄露与去头静态/运行时审计、ASan+LSan+UBSan 全量体检、等价性与复现性核查、结构化审查裁决书（`APPROVE`/`REJECT`） | **严格只读业务源码**，严禁直接修改任何 Worker 源码“帮忙凑过” |

### 10.3 各代理派单规格与独立完成判据（Dispatch Contracts）

#### 主管：`Supervisor`
- **Phase 0 职责**：搭建跨平台构建配置（`CMake >= 3.16`、`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`、Debug 开启 `-fsanitize=address,undefined`、UTF-8 LF 换行规范），固化第 5、7 章全部 C11 冻结头文件与二进制/JSON 协议常量；并发派发 `Worker-1` 至 `Worker-5`。
- **调度与仲裁职责**：接收 `Critic` 的 `Gate C1` / `Gate C2` 裁决书；若为 `REJECT`，将缺陷工单与最小复现反例定向回派责任 `Worker`，严禁下游打补丁绕过；全项 `APPROVE` 后完成最终签收。

#### 专职执行组：`Worker-1` 至 `Worker-7`（各 Worker 的 Local DoD）
- **`Worker-1`**：在含 `Black Sport` 拼写错误目录、损坏图、跨类重复、同类重复与近重复同源图的合成集上自测全绿；断言 5 类账目恒等式、跨集零同源泄露、仅 `TRAIN` 生成 `5×` 增强且 `VAL`/`TEST` 增强数恒为 `0`。
- **`Worker-2`**：跑通 Stage-A/Stage-B 微调（及 CPU `neck-only` 兜底路径）与验证早停；断言导出权重键名零分类头、输出严格 `256` 维单位向量、单图与批量误差 $< 10^{-5}$、篡改文件名向量比特不变，并同步交付冻结 `768` 维提取模式。
- **`Worker-3`**：验证 64 维各分量数值区间合法（HSV/LBP 归一和为 1、D65 Lab 病理占比合理、零 `NaN`/`Inf`）、4 字节对齐二进制写出且篡改文件名输出不变。
- **`Worker-4`**：严苛 C11 选项零警告通过原生单测（`label_map` 越界与 `Black Sport` 归一、零方差保护、Fisher 权重正值、$L_2$ 范数为 `1.0`、注入常值哈希稳定构造 3 键冲突链及头/中/尾删除、重复键拒绝、扩容全命中、`\r\n` 与损坏头容错），ASan+LSan+UBSan 全绿。
- **`Worker-5`**：零警告通过第 5.6 节树/堆/归并排序全部正常与边界用例（含 A–E `e-dist=2.0` 与 `1.5` 验收、等距 `sample_id` 破平、全重合零展布、$K>N$、球面临界点不误剪、动态 `bt_insert` 满叶分裂不变量全绿），导出合法 S1/S2 JSON 快照，ASan+LSan+UBSan 全绿。
- **`Worker-6`**：链接产出独立原生可执行程序 `rose_engine`；验证 `FW-KkNN` 真实开方 `dist_sum` 三级破平、三模式 100% 等价（0 差异）、`ConfusionGraph` 边权守恒与环/空图边界、`OpsCounter` 非零自洽、3 次计时与内存字段完整，ASan+LSan+UBSan 全绿。
- **`Worker-7`**：通过 `subprocess` 贯通全部 9 个 `rose-detect` 子命令跑通端到端冒烟，产出符合第 7.2 与第 8 章格式的 CSV、JSON 与 300 DPI 中文高清图表，全仓库零硬编码路径。

#### 独立对抗审查：`Critic`（Red-Team Adversarial Checklist）
`Critic` 在 `Gate C1` 与 `Gate C2` 分别执行以下强制对抗证伪项，任一项不通过即签发 `REJECT`：
1. **防泄露对抗攻击**：复制测试花叶图至无关目录并改名为含其他病害名称的欺骗文件名，核验 `Worker-2`、`Worker-3` 与 `predict-one` 输出特征及分类结果 100% 一致；核验 `Worker-2` 训练日志确认 `TEST` 从未进入训练或早停；核验 `rose_engine` 源码及二进制输入不含任何路径字段。
2. **去头与零库替代审计**：对 `METRIC_ENCODER_CKPT` 权重字典与全仓库执行静态+运行时检查，确认无残留分类头权重、无预训练分类 logits 调用、无 `sklearn`/`FAISS` 替代核心分类与检索。
3. **数据集陷阱与仅训练集增强审计**：注入 `Black Sport` 拼写与非原图变体目录验证正确归一与隔离；交叉核验 `SPLIT_MANIFEST_CSV` 与 `FEATURE_BANK_BIN`，断言 `VAL`/`TEST` 增强数为 `0` 且全部增强样本 `parent_orig_id` 严格属于 `TRAIN_ORIG`。
4. **C11 数值、结构与内存对抗**：注入球面临界点（$|d-\tau| = 10^{-11}$）、全等距与平方和陷阱样例（校验真实开方 `dist_sum`）、零方差列、人工同桶长哈希链、双向环混淆图与 `K > N`，在 `-fsanitize=address,undefined` 下验证零越界、零 UB、零泄漏、零不变量违背。
5. **端到端闭环与复现性核查**：核验全量 `TEST` 实验二 0 差异、抽样 $\ge 20$ 张单图在线与离线误差 $< 10^{-5}$、5×5 混淆矩阵行合计与第 2.1 节测试原图数及 `ConfusionGraph` 边权守恒完全闭环、固定 `seed=42` 重复运行可复现。

### 10.4 契约冻结、变更升级与返工闭环规则

1. **契约只读铁律**：Wave 1/2 全部 `Worker` 严禁单方面修改 `Supervisor` 在 Phase 0 冻结的 C11 头文件、二进制文件头与 JSON 协议字段。
2. **变更升级仲裁**：任何 `Worker` 发现契约缺陷须向 `Supervisor` 提交变更申请；由 `Supervisor` 统一修订冻结契约并同步全部受影响 `Worker` 与 `Critic`。
3. **一票否决与定向返工**：`Critic` 对 `Gate C1` / `Gate C2` 拥有一票否决权，但无权修改业务源码；每次 `REJECT` 须附带最小复现反例与精确责任归属，经 `Supervisor` 回派源头 `Worker` 修正后重新复审，直至全绿签收。
4. **课程分工自然对齐**：`Supervisor`、7 名专职 `Worker` 与 `Critic` 的模块边界和独立证据产物天然映射报告第 7.2 节模块分工与第 7.5 节阶段佐证。

---

## 11. 甲方验收标准与交付物清单

### 11.1 工程构建与跨平台质量硬门禁

1. **C11 严苛零警告编译**：`CMake >= 3.16`，采用 `-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror` 编译 `librosecore` 与独立可执行程序 `rose_engine`，禁用 VLA 与 POSIX 专属头泄露，零错误零警告。
2. **全量内存与未定义行为体检**：Debug 构建开启 `-fsanitize=address,undefined -fno-omit-frame-pointer -g`（ASan + LSan + UBSan）运行 `test-ds`、`test-ae`、`verify-equiv` 与 `bench`，零越界、零 UB、零内存泄漏。
3. **跨平台文本与确定性门禁**：全部 CSV/JSON 采用 UTF-8 LF（无 BOM），Windows 控制台启用 UTF-8 输出无乱码；固定 `seed = 42` 重复运行全流程，划分清单、预测类别与混淆矩阵完全可复现。

### 11.2 自动化验收测试矩阵（须由 `Critic` 全部核验通过）

| 验收项 | 自动化校验方式 | 通过判据 |
| :--- | :--- | :--- |
| **账目守恒、拼写兼容与仅训练集增强** | 运行 `prepare-data` 审计校验 | 5 类原图均满足 $\text{实收} - \text{排除} = \text{训练原图} + \text{验证} + \text{测试}$；兼容 `Black Sport → 0` 且未映射即报错；跨集重复与同源冲突为 `0`；全部增强样本父编号均属 `TRAIN_ORIG`，`VAL`/`TEST` 增强数为 `0`。 |
| **防信息泄露对抗测试** | 复制测试图并改名为含其他病害类别名的欺骗文件名，对比 `predict-one` 输出 | 提取特征向量、Top-$K$ 近邻编号、加权得分与预测类别与原图完全一致。 |
| **深度去头与合规审计** | 静态检查 + 权重键名审计 + 前向钩子检查 | `METRIC_ENCODER_CKPT` 确认零分类头参数且输出恒为 `256` 维单位嵌入；全仓库无预训练分类 logits 或 `sklearn`/`FAISS` 替代。 |
| **数据集训练增益验证** | 核查 `exp1-features` 输出报告 | 完整产出“传统 64 维 vs 冻结预训练 768 维 vs 数据集微调 256 维”同分类器对比数据，验证微调与仅训练集增强后识别率与宏平均召回率显著优于未微调与传统基线。 |
| **单图与批量一致性测试** | 随机抽取 $\ge 20$ 张测试图，对比 `predict-one` 在线路径与 `predict-batch` 离线特征库路径 | 特征向量最大绝对误差 $< 10^{-5}$，Top-$K$ 近邻顺序与最终预测类别 `100%` 一致。 |
| **核心数据结构与 A–E 单元测试** | 运行 `rose_engine test-ds` 与 `test-ae`（ASan+UBSan） | `MetricBallTree`、`TopKMaxHeap`、`SampleHashIndex`、`ConfusionGraph`、`FeatureScaler`、`label_map`、`confusion_matrix` 全部正常及对抗边界用例 `100%` 通过，不变量全绿。 |
| **实验二等价性门禁** | 运行 `rose_engine verify-equiv` 覆盖全量 `TEST` | `Linear+Heap`、`BallTree+Heap` 与 `FullSort` 的预测类别、Top-$K$ 样本编号序列完全一致，距离误差 $\le 10^{-9}$，差异样本数 $= 0$；`SeqScan` 与 `Hash` 查找 100% 一致。 |
| **混淆矩阵与混淆图闭环核验** | 检查 `predict-batch` 与 `graph-analyze` 输出 | 行合计与第 2.1 节测试原图数逐类一致，准确率严格吻合对角线之和除以参评总数，混淆图边权总和等于总误分数。 |

### 11.3 乙方落地交付清单

乙方接手实现并经 `Critic` 终审通过后，需在交付仓库中提供以下完整构件（禁止将 GB 级原图提交至版本库），并在项目说明中补齐实际目录布局与复现命令（对应报告第 7.3、7.4 节）：

- [ ] ISO C11 核心引擎源码（含跨平台构建配置、`librosecore`、`rose_engine` 原生测试与计时程序）
- [ ] Python 数据治理与仅训练集增强、深度度量编码器微调与提取、传统特征提取、`subprocess` 编排、CLI 与 300 DPI 可视化源码（含版本锁定的依赖清单）
- [ ] 样本划分清单 CSV（含原图与 `5×` 增强映射）、异常/同源排除审计清单与每类 5 张轻量演示样例集
- [ ] 已永久剥离分类头的深度度量编码器权重（支持断网离线推理）、可复现特征库与监督标准化参数文件
- [ ] 逐图预测 CSV、实验一（含深度训练增益消融）与实验二（主/辅对照与多规模曲线）完整记录表、双 5×5 混淆矩阵与 `ConfusionGraph` 分析结果
- [ ] 图 1/2/3、图 S1/S2 操作前后结构状态图、图 A1 与第 4.4 节编号化步骤追踪日志、`Critic` 终审验收报告
- [ ] 一键从源码复现全流程的运行说明（含软硬件环境、版本及实际输出位置索引）
