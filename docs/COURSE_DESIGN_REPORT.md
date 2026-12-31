# 《数据结构》课程设计报告

**基于机器视觉的玫瑰花叶病虫害检测系统**

Detection System for Pests and Diseases in Rose Leaves Based on Machine Vision

| 基本信息 | 填写内容 | 填写内容 | 填写内容 |
| --- | --- | --- | --- |
| 专业 | 〔请填写〕 | 班级 | 〔请填写〕 |
| 姓名 | 〔请填写〕 | 学号 | 〔请填写〕 |
| 指导教师 | 〔请填写〕 | 小组编号 | 〔请填写〕 |
| 小组其他成员 | 无（独立完成） | — | — |
| 起止日期 | 2026年 12 月 28 日 至 2027年 1 月 8 日 | 2026年 12 月 28 日 至 2027年 1 月 8 日 | 2026年 12 月 28 日 至 2027年 1 月 8 日 |
| 提交日期 | 2026 年 12 月 29 日 | 2026 年 12 月 29 日 | 2026 年 12 月 29 日 |

## 所选方案（勾选一项）

☑　方案三　深度视觉特征提取与数据结构优化（创新型）

## 1　设计目标与总体方案

### 1.1　摘要

| 摘要 | 内容 |
| --- | --- |
| 概要 | 本课程设计完成玫瑰叶片整图单标签五分类系统。数据采用 Rose Leaf Disease Dataset 的 Original 子集：原图 2,458 张，排除 5 张同源跨类样本后 2,453 张；按 7∶1∶2、随机种子 42 划分为训练原图 1,717 张、验证 246 张、测试 490 张，仅对训练集做 5× 确定性增强，得到训练/检索库 8,585 行、清单总计 9,321 行。主特征为去头 ConvNeXt-Tiny + Projection Neck（768→512→256，L2 单位超球面）的 256 维深度度量特征；对照为 64 维传统花叶病理特征和 768 维冻结预训练特征。分类器为自编 C11 FW-KkNN，使用自实现 MetricBallTree（结构一）与 TopKMaxHeap（结构二）完成精确 Top-K 检索，另实现 SampleHashIndex 与 ConfusionGraph。VAL 的 14 组 (K, β) 网格全部为 245/246，按规则锁定 K*=1、β*=0.0，VAL 准确率 0.995935、宏平均召回率 0.994118。TEST 490 张上：传统 64 维 450/490＝91.8367%，冻结 768 维 481/490＝98.1633%，微调 256 维 489/490＝99.7959%（宏平均召回率 0.997619）。实验二固定 256 维深度特征：Linear+Heap 中位 425.139 ms，BallTree+Heap 中位 47.277 ms（8.99×），平均距离计算 8,585→703.36 次/查询，整棵剪枝率 23.23%，490 张等价门禁 0 差异。结论：去头深度度量特征配合精确球树/大根堆自编分类，在保持结果完全等价的同时显著降低高维近邻检索开销。 |

**关键词　玫瑰花叶病虫害；图像分类；深度度量学习；FW-KkNN；度量球树；大根堆**

### 1.2　选型说明与任务边界

| 设计项目 | 本组方案 |
| --- | --- |
| 输入与输出 | 输入单张或批量玫瑰叶片 RGB 图像；输出类别编号 0–4 及中文名称（黑斑病、霜霉病、干叶、健康叶、虫孔），并输出 Top-K 近邻编号、类别、距离、五类得分与票数。 |
| 任务范围 | 整图单标签五分类，不做病斑检测、定位或像素级分割；预测只使用图像像素内容（仅用 EXIF 方向信息完成正确解码），禁止读取文件名、路径或真实标签。 |
| 所选方案及理由 | 选择方案三（深度视觉特征提取与数据结构优化，创新型）。理由：微调去头 ConvNeXt-Tiny 的 256 维度量特征在 TEST 上达到 489/490＝99.7959%，高于传统 64 维的 450/490＝91.8367% 与冻结 768 维的 481/490＝98.1633%；单位超球面嵌入使精确球树能有效剪枝；全部核心分类、检索与投票由自编 C11 引擎完成，未采用预训练分类层输出，也未调用现成分类器或近邻库。 |
| 结构一及用途 | MetricBallTree（环形边界度量球树）：对 8,585 条 256 维训练向量建树，支持 `bt_build`、`bt_insert`、`bt_split_leaf`、`bt_knn_search_traced`、`bt_verify_invariants`、`bt_dump_state_json`。它处理高维特征向量的精确 Top-K 候选检索，利用双边环形下界整棵剪枝与叶内 O(1) 反三角剪枝减少距离计算。 |
| 结构二及用途 | TopKMaxHeap（定容大根堆）：容量为 K，支持 `heap_offer`、`heap_sift_up`、`heap_sift_down`、`heap_top_dist`、`heap_extract_sorted`、`heap_verify_invariant`、`heap_dump_state_json`。它与球树协作：球树按近子优先提交候选，堆维护当前最差近邻距离 τ 并回传给球树收紧剪枝阈值；等距时按较小 `sample_id` 优先。替代方案为完整排序（实测 793.028 ms，慢于堆的 425.139 ms）和有序数组插入（每次 O(K) 搬移）。系统另实现 SampleHashIndex（sample_id→特征行号）与 ConfusionGraph（误分拓扑分析）。 |
| 对照实验 | 实验一（特征对照）：固定样本划分、C11 监督标准化和 FW-KkNN 参数 K=1、β=0.0，只替换输入特征，比较传统 64 维、冻结 768 维与微调 256 维的 TEST 准确率、混淆矩阵和误分样本。实验二（结构对照）：固定 256 维深度特征、8,585 条训练库、490 条 TEST 查询、K=1、β=0.0、叶容量 16，比较 Linear+Heap 与 BallTree+Heap 的预测/Top-K 等价性、3 次计时中位数、距离计算次数、比较次数、结点访问/剪枝次数、预处理与建索引时间及额外空间；另做 SeqScan vs Hash、FullSort vs MaxHeap 两项辅助实验。 |

### 1.3　系统总体设计

![图 1　玫瑰花叶病虫害检测系统总体流程](../artifacts/evidence/fig1_system_flow.png)

| 阶段 | 实际动作 | 代码或产物位置 |
| --- | --- | --- |
| 图像读取与解码 | `read_image_bytes` 读字节；`decode_rgb_image` 做 `verify()`、`load()`、EXIF 方向校正、强制 RGB；解码后不再携带路径与文件名。 | `rose_detect/preprocessing.py:23-51` |
| 统一预处理 | 整叶双线性缩放至 224×224，禁用 CenterCrop；送入模型前转为 float32 CHW 并除以 255，再用 ImageNet 均值/标准差归一化。 | `rose_detect/preprocessing.py:54-77`，`rose_detect/encoder.py` |
| 深度特征提取 | 加载去头 ConvNeXt-Tiny + Projection Neck，推理模式前向；输出 256 维 L2 归一化向量。 | `rose_detect/encoder.py`，权重 `artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt` |
| 跨进程传递 | 将 16 字节头（magic `ROSEQRY1`、维度、dtype）加 float32[256] 写入临时 `QUERY_VEC_BIN`，由 `rose_engine` 读取；C11 侧输入仅含向量、维度、K、β、检索模式和叶容量，不含路径、文件名或真实标签。 | `rose_detect/predict.py:67-119`，`c/src/rose_bank.c`，`c/src/rose_engine.c` |
| 标准化 | 加载仅由 TRAIN（8,585 行）拟合的 `SCALER_BIN`，执行 Z-Score、零方差置零、Fisher 加权和 L2 归一化。 | `c/src/rose_scaler.c` |
| 精确检索与 Top-K 维护 | 默认调用 `bt_knn_search_traced` 遍历 MetricBallTree，距离由唯一距离核 `rose_l2_distance` 计算，候选由 `heap_offer` 维护为 TopKMaxHeap；`--retrieval-mode linear` 则全量扫描后同样入堆。 | `c/src/rose_balltree.c:637-749`，`c/src/rose_heap.c:113-139`，`c/src/rose_engine.c:493-631` |
| 分类判决 | `rose_classify_from_neighbors` 按 `π_c = (N_train / (5·N_train,c))^β` 加权，累加 `score[c] = Σ π_c/(d_r²+10⁻⁶)`、`votes[c]`、`dist_sum[c]`（真实开方距离和）；按 score→dist_sum→较小类别号破平。 | `c/src/rose_engine.c:322-396` |
| 输出与证据 | 输出类别编号与中文名、Top-K、score/votes/dist_sum、操作计数；批量输出逐图 CSV、5×5 混淆矩阵、混淆图与一致性校验 JSON。 | `artifacts/predict_one/pred_one.json`，`artifacts/predict_batch/` |

**如何防止文件路径、名称或真实标签参与预测：**

- **先读字节，再丢路径**：`predict_one` 只把 `read_image_bytes(image_path)` 的结果交给 `decode_rgb_image`；返回的 `PIL.Image` 不包含路径、文件名或标签字段（`rose_detect/predict.py:59-65`、`rose_detect/preprocessing.py:28-51`）。
- **进程边界只传向量**：Python 通过 `write_query_vec` 写入纯浮点载荷，`rose_engine_predict_vector(engine, raw_vec, dim, k, beta, mode, result, neighbors, cap)` 的参数和 C 结构体均不包含路径或查询真实标签（`c/include/rose_engine.h:70-73`、`c/include/rose_types.h:70-76`）。`SampleRecord` 只保存 `sample_id`、`feat_row`、`feat_dim`、`split_id`、`true_label`，不保存路径。
- **路径只在 Python 清单中管理**：`split_manifest.csv` 的 `rel_image_key` 只用于离线读取图片和在线一致性抽检定位；离线特征库二进制不写入任何路径字节，预测阶段通过 `sample_id` 或临时查询向量关联特征。
- **改名对抗测试**：把 sample_id=6 的原始测试图复制到无关临时目录并改名为 `Insect_Hole_FAKE_Black_Spot.jpg`、`Healthy_Leaf_100pct.jpg`，分别运行 `predict-one`：最大特征绝对差 `0.0`，Top-K 近邻、score/votes 与预测完全一致，均为 `0 黑斑病`（`artifacts/acceptance/path_leak_rename_test.json`，`passed=true`）。
- **去头与合规审计**：模型权重 186 个 state_dict 键全部属于 `backbone.*`、`top_norm.*`、`neck.*`，`violations=[]`、`violating_tensors=[]`、`passed=true`（`artifacts/train_encoder/models/head_strip_audit.json`）。源码合规扫描 `banned_import_hits=[]`、`hardcoded_path_hits=[]`（`artifacts/acceptance/source_compliance_audit.json`）。

## 2　数据准备与特征表示

数据集　Rose Leaf Disease Dataset　　　实际版本或下载日期　Original 子集（Kaggle DOI 10.34740/KAGGLE/DSV/16438706），2026-12-29 在本机核对

下表“原图”列取自任务书，单位为张。原图参考总数为 2,458，增强后参考总数为 12,991，两者不能相加。训练、验证、测试三列仅统计划分后的有效原图。

### 2.1　标签映射与样本清点

| ID | 英文类别 | 中文名 | 原图 | 实收 | 排除 | 训练 | 验证 | 测试 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | Black Spot | 黑斑病 | 335 | 335 | 0 | 234 | 34 | 67 |
| 1 | Downy Mildew | 霜霉病 | 316 | 316 | 0 | 221 | 32 | 63 |
| 2 | Dry Leaf | 干叶 | 712 | 712 | 0 | 499 | 71 | 142 |
| 3 | Healthy Leaf | 健康叶 | 668 | 668 | 0 | 467 | 67 | 134 |
| 4 | Insect Hole | 虫孔 | 427 | 427 | 5 | 296 | 42 | 84 |
| 合计 | 5 类 | 全部类别 | 2,458 | 2,458 | 5 | 1,717 | 246 | 490 |

逐类核对（实收 − 排除 ＝ 训练 ＋ 验证 ＋ 测试）：

- 类别 0：335 − 0 ＝ 234 ＋ 34 ＋ 67 ＝ 335；
- 类别 1：316 − 0 ＝ 221 ＋ 32 ＋ 63 ＝ 316；
- 类别 2：712 − 0 ＝ 499 ＋ 71 ＋ 142 ＝ 712；
- 类别 3：668 − 0 ＝ 467 ＋ 67 ＋ 134 ＝ 668；
- 类别 4：427 − 5 ＝ 296 ＋ 42 ＋ 84 ＝ 422；
- 合计：2,458 − 5 ＝ 1,717 ＋ 246 ＋ 490 ＝ 2,453。五类 `conservation_ok` 均为 `true`（`artifacts/work_data/accounting.json`）。

| 异常类型 | 数量 | 处置方法 | 与参考数量差异及说明 |
| --- | --- | --- | --- |
| P1_UNMAPPED_LABEL | 0 | 无法映射的标签单独登记，不默认归入健康叶。 | 0 张。 |
| P2_CORRUPT_IMAGE | 0 | `verify()` + `load()`、RGB 转换、最小边 16 px 校验。 | 0 张。 |
| P3_SHA256_LABEL_CONFLICT | 0 | 同内容不同标签的冲突副本全部排除。 | 0 张。 |
| P4_SHA256_EXACT_DUP | 0 | 同类同 SHA-256 按相对键字典序保留首张，其余排除。 | 0 张。 |
| P5_HOMOLOGY_LABEL_CONFLICT | 5 | 同源簇内跨类冲突样本排除。 | 5 张全部属于 Insect Hole（类 4）与 Healthy Leaf（类 3）的同源冲突；对应 homology_group_id 为 2096、351、1721、355、2085，均保留类 3，排除类 4 样本（见 `artifacts/work_data/excluded_audit.csv`）。因此类 4 的实收 427 张中排除 5 张。 |
| 标签别名归一 | 247 行 | `Black Sport`、`black spot`、`dry_leaf` 等大小写/分隔符变体统一映射；`Black Sport` 全部映射为 0 黑斑病。 | 自动验收记录 `black_sport_rows=247 all_label0=True`；未命中别名即报错。 |
| 划分清单 | 9,321 行 | 本组实际清单为 `artifacts/work_data/split_manifest.csv`；使用 `--seed 42 --ratios 0.7 0.1 0.2` 分层划分；CLI 保留 `--external-split` 外部清单入口，本次未提供外部统一清单。 | 有效原图 2,453 张的实际比例为 1,717/2,453＝0.699959、246/2,453＝0.100285、490/2,453＝0.199755（目标 0.7/0.1/0.2）。同源簇总数 2,441，其中多成员簇 12，同源簇在划分中为不可拆分原子，`VAL/TEST` 增强数均为 0。 |
| 仅训练集增强 | 6,868 张 | 每张 TRAIN_ORIG 确定性生成 4 张增强副本（aug_1 水平翻转、aug_2 垂直翻转、aug_3 +15° reflect 旋转并亮度 +10%、aug_4 −15° reflect 旋转并对比度 +10%）。 | 训练原图 1,717 ＋ 增强 6,868 ＝ 8,585 行；`VAL`、`TEST` 各 0 张；清单 2,453＋6,868＝9,321 行。任务书“增强后 12,991”为数据集自带预增强子集的参考数，未与本系统原图相加，也未混入。 |

数据来源：`artifacts/work_data/accounting.json`、`artifacts/work_data/split_manifest.csv`、`artifacts/work_data/excluded_audit.csv`。同源检查准则：pHash64（32×32 灰度 2D DCT-II 的 8×8 低频块、中位数二值化），Hamming ≤ 4 候选对再以 32×32 RGB 像素 MAE ≤ 12.0 复核，然后并查集聚类；这避免了白底玫瑰叶图像被单链误连成大规模假同源簇。

### 2.2　样本记录与特征构建

**（1）划分清单字段（`rose_detect/constants.py::MANIFEST_COLUMNS`）：**

