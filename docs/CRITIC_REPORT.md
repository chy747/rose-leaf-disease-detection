# Critic 终审对抗审查报告（Gate C1 / Gate C2）

> 角色：独立 Critic（Red-Team），只读业务源码、构造对抗反例并核验证据，不修改 Worker 源码。  
> 审查依据：`docs/SPEC.md` 第 10.3 节 Red-Team Adversarial Checklist 与第 11.2 节自动化验收矩阵。  
> **终审结论：APPROVE（通过）** —— 第 11.2 节 11 项全部 PASS，未发现需要 REJECT 的阻断项。

运行本报告全部数据的自动化验收命令：

```powershell
python scripts\acceptance_check.py --dataset-root "<DATASET_ROOT>" --artifacts artifacts
```

原始结构化报告：[artifacts/acceptance/acceptance_report.json](../artifacts/acceptance/acceptance_report.json)

---

## 1. 防泄露对抗攻击

| 检查项 | 构造的对抗输入 | 实测结果 | 证据 |
| --- | --- | --- | --- |
| 改名欺骗 | 将 TEST 样本 sample_id=6（原 `Test/Black Sport/Black_Sport (14).jpg`）字节原样复制到无关目录，分别命名 `Insect_Hole_FAKE_Black_Spot.jpg`、`Healthy_Leaf_100pct.jpg`，运行 `predict-one` | 三份输出：特征最大绝对差 **0.0**；预测类别均为 `0 黑斑病`；Top-K 编号/距离、scores、votes 完全一致 | [artifacts/acceptance/path_leak_rename_test.json](../artifacts/acceptance/path_leak_rename_test.json) |
| 路径/文件名隔离 | 在线预测先 `read_image_bytes → decode_rgb_image → 224×224 RGB`，之后仅 Pix 数组进入编码器；C 引擎 `rose_engine_predict_vector(engine, raw_vec, dim, k, beta, mode, result, neighbors, cap)` 参数列表无路径/文件名/真实标签；`SampleRecord` 无路径字段 | 签名与结构定义满足规格 7.1 物理防泄露铁律 | [rose_engine.h](../c/include/rose_engine.h)、[rose_types.h](../c/include/rose_types.h)、[predict.py](../rose_detect/predict.py)、[preprocessing.py](../rose_detect/preprocessing.py) |
| TEST 隔离 | 训练/早停数据流只筛选 `TRAIN_ORIG`/`TRAIN_AUG`；日志显式显示 `rows train=8585 val=246 test_excluded=490` | TEST 从未进入训练或早停；首个训练日志 epoch=1 即记录 `test_excluded=490` | [artifacts/logs/train_encoder_cli.log](../artifacts/logs/train_encoder_cli.log)、[artifacts/train_encoder/models/metric_encoder_metadata.json](../artifacts/train_encoder/models/metric_encoder_metadata.json)（`test_rows_used_for_training=false`、`test_rows_used_for_early_stopping=false`） |
| 路径硬编码扫描 | 扫描全部 Python 与 C 源码中的绝对路径模式 | 命中 **0** | [artifacts/evidence/source_compliance_audit.json](../artifacts/evidence/source_compliance_audit.json) |

---

## 2. 去头与零库替代审计

| 检查项 | 方法 | 实测结果 | 证据 |
| --- | --- | --- | --- |
| 权重键名去头 | `torch.load(weights_only=True)` 遍历 state_dict 全部键，检索禁用 token：`classifier, arcface, fc, logits, logit, class_head, classification_head` | 186 个键，**0 违规** | [artifacts/evidence/head_strip_static_audit.json](../artifacts/evidence/head_strip_static_audit.json) |
| 分类头张量形状 | 遍历全部张量 shape，检查 `(5,256),(256,5),(1000,768),(768,1000),(5,512),(512,5),(5,768),(768,5)` | **0 违规**；总参数 28,346,208（骨干 27,820,128 + 投影颈 526,080） | 同上 |
| 输出约束 | `MetricEncoder.forward` 末端 L2Normalize；特征库审计断言每行范数 ∈ [0.999, 1.001] | min_norm=1.000000，max_norm=1.000000 | [artifacts/features/deep_trained/feature_audit_deep_trained.json](../artifacts/features/deep_trained/feature_audit_deep_trained.json) |
| 禁用现成库 | 扫描所有 `.py` 的 import：`sklearn, scikit-learn, faiss, annoy, hnswlib` | **0 命中**；索引/检索/投票/计时全部在 C11 `rose_engine` 内完成 | [artifacts/evidence/source_compliance_audit.json](../artifacts/evidence/source_compliance_audit.json) |
| 预训练分类输出 | 仅使用 `ConvNeXt_Tiny_Weights.IMAGENET1K_V1` 作为骨干初始化；导出模型无 1000 类 Linear，无任何 `classifier` 模块 | metadata/audit 均通过 | [artifacts/train_encoder/models/head_strip_audit.json](../artifacts/train_encoder/models/head_strip_audit.json) |

