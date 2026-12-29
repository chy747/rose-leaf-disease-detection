# 02 深度度量学习损失、训练策略与推理增强研究报告

> 研究方向：深度度量学习损失、训练策略、推理增强（TTA / 融合 / 蒸馏）
> 目标仓库：`C:\Users\13998\OneDrive\Desktop\123`
> 检索与代码核对日期：2026-12-29
> 本文件是本次研究**唯一**创建或修改的文件；未修改任何源码、测试、artifacts 或其它文档。

---

## 0. 结论摘要

1. **当前 489/490 不能靠推理侧阈值、K、β、TTA 或跨轨融合再提升。**
   - VAL 246 张：14 组 `(K, β)` 网格全部 245/246（99.5935%），按规则取 `K*=1, β*=0.0`。
   - TEST 490 张：单视角 256 维 `deep_trained` 为 489/490（99.7959%）；只读复跑 `K∈{1,3,5,7,9,11,15} × β∈{0.0,0.5}` 共 14 组，全部 489/490，唯一误分始终是 `R02422`（虫孔→健康叶）。
   - 4 个 TTA 变体全部 489/490；距离融合、特征拼接在 `w=0` 时复现冻结基线 481/490，在 `w∈{0.1,0.2,0.3,0.5,1.0}` 时全部 489/490。

2. **`R02422` 不是决策边界样本，而是训练集近邻语义整体偏向健康叶。**
   - 官方 `trace-one` 实测 Top-5 近邻全部为 `label=3 健康叶`，Top-1 距离 `0.0434638711`；只读全库扫描显示 Top-10 也全部为健康叶。
   - 离它最近的训练集虫孔（label 4）距离 `1.4896888128`，类最小距离间隔 `1.4462249417`；全 TEST 中最小的正确类间隔只有 `0.0349467624`。对 `R02422` 单独加阈值必然更容易伤及大量正确样本。

3. **任何损失层面的修改都只能通过重训生效。**
   - 当前已实现并正在使用的只有：`ArcFaceHead`（`s=30.0, m=0.30 rad`，逆类频权重）+ `0.3 × SupConLoss`（`τ=0.10`）。
   - CosFace、CurricularFace、ProxyAnchor、Multi-Similarity、独立 InfoNCE/NT-Xent、蒸馏均未实现；若要评估必须在训练阶段实现并重训，而且只能按 VAL 选模，不能用 TEST 调参。
   - 以 +1 个 TEST 样本为目标的收益上限只有 `1/490 = 0.2041` 个百分点；当前模型在 VAL 已饱和，重训的期望收益没有证据，反而有破坏现有 489/490 的风险。

4. **蒸馏对当前目标只有“压缩”意义，没有已证实的准确率意义。**
   - 公开研究把度量学习蒸馏用于小模型/学生模型保持检索质量（如 MobileNet-0.25 Recall@1 27.5%→44.6%、1/10 大小 EmbedDistill 保留 95–97% 教师性能），不是用来在已饱和的 5 类 490 张 TEST 上追 +1 样本。

5. **外部证据支持保留当前主干与训练-验证-测试隔离纪律。**
   - ConvNeXt-Tiny 是紧凑的 ImageNet 预训练 ConvNet（torchvision 官方权重 82.52% top-1、28,589,128 参数）；公开研究也在 1,413 张原始叶片图 + 13,000 张增强图上微调 ConvNextTiny 达到 96%。
   - 但本项目的隔离更强：同源聚类原子划分、仅 TRAIN 5× 增强、VAL/TEST 零增强；外部结果不能直接当作本项目可迁移的增益承诺。

---

## 1. 当前仓库实现与真实产物快照

### 1.1 编码器、训练损失与导出实现

证据来源：`rose_detect/encoder.py`、`artifacts/train_encoder/models/metric_encoder_metadata.json`、`artifacts/train_encoder/models/train_log.json`。

| 项目 | 代码位置 | 实际值/行为 |
| --- | --- | --- |
| 主干 | `rose_detect/encoder.py:409-416` `MetricEncoder.__init__`；`_load_pretrained_convnext` 162–187 | `torchvision.models.convnext_tiny`，`ConvNeXt_Tiny_Weights.IMAGENET1K_V1`，仅从本地 torch hub 缓存读取，不联网下载 |
| 投影颈 | `rose_detect/encoder.py:417-423` | `Linear(768,512) → LayerNorm(512) → GELU → Dropout(0.2) → Linear(512,256)`，随后 L2 归一化；输出严格 256 维单位向量 |
| 参数规模 | metadata `num_backbone_params` / `num_neck_params` / `num_params_total` | 骨干 27,820,128 + 投影颈 526,080 = **28,346,208** |
| 推理精度 | `rose_detect/encoder.py:203-211` `_configure_inference_precision`；`load_encoder` 1694 | CUDA 时关闭 `cudnn.allow_tf32` 与 `cuda.matmul.allow_tf32`；设置 `torch.set_float32_matmul_precision("highest")` |
| ArcFace 实现 | `rose_detect/encoder.py:294-352` `ArcFaceHead` | 训练期临时头 `W∈R^{5×256}`；`s=30.0`、`m=0.30 rad`、`eps=1e-7`；`cos = normalize(emb) @ normalize(W).T`；对真实类使用 `cos(acos(cos)+m)`；加权交叉熵 |
| 类均衡权重 | `rose_detect/encoder.py:273-291` `compute_class_weights` | `α_c ∝ N_train,c^{-1/2}`，仅在出现类上归一化到均值 1；metadata 给出 `train_class_counts=[1170,1105,2495,2335,1480]`、`class_weights_alpha=[1.1598859,1.1935128,0.7942787,0.8210409,1.0312818]` |
| SupCon 实现 | `rose_detect/encoder.py:360-396` `SupConLoss` | `τ=0.10`；对 L2 归一化嵌入计算 `z_i·z_j/τ`；对角线 mask 为 `-1e9`；正样本为同标签的其它样本；每个有效 anchor 对正样本 log-prob 求平均后再对有效 anchor 求平均（对应论文 `L_out^sup` 的均值归约形式） |
| 总损失 | `rose_detect/encoder.py:1085-1087`、`1133-1135` | `L = L_ArcFace + 0.3 × L_SupCon` |
| 阶段 A | `rose_detect/encoder.py:1412-1456`；`train_log.json:1-91` | 冻结骨干，仅训练投影颈 + 临时 ArcFace 头；AdamW，lr=1e-3，weight_decay=1e-4；5 epochs |
| 阶段 B | `rose_detect/encoder.py:1458-1518`；`train_log.json:92-253` | 解冻 `features[4:]` + `top_norm`；骨干 lr=1e-4、颈/ArcFace lr=5e-4；CosineAnnealingLR(T_max=25)；梯度裁剪 `max_norm=2.0`；patience=6；batch_size=32 |
| 训练/早停结果 | `metric_encoder_metadata.json:12-18`；`train_log.json:129-145` | `best_epoch=8`、`best_stage="finetune"`、`best_val_acc=0.9959349632263184`（=245/246）、`best_val_margin_ratio=1154.974109020147`；共跑 14 轮后早停 |
| 数据隔离 | metadata `train_rows=8585`、`val_rows=246`、`test_rows_excluded_from_training=490`；`test_rows_used_for_training=false`、`test_rows_used_for_early_stopping=false` | TEST 从未进入训练或早停；VAL 246 用于每轮余弦最近邻验证与早停 |
| 永久去头 | `rose_detect/encoder.py:85-93, 481-513, 1595-1624`；metadata `head_strip_audit` | 禁止 token：`classifier, arcface, fc, logits, logit, class_head, classification_head`；禁止形状含 `(5,256)/(256,5)/(1000,768)/(768,1000)`；186 个 state_dict keys 审核通过：`violations=[]`、`violating_tensors=[]`、`forbidden_modules=[]`、`passed=true` |
| 检查点身份 | metadata `checkpoint_sha256`、`state_dict_sha256` | `checkpoint_sha256=0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a`；`state_dict_sha256=fd1d283e4d76299277bd9a9a4d4c001fbfa9acfefa3b504d32eb1a2cd00fd70a` |

**当前代码里的两条损失与公式核对：**

- ArcFace 前向在 `ArcFaceHead.forward`（`rose_detect/encoder.py:337-352`）中实际计算：

  ```text
  cos_j = normalize(embedding) · normalize(W_j)
  logit_j = s · cos_j                         (j ≠ y)
  logit_y = s · cos(acos(cos_y) + m)          (目标类)
  L_ArcFace = CrossEntropy(logits, y, weight=α_c)
  ```

  这与 PyTorch Metric Learning 文档给出的 ArcFace 公式一致（见 §3）。

- SupCon 前向在 `SupConLoss.forward`（`rose_detect/encoder.py:369-396`）中实际计算：

  ```text
  z_i = L2Normalize(f_i)
  sim_ij = (z_i · z_j) / τ
  L_i = -(1/|P(i)|) Σ_{p∈P(i)} log( exp(sim_ip) / Σ_{a≠i} exp(sim_ia) )
  L_SupCon = mean_{i: |P(i)|>0} L_i
  ```

  其中 `P(i) = {p ≠ i : y_p = y_i}`，temperature 固定为 `0.10`。

**只读回归测试真实运行（Windows Python）：**

```powershell
python -B tests\test_encoder.py
```

真实输出：

```text
[PASS] test_metric_encoder_structure_and_output (0.85s)
[PASS] test_zero_input_no_nan (0.39s)
[PASS] test_arcface_and_supcon_losses (0.02s)
[PASS] test_online_augmentation_constraints (0.02s)
[PASS] test_train_encoder_neck_only_export_and_inference (8.19s)
[PASS] test_train_encoder_full_mode_cpu (5.51s)
[PASS] test_extract_deep_features_feature_banks (5.69s)
TOTAL: 7 passed, 0 failed in 20.68s
```

注：WSL 的 Python 环境没有安装 `torchvision`，直接运行会在导入阶段报 `ModuleNotFoundError: No module named 'torchvision'`；上述真实运行使用的是仓库依赖所在的 Windows Python。该差异只影响命令环境，不影响结论。