```python
MANIFEST_COLUMNS = [
    "sample_id", "display_id", "parent_orig_id", "rel_image_key",
    "label_id", "label_en", "label_zh", "split", "aug_tag",
    "sha256", "phash64", "homology_group_id",
]
```

**（2）C11 样本记录结构（`c/include/rose_types.h:70-76`）：**

```c
typedef struct {
    uint32_t sample_id; /* globally unique positive sample id */
    uint32_t feat_row;  /* row index in the contiguous feature matrix */
    uint16_t feat_dim;  /* feature dimension (256 / 768 / 64) */
    uint8_t split_id;   /* RoseSplit value */
    int8_t true_label;  /* 0..4; -1 for blind online queries */
} SampleRecord;
```

五类信息的具体落点：唯一编号为 `manifest.sample_id`（C 侧 `SampleRecord.sample_id`）；图像路径为 `manifest.rel_image_key`（仅 Python 侧用于读图，不进入 C 进程）；所属集合为 `manifest.split`（C 侧 `split_id`）；真实类别为 `manifest.label_id`／`SampleRecord.true_label`；特征向量为 `FEATURE_BANK_BIN` 中 `features[feat_row]`，且 `bank.sample_ids[feat_row] == sample_id`。

**（3）顺序表与类别统计数组（`c/include/rose_seqlist.h:14-20`、`c/src/rose_seqlist.c`）：**

```c
#define ROSE_SEQLIST_INIT_CAPACITY 64u

typedef struct {
    SampleRecord *data;
    uint32_t size;
    uint32_t capacity;
    uint32_t class_counts_orig[ROSE_NUM_CLASSES];
    uint32_t class_counts_aug[ROSE_NUM_CLASSES];
} SampleSeqList;
```

- 顺序表以连续数组保存 `SampleRecord`，`sl_init` 初始容量 64，`sl_push` 在容量不足时按 2 倍扩容；`sl_push` 仅在类别合法时分别更新 `class_counts_orig[5]`（TRAIN_ORIG）或 `class_counts_aug[5]`（TRAIN_AUG）计数数组；`sl_find_linear` 用于顺序查找基准，`sl_verify` 复算并校验双计数数组。原始图像路径、文件名只存在于 Python 侧清单 `rel_image_key`，不进入 `SampleRecord`。
- 特征向量独立保存在 `FEATURE_BANK_BIN`：64 字节文件头（`magic="ROSEFEAT"`、`version=2`、`track_id`、`num_samples`、`feat_dim`、`dtype=1`，其余保留），随后是 `uint32 sample_ids[num_samples]`、行连续 `float32 features[num_samples*feat_dim]`、`int8 labels[]`、`uint8 splits[]`。`sample_id` 与特征行通过 bank 的 `sample_ids` 数组关联；例如 sample_id=6 在 9,321 行特征库中的 `row_idx=5`（`artifacts/evidence/trace_one.json` 的 `row_idx=5`）。
- 三轨特征库均为 9,321 行：传统 64 维（`track_id=1`，2,442,166 B）、冻结预训练 768 维（`track_id=2`，28,690,102 B）、微调深度 256 维（`track_id=3`，9,600,694 B）。五项质量审计均为 `passed=true`：行数与清单一致、sample_id 唯一、维度恒等于标称值、零 NaN/Inf、零退化零向量；深度微调轨 `min_norm=1.000000 max_norm=1.000000 unit_range_ok=True`（`artifacts/features/deep_trained/feature_audit_deep_trained.json`）。

| 处理环节 | 实际方法与参数 |
| --- | --- |
| 图像预处理 | 读取图像字节后 EXIF 方向校正、转 RGB；整叶双线性缩放至 224×224，禁用 CenterCrop；送入模型前线性缩放除以 255，并按 ImageNet 均值 `[0.485, 0.456, 0.406]`、标准差 `[0.229, 0.224, 0.225]` 归一化（metadata 的 `preprocess` 字段；代码 `rose_detect/preprocessing.py:54-77`）。 |
| 传统特征 | 64 维确定性纯像素特征，固定顺序拼接：① HSV 颜色直方图 24 维（H 12 bin、S 6 bin、V 6 bin，归一化）；② CIE-Lab 颜色矩与病理指数 14 维（L/a/b 均值、标准差、偏度 9 维；超绿指数均值/标准差 2 维；暗斑像素占比、黄褐病变占比、紫红偏移占比各 1 维）；③ 多尺度旋转不变 GLCM 纹理 10 维（32 级灰度，d=1、3，四方向平均，5 个指标）；④ 旋转不变 Uniform LBP 10 维（P=8、R=1，0–8 均匀模式加第 9 非均匀项）；⑤ Sobel/Laplacian 边缘与虫孔形态 6 维（梯度均值、标准差、90% 分位、强边缘占比、Laplacian 方差、高反差突变占比）。样例 sample_id=6（R00005）的特征行 `row_idx=5`：前 8 维 `[0.0003188775444868952, 0.043207909911870956, 0.2976323366165161, 0.3122807741165161, 0.3444475531578064, 0.0021125636994838715, 0.0, 0.0]`，向量 L2 范数 67.13512351079294，最小值 −6.92211389541626、最大值 60.99485778808594。 |
| 特征标准化 | 仅在 TRAIN（8,585 行）上拟合：先按维度 Z-Score，`eps_std=1e-08`，`zero_variance_dims=0`，零方差维令 `inv_std=0`、输出 0；再做多类 Fisher 加权，`fisher_gamma=0.25`，256 维权重最小 0.4093947777659364、最大 1.8053382159946032、均值 0.9635780090468146；最后 L2 归一化（eps 1e-12）。单图预测与批量评测加载同一 `SCALER_BIN`、调用同一 `rose_scaler_transform_one`（`c/src/rose_scaler.c:285`）；`fit_scaler` 记录 `n_train=8585, num_samples_in_bank=9321, include_aug=1, enable_fisher=1`（`artifacts/validate/validate_summary.json`）。 |
| 训练增强 | 离线确定性增强只对 TRAIN_ORIG：aug_1 水平翻转；aug_2 垂直翻转；aug_3 +15° 反射填充旋转并亮度 +10%；aug_4 −15° 反射填充旋转并对比度 +10%。1,717 张生成 6,868 张，训练/检索库合计 8,585 行；VAL、TEST 增强数均为 0。编码器训练还使用在线随机增强：水平/垂直翻转 p=0.5、旋转 ±25°（reflect）、scale 0.90–1.05、平移 0.03、亮度/对比度 ±0.12、hue ≤ 0.02（仅 TRAIN，`metric_encoder_metadata.json::online_augmentation`）。 |

## 3　数据结构选型与自主实现

本章详细说明两种计入考核的自主实现结构：**结构一 MetricBallTree（环形边界度量球树）** 与 **结构二 TopKMaxHeap（定容大根堆）**。系统另实现 `SampleHashIndex`（拉链法哈希表）和 `ConfusionGraph`（邻接表有向带权混淆图），用于特征库索引和误分拓扑分析，作为补充结构列在下表。

| 结构 | 类别与用途 | 主要源文件 | 本章位置 |
| --- | --- | --- | --- |
| MetricBallTree | 精确高维近邻索引；支持建树、插入/满叶分裂、带剪枝 Top-K 搜索与不变量校验 | `c/src/rose_balltree.c`、`c/include/rose_balltree.h` | 3.1 / 图 S1 |
| TopKMaxHeap | 定容大根堆；维护当前 Top-K 最差距离 τ，驱动球树剪枝；等距优先小 `sample_id` | `c/src/rose_heap.c`、`c/include/rose_heap.h` | 3.2 / 图 S2 |
| SampleHashIndex | `sample_id → row_idx` 平均 O(1) 索引；支持注入测试哈希函数、冲突链与扩容 | `c/src/rose_hash.c`、`c/include/rose_hash.h` | 3.3 / 5.3 |
| ConfusionGraph | 以 5 类为顶点、误分数为边权的邻接表有向图；BFS/DFS/双向互混对分析 | `c/src/rose_graph.c`、`c/include/rose_graph.h` | 6.3 |

### 3.1　结构一　MetricBallTree（环形边界度量球树）

| 报告要点 | 本组实现 |
| --- | --- |
| 选型与替代方案 | 数据规模：训练/检索库 n＝8,585，维度 d＝256，查询 Q＝490，最终 K＝1，叶容量 L＝16（参数可调）；VAL 网格中的候选 K 为 1、3、5、7、9、11、15。关键操作是在单位超球面嵌入上精确找 Top-K。选择 MetricBallTree 的依据：高维 KD-Tree 每层只按单一坐标切分，d＝256 时超平面几乎都与查询球相交而退化；线性扫描每查询必须计算 n 次 256 维距离（实测 490 次查询共 4,206,650 次）；HNSW/IVF-PQ 等近似索引无法满足本实验 100% 精确等价门禁。MetricBallTree 同时使用外包半径、内空心半径和叶内点半径做精确下界剪枝，实测平均距离计算由 8,585 降到 703.36 次/查询，整棵剪枝率 23.23%。 |
| 存储表示 | `BallNode` 字段：`node_id`（结点池下标）、`left_child`/`right_child`（叶为 −1）、`start_idx`（在 `perm`/重排特征中的起始行）、`count`（子树样本数）、`center_offset`（质心池偏移，等于 node_id×dim）、`radius_max`（外包半径）、`radius_min`（内空心半径）、`depth`（根为 0）、`is_leaf`。`MetricBallTree` 字段：`nodes`、`node_count`、`node_capacity`、`centers_pool`、`perm`、`sample_ids`、`labels`、`reordered_feats`、`point_radii`、`n_samples`、`sample_capacity`、`dim`、`leaf_size`。必须保持三条不变量：① 左右子树连续覆盖父区间，`left.start_idx == u.start_idx`、`right.start_idx == left.start_idx + left.count`、`left.count + right.count == u.count`；② 对子树任一 p，`radius_min − 1e-12 ≤ d(p, center) ≤ radius_max + 1e-12`；③ 叶结点 `1 ≤ count ≤ leaf_size`，仅当 `count ≤ leaf_size` 或 `r_max ≤ 1e-12` 时停止分裂。 |
| 核心操作 | `bt_build(tree, feats, sample_ids, labels, n_samples, dim, leaf_size) -> RoseStatus`（`c/src/rose_balltree.c:289`）：加载 TRAIN 行后构建，内部递归 `bt_build_node`（`:142`）求质心、内外半径、最远点 p1、距 p1 最远的 p2，并按 `d(x,p1) ≤ d(x,p2)` 双指针就地划分；`bt_split_leaf`（`:388`）与 `bt_insert`（`:529`）：动态插入时维护祖先半径/count、叶尾插入并触发满叶分裂；`bt_knn_search_traced(tree, query, k, heap, ops, trace)`（`:728`）及静态 `bt_search_node`（`:637`）：每次预测调用，采用双边下界、近子优先、叶内反三角剪枝、调用唯一距离核 `rose_l2_distance` 并入堆；`bt_verify_invariants`（`:827`）与 `bt_dump_state_json`（`:871`）：测试和不变量/证据快照。调用时机：建树在 `rose_engine_ensure_balltree`（`c/src/rose_engine.c:266`）首次需要时完成；每次查询在 `rose_engine_predict_vector_traced` 的 `RETRIEVAL_BALLTREE_HEAP` 分支（`c/src/rose_engine.c:562-572`）调用；`test-ds` 负责单元测试与 S1 快照。 |
| 复杂度 | 设 n 为训练样本数、d 为维度、K 为近邻数、L 为叶容量、H 为树高、M 为结点数（平衡时约 2⌈n/L⌉−1，最坏不超过 2n−1）。建树期望 O(n·d·log(n/L))，最坏 O(n²·d)（极端不平衡划分）；查询在聚团和剪枝理想时 O(d·log(n/L)＋L·d＋K·log K)，无剪枝最坏 O((M＋n)·d＋n·log K)；额外空间 O(M·d＋n·d＋n＋K)，含质心池、重排特征、置换/编号/标签/点半径和查询临时向量。实测 256 维、8,585 行：索引元数据 4,571,216 B，按叶重排特征 16,777,216 B，球树总额外空间 21,348,432 B，建索引中位 97.4552999958396 ms。 |

**关键伪代码（与 `bt_search_node` 的 637–725 行一致）：**

```text
BT_SEARCH(node, q):
  nodes_visited++
  if heap.size == heap.capacity:
      tau = heap_top_dist(heap)
      lb = max(0, d(q, center[node]) - radius_max[node],
                   radius_min[node] - d(q, center[node]))
      if lb > tau + 1e-12:
          nodes_pruned++
          trace(node, "PRUNED_SUBTREE", lb, tau)
          return
  else:
      tau = -1.0

  if node.is_leaf:
      ann = 0
      for i in [start_idx, start_idx + count):
          if heap.size == heap.capacity and
             abs(d(q, center[node]) - point_radii[i]) > heap_top_dist(heap) + 1e-12:
              points_pruned_annular++
              ann++
              continue
          d = rose_l2_distance(q, reordered_feats[i])
          heap_offer(heap, HeapItem(sample_ids[i], labels[i], d))
      trace(node, "LEAF_EVAL", annular_pruned=ann)
      return

  dl = dist_to_center(q, left child); dr = dist_to_center(q, right child)
  if dl <= dr: visit left first; then right
  else:        visit right first; then left
```

**一组输入的说明（图 S1 对应的操作）：** 初始有 6 个二维点、`leaf_size=2`，根结点 0 的成员为 `[3,2,1,4,6,5]`，其中结点 4 是含 `[2,1]` 的叶结点。插入 sample_id=7 后，树由 7 个结点变为 9 个结点：结点 4 由叶变为内部结点，原叶中的 7 单独成为叶结点 7，样本 1、2 成为叶结点 8；根结点成员增加 7，`count` 由 6 变为 7。操作前后 `invariants_ok=true`，详细对照见 3.4 节。

### 3.2　结构二　TopKMaxHeap（定容大根堆）

| 报告要点 | 本组实现 |
| --- | --- |
| 选型与替代方案 | 数据规模：每次查询面对 8,585 条训练向量，需维护容量 K 的最小若干距离。VAL 网格 K 最大 15，最终 K*=1。选择定容大根堆：新候选只在优于堆顶时替换并下沉，维护 O(log K)、未替换 O(1)，堆顶即当前第 K 小距离 τ，能立即回传给球树收紧剪枝。替代方案：完整排序（辅助实验 B 中位 793.028 ms，对比堆 425.139 ms，比较次数 46,900,592 对 4,331,600）；有序数组插入（每次 O(K) 搬移）；标准库优先队列（不符合全部核心结构自行编写的约束）。 |
| 存储表示 | `HeapItem`：`sample_id`（等距破平键）、`row_idx`、`label`（0–4）、`dist`（真实欧氏距离）。`TopKMaxHeap`：`items`（0 起始的完全二叉树数组）、`size`（0≤size≤capacity）、`capacity`（固定为 K）。不变量：对任意 i≥1，父结点 `(i-1)/2` 不优于子结点；“更差”的严格全序为 `heap_item_worse(a,b)`：若 `abs(a.dist−b.dist) > 1e-12` 则距离大者更差；否则 `sample_id` 大者更差（即等距保留较小 sample_id）。数组中 0 号元素是当前最差（最大键）元素。 |
| 核心操作 | `heap_init(h,k)`/`heap_free`/`heap_reset`（`c/src/rose_heap.c:9-38`）：创建/销毁容量 K 的堆，`k==0` 返回 `ROSE_ERR_INVALID_ARG`；`heap_item_worse`（`:40`）与 `heap_item_better`（`:58`）：带 `ops->comparisons` 计数的全序比较；`heap_sift_up`（`:62`）/`heap_sift_down`（`:82`）：迭代上浮/下沉，栈空间 O(1)；`heap_offer(h,item,ops)`（`:113`）：未满则尾插上浮，满时仅在堆顶比新元素更差时替换下沉，返回 1/0/错误码；`heap_top_dist`（`:141`）：返回 τ，空堆返回 0；`heap_extract_sorted`（`:148`）：非破坏性复制并弹顶到尾部，输出按（距离升序，sample_id 升序）的 Top-K；`heap_verify_invariant`（`:180`）、`heap_dump_state_json`（`:204`）：不变量和 S2 状态。调用时机：`heap_offer` 在 `bt_search_node` 叶循环（`c/src/rose_balltree.c:698`）或线性扫描（`c/src/rose_engine.c:549`）中逐个候选调用；`heap_top_dist` 在球树下界判断（`c/src/rose_balltree.c:658`）和叶内反三角剪枝（`:683`）中调用；`heap_extract_sorted` 在检索完成后调用（`c/src/rose_engine.c:605`）。 |
| 复杂度 | 设 K 为堆容量、N 为候选数。`heap_offer`：未满上浮最坏 O(log K)，满且拒绝 O(1)，满且替换 O(log K)；堆顶查询 O(1)；`heap_extract_sorted` O(K·log K)；空间 O(K·sizeof(HeapItem))。实测 K=3 时 `extra_bytes=72`（3×24 B），K=1 时查询阶段堆与临时空间合计 `query_stack_heap_bytes=1072` B（两个 K 长 HeapItem 与 256 个 float 临时向量）。 |