---

## 3. 数据集陷阱与仅训练集增强审计

| 检查项 | 实测结果 | 证据 |
| --- | --- | --- |
| 多源隔离 | 仅读取 `Original_Rose_leaf_Disease_Dataset`；`Precessed` 仅用于 `--audit-variant-root` 差异审计，`Augmented` 完全排除 | [artifacts/work_data/accounting.json](../artifacts/work_data/accounting.json)、[artifacts/work_data/variant_diff.csv](../artifacts/work_data/variant_diff.csv) |
| `Black Sport` 拼写归一 | manifest 中 `Test/Black Sport/` 相关 247 行全部 `label_id=0`；C `label_from_en("Black Sport")==0` 在 `rose_engine test-ds` 中验证 | [artifacts/work_data/split_manifest.csv](../artifacts/work_data/split_manifest.csv)、[artifacts/evidence/c11_test_ds.json](../artifacts/evidence/c11_test_ds.json) |
| 账目守恒 | 5 类均满足 `received − excluded == TRAIN_ORIG + VAL + TEST`：实际 2458 − 5 = 2453 = 1717 + 246 + 490；`conservation_asserted=true` | [artifacts/work_data/accounting.json](../artifacts/work_data/accounting.json) |
| 排除互斥 | P1=0, P2=0, P3=0, P4=0, P5=5（5 张 Insect Hole 与 Healthy Leaf 近重复，保留类内多数标签） | [artifacts/work_data/excluded_audit.csv](../artifacts/work_data/excluded_audit.csv) |
| 仅 TRAIN 增强 | VAL/TEST 增强数 = **0**；6868 张 TRAIN_AUG 全部 `parent_orig_id` 属于 `TRAIN_ORIG`；每类增强数 = 4×TRAIN_ORIG | [artifacts/work_data/accounting.json](../artifacts/work_data/accounting.json) |
| 同源原子性 | 2441 个同源簇（pHash64 + Hamming≤4 + 32×32 RGB MAE≤12 复核），12 个多成员簇；所有同源簇在划分中不可拆分 | [artifacts/work_data/accounting.json](../artifacts/work_data/accounting.json) |
| 变体差异审计 | Precessed 对比原图 2711 条：present_changed=2192、missing_in_variant=266、extra_in_variant=253 | [artifacts/work_data/variant_diff.csv](../artifacts/work_data/variant_diff.csv) |
| 轻量演示包 | 25 张（每类 5 张）512×512 JPEG，合计 0.96 MB，位于 `artifacts/work_data/demo_samples/` | [artifacts/work_data/demo_samples/demo_samples.csv](../artifacts/work_data/demo_samples/demo_samples.csv) |

---

## 4. C11 数值、结构与内存对抗

| 对抗场景 | 测试函数 / 命令 | 实测结果 | 证据 |
| --- | --- | --- | --- |
| 球面临界点 \|d−τ\|≈1e-11 | `bt_boundary_within_dist_eps_not_mispruned` | 查询 (0,0)，候选 d=1.0(id2) 与 d=1.0−5e-13(id1)，K=1；球树返回 id1 且与线性扫描完全一致，不误剪 | [c11_test_ds.json](../artifacts/evidence/c11_test_ds.json) |
| 等距 sample_id 破平（两个方向） | `heap_tie_order_and_extract_sorted` | 等距 (id=3,5,7) 保留 3,5,7；id=4 替换 7；id=6 被拒绝；升序导出 [3,4,5] | 同上 |
| 平方和陷阱 | `fwkknn_score_priority_and_true_euclidean_dist_sum` | 近邻 d=3、d=4 的 `dist_sum=7.0`（真实开方距离和，不是 25.0） | 同上 |
| zero-variance 列 | `scaler_zero_variance_guard` | 常量列 `inv_std=0.0`，输入 1234.0 与 −9999.0 的该维输出均为 0.0，无 NaN/Inf | 同上 |
| 注入常值哈希三键冲突链 | `hash_injected_const_collision_chain`、`hash_delete_head_middle_tail_missing` | bucket_count=8，collision_count=2，max_chain_len=3；链 3→2→1 分别删头/中/尾/不存在键全部正确；重复键返回 `ROSE_ERR_DUPLICATE_KEY`；扩容后全命中 | 同上 |
| 双向环混淆图 + 空图 | `cg_bidirectional_cycle_terminates_and_mutual_pair`、`cg_zero_error_matrix_and_json` | 0↔2 双向环 DFS 终止（每源 1 条简单路径）、互混对 {0,2} 权重 2/3；全对角零误分图 num_edges=0 且守恒通过 | 同上 |
| K > N、零展布、空训练集 | `bt_degenerate_zero_spread_and_k_gt_n`、`bt_empty_and_invalid_args`、`engine_synthetic_5class_e2e_all_modes` | 20 个重合点退化为单叶不死循环，K=5 最近邻距离全 0，K=100 截断为 20；n=0 返回 `ROSE_ERR_EMPTY_INDEX` | 同上 |
| 动态插入满叶分裂不变量 | `bt_insert_and_leaf_split` | leaf_size=2，插入 3 点后结点 7→9，每次插入后 `bt_verify_invariants==1`，5 个查询与线性扫描 Top-K 完全一致 | 同上 |
| ASan + UBSan + LSan | WSL Ubuntu gcc 15.2，`-fsanitize=address,undefined -fno-omit-frame-pointer -g` 运行 `test-ds` / `test-ae` / `verify-equiv` / `bench` | 四项全部 **exit 0**，零越界、零 UB、零内存泄漏 | [artifacts/evidence/asan_ubsan_run.txt](../artifacts/evidence/asan_ubsan_run.txt) |