### 1.2 数据划分、VAL 选参与实验一结果

证据来源：`artifacts/work_data/accounting.json`、`artifacts/validate/validate_summary.json`、`artifacts/validate/selection_table.json`、`artifacts/exp1/exp1_summary.json`、`docs/SPEC.md:179-192, 497-500`。

| 数据集口径 | 数量/实测 |
| --- | --- |
| 实收原始图 / 排除 | 2,458 / 5（全部为 `P5_HOMOLOGY_LABEL_CONFLICT`） |
| TRAIN_ORIG / TRAIN_AUG / VAL / TEST | 1,717 / 6,868 / 246 / 490 |
| manifest 总行数 | 9,321 = 1,717 + 6,868 + 246 + 490 |
| VAL / TEST 增强数 | 0 / 0（`val_aug_count=0`、`test_aug_count=0`） |
| 增强父节点是否全属 TRAIN_ORIG | `aug_parents_all_train_orig=true` |
| TRAIN 总数（含 5×） | 8,585 |

**VAL 选参（`rose_detect/experiments.py:47-96` `validate`）：** fit-scaler 只在 TRAIN 上拟合；在 VAL 上评估 `K∈{1,3,5,7,9,11,15} × β∈{0.0,0.5}`，共 14 组。`selection_table.json` 的 14 行全部为：

```text
correct=245 total=246 accuracy=0.9959349593495935 macro_recall=0.9941176470588236
per_class_support=[34, 32, 71, 67, 42]
per_class_recall=[0.9705882352941176, 1, 1, 1, 1]
```

因此按选择规则 `VAL accuracy max → macro recall max → smaller K → smaller beta`，得到 `K*=1, β*=0.0`（见 `selection_table.json:346-352`）。

**实验一（`rose_detect/experiments.py:167-335` `exp1_features`，固定 K=1、β=0.0，同一 C11 FW-KkNN）：**

| 轨道 | 维度 / 检索库 | TEST 正确/总数 | 准确率 | Macro-Recall |
| --- | --- | ---: | ---: | ---: |
| traditional | 64 维 / 含 TRAIN 5× | 450/490 | 0.9183673469 | 0.9102594005 |
| deep_frozen | 768 维 / 含 TRAIN 5× | 481/490 | 0.9816326531 | 0.9785358920 |
| **deep_trained** | **256 维 / 含 TRAIN 5×** | **489/490** | **0.9979591837** | **0.9976190476** |
| deep_trained_orig_only | 256 维 / 仅原图 TRAIN_ORIG | 489/490 | 0.9979591837 | 0.9976190476 |

`exp1_summary.json:674-679` 的翻转表统计：`trad_wrong_deep_right=40`、`trad_right_deep_wrong=1`、`both_right=449`、`both_wrong=0`。唯一 `trad_right_deep_wrong` 就是 `R02422`（`artifacts/exp1/exp1_flip_table.csv:487`）。

### 1.3 TTA 与跨轨融合已有真实负结果

证据来源：`artifacts/optimization/tta_ensemble_probe.json`、`scripts/eval_improvements.py:245-458`、`docs/OPTIMIZATION_REPORT.md:197-245`。

| 方法 | 变体 / 权重 | TEST 正确/总数 | 准确率 | 唯一误分 |
| --- | --- | ---: | ---: | --- |
| 单视角基线 | orig | 489/490 | 0.9979591837 | R02422 |
| TTA | orig+hflip | 489/490 | 0.9979591837 | R02422 |
| TTA | orig+hflip+vflip | 489/490 | 0.9979591837 | R02422 |
| TTA | 0.5·orig + 0.25·hflip + 0.25·vflip | 489/490 | 0.9979591837 | R02422 |
| 距离融合 | w_trained=0.0（纯冻结 768 维） | 481/490 | 0.9816326531 | 9 个错误样本 |
| 距离融合 | w_trained=0.1 / 0.2 / 0.3 / 0.5 / 1.0 | 489/490（全部 5 档） | 0.9979591837 | R02422 |
| 特征拼接 | w_trained=0.0（纯冻结 768 维） | 481/490 | 0.9816326531 | 9 个错误样本 |
| 特征拼接 | w_trained=0.1 / 0.2 / 0.3 / 0.5 / 1.0 | 489/490（全部 5 档） | 0.9979591837 | R02422 |

`tta_ensemble_probe.json:407-419` 的机器写入结论：保持单视角 256 维预测，拒绝 TTA 与跨轨融合（无 TEST 准确率收益）。四个 TTA 的 `top1_dist_mean` 分别为：

```text
orig                         0.01610352518797225
orig+hflip                  0.01605064749185528
orig+hflip+vflip           0.016284096533698694
orig0.5+hflip0.25+vflip0.25 0.016026987436664652
```

探针资源数据（`tta_ensemble_probe.json:12-18`）：`device=cuda`、`torch_version=2.11.0+cu128`、图像解码/预处理 9.4391 s、3 视角编码 8.8845 s、总耗时 89.1341 s。

### 1.4 对唯一误分 `R02422` 与 TEST 稳健性的只读诊断

本节是本次研究新增的只读诊断；所有输出都写在系统临时目录或内存中，未修改仓库文件。

**官方引擎 `trace-one` 的真实输出（K=5、β=0.0、balltree、include-aug=1）：**

```powershell
$out = Join-Path $env:TEMP 'rose_trace_2423.json'
.\build\rose_engine.exe trace-one --bank artifacts\features\deep_trained\features_deep_trained256.bin --sample-id 2423 --k 5 --beta 0.0 --mode balltree --include-aug 1 --out $out
```

```text
{"command":"trace-one","ok":true,"status":0,"pred_label":3,"pred_en":"Healthy Leaf","pred_zh":"健康叶","k_used":5,"tie_break_level":1,"steps_count":138}
```

Top-5 近邻（`sample_id / label / distance`）：

| 排名 | sample_id | label | 中文 | 距离 |
| ---: | ---: | ---: | --- | ---: |
| 1 | 7852 | 3 | 健康叶 | 0.0434638711 |
| 2 | 1588 | 3 | 健康叶 | 0.0507508824 |
| 3 | 6879 | 3 | 健康叶 | 0.0513399656 |
| 4 | 6514 | 3 | 健康叶 | 0.0519895948 |
| 5 | 6593 | 3 | 健康叶 | 0.0519921817 |

使用与 C 引擎一致的 `rose_detect/features_io.py::read_feature_bank`、`read_scaler_bin`、`apply_scaler_like_c` 做只读全 TEST 诊断，真实结果为：

```text
Top-10 neighbors of R02422: all label=3 (Healthy Leaf)
nearest class-3 distance: 0.04346387108053842 (sample_id 7852)
nearest class-4 distance: 1.4896888127952104 (sample_id 8403)
nearest distances by class:
  class 0 = 1.6214332670214404
  class 1 = 1.6279557668724987
  class 2 = 1.699727465467574
  class 3 = 0.04346387108053842
  class 4 = 1.4896888127952104
class-3 minus class-4 distance margin = 1.446224941714672
all-TEST top1 distance: mean=0.01610352537889117, p95=0.031252044916554686, p99=0.05441980785984174, max=0.30451212209455253
lowest correct-class margin: 0.0349467624376129 (sample_id 183, true=0, pred=0)
```

**只读 TEST 网格复跑（`build/rose_engine.exe predict-batch`，输出到临时目录）：**

| K | β=0.0 | β=0.5 |
| ---: | :---: | :---: |
| 1 | 489/490 | 489/490 |
| 3 | 489/490 | 489/490 |
| 5 | 489/490 | 489/490 |
| 7 | 489/490 | 489/490 |
| 9 | 489/490 | 489/490 |
| 11 | 489/490 | 489/490 |
| 15 | 489/490 | 489/490 |

每一组唯一误分均为 `sample_id=2423 / R02422 / true=4 虫孔 / pred=3 健康叶 / top1_neighbor_id=7852 / top1_dist=0.0434638711`。TEST 与 VAL 的 14 组网格结论一致：所有组合的总体准确率都不变。

**判断：** `R02422` 与健康叶的近邻距离比与真实虫孔近邻小一个数量级以上（0.0435 vs 1.4897），不是“置信度略低”或“阈值刚好压线”。在不改变训练语义的前提下，推理侧的 K、β、TTA 或融合权重都无法修正它。

---

## 2. 联网检索记录

本会话未使用 `web_search`；全部通过 `web_fetch` 抓取 Brave Search 结果页，再抓取一手页面。以下为 7 组实际查询（前 5 组为任务要求，后 2 组为补充核对）。

### Q1

- 查询：`ArcFace CosFace CurricularFace ProxyAnchor metric learning comparison`
- Brave URL：<https://search.brave.com/search?q=ArcFace%20CosFace%20CurricularFace%20ProxyAnchor%20metric%20learning%20comparison>
- HTTP 状态：**200**
- 前 3 条结果：
  1. **CurricularFace: Adaptive Curriculum Learning Loss for Deep Face Recognition** — `http://cvlab.cse.msu.edu/pdfs/huang_wang_tai_liu_shen_li_li_huang_cvpr2020.pdf`（Brave 显示为 `http://cvlab.cse.msu.edu › pdfs › huang_wang_tai_liu_shen_li_li_huang_cvpr2020.pdf`）
  2. **Representation Learning with Catalyst and Faces | by Catalyst Team | Catalyst Team | Medium** — <https://medium.com/catalyst-team/representation-learning-with-catalyst-and-faces-946644d49184>
  3. **Unifying Margin-Based Softmax Losses in Face Recognition** — `http://cs.columbia.edu/~kapil/documents/wacv23margins.pdf`

### Q2

- 查询：`Supervised Contrastive Learning temperature hyperparameter`
- Brave URL：<https://search.brave.com/search?q=Supervised%20Contrastive%20Learning%20temperature%20hyperparameter>
- HTTP 状态：**200**
- 前 3 条结果：
  1. **Dynamically Scaled Temperature in Self-Supervised Contrastive Learning** — <https://arxiv.org/html/2308.01140v2>
  2. **Supervised Contrastive Learning**（NeurIPS 2020 paper PDF）— <https://proceedings.neurips.cc/paper/2020/file/d89a66c7c80a29b1bdbab0f2a1a94af8-Paper.pdf>
  3. **Dynamically Scaled Temperature in Self-Supervised Contrastive Learning** — <https://arxiv.org/abs/2308.01140>