**关键伪代码（与 `heap_offer` 的 113–139 行一致）：**

```text
HEAP_OFFER(heap, item):
  if heap.size < heap.capacity:
      heap.items[heap.size] = item
      heap.size++
      swaps_or_moves++
      sift_up(heap, heap.size - 1)
      return 1
  if heap_item_worse(heap.items[0], item):      # 堆顶比新元素更差
      heap.items[0] = item
      swaps_or_moves++
      sift_down(heap, 0)
      return 1
  return 0
```

**一组输入的说明（与图 S2、`test-ae` 一致）：** K=3，依次输入 A(1001, 4.0)、B(1002, 2.0)、C(1003, 1.0) 后，层序数组为 `[A:4.0, B:2.0, C:1.0]`。输入 D(1004, 1.0) 时，D 优于堆顶 A，替换根后与更差孩子 B 交换，数组变为 `[B:2.0, D:1.0, C:1.0]`。输入 E(1005, 2.0) 时，E 与堆顶 B 等距但 sample_id 更大，`heap_item_worse(E,B)` 判定 E 更差，拒绝，数组不变。

### 3.3　结构测试记录

测试命令：`build\rose_engine.exe test-ds`；结果 `exit 0`，`{"total":34,"passed":34,"failed":0}`（`artifacts/evidence/c11_test_ds.json`）。

| 结构 | 测试场景 | 输入与预期 | 实际输出 | 结论 |
| --- | --- | --- | --- | --- |
| MetricBallTree | 正常操作：二维聚团 Top-K | `bt_2d_clustered_topk_equivalence`：n=160、dim=2、leaf=4，20 个查询、K∈{1,3,5,10,100}，与线性扫描逐一核对；预期完全一致且不变量为 1。 | `n=160 dim=2 leaf=4 nodes=111; 20 queries x K{1,3,5,10,100} exact match; invariants=1` | 通过 |
| MetricBallTree | 正常操作：动态插入与满叶分裂 | `bt_insert_and_leaf_split`：leaf_size=2，插入 3 个点；预期结点数由 7 增至 9、不变量成立、5 个查询与线性扫描一致。 | `leaf_size=2; inserted 3 points; nodes 7 -> 9; invariants=1; KNN matches linear for 5 queries` | 通过 |
| MetricBallTree | 边界或冲突：临界球面不误剪 | `bt_boundary_within_dist_eps_not_mispruned`：query=(0,0), K=1，两个候选距离分别为 1.0（id2）和 1.0−5e-13（id1）；预期球树仍应选中更近的 id1，不能把临界差值误判为可剪枝。 | `query=(0,0), K=1; candidates d=1.0 (id2) vs d=1.0-5e-13 (id1); balltree pred id=1 d=1.000000000000000 equals linear` | 通过 |
| MetricBallTree | 边界或冲突：空输入、零展布、K>N | `bt_empty_and_invalid_args` 与 `bt_degenerate_zero_spread_and_k_gt_n`：n=0 应返回 `ROSE_ERR_EMPTY_INDEX`、dim=0 应返回 `ROSE_ERR_INVALID_ARG`；20 个重合点（r_max=0）应建单叶且不无限递归；K=5 全为 0，K=100 应截断为 20。 | `n=0 -> ROSE_ERR_EMPTY_INDEX; dim=0 -> ROSE_ERR_INVALID_ARG`；`20 coincident points -> single leaf (count=20 > leaf_size allowed for r_max=0); K=5 all d=0; K=100 truncates to 20` | 通过 |
| TopKMaxHeap | 正常操作：任务书 A–E 样例 | `heap_ae_standard_edist2_k3_and_k1`：K=3 每轮堆数组与手算表一致；排序近邻应为 C(1003,1)、D(1004,1)、B(1002,2)，预测 `1 霜霉病`；K=1 预测 `3 健康叶`。 | `K=3 heap round arrays match hand table; sorted C(1003,1),D(1004,1),B(1002,2) -> 1 霜霉病; K=1 -> 3 健康叶` | 通过 |
| TopKMaxHeap | 边界或冲突：e-dist=1.5 等距破平 | `heap_ae_variant_edist1_5_tie_break`：E 距离改为 1.5 后应替换 B；三类各 1 票，dist_sum 分别为 1.5、1.0、1.0；按类别号较小者选 1，tie_break_level=3。 | `E(1.5) replaces B; votes 0/1/3 each 1; dist_sum 1.5/1.0/1.0 -> label 1 (smaller id), level=3` | 通过 |
| TopKMaxHeap | 正常操作：等距排序与导出 | `heap_tie_order_and_extract_sorted`：K=0 拒绝；等距时保留较小 id `[3,4,5]`；导出按距离升序且不变量成立。 | `K=0 rejected; equal-dist keeps smaller ids [3,4,5]; sorted export asc; invariant ok` | 通过 |
| TopKMaxHeap | 正常操作：与归并排序等价 | `heap_vs_merge_sort_equivalence_with_ties`：200 个含大量等距的元素，K∈{1,5,50,200} 时堆与完整归并排序输出顺序完全一致。 | `200 items with many equal distances; K in {1,5,50,200}: identical order (dist, sample_id)` | 通过 |
| SampleHashIndex | 边界或冲突：注入常值哈希冲突链 | `hash_injected_const_collision_chain`：注入常值哈希函数，预期 3 个键落在同一桶并可全部查回。 | `const_hash: bucket_count=8 collision_count=2 max_chain_len=3` | 通过 |

补充测试证据：`bt_256d_clustered_topk_equivalence`（n=300, dim=256, leaf=8, nodes=115, 10 个查询 K=5 全部精确一致，invariants=1）；`hash_delete_head_middle_tail_missing`（从注入链中删除头/中/尾与不存在键后剩余查找正确）；`hash_rehash_growth_all_hits`（4 桶扩至 32 桶，20 个键全部命中）；`cg_bidirectional_cycle_terminates_and_mutual_pair`（双向环 DFS 正常终止并检出互混对）。全部测试详情见 `artifacts/evidence/c11_test_ds.json`。

### 3.4　结构图与操作前后对照

#### 图 S1　MetricBallTree 插入与满叶分裂　　记录人〔请填写〕

![图 S1　MetricBallTree 插入前后状态对比（leaf_size=2，n_samples 6→7，展示 7/9 结点）](../artifacts/evidence/figS1_balltree_state.png)

| 项目 | 操作前 | 操作后 | 变化位置 |
| --- | --- | --- | --- |
| `n_samples` / `node_count` | 6 / 7 | 7 / 9 | 新增 sample_id=7，新增结点 7、8 |
| 根结点 0 | `count=6`，成员 `[3,2,1,4,6,5]` | `count=7`，成员 `[3,7,1,2,4,6,5]` | 成员增加 7，`count` 6→7 |
| 结点 1 | `count=3`，`radius_min=1.3399834556392536`，`radius_max=3.1673683036586953` | `count=4`，`radius_min=0.9480974998137746`，`radius_max=3.1673683036586953` | 子样本范围扩大；右子结点 4 由叶结点变为内部结点（其下新增结点 7、8），左子结点 3 不变 |
| 结点 4 | 叶结点，`count=2`，成员 `[2,1]`，`radius_min=radius_max=0.26925824091014045` | 内部结点，`count=3`，成员 `[7,1,2]`，`radius_min=0.26925824091014045`，`radius_max=1.967866864733941` | 满叶分裂，出现新结点 7（sample 7）和 8（samples 1,2） |
| 不变量 / 额外空间 | `invariants_ok=true`；`extra_meta_bytes=2400`、`extra_total_bytes=2528` | `invariants_ok=true`；`extra_meta_bytes=2400`、`extra_total_bytes=2528` | 不变量保持 |

输入与关键步骤：二维 6 点、`leaf_size=2`；插入样本 7 时沿树进入结点 4 的满叶，触发 `bt_split_leaf`。源文件及函数：`c/src/rose_balltree.c` 的 `bt_insert`（529 行）、`bt_split_leaf`（388 行）；不变量由 `bt_verify_invariants`（827 行）校验。对应 3.3 节测试 `bt_insert_and_leaf_split`。图中红色高亮为变化结点，所有结点编号、`[start,count)`、`r_min–r_max` 和成员编号均直接来自 `artifacts/evidence/c11_test_ds.json` 的 `snapshots.s1_balltree_before/after_insert`。

#### 图 S2　TopKMaxHeap 满堆替换下沉与等距拒绝　　记录人〔请填写〕

![图 S2　TopKMaxHeap 满堆替换下沉与等距拒绝对照（K=3，A–E 样例）](../artifacts/evidence/figS2_heap_state.png)

| 项目 | 操作前（输入 D 前） | 操作后（D 替换并下沉后） | 变化位置 |
| --- | --- | --- | --- |
| 堆数组（层序） | `[0] A/1001/0:4.0`、`[1] B/1002/1:2.0`、`[2] C/1003/3:1.0` | `[0] B/1002/1:2.0`、`[1] D/1004/1:1.0`、`[2] C/1003/3:1.0` | D 替换根 A，再与更差孩子 B 交换（数组 0、1 互换） |
| `size` / `capacity` / 不变量 | 3 / 3 / `invariant_ok=true` | 3 / 3 / `invariant_ok=true` | 堆容量不变，堆顶距离由 4.0 收紧到 2.0 |
| `extra_bytes` | 72 | 72 | K×sizeof(HeapItem)=3×24 B |
| 随后输入 E（1005，距离 2.0） | — | 拒绝；数组保持 `[B:2.0, D:1.0, C:1.0]` | 与堆顶 B 等距但 sample_id 1005>1002，`heap_item_worse` 判为更差 |

输入与关键步骤：A–E 五点的 `test-ae` 样例，K=3；D 的距离 1.0 小于堆顶 A 的 4.0，进入替换分支；E 的距离 2.0 与堆顶 B 相等但编号更大，被拒绝。源文件及函数：`c/src/rose_heap.c` 的 `heap_offer`（113 行）、`heap_sift_down`（82 行）、`heap_item_worse`（40 行）；S2 快照由 `heap_dump_state_json`（204 行）导出。对应 3.3 节测试 `heap_ae_standard_edist2_k3_and_k1` 与 `heap_ae_variant_edist1_5_tie_break`。

## 4　核心算法设计与验证　／　方案三

**深度视觉特征提取与数据结构优化（创新型）**

### 4.1　视觉模型与特征库

| 配置项 | 填写实际配置 |
| --- | --- |
| 模型及权重 | 骨干为 `torchvision.models.convnext_tiny`，使用官方 `ConvNeXt_Tiny_Weights.IMAGENET1K_V1` 预训练权重，缓存文件 `convnext_tiny-983f1562.pth`（114,419,221 B，SHA-256 `983f1562536e84ff750a1576fb08e54de751dbf2e17c0d8a4a13704341fdcd3d`），来源 torchvision/PyTorch。训练后去头权重为 `artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt`（108.19 MB），checkpoint SHA-256 `0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a`，state_dict SHA-256 `fd1d283e4d76299277bd9a9a4d4c001fbfa9acfefa3b504d32eb1a2cd00fd70a`。全程推理模式（`torch.inference_mode()`），不使用任何分类层输出。 |
| 预处理与提取层 | 预处理：字节→EXIF 校正→RGB→整叶双线性缩放 224×224（禁用 CenterCrop）→除以 255→按 ImageNet 均值 `[0.485,0.456,0.406]`、标准差 `[0.229,0.224,0.225]` 归一化。骨干特征层：`features`→`avgpool`→`top_norm`，输出 768 维（`backbone_dim=768`）。Projection Neck：`Linear(768→512)`→`LayerNorm`→`GELU`→`Dropout(0.2)`（推理关闭）→`Linear(512→256)`→L2 归一化，输出 256 维单位超球面向量。模型总参数 28,346,208（骨干 27,820,128＋投影颈 526,080）；训练目标为类均衡 ArcFace（s=30.0、m=0.30 rad、α_c∝N_c^-0.5）＋0.3×SupCon（τ=0.10）；best epoch=8，best VAL 余弦近邻准确率 0.9959349632263184，checkpoint 创建时间 `2026-12-28T18:03:05.393008+00:00`（`metric_encoder_metadata.json`）。冻结对照为同一 ConvNeXt-Tiny 的 768 维 `avgpool` 特征（未微调），微调主轨为 256 维去头嵌入。 |
| 离线或在线提取 | 离线：`python -B -m rose_detect extract-features ... --track all` 生成三轨 `FEATURE_BANK_BIN`，每轨 9,321 行。微调主轨文件 `artifacts/features/deep_trained/features_deep_trained256.bin`（9,600,694 B，`track_id=3`，`feat_dim=256`）；冻结对照 28,690,102 B（`track_id=2`，768 维）；传统轨 2,442,166 B（`track_id=1`，64 维）。关联方式：清单行有 `sample_id`，bank 文件头之后依次存 `sample_ids[num_samples]` 与行连续 `float32 features[num_samples*256]`，引擎通过 `sample_ids` 查找到对应特征行；例如 sample_id=6 对应行号 5（在线单图时 `row_idx=null`，改由临时 `QUERY_VEC_BIN` 传入向量）。路径由 Python 清单管理，`FEATURE_BANK_BIN` 与预测引擎不读取路径。在线：解码后提取 256 维向量，写 `QUERY_VEC_BIN`（16 字节头 `ROSEQRY1`＋float32[256]）调用 `rose_engine predict-one`。 |
| 特征质量检查 | 三轨均通过五项审计：行数 9,321 与清单一致、sample_id 唯一 9,321、维度等于标称值（64/768/256）、NaN=0、Inf=0、无零范数行；微调主轨 `min_norm=1.000000 max_norm=1.000000 unit_range_ok=True`（`feature_audit_deep_trained.json`）。去头审计：186 个 state_dict 键全部为 `backbone.*`/`top_norm.*`/`neck.*`，`violations=[]`、`violating_tensors=[]`、`forbidden_modules=[]`、`metadata_contains_tensor=false`、`passed=true`（`head_strip_audit.json`）。发现异常时直接报错而不静默修正；本次无缺失、重复或维度不一致的行。 |

### 4.2　自主分类与验证选参

**自编分类器的关键步骤（从一张图的特征向量到类别）：**