`test-ds` 总数：**34/34 通过**（分组：label_map 2、confusion_matrix 2、SampleSeqList 1、distance 1、FeatureScaler 4、SampleHashIndex 4、TopKMaxHeap 4、MetricBallTree 6、ConfusionGraph 4、FeatureBank 1、FW-KkNN 4、RoseEngine 1）。

---

## 5. 端到端闭环与复现性核查

| 检查项 | 实测结果 | 证据 |
| --- | --- | --- |
| 全量 TEST 等价性 | `verify-equiv`：490 样本，Linear+Heap / BallTree+Heap / FullSort 三模式预测差异 0、Top-K 差异 0、最大距离差 **0.0**（阈值 1e-9）；SeqScan vs Hash 9321 样本 0 失配 | [artifacts/exp2/verify_equiv.json](../artifacts/exp2/verify_equiv.json) |
| 单图 vs 批量一致性 | 20 张随机 TEST：特征最大绝对误差 **3.725e-08**（<1e-5）；20/20 `feature_ok`、`pred_match`、`topk_match` 均为 true | [artifacts/predict_batch/online_offline_consistency.json](../artifacts/predict_batch/online_offline_consistency.json) |
| 混淆矩阵闭环 | 行合计 `[67,63,142,134,84]` == 清单 TEST 各类数量；总数 490；正确 489；准确率 489/490 = 0.9979591836734694 | [artifacts/predict_batch/cm_verification.json](../artifacts/predict_batch/cm_verification.json) |
| ConfusionGraph 守恒 | num_edges=1，total_misclassified=1，边 `4→3` 权重 1；`conservation_ok=true` | [artifacts/predict_batch/confusion_graph.json](../artifacts/predict_batch/confusion_graph.json) |
| 实验二等价门禁 | bench 内部先跑 3 模式等价门禁：passed=true, samples_checked=490, differences=0, max_distance_diff=0.0 | [artifacts/exp2/bench.json](../artifacts/exp2/bench.json) |
| 固定 seed=42 可复现 | `test_two_runs_byte_identical`（数据治理两次运行字节一致）；编码器/特征/预测在固定种子与 TF32 关闭下确定性；`tests/test_encoder.py` 改名一致性通过 | [tests/test_data_governance.py](../tests/test_data_governance.py)、[artifacts/logs/python_tests.log](../artifacts/logs/python_tests.log) |
| A–E 手算验收 | K=3 → `1 霜霉病`（votes `[0,2,0,1,0]`，排序 C(1003,1.0),D(1004,1.0),B(1002,2.0)）；K=1 → `3 健康叶`；e-dist=1.5 K=3 → `1 霜霉病`，tie_break_level=3 | [artifacts/evidence/c11_test_ae.json](../artifacts/evidence/c11_test_ae.json) |

---

## 6. 审查结论

- Gate C1（阶段审查）：数据治理、三轨特征、C11 底库与核心树/堆结构全部通过，无阻断项。
- Gate C2（全链路终审）：11/11 自动验收项 PASS；无越界、无 UB、无泄漏；无路径/标签泄漏；无分类头残留；无现成分类/索引库替代。
- **最终裁决：APPROVE（通过）**。无 REJECT 工单。