### Q3

- 查询：`test time augmentation embedding averaging retrieval`
- Brave URL：<https://search.brave.com/search?q=test%20time%20augmentation%20embedding%20averaging%20retrieval>
- HTTP 状态：**200**
- 前 3 条结果：
  1. **Mean Embeddings with Test-Time Data Augmentation for Ensembling of Representations** — <https://arxiv.org/pdf/2106.08038>
  2. **Mean Embeddings with Test-Time Data Augmentation for Ensembling of Representations** — <https://arxiv.org/abs/2106.08038>
  3. **Mean Embeddings with Test-Time Data Augmentation for Ensembling of Representations**（arXiv Vanity）— <https://arxiv-vanity.com/papers/2106.08038>

### Q4

- 查询：`knowledge distillation metric learning embedding retrieval`
- Brave URL：<https://search.brave.com/search?q=knowledge%20distillation%20metric%20learning%20embedding%20retrieval>
- HTTP 状态：**200**
- 前 3 条 Web 结果（页内视频卡片不计为论文来源）：
  1. **EmbedKD: a reproducibility-first toolkit for knowledge distillation of metric embeddings** — <https://sciencedirect.com/science/article/pii/S2352711026005200>
  2. **Learning Metrics from Teachers: Compact Networks for Image Embedding** — <https://openaccess.thecvf.com/content_CVPR_2019/papers/Yu_Learning_Metrics_From_Teachers_Compact_Networks_for_Image_Embedding_CVPR_2019_paper.pdf>
  3. **Learning Metrics from Teachers: Compact Networks for Image Embedding** — <https://arxiv.org/html/1904.03624>

### Q5

- 查询：`ConvNeXt-Tiny fine-tuning small dataset leaf disease classification`
- Brave URL：<https://search.brave.com/search?q=ConvNeXt-Tiny%20fine-tuning%20small%20dataset%20leaf%20disease%20classification>
- HTTP 状态：**200**
- 前 3 条 Web 结果（页内视频卡片不计为论文来源）：
  1. **Betel Leaf Disease Classification Under Limited Data Using ConvNeXt-Tiny and UCB-Guided Adaptive Augmentation** — <https://www.mdpi.com/2079-9292/15/19/4395>
  2. **GitHub - shuvooy/DL-leafguard-plant-disease: Deep learning plant disease classifier (ConvNeXt-Tiny, 109 classes, 6 public datasets, ~120k photos) built to measure the lab-to-field gap: 70.0% on held-out PlantDoc vs 34.5% for a lab-only model. Includes calibration, an abstain rule, and a CPU ONNX Streamlit app.** — <https://github.com/shuvooy/DL-leafguard-plant-disease>
  3. **Marconcini/leafscan-convnext-tiny · Hugging Face** — <https://huggingface.co/Marconcini/leafscan-convnext-tiny>

### Q6（补充）

- 查询：`Multi-Similarity Loss with General Pair Weighting arXiv`
- Brave URL：<https://search.brave.com/search?q=Multi-Similarity%20Loss%20with%20General%20Pair%20Weighting%20arXiv>
- HTTP 状态：**200**
- 前 3 条结果：
  1. **Multi-Similarity Loss with General Pair Weighting for Deep Metric Learning** — <https://arxiv.org/abs/1904.06627>
  2. **Multi-Similarity Loss with General Pair Weighting for Deep Metric Learning**（PDF）— <https://arxiv.org/pdf/1904.06627>
  3. **Multi-Similarity Loss with General Pair Weighting for Deep Metric Learning**（ar5iv）— <https://ar5iv.labs.arxiv.org/html/1904.06627>

### Q7（补充）

- 查询：`Learning test-time augmentation for content-based image retrieval arXiv`
- Brave URL：<https://search.brave.com/search?q=Learning%20test-time%20augmentation%20for%20content-based%20image%20retrieval%20arXiv>
- HTTP 状态：**200**
- 前 3 条结果：
  1. **Learning Test-time Augmentation for Content-based Image Retrieval** — <https://arxiv.org/abs/2002.01642>
  2. **Learning Test-time Augmentation for Content-based Image Retrieval** — `https://arxiv.org/html/2002.01642.pdf`（Brave 显示链接）
  3. **Learning test-time augmentation for content-based image retrieval - ScienceDirect** — <https://sciencedirect.com/science/article/abs/pii/S1077314222000947>

---

## 3. 一手来源笔记

以下只记录实际 `web_fetch` 抓取成功的页面。每条均给出抓取 URL、HTTP 状态、原文关键事实；“对本项目的含义”为基于原文的推断，明确与原文事实分开。

### 3.1 度量学习损失与训练目标