1. 输入查询向量 `q∈R²⁵⁶`，先经仅由 TRAIN 拟合的 `FeatureScaler` 做 Z-Score、Fisher 加权和 L2 归一化（`c/src/rose_scaler.c:285`）。
2. 用 `TopKMaxHeap` 维护 Top-K：距离为真实欧氏距离 `d_r = sqrt(Σ_j (x_j−q_j)²)`，由唯一距离核 `rose_l2_distance` 计算（`c/src/rose_scaler.c:40`）；等距（差 ≤1e-12）时较小 `sample_id` 优先；令 `k_eff = min(K, n_train)`。
3. 对有序近邻集执行 FW-KkNN 投票（`c/src/rose_engine.c:322-396`）：
   - 类先验：`π_c = (N_train / (5·N_train,c))^β`，其中 `N_train=8585`，`N_train,c` 为该类训练样本数（含 5× 增强；`[1170,1105,2495,2335,1480]`）。`β=0` 时 `π_c=1`。
   - 加权得分：`score[c] = Σ_{r: y_r=c} π_c / (d_r² + 10⁻⁶)`；同时累计 `votes[c]` 与真实开方距离和 `dist_sum[c] = Σ d_r`（不是平方和）。
   - 生产 FW-KkNN 的三级破平：先取 `score` 最大（容差 1e-12），再取 `dist_sum` 最小，再取类别编号较小者；`tie_break_level` 分别记为 1、2、3。
   - 任务书 A–E 手算所用的等权模式 `rose_classify_equal_vote`（`:398`）按“票数最大→类内距离和最小→类别号最小”破平，确保与任务书示例逐项对照。

| 项目 | 实际配置与结果 |
| --- | --- |
| 验证集与训练库 | VAL 为 246 张无增强原图；检索库为 TRAIN 8,585 行（1,717 原图＋6,868 增强）；标准化仅在 TRAIN 上拟合。TEST（490 张）不参与选参。 |
| 候选参数网格 | `K∈{1,3,5,7,9,11,15}` × `β∈{0.0,0.5}`，共 14 组（`selection_table.json`）。 |
| 验证集结果 | 14 组全部为 `245/246`，准确率 `0.9959349593495935`，宏平均召回率 `0.9941176470588236`；各类召回率 `[0.9705882352941176, 1, 1, 1, 1]`，各类支持数 `[34, 32, 71, 67, 42]`。 |
| 最终选择 | 按“VAL 准确率最大 → macro-recall 最大 → K 较小 → β 较小”的规则，锁定 **K*=1，β*=0.0**；VAL 准确率 `0.995935`、宏平均召回率 `0.994118`。 |
| 逐样本判决示例 | R00005（sample_id=6，真实 0 黑斑病）：Top-1 为 sample_id=22（class 0），距离 `0.010224860657728131`，`score=[9474.38253006709,0,0,0,0]`、`votes=[1,0,0,0,0]`，预测 `0 黑斑病`。 |
| 不使用预训练分类输出 | 编码器导出前永久剥离临时 ArcFace 分类头；`rose_engine` 只接收 256 维向量并基于自编 TopKMaxHeap/MetricBallTree 与 FW-KkNN 判决，没有加载或调用 ImageNet 1000 类或 5 类分类层。 |

### 4.3　实验一：传统特征与深度特征

固定同一 TRAIN(5×)/VAL/TEST 划分、同一 C11 `FeatureScaler`（仅 TRAIN 拟合 Z-Score＋Fisher γ=0.25＋L2）与同一 FW-KkNN 参数 K=1、β=0.0，只改变输入特征。

| 特征 | 维度 | 分类器参数 | 参评数 | 正确数 | 准确率 |
| --- | --- | --- | --- | --- | --- |
| 传统（traditional，5× 训练库） | 64 | K=1，β=0.0，BallTree+Heap，leaf=16 | 490 | 450 | 91.8367%（450/490） |
| 深度（deep_trained，5× 训练库） | 256 | K=1，β=0.0，BallTree+Heap，leaf=16 | 490 | 489 | 99.7959%（489/490） |

补充对照（同一分类器与划分）：冻结预训练 ConvNeXt-Tiny 768 维为 481/490＝98.1633%（宏平均召回率 0.9785358919687278）；deep_trained 仅原图检索库（无 5× 增强）为 489/490＝99.7959%。逐样本翻转表统计：传统错→深度对 40 张，传统对→深度错 1 张，两者都对 449 张，两者都错 0 张（`artifacts/exp1/exp1_summary.json`、`artifacts/exp1/exp1_flip_table.csv`）。

![实验一各特征轨道准确率与宏平均召回率对比](../artifacts/evidence/fig_exp1_accuracy.png)

**另一组特征的混淆矩阵（传统 64 维，行＝真实、列＝预测，单位：张）：**

| 真实／预测 | 0 黑斑病 | 1 霜霉病 | 2 干叶 | 3 健康叶 | 4 虫孔 | 行合计 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 黑斑病 | 58 | 4 | 0 | 5 | 0 | 67 |
| 1 霜霉病 | 2 | 61 | 0 | 0 | 0 | 63 |
| 2 干叶 | 0 | 0 | 141 | 1 | 0 | 142 |
| 3 健康叶 | 6 | 0 | 0 | 121 | 7 | 134 |
| 4 虫孔 | 1 | 0 | 2 | 12 | 69 | 84 |
| 列合计 | 67 | 65 | 143 | 139 | 76 | 490 |

与第 6 章 256 维深度特征矩阵逐类对照：传统 64 维的正确数对角为 `[58,61,141,121,69]`，深度为 `[67,63,142,134,83]`；传统特征的主要混淆集中在健康叶→虫孔 7 张、健康叶→黑斑病 6 张、虫孔→健康叶 12 张。

- **发生变化的一个样本：R00060（sample_id=61，真实 0 黑斑病）**。传统 64 维预测为 3 健康叶，Top-1 邻居 1601、距离 `0.434919310509639`；深度 256 维预测为 0 黑斑病，Top-1 邻居 303、距离 `0.026054569151829576`（`artifacts/exp1/traditional/pred_test.csv`、`artifacts/exp1/deep_trained/pred_test.csv`）。可观察图像事实：该原图主体仍为绿色，叶面散布多处深褐色小病斑，部分带黄晕；传统直方图/纹理特征将其拉向健康叶，而经过 ArcFace+SupCon 微调的度量空间把它拉到黑斑病类样本 303 附近（距离 0.0261），因此由错变对。这是 40 张“传统错→深度对”之一。
- **保持不变的一个样本：R00005（sample_id=6，真实 0 黑斑病）**。两种特征都预测正确（0 黑斑病），但 Top-1 距离由传统的 `0.33511627693597745`（邻居 29）降为深度的 `0.010224863014185685`（邻居 22，离线 exp1；在线单图为 `0.010224860657728131`），说明微调后类内距离显著收紧，而预测类别保持不变。
- **唯一的反向变化：R02422（sample_id=2423，真实 4 虫孔）**。传统 64 维预测正确（4 虫孔，Top-1 邻居 2192、距离 `0.38294873454969136`），深度 256 维误判为 3 健康叶（Top-1 邻居 7852、距离 `0.043463871116496085`）；这是翻转统计中唯一的“传统对→深度错”样本，详见 6.3 节。

### 4.4　算法流程图与逐步核验（所选方案填写）

| 只选本组一行 | 图 A1 应画出哪些步骤 | 建议抽查的分支 |
| --- | --- | --- |
| 方案三 | 图像编号/查询向量读取、256 维向量标准化、MetricBallTree 遍历与剪枝、TopKMaxHeap 维护、FW-KkNN 投票与三级破平。 | 保持向量不变，切换等价检索方法，结果应否变化？——不应变化，`verify-equiv` 490 张 0 差异，单图 `--compare-modes` 为 `PASS (0 diffs)`。 |

#### 图 A1　TopKMaxHeap 与 FW-KkNN 分支流程（步骤 01–04）　　作者〔请填写〕　　日期〔请填写〕

![图 A1　TopKMaxHeap 与 FW-KkNN 分支流程（步骤 01–04）](../artifacts/evidence/figA1_ae_flow.png)

图 A1 的分支、循环与退出条件：

- **01 输入查询样本**：向量来自 `QUERY_VEC_BIN`（在线 `float[256]`）或 bank 行（批量为 `sample_id → row_idx`）。
- **02 遍历训练样本并计算欧氏距离**：线性模式循环 `i=0..n_train−1`；球树模式递归 `bt_search_node`，对非叶结点选择较近子球先访问，对叶结点逐点计算。循环退出条件分别为“所有训练样本处理完”和“叶内 `i == start_idx + count`”。
- **03 堆满？** 若未满（`size < capacity`）：尾插后 `sift_up`；若已满：比较新元素与堆顶，只有新元素严格更优（`heap_item_worse(root, item)` 为真）才替换堆顶并 `sift_down`，否则丢弃并继续下一个候选。球树在 `lb > τ + 1e-12` 时整棵剪枝（`PRUNED_SUBTREE`），在叶内 `abs(d(q,c)−r_p) > τ + 1e-12` 时跳过该点（计入 `points_pruned_annular`）。
- **04 遍历结束汇总**：`heap_extract_sorted` 导出按（距离升序，sample_id 升序）的 Top-K；计算 `score`、`votes`、`dist_sum`；按 `score→dist_sum→较小类别号` 选出 `pred_label`，再由 `label_cn` 输出中文名。
- 图 A1 右下角 `e-dist=1.5` 小框显示“(未提供)”，是绘图输入 JSON 未包含该变体字段所致；直接运行 `build\rose_engine.exe test-ae --e-dist 2.0 --trace` 得到的真实变体结果为 `pred_label=1`、`pred_zh=霜霉病`、`tie_break_level=3`（见 3.3 节与 `artifacts/evidence/c11_test_ae.json`），此处以真实运行值为准。

#### 表 A2　同一输入的手算与程序跟踪

样本／输入　R00005（sample_id=6，测试集，真实 0 黑斑病；在线单图从像素提取的 256 维向量写入 `QUERY_VEC_BIN`）　　参数　K=1，β=0.0，mode=balltree，leaf_size=16　　代码版本或文件日期　`rose_engine` 1.0.0，协议 `ROSE_ENGINE_JSON_V1`，2026-12-29 构建；追踪文件 `artifacts/predict_one/trace_one.json`（192 步）

| 步骤 | 函数及关键变量 | 手算或预期值 | 运行实测值 | 分支及原因 |
| --- | --- | --- | --- | --- |
| 01 | `rose_detect.predict.predict_one` → `write_query_vec` → `rose_engine trace-one` 的 `cmd_trace_one`；`step/action` | 读取 256 个 float32；在线模式没有 sample_id/row_idx；应输出 `QUERY_VEC_READ` | `step="01"`, `phase="lookup"`, `action="QUERY_VEC_READ"`, `sample_id=0`, `row_idx=null`, `split="ONLINE"`, `true_label=null`, message=`Step 01: 读取 QUERY_VEC_BIN 纯向量，feat_dim=256 校验通过` | 分支：`--query-bin` 在线输入，不做哈希查表；向量长度等于 256，校验通过 |
| 02 | `rose_scaler_transform_one`（`c/src/rose_scaler.c:285`）；`raw_first4`、`scaled_first4` | 先 Z-Score，再乘 Fisher 权重，最后 L2；预期缩放后范数等于 1 | `raw_first4=[0.002356999320909381,-0.06910698860883713,-0.08860237896442413,0.07700265944004059]`；`scaled_first4=[0.01202843151986599,-0.0652388483285904,-0.06546211987733841,0.05509469285607338]`；`scaled_norm=1` | 非零方差、Fisher 已启用，归一化后范数为 1 |
| 03 | `bt_search_node`（`c/src/rose_balltree.c:637`）；根 `node_id=0`, `center_dist`, `lower_bound`, `tau` | 根结点 n=8585；此时堆为空（`size=0<capacity=1`），应禁用剪枝（`tau=-1`），访问较近子球 | `center_dist=1.0017344170738063`, `lower_bound=0`, `tau=-1`, `action="VISIT_LEFT_FIRST"`, `count=8585`, `is_leaf=false` | 堆未满，`heap_full=false`，`tau=-1`，不会进入 `lb > tau+1e-12` 的剪枝分支 |
| 04 | `bt_search_node`；路径结点 79、82、84 等；`action=VISIT_RIGHT_FIRST` | 每个内部结点分别计算左右子球质心距离，沿更近者先下探；空堆阶段 `tau` 仍为 −1 | 例如 step 07：`node_id=79`, `center_dist=0.026748608489520553`, `lower_bound=0`, `tau=-1`, `action="VISIT_RIGHT_FIRST"` | 子球中心比较决定先右后左（`dr < dl`），继续下探直到叶结点 |
| 05 | `bt_search_node` 的叶循环（`:677-699`）→ `rose_l2_distance` → `heap_offer`；`node_id=336` | 首个叶含 16 点；K=1 时每算一个距离就与堆顶比较，最终堆中保留该叶内最小距离；叶处理结束后 τ 应等于当前最近距离 | step 23：`node_id=336`, `count=16`, `is_leaf=true`, `tau=-1`, `action="LEAF_EVAL"`, `annular_pruned=0`；紧随的 step 24 已显示 `tau=0.010224860657728131` | 叶内逐点计算距离；当堆满后 `heap_offer` 仅在 `heap_item_worse(root,item)` 为真时替换根并下沉，因此 τ 被更新为 `0.010224860657728131` |
| 06 | `bt_search_node` 的整棵剪枝判断（`:648-668`）；`node_id=335` | 计算 `lb=max(0, d(q,c)−r_max, r_min−d(q,c))`；`lb ≤ τ+1e-12` 时不能剪枝，应访问 | step 24：`node_id=335`, `center_dist=0.020922366214987106`, `lower_bound=0.008046295353921809`, `tau=0.010224860657728131`, `count=3`, `action="LEAF_EVAL"` | 0.008046295353921809 ≤ 0.010224860657728131＋1e-12，无法证明该叶不可能更近，继续叶内检查 |
| 07 | `bt_search_node` 的叶内反三角剪枝（`:677-690`）；`node_id=333`, `annular_pruned` | 对叶内每个点 p，若 `abs(d(q,c)−r_p) > τ+1e-12` 则跳过；计数应递增 | step 25：`node_id=333`, `count=5`, `tau=0.010224860657728131`, `action="LEAF_EVAL"`, `annular_pruned=2` | 有 2 个点的环形半径区间与当前查询球不相交，计入 `points_pruned_annular` 并跳过距离计算 |
| 08 | `bt_search_node` 的整棵剪枝；`node_id=323` | `lb=0.010333269281565374` 应大于 `τ＋1e-12=0.010224860657729`，应整棵剪枝 | step 37：`node_id=323`, `center_dist=0.026842411543019317`, `lower_bound=0.010333269281565374`, `tau=0.010224860657728131`, `count=7`, `action="PRUNED_SUBTREE"` | `lb > τ+1e-12` 成立，`nodes_pruned++` 并直接返回，不再访问该子树 7 个样本 |
| 09 | `bt_search_node`；末端结点 `node_id=1285` | 当 `lb` 远大于 τ 时同样剪枝；追踪应在最后一个结点后结束 | step 191：`node_id=1285`, `center_dist=1.6471872299589911`, `lower_bound=1.4996240381647707`, `tau=0.010224860657728131`, `count=86`, `action="PRUNED_SUBTREE"` | `lb > τ+1e-12`，整棵剪枝；遍历结束后进入 `heap_extract_sorted` |
| 10 | `rose_classify_from_neighbors`（`c/src/rose_engine.c:322-396`）；`k_used`、`scores`、`votes`、`dist_sum`、`tie_break_level` | K=1：Top-1 类别 0，票数 `[1,0,0,0,0]`；`score[0]=1/(0.010224860657728131²+1e-6)` 应约为 9474.38253006709；只有一类有票，level=1 | `step="Final"`, `k_used=1`, `pred_label=0`, `pred_en="Black Spot"`, `pred_zh="黑斑病"`, `scores=[9474.38253006709,0,0,0,0]`, `votes=[1,0,0,0,0]`, `dist_sum=[0.010224860657728131,0,0,0,0]`, `tie_break_level=1`, `n_events=192`；另 `ops.dist_calcs=420, comparisons=486, swaps_or_moves=3, nodes_visited=189, nodes_pruned=45, points_pruned_annular=246, extra_bytes=48` | `score[0]` 公式复算一致；`votes[0]=1` 最高且 `score[0]` 唯一最大，`tie_break_level=1`，直接输出 0 黑斑病 |

#### 图 A3　代码与运行记录

表 A2 与代码的对应关系：步骤 01 对应 `predict_one` 的 `write_query_vec` 与 `trace-one --query-bin`；步骤 02 对应 `rose_scaler_transform_one`；步骤 03–09 对应 `bt_search_node`（步骤 05 内部调用 `heap_offer`，步骤 08、09 为 `PRUNED_SUBTREE`）；步骤 10 对应 `rose_classify_from_neighbors`。

**（a）Python 编排层实际调用 `rose_engine predict-one` 与 `trace-one`（`rose_detect/predict.py:59-119`，节选保持顺序）：**

```python
def predict_one(image, encoder_ckpt, train_bank, scaler, k=5, beta=0.5,
                 retrieval_mode="balltree", trace_out=None, compare_modes=False,
                 out_json=None, figure_out=None, engine=None, include_aug=1,
                 leaf_size=16, device="auto"):
    """Path-free online single-image prediction: bytes -> RGB -> 256-d -> C11 predict-one."""
    if int(leaf_size) < 1:
        raise ValueError("leaf_size must be >= 1")
    image_path = Path(image)
    img = decode_rgb_image(read_image_bytes(image_path))  # path/name dropped here
    bundle = load_encoder(encoder_ckpt, device=device)
    vec = encode_pil_image(bundle, img)

    with tempfile.TemporaryDirectory(prefix="rose_predict_one_") as td:
        qpath = Path(td) / "QUERY_VEC_BIN.bin"
        write_query_vec(qpath, vec)
        args = [
            "predict-one", "--train-bank", str(train_bank),
            "--scaler", str(scaler), "--query-bin", str(qpath),
            "--k", str(int(k)), "--beta", repr(float(beta)),
            "--mode", str(retrieval_mode), "--include-aug", str(int(include_aug)),
            "--leaf-size", str(int(leaf_size)),
        ]
        if compare_modes:
            args.append("--compare-modes")
        pred = run_engine_json(args, engine=engine)
        trace_path = None
        if trace_out is not None:
            trace_path = Path(trace_out)
            trace_path.parent.mkdir(parents=True, exist_ok=True)
            run_engine_json(["trace-one", "--bank", str(train_bank),
                              "--scaler", str(scaler), "--query-bin", str(qpath),
                              "--k", str(int(k)), "--beta", repr(float(beta)),
                              "--mode", str(retrieval_mode),
                              "--include-aug", str(int(include_aug)),
                              "--leaf-size", str(int(leaf_size)),
                              "--out", str(trace_path)], engine=engine)
```

**（b）C11 引擎的检索与判决策略（`c/src/rose_engine.c:562-572`、`c/src/rose_balltree.c:659-699`、`c/src/rose_heap.c:130-138`）：**

```c
/* c/src/rose_engine.c:562-572 */
} else if (mode == RETRIEVAL_BALLTREE_HEAP) {
    BtTraceBridge br;
    BtTrace trace;
    st = rose_engine_ensure_balltree(engine, NULL);
    if (st == ROSE_OK) {
        br.sink = sink;
        memset(&trace, 0, sizeof(trace));
        trace.user = &br;
        trace.on_node = (sink != NULL) ? bt_trace_callback : NULL;
        st = bt_knn_search_traced(&engine->tree, q_scaled, k_eff, &heap, &ops, &trace);
    }
}

/* c/src/rose_balltree.c:659-699（节选） */
if (lb > tau + ROSE_DIST_EPS) {
    if (ops != NULL) { ops->nodes_pruned += 1u; }
    if (trace != NULL && trace->on_node != NULL) {
        trace->on_node(trace->user, node_id, center_dist, lb, tau,
                        "PRUNED_SUBTREE", 0u, node->count, node->is_leaf);
    }
    return;
}
...
if (node->is_leaf) {
    for (i = node->start_idx; i < node->start_idx + node->count; ++i) {
        if (heap->size >= heap->capacity) {
            double rp = tree->point_radii[i];
            double gap = center_dist - rp;
            if (gap < 0.0) { gap = -gap; }
            if (gap > heap_top_dist(heap) + ROSE_DIST_EPS) {
                if (ops != NULL) { ops->points_pruned_annular += 1u; }
                ++ann;
                continue;
            }
        }
        double d = rose_l2_distance(query, tree->reordered_feats + (size_t)i * dim, dim, ops);
        HeapItem item;
        item.sample_id = tree->sample_ids[i];
        item.row_idx = tree->perm[i];
        item.label = tree->labels[i];
        item.dist = d;
        (void)heap_offer(heap, &item, ops);
    }
    ...
}

/* c/src/rose_heap.c:130-138 */
if (heap_item_worse(&h->items[0], item, ops)) {
    h->items[0] = *item;
    if (ops != NULL) { ops->swaps_or_moves += 1u; }
    heap_sift_down(h, 0u, ops);
    return 1;
}
```

**（c）真实运行记录。** 生成报告时在仓库根目录实际运行（输出写入系统临时目录，不覆盖 `artifacts/` 基线）：

```text
python -B -m rose_detect predict-one --image "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --device auto --compare-modes --trace-out %TEMP%\rose_course_report_k1\trace_k1.json --out-json %TEMP%\rose_course_report_k1\pred_k1.json
```

```text
EXIT_CODE=0
{"pred_label": 0, "pred_zh": "黑斑病", "k_used": 1, "top1": [[22, 0, 0.010224860657728131]], "scores": [9474.38253006709, 0, 0, 0, 0], "votes": [1, 0, 0, 0, 0], "ops": {"dist_calcs": 420, "comparisons": 486, "swaps_or_moves": 3, "nodes_visited": 189, "nodes_pruned": 45, "points_pruned_annular": 246, "extra_bytes": 48}, "compare_modes": "PASS (0 diffs)", "trace_events": 192, "trace_sample_id": 0, "trace_split": "ONLINE", "trace_step01": "Step 01: 读取 QUERY_VEC_BIN 纯向量，feat_dim=256 校验通过", "trace_step02_action": "ROSE_SCALER_TRANSFORM_ONE", "trace_final": {"step": "Final", "phase": "decision", "event": "fwkknn", "k_used": 1, "pred_label": 0, "pred_en": "Black Spot", "pred_zh": "黑斑病", "scores": [9474.38253006709, 0, 0, 0, 0], "votes": [1, 0, 0, 0, 0], "dist_sum": [0.010224860657728131, 0, 0, 0, 0], "tie_break_level": 1, "message": "Step Final: FW-KkNN votes/scores/tie_break_level=1", "n_events": 192}}
STDERR_BYTES=0
```

上述运行日志与表 A2 逐项一致：Step 01/02、球树的结点访问、剪枝与 `LEAF_EVAL` 均对应表 A2 的 01–09 步，`Step Final` 对应第 10 步。表 A2 中 `step 23→24` 的 τ 变化就是 `heap_offer`（代码见 3.2 节）在首个叶内完成 Top-1 填充的证据。手算与运行之间没有首次差异；为验证临界边界，额外运行 `test-ds` 中的 `bt_boundary_within_dist_eps_not_mispruned`，结果与线性扫描一致（3.3 节）。

## 5　对照实验与复杂度分析

本章完成实验二：固定 256 维深度特征与判定规则，对照两种等价检索结构。所有数字均取自 `artifacts/exp2/verify_equiv.json` 与 `artifacts/exp2/bench.json`；计时为纯 C11 引擎内的 3 次重复测量，报告第 1/2/3 次原始值及中位数。

### 5.1　实验设计与正确性检查

| 项目 | 实验设计 |
| --- | --- |
| 实验假设 | 在相同 256 维标准化深度特征、相同 K=1、β=0.0、相同叶容量与相同距离核下，使用 MetricBallTree＋TopKMaxHeap 的精确分支定界检索与 Linear+Heap 的完整扫描应得到完全相同的 Top-K 与预测类别，同时减少距离计算次数与耗时。 |
| 基准与比较方法 | 基准：`RETRIEVAL_LINEAR_HEAP`（顺序扫描全部 8,585 条训练向量，逐个 `rose_l2_distance` 后入大根堆）；比较：`RETRIEVAL_BALLTREE_HEAP`（`bt_knn_search_traced`＋同一大根堆，双边环形下界、近子优先、叶内反三角剪枝）。两者共用同一 `rose_l2_distance`，不允许只对比较组启用不同距离核或提前终止。 |
| 控制变量 | 数据：`deep_trained` 256 维特征库，TRAIN 8,585 行（1,717 原图＋6,868 增强），TEST 490 张；参数：K=1、β=0.0、leaf_size=16；标准化：同一个仅 TRAIN 拟合的 `artifacts/exp2/scaler.bin`；设备/进程：Windows 11 x64、24 逻辑核、16 GB RAM、NVIDIA GeForce RTX 5070 12 GB，C11 引擎单线程编译自 MinGW-w64 gcc 8.1.0，`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`；Python 3.12.14 只负责子进程编排。 |
| 查询与核对方法 | 对 490 张 TEST 全量执行三种模式（Linear+Heap、BallTree+Heap、Linear+FullSort）的预测类别、Top-K 编号序列、Top-K 距离逐样本核对；距离容差 `tolerance=1e-9`；同时核对 `SampleSeqList` 顺序扫描与 `SampleHashIndex` 哈希查找在 9,321 行上的结果。 |
| 评价指标 | 预测类别一致数、Top-K 一致数、最大距离误差、3 次总耗时及中位数、平均查询耗时、距离计算次数、比较次数、交换/搬移次数、结点访问/整棵剪枝/叶内反三角剪枝次数、剪枝率、预处理/建索引时间、字节级额外空间。 |

| 核对对象 | 一致数／总数 | 差异样本编号 | 差异原因与修正 |
| --- | --- | --- | --- |
| Linear+Heap vs BallTree+Heap 预测类别 | 490 / 490 | 无 | `prediction_mismatches=0`；无需修正。 |
| Linear+Heap vs BallTree+Heap Top-K 编号序列 | 490 / 490 | 无 | `topk_mismatches=0`；球树下界只在不可能优于当前第 K 近邻时剪枝。 |
| Linear+Heap vs BallTree+Heap Top-1 距离 | 490 / 490 | 无 | `max_distance_diff=0`，容差 `1e-9`。 |
| Linear / BallTree / FullSort 三模式两两比较 | 3 组全部 490 / 490 | 无 | `verify_equiv.json` 中 3 个 pairwise 对象均为 `prediction_mismatches=0, topk_mismatches=0, max_distance_diff=0`。 |
| SampleSeqList vs SampleHashIndex（全库 9,321 行） | 9,321 / 9,321 | 无 | `seq_vs_hash_mismatches=0`、`hash_mismatches=0`、`hits=9321`；顺序比较 43,445,181 次，哈希比较 10,685 次。 |

等价性证据：`artifacts/exp2/verify_equiv.json` 的 `differences=0`、`prediction_mismatches=0`、`topk_mismatches=0`、`max_distance_diff=0`、`tolerance=1e-09`；`bench.json` 的 `equivalence_gate` 同样为 `passed=true, samples_checked=490, differences=0, max_distance_diff=0.0`，`modes=["linear","balltree","fullsort"]`。

### 5.2　运行开销与重复计时

| 方法 | 任务规模 | 第 1 次 | 第 2 次 | 第 3 次 | 中位数 |
| --- | --- | --- | --- | --- | --- |
| 基准 Linear+Heap | 8,585 训练向量 × 490 查询，d=256，K=1，β=0.0，leaf=16 | 425.13920000195503 ms | 425.2076999992132 ms | 424.890999995172 ms | 425.13920000195503 ms |
| 比较 BallTree+Heap | 同上 | 48.60750000178814 ms | 47.2774999961257 ms | 47.227700002491474 ms | 47.2774999961257 ms |

加速比：`425.13920000195503 / 47.2774999961257 = 8.992421342854305`，即约 **8.99×**；线性平均每查询 0.8676310204121531 ms，球树平均 0.09648469386964428 ms。

| 方法 | 预处理/ms | 建索引/ms | 关键操作次数 | 额外空间及单位 |
| --- | --- | --- | --- | --- |
| 基准 Linear+Heap | 0.1143999993801117 | 0 | 总距离计算 4,206,650 次（平均 8,585 次/查询）；比较 4,331,600 次；swaps_or_moves 8,305；nodes_visited 0；nodes_pruned 0；points_pruned_annular 0；prune_rate 0.0 | 共享特征库 9,600,694 B；缩放训练矩阵 8,791,040 B；查询栈/堆 1,072 B；无球树额外结构。 |
| 比较 BallTree+Heap | 0.1143999993801117 | 97.4552999958396 | 总距离计算 344,647 次（平均 703.361224489796 次/查询）；比较 346,751 次；swaps_or_moves 2,939；nodes_visited 122,846；nodes_pruned 28,533；points_pruned_annular 114,293；prune_rate 0.23226641486088273 | 球树元数据 4,571,216 B；按叶重排特征 16,777,216 B；球树总额外 21,348,432 B；哈希索引 411,280 B；顺序表 196,664 B；含重排缓存索引总额外 30,747,416 B；查询栈/堆 1,072 B。 |

**字节级额外空间明细（`bench.json::memory_bytes`，单位 B）：**

| 分项 | 数值 | 口径说明 |
| --- | --- | --- |
| `shared_base_bytes` | 9,600,694 | 特征库文件全部字节（64 B 头＋ids＋features＋labels＋splits） |
| `scaled_train_bytes` | 8,791,040 | TRAIN 8,585×256×4 B 的缩放训练矩阵 |
| `balltree_meta_bytes` | 4,571,216 | 结点池、质心池、perm/sample_ids/labels/point_radii 与句柄 |
| `balltree_reordered_feats_bytes` | 16,777,216 | 8,585×256×4 B 的叶连续重排特征缓存 |
| `balltree_total_extra_bytes` | 21,348,432 | 球树元数据＋重排特征 |
| `hash_extra_bytes` | 411,280 | `bucket_count×sizeof(ptr)＋size×sizeof(HashNode)` |
| `seq_extra_bytes` | 196,664 | `capacity×sizeof(SampleRecord)`＋头 |
| `index_meta_bytes` | 13,970,200 | 球树元数据＋哈希＋顺序表＋缩放训练矩阵 |
| `index_total_extra_bytes` | 30,747,416 | `index_meta_bytes＋reordered_feats_bytes` |
| `query_stack_heap_bytes` | 1,072 | `K×sizeof(HeapItem)×2＋dim×sizeof(float)`，K=1、dim=256、sizeof(HeapItem)=24 |

校验：`balltree_total_extra_bytes = 4,571,216 + 16,777,216 = 21,348,432`；`index_total_extra_bytes − index_meta_bytes = 30,747,416 − 13,970,200 = 16,777,216 = balltree_reordered_feats_bytes`；`query_stack_heap_bytes = 1×24×2 + 256×4 = 1,072`。

### 5.3　理论与实测对照

定义：n＝训练向量数（8,585）、d＝特征维度（256）、K＝近邻数（1）、Q＝查询数（490）、L＝叶容量（16）、M＝球树结点数、H＝树高。