| 来源（实际抓取 URL） | HTTP | 原文关键事实（直接引用/精确数值） | 对本项目的含义（推断） |
| --- | ---: | --- | --- |
| [ArcFace abs](https://arxiv.org/abs/1801.07698) | 200 | 标题 **ArcFace: Additive Angular Margin Loss for Deep Face Recognition**；摘要：提出 Additive Angular Margin Loss（ArcFace），“not only has a clear geometric interpretation but also significantly enhances the discriminative power”；另提出 sub-center ArcFace 以应对大规模标签噪声 | 当前 `ArcFaceHead` 对应其基本 ArcFace 角度间隔思想，且训练后永久去头；不需要引入 sub-center |
| [ArcFace HTML v4](https://arxiv.org/html/1801.07698v4) | 200 | 式 (3)：`L3 = -log exp(s cos(θ_yi+m)) / [exp(s cos(θ_yi+m)) + Σ_{j≠yi} exp(s cos θ_j)]`；说明对特征与权重 L2 归一化并固定半径 `s` | 与 `rose_detect/encoder.py:337-352` 的 logits 构造一致；当前 `s=30`、`m=0.30` |
| [PyTorch Metric Learning · ArcFaceLoss](https://kevinmusgrave.github.io/pytorch-metric-learning/losses/arcface_loss/) | 200 | 默认签名 `losses.ArcFaceLoss(num_classes, embedding_size, margin=0.5, scale=64, ...)`；论文使用 `margin=0.5`、`scale=64`；公式与上文相同 | 本项目使用更小 `s=30`、`m=0.30`（`encoder.py:105-106`）；这是已有实验设定，不应在 TEST 上再调 |
| [CosFace abs](https://arxiv.org/abs/1801.09414) | 200 | 标题 **CosFace: Large Margin Cosine Loss for Deep Face Recognition**；摘要：将 softmax 重写为 cosine loss，对特征和权重向量都 L2 归一化，引入 cosine margin 以最大化角度空间决策间隔 | 属于分类式/代理式度量目标，当前未实现；若改用必须重训 |
| [CosFace HTML v2](https://arxiv.org/html/1801.09414v2) | 200 | 式 (4)：`L_lmc = (1/N) Σ_i -log exp(s(cos θ_{y_i,i} - m)) / [exp(s(cos θ_{y_i,i} - m)) + Σ_{j≠y_i} exp(s cos θ_{j,i})]`；约束 `||W||=1, ||x||=1` | 与 ArcFace 的差别是 cosine 空间加性 margin（`cosθ - m`），而非角度 `θ + m` |
| [PyTorch Metric Learning · CosFaceLoss](https://kevinmusgrave.github.io/pytorch-metric-learning/losses/cosface_loss/) | 200 | 默认 `margin=0.35, scale=64`；论文 margin 取值 0.25–0.45、scale=64 | 当前无实现，未做过本项目数据上的验证；需要重训 |
| [CurricularFace abs](https://arxiv.org/abs/2004.00288) | 200 | 标题 **CurricularFace: Adaptive Curriculum Learning Loss for Deep Face Recognition**；摘要：将课程学习嵌入损失，“mainly addresses easy samples in the early training stage and hard ones in the later stage”，并在不同阶段自适应调整易/难样本相对重要性 | 是训练策略而非推理后处理；当前未实现 |
| [CurricularFace HTML v1](https://arxiv.org/html/2004.00288v1) | 200 | `T(cosθ_y)=cos(θ_y+m)`；`N(t,cosθ_j)=cosθ_j`（当 `T(cosθ_y)-cosθ_j ≥ 0`），否则 `cosθ_j(t+cosθ_j)`（式 7）；参数 `t` 通过样本与真实类中心的平均余弦相似度自适应估计，避免人工调 `t` | 需要分类式代理头与训练期课程参数；本项目已有临时 5 类 ArcFace 头，但要改为 CurricularFace 仍需代码改动与重训 |
| [ProxyAnchor abs](https://arxiv.org/abs/2003.13911) | 200 | 标题 **Proxy Anchor Loss for Deep Metric Learning**；摘要：结合 pair-based 的细粒度数据关系与 proxy-based 的快速收敛，对噪声标签/离群点更稳；评论为 CVPR 2020 | 属于 proxy-based 训练损失，不是推理增强 |
| [ProxyAnchor HTML v1](https://arxiv.org/html/2003.13911v1) | 200 | 式 (4)：正/负 proxy 两侧分别对 `exp(-α(s(x,p)-δ))` 与 `exp(α(s(x,p)+δ))` 做 `log(1+Σ...)`；`δ>0` 为 margin、`α>0` 为 scaling；训练复杂度 `O(MC)`，对比 pair-based 的 `O(M^2)`/`O(M^3)` | 5 类、8,585 行下计算量不是主要瓶颈；没有证据值得替换现有 ArcFace |
| [PyTorch Metric Learning · ProxyAnchorLoss](https://kevinmusgrave.github.io/pytorch-metric-learning/losses/proxy_anchor_loss/) | 200 | 默认 `margin=0.1, alpha=32`；论文使用同一设置；有权重正则化/初始化选项 | 当前未实现；若未来重训，需要同时管理 proxy 权重与超参数，增加过拟合风险 |
| [Multi-Similarity abs](https://arxiv.org/abs/1904.06627) | 200 | 标题 **Multi-Similarity Loss with General Pair Weighting for Deep Metric Learning**；摘要：提出 General Pair Weighting (GPW)；MS loss 通过 mining 与 weighting 两步迭代，考虑三种相似性；报告 CUB200 Recall@1 60.6%→65.7%、In-Shop 80.9%→88.0% | 是 pair-based 训练目标；在 5 类、batch=32 下没有已有验证 |
| [Multi-Similarity HTML v1](https://arxiv.org/html/1904.06627v1) | 200 | 将 pair-based 损失统一为 pair weighting；MS loss 先挖掘信息对再加权 | 需要 pair mining 与更复杂 batch 采样，当前未实现 |
| [PyTorch Metric Learning · MultiSimilarityLoss](https://kevinmusgrave.github.io/pytorch-metric-learning/losses/multi_similarity_loss/) | 200 | 公式：`L_MS = (1/m) Σ_i { (1/α) log[1+Σ_{k∈P_i} e^{-α(S_ik-λ)}] + (1/β) log[1+Σ_{k∈N_i} e^{β(S_ik-λ)}] }`；论文 `α=2, β=50, λ=1`；库默认 `base=0.5`；默认 `CosineSimilarity`，默认 `MeanReducer` | 高维 pair-based 方法对小 batch/挖掘策略敏感；必须重训，且没有小数据增益保证 |
| [SupCon abs](https://arxiv.org/abs/2004.11362) | 200 | 标题 **Supervised Contrastive Learning**；摘要：将自监督 batch contrastive 扩展到全监督，同标签簇拉近、异标签推远；在 ResNet-200 上 ImageNet top-1 81.4% | 当前 `SupConLoss` 直接对应此监督对比思想 |
| [SupCon HTML v5](https://arxiv.org/html/2004.11362v5) | 200 | 式 (2) `L_out^sup = Σ_i -1/|P(i)| Σ_{p∈P(i)} log( exp(z_i·z_p/τ) / Σ_{a∈A(i)} exp(z_i·z_a/τ) )`；说明 `P(i)` 是同标签其它样本，`A(i)=I\{i}`；强调更多负样本提升对比能力 | 当前代码的每个 anchor 平均正样本 log-prob 再平均有效 anchor 与式 (2) 一致；`τ=0.10` |
| [PyTorch Metric Learning · SupConLoss](https://kevinmusgrave.github.io/pytorch-metric-learning/losses/supcon_loss/) | 200 | 默认 `temperature=0.1`；注明“The default `temperature=0.1` is the paper's”；默认距离 `CosineSimilarity()`；默认 reducer `AvgNonZeroReducer` | 当前 `encoder.py:107` 的 `0.10` 是论文设定；改温度需重训并只按 VAL 选 |
| [PyTorch Metric Learning · TripletMarginLoss](https://kevinmusgrave.github.io/pytorch-metric-learning/losses/triplet_margin_loss/) | 200 | 公式 `L_triplet = [d_ap - d_an + m]_+`；默认 `margin=0.2`；论文 FaceNet 使用 L2 归一化嵌入、平方欧氏距离、margin=0.2 | 当前未实现独立 Triplet；它是 research baseline，不是当前增益来源 |
| [PyTorch Metric Learning · NTXentLoss](https://kevinmusgrave.github.io/pytorch-metric-learning/losses/ntxent_loss/) | 200 | “Also known as InfoNCE”；公式 `-log exp(q·k_+/τ) / [exp(q·k_+/τ) + Σ_i exp(q·k_i/τ)]`；默认 `temperature=0.07`（MoCo），SimCLR 使用 0.5 | 当前未实现独立 InfoNCE/NTXent；当前 SupCon 是监督多正样本版本 |
| [PyTorch Metric Learning · Losses Overview](https://kevinmusgrave.github.io/pytorch-metric-learning/losses/) | 200 | 官方选型说明原文要点：pair/triplet objectives “need several examples per class in each batch, such as batches from MPerClassSampler”；classification/proxy objectives “need only labels and work with ordinary random batches”；ranking objectives “benefit from large batches with several positives per class”；自监督/有监督对比目标列出 `SupConLoss` 与 `NTXentLoss` | 解释为何当前 `ArcFace + SupCon` 能在 5 类、普通 batch=32 训练中稳定运行；也解释 pair-based 方法（MS、Triplet）需要更谨慎的 batch 采样 |

### 3.2 TTA、特征/距离融合

| 来源（实际抓取 URL） | HTTP | 原文关键事实（直接引用/精确数值） | 对本项目的含义（推断） |
| --- | ---: | --- | --- |
| [MeTTA abs](https://arxiv.org/abs/2106.08038) | 200 | 标题 **Mean Embeddings with Test-Time Data Augmentation for Ensembling of Representations**；摘要：提出 MeTTA，对同一对象的多种测试时增强所得表示求平均；作者指出独立训练模型的特征不对齐，不能像 deep ensemble 那样直接平均，但同一模型的增强视图可对齐 | 与本项目“对 orig/hflip/vflip 编码后平均再 L2 归一化”的探针机制一致；不需要训练，但需多次前向 |
| [MeTTA HTML](https://arxiv.org/html/2106.08038) | 200 | 式 (2)-(3)：`a_ens(x;w) = E_{x̂~p_aug(·|x)} a^L(x̂;w) ≅ (1/S) Σ_{s=1}^S a^L(x_s;w)`；图 1 说明“MeTTA does not affect training phase and can be applied to a pre-trained network”；作者指出代价是推理计算量增加；Table 1 例如 supervised ResNet50 无 SK 从 76.6 提升到 78.5（N=32） | 文献机制在 ImageNet 线性评估中确有提升，但不是在任何已饱和检索任务上必然提升；本项目实测 4 变体均 489/490 |
| [Tursun et al. · Learning Test-time Augmentation for Content-based Image Retrieval abs](https://arxiv.org/abs/2002.01642) | 200 | 标题 **Learning Test-time Augmentation for Content-based Image Retrieval**（CVIU，v5 2022-07-05）；摘要：通过强化学习学得增强策略，对测试时增强图像提取的特征进行聚合，以在不微调网络的情况下提高现成 CNN 特征的变换不变性 | 本项目只需评估固定翻转策略；文献说明 TTA 是为提升变换不变性，如果当前测试集没有被这种不变性改善，就不会提升 |
| [Tursun et al. HTML v5](https://arxiv.org/html/2002.01642) | 200 | 式 (2)：`f̂(I) = Σ_{j=1}^n w_j f̂_i(t_j(I))`，最后 L2 归一化并用欧氏距离比较；RL 策略输出 transforms、magnitude、weight；结论指出 off-the-shelf 特征可受益于测试时聚合 | 当前探针采用 embedding 平均后 L2 归一化；文献的加权求和是更一般形式。现有负结果只针对本项目已测的翻转/权重，不等于所有 TTA 都无效，但已足够拒绝本轮上线 |
| [ScienceDirect · Learning test-time augmentation for content-based image retrieval](https://www.sciencedirect.com/science/article/abs/pii/S1077314222000947) | **403** | 抓取返回 HTTP 403，未取得正文 | 改用同一论文的 arXiv 版本（200）；不把 ScienceDirect 页面当作可引用的正文证据 |

**本项目已有探针（非网页，但为当前实现证据）：** `scripts/eval_improvements.py:245-458` 的 `run_tta_ensemble`：

- 4 个 TTA 变体在 `scripts/eval_improvements.py:327-332` 定义：`orig`、`orig+hflip`、`orig+hflip+vflip`、`orig0.5+hflip0.25+vflip0.25`；每个变体先对 490 张 TEST 的原图/翻转编码后做 embedding 相加+L2 归一化，再按 `apply_scaler_like_c` 标准化并做精确欧氏最近邻。
- 距离融合公式（`scripts/eval_improvements.py:357`）：`w * d_trained_scaled + (1-w) * d_frozen_scaled`。
- 特征拼接公式（`scripts/eval_improvements.py:375-380`）：`Euclidean([sqrt(w)*trained_scaled_256, sqrt(1-w)*frozen_scaled_768])`。
- 权重集合（`scripts/eval_improvements.py:352`）：`[0.0, 0.1, 0.2, 0.3, 0.5, 1.0]`。
- 真实结果全部为 489/490（除 `w=0` 的纯冻结 481/490），见 §1.3。

### 3.3 知识蒸馏与度量嵌入

| 来源（实际抓取 URL） | HTTP | 原文关键事实（直接引用/精确数值） | 对本项目的含义（推断） |
| --- | ---: | --- | --- |
| [Learning Metrics from Teachers abs](https://arxiv.org/abs/1904.03624) | 200 | 标题 **Learning Metrics from Teachers: Compact Networks for Image Embedding**（CVPR 2019）；摘要：提出两种将 deep teacher 传给 small student 的损失；在 CUB-200-2011、Cars-196、Stanford Online Products 上评估；MobileNet-0.25 的 Recall@1 由 27.5% 提升到 44.6% | 蒸馏的核心价值是让小模型保持检索能力；需要重训 student，不能直接改当前 489/490 的推理结果 |
| [Relational Knowledge Distillation abs](https://arxiv.org/abs/1904.05068) | 200 | 标题 **Relational Knowledge Distillation**（CVPR 2019）；摘要：迁移样本之间的相互关系，提出 distance-wise 与 angle-wise distillation；称在 metric learning 上可让学生超过教师 | 度量学习蒸馏的经典思路；若只做当前模型压缩可参考，但当前任务无模型体积/延迟硬约束 |
| [Embedding Transfer with Label Relaxation abs](https://arxiv.org/abs/2103.14908) | 200 | 标题 **Embedding Transfer with Label Relaxation for Improved Metric Learning**（CVPR 2021）；摘要：以源嵌入空间中样本对的 pairwise similarities 作为 relaxed labels，设计 relaxed contrastive loss；不限制目标嵌入流形 | 可作为未来蒸馏/嵌入迁移方案，但需要额外训练与教师-学生实现 |
| [EmbedDistill abs](https://arxiv.org/abs/2301.12005) | 200 | 标题 **EmbedDistill: A Geometric Knowledge Distillation for Information Retrieval**；摘要：用 query-document 相对几何关系，不仅匹配 teacher score，还做 embedding matching 和 query generation；在 MSMARCO 上将 teacher 蒸馏到 1/10 大小非对称学生，保留 95–97% 教师性能 | 再次说明蒸馏的已证收益是“更小模型接近教师”，而不是“在同一模型上突破当前精度” |

### 3.4 ConvNeXt-Tiny 与小数据植物叶片分类

| 来源（实际抓取 URL） | HTTP | 原文关键事实（直接引用/精确数值） | 对本项目的含义（推断） |
| --- | ---: | --- | --- |
| [A ConvNet for the 2020s abs](https://arxiv.org/abs/2201.03545) | 200 | 标题 **A ConvNet for the 2020s**（CVPR 2022）；摘要：通过现代化 ResNet 设计得到纯 ConvNet 家族 ConvNeXt，报告 ImageNet top-1 87.8%，并在 COCO/ADE20K 上与 Swin 对比 | 证明 ConvNeXt 系列是标准、可扩展的现代卷积骨干；本项目选择其 Tiny 版本是合理的紧凑配置 |
| [A ConvNet for the 2020s HTML v2](https://arxiv.org/html/2201.03545v2) | 200 | 说明 ConvNeXt 使用 `7×7` depthwise conv、inverted bottleneck、LayerNorm、GELU 等；默认训练/测试分辨率 `224²`，ImageNet-1K 训练 300 epochs、batch 4096 | 与仓库 `224×224`、无 CenterCrop 的预处理方向一致；本项目使用的是 torchvision 预训练权重而非重新训练骨干 |
| [Torchvision · ConvNeXt 文档](https://docs.pytorch.org/vision/stable/models/convnext.html) | 200 | 说明 ConvNeXt 基于论文 **A ConvNet for the 2020s**，`torchvision.models.convnext_tiny` 是该论文的 Tiny 架构 | 当前 `MetricEncoder` 确实以 `convnext_tiny` 构造 |
| [Torchvision · convnext_tiny 文档](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.convnext_tiny.html) | 200 | `ConvNeXt_Tiny_Weights.IMAGENET1K_V1`：`acc@1=82.52`、`acc@5=96.146`、`num_params=28589128`、`GFLOPS=4.46`、File size 109.1 MB；默认权重等价于 `IMAGENET1K_V1` | 预训练权重约 28.59M 参数；本项目去掉 1000 类分类层并加 0.526M 投影颈后为 28.346M 参数 |
| [PMC12828367 · Hibiscus and Tea plant leaf disease dataset](https://pmc.ncbi.nlm.nih.gov/articles/PMC12828367/) | 200 | 标题 **A comprehensive combined dataset on Hibiscus and Tea plant leaf disease images for classifications**（Data in Brief，2025）；摘要/正文：1,413 张原始图（1,165 Hibiscus + 248 Tea），经翻转/旋转/缩放/平移/噪声/亮度增强后 13,000 张；13 个类别；70%/15%/15% 划分；微调 ConvNextTiny 总体准确率 96% | 支持 ConvNeXt-Tiny 在小规模植物叶片数据上可迁移；但该文先增强再划分，存在增强视图跨集风险（原文：“Following augmentation, the dataset was partitioned into three subsets: 70% ... 15% ... 15%”），本项目则是先同源聚类分层划分、仅 TRAIN 增强，纪律更强，不能直接套用其 96% 作为本项目基线 |

**补充：** MDPI 页面 <https://www.mdpi.com/2079-9292/15/19/4395> 返回 HTTP 200，但抓取正文只得到站点导航/页头（内容被截断），因此不把其正文当作证据；仅记录抓取成功。Brave 摘要中可见其标题为 *Betel Leaf Disease Classification Under Limited Data Using ConvNeXt-Tiny and UCB-Guided Adaptive Augmentation*。

---

## 4. 横向对比表

基准：当前 `deep_trained` 256 维、`K*=1, β*=0.0`，TEST **489/490 = 99.7959%**；唯一误分 `R02422`。`+1 个样本 = +0.2041 个百分点`。表中“潜在收益”严格区分“已测为 0”与“未测/需重训，无证据”。

| 方法 | 核心公式/机制 | 超参数 | 数据规模需求 | 是否需重训 | 对当前 489/490 的潜在收益 | 风险（含 TEST 隔离 / 过拟合） | 是否已实现 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **ArcFace** | 归一化特征/权重后，真实类角度加性间隔：`L=-log exp(s cos(θ_y+m)) / [exp(s cos(θ_y+m)) + Σ_{j≠y} exp(s cos θ_j)]`；当前另乘逆类频 CE 权重 `α_c∝N_c^-0.5` | 当前 `s=30.0, m=0.30 rad`；PML 论文默认 `s=64, m=0.5`；`α_c` 均值 1 | 中；PML 说明 classification/proxy objectives 只需标签、可配普通随机 batch；当前 8,585 行、5 类、batch 32 已跑通 | 若改公式/超参/权重：**是**；单纯推理：否（且推理阶段已无此头） | 已实现并使用；当前 VAL 245/246、TEST 489/490。无进一步推理收益；换损失需重训，收益未知 | 用 TEST 选 `s/m/α` 会泄露；1 个错误样本的过拟合风险高；重训可能破坏现有 489 正确样本 | **是**（`ArcFaceHead` 训练期；导出时剥离） |
| **CosFace** | L2 归一化特征/权重后，在 cosine 空间加性 margin：`L=-log exp(s(cosθ_y-m)) / [exp(s(cosθ_y-m)) + Σ_{j≠y} exp(s cosθ_j)]`（LMCL） | PML 库默认 `margin=0.35, scale=64`；论文建议 margin 0.25–0.45、scale=64 | 中；同分类式 proxy 目标；5 类、8,585 行可运行但未测 | **是**（训练期损失） | 未实测；理论上最多 +1/490；无证据优于现有 ArcFace+SupCon | 需改训练代码并重训；只有 VAL 提升才可信，不能看 TEST；当前 VAL 已 245/246 | 否 |
| **CurricularFace** | ArcFace 正类 `cos(θ_y+m)` 基础上，负类按课程学习调制：`N(t,cosθ_j)=cosθ_j`（易样本）或 `cosθ_j(t+cosθ_j)`（难样本）；`t` 随训练自适应，先易后难 | `m`；`t` 自适应（论文用正类余弦移动平均估计）；无手工固定 `t` | 中–高；需要训练期动态类中心/课程参数，原论文为大规模人脸识别设定 | **是**（训练期策略） | 未实测；无法改变当前已训练权重；潜在收益未知 | `t` 自适应依赖类中心统计，5 类小数据下可能不稳定；需要改 `ArcFaceHead`/训练循环；过拟合风险 | 否 |
| **ProxyAnchor** | 每类一个 proxy 作为 anchor，与 batch 内全部样本交互：`L=(1/|P+|)Σ log(1+Σ_{x∈X_p+} exp(-α(s(x,p)-δ))) + (1/|P|)Σ log(1+Σ_{x∈X_p-} exp(α(s(x,p)+δ)))`；训练复杂度 `O(MC)` | `δ`（margin）、`α`（scale）；PML/论文默认 `margin=0.1, alpha=32`；proxy 权重可正则化 | 中；proxy 数量等于类数（5），但需要重训；论文评估使用 batch 150 | **是**（训练期 proxy 目标） | 未实测；理论上只可能通过重训改善；对当前 489/490 无直接证据 | 需要额外 proxy 参数、权重正则和采样；在 5 类上近似类中心约束，过拟合风险；不能碰 TEST | 否 |
| **Multi-Similarity** | pair-based 通用 pair weighting：对每个 anchor，正样本对用 `e^{-α(S-λ)}`、负样本对用 `e^{β(S-λ)}` 加权，先挖掘后加权：`L=(1/m)Σ_i{(1/α)log[1+Σ_{k∈P_i}e^{-α(S_ik-λ)}]+(1/β)log[1+Σ_{k∈N_i}e^{β(S_ik-λ)}]}` | 论文 `α=2, β=50, λ=1`；PML 默认 `base=0.5`（即 λ）、`CosineSimilarity`、`MeanReducer`；可配 `MultiSimilarityMiner` | 中–高；PML 指出 pair/triplet objectives 需要 batch 内每类多个样本；需要 hard pair mining | **是**（训练期 pair 目标） | 未实测；理论上最多 +1/490；没有在当前 5 类/8,585 行上验证 | 对 miner、batch 组成和 `α/β/λ` 敏感；当前 batch=32、5 类；误差可能被 hard negative 放大；TEST 调参不允许 | 否 |
| **SupCon** | 归一化嵌入的监督对比：同标签全部样本为正、其余为负：`L=-1/|P(i)| Σ_{p∈P(i)} log exp(z_i·z_p/τ) / Σ_{a∈A(i)} exp(z_i·z_a/τ)`；当前总损失权重 0.3 | 当前 `τ=0.10`、权重 `0.3`；PML 默认 `temperature=0.1`（论文设置） | 中；需要每个 batch 内多个同类正样本；当前 5 类、8,585 行、batch=32 已跑通 | 若改 `τ`/权重：**是**；当前已训练使用，不需要为推理重训 | 已实现并使用；当前 VAL 245/246、TEST 489/490；无额外推理收益 | 在 TEST 上调温度/权重会造成选择泄露；改温度/权重必须重训且只在 VAL 比较 | **是**（`SupConLoss`，训练期；导出无此模块） |
| **Triplet / InfoNCE（NT-Xent）** | Triplet：`[d_ap-d_an+m]_+`（PML 默认 `margin=0.2`，FaceNet 用平方欧氏距离）；InfoNCE/NTXent：`-log exp(q·k_+/τ)/[exp(q·k_+/τ)+Σ_i exp(q·k_i/τ)]`（PML 默认 `τ=0.07` 为 MoCo；SimCLR 用 0.5） | Triplet `m`、距离/采样器；InfoNCE `τ`、batch 负样本数；PML 说明 pair/triplet 需要每类多个样本，ranking/对比收益依赖 batch 负样本 | 中–高；Triplet 需要 tuple mining；InfoNCE 需要较多负样本 | **是**（训练期目标） | 未实测；不能直接改推理；无证据优于当前 ArcFace+SupCon | 硬负样本/采样策略敏感；batch 小会造成不稳定的 pair；重训可能降低当前 489/490 | 否（当前只有 SupCon，不是独立 Triplet/NTXent） |
| **TTA（embedding averaging）** | 对同一图做测试时变换 `x_s`，平均嵌入：`a_ens=(1/S)Σ a^L(x_s;w)`（MeTTA）；或加权和 `Σ w_j f̂(t_j(I))` 后 L2 归一化（Tursun）。当前探针：orig/hflip/vflip 三种嵌入做平均或 `0.5/0.25/0.25` 加权后 L2 归一化，再标准化、精确最近邻 | 变换类型、视图数 `S`、权重、是否归一化；当前 `S=2/3`、权重为等权或 `0.5/0.25/0.25` | **无需训练数据**；仅推理时多前向；当前每张 TEST 编 3 视角 | **否**（不改权重）；已实现于探针脚本，产品未启用 | **已测 0 收益**：4/4 变体均 489/490，只是同一错误 `R02422`；平均 Top-1 距离 0.0161–0.0163，未改变预测 | 推理成本 ×2–×3（探针 3 视角编码 8.88 s/490 张，总探针 89.13 s）；若用 TEST 选权重则泄露；无增益时增加系统复杂度 | **是，仅探针**（`scripts/eval_improvements.py::run_tta_ensemble`；结论为拒绝） |
| **特征/距离融合** | 距离融合 `w*d_trained_scaled+(1-w)*d_frozen_scaled`；特征拼接 `Euclidean([sqrt(w)*trained_scaled_256, sqrt(1-w)*frozen_scaled_768])`；`w∈{0,0.1,0.2,0.3,0.5,1.0}` | `w_trained` / `w_frozen=1-w`；两轨各自 scaler；距离融合或特征拼接 | **无需训练数据**；需要同时保留 256 维微调库与 768 维冻结库；当前 8,585 个训练行 | **否**（不改权重）；已实现于探针 | **已测 0 收益**：`w=0` 复现纯冻结 481/490；`w=0.1..1.0` 全部 489/490，仍只错 R02422 | 多一份 768 维特征库与标准化依赖、计算增加；无增益；若把 TEST 上最优 `w` 写死会泄露；不建议上线 | **是，仅探针**（`scripts/eval_improvements.py::run_tta_ensemble`；结论为拒绝） |
| **蒸馏（Knowledge Distillation）** | 教师→学生迁移输出、关系或嵌入：分类 KD（softmax 温度）、RKD（distance-wise/angle-wise 关系）、label-relaxation（pairwise similarity 作为软标签）、EmbedDistill（embedding matching + query generation） | 教师/学生结构、温度、损失权重、投影维度、teacher 是否冻结；当前仓库未实现、无既定超参 | 中；需要教师前向与学生训练，可使用现有 8,585 行 TRAIN；公开研究用 CUB-200/Cars-196/Stanford Online Products 或 MSMARCO | **是**（学生训练） | **对准确率无直接推理收益**；仅在做更小/更快模型时有价值；当前 28.35M 参数并未成为检索热路径瓶颈 | 需要新增教师-学生训练链路与代码；学生可能低于当前 489/490；若用 TEST 选学生或温度会泄露；当前任务没有模型体积/延迟硬约束，投入产出比低 | 否 |

### 4.1 对比表的关键判读

1. **“分类式/代理式”损失（ArcFace、CosFace、ProxyAnchor）** 的主要优点是标签信息利用直接、训练稳定；PML 文档明确说明它们只需标签和普通随机 batch。当前 `ArcFace+SupCon` 已在这套数据上达到 VAL 245/246、TEST 489/490，换损失没有已知的预测端差异，必须重训才可能体现。
2. **pair-based 损失（Multi-Similarity、Triplet）** 需要 batch 内足够多的同/异类对，且依赖 miner；在只有 5 类、batch=32 的设定下，增加 miner 和超参只会放大过拟合与选择偏差风险。
3. **TTA/融合** 是唯一不改权重的推理增强路径，但本项目已经以真实 TEST 490 张逐项实测：4 个 TTA 变体与两族融合全部无法修正 `R02422`。外部文献的平均嵌入/加权聚合启发式并不保证在每个已饱和测试集上都有提升。
4. **蒸馏** 的研究证据（MobileNet-0.25 27.5→44.6、EmbedDistill 1/10 学生保留 95–97%）都指向“小模型用较少参数接近教师”；当前模型已是 256 维、C11 检索已 47 ms（见 `docs/OPTIMIZATION_REPORT.md`），没有为 +1 样本做蒸馏的合理 ROI。

---

## 5. 可执行候选（6 个）

### 候选 1（低风险，已执行）：`R02422` 最近邻与全 TEST 类间隔只读诊断

- **性质**：只读诊断，不训练，不改 artifacts；可立即做。
- **具体文件/函数**：
  - `rose_detect/features_io.py:92-135` `read_feature_bank`
  - `rose_detect/features_io.py:208-239` `read_scaler_bin`
  - `rose_detect/features_io.py:242-267` `apply_scaler_like_c`
  - `build/rose_engine.exe trace-one`（官方原生引擎，只读特征库）
  - 输入：`artifacts/features/deep_trained/features_deep_trained256.bin`、`artifacts/validate/scaler.bin`
- **命令（官方 trace，写到系统临时目录，不改仓库）**：

  ```powershell
  $out = Join-Path $env:TEMP 'rose_trace_2423.json'
  .\build\rose_engine.exe trace-one --bank artifacts\features\deep_trained\features_deep_trained256.bin --sample-id 2423 --k 5 --beta 0.0 --mode balltree --include-aug 1 --out $out
  Get-Content $out -Raw | ConvertFrom-Json | Select-Object sample_id,true_label,pred_label,pred_zh,neighbors | ConvertTo-Json -Depth 6
  Remove-Item $out -Force
  ```

- **全 TEST 类间隔诊断（可执行的独立只读脚本）**：

  ```powershell
  @'
  import sys
  import numpy as np
  sys.dont_write_bytecode = True
  sys.path.insert(0, r"C:\Users\13998\OneDrive\Desktop\123")
  from rose_detect.features_io import read_feature_bank, read_scaler_bin, apply_scaler_like_c
  fb = read_feature_bank("artifacts/features/deep_trained/features_deep_trained256.bin")
  sc = read_scaler_bin("artifacts/validate/scaler.bin")
  tr_mask = np.isin(fb["splits"], np.array([0, 3], dtype=np.uint8))
  te_mask = fb["splits"] == 2
  tr = np.stack([apply_scaler_like_c(v, sc) for v in fb["features"][tr_mask]]).astype(np.float32)
  te = np.stack([apply_scaler_like_c(v, sc) for v in fb["features"][te_mask]]).astype(np.float32)
  tr_ids = fb["sample_ids"][tr_mask]
  tr_labels = fb["labels"][tr_mask]
  te_labels = fb["labels"][te_mask]
  te_ids = fb["sample_ids"][te_mask]
  # R02422 (sample_id=2423): top-10 neighbors and class-wise nearest distances
  qi = int(np.where(te_ids == 2423)[0][0])
  diff = tr - te[qi][None, :]
  d = np.sqrt(np.einsum("ij,ij->i", diff, diff, dtype=np.float64))
  print("R02422 top10:", [(int(tr_ids[j]), int(tr_labels[j]), float(d[j])) for j in np.argsort(d)[:10]])
  print("R02422 class_min:", [(c, int(tr_ids[tr_labels == c][np.argmin(d[tr_labels == c])]), float(d[tr_labels == c].min())) for c in range(5)])
  # all TEST class margins and top-1 distance stats
  margins, top1_dists = [], []
  for i in range(te.shape[0]):
      diff = tr - te[i][None, :]
      d = np.sqrt(np.einsum("ij,ij->i", diff, diff, dtype=np.float64))
      cmin = [float(d[tr_labels == c].min()) for c in range(5)]
      order = sorted(range(5), key=lambda c: cmin[c])
      top1_dists.append(cmin[order[0]])
      margins.append((cmin[order[1]] - cmin[order[0]], int(te_ids[i]), int(te_labels[i]), order[0], order[1], cmin[order[0]], cmin[order[1]]))
  margins.sort()
  print("lowest 5 margins:", margins[:5])
  print("R02422 margin:", [r for r in margins if r[1] == 2423])
  print("top1_dist:", {"mean": float(np.mean(top1_dists)), "p95": float(np.percentile(top1_dists, 95)), "p99": float(np.percentile(top1_dists, 99)), "max": float(np.max(top1_dists))})
  '@ | python -B -
  ```

- **预期指标（本次真实观测）**：
  - 官方 `trace-one` 返回 `ok=true, status=0, pred_label=3, pred_zh=健康叶, k_used=5, tie_break_level=1, steps_count=138`；Top-5 近邻全部 label=3，Top-1 距离 `0.0434638711`。
  - 全 TEST Top-1 距离 mean=`0.0161035254`、p95=`0.0312520449`、p99=`0.0544198079`、max=`0.3045121221`。
  - `R02422` 最近真实类 4 距离 `1.4896888128`，类间隔 `1.4462249417`；全 TEST 最小正确类间隔 `0.0349467624`。
- **风险**：这是 TEST 上的只读诊断。**不得**据此在 TEST 上调 K、β、阈值或训练超参；`python -B` 避免写入 `.pyc`，输出仅写 `$env:TEMP` 并删除。

### 候选 2（低风险，已执行）：K/β 只读稳健性核验（防止“单一 489/490 偶然”）

- **性质**：只读评测；使用原生 `rose_engine`，不重训、不改 artifacts。
- **具体文件/函数**：
  - `rose_detect/experiments.py:47-96` `validate`（VAL 选参，正式流程）
  - `build/rose_engine.exe predict-batch`（TEST 稳健性，仅输出临时目录）
  - `artifacts/validate/selection_table.json`（VAL 14 组网格）
- **命令**：

  ```powershell
  foreach ($k in 1,3,5,7,9,11,15) {
    foreach ($b in '0.0','0.5') {
      $d = Join-Path $env:TEMP ("rose_grid_K{0}_B{1}" -f $k,$b)
      New-Item -ItemType Directory -Force $d | Out-Null
      .\build\rose_engine.exe predict-batch --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --split test --k $k --beta $b --mode balltree --include-aug 1 --out-pred "$d\p.csv" --out-cm "$d\cm.csv" --out-errors "$d\e.csv" | ConvertFrom-Json | Select-Object k,beta,total,correct,accuracy | ConvertTo-Json -Compress
      Remove-Item $d -Recurse -Force
    }
  }
  ```

- **预期指标（本次真实观测）**：上述 14 组全部 `correct=489, total=490, accuracy=0.9979591836734694`，唯一误分 `2423,R02422,4,虫孔,3,健康叶,7852,0.043463871116496085`。VAL 正式选参仍为 `K*=1, β*=0.0`（14 组均为 245/246）。
- **风险**：命令全部写 `$env:TEMP` 后删除，不改仓库；TEST 结果只作稳健性审计，不能替代 VAL 选参。

### 候选 3（低风险，结论已归档）：TTA/跨轨融合负结果固定为“禁止上线”，保留原始证据

- **性质**：结论归档与可复现性；不需要再训练，不需要改产品推理路径。
- **具体文件/函数**：
  - `scripts/eval_improvements.py:245-458` `run_tta_ensemble`
  - `artifacts/optimization/tta_ensemble_probe.json`（已有机器写入结论）
  - `docs/OPTIMIZATION_REPORT.md:197-245`（现有文字报告）
- **复现命令（务必输出到临时目录，不要覆盖 `artifacts/optimization/tta_ensemble_probe.json`）**：

  ```powershell
  $out = Join-Path $env:TEMP 'rose_tta_probe'
  if (Test-Path $out) { Remove-Item $out -Recurse -Force }
  python -u scripts\eval_improvements.py --dataset-root "C:\Users\13998\Desktop\选题3-数据集\ros" --artifacts artifacts --out $out --skip-leaf
  ```

- **预期指标**：
  - 4 个 TTA 变体均 `correct=489, total=490, accuracy=0.9979591836734694`，唯一误分 `R02422`；
  - 距离融合与特征拼接：`w_trained=0.0` 为 `481/490`，其余 `0.1/0.2/0.3/0.5/1.0` 为 `489/490`；
  - `conclusions.decision` 为 `keep plain single-view 256-d prediction; reject TTA and cross-track fusion (no TEST accuracy gain)`；
  - 本次已有探针耗时：解码/预处理 9.439 s、三视角编码 8.884 s、总 89.134 s（CUDA）。
- **风险**：命令会加载 CUDA/大模型、写临时 JSON（约几分钟），但不会改仓库；不得把 TEST 上 `best_tta_variant` / `best_distance_fusion_w_trained` 当作模型选择依据。该候选的“动作”是保留负结论、禁止将 TTA/融合加入在线推理。

### 候选 4（低风险，已执行）：编码器契约回归门禁

- **性质**：只读/临时目录测试；验证去头、数值安全、损失、增强约束和导出链路。
- **具体文件/函数**：
  - `tests/test_encoder.py`（7 个测试函数，`TESTS` 列表在 802–810 行）
  - `rose_detect/encoder.py::MetricEncoder`、`ArcFaceHead`、`SupConLoss`、`train_encoder`、`extract_deep_features`
- **命令**：

  ```powershell
  python -B tests\test_encoder.py
  ```

- **预期指标（本次真实运行）**：`7 passed, 0 failed in 20.68s`；其中 `test_metric_encoder_structure_and_output` 断言总计 28,346,208 参数、无任何 classifier/arcface/fc/logits 键与 `(5,256)/(256,5)/(1000,768)/(768,1000)` 形状；`test_arcface_and_supcon_losses` 断言 `s=30.0, m=0.30, τ=0.10`、损失有限且可反传；`test_train_encoder_*` 验证导出 metadata 的 `head_strip_audit.passed=true`。
- **风险**：需在已安装 `torch/torchvision` 的 Windows Python 环境运行（WSL Python 缺 torchvision）；约 21 秒 CPU/GPU，约几 GB 内存；只在 `tempfile.TemporaryDirectory` 写合成数据，不修改仓库。

### 候选 5（需要重训，当前不建议为 +1 样本执行）：损失函数消融（CosFace / CurricularFace / ProxyAnchor / Multi-Similarity / InfoNCE）

- **性质**：训练期改动；若无代码改动无法执行。
- **具体文件/函数**：
  - 现有：`rose_detect/encoder.py::ArcFaceHead`（294–352）、`SupConLoss`（360–396）、`_train_epoch_full`（1051–1103）、`train_encoder`（1170–1649）
  - 未来实现位置：在 `rose_detect/encoder.py` 增加对应损失类，并在 `_train_epoch_full` / `_train_epoch_cached_neck` 替换/组合总损失；不得改动推理导出头审计契约
- **命令（仅在实现替代损失代码后，用临时输出目录；当前命令仍是现有 ArcFace+SupCon）**：

  ```powershell
  $out = Join-Path $env:TEMP 'rose_retrain_cosface'
  python -m rose_detect train-encoder --dataset-root "C:\Users\13998\Desktop\选题3-数据集\ros" --manifest artifacts\work_data\split_manifest.csv --out-dir $out --seed 42 --device cuda --train-mode full --epochs-warmup 5 --epochs-finetune 25 --batch-size 32
  ```

- **预期指标**：现有模型 VAL 245/246 已饱和；替代损失只有在 **VAL 246/246**（严格 >245/246）时才值得进入 TEST 评审，且应同时报告
  `macro_recall`、五类 recall、`margin_ratio`、参数/时间成本；
  当前没有任何证据表明可实现这一提升。
  TEST 预期仍为 489/490 左右，不能以 TEST 作为选择依据。
- **风险**：高。
  需要改训练代码并重跑 8,585 行 × 多 epoch 的完整微调；可能过拟合到 1,717 张 TRAIN 原图；改变 loss 会改变所有 embedding，可能破坏现有 489 个正确样本；TEST 只有 490 张，+1 个样本的统计意义极弱；若要改用新依赖或分类头，还违反 `docs/SPEC.md:35` 的零现成分类库/永久去头红线。

### 候选 6（需要重训，仅当有模型压缩/部署目标）：用当前 256 维编码器作 teacher 的度量嵌入蒸馏

- **性质**：仅压缩/部署候选，不是当前准确率修复。
- **具体文件/函数**：
  - 教师：`rose_detect/encoder.py::MetricEncoder` + `artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt`
  - 当前仓库**没有**学生/蒸馏损失/训练脚本；需要新增（例如在 `rose_detect/encoder.py` 或新脚本中实现关系/嵌入蒸馏，且学生也需遵守去头状态字典审计）
  - 现有回归：`tests/test_encoder.py`、`load_encoder`
- **命令（实现后才可运行；当前不是可执行训练命令，避免伪造）**：

  ```powershell
  # 先确认教师与现有契约
  python -B tests\test_encoder.py
  # 实现后，用 TRAIN/VAL 训练学生；禁止以 TEST 选学生或温度
  ```

- **预期指标**：学生目标应是“保持 489/490、256 维或更低维度、更少参数/更快推理”；不应期待 >489/490。外部证据中 EmbedDistill 的 1/10 学生保留 95–97% 教师性能、MobileNet-0.25 的 Recall@1 27.5→44.6%，均是压缩/小模型语境。
- **风险**：中–高；新增教师-学生代码和超参，可能降低准确率；当前系统 28.35M 参数、256 维离线库，推理热路径在 C11 检索，缺少必须压缩的结构性证据；如果为了蒸馏改动在线接口或引入外部库，会违反冻结契约。

---

## 6. 明确不建议做的方向及理由

1. **在 TEST 上调 `K`、`β`、距离阈值、TTA 权重或融合权重。**
   - 理由：`docs/SPEC.md:499-500` 明确要求严格在 VAL 上选参并锁定，再对完全隔离的 TEST 评估。当前 VAL 14 组全 245/246，TEST 的所有变体都是 489/490；在 TEST 上挑一个“看起来更好”的参数属于信息泄露，而且本报告已验证推理侧变体全部无增益。

2. **围绕唯一误分 `R02422` 做单样本特例、重训或类别阈值。**
   - 理由：`R02422` Top-10 近邻全部为健康叶（最近 0.0435），最近真实虫孔距离 1.4897，类间隔 1.4462，远大于全 TEST 最小正确类间隔 0.03495。为了修正它而改变决策边界，会先伤及一批距离更近的正确样本；且只占 1/490=0.2041pp，统计意义极弱。

3. **继续上线 TTA（任何已测的翻转/加权平均）或跨轨融合（距离/特征拼接）。**
   - 理由：4 个 TTA 变体全部 489/490；两种融合除 `w=0`（纯冻结 481/490）外全部 489/490；没有准确率提升，却增加 ×2–×3 编码成本或 768 维冻结库依赖。结论已由 `artifacts/optimization/tta_ensemble_probe.json:407-419` 机器记录为拒绝。

4. **直接替换为 CosFace / CurricularFace / ProxyAnchor / Multi-Similarity / InfoNCE，期望“马上提升 1 个样本”。**
   - 理由：这些都是**训练期**损失，当前权重已训练完成且推理只保留无头 `MetricEncoder`；必须改训练代码并重训才生效。当前 VAL 已饱和，公开论文的增益来自不同数据集/规模，不是对本项目 490 张 TEST 的保证；新增 miner/温度/proxy 只会增加超参数与过拟合面。

5. **为追准确率而做知识蒸馏。**
   - 理由：检索到的 Metric Learning 蒸馏文献（RKD、Learning Metrics from Teachers、Embedding Transfer、EmbedDistill）都在“小模型接近教师”的压缩设定下取得收益；当前没有模型大小或在线编码延迟瓶颈，蒸馏需要重训且无准确率证据，ROI 不足。若未来部署要求更小模型，再按候选 6 单独立项。

6. **引入 `sklearn`、`scikit-learn`、`faiss`、`annoy`、`hnswlib` 等现成库替代核心分类/检索/度量逻辑。**
   - 理由：`docs/SPEC.md:35` 明确禁用 `scikit-learn`/`FAISS` 等现成库替代核心分类器与自编数据结构；`rose_detect/evidence.py:16` 的 `BANNED_DEEP_LIBS` 正好是 `("sklearn", "scikit-learn", "faiss", "annoy", "hnswlib")`。当前系统以纯 C11 `rose_engine` 实现全部核心数据结构与判决，不应破坏依赖与静态合规审计。

7. **为了速度重新开启 TF32、绕过单位嵌入/去头审计，或使用预训练分类头/logits。**
   - 理由：`rose_detect/encoder.py:203-211` 显式关闭 TF32 以保持位级稳定；当前单图 vs 批量特征最大绝对误差为 `3.725e-08`（`artifacts/predict_batch/online_offline_consistency.json`，README §0），远低于 `1e-5` 要求；去头和零分类头是 `docs/SPEC.md:35, 219-223, 737` 的硬性红线。已有 489/490，不应以合规/数值稳定性换微小速度。

8. **把 SupCon 温度或权重直接改成网上常见值（如 0.07/0.5/1.0），而不重训或只按 TEST 比较。**
   - 理由：当前 `τ=0.10` 是 SupCon 论文和 PML 官方文档的默认/论文设置（见 §3.1）；温度是训练期超参数，改它必须重训且只在 VAL 上比较。当前没有证据表明 0.10 在本项目上不是最优，更不能用 TEST 找最优。

---

## 7. 附录 A：完整抓取日志（全部 45 次 web_fetch）

> 本表记录本次研究中的每一次网页抓取，包括误命中的 arXiv 编号、403 和重定向，避免“只记录成功结果”的选择偏差。`200*` 表示页面虽然 HTTP 200，但正文无可用内容或被误命中，未作为证据引用。

| # | 抓取 URL | HTTP/结果 | 用途/处置 |
| ---: | --- | --- | --- |
| 1 | https://search.brave.com/search?q=ArcFace%20CosFace%20CurricularFace%20ProxyAnchor%20metric%20learning%20comparison | 200 | Q1 检索记录 |
| 2 | https://search.brave.com/search?q=Supervised%20Contrastive%20Learning%20temperature%20hyperparameter | 200 | Q2 检索记录 |
| 3 | https://search.brave.com/search?q=test%20time%20augmentation%20embedding%20averaging%20retrieval | 200 | Q3 检索记录 |
| 4 | https://search.brave.com/search?q=knowledge%20distillation%20metric%20learning%20embedding%20retrieval | 200 | Q4 检索记录 |
| 5 | https://search.brave.com/search?q=ConvNeXt-Tiny%20fine-tuning%20small%20dataset%20leaf%20disease%20classification | 200 | Q5 检索记录 |
| 6 | https://arxiv.org/abs/1801.07698 | 200 | §3.1 ArcFace 摘要 |
| 7 | https://arxiv.org/abs/1801.09414 | 200 | §3.1 CosFace 摘要 |
| 8 | https://arxiv.org/abs/2004.00288 | 200 | §3.1 CurricularFace 摘要 |
| 9 | https://arxiv.org/abs/2003.13911 | 200 | §3.1 ProxyAnchor 摘要 |
| 10 | https://arxiv.org/abs/1904.02749 | 200* | 误命中 **Learning to Cluster Faces on an Affinity Graph**，丢弃，不引用 |
| 11 | https://arxiv.org/abs/2004.11362 | 200 | §3.1 SupCon 摘要 |
| 12 | https://kevinmusgrave.github.io/pytorch-metric-learning/losses/ | 200 | §3.1 PML Losses Overview |
| 13 | https://arxiv.org/abs/1904.09260 | 200* | 误命中引力波论文，丢弃，不引用 |
| 14 | https://arxiv.org/html/1801.09414v2 | 200 | §3.1 CosFace 公式 |
| 15 | https://arxiv.org/html/2003.13911v1 | 200 | §3.1 ProxyAnchor 公式 |
| 16 | https://kevinmusgrave.github.io/pytorch-metric-learning/losses/multi_similarity_loss/ | 200 | §3.1 Multi-Similarity 公式/默认值 |
| 17 | https://kevinmusgrave.github.io/pytorch-metric-learning/losses/supcon_loss/ | 200 | §3.1 SupCon 公式/默认值 |
| 18 | https://kevinmusgrave.github.io/pytorch-metric-learning/losses/arcface_loss/ | 200 | §3.1 ArcFace 默认值/公式 |
| 19 | https://kevinmusgrave.github.io/pytorch-metric-learning/losses/ntxent_loss/ | 200 | §3.1 InfoNCE/NTXent 公式 |
| 20 | https://search.brave.com/search?q=Multi-Similarity%20Loss%20with%20General%20Pair%20Weighting%20arXiv | 200 | Q6 检索记录 |
| 21 | https://search.brave.com/search?q=Learning%20test-time%20augmentation%20for%20content-based%20image%20retrieval%20arXiv | 200 | Q7 检索记录 |
| 22 | https://kevinmusgrave.github.io/pytorch-metric-learning/losses/cosface_loss/ | 200 | §3.1 CosFace 默认值 |
| 23 | https://kevinmusgrave.github.io/pytorch-metric-learning/losses/proxy_anchor_loss/ | 200 | §3.1 ProxyAnchor 默认值 |
| 24 | https://kevinmusgrave.github.io/pytorch-metric-learning/losses/triplet_margin_loss/ | 200 | §3.1 Triplet 公式/默认值 |
| 25 | https://arxiv.org/html/2004.00288v1 | 200 | §3.1 CurricularFace 公式 |
| 26 | https://docs.pytorch.org/vision/stable/models/convnext.html | 200 | §3.4 torchvision ConvNeXt 文档 |
| 27 | https://arxiv.org/html/1801.07698v4 | 200 | §3.1 ArcFace 公式 |
| 28 | https://arxiv.org/html/2004.11362v5 | 200 | §3.1 SupCon 公式 |
| 29 | https://arxiv.org/abs/1904.06627 | 200 | §3.1 Multi-Similarity 摘要 |
| 30 | https://arxiv.org/abs/2002.01642 | 200 | §3.2 auto TTA 摘要 |
| 31 | https://arxiv.org/html/2002.01642 | 200 | §3.2 auto TTA 公式 |
| 32 | https://www.mdpi.com/2079-9292/15/19/4395 | 200* | 仅返回站点导航/页头，正文未取得，不引用正文 |
| 33 | https://pmc.ncbi.nlm.nih.gov/articles/PMC12828367/ | 200 | §3.4 植物叶片 ConvNextTiny 实例 |
| 34 | https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.convnext_tiny.html | 200 | §3.4 官方权重参数/指标 |
| 35 | https://arxiv.org/html/2201.03545v2 | 200 | §3.4 ConvNeXt 论文正文 |
| 36 | https://arxiv.org/html/1904.06627v1 | 200 | §3.1 Multi-Similarity 正文 |
| 37 | https://www.sciencedirect.com/science/article/abs/pii/S1077314222000947 | **403** | 未取得正文；以 arXiv:2002.01642 替代 |
| 38 | https://arxiv.org/abs/2106.08038 | 200 | §3.2 MeTTA 摘要 |
| 39 | https://arxiv.org/html/2106.08038 | 200 | §3.2 MeTTA 公式 |
| 40 | https://arxiv.org/abs/1904.03624 | 200 | §3.3 度量学习蒸馏 |
| 41 | https://arxiv.org/abs/1904.05068 | 200 | §3.3 RKD |
| 42 | https://arxiv.org/abs/2103.14908 | 200 | §3.3 Embedding Transfer |
| 43 | https://arxiv.org/abs/2301.12005 | 200 | §3.3 EmbedDistill |
| 44 | https://arxiv.org/abs/2201.03545 | 200 | §3.4 ConvNeXt 摘要 |
| 45 | https://pytorch.org/vision/stable/models/convnext.html | **重定向错误** | 跨域重定向到 `docs.pytorch.org`，工具未自动跟随；随后用 #26 直接抓取成功（200） |

**抓取统计：** 45 次调用中，**43 个 URL 返回 HTTP 200**（其中 7 个为 Brave Search 结果页、36 个为一手/文档页面）；1 个返回 HTTP 403（ScienceDirect）；1 个为跨域重定向未自动跟随（随后成功直抓目标域名）。2 个 HTTP 200 为误命中 arXiv 编号（#10、#13），1 个 HTTP 200 仅返回站点导航（#32），均未作为结论证据。

---

## 8. 附录 B：本报告涉及的文件与命令索引

- 仓库实现：`rose_detect/encoder.py`、`rose_detect/experiments.py`、`rose_detect/features_io.py`、`rose_detect/evidence.py`、`scripts/eval_improvements.py`、`tests/test_encoder.py`
- 关键 artifacts：`artifacts/train_encoder/models/metric_encoder_metadata.json`、`artifacts/train_encoder/models/train_log.json`、`artifacts/train_encoder/models/head_strip_audit.json`、`artifacts/work_data/accounting.json`、`artifacts/validate/validate_summary.json`、`artifacts/validate/selection_table.json`、`artifacts/exp1/exp1_summary.json`、`artifacts/exp1/exp1_flip_table.csv`、`artifacts/exp1/deep_trained/misclassified_test.csv`、`artifacts/predict_batch/predict_batch.json`、`artifacts/optimization/tta_ensemble_probe.json`
- 规范：`docs/SPEC.md`（§3.1 数据治理与仅训练集增强、§4.2 度量编码器、§6.3 VAL 选参）、`docs/OPTIMIZATION_REPORT.md`（TTA/融合、工程优化记录）
- 本报告：`docs/research/02_metric_learning_inference.md`