- **Linear+Heap**：每个查询必须对 n 个训练向量各算一次 d 维欧氏距离，故每查询时间 Θ(n·d)，全部 Q 次为 O(Q·n·d)；每个候选入堆最坏 O(log K)，总计 O(Q·n·log K) 上界，实际拒绝通常 O(1)。额外空间除共享特征库外为 O(d＋K)。
- **MetricBallTree+Heap**：期望建树 O(n·d·log(n/L))，最坏 O(n²·d)；查询对每个被访问结点做 d 维中心距离和下界判断，理想聚团时考虑 O(log(n/L)) 个路径结点和叶内 L 个点，期望 O(d·log(n/L)＋L·d＋K·log K)，无剪枝最坏 O((M＋n)·d＋n·log K)。每个结点/叶内点被访问的条件分别是 `lb ≤ τ＋1e-12` 和 `abs(d(q,c)−r_p) ≤ τ＋1e-12`，因此剪枝不改变精确 Top-K。额外空间 O(M·d＋n·d＋n＋K)，本实现实测球树总额外 21,348,432 B、含重排缓存索引总额外 30,747,416 B。
- **查询阶段自身空间**：线性与球树均为 O(d＋K)（查询临时向量 d 个 float、两个 K 长堆/排序缓冲）；K=1、d=256 时实测 `query_stack_heap_bytes=1,072 B`，与 `1×24×2＋256×4` 一致。
- **实测对照**：线性每查询固定 8,585 次距离计算；球树平均 703.361224489796 次，约为线性的 8.19%，相当于距离计算减少 12.21×；球树平均每查询访问结点 250.7061 个、整棵剪枝 58.2306 个、叶内反三角剪枝 233.2510 个，整棵剪枝率 23.23%（28,533/122,846）。这与 8.99× 墙钟加速同向：距离核仍是主要成本，球树把 490 次查询的总距离计算从 4,206,650 降到 344,647 次。预处理相同（0.1144 ms），球树额外支付 97.4553 ms 建索引与 21,348,432 B 额外空间。

![图 2　固定深度特征下等价数据结构多维对比（主实验、距离与剪枝、辅助实验、多规模趋势、内存）](../artifacts/evidence/fig2_exp2_bench.png)

**多规模趋势（`bench.json::scaling`，同一 K=1、β=0.0、leaf=16、trials=3）：**

| n_train | Linear 中位/ms | BallTree 中位/ms | Linear 距离计算 | BallTree 距离计算 | BallTree 平均距离/查询 | 球树剪枝率 |
| --- | --- | --- | --- | --- | --- | --- |
| 500 | 23.255399994552135 | 8.076300002634525 | 245,000 | 60,214 | 122.88571428571429 | 0.2111917098445596 |
| 1500 | 72.39229999482632 | 12.343200005590916 | 735,000 | 94,223 | 192.29183673469387 | 0.2065174063247409 |
| 4000 | 194.9277999997139 | 21.700899995863438 | 1,960,000 | 163,092 | 332.8408163265306 | 0.2304004214963119 |
| 8585 | 422.12269999831915 | 47.52490000426769 | 4,206,650 | 344,647 | 703.361224489796 | 0.23226641486088273 |

**辅助实验 A（SeqScan vs Hash，全库 9,321）：** 顺序扫描 3 次 `14.914200000464916 / 14.403800003230572 / 13.919300004839897 ms`，中位 14.403800003230572 ms，比较 43,445,181 次，命中 9,321、失配 0；哈希 3 次 `0.12399999797344208 / 0.08900000154972076 / 0.08570000529289246 ms`，中位 0.08900000154972076 ms，比较 10,685 次，bucket_count=32768、load_factor=0.284454345703125、collision_count=1243、max_chain_len=4，命中 9,321、失配 0。

**辅助实验 B（FullSort vs MaxHeap，8,585×490）：** 手写归并完整排序 3 次 `805.2537000030279 / 793.0283000022173 / 764.6371999979019 ms`，中位 793.0283000022173 ms，比较 46,900,592 次、swaps_or_moves 114,350,810；TopKMaxHeap 中位 425.13920000195503 ms，比较 4,331,600 次、swaps_or_moves 8,305。

**何时值得改用球树：** 当查询是批量（本项目 490 张 TEST）或在线服务可长期复用同一棵已建好的树时，球树的额外建索引成本 97.4553 ms 被摊薄，8.99× 的查询加速和 12.21× 的距离计算削减非常显著；当只有一个一次性查询且每次都重新建树时，一次建树 97.4553 ms 远高于线性单次查询平均 0.8676 ms，且还需 21,348,432 B 球树额外空间，此时线性扫描更简单、更省内存。数据规模很小时（如 n=500，二者中位 23.2554 vs 8.0763 ms）球树仍能降低距离计算，但绝对收益有限；n 增大到数千以上且特征有聚团结构时，球树的收益随查询数增加而放大。

## 6　分类结果与系统演示

### 6.1　单图预测与参数变更

![图 3　单图在线预测复合演示（R00005：预测 0 黑斑病，Top-1 sample_id=22，距离 0.010224860657728131）](../artifacts/evidence/fig3_single_prediction.png)

| 项目 | 实测结果 |
| --- | --- |
| 图像编号 | R00005（sample_id=6，TEST） |
| 真实类别 | 0 Black Spot／黑斑病 |
| 预测类别 | 0 黑斑病（`pred_en="Black Spot"`，`pred_zh="黑斑病"`） |
| 查询向量 | 256 维，范数 `0.9999999905074499` |
| Top-1 近邻 | sample_id=22，`row_idx=21`，类别 0 黑斑病，距离 `0.010224860657728131` |
| 五类得分 / 票数 | `scores=[9474.38253006709,0,0,0,0]`；`votes=[1,0,0,0,0]`；`dist_sum=[0.010224860657728131,0,0,0,0]`；`tie_break_level=1` |
| 操作计数 | `dist_calcs=420`，`comparisons=486`，`swaps_or_moves=3`，`nodes_visited=189`，`nodes_pruned=45`，`points_pruned_annular=246`，`extra_bytes=48` |
| 追踪 | 192 步（1 个 lookup 步、1 个 scaler 步、189 个 node_visit 步、1 个 Final 步；`artifacts/predict_one/trace_one.json`） |
| 证据来源 | `artifacts/predict_one/pred_one.json`、`artifacts/predict_one/trace_one.json`、`artifacts/evidence/evidence_index.json` |

**参数或检索方法变更记录：**

| 运行 | 参数 | 预测结果 | Top-K / Top-1 距离 | 关键计数或得分 | 结论与原因 |
| --- | --- | --- | --- | --- | --- |
| A 基线 | K=1，β=0.0，balltree，leaf=16，`--compare-modes` | 0 黑斑病 | sample 22 / 0.010224860657728131 | dist_calcs=420；comparisons=486；nodes_visited=189；nodes_pruned=45；points_pruned_annular=246；score[0]=9474.38253006709 | 基线；Linear 与 BallTree 均为 sample 22，`PASS (0 diffs)`。 |
| B 切换检索结构 | K=1，β=0.0，linear，leaf=16，`--compare-modes` | 0 黑斑病 | sample 22 / 0.010224860657728131 | dist_calcs=8585；comparisons=8840；score[0]=9474.38253006709 | 预测、Top-K、score 与 A 完全一致；原因：线性模式计算全部 8,585 个距离，球树只剪去不可能优于当前 τ 的子树，二者使用同一欧氏距离核和同一堆全序。 |
| C 修改 K | K=3，β=0.0，balltree，leaf=16，`--compare-modes` | 0 黑斑病 | sample 22 / 0.010224860657728131；另 2512 / 0.013274892442220592、2511 / 0.013799135049271554 | dist_calcs=543；comparisons=612；votes=[3,0,0,0,0]；score[0]=20341.218522683026；dist_sum[0]=0.03729888814922028；compare=`PASS (0 diffs)` | 预测不变，因为 Top-3 全部为类别 0 黑斑病；票数、加权得分和距离和按新增邻居变化。 |
| D 修改 β | K=3，β=0.5，balltree，leaf=16 | 0 黑斑病 | 同 C（三个邻居均为 class 0） | votes=[3,0,0,0,0]；score[0]=24641.615806605532；π₀=(8585/(5×1170))^0.5=1.2114129632463768 | 预测不变，邻居与票数不变；β 只乘类先验 π_c，因只有类别 0 得票，score[0] 按 1.2114129632463768 放大（24641.615806605532/20341.218522683026=1.2114129632463768）。 |

生成报告时真实运行的命令（C 组，输出到系统临时目录，不覆盖 artifacts 基线）：

```text
python -B -m rose_detect predict-one --image "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 3 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --device auto --compare-modes --out-json %TEMP%\rose_course_report_k3\pred_k3.json
```

```text
EXIT_CODE=0
{"k": 3, "beta": 0.0, "pred_label": 0, "pred_zh": "黑斑病", "k_used": 3, "scores": [20341.218522683026, 0, 0, 0, 0], "votes": [3, 0, 0, 0, 0], "dist_sum": [0.03729888814922028, 0, 0, 0, 0], "tie_break_level": 1, "neighbors": [[22, 0, 0.010224860657728131], [2512, 0, 0.013274892442220592], [2511, 0, 0.013799135049271554]], "ops": {"dist_calcs": 543, "comparisons": 612, "swaps_or_moves": 18, "nodes_visited": 199, "nodes_pruned": 36, "points_pruned_annular": 249, "extra_bytes": 144}, "compare_modes": "PASS (0 diffs)"}
STDOUT_BYTES=13155
STDERR_BYTES=0
```

A、B、D 组的命令、输出和详情见 `artifacts/analysis/param_change_summary.json` 与 `artifacts/logs/analysis_param_change.log`（均以 `python -B -m rose_detect predict-one` 真实子进程执行，exit 0）。

### 6.2　批量预测与五分类混淆矩阵

最终模型及特征　去头 ConvNeXt-Tiny + Projection Neck，`deep_trained` 256 维（仅 TRAIN 8,585 行拟合 `artifacts/validate/scaler.bin`），K=1、β=0.0、BallTree+Heap、leaf=16　　　　逐图预测 CSV 路径　`artifacts/predict_batch/pred_test.csv`（25 列，列名与 `rose_detect/constants.py::PRED_COLUMNS` 一致）

行表示真实类别，列表示预测类别，单位为张。行合计应与第 2 章对应类别的测试样本数一致。右下角为参评总数。

| 真实／预测 | 0 黑斑病 | 1 霜霉病 | 2 干叶 | 3 健康叶 | 4 虫孔 | 行合计 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 黑斑病 | 67 | 0 | 0 | 0 | 0 | 67 |
| 1 霜霉病 | 0 | 63 | 0 | 0 | 0 | 63 |
| 2 干叶 | 0 | 0 | 142 | 0 | 0 | 142 |
| 3 健康叶 | 0 | 0 | 0 | 134 | 0 | 134 |
| 4 虫孔 | 0 | 0 | 0 | 1 | 83 | 84 |
| 列合计 | 67 | 63 | 142 | 135 | 83 | 490 |

正确数（对角线之和）＝67＋63＋142＋134＋83＝**489** 张；参评总数＝**490** 张；准确率＝489 ÷ 490 × 100%＝99.79591836734694%≈**99.7959%**。`predict_batch.json` 报告 `accuracy=0.9979591836734694`，`cm_verification.json` 核对结果：`manifest_test_counts=[67,63,142,134,84]`、`cm_row_totals=[67,63,142,134,84]`、`cm_total=490`、`cm_correct=489`，全部 5 项 checks 为 `true`，`passed=true`。混淆图 `confusion_graph.json`：`num_vertices=5`、`num_edges=1`、`total_misclassified=1`、`total_samples=490`、`conservation_ok=true`，唯一边为 `4 虫孔 → 3 健康叶`，权重 1；`mutual_pairs=[]`。

![传统 64 维与深度 256 维 5×5 混淆矩阵对照](../artifacts/evidence/fig_confusion_pair.png)

### 6.3　误分案例与原因分析

| 图像编号 | 真实类别 | 预测类别 | 可观察证据及可能原因 |
| --- | --- | --- | --- |
| R02422（sample_id=2423） | 4 虫孔 | 3 健康叶 | **可观察证据：** 该测试图的 Top-1 邻居为 sample_id=7852（健康叶），距离 `0.043463871116496085`；Top-5 全部为健康叶（7852、1588、6879、6514、6593，距离分别为 0.0434638711、0.0507508824、0.0513399656、0.0519895948、0.0519921817）。按同一特征库和标准化参数复算（`read_feature_bank`＋`read_scaler_bin`＋`apply_scaler_like_c`），离它最近的真实虫孔训练样本为 sample_id=8403，距离 `1.48968881340398`，类间距 `1.446224942287484`。原图人工观察：叶片整体呈红褐色，绝大部分叶面连续，只有叶面中部一小处穿孔；虫孔测试类 84 张中仅此 1 张误分，健康叶 134 张全部正确。**可能原因（推断，未做像素级定位证明）：** 穿孔面积很小，局部虫孔信号弱；整叶色彩与纹理更接近训练集中健康叶的嵌入；K=1 时只取最近邻，因而直接继承最近邻 7852 的健康叶标签。 |

| 讨论项 | 结论与证据 |
| --- | --- |
| 最易混淆的类别 | 唯一非对角元素为真实 4 虫孔 → 预测 3 健康叶（1 张）；其余 4 类零误分。虫孔类测试数 84、召回 83/84＝98.81%；健康叶测试数 134、召回 134/134＝100%。 |
| 直接误判与间接可达 | `ConfusionGraph` 中只有直接边 4→3、权 1，无 3→4 反向边，因此互混对为空；没有间接混淆链。 |
| 局限性 | 本系统按任务书只做整图单标签五分类，不进行病斑定位；因此“穿孔小/局部信号弱”是基于原图观察和嵌入距离的归因假设，而不是分割实验证实的因果结论。进一步验证可对原图做局部遮挡或像素定位，但这超出本次任务边界。 |

## 7　总结、分工与运行复现

### 7.1　设计结论与反思

| 项目 | 结论与证据 |
| --- | --- |
| 分类结果 | 最优配置（deep_trained 256 维，K*=1，β*=0.0，BallTree+Heap，leaf=16）在 490 张 TEST 上正确 489 张，准确率 489/490＝99.7959%，宏平均召回率 0.997619；唯一误分为 R02422（真实 4 虫孔→预测 3 健康叶）。 |
| 特征对照 | 同一划分和分类器下，传统 64 维 450/490＝91.8367%，冻结预训练 768 维 481/490＝98.1633%，数据集微调去头 256 维 489/490＝99.7959%；说明“数据集度量微调＋仅训练集 5× 增强”显著提高了细粒度花叶病害可分性，且最后分类决策完全由自编 C11 分类器产生。 |
| 数据结构与性能 | 8,585 条训练向量、256 维、490 次查询：Linear+Heap 中位 425.13920000195503 ms，BallTree+Heap 中位 47.2774999961257 ms（8.99×）；平均距离计算 8,585→703.361224489796 次/查询（减少 12.21×）；整棵剪枝率 23.23%；Top-K 与预测在 Linear/BallTree/FullSort 三模式间 0 差异。 |
| 正确性与一致性 | `verify_equiv.json`：490 张 samples_checked，differences=0，prediction_mismatches=0，topk_mismatches=0，max_distance_diff=0；在线/离线抽检 20 张，最大特征误差 3.725290298461914e-08（阈值 1e-5），Top-K 与预测全部一致；改名攻击最大特征差 0.0；自动验收 11/11 PASS。 |
| 付出的代价 | 编码器 28,346,208 参数、checkpoint 约 108.19 MB，训练 14 轮（5 轮 warmup＋9 轮 finetune，best epoch 8）；特征库 9,600,694 B；球树额外空间 21,348,432 B（含重排缓存索引总额外 30,747,416 B），建树 97.4552999958396 ms；剪枝率 23.23% 而非更高，说明高维空间仍有约 76.77% 访问结点无法整棵剪枝；K=1 时 5× 增强检索库与仅原图检索库同为 489/490，未观察到 5× 增强检索库带来的最终准确率增量。 |
| 真实调试问题及修复 | 可视化操控台“批量测试”按钮首次在真实 Edge 点击时失败：manifest 的 `rel_image_key` 相对内层 `ros` 目录记录，而界面导入的是父目录 `选题3-数据集`，`rose_detect/predict.py:277` 用 `Path(dataset_root) / rel` 找不到图片。修复为 `RoseConsole.manifest_dataset_root()`（`rose_detect/console.py:832-863`）按首行 manifest 探测可解析的基准目录，并传给 `train-encoder`/`extract-features`/`predict-batch`（`console.py:880,907,1004`）。修复后复测见下方说明。 |
| 可验证的改进 | ① 若只追求低延迟，可在不改变默认契约的前提下用 `--leaf-size 64`（官方优化扫描中位 43.200 ms，但平均距离计算增至 740.70）；② 在线常驻服务可缓存已建球树，避免每次单图重新支付 97.4553 ms 建索引；③ 继续扩大 TEST 或做交叉验证以减小单个 R02422 对准确率的影响；④ 保持 K=1 时优先检查更稳健的排序/重排特征缓存，而不是放宽精确等价门禁。 |

**真实调试问题完整定位与复测（manifest_dataset_root）：**

- **现象：** 真实浏览器点击“开始批量测试”后任务失败，`artifacts/logs/gui_browser_test.log` 第 47 行记录 `BATCH_JOB failed 1 [ '批量测试 TEST 490 张 + 5×5 混淆矩阵 + 在线离线一致性抽检:failed:1' ]`。
- **根因：** `rose_detect/predict.py:277` 在在线一致性抽检中使用 `preprocess_file(Path(dataset_root) / rel)`；仓库清单 `rel_image_key` 为 `Original_Rose_leaf_Disease_Dataset/Test/Black Sport/Black_Sport (14).jpg`，实际相对内层 `ros` 目录；操控台默认导入父目录 `C:\Users\13998\OneDrive\Desktop\选题3-数据集`，直接拼路径不存在。
- **修复：** 新增 `RoseConsole.manifest_dataset_root()`，依次尝试 `dataset_root` 及其父/祖父目录和 `original_root` 及其父/祖父目录，返回首个使 `cand / rel_image_key` 存在的目录；`_step_train`、`_step_extract`、`predict-batch` 使用该返回路径。
- **本次复测（真实命令）：**

```text
python -B -c "from rose_detect.console import RoseConsole; from pathlib import Path; c=RoseConsole(artifacts='artifacts', dataset_root=r'C:\Users\13998\OneDrive\Desktop\选题3-数据集'); row=c.first_test_row(); rel=row['rel_image_key']; parent=Path(c.dataset_root); resolved=Path(c.manifest_dataset_root()); print('FIRST_TEST_REL='+rel); print('PARENT_JOIN_EXISTS='+str((parent/rel).is_file())); print('MANIFEST_DATASET_ROOT='+str(resolved)); print('RESOLVED_EXISTS='+str((resolved/rel).is_file()))"
```

```text
FIRST_TEST_REL=Original_Rose_leaf_Disease_Dataset/Test/Black Sport/Black_Sport (14).jpg
PARENT_JOIN_EXISTS=False
MANIFEST_DATASET_ROOT=C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros
RESOLVED_EXISTS=True
EXIT_CODE=0
```

- **回归复测：** `python -B tests/test_console.py` 输出 `Ran 12 tests in 13.777s`、`OK`、`EXIT_CODE=0`，其中 `test_http_job_cancel_idle_and_running_no_deadlock`、`test_report_generation_real_artifacts` 等全部通过；修复后 GUI 日志第 53 行为 `BATCH_JOB success 0 [ '批量测试 TEST 490 张 + 5×5 混淆矩阵 + 在线离线一致性抽检:success:0' ]`，页面显示 490 张、489 正确、99.80%、5×5 矩阵与 R02422（见 7.5 节图 P2）。

**真实调试问题 2（Windows 非管理员用户下的临时文件）：**

- **现象：** 普通用户双击运行 Windows 成品时，系统自检第 3 步 `rose_engine.exe test-ds` 退出码 2；单图识别返回 `{"command":"trace-one","ok":false,"status":8,"status_name":"ROSE_ERR_OUT_OF_MEMORY","error":"out of memory"}`、退出码 8。
- **根因：** MinGW 的 `tmpfile()` 在当前盘根目录创建文件（实测路径 `\\?\C:\tq50`）；非管理员进程无权在 `C:\` 根目录创建文件，`tmpfile()` 返回 `NULL`。`rose_run_test_ds` 将其返回 `ROSE_ERR_IO`（数值 2），`cmd_trace_one` 将其与内存分配失败合并处理而误报 `ROSE_ERR_OUT_OF_MEMORY`（数值 8）。提权环境测试因此不暴露该问题，而普通用户启动必现。
- **修复：** 新增 `rose_tmpfile()`（`c/src/rose_platform.c`，声明于 `c/include/rose_util.h`）：Windows 用 `GetTempPathA` 取得 `%TEMP%`，以 `_open(..., _O_TEMPORARY | _O_CREAT | _O_EXCL | _O_BINARY, ...)` + `_fdopen` 创建关闭即删除的临时文件；POSIX 用 `mkstemp` + `fdopen` + `unlink`。替换 `c/src/rose_tests.c` 与 `c/cli/rose_engine_main.c` 中全部 `tmpfile()` 调用；`cmd_trace_one` 将临时文件失败单列为 `ROSE_ERR_IO`。
- **复测：** 受限令牌（`runas /trustlevel:0x20000`）下修复前 `TEST_DS_EXIT=2`、`TRACE_ONE_EXIT=8`；修复后 `TEST_DS_EXIT=0`、`TRACE_ONE_EXIT=0`。修复后探针确认临时文件位于 `%TEMP%\rosetmp_*.tmp` 且关闭后自动删除；操控台系统自检 3/3 成功，上传 `Dry_Leaf (4).jpg` 返回 `2 干叶`（Top-1 sample 727，距离 `1.46243078982617e-07`）。完整记录见 `docs/ISSUE_WIN_TMPFILE_FIX.md` 与 `artifacts/logs/tmpfile_fix_*.log`。

### 7.2　个人分工与答辩准备

| 姓名及学号 | 本人完成的工作 | 源文件与关键函数 | 测试或答辩证据 |
| --- | --- | --- | --- |
| 〔请填写〕 / 〔请填写〕 | 数据治理、五类映射、同源聚类、7:1:2 划分、仅训练集 5× 增强、三轨特征构建与 VAL 选参。 | `rose_detect/constants.py`、`rose_detect/data_governance.py`、`rose_detect/preprocessing.py`、`rose_detect/traditional.py`、`rose_detect/encoder.py`、`rose_detect/experiments.py`；`prepare-data`、`extract-features`、`validate`。 | `artifacts/work_data/accounting.json`（2458/5/1717/246/490/6868/9321）；`artifacts/validate/validate_summary.json`（K*=1、β*=0.0、VAL 0.995935）；`artifacts/features/*/feature_audit_*.json`。 |
| 〔请填写〕 / 〔请填写〕 | C11 核心结构、距离核、标准化、FW-KkNN、等价校验、原生测试与计时。 | `c/src/rose_balltree.c`（`bt_build`、`bt_insert`、`bt_split_leaf`、`bt_knn_search_traced`、`bt_search_node`）、`c/src/rose_heap.c`（`heap_offer`、`heap_sift_up/down`、`heap_extract_sorted`）、`c/src/rose_hash.c`、`c/src/rose_graph.c`、`c/src/rose_scaler.c`、`c/src/rose_engine.c`（`rose_engine_predict_vector_traced`、`rose_classify_from_neighbors`）；`c/cli/rose_engine_main.c`。 | `build\rose_engine.exe test-ds`（34/34，exit 0）；`build\rose_engine.exe test-ae --e-dist 2.0 --trace`（K=3→1 霜霉病、K=1→3 健康叶、e-dist=1.5→1、level=3）；`artifacts/evidence/c11_test_ds.json`、`c11_test_ae.json`；`artifacts/exp2/bench.json`。 |
| 〔请填写〕 / 〔请填写〕 | 单图/批量预测、实验一/二、混淆矩阵与混淆图、300 DPI 图、离线操控台和交付文档。 | `rose_detect/predict.py`（`predict_one`、`predict_batch`）、`rose_detect/plots.py`、`rose_detect/evidence.py`、`rose_detect/console.py`、`rose_detect/console_ui.py`、`scripts/acceptance_check.py`、`docs/DUAL_PLATFORM_USER_MANUAL.md`。 | `artifacts/predict_one/pred_one.json`；`artifacts/predict_batch/cm_verification.json`；`artifacts/acceptance/acceptance_report.json`（11/11 PASS）；`artifacts/logs/gui_browser_test.log`；`artifacts/dist/dist_status.json`。 |

| 个人总结 | 内容 |
| --- | --- |
| 我实现的核心操作 | 独立完成数据治理、ConvNeXt-Tiny 度量编码与去头、三轨特征、C11 MetricBallTree/TopKMaxHeap、FW-KkNN、实验一/二、单图与批量演示、操控台和报告。核心操作包括球树的质心/半径构建与双侧环形剪枝、叶内反三角剪枝、大根堆的严格全序与替换下沉、等距 `sample_id` 破平、三级判决破平、样本账目守恒与同源簇原子划分。 |
| 可替代方法 | 球树可被线性扫描替代（结果等价但耗时长、距离计算多）；大根堆可被完整排序替代（结果等价但 O(n log n)）；深度特征可被 64 维传统特征替代（准确率由 99.7959% 降至 91.8367%）；哈希索引可被顺序表线性查找替代（本库 9,321 行，中位 14.4038 ms vs 0.0890 ms）。 |
| 现场修改准备 | 现场可修改 `--retrieval-mode`（linear/balltree）、`--k`（1/3/…）、`--beta`（0.0/0.5）、`--leaf-size`（16/64）并重跑 `predict-one`；对应结果变化已在 6.1 节给出，等价性由 `--compare-modes` 和 `rose_engine verify-equiv` 复核。 |

### 7.3　从源代码复现实验

| 复现步骤 | 版本、文件、命令及输出位置 |
| --- | --- |
| 环境与依赖 | Windows 11 x64，24 逻辑核，16 GB RAM，NVIDIA GeForce RTX 5070 12 GB（CUDA 12.8）；Python 3.12.14；`torch==2.11.0+cu128`、`torchvision==0.26.0+cu128`、`numpy==2.3.5`、`pillow==12.3.0`、`matplotlib==3.11.2`、`scipy==1.18.1`、`pandas==3.0.1`、`scikit-image==0.26.0`；Windows C 编译器 MinGW-w64 gcc 8.1.0；WSL Ubuntu 24 gcc 15.2.0；CMake ≥ 3.16（可选）。完整说明见 `README.md` 与 `docs/DUAL_PLATFORM_USER_MANUAL.md`。 |
| 准备数据 | 原始数据目录：`C:\Users\13998\OneDrive\Desktop\选题3-数据集`（内含 `ros\Original_Rose_leaf_Disease_Dataset`）。命令：`python -B -m rose_detect prepare-data --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" --out-dir artifacts\work_data --seed 42 --ratios 0.7 0.1 0.2 --aug-factor 5`。输出：`artifacts/work_data/split_manifest.csv`（9,321 行）、`excluded_audit.csv`（5 行）、`accounting.json`；校验：`conservation_asserted=true`、`val_aug_count=0`、`test_aug_count=0`、`aug_parents_all_train_orig=true`。 |
| 编译并验证 C11 引擎 | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1`（输出 `build\rose_engine.exe`，exit 0）；`.\build\rose_engine.exe version`；`.\build\rose_engine.exe test-ds`（`{"total":34,"passed":34,"failed":0}`）；`.\build\rose_engine.exe test-ae --e-dist 2.0 --trace`（K=3→1 霜霉病，K=1→3 健康叶，e-dist=1.5→1、level=3）。 |
| 训练与提取 | `python -B -m rose_detect train-encoder --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" --manifest artifacts\work_data\split_manifest.csv --out-dir artifacts\train_encoder --seed 42 --device cuda --train-mode full --epochs-warmup 5 --epochs-finetune 25 --batch-size 32`（输出 `artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt` 与 metadata）；`python -B -m rose_detect extract-features --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" --manifest artifacts\work_data\split_manifest.csv --track all --out-dir artifacts\features --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --device cuda --batch-size 64`。 |
| 运行分类器 | VAL 选参：`python -B -m rose_detect validate --feature-bank artifacts\features\deep_trained\features_deep_trained256.bin --k-grid 1 3 5 7 9 11 15 --beta-grid 0.0 0.5 --out-dir artifacts\validate`（输出 K*=1、β*=0.0）。单图：`python -B -m rose_detect predict-one --image "<IMAGE_FILE>" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --compare-modes`。批量：`python -B -m rose_detect predict-batch --feature-bank artifacts\features\deep_trained\features_deep_trained256.bin --manifest artifacts\work_data\split_manifest.csv --k 1 --beta 0.0 --retrieval-mode balltree --out-dir artifacts\predict_batch --filter-pair 4,3`。 |
| 复现实验 | 实验一：`python -B -m rose_detect exp1-features --trad-bank artifacts\features\traditional\features_traditional64.bin --deep-frozen-bank artifacts\features\deep_frozen\features_deep_frozen768.bin --deep-trained-bank artifacts\features\deep_trained\features_deep_trained256.bin --k 1 --beta 0.0 --out-dir artifacts\exp1`；实验二：`python -B -m rose_detect exp2-structures --deep-trained-bank artifacts\features\deep_trained\features_deep_trained256.bin --k 1 --beta 0.0 --leaf-size 16 --out-dir artifacts\exp2`；验收：`python -B scripts\acceptance_check.py --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" --artifacts artifacts`（11/11 PASS）；一键脚本 `pwsh scripts\reproduce_all.ps1 ...`。输出：`artifacts/exp1/exp1_summary.json`、`artifacts/exp2/bench.json`、`artifacts/exp2/verify_equiv.json`、`artifacts/acceptance/acceptance_report.json`；完整命令索引见 `README.md` 第 3 节。 |

### 7.4　参考资料与提交核对

[1] Rose Leaf Disease Dataset. Kaggle. DOI 10.34740/KAGGLE/DSV/16438706. https://www.kaggle.com/datasets/parvezkabir221155539/rose-leaf-disease-dataset

[2] torchvision 0.26.0+cu128：`torchvision.models.convnext_tiny`，权重 `ConvNeXt_Tiny_Weights.IMAGENET1K_V1`（缓存文件 `convnext_tiny-983f1562.pth`，SHA-256 `983f1562536e84ff750a1576fb08e54de751dbf2e17c0d8a4a13704341fdcd3d`）。PyTorch 2.11.0+cu128。

[3] Deng J., Guo J., Xue N., Zafeiriou S. ArcFace: Additive Angular Margin Loss for Deep Face Recognition.（临时训练目标，导出前已剥离），arXiv:1801.07698。

[4] Khosla P. et al. Supervised Contrastive Learning. NeurIPS 2020，arXiv:2004.11362。（训练目标 `0.3 × SupCon`）。

[5] ISO/IEC 9899:2011（C11 标准）；项目甲方规格书 `docs/SPEC.md`（754 行，未修改）；项目源码仓库 https://github.com/chy747/rose-leaf-disease-detection（main）。

**提交核对（本人已核对）：**

- ☑ 源码及运行说明（`README.md`、`docs/DUAL_PLATFORM_USER_MANUAL.md`）
- ☑ 样本划分清单（`artifacts/work_data/split_manifest.csv`、`excluded_audit.csv`、`accounting.json`）
- ☑ 特征文件或提取程序（三轨 `FEATURE_BANK_BIN`、`rose_detect/traditional.py`、`rose_detect/encoder.py`）
- ☑ 模型或训练参数（`artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt`、`metric_encoder_metadata.json`、`head_strip_audit.json`）
- ☑ 逐图预测表（`artifacts/predict_batch/pred_test.csv`、`artifacts/exp1/*/pred_test.csv`）
- ☑ 实验记录与混淆矩阵（`artifacts/exp1/`、`artifacts/exp2/`、`artifacts/predict_batch/`）
- ☑ 课程设计报告及个人分工（本文件第 7.2、7.5 节）

**DOCX 生成与校验说明：** `docs/COURSE_DESIGN_REPORT.docx` 由 `scripts/build_course_report_docx.py` 使用 python-docx 生成，并重新打开核对段落、表格、内嵌图片、章节标题与模板禁止标记（196 段、38 个表格、9 张内嵌图片）。生成脚本已清除 python-docx 模板默认的 `Microsoft Macintosh Word` 与 `<Pages>1</Pages>` 元数据并改写为 `python-docx`，不声称任何实际页数。另用 LibreOffice 26.2.7.3 headless 将 DOCX 转为 PDF（exit 0、39 页）并抽查封面、结构表页与图 A1/表 A2 页的渲染；本机未安装 Microsoft Word，未在 Microsoft Word 中核对分页。

### 7.5　个人过程记录与迭代佐证

姓名〔请填写〕　　　　学号〔请填写〕　　　　负责模块　全流程（独立完成：数据、特征、C11 数据结构与分类、实验、系统演示与文档）

#### 表 P1　阶段成果与个人贡献

| 建议节点 | 日期与本人工作 | 可核查材料及位置 | 当时的问题与下一步 |
| --- | --- | --- | --- |
| 第 2 天 | 2026-12-28：确认方案三方向，选定 MetricBallTree＋TopKMaxHeap 为主结构，明确整图五分类边界，禁止路径/名称/标签泄漏。 | `docs/SPEC.md` 第 1、5、6 节；`docs/course_requirements/01_taskbook_extracted.txt`；`c/include/rose_balltree.h`、`rose_heap.h`、`rose_types.h`。 | 原始数据同时含 Original、Precessed、Augmented；下一步必须只使用 Original 并做同源聚类与训练集内增强。 |
| 第 5 天 | 2026-12-29：首次跑通 C11 结构测试和单图预测，确认 34/34 测试通过、A–E 手算一致。 | `build/rose_engine.exe test-ds`（exit 0，34/34）；`build/rose_engine.exe test-ae --e-dist 2.0 --trace`（exit 0）；`artifacts/evidence/c11_test_ds.json`、`c11_test_ae.json`。 | 堆的等距 `sample_id` 破平与球面临界剪枝需要边界测试；下一步加入 `bt_boundary_within_dist_eps_not_mispruned` 等并核对追踪日志。 |
| 第 7 天 | 2026-12-29：联调球树满叶分裂与堆状态图，核对 S1/S2 操作前后字段。 | `artifacts/evidence/figS1_balltree_state.png`、`figS2_heap_state.png`；`c11_test_ds.json` 的 `s1_balltree_before/after_insert`、`s2_heap_before/after_replace`。 | 初始 6 点树插入 sample 7 后结点 7→9、叶 4 变内部结点；下一步补做 256 维聚团与 K>N 边界测试。 |
| 第 9 天 | 2026-12-29：完成实验一、实验二与 VAL 选参；核对三模式等价性与 3 次计时。 | `artifacts/exp1/exp1_summary.json`；`artifacts/exp2/verify_equiv.json`、`bench.json`；`artifacts/validate/validate_summary.json`。 | 14 组 VAL 网格全部 245/246，按平局规则选 K*=1、β*=0.0；下一步固定参数做 TEST 批量与误分分析。 |
| 第 10 天 | 2026-12-29：完成单图/批量演示、参数变更、操控台批量测试修复与附录证据。 | `artifacts/predict_one/pred_one.json`、`trace_one.json`；`artifacts/predict_batch/`；`artifacts/acceptance/acceptance_report.json`；`artifacts/logs/gui_browser_test.log`。 | 发现操控台批量测试因 manifest 基准目录失败；下一步修复 `manifest_dataset_root()` 并复测（见图 P2）。 |

#### 图 P2　一次修改或边界验证

记录人〔请填写〕。选取的真实问题：操控台批量测试的 manifest 基准目录问题（7.1 节）。

![图 P2　修复 manifest_dataset_root 后操控台批量测试成功（490 张、489 正确、99.80%、唯一误判 R02422）](screenshots/console_batch.png)

| 初版　代码或首次输出 | 复核　修订版或边界输入的输出 |
| --- | --- |
| `artifacts/logs/gui_browser_test.log` 第 47 行：`BATCH_JOB failed 1 [ '批量测试 TEST 490 张 + 5×5 混淆矩阵 + 在线离线一致性抽检:failed:1' ]`。直接按父目录拼路径的复现：`PARENT_JOIN_EXISTS=False`。 | `artifacts/logs/gui_browser_test.log` 第 53 行：`BATCH_JOB success 0 [ '批量测试 TEST 490 张 + 5×5 混淆矩阵 + 在线离线一致性抽检:success:0' ]`；页面显示测试集 490、识别正确 489、准确率 99.80%、K/β/检索方式 1/0/balltree；直接探测：`MANIFEST_DATASET_ROOT=C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros`、`RESOLVED_EXISTS=True`。 |

| 核验要点 | 本人记录 |
| --- | --- |
| 复现条件 | 输入数据集父目录 `C:\Users\13998\OneDrive\Desktop\选题3-数据集`；清单 `artifacts/work_data/split_manifest.csv` 首行 TEST 的 `rel_image_key=Original_Rose_leaf_Disease_Dataset/Test/Black Sport/Black_Sport (14).jpg`；初版失败日志时间戳见 `gui_browser_test.log` 第 43–47 行；复核版本为含 `manifest_dataset_root()` 的 `rose_detect/console.py`。 |
| 判断依据 | 直接观察到 `Path(dataset_root) / rel` 不存在（`PARENT_JOIN_EXISTS=False`），而 `dataset_root/ros/rel` 存在（`RESOLVED_EXISTS=True`）；定位到 `rose_detect/predict.py:277` 的拼接点和操控台默认父目录导入方式。 |
| 修改或验证 | 本人新增 `RoseConsole.manifest_dataset_root()`，探测 `dataset_root`、父目录、祖父目录及 `original_root` 及其父/祖父目录，返回首个可使 `cand / rel_image_key` 存在的目录；将其传入 `train-encoder`、`extract-features`、`predict-batch`。 |
| 复测结论 | 真实浏览器点击后 `BATCH_JOB success 0`；`python -B tests/test_console.py` 12 项全部通过（`Ran 12 tests in 13.777s`、`OK`、exit 0）；批量结果 490/489/99.80% 与混淆矩阵未改变。仍存在的限制：如果有多个同名相对路径或外部清单格式异常，探测按候选顺序返回首个命中目录，需在导入时保证数据集结构唯一。 |

#### 个人答辩准备

| 现场可能的要求 | 预期变化 | 应保持不变的性质 | 复核函数或日志位置 |
| --- | --- | --- | --- |
| 固定 R00005 的查询向量，切换 `--retrieval-mode linear` 与 `balltree` | 距离计算次数由 420 变为 8,585（或反之），搜索路径变化 | 预测 0 黑斑病、Top-1 sample_id=22、距离 0.010224860657728131、score/votes 完全一致 | `rose_detect/predict.py::predict_one`；`artifacts/predict_one/pred_one.json`；`verify_equiv.json` |
| 把 `--k` 由 1 改为 3 | 近邻扩展为 22/2512/2511，votes 由 1 票变 3 票，score 由 9474.38253006709 变 20341.218522683026 | 三者均为 class 0 时预测仍为 0 黑斑病；Top-K 按（距离，sample_id）升序 | `c/src/rose_heap.c::heap_extract_sorted`；6.1 节参数变更表 |
| 把 `--beta` 由 0.0 改为 0.5（K=3） | 类先验 π₀ 变为 1.2114129632463768，score 放大为 24641.615806605532 | 邻居、距离、votes、dist_sum、预测类别不变 | `c/src/rose_engine.c::rose_classify_from_neighbors`；`artifacts/analysis/param_change_summary.json` |
| 把特征从深度 256 维换成传统 64 维 | 准确率由 99.7959% 降为 91.8367%，R00060 等样本发生翻转 | 样本划分、标准化仅 TRAIN、分类器参数和 5×5 矩阵行合计保持一致 | `artifacts/exp1/exp1_summary.json`；4.3 节混淆矩阵 |
| 观察球树不变量 | 插入 sample 7 后结点数 7→9、叶 4 变为内部结点 | 分区完备、双边环形包围、叶容量约束（除 r_max≤1e-12 退化情形）均保持 | `c/src/rose_balltree.c::bt_verify_invariants`；`artifacts/evidence/c11_test_ds.json` |
| 检查数据账目 | 任意类别均满足“实收−排除＝训练＋验证＋测试” | 总数 2,458−5＝2,453；仅训练集增强 6,868；VAL/TEST 增强数为 0 | `artifacts/work_data/accounting.json`；`rose_detect/data_governance.py` |

### 7.6　v1.1.0 修复与 v1.2.0 对比改进

#### 表 R1　v1.1.0：用户反馈与评审清单修复（PR #4，Release v1.1.0-course）

| 项 | 问题 | 修复与验证 |
| --- | --- | --- |
| 用户反馈 1 | 强制使用 GPU 没效果，CPU 也几乎没占用 | 设备偏好持久化（导入数据集合并写入）；一键训练/提取/单图/批量/quick_evaluate 全链路透传 `--device`；`resolve_device("cuda")` 不可用直接报错；训练日志打印实际设备与显存；训练前显存预检。验证：dist 控制台发起 predict_one 命令含 `--device cuda`、退出码 0。 |
| 用户反馈 2 | 一键完整训练卡在 [步骤 1/10] 数据预处理十小时无动静 | 根因：旧版 `prepare_data` 全程零输出且 OneDrive 同步目录极慢。修复：7 阶段 stderr 进度（每 250 张扫描/500 同源扫描一行）+ JobManager 60 秒静默心跳。 |
| 用户反馈 3 | 使用前自检环境，缺失给出安装命令并阻止使用 | `preflight` 三档（runtime/build/browse），缺必需项退出码 3 + 可复制安装命令；`build.ps1`/`build.sh`/`build_dist.py` 接入 build 档门禁。 |
| 评审清单 | P0-1~P0-3、P1-1~P1-4、P2-1~P2-5、P3-1~P3-4 共 16 项 | 权重 LFS/SHA 校验、变体目录拒入、requirements 拆分、Host/Origin/Sec-Fetch 校验、上传/解压实际字节配额、拒识阈值、准确率来源标注、报告降采样与保留、错误脱敏、非回环警告、前端转义与 CSP；新增 `tests/test_review_fixes.py` 36 项。 |
| 验证 | — | `python -m pytest tests -q`：132 passed, 68 subtests passed；双端 `build_release.py` acceptance 11/11 PASS；双端 dist 重建 self-check passed。 |

#### 表 R2　v1.2.0：对标 MSZ047/datastructure 的交付物补齐（PR #5，Release v1.2.0-course）

| 改进 | 交付物 | 验证 |
| --- | --- | --- |
| Windows 免编译演示包 | `scripts/build_demo_package.py` → `rose-demo-win64-<ver>.zip`：`rose_engine.exe` + 256 维特征库 + scaler + 3 个 TEST 查询向量（`ROSEQRY1`）+ `01_test_ds.bat`~`06_graph_analyze.bat` + 使用说明 + `SHA256SUMS.txt` | 解压后 6 个 bat 全部 `EXIT_CODE=0`（test-ds 34/34、predict-batch 489/490、predict-one 黑斑病、verify-equiv 0 differences、graph-analyze 守恒 ok）；`tests/test_demo_package.py` 2 项通过 |
| 答辩必背与现场改参指南 | `docs/DEFENSE_QA_GUIDE.md` | 16 题 + 现场命令 + 40 分钟流程 + 数据绑定 |
| 答辩 PPT 大纲 | `docs/PPT_OUTLINE.md` | 10 页蓝图 + 演示清单 + 数据绑定 + 备份检查表 |
| 正式交付主线说明 | `docs/MAINLINE.md` | 权威/辅助目录、子命令、发布校验、版本约定 |
| 对比报告 | `docs/COMPARISON_REPORT.md` | 对方源码提交 `6afe21c4…`、release 资产 `v0.2-data.zip`/`rose_demo_win64.zip` 逐项对比与未采纳理由 |
| 实验报告更新 | 本节 + 重新生成 `docs/COURSE_DESIGN_REPORT.docx` + 重建 `artifacts/report/dashboard.html` | `build_course_report_docx.py` / `build_report.py` 执行成功 |

#### 表 R3　版本与发布记录

| 版本 | PR | Release | 资产 |
| --- | --- | --- | --- |
| v1.1.0 | #4 | `v1.1.0-course` | `rose-release-1.1.0-win-x64.zip`、`rose-release-1.1.0-linux-x64.tar.gz` |
| v1.2.0 | #5 | `v1.2.0-course` | `rose-release-1.2.0-win-x64.zip`、`rose-release-1.2.0-linux-x64.tar.gz`、`rose-demo-win64-1.2.0.zip` |

### 7.7　v1.3.0 代码级对比与修复（算法 / 框架 / 实现细节）

对比对象：`MSZ047/datastructure`（`main` `6afe21c`）。本轮不比较子命令数量，逐模块阅读双方源码，结论均带 `文件:行号` 证据（详见 `docs/CODE_LEVEL_COMPARISON.md`）。

| 对比维度 | 对方实现 | 本项目实现 | 结论 |
| --- | --- | --- | --- |
| KNN 距离核 | `knn.c:39` double 累加 + 单次 sqrt | `rose_scaler.c:40` 双精度四路累加 + 单次 sqrt（可选 AVX2） | 等价；我方多可选加速 |
| 检索后端 | 归并全排序 + 大根堆（2 种） | Linear+Heap / BallTree+Heap（`rose_balltree.c:637` 环形边界剪枝）/ FullSort+Heap（3 种） | 我方多球树后端，三模式等价 0 差异 |
| 投票/破平 | `knn.c:291` 票数→距离和→小类号 | `rose_engine.c:330` score 容差→距离和容差→小类号（三级 tie_break_level）+ β 类先验 | 我方多先验与可观测破平 |
| 选 K 规则 | `knn.c:515` 平局取较大 K | 按 SPEC 平局取较小 K（`K*=1, β*=0.0`） | 规格约定，保留我方 |
| 哈希表 | `hash_table.c` FNV-1a 字符串键、无扩容 | `rose_hash.c` SplitMix32 uint32 键、可注入哈希、rehash/delete | 我方能力更强 |
| 混淆图 | `confusion_graph.c` 打印到 FILE | `rose_graph.c` 结构化数组 + JSON | 我方接口可断言 |
| 数据 IO | `data_io.c:50` `SIZE_MAX` 溢出守卫 | `rose_bank.c` 本轮补 uint64 溢出守卫 | 对齐 |
| CLI 解析 | `data_io.c:82` `parse_u32_strict` | 本轮 `parse_u32/parse_int/parse_double_str` 严格化；`split_csv_*` 显式逗号扫描（拒空项/超额/截断） | 对齐并修复真实输入漏洞 |
| 工具能力 | `cm_from_csv.c`（宽松 `sscanf`） | 本轮新增 `rose_cm_csv.c` + `cm-from-csv` 子命令（严格表头列名、坏行计数、误分 CSV、筛对 JSON） | 补齐且更严格 |
| 框架 | CMake + `ENABLE_SANITIZERS` + CTest 5 目标 + Ubuntu/Windows CI | 本轮新增 `include(CTest)` 4 目标、`c/tests/test_rose_cm_csv.c`、`.github/workflows/ci.yml`（Ubuntu Release + ASan） | 补齐 CTest 与 CI |

**验证**：WSL CMake Release 与 ASan 构建 `ctest` 均 4/4；Windows `build.ps1` 编译成功、`test-ds` 34/34；`cm-from-csv` 真实 predict-batch 输出 490/489/99.7959%，筛对 (4,3) → `[2423]`；`pytest` 140 passed, 68 subtests passed（新增 `tests/test_code_level_fixes.py` 6 项）。

## 附录　过程学习抽查单（教师填写）

（由指导教师填写）

## 附录　课程设计评价表（教师填写）

（由指导教师填写）
