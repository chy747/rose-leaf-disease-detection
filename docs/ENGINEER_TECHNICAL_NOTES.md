# 工程师技术说明（ENGINEER TECHNICAL NOTES）

| 项目 | 内容 |
| --- | --- |
| 系统 | 基于机器视觉的玫瑰花叶病虫害检测系统（方案三：深度视觉特征提取与数据结构优化） |
| 版本 | `rose_detect 1.0.0` / `rose_engine 1.0.0`（协议 `ROSE_ENGINE_JSON_V1`） |
| 代码仓库 | `C:\Users\13998\OneDrive\Desktop\123`（WSL：`/mnt/c/Users/13998/OneDrive/Desktop/123`） |
| 实测数据根 | `C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros`（`C:\Users\13998\Desktop\选题3-数据集\ros` 为同一位置的目录链接，`Path.resolve()` 后为 OneDrive 路径） |
| 运行环境 | Windows 11 x64 + Python 3.12.14 + torch 2.11.0+cu128（CUDA 可用，RTX 5070 Ti Laptop GPU）；WSL2 Ubuntu 26.04.1 LTS（内核 6.18.64.1-microsoft-standard-WSL2+）+ gcc 15.2.0 |
| 更新时间 | 2026-12-30（Asia/Shanghai） |
| 配套清单 | [`artifacts/release/RELEASE_MANIFEST.json`](../artifacts/release/RELEASE_MANIFEST.json)、[`artifacts/release/README.md`](../artifacts/release/README.md) |
| 关联文档 | [`README.md`](../README.md)、[`SPEC.md`](SPEC.md)、[`DUAL_PLATFORM_USER_MANUAL.md`](DUAL_PLATFORM_USER_MANUAL.md)、[`DIST_DELIVERY.md`](DIST_DELIVERY.md)、[`OPTIMIZATION_REPORT.md`](OPTIMIZATION_REPORT.md)、[`COURSE_REQUIREMENTS.md`](COURSE_REQUIREMENTS.md)、[`course_requirements/01_taskbook_extracted.txt`](course_requirements/01_taskbook_extracted.txt)、[`course_requirements/02_requirements2_extracted.txt`](course_requirements/02_requirements2_extracted.txt)、[`course_requirements/03_report_template_extracted.txt`](course_requirements/03_report_template_extracted.txt) |

> 本文只记录**已真实运行并核对过**的命令与结果。凡是本轮未重新执行的检查，都会明确标注“未在本轮重跑”并给出已有的证据文件。

---

## 0. 本轮 Release 验证基线（真实命令与结果）

本轮重新编译了 Windows Release 引擎，并用 Release 引擎完成原生测试、11 项自动验收与单图预测；Linux Release 引擎在 WSL 中完成原生测试。全部原始输出已落盘。

| 检查 | 命令（实际执行） | exit code | 实测结果 | 原始证据 |
| --- | --- | ---: | --- | --- |
| Windows Release 编译 | `pwsh -NoProfile -File scripts/build.ps1 -Out artifacts/release/bin/win/rose_engine.exe` | 0 | `Built: ...\artifacts\release\bin\win\rose_engine.exe`；MinGW gcc 8.1.0 | [`artifacts/logs/release_build.log`](../artifacts/logs/release_build.log)、[`artifacts/release/logs/build_win.log`](../artifacts/release/logs/build_win.log) |
| Windows 引擎 `version` | `artifacts\release\bin\win\rose_engine.exe version` | 0 | `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}` | [`c11_version.json`](../artifacts/release/acceptance/c11_version.json) |
| Windows 引擎 `test-ds` | `artifacts\release\bin\win\rose_engine.exe test-ds` | 0 | `{"total":34,"passed":34,"failed":0}` | [`c11_test_ds.json`](../artifacts/release/acceptance/c11_test_ds.json) |
| Windows 引擎 A–E（标准） | `artifacts\release\bin\win\rose_engine.exe test-ae --e-dist 2.0 --trace` | 0 | K=3 → `1 霜霉病`；K=1 → `3 健康叶`；e-dist=1.5 → `1 霜霉病`（`tie_break_level=3`） | [`c11_test_ae.json`](../artifacts/release/acceptance/c11_test_ae.json) |
| Windows 引擎 A–E（1.5 变体） | `artifacts\release\bin\win\rose_engine.exe test-ae --e-dist 1.5` | 0 | K=3 → `1 霜霉病`（`tie_break_level=3`）；K=1 → `3 健康叶` | [`c11_test_ae_edist1_5.json`](../artifacts/release/acceptance/c11_test_ae_edist1_5.json) |
| 11 项自动验收（Release 引擎） | `$env:ROSE_ENGINE="...\artifacts\release\bin\win\rose_engine.exe"; python -B scripts\acceptance_check.py --dataset-root "C:\Users\13998\Desktop\选题3-数据集\ros" --artifacts artifacts --out-dir artifacts\release\acceptance`（实际解析为 OneDrive 路径） | 0 | 末行 `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}`，时间戳 `2026-12-30 10:16:56` | [`acceptance_report.json`](../artifacts/release/acceptance/acceptance_report.json)、[`artifacts/logs/release_acceptance.log`](../artifacts/logs/release_acceptance.log) |
| Release 引擎单图预测 | `python -B -m rose_detect predict-one --image "...\Black_Sport (14).jpg" --encoder-ckpt artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt --train-bank artifacts/features/deep_trained/features_deep_trained256.bin --scaler artifacts/validate/scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --compare-modes --device auto --trace-out artifacts/release/predict_one/trace_one.json --out-json artifacts/release/predict_one/pred_one.json --figure-out artifacts/release/predict_one/fig3_single_prediction.png`（`ROSE_ENGINE` 指向 Release 引擎） | 0 | `pred_label=0`、`pred_zh=黑斑病`；Top-1 `sample_id=22`，`dist=0.010224860657728131`；`compare_modes.equivalence="PASS (0 diffs)"`（equivalent=true, differences=0）；trace 192 步 | [`pred_one.json`](../artifacts/release/predict_one/pred_one.json)、[`trace_one.json`](../artifacts/release/predict_one/trace_one.json)、[`fig3_single_prediction.png`](../artifacts/release/predict_one/fig3_single_prediction.png) |
| Linux Release 引擎 | WSL 中 `./artifacts/release/bin/linux/rose_engine version`、`test-ds`、`test-ae --e-dist 2.0 --trace`、`test-ae --e-dist 1.5`（GCC 15.2.0） | 0（4 条） | version 1.0.0；test-ds 34/34；K=3 → `1 霜霉病`，K=1 → `3 健康叶`；e-dist=1.5 K=3 → `1 霜霉病` `tie_break_level=3` | [`linux_version.json`](../artifacts/release/acceptance/linux_version.json)、[`linux_test_ds.json`](../artifacts/release/acceptance/linux_test_ds.json)、[`linux_test_ae.json`](../artifacts/release/acceptance/linux_test_ae.json)、[`linux_checks.log`](../artifacts/release/logs/linux_checks.log) |
| Release 一键脚本（默认） | `python -B scripts/build_release.py`（日志包装：`python -B artifacts/release/run_logged.py --log artifacts/logs/release_build_release.log --cwd "C:\Users\13998\OneDrive\Desktop\123" -- python -B scripts/build_release.py`） | 0 | stdout JSON 摘要 `compiled: true`、`failures: []`；写出 `RELEASE_MANIFEST.json` | [`artifacts/logs/release_build_release.log`](../artifacts/logs/release_build_release.log) |
| Release 一键脚本（复用二进制） | `python -B scripts/build_release.py --skip-compile --skip-acceptance` | 0 | `compiled: false`、`failures: []`；复用已构建 Release 引擎并重跑引擎检查 + 单图预测 | 本轮终端输出（见 `artifacts/logs/release_build_release.log` 为默认运行） |
| 源码合规审计 | `python -B -c "from rose_detect.evidence import audit_source_compliance; r=audit_source_compliance(r'C:\Users\13998\OneDrive\Desktop\123'); print(r['passed'], r['banned_import_hits'], r['hardcoded_path_hits'])"` | 0 | `passed=True`、`banned_import_hits=[]`、`hardcoded_path_hits=[]`（扫描 38 个 `.py`，含 `rose_detect/preflight.py`、`scripts/build_release.py`、`scripts/build_course_report_docx.py`、`scripts/course_acceptance_check.py`） | [`source_compliance_audit.json`](../artifacts/acceptance/source_compliance_audit.json) |

**Release 引擎文件（写入 `RELEASE_MANIFEST.json`）**：

| 平台 | 路径 | 字节数 | SHA-256 | version |
| --- | --- | ---: | --- | --- |
| Windows | `artifacts/release/bin/win/rose_engine.exe` | 251,258 | `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d` | 1.0.0 |
| Linux/WSL | `artifacts/release/bin/linux/rose_engine` | 169,024 | `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1` | 1.0.0 |

> Windows PE 每次重新编译会更新内嵌时间戳，SHA-256 会变化；重新编译后请以 `artifacts/release/RELEASE_MANIFEST.json` 的实测值为准。Linux 二进制的 SHA-256 与 WSL dist 中的 `engine/rose_engine` 相同（`64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1`）。本次两平台引擎均已包含 Windows 非管理员 `tmpfile()` 修复（见 [`ISSUE_WIN_TMPFILE_FIX.md`](ISSUE_WIN_TMPFILE_FIX.md)）。

---

## 1. 系统总览与目录结构

### 1.1 系统定位

- 输入：单张或批量玫瑰叶片图像（JPG/PNG/BMP 等），输出：五分类类别编号 `0–4` 与中文名称（0 黑斑病、1 霜霉病、2 干叶、3 健康叶、4 虫孔）。
- 任务边界：整图单标签五分类，不做病斑定位；预测只使用图像像素内容，不读取文件名/路径/真实标签。
- 技术路线（方案三）：预训练视觉模型 `ConvNeXt-Tiny` 提取深度特征（768 维）→ 自训练 `Projection Neck (768→512→256)` 得到 256 维单位嵌入 → ISO C11 引擎 `rose_engine` 完成索引、检索、加权投票与全部数据结构操作。

### 1.2 C11 与 Python 的分工

| 层 | 位置 | 职责 |
| --- | --- | --- |
| C11 核心引擎 | [`c/`](../c/) | 特征库/标准化/哈希索引/顺序表/定容大根堆/度量球树/混淆图加载与计算；全部检索、距离计算、K 近邻维护、FW-KkNN 投票与破平；`test-ds` 34 项原生测试；`test-ae` A–E 手算验收；`bench` 原生计时；JSON 输出 |
| Python 编排层 | [`rose_detect/`](../rose_detect/) | 数据治理（扫描/排除/同源聚类/划分/增强）、图像解码与预处理、ConvNeXt-Tiny 度量微调与去头、64 维传统特征、特征库二进制读写、子进程调用 `rose_engine`、VAL 选参、实验一/二、单图/批量预测、证据导出、300 DPI 绘图、离线仪表盘、可视化操控台、统一 CLI |
| 脚本 | [`scripts/`](../scripts/) | 引擎构建（`build.ps1`/`build.sh`）、Release 构建（`build_release.py`）、自动验收（`acceptance_check.py`）、dist 构建与全流程（`build_dist.py`/`run_dist_pipeline.py`/`build_dist_status.py`）、报告构建（`build_report.py`）、优化探针（`eval_*.py`）、一键复现（`reproduce_all.ps1`） |
| 测试 | [`tests/`](../tests/) | 9 个 unittest 文件共 96 项（详见 §7） |
| 证据 | [`artifacts/`](../artifacts/) | 实际运行产物（数据治理、训练、特征库、实验、预测、证据、验收、Release、日志、成品状态、仪表盘） |
| 文档 | [`docs/`](../docs/) | 规格书 `SPEC.md`、双平台手册、dist 交付报告、优化报告、Critic 报告、课程需求抽取与追溯矩阵 |
| 仓库外成品（dist） | Windows：`C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win`；WSL：`/home/chy/rose-detect-dist-linux` | 各自独立引擎、Python 包副本、venv、启动器、模型与 9321 行特征、完整 `run/artifacts`（见 §6.3） |

### 1.3 仓库目录树（关键文件）

```text
.
├── CMakeLists.txt                     # CMake >= 3.16 构建（C11 严格选项；ROSE_SANITIZE=ON 时加 ASan+UBSan）
├── pyproject.toml                     # rose-detect 1.0.0；入口 rose-detect = rose_detect.cli:main
├── requirements.txt                   # numpy / pillow / matplotlib / torch / torchvision / scipy / pandas / scikit-image
├── rose-detect.cmd / .sh              # 等价 python -m rose_detect
├── rose-console.cmd / .sh             # 等价 python -m rose_detect console
├── c/
│   ├── include/                       # rose_types.h rose_seqlist.h rose_hash.h rose_scaler.h rose_heap.h
│   │                                    # rose_balltree.h rose_graph.h rose_bank.h rose_engine.h rose_util.h rose_tests.h
│   ├── src/                           # 13 个 C11 源文件（核心库 + rose_tests.c + rose_ae.c）
│   └── cli/rose_engine_main.c         # 11 个原生子命令 + version/help 分发器
├── rose_detect/
│   ├── __init__.py / __main__.py      # __version__ = "1.0.0"；python -m rose_detect 入口
│   ├── cli.py                         # 9 个业务子命令 + console（见 §3.2）
│   ├── constants.py                   # 五类标签、split/track/mode 常量、二进制 magic/version
│   ├── preprocessing.py               # 读字节 → EXIF 校正 RGB → 224×224 整叶双线性缩放（禁 CenterCrop）
│   ├── data_governance.py             # prepare-data：P1–P5、同源聚类、7:1:2、仅 TRAIN 5× 增强
│   ├── traditional.py                 # 64 维传统特征（HSV 24 + Lab 病理 14 + GLCM 10 + LBP 10 + 边缘/虫孔 6）
│   ├── encoder.py                     # ConvNeXt-Tiny + Projection Neck(768→512→256)，ArcFace+SupCon 两阶段微调、去头、三轨提取
│   ├── features_io.py                 # FEATURE_BANK_BIN / QUERY_VEC_BIN / SCALER_BIN 读写与 5 项审计
│   ├── engine.py                      # subprocess 桥接 rose_engine（resolve_engine 解析顺序）
│   ├── experiments.py                 # validate / exp1-features / exp2-structures
│   ├── predict.py                     # predict-one / predict-batch（含 ≥20 张在线离线一致性）
│   ├── evidence.py                    # export-evidence + 去头静态审计 + 源码合规审计
│   ├── plots.py                       # 300 DPI 中文出版级图（S1/S2/A1/图 1/2/3/混淆矩阵等）
│   ├── report.py                      # 离线单文件 HTML 技术仪表盘
│   ├── console.py                     # 纯标准库 ThreadingHTTPServer 操控台后端 + 13 种后台任务
│   └── console_ui.py                  # 离线中文单页 HTML/CSS/JS（无外链）
├── scripts/
│   ├── build.ps1 / build.sh           # 源码编译当前平台引擎
│   ├── build_release.py               # Release 构建 + 检查 + 验收 + 单图 + RELEASE_MANIFEST.json（本任务交付）
│   ├── acceptance_check.py            # SPEC 11.2 的 11 项自动验收矩阵
│   ├── build_dist.py                  # 仓库外 dist 构建（隔离包/引导/启动器/清单）
│   ├── run_dist_pipeline.py           # 在 dist 内跑 9 步全流程训练/测试
│   ├── build_dist_status.py           # 汇总两套 dist 状态 → artifacts/dist/dist_status.json
│   ├── build_report.py                # 生成 artifacts/report/dashboard.html
│   └── eval_improvements.py / eval_channels_last.py / eval_avx2_opt_in.py
├── tests/                             # 9 个测试文件 = 96 项（见 §7.1）
├── artifacts/
│   ├── work_data/                     # split_manifest.csv(9321 行) / excluded_audit.csv / accounting.json / variant_diff.csv / demo_samples(25)
│   ├── train_encoder/models/          # metric_encoder_convnext_tiny.pt + metadata + head_strip_audit + train_log
│   ├── features/{traditional,deep_frozen,deep_trained}/  # 三轨特征库 + 审计 JSON
│   ├── validate/                      # scaler.bin / selection_table.* / validate_summary.json
│   ├── exp1/ exp2/                    # 实验一/二产物（bench.json、verify_equiv.json、figures/）
│   ├── predict_one/ predict_batch/    # 单图与批量结果
│   ├── evidence/                      # C11 测试、trace、dump-vec、8 张图、审计、ASan 日志
│   ├── acceptance/                    # 仓库级 11/11 验收报告
│   ├── release/                       # Release 包（bin/acceptance/predict_one/logs/RELEASE_MANIFEST.json/README.md）
│   ├── report/                        # dashboard.html（技术文档）
│   ├── dist/                          # dist_status.json
│   └── logs/                           # 全部 CLI / 构建 / Release 日志
├── docs/                              # SPEC.md / 手册 / 报告 / Critic / course_requirements
└── build/                             # 开发构建产物 build/rose_engine.exe（MinGW）
```

### 1.4 `build/`、`artifacts/release/` 与两套 dist 的区别

| 位置 | 用途 | 引擎 |
| --- | --- | --- |
| `build/rose_engine.exe` | 开发/测试默认引擎（`resolve_engine` 的候选路径） | MinGW gcc 8.1.0，251,258 bytes，SHA-256 `8eebc066491bcbb1b26ca57075e55949a05e5958c47adabf37801e3e0fdda457` |
| `artifacts/release/bin/win/rose_engine.exe` | **Release 包** Windows 引擎（本任务） | MinGW gcc 8.1.0，251,258 bytes，SHA-256 `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d` |
| `artifacts/release/bin/linux/rose_engine` | **Release 包** Linux/WSL 引擎（本任务） | GCC 15.2.0，169,024 bytes，SHA-256 `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1` |
| `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe` | 仓库外 Windows 成品 | MinGW gcc 8.1.0，251,258 bytes，SHA-256 `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d` |
| `/home/chy/rose-detect-dist-linux/engine/rose_engine` | 仓库外 WSL Linux 成品 | GCC 15.2.0，169,024 bytes，SHA-256 `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1` |

---

## 2. C11 核心引擎 `rose_engine`

### 2.1 源文件与头文件

| 头文件 | 实现 | 关键类型 / 函数 | 职责 |
| --- | --- | --- | --- |
| [`c/include/rose_types.h`](../c/include/rose_types.h) | [`rose_label_map.c`](../c/src/rose_label_map.c)、[`rose_confusion.c`](../c/src/rose_confusion.c) | `RoseStatus`（0–10）、`RoseSplit`（0/1/2/3/255）、`RoseRetrievalMode`（0/1/2）、`OpsCounter`、`SampleRecord`；`label_en/label_cn/label_from_en`；`cm_zero/cm_add/cm_total/cm_correct/cm_accuracy/cm_export_csv/cm_filter_pair_print` | 全局常量、状态码、枚举、遥测结构；零 malloc 标签映射与 5×5 混淆矩阵 |
| [`c/include/rose_seqlist.h`](../c/include/rose_seqlist.h) | [`rose_seqlist.c`](../c/src/rose_seqlist.c) | `SampleSeqList`（`data/size/capacity/class_counts_orig[5]/class_counts_aug[5]`）；`sl_init/sl_push/sl_find_linear/sl_get/sl_verify` | 动态顺序表保存样本逻辑记录（无路径字段），初始容量 `ROSE_SEQLIST_INIT_CAPACITY=64`，倍增扩容 |
| [`c/include/rose_hash.h`](../c/include/rose_hash.h) | [`rose_hash.c`](../c/src/rose_hash.c) | `HashNode`、`SampleHashIndex`（`buckets/bucket_count/size/collision_count/max_chain_len/hash_fn`）、`RoseHashFn`；`hash_init/hash_put/hash_get/hash_delete/hash_load_factor/hash_rehash/hash_dump_buckets_json`；默认 `rose_hash_default`（SplitMix32） | 拉链法哈希索引 `sample_id → row_idx`；负载因子 >0.75 双倍 rehash；可注入哈希函数以测试冲突链 |
| [`c/include/rose_scaler.h`](../c/include/rose_scaler.h) | [`rose_scaler.c`](../c/src/rose_scaler.c) | `FeatureScaler`（`dim/eps_std/fisher_gamma/enable_fisher/l2_norm/mean/inv_std/fisher_weight/train_class_counts[5]`）；`rose_l2_distance`、`rose_scaler_init/free/fit/transform_one/transform_many/save/load` | 仅用 TRAIN 行拟合 Z-Score（总体标准差、零方差 `inv_std=0` → `z=0`）+ Fisher 监督权重（γ=0.25）+ L2 归一化（ε=1e-12）；唯一底层距离核 |
| [`c/include/rose_heap.h`](../c/include/rose_heap.h) | [`rose_heap.c`](../c/src/rose_heap.c) | `HeapItem`（`sample_id,row_idx,label,dist`）、`TopKMaxHeap`（`items,size,capacity`）；`heap_init/free/reset`、`heap_item_worse/better`、`heap_sift_up/down`、`heap_offer`、`heap_top_dist`、`heap_extract_sorted`、`heap_verify_invariant`、`heap_dump_state_json`、`merge_sort_items`、`topk_full_sort` | 定容大根堆维护 Top-K；严格全序：`|Δdist|>1e-12` 比距离，否则 `sample_id` 大者“更差”（等距保留较小编号） |
| [`c/include/rose_balltree.h`](../c/include/rose_balltree.h) | [`rose_balltree.c`](../c/src/rose_balltree.c) | `BallNode`（`node_id,left_child,right_child,start_idx,count,center_offset,radius_max,radius_min,depth,is_leaf`）、`MetricBallTree`（`nodes/node_count/node_capacity/centers_pool/perm/sample_ids/labels/reordered_feats/point_radii/n_samples/sample_capacity/dim/leaf_size`）；`bt_init/free/build/insert/split_leaf/knn_search/knn_search_traced/verify_invariants/dump_state_json/extra_bytes_*` | 双边环形边界度量球树：质心 + 两点最远对划分；查询下界 `lb=max(0, d(q,c)-r_max, r_min-d(q,c))`，`lb > τ + 1e-12` 整棵剪枝；叶内 `|d(q,c)-r_p| > τ + 1e-12` 反三角剪枝；近子优先；默认叶容量 16 |
| [`c/include/rose_graph.h`](../c/include/rose_graph.h) | [`rose_graph.c`](../c/src/rose_graph.c) | `GraphEdge`、`ConfusionGraph`（`adj[5]、vertex_correct、out/in_degree、out/in_weight、num_edges、total_misclassified`）、`CgPath`、`CgEdgeRecord`、`CgMutualPair`；`cg_build_from_cm/cg_free/cg_verify_conservation/cg_bfs_reachability/cg_dfs_all_simple_paths/cg_top_edges/cg_mutual_pairs/cg_dump_json` | 以 5 类为顶点、误分数为边权的邻接表有向带权图：BFS 可达跳数、DFS 无环简单路径、Top-M 误判边、双向互混对、边权守恒 |
| [`c/include/rose_bank.h`](../c/include/rose_bank.h) | [`rose_bank.c`](../c/src/rose_bank.c) | `FeatureBank`（`track_id,num_samples,feat_dim,dtype,sample_ids,features,labels,splits`）；`bank_load/bank_free/bank_shared_base_bytes/bank_expected_dim`；`query_vec_write/query_vec_read/query_vec_read_stream/query_vec_to_bytes` | `FEATURE_BANK_BIN` / `QUERY_VEC_BIN` 读写与严格校验（magic/version/dtype/track/dim/文件长度必须精确匹配） |
| [`c/include/rose_engine.h`](../c/include/rose_engine.h) | [`rose_engine.c`](../c/src/rose_engine.c) | 不透明 `RoseEngine`；`RosePredictResult`（`pred_label,score[5],votes[5],dist_sum[5],tie_break_level,k_requested,k_used,beta,feat_dim,mode,ops`）；`RoseTraceSink`；`rose_engine_load/free`、`rose_engine_predict_vector(_traced)`、`rose_classify_from_neighbors`、`rose_classify_equal_vote`、`rose_engine_verify_triangle_tree` 等 | 组装 bank/scaler/seq/hash/balltree 与训练数组；FW-KkNN 判决与三级破平；预测接口**不接收路径、文件名或真实标签** |
| [`c/include/rose_util.h`](../c/include/rose_util.h) | [`rose_platform.c`](../c/src/rose_platform.c) | `rose_monotonic_ms`、`rose_read_file`、`rose_json_write_string`、`RoseStrBuf`（`rsb_*`）、`rose_format_display_id`、`rose_split_csv_line` | 跨平台单调时钟（Windows `QueryPerformanceCounter`；Linux `clock_gettime(CLOCK_MONOTONIC)`）、文件读取、JSON 字符串转义、显示编号推导、CSV 解析 |
| [`c/include/rose_tests.h`](../c/include/rose_tests.h) | [`rose_tests.c`](../c/src/rose_tests.c)、[`rose_ae.c`](../c/src/rose_ae.c) | `rose_run_test_ds(FILE*)`、`rose_run_test_ae(FILE*, double, int)` | 34 项原生测试（含 S1/S2 快照）；A–E 堆手算验收与 `--trace` |
| — | [`c/cli/rose_engine_main.c`](../c/cli/rose_engine_main.c) | `main` + 11 个 `cmd_*`；`get_arg`/`has_flag`/`print_error` | 原生 CLI：子命令分发、参数解析、JSON 输出、错误输出（stdout JSON + stderr 文本，返回 RoseStatus 作为进程退出码） |

### 2.2 核心数据结构逐项

#### 2.2.1 `SampleSeqList`（动态顺序表，基础结构）

- 结构：`SampleRecord *data; uint32_t size; uint32_t capacity; uint32_t class_counts_orig[5]; uint32_t class_counts_aug[5]`。
- `SampleRecord = {sample_id, feat_row, feat_dim, split_id, true_label}`（物理上无任何路径/文件名/标签索引）。
- 操作：`sl_init`（容量 64）、`sl_push`（满时倍增扩容，维护 `class_counts_orig/aug`）、`sl_find_linear`（顺序线性查找，计入 `ops->comparisons`，作为哈希索引的辅助实验基准）、`sl_get`、`sl_verify`。
- 复杂度：插入均摊 O(1)，线性查找 O(N)，额外空间 O(N)。

#### 2.2.2 `SampleHashIndex`（拉链法哈希表，特征库索引）

- 默认桶数常量：`ROSE_HASH_DEFAULT_BUCKETS=16384`、`ROSE_HASH_DEFAULT_BUCKETS_SMALL=19997`；引擎按 `>= 2*num_samples+1` 的 2 的倍数扩容，且不少于 16384。实测 9321 行特征库 `bucket_count=32768`、`load_factor=0.284454345703125`、`collision_count=1243`、`max_chain_len=4`（见 [`dump_vec_hash.json`](../artifacts/evidence/dump_vec_hash.json)）。
- `hash_put` 重复键返回 `ROSE_ERR_DUPLICATE_KEY`；`hash_get` 缺键返回 `ROSE_ERR_NOT_FOUND`；`hash_delete` 支持链头/链中/链尾/不存在键；负载因子 >0.75 触发 `hash_rehash`（2 倍扩容）。
- 可注入 `RoseHashFn`（默认 SplitMix32），`test-ds` 中注入常量哈希构造冲突链验证。

#### 2.2.3 `TopKMaxHeap`（定容大根堆，主结构二）

- `HeapItem = {uint32_t sample_id; uint32_t row_idx; uint8_t label; double dist;}`；`TopKMaxHeap = {HeapItem *items; uint32_t size; uint32_t capacity;}`。
- 严格全序 `heap_item_worse(a,b,ops)`：若 `|a.dist-b.dist| > 1e-12` 则 `a.dist > b.dist`；否则 `a.sample_id > b.sample_id`（等距保留较小 `sample_id`）。每次比较递增 `ops->comparisons`。
- 迭代版 `heap_sift_up` / `heap_sift_down`（O(1) 栈）；`heap_offer` 未满插入、满且新元素更优时替换堆顶并下沉；`heap_extract_sorted` 逆序弹出得到 `(dist asc, sample_id asc)`；额外空间精确为 `K * sizeof(HeapItem)`（`test-ds` 快照 `extra_bytes=72` 对应 K=3）。

#### 2.2.4 `MetricBallTree`（环形边界度量球树，主结构一）

- `BallNode` 字段见 §2.1；`MetricBallTree` 持有连续结点池、质心池（`node_capacity * dim`）、重排置换 `perm`、按叶连续存储的 `reordered_feats`、每个点到自己叶质心的精确距离 `point_radii`。
- 三大不变量：
  1. **分区完备互斥**：内部结点左子 `start_idx == 父 start_idx`，右子 `start_idx == 左子 start_idx + 左子 count`，且 `left.count + right.count == count`。
  2. **双边环形包围**：对子树内任意样本 `p`，`radius_min - 1e-12 ≤ d(p, center) ≤ radius_max + 1e-12`。
  3. **叶容量与退化终止**：叶结点 `1 ≤ count ≤ leaf_size`（`leaf_size` 默认 `ROSE_DEFAULT_LEAF_SIZE=16`）；仅当 `count <= leaf_size` 或 `radius_max <= 1e-12` 时建叶。
- 构建 `bt_build`：求质心与 `(r_min, r_max)`；取距质心最远点 `p1`、再取距 `p1` 最远点 `p2`，按 `d(x,p1) ≤ d(x,p2)` 就地双指针分区并递归。
- 查询 `bt_knn_search`（`bt_knn_search_traced` 带 trace）：
  - 对任一结点计算 `center_dist = d(q, center)`；
  - 当堆已满：`lb = max(0, center_dist - radius_max, radius_min - center_dist)`，若 `lb > τ + ROSE_DIST_EPS`（`τ=heap_top_dist`）则整棵剪枝（`nodes_pruned++`）；
  - 内部结点先访问质心更近的子球；
  - 叶内当堆已满：若 `|center_dist - point_radii[i]| > τ + ROSE_DIST_EPS` 则 O(1) 反三角剪枝（`points_pruned_annular++`），否则调用 `rose_l2_distance` 并 `heap_offer`。
- 动态维护：`bt_insert` 沿路径更新祖先 `radius_min/radius_max/count`（祖先质心不变），叶子超过 `leaf_size` 且 `radius_max > ROSE_DIST_EPS` 时 `bt_split_leaf`。
- 复杂度：平衡建树 `O(N·D·log(N/L))`，最坏 `O(N²·D)`；查询剪枝态 `O(D·log(N/L) + L·D + K log K)`，无剪枝最坏 `O((M+N)·D + N log K)`；额外空间 `O(M·D + N·D + H)`。

#### 2.2.5 `ConfusionGraph`（邻接表有向带权混淆图）

- 以 5 类为顶点，`cm[u][v] > 0`（u≠v）时建边 `u→v`，权重为误分数；维护 `out_degree/in_degree/out_weight/in_weight/num_edges/total_misclassified`。
- 操作：`cg_verify_conservation(g,total_samples)` 校验 `total_misclassified == total_samples - sum(diag)`；`cg_bfs_reachability` 输出跳数与父结点（直接误判 hop=1、间接 hop≥2、不可达 -1）；`cg_dfs_all_simple_paths` 回溯枚举无环简单路径；`cg_top_edges` / `cg_mutual_pairs`。
- 复杂度：建图 `O(V²)`（V=5），BFS `O(V+E)`，额外空间 `O(V+E)`。

#### 2.2.6 `FeatureBank`

- 结构：`track_id, num_samples, feat_dim, dtype, uint32_t *sample_ids, float *features, int8_t *labels, uint8_t *splits`。
- `bank_expected_dim(track_id)`：1→64（traditional）、2→768（deep_frozen）、3→256（deep_trained）。
- 校验顺序：magic `"ROSEFEAT"`、version==2、dtype==1、`n>0`、`0<d<=4096`、track_id 与 dim 匹配、文件长度精确等于 `64 + 4n + 4nd + n + n`。

#### 2.2.7 `FeatureScaler`

- 仅在 TRAIN 行（`TRAIN_ORIG` + 可选 `TRAIN_AUG`）上拟合：
  - Z-Score：`(x-mean)/std`，`std` 为总体标准差；`inv_std=0.0` 的零方差维度输出 `z=0.0`；
  - Fisher 监督权重：γ=`ROSE_FISHER_GAMMA=0.25`，权重均值归一为 1；
  - L2 归一化：`z / max(||z||₂, 1e-12)`（`ROSE_L2_EPS=1e-12`）。
- 二进制：`ROSESCAL` v2，40 字节头 + `double mean[D]` + `double inv_std[D]` + `double fisher_weight[D]` + `uint32_t train_class_counts[5]`。
- 唯一距离核 `rose_l2_distance`：`double s0..s3` 四路累加平方差 + `sqrt`（默认纯 C11 标量核），每次调用 `ops->dist_calcs++`；可选宏 `-DROSE_ENABLE_AVX2_KERNEL=1` 才启用 AVX2 分支（默认不启用）。

#### 2.2.8 `FW-KkNN`（类均衡平方反距离核投票 + 三级破平）

实现：`rose_classify_from_neighbors`（[`c/src/rose_engine.c`](../c/src/rose_engine.c#L322-L396)）。

1. 先验因子：`pi[c] = (N_train / (5 * N_train_c))^beta`（`beta=0` 时恒为 1.0；某类训练数为 0 时 pi=1.0）。
2. 对排序后的前 `k_eff=min(K, N_train)` 个近邻（`y_r`, `d_r` 为真实开方欧氏距离）：
   - `score[y] += pi[y] / (d*d + 1e-6)`
   - `votes[y] += 1`
   - `dist_sum[y] += d`（**真实欧氏距离，不用平方和**）
3. 三级破平（只在 `votes>0` 的类别中）：
   - 第一级：`score` 最大（容差 `ROSE_TIE_TOL=1e-12`）→ `tie_break_level=1`；
   - 第二级：`dist_sum` 最小（容差 `1e-12`）→ `tie_break_level=2`；
   - 第三级：类别编号较小 → `tie_break_level=3`。
4. 常数：`ROSE_DIST_EPS=1e-12`、`ROSE_TIE_TOL=1e-12`、`ROSE_STD_EPS=1e-8`、`ROSE_FISHER_GAMMA=0.25`、`ROSE_DEFAULT_LEAF_SIZE=16`、`ROSE_DEFAULT_K=5`、`ROSE_MAX_DIM=4096`、`ROSE_VERSION_STRING="1.0.0"`。

### 2.3 二进制格式常量

| 构件 | 文件/常量 | 布局 |
| --- | --- | --- |
| `FEATURE_BANK_BIN` | 常量见 [`rose_bank.h`](../c/include/rose_bank.h#L13-L19)；Python 见 [`constants.py`](../rose_detect/constants.py) | 64 字节头：`magic[8]="ROSEFEAT"`、`version(u32)=2`、`track_id(u32)`（1=traditional 64、2=deep_frozen 768、3=deep_trained 256）、`num_samples(u32)`、`feat_dim(u32)`、`dtype(u32)=1`（float32）、`reserved[36]`；紧随 `uint32_t sample_ids[n]`、`float32 features[n*d]`、`int8_t labels[n]`、`uint8_t splits[n]`（0=TRAIN_ORIG, 1=VAL, 2=TEST, 3=TRAIN_AUG）。无路径字节。 |
| `QUERY_VEC_BIN` | `rose_bank.h`：`ROSE_QUERY_HEADER_BYTES=16` | 16 字节头：`magic[8]="ROSEQRY1"`、`feat_dim(u32)`、`dtype(u32)=1`；紧随 `float32 vec[feat_dim]`。`--query-bin -` 从 stdin 读取。 |
| `SCALER_BIN` | `rose_scaler.h`：`ROSE_SCALER_HEADER_BYTES=40` | 40 字节头：`magic[8]="ROSESCAL"`、`version(u32)=2`、`feat_dim(u32)`、`eps_std(f64)`、`fisher_gamma(f64)`、`enable_fisher(u32)`、`l2_norm(u32)=1`；紧随 `double mean[D]`、`double inv_std[D]`、`double fisher_weight[D]`、`uint32_t train_class_counts[5]`。 |
| Python 侧常量 | [`constants.py`](../rose_detect/constants.py#L102-L107) | `FEATURE_BANK_MAGIC=b"ROSEFEAT"`、`FEATURE_BANK_VERSION=2`、`FEATURE_BANK_DTYPE_FLOAT32=1`、`QUERY_VEC_MAGIC=b"ROSEQRY1"`、`SCALER_MAGIC=b"ROSESCAL"`、`SCALER_VERSION=2`；维度 `CONVNEXT_DIM=768`、`METRIC_DIM=256`、`TRADITIONAL_DIM=64`、`IMAGE_SIZE=224`；`DEFAULT_SEED=42`、`DEFAULT_RATIOS=(0.7,0.1,0.2)`、`DEFAULT_AUG_FACTOR=5`。 |
| 预测 CSV 列 | `constants.py`：`PRED_COLUMNS`（25 列） | `sample_id, display_id, split, true_label, true_label_zh, pred_label, pred_label_zh, is_correct, k_used, beta_used, retrieval_mode, top1_neighbor_id, top1_dist, score_0..4, votes_0..4, tie_break_level, dist_evals` |
| 状态码枚举 | `rose_types.h`：`RoseStatus` | `ROSE_OK=0, ROSE_ERR_INVALID_ARG=1, ROSE_ERR_IO=2, ROSE_ERR_BAD_FORMAT=3, ROSE_ERR_DIM_MISMATCH=4, ROSE_ERR_DUPLICATE_KEY=5, ROSE_ERR_NOT_FOUND=6, ROSE_ERR_EMPTY_INDEX=7, ROSE_ERR_OUT_OF_MEMORY=8, ROSE_ERR_INVARIANT=9, ROSE_ERR_EQUIVALENCE=10` |

### 2.4 CLI 子命令列表与示例

`rose_engine --help` 输出（[`c/cli/rose_engine_main.c`](../c/cli/rose_engine_main.c#L2398-L2413)）：

```text
rose_engine 1.0.0 - ISO C11 core engine for rose leaf disease detection
Subcommands:
  test-ds
  test-ae [--e-dist 2.0] [--trace]
  fit-scaler --train-bank <BANK> [--include-aug 1] [--fisher 1] --out <SCALER>
  select-k --bank <BANK> --ks 1,3,5,7,9,11,15 --betas 0.0,0.5 [--include-aug 1] [--scaler <SCALER>] [--out-csv <CSV>]
  verify-equiv --bank <BANK> --k <K> --beta <B> --modes linear,balltree[,fullsort] [--split test] [--scaler <SCALER>]
  predict-one --train-bank <BANK> --scaler <SCALER> --query-bin <QUERY_VEC_BIN|-> --k <K> --beta <B> --mode <balltree|linear|fullsort> [--compare-modes]
  predict-batch --bank <BANK> --split test --k <K> --beta <B> --mode <balltree|linear|fullsort> --out-pred <CSV> --out-cm <CSV> [--filter-pair u,v] [--scaler <SCALER>]
  bench --bank <BANK> --k <K> --beta <B> --leaf-size 16 --trials 3 --out <BENCH_JSON> [--scaler <SCALER>] [--sizes 500,1500,4000]
  trace-one --bank <BANK> --sample-id <ID> --k <K> --beta <B> --mode <MODE> --out <TRACE_JSON> [--scaler <SCALER>] [--leaf-size 16]
  dump-vec --bank <BANK> --sample-id <ID> --lookup <hash|scan>
  graph-analyze --cm-csv <CM_CSV> --out <GRAPH_JSON>
  version | help
```

可直接运行的示例（Windows PowerShell；Linux 去掉 `.exe` 并用 `/` 路径）：

```powershell
# 版本与原生测试（Release 引擎）
.\artifacts\release\bin\win\rose_engine.exe version
.\artifacts\release\bin\win\rose_engine.exe test-ds
.\artifacts\release\bin\win\rose_engine.exe test-ae --e-dist 2.0 --trace
.\artifacts\release\bin\win\rose_engine.exe test-ae --e-dist 1.5

# 特征标准化 / 选参 / 等价性 / 批量 / 基准 / 追踪 / 向量转储 / 混淆图
.\artifacts\release\bin\win\rose_engine.exe fit-scaler --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --include-aug 1 --fisher 1 --out artifacts\validate\scaler.bin
.\artifacts\release\bin\win\rose_engine.exe select-k --bank artifacts\features\deep_trained\features_deep_trained256.bin --ks 1,3,5,7,9,11,15 --betas 0.0,0.5 --include-aug 1 --scaler artifacts\validate\scaler.bin
.\artifacts\release\bin\win\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort --split test
.\artifacts\release\bin\win\rose_engine.exe predict-batch --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --split test --k 1 --beta 0.0 --mode balltree --out-pred artifacts\predict_batch\pred_test.csv --out-cm artifacts\predict_batch\confusion_matrix_test.csv
.\artifacts\release\bin\win\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out artifacts\exp2\bench.json
.\artifacts\release\bin\win\rose_engine.exe trace-one --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --sample-id 6 --k 5 --beta 0.5 --mode balltree --leaf-size 8 --out artifacts\evidence\trace_one.json
.\artifacts\release\bin\win\rose_engine.exe dump-vec --bank artifacts\features\deep_trained\features_deep_trained256.bin --sample-id 6 --lookup hash
.\artifacts\release\bin\win\rose_engine.exe graph-analyze --cm-csv artifacts\predict_batch\confusion_matrix_test.csv --out artifacts\predict_batch\confusion_graph.json
```

错误输出约定（`print_error`，[`rose_engine_main.c`](../c/cli/rose_engine_main.c#L166-L178)）：stdout 输出 `{"command":"...","ok":false,"status":N,"status_name":"...","error":"..."}`，stderr 输出 `rose_engine <command>: <message> (<status_name>)`，进程退出码为 `RoseStatus`（非 0）。正常成功为 0。

### 2.5 编译命令与固定 flags

| 方式 | 命令 | 默认输出 |
| --- | --- | --- |
| Windows（PowerShell，MinGW gcc 8.1.0） | `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1`；可加 `-Out <path>`、`-Sanitize` | `build\rose_engine.exe` |
| Linux / WSL（bash，gcc 15.2.0） | `bash scripts/build.sh [<out>]` | `build/rose_engine` |
| CMake ≥ 3.16 | `cmake -S . -B build`；`cmake --build build`；Debug：`cmake -S . -B build -DROSE_SANITIZE=ON && cmake --build build` | `build/rose_engine(.exe)` |
| Release（Windows） | `python -B scripts\build_release.py`（内部调用 `pwsh -NoProfile -File scripts/build.ps1 -Out artifacts/release/bin/win/rose_engine.exe`） | `artifacts/release/bin/win/rose_engine.exe` |
| Release（Linux/WSL） | `python3 -B scripts/build_release.py`（内部调用 `bash scripts/build.sh <repo>/artifacts/release/bin/linux/rose_engine`） | `artifacts/release/bin/linux/rose_engine` |

固定编译 flags（[`scripts/build.ps1`](../scripts/build.ps1)、[`scripts/build.sh`](../scripts/build.sh)、[`CMakeLists.txt`](../CMakeLists.txt)）：

```text
-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror
-finput-charset=UTF-8 -fexec-charset=UTF-8
Windows 额外：-D__USE_MINGW_ANSI_STDIO=1
Linux 链接额外：-lm
ASan/UBSan：-fsanitize=address,undefined -fno-omit-frame-pointer -g
可选 AVX2：-DROSE_ENABLE_AVX2_KERNEL=1（默认不定义，默认构建为纯 ISO C11 标量核）
```

- 零 VLA、零第三方 C 数据结构库；Windows 专属头（`windows.h`/`io.h`）仅在 `#ifdef _WIN32` 内；Linux 用 `clock_gettime(CLOCK_MONOTONIC)`，Windows 用 `QueryPerformanceCounter`。
- 可选 AVX2 实测（来自 [`OPTIMIZATION_REPORT.md`](OPTIMIZATION_REPORT.md)）：Windows default `431.756/49.968 ms` → AVX2 `201.425/29.253 ms`（2.14×/1.71×）；WSL default `453.020/47.436 ms` → AVX2 `164.445/23.291 ms`（2.75×/2.04×）；两平台 490 TEST 0 差异、确定性计数一致。默认交付不启用。

### 2.6 ASan + UBSan

- 构建 flags：`-fsanitize=address,undefined -fno-omit-frame-pointer -g`（WSL GCC 15.2.0 上实测，见 [`artifacts/evidence/asan_ubsan_run.txt`](../artifacts/evidence/asan_ubsan_run.txt)）。
- 实测 5 条命令全部 exit 0、零泄漏：
  - `test-ds` → `{'total': 34, 'passed': 34, 'failed': 0}`
  - `test-ae --e-dist 2.0 --trace` → `k3 1 霜霉病 k1 3 variant1.5 1`
  - `verify-equiv --bank ... --scaler ... --k 1 --beta 0.0 --modes linear,balltree,fullsort --split test` → `diffs 0 samples 490`
  - `bench --bank ... --scaler ... --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out ...`
  - `trace-one --bank ... --scaler ... --sample-id 6 --k 5 --beta 0.5 --mode balltree --leaf-size 8 --out ...` → `steps_count 302`
- 原始 JSON 输出在 `artifacts/evidence/asan/`。

### 2.7 原生测试 34 项（`test-ds`）

输出 JSON 顶层键：`command`, `ok`, `summary`（`total/passed/failed`）, `tests[]`（每项 `group/name/passed/detail`）, `snapshots`（`s1_balltree_before`, `s1_balltree_after_insert`, `s2_heap_before`, `s2_heap_after_replace`）。

| 分组 | 项数 | 测试名 |
| --- | ---: | --- |
| `label_map` | 2 | `label_map_normal_and_out_of_range`、`label_from_en_alias` |
| `confusion_matrix` | 2 | `cm_zero_add_bounds_accuracy`、`cm_csv_export_and_filter_pair` |
| `SampleSeqList` | 1 | `seqlist_growth_linear_find_counts` |
| `distance` | 1 | `rose_l2_distance_exact_sqrt` |
| `FeatureScaler` | 4 | `scaler_fit_uses_only_train_rows`、`scaler_zero_variance_guard`、`scaler_fisher_positive_mean1_and_l2_norm`、`scaler_save_load_roundtrip` |
| `SampleHashIndex` | 4 | `hash_put_get_duplicate_missing`、`hash_injected_const_collision_chain`、`hash_delete_head_middle_tail_missing`、`hash_rehash_growth_all_hits` |
| `TopKMaxHeap` | 4 | `heap_tie_order_and_extract_sorted`、`heap_ae_standard_edist2_k3_and_k1`、`heap_ae_variant_edist1_5_tie_break`、`heap_vs_merge_sort_equivalence_with_ties` |
| `MetricBallTree` | 6 | `bt_empty_and_invalid_args`、`bt_2d_clustered_topk_equivalence`、`bt_256d_clustered_topk_equivalence`、`bt_degenerate_zero_spread_and_k_gt_n`、`bt_insert_and_leaf_split`、`bt_boundary_within_dist_eps_not_mispruned` |
| `ConfusionGraph` | 4 | `cg_build_conservation_top_edges`、`cg_bfs_hops_parents_and_dfs_paths`、`cg_bidirectional_cycle_terminates_and_mutual_pair`、`cg_zero_error_matrix_and_json` |
| `FeatureBank` | 1 | `feature_bank_and_query_vec_roundtrip` |
| `FW-KkNN` | 4 | `fwkknn_score_priority_and_true_euclidean_dist_sum`、`fwkknn_equal_score_equal_dsum_smaller_label`、`fwkknn_score_tie_resolved_by_dist_sum`、`fwkknn_class_balance_prior_beta` |
| `RoseEngine` | 1 | `engine_synthetic_5class_e2e_all_modes` |
| **合计** | **34** | 34 passed / 0 failed（Windows Release 与 Linux Release 输出逐字节一致） |

关键 detail（来自 [`c11_test_ds.json`](../artifacts/release/acceptance/c11_test_ds.json)）：

- `bt_boundary_within_dist_eps_not_mispruned`：`query=(0,0), K=1; candidates d=1.0 (id2) vs d=1.0-5e-13 (id1); balltree pred id=1 d=1.000000000000000 equals linear`
- `hash_injected_const_collision_chain`：`const_hash: bucket_count=8 collision_count=2 max_chain_len=3`
- `heap_ae_standard_edist2_k3_and_k1`：`K=3 ... -> 1 霜霉病; K=1 -> 3 健康叶`
- `heap_ae_variant_edist1_5_tie_break`：`E(1.5) replaces B; votes 0/1/3 each 1; dist_sum 1.5/1.0/1.0 -> label 1 (smaller id), level=3`
- 快照：`s1_balltree_before`（7 结点）→ `s1_balltree_after_insert`（9 结点，满叶分裂）；`s2_heap_before` → `s2_heap_after_replace`（K=3 堆顶替换并下沉）。

### 2.8 A–E 手算验收（`test-ae`）

查询点 `(0,0)`，A(4,0) 类 0、B(0,2) 类 1、C(1,0) 类 3、D(0,-1) 类 1、E(2,0) 类 0，`sample_id` A=1001 … E=1005。

| 轮次 | 样本 | 距离 | 动作与原因 | 操作后堆数组（按数组下标） |
| ---: | --- | ---: | --- | --- |
| 1 | A | 4.0 | insert：堆未满，尾插 | `[A:4.0]` |
| 2 | B | 2.0 | insert：堆未满，尾插 | `[A:4.0, B:2.0]` |
| 3 | C | 1.0 | insert：堆未满，尾插 | `[A:4.0, B:2.0, C:1.0]` |
| 4 | D | 1.0 | replace：D(1.0) 替换堆顶 A(4.0)，与更差孩子 B(2.0) 交换 | `[B:2.0, D:1.0, C:1.0]` |
| 5 | E | 2.0 | reject：与堆顶 B 等距且 `sample_id` 更大（1005 > 1002） | `[B:2.0, D:1.0, C:1.0]` |
| 结论 | — | — | 排序近邻 C(1003,1.0), D(1004,1.0), B(1002,2.0) → 1 类 2 票 | K=3 输出 **`1 霜霉病`**；K=1 输出 **`3 健康叶`** |

`--e-dist 1.5` 变体：E(1.5) 替换 B，堆数组 `[E:1.5, D:1.0, C:1.0]`；排序近邻 C(1003,1.0), D(1004,1.0), E(1005,1.5)；三类各 1 票，`dist_sum` 类 0=1.5、类 1=1.0、类 3=1.0 → 类 1 与类 3 平局 → 取较小类别号 → **`1 霜霉病`**，`tie_break_level=3`。

### 2.9 trace-one / dump-vec / compare-modes

- `trace-one --bank <BANK> --sample-id <ID> --k <K> --beta <B> --mode <MODE> --out <TRACE_JSON> [--scaler <SCALER>] [--leaf-size 16]`：
  - 输出 `step_01`（`SampleHashIndex` 定位 `sample_id → row_idx`）、`step_02`（`FeatureScaler` 前后摘要与 `scaled_norm=1`）、`steps[]`（球树 `VISIT_LEFT_FIRST`/`VISIT_RIGHT_FIRST`/`PRUNED_SUBTREE`/`LEAF_EVAL` 或堆操作）、`neighbors[]`、`scores[]`、`votes[]`、`dist_sum[]`、`tie_break_level`、`pred_label/pred_en/pred_zh`、`ops`。
  - 证据：仓库 [`artifacts/evidence/trace_one.json`](../artifacts/evidence/trace_one.json)（`sample_id=6, k=5, beta=0.5, leaf_size=16`，202 步，`pred=0 黑斑病`）；Release [`artifacts/release/predict_one/trace_one.json`](../artifacts/release/predict_one/trace_one.json)（在线 `QUERY_VEC_BIN` 模式，`sample_id=0, row_idx=null`，K=1，192 步，`pred=0 黑斑病`，`ops={dist_calcs:420, comparisons:486, swaps_or_moves:3, nodes_visited:189, nodes_pruned:45, points_pruned_annular:246, extra_bytes:48}`）。
- `dump-vec --bank <BANK> --sample-id 6 --lookup hash|scan`：同一向量两种定位方式结果一致（实测 `row_idx=5`、`feat_dim=256`、`split=TEST`、`label=0 黑斑病`），`hash` 比较次数 1，`scan` 比较次数 6；`bucket_count=32768, size=9321, load_factor=0.284454345703125, collision_count=1243, max_chain_len=4`（[`dump_vec_hash.json`](../artifacts/evidence/dump_vec_hash.json)、[`dump_vec_scan.json`](../artifacts/evidence/dump_vec_scan.json)）。
- `predict-one ... --compare-modes`：输出 `compare_modes = {linear:{...}, balltree:{...}, equivalent:bool, differences:int, max_distance_diff:number, equivalence:"PASS (N diffs)"}`。Release 实测 `equivalent=true, differences=0, max_distance_diff=0, equivalence="PASS (0 diffs)"`；两模式 ops 对比：linear `dist_calcs=8585`，balltree `dist_calcs=420, nodes_visited=189, nodes_pruned=45, points_pruned_annular=246`。

---

## 3. Python 编排层 `rose_detect`

### 3.1 模块职责

| 模块 | 职责 |
| --- | --- |
| [`constants.py`](../rose_detect/constants.py) | 五类 `CLASS_SPECS`（`id/en/zh/reference_orig` = 335/316/712/668/427）、大小写别名 `LABEL_ALIASES`（`"black sport"→0`）、`normalize_label/label_en/label_zh`；split 常量（0/1/2/3/255）、track id 与维度（1/64、2/768、3/256）、检索模式（`linear`/`balltree`/`fullsort`）、二进制 magic/version、`MANIFEST_COLUMNS`、`EXCLUSION_COLUMNS`、`PRED_COLUMNS`、`DEFAULT_SEED=42`、`DEFAULT_RATIOS=(0.7,0.1,0.2)`、`DEFAULT_AUG_FACTOR=5`、`IMAGE_SIZE=224` |
| [`preprocessing.py`](../rose_detect/preprocessing.py) | `read_image_bytes`、`decode_rgb_image`（`verify()+load()`、EXIF 校正、转 RGB、最小边 16px 校验）、`resize_whole_leaf`（224×224 双线性整叶缩放，显式禁止 CenterCrop）、`preprocess_rgb/bytes/file`、`preprocess_image_for_model`；返回后不携带任何路径/文件名 |
| [`data_governance.py`](../rose_detect/data_governance.py) | `resolve_original_root`（只接受 `Original_Rose_leaf_Disease_Dataset`，不回退 Precessed/Augmented）、`compute_phash64`（32×32 灰度 2-D DCT-II 8×8 低频中位数阈值）、`hamming_distance_hex`、`apply_augmentation`、`prepare_data`（P1–P5 排除、同源聚类、7:1:2 分层、仅 TRAIN 5× 增强、账目守恒、demo_samples、variant 审计）；`read_manifest`/`load_manifest_image` |
| [`traditional.py`](../rose_detect/traditional.py) | 64 维纯像素传统特征（固定顺序 5 组：`hsv_hist` 24 + `lab_pathology` 14 + `glcm` 10 + `lbp` 10 + `edge_hole` 6）；`extract_traditional_features`、`extract_traditional_bank` |
| [`encoder.py`](../rose_detect/encoder.py) | `MetricEncoder`（ConvNeXt-Tiny features + avgpool + top LayerNorm2d + Projection Neck `Linear(768,512)→LayerNorm(512)→GELU→Dropout(0.2)→Linear(512,256)` + L2 归一化，eps=1e-12，无任何分类头）；`FrozenConvNeXtBackbone`（768 维冻结基线）；临时训练头 `ArcFaceHead`/`SupConLoss`（温度 0.10）不落盘；`train_encoder`（`full` 两阶段 / `neck-only` 兜底、VAL 余弦近邻早停、永久去头、去头静态审计、训练日志）；`load_encoder`/`encode_pil_image`/`encode_uint8_array`；`extract_deep_features`（deep-trained 256 / deep-frozen 768）；推理关闭 TF32（`cudnn.allow_tf32=False`、`cuda.matmul.allow_tf32=False`、`float32_matmul_precision="highest"`） |
| [`features_io.py`](../rose_detect/features_io.py) | `FEATURE_BANK_BIN`/`QUERY_VEC_BIN`/`SCALER_BIN` 读写（与 C11 完全一致）；`apply_scaler_like_c`；`audit_feature_bank` 5 项强制审计（`row_count_matches_manifest`、`sample_id_unique`、`dim_matches_nominal`、`no_nan_or_inf`、`no_zero_norm_rows`，track 3 额外检查向量范数在 `[0.999, 1.001]`）；`sha256_file`、`write_csv`、`read_csv_dicts`、`write_json`、`read_json` |
| [`engine.py`](../rose_detect/engine.py) | `resolve_engine(explicit)` 解析顺序：显式 → `$ROSE_ENGINE` → `<repo>/build/{rose_engine.exe,rose_engine,bin/...,Debug/...,Release/...,c/...}` → `shutil.which("rose_engine")`；`run_engine`、`run_engine_json`、`run_engine_to_file_json`、`EngineError` |
| [`experiments.py`](../rose_detect/experiments.py) | `validate`（14 组 K×beta 网格）、`exp1_features`（4 轨道对比 + 训练增益消融 + 混淆矩阵/翻转表）、`exp2_structures`（`verify-equiv` 等价门禁 + `bench` 3 次计时 + 多尺度曲线 + 内存/操作计数） |
| [`predict.py`](../rose_detect/predict.py) | `predict_one`（读字节→解码→编码→写临时 `QUERY_VEC_BIN`→调用 `predict-one`/`trace-one`→可选图）与 `predict_batch`（调用 `fit-scaler`（可选）/`predict-batch`/`graph-analyze`、混淆矩阵守恒核验、可选 ≥20 张在线离线一致性） |
| [`evidence.py`](../rose_detect/evidence.py) | `export_evidence`（`test-ds`/`test-ae` 原始输出、`trace-one`、`dump-vec`、8 张 300DPI 图、去头静态审计、源码合规审计、`evidence_index.json`）；`audit_encoder_checkpoint`；`audit_source_compliance`（禁用库 `sklearn/scikit-learn/faiss/annoy/hnswlib`；硬编码路径正则 `[A-Za-z]:\Users\`、`[A-Za-z]:/Users/`、`/home/<name>/`、`/mnt/<letter>/`；Python 扫描排除 `__pycache__/.venv/build/artifacts/.git`） |
| [`plots.py`](../rose_detect/plots.py) | 300 DPI 中文图：`plot_system_flow`（图 1）、`plot_balltree_state`（图 S1）、`plot_heap_state`（图 S2）、`plot_ae_flow`（图 A1）、`plot_exp2_bench`（图 2）、`plot_single_prediction`（图 3）、`plot_confusion_pair`、`plot_exp1_accuracy`；`save_figure` 强制 300 DPI |
| [`report.py`](../rose_detect/report.py) | 离线单文件 HTML 技术仪表盘：`collect_report_data`、`render_dashboard_html`、`build_dashboard`；10 个章节、33 张图 base64 内嵌、零外链 |
| [`console.py`](../rose_detect/console.py) | 操控台后端：`inspect_dataset_root`、`safe_extract_zip`、`JobManager`（单任务线程 + 实时日志）、`RoseConsole`（状态、数据集、模型、任务定义、13 种任务、报告生成、HTTP API）、`ConsoleHTTPHandler`、`ConsoleHTTPServer`、`create_server`、`console_main` |
| [`console_ui.py`](../rose_detect/console_ui.py) | 离线中文单页 HTML/CSS/JS（`build_html()`），8 个功能区、无外部资源 |
| [`cli.py`](../rose_detect/cli.py) / [`__main__.py`](../rose_detect/__main__.py) | 统一入口 `rose-detect` / `python -m rose_detect`：9 个业务子命令 + `console`；`_configure_stdio()` 强制 UTF-8；`--version` 输出 `rose-detect 1.0.0` |

### 3.2 9 个业务子命令 + `console`

| # | 子命令 | 关键参数 | 作用与产物 |
| ---: | --- | --- | --- |
| 1 | `prepare-data` | `--dataset-root` `--out-dir` `[--external-split]` `[--audit-variant-root]` `[--seed 42]` `[--ratios 0.7 0.1 0.2]` `[--aug-factor 5]` | 生成 `split_manifest.csv`、`excluded_audit.csv`、`accounting.json`、`variant_diff.csv`、`demo_samples/` |
| 2 | `train-encoder` | `--dataset-root` `--manifest` `--out-dir` `[--seed 42]` `[--device auto|cpu|cuda]` `[--train-mode full|neck-only]` `[--epochs-warmup 5]` `[--epochs-finetune 25]` `[--batch-size 32]` `[--patience 6]` `[--no-progress]` | 产出 `metric_encoder_convnext_tiny.pt`、`metric_encoder_metadata.json`、`head_strip_audit.json`、`train_log.json` |
| 3 | `extract-features` | `--dataset-root` `--manifest` `--track deep-trained|deep-frozen|traditional|all` `--out-dir` `[--encoder-ckpt]` `[--device]` `[--batch-size 32]` | 三轨 `FEATURE_BANK_BIN` + 审计 JSON |
| 4 | `validate` | `--feature-bank` `[--k-grid 1 3 5 7 9 11 15]` `[--beta-grid 0.0 0.5]` `--out-dir` `[--include-aug 1]` | 14 组网格结果、`validate_summary.json`、`scaler.bin` 等 |
| 5 | `exp1-features` | `--trad-bank` `--deep-trained-bank` `[--deep-frozen-bank]` `--k` `--beta` `--out-dir` | `exp1_summary.json`、每轨预测 CSV/混淆矩阵/翻转表、`figures/` |
| 6 | `exp2-structures` | `--deep-trained-bank` `--k` `--beta` `[--leaf-size 16]` `--out-dir` `[--scaler]` `[--trials 3]` | `verify_equiv.json`、`bench.json`、`exp2_summary.json`、`figures/` |
| 7 | `predict-one` | `--image` `--encoder-ckpt` `--train-bank` `--scaler` `--k` `--beta` `[--retrieval-mode balltree|linear|fullsort]` `[--leaf-size 16]` `[--trace-out]` `[--compare-modes]` `[--out-json]` `[--figure-out]` `[--device auto|cpu|cuda]` | `pred_one.json`、`trace_one.json`、`fig3_single_prediction.png` |
| 8 | `predict-batch` | `--feature-bank` `--manifest` `--k` `--beta` `[--retrieval-mode balltree|linear]` `--out-dir` `[--filter-pair u,v]` `[--scaler]` `[--verify-online-subset 20 --dataset-root --encoder-ckpt]` `[--device]` | `pred_test.csv`、`confusion_matrix_test.csv`、`misclassified_test.csv`、`predict_batch.json`、`confusion_graph.json`、`cm_verification.json`、`online_offline_consistency.json`、可选 `filter_pair_*.csv` |
| 9 | `export-evidence` | `--out-dir` `[--deep-trained-bank]` `[--sample-id]` `[--e-dist 2.0]` `[--exp1-summary]` `[--bench-json]` `[--pred-one-json]` `[--image]` `[--encoder-ckpt]` `[--scaler]` | `artifacts/evidence/`：原始 C11 JSON、trace、dump-vec、8 张 300DPI PNG、去头/源码审计、`evidence_index.json` |
| 10 | `console` | `[--host 127.0.0.1]` `[--port 8765]` `[--artifacts]` `[--dataset-root]` `[--no-browser]` `[--engine]` | 启动离线可视化操控台（常驻本地 Web 服务，不属于输出 JSON 的业务子命令） |

说明：`export-evidence` 的 `--engine`（以及所有业务子命令共同的 `--engine`）优先于 `ROSE_ENGINE` 环境变量；本轮的 Release 验证通过 `ROSE_ENGINE` 环境变量指定引擎。

### 3.3 `resolve_engine` 解析顺序（[`engine.py`](../rose_detect/engine.py#L24-L52)）

1. 显式 `explicit` 参数（CLI `--engine`）；
2. 环境变量 `ROSE_ENGINE`；
3. 仓库候选路径：`<repo>/build/rose_engine.exe`、`<repo>/build/rose_engine`、`<repo>/build/bin/*`、`<repo>/build/Debug/*`、`<repo>/build/Release/*`、`<repo>/c/rose_engine*`；
4. `PATH` 中的 `rose_engine`。

找不到时抛出 `FileNotFoundError`：`rose_engine executable not found. Build it first (e.g. pwsh scripts/build.ps1 or bash scripts/build.sh) or set the ROSE_ENGINE environment variable.`

---

## 4. 数据流（端到端）

```text
<DATASET_ROOT>（只使用 Original_Rose_leaf_Disease_Dataset/{Train,Test}）
  │
  ├─ prepare-data ──► artifacts/work_data/
  │      split_manifest.csv（9321 行；12 列）
  │      excluded_audit.csv、accounting.json、variant_diff.csv、demo_samples/（25 张 512×512）
  │      实测：实收 2458 → 排除 5（P5）→ TRAIN_ORIG 1717 / VAL 246 / TEST 490
  │            TRAIN_AUG 6868（仅训练集 5×）→ manifest 9321；VAL/TEST 增强 = 0
  │
  ├─ train-encoder ──► artifacts/train_encoder/models/
  │      metric_encoder_convnext_tiny.pt（113,449,035 bytes，去头）
  │      metric_encoder_metadata.json（28,346,208 参数；best_epoch=8；best_val_acc=0.9959349632263184）
  │      head_strip_audit.json（186 键，0 违规）
  │
  ├─ extract-features --track all ──► artifacts/features/
  │      traditional/features_traditional64.bin（track_id=1, dim=64, n=9321）
  │      deep_frozen/features_deep_frozen768.bin（track_id=2, dim=768, n=9321）
  │      deep_trained/features_deep_trained256.bin（track_id=3, dim=256, n=9321）
  │
  ├─ validate（VAL 246，无增强）──► artifacts/validate/
  │      scaler.bin；网格 7 K × 2 beta = 14 组；best K*=1, beta*=0.0
  │      VAL accuracy=0.9959349593495935（245/246），macro_recall=0.9941176470588236
  │
  ├─ exp1-features（TEST 490）──► artifacts/exp1/exp1_summary.json
  │      traditional: 450/490 = 0.918367（macro 0.910259）
  │      deep_frozen: 481/490 = 0.981633（macro 0.978536）
  │      deep_trained: 489/490 = 0.997959（macro 0.997619）
  │      deep_trained_orig_only: 489/490 = 0.997959
  │
  ├─ exp2-structures ──► artifacts/exp2/
  │      verify_equiv.json：490 样本、0 差异、max_distance_diff=0、lookup_mismatch=0
  │      bench.json：n_train=8585；preprocess_ms=0.1143999993801117；index_build_ms=97.4552999958396（linear=0）
  │        linear median 425.139 ms（3 次：425.139/425.208/424.891）
  │        balltree median 47.277 ms（3 次：48.608/47.277/47.228）
  │        avg_dist_calcs 8585 → 703.361224489796；prune_rate=0.23226641486088273
  │        memory_bytes：shared_base 9,600,694；balltree_total_extra 21,348,432；index_total_extra 30,747,416
  │        scaling n_train = [500, 1500, 4000, 8585]
  │
  ├─ predict-one ──► artifacts/predict_one/（Release 包另存一份到 artifacts/release/predict_one/）
  │      pred_one.json、trace_one.json（192 步）、fig3_single_prediction.png（300 DPI，3,156,883 bytes）
  │      实测：pred_label=0、pred_zh=黑斑病；Top-1 sample_id=22、dist=0.010224860657728131
  │            compare_modes：PASS (0 diffs)
  │
  ├─ predict-batch（TEST 490）──► artifacts/predict_batch/
  │      predict_batch.json：correct=489 / total=490 / accuracy=0.9979591836734694
  │      混淆矩阵 [[67,0,0,0,0],[0,63,0,0,0],[0,0,142,0,0],[0,0,0,134,0],[0,0,0,1,83]]
  │      行合计 [67,63,142,134,84]；唯一误分：真实虫孔 → 预测健康叶（R02422）
  │      confusion_graph.json：num_edges=1，total_misclassified=1，conservation_ok=true
  │      online_offline_consistency.json：20 张，max feature diff=3.725290298461914e-8，Top-K/预测全部一致
  │
  ├─ export-evidence ──► artifacts/evidence/
  │      c11_test_ds.json、c11_test_ae.json、trace_one.json、dump_vec_hash.json、dump_vec_scan.json
  │      8 张 300DPI 图、head_strip_static_audit.json、source_compliance_audit.json、evidence_index.json
  │
  ├─ acceptance_check ──► artifacts/acceptance/acceptance_report.json（11/11 PASS）
  │        Release 复验：artifacts/release/acceptance/acceptance_report.json（11/11 PASS，2026-12-30 10:16:56）
  │
  └─ build_report ──► artifacts/report/dashboard.html（技术文档，10 章节/33 图/零外链）
```

### 4.1 数据治理（`prepare-data`）具体规则

- **唯一数据源**：`resolve_original_root` 只接受 `<dataset_root>/Original_Rose_leaf_Disease_Dataset`（或其自身直接包含 `Train`/`Test`，或唯一的同名后代目录）；`Precessed` 仅用于 `--audit-variant-root` 审计，`Augmented` 永不使用。
- **标签映射**：按规范化英文名查表（大小写/下划线/连字符归一）；`Black Sport`（Test 目录拼写）与 `Black Spot` 均映射到 0 黑斑病；未命中 → `P1_UNMAPPED_LABEL`。
- **互斥排除优先级（每张图只扣一次）**：`P1_UNMAPPED_LABEL` → `P2_CORRUPT_IMAGE` → `P3_SHA256_LABEL_CONFLICT` → `P4_SHA256_EXACT_DUP` → `P5_HOMOLOGY_LABEL_CONFLICT`。
- **同源聚类（Homology Guard）**：`compute_phash64`（32×32 灰度 2-D DCT-II，取 8×8 低频块，中位数阈值，16 位十六进制）；Hamming 距离 ≤ `HOMOLOGY_HAMMING_THRESHOLD=4` 的候选对再用 32×32 RGB 像素 MAE ≤ `HOMOLOGY_PIXEL_MAE_THRESHOLD=12.0` 复核（防白底玫瑰叶单链误连），并查集聚类；同源簇在划分中不可拆分。实测 `homology_groups_total=2441`、`homology_groups_multi=12`、排除 5 张（全部为 P5 同源跨类冲突）。
- **分层划分**：每类按 `7:1:2`（`DEFAULT_RATIOS=(0.7,0.1,0.2)`）、随机种子 `DEFAULT_SEED=42`；`TRAIN_ORIG=1717 / VAL=246 / TEST=490`。
- **仅训练集 5× 增强**（`aug_factor=5`，每张 TRAIN 原图生成 4 张，`aug_tag` 1–4，`AUGMENT_SEED=42`）：
  - `aug_1` 水平翻转；`aug_2` 垂直翻转；
  - `aug_3` +15° reflect 填充旋转 + 亮度 +10%；
  - `aug_4` −15° reflect 填充旋转 + 对比度 +10%；
  - `VAL/TEST` 增强数严格为 0；`aug_parents_all_train_orig=true`。
- **编号**：`sample_id` 连续正整数；展示编号原图 `R00000`–`R02452`，增强图 `A00000_1`–`A02452_4`。
- **账目实测**（[`accounting.json`](../artifacts/work_data/accounting.json)）：实收 2458，排除 5，`TRAIN_ORIG` 1717，`VAL` 246，`TEST` 490，`TRAIN_AUG` 6868，`manifest_rows` 9321；五类 received = 335/316/712/668/427；`conservation_asserted=true`。

### 4.2 三轨特征

| 轨道 | 文件 | `track_id` | 维度 | 用途 |
| --- | --- | ---: | ---: | --- |
| 传统特征 | `artifacts/features/traditional/features_traditional64.bin` | 1 | 64 | 实验一对照 |
| 冻结预训练深度特征 | `artifacts/features/deep_frozen/features_deep_frozen768.bin` | 2 | 768 | 实验一深度基线 |
| 微调深度度量特征 | `artifacts/features/deep_trained/features_deep_trained256.bin` | 3 | 256 | 主轨，VAL/EXP1/EXP2/predict |

传统 64 维固定分组（[`traditional.py`](../rose_detect/traditional.py)）：`hsv_hist` 24（H 12 bins [0,360) + S 6 bins [0,1] + V 6 bins [0,1]）、`lab_pathology` 14（L*/a*/b* 的 mean/std/skewness 9 + ExG mean/std 2 + 暗斑/黄褐/紫红像素比 3）、`glcm` 10（d=1 与 d=3 各 contrast/dissimilarity/homogeneity/energy/correlation，4 方向平均）、`lbp` 10（旋转不变 uniform LBP，P=8,R=1，10 bins）、`edge_hole` 6（Sobel 梯度均值/标准差/90 分位、强边缘比例、Laplacian 方差、高对比跳变比例）。

深度 256 维：`ConvNeXt-Tiny` 主干（`features` + `avgpool` + top `LayerNorm2d`，768 维）→ Projection Neck `Linear(768,512)→LayerNorm(512)→GELU→Dropout(0.2)→Linear(512,256)` → L2 归一化（eps=1e-12）；训练阶段使用临时 `ArcFaceHead`（逆平方根类平衡权重）与 `SupConLoss`（温度 0.10），导出时永久剥离分类头。

### 4.3 VAL 选参、实验一、实验二（实际数值）

- **VAL 选参**：`--k-grid 1 3 5 7 9 11 15` × `--beta-grid 0.0 0.5` = 14 组；选择规则 `VAL accuracy max → macro recall max → smaller K → smaller beta`；结果 `K*=1, beta*=0.0`，`VAL accuracy=0.9959349593495935`，`macro_recall=0.9941176470588236`（[`validate_summary.json`](../artifacts/validate/validate_summary.json)）。
- **实验一（TEST 490）**：见 §4 数据流：传统 64 维 450/490 = 0.918367（macro 0.910259）；冻结 768 维 481/490 = 0.981633（macro 0.978536）；微调 256 维 489/490 = 0.997959（macro 0.997619）；仅原图库微调 489/490 = 0.997959（[`exp1_summary.json`](../artifacts/exp1/exp1_summary.json)）。
- **实验二（TEST 490，先等价后计时）**：
  - 等价门禁：`verify_equiv.json` 490 样本 0 差异、`max_distance_diff=0`、`lookup_check.seq_vs_hash_mismatches=0`（三模式 `linear,balltree,fullsort`）。
  - 主实验：Linear+Heap 3 次 `425.1392 / 425.2077 / 424.8910 ms`，中位数 `425.1392 ms`；BallTree+Heap 3 次 `48.6075 / 47.2775 / 47.2277 ms`，中位数 `47.2775 ms`；平均距离计算/查询 `8585 → 703.3612`；剪枝率 `0.2323`。
  - 预处理与建索引单列：`preprocess_ms=0.1143999993801117`，`index_build_ms=97.4552999958396`（`index_build_ms_balltree=97.4552999958396`，`index_build_ms_linear=0`）。
  - 额外空间字节级：`shared_base_bytes=9,600,694`、`scaled_train_bytes=8,791,040`、`balltree_meta_bytes=4,571,216`、`balltree_reordered_feats_bytes=16,777,216`、`balltree_total_extra_bytes=21,348,432`、`hash_extra_bytes=411,280`、`seq_extra_bytes=196,664`、`index_meta_bytes=13,970,200`、`index_total_extra_bytes=30,747,416`、`query_stack_heap_bytes=1,072`。
  - 多规模：`n_train = 500 / 1500 / 4000 / 8585`。
  - 原始文件：[`bench.json`](../artifacts/exp2/bench.json)、[`verify_equiv.json`](../artifacts/exp2/verify_equiv.json)。

### 4.4 单图与批量预测

- **单图（Release 引擎实测，见 §0）**：`0 黑斑病`，Top-1 `sample_id=22`、`dist=0.010224860657728131`，`--compare-modes` `PASS (0 diffs)`；`trace_one.json` 192 步；图 3 为 300 DPI PNG（3,156,883 bytes）。
- **批量（已有仓库产物）**：TEST 490 张，正确 489，准确率 `0.9979591836734694`；5×5 混淆矩阵行合计 `[67,63,142,134,84]`；唯一误分 `R02422`（真实虫孔 → 预测健康叶）；混淆图 1 条边 `4→3`（权重 1），守恒通过；20 张在线/离线一致性：特征最大绝对误差 `3.725290298461914e-8`（< 1e-5），Top-K 与预测全部一致（[`predict_batch.json`](../artifacts/predict_batch/predict_batch.json)、[`cm_verification.json`](../artifacts/predict_batch/cm_verification.json)、[`confusion_graph.json`](../artifacts/predict_batch/confusion_graph.json)、[`online_offline_consistency.json`](../artifacts/predict_batch/online_offline_consistency.json)）。
- **防路径/文件名泄露**：改名对抗测试把同一张 TEST 图复制为 `Insect_Hole_FAKE_Black_Spot.jpg` 与 `Healthy_Leaf_100pct.jpg`，`max_abs_feature_diff=0.0`、预测/Top-K/scores/votes 全一致（[`path_leak_rename_test.json`](../artifacts/release/acceptance/path_leak_rename_test.json)）。

---

## 5. 可视化操控台架构

### 5.1 进程模型与默认路径

- 入口：`python -B -m rose_detect console [--host 127.0.0.1] [--port 8765] [--artifacts <DIR>] [--dataset-root <DIR>] [--no-browser]`；或 `rose-console.cmd` / `rose-console.sh`。
- 服务器：`ConsoleHTTPServer(ThreadingHTTPServer)`（`daemon_threads = True`、`allow_reuse_address = True`），处理器 `ConsoleHTTPHandler(BaseHTTPRequestHandler)`；前端为 `console_ui.build_html()` 返回的离线单页（无外部 CDN/字体/脚本）。
- 默认监听：`127.0.0.1:8765`（只监听本机，`allow_reuse_address` 允许快速重启）。
- 默认目录（相对 `<artifacts>`，dist 下 `<artifacts>` 默认为 `<dist>/run/artifacts`）：
  - `console_reports/`：检测报告 HTML（`rose_leaf_detection_report_YYYYMMDD_HHMMSS.html`、`rose_leaf_detection_report_latest.html`、`latest_report.json`）
  - `console_uploads/`：上传图片与 ZIP 解压目录
  - `console_outputs/predict_one/`：操控台单图预测输出（`pred_one.json`、`trace_one.json`、`fig3_single_prediction.png`）
  - `console_state.json`：记住最近导入的 `dataset_root`
- 启动器：
  - 仓库：[`rose-console.cmd`](../rose-console.cmd) → `python -m rose_detect console %*`；[`rose-console.sh`](../rose-console.sh) → `exec python3 -m rose_detect console "$@"`
  - dist：`<dist>\rose-console.cmd` / `<dist>/rose-console.sh`（经 `bootstrap.py` 用 dist 的 `.venv` 与 dist 的引擎，见 §6.3）
- 状态查询：`GET /api/status` 返回 `app`（含 `is_dist`）、`engine`（`ok/path/version/protocol/error`）、`dataset`、`dataset_root`、`model`（`ready/best_epoch/best_val_acc/checkpoint_sha256/checkpoint_bytes/...`）、`test_accuracy/correct/total`、`paths`、`technical_dashboard`、`latest_report`、`job`。

### 5.2 HTTP 端点（[`console.py`](../rose_detect/console.py#L2025-L2212)）

| 方法 | 路径 | 请求 | 响应 / 行为 |
| --- | --- | --- | --- |
| GET | `/`、`/index.html` | — | 200，离线中文单页 HTML |
| GET | `/favicon.ico` | — | 204 |
| GET | `/api/status` | — | 系统/引擎/数据集/模型/任务快照 |
| GET | `/api/job` | — | 当前任务（含 steps、logs、result） |
| GET | `/api/results` | — | `collect_results()`：dataset、model、validate、exp1、exp2、predict_batch、predict_one、latest_prediction、reports、technical_dashboard、avx2_opt_in |
| GET | `/api/samples` | — | 前 30 张 TEST 样本（`sample_id/display_id/label_zh/label_en/file_name`） |
| GET | `/api/reports` | — | 历史检测报告列表 |
| GET | `/api/technical_doc` | — | 原技术仪表盘 `artifacts/report/dashboard.html`（不存在 404） |
| GET | `/api/artifact_file?path=...` | 相对 artifacts 或 outputs 的路径 | 读取 artifacts 内文件；路径穿越返回 400 `非法路径`，不存在 404 |
| GET | `/api/report/download?name=...` | 报告文件名（限 `.html`） | 打开/下载 `console_reports/` 内的报告；限制在该目录内 |
| POST | `/api/dataset/import` | JSON `{"path": "..."}` | 调用 `inspect_dataset_root` 校验并写入 `console_state.json` |
| POST | `/api/dataset/upload?filename=...` | 原始 ZIP 字节 | 流式写入临时 ZIP → `import_dataset_zip_file` 安全解压并定位 `Original_Rose_leaf_Disease_Dataset` |
| POST | `/api/job/start` | JSON `{"task": "...", "params": {...}}` | 启动 13 种后台任务之一；已有运行中任务时返回 409 |
| POST | `/api/job/cancel` | — | 取消当前任务（终止子进程） |
| POST | `/api/upload_image?filename=...` | 原始图片字节 | 校验可解码，保存到 `console_uploads/` |
| POST | `/api/predict_image?filename=...` | 原始图片字节 | 保存并立即 `predict-one`，返回压缩预测结果 |
| POST | `/api/predict_sample` | JSON `{"sample_id": 6}` | 定位 TEST 样本图片并执行 `predict-one` |
| POST | `/api/report/generate` | — | 生成检测报告 HTML + latest 副本 + `latest_report.json` |

### 5.3 13 种后台任务（`RoseConsole.TASK_LABELS`，[`console.py`](../rose_detect/console.py#L791-L805)）

| 任务键 | 中文标签 | 实际步骤（均由 `build_steps` 生成） |
| --- | --- | --- |
| `full_pipeline` | 一键完整训练并评测（含生成报告） | 10 个 deferred 步骤：prepare → train → extract → validate → exp1 → exp2 → predict_one → predict_batch → export_evidence → generate_report |
| `quick_evaluate` | 不重训，快速重新评测并生成报告 | predict_one → predict_batch → generate_report |
| `prepare` | 数据预处理（去重/同源聚类/7:1:2 划分/仅训练集 5× 增强） | `prepare-data` |
| `train` | 训练编码器（ConvNeXt-Tiny + ArcFace + SupCon） | `train-encoder` |
| `extract` | 提取三轨特征（传统 64 / 冻结 768 / 微调 256） | `extract-features --track all` |
| `validate` | 在无增强 VAL 上网格搜索 (K*, beta*) | `validate` |
| `exp1` | 实验一：四种特征方案对比 | `exp1-features` |
| `exp2` | 实验二：线性扫描 vs 度量球树检索对比 | `exp2-structures` |
| `predict_one` | 单图预测（测试集首张） | `predict-one`（K=1、beta=0.0、balltree、leaf 16、`--trace-out`、`--compare-modes`） |
| `predict_batch` | 批量测试 TEST 490 张 + 混淆矩阵 | `predict-batch --verify-online-subset 20 --filter-pair 4,3` |
| `export_evidence` | 导出 C11 测试/追踪/高清图/审计证据 | `export-evidence` |
| `generate_report` | 生成玫瑰花叶病虫害检测报告 | 调用 `RoseConsole.generate_report()`（非子进程） |
| `selfcheck` | 系统自检 | 3 步：`python -m rose_detect --version`、`rose_engine version`、`rose_engine test-ds` |

`JobManager` 行为：同一时间只允许一个 running 任务（否则 `RuntimeError("已有任务正在运行…")` → HTTP 409）；后台线程以 `subprocess.Popen(stdout=PIPE, stderr=STDOUT, encoding="utf-8")` 流式收集日志并实时回传；日志超过 4000 行时保留最后 3000 行；历史保留最近 8 个任务；`cancel()` 会 `proc.terminate()`。

### 5.4 `manifest_dataset_root()`（数据集基准目录自动探测）

位置：[`rose_detect/console.py`](../rose_detect/console.py#L832-L863) 的 `RoseConsole.manifest_dataset_root()`；调用点：[`_step_train`](../rose_detect/console.py#L879-L904)（`--dataset-root`）、[`_step_extract`](../rose_detect/console.py#L906-L923)、[`_step_predict_batch`](../rose_detect/console.py#L1000-L1023)。

- 背景：`prepare-data` 写入的 `rel_image_key` 形如 `Original_Rose_leaf_Disease_Dataset/Test/Black Sport/Black_Sport (14).jpg`，是相对传入的 `--dataset-root` 生成的；如果用户导入的是上层目录（如 `选题3-数据集` 而不是其下的 `ros`），直接 `dataset_root / rel_image_key` 会找不到图片。实测缺陷记录见 [`artifacts/logs/gui_browser_test.log`](../artifacts/logs/gui_browser_test.log)：修复前 `BATCH_JOB failed 1`，修复后 `BATCH_JOB success 0`。
- 算法：读取 manifest 第一张 TEST 行（无 TEST 则第一行）的 `rel_image_key`，依次探测 `dataset_root`、其父目录、祖父目录、`inspect_dataset_root` 得到的 `original_root` 及其父/祖父目录，返回第一个满足 `cand / rel_image_key` 为文件的目录；全部不匹配则回退返回 `dataset_root`。
- 该函数返回的路径会被传给 `train-encoder`、`extract-features`、`predict-batch --verify-online-subset` 的 `--dataset-root`；`predict-one` 直接使用图片完整路径。
- `_find_default_dataset()`（[`console.py`](../rose_detect/console.py#L520-L533)）在未指定 `--dataset-root` 且无 `console_state.json` 时依次探测 `~/OneDrive/Desktop/选题3-数据集`、`cwd/选题3-数据集`、`cwd.parent/选题3-数据集`、`~/Desktop/选题3-数据集`。

### 5.5 数据集目录 / ZIP 导入

- 目录导入（`inspect_dataset_root`，[`console.py`](../rose_detect/console.py#L145-L208)）：用 `resolve_original_root` 定位 `Original_Rose_leaf_Disease_Dataset`，统计 `Train/` 与 `Test/` 下各子目录的图片数（`IMAGE_EXTS` 为 `.jpg/.jpeg/.png/.bmp/.webp/.tif/.tiff`），通过 `normalize_label` 把 `Black Sport` 与 `Black Spot` 合并为“黑斑病”；返回 `valid/total_images/total_images_all/class_counts/raw_class_dirs/train_dir/test_dir/original_root/error`。实测 `选题3-数据集`：`total_images=2458`，`class_counts={'黑斑病':335,'霜霉病':316,'干叶':712,'健康叶':668,'虫孔':427}`。
- ZIP 导入：
  1. `safe_extract_zip`（[`console.py`](../rose_detect/console.py#L211-L231)）逐条 `(dest_dir / filename).resolve().relative_to(dest_dir)` 防路径穿越，非法条目抛 `ValueError("不安全的 ZIP 条目：...")`；非 ZIP 抛 `ValueError("上传的文件不是有效的 ZIP 压缩包")`。
  2. 解压到 `console_uploads/dataset_<时间戳>_<6位随机>`，若顶层不 valid 则递归查找含 `Train`/`Test`/`Original_Rose_leaf_Disease_Dataset` 的子目录再 `inspect_dataset_root`；找不到则删除解压目录并报错。
  3. 成功后 `set_dataset_root(dest)` 写入 `console_state.json`。

### 5.6 结果项（items）与检测报告

- `GET /api/results` 调用 `collect_results()`（[`console.py`](../rose_detect/console.py#L1241-L1310)），汇总：`dataset`、`dataset_root`、`model`、`validate`、`exp1`、`exp2`、`predict_batch`（含 summary、misclassified、cm_verification、online_offline）、`predict_one`（基线）、`latest_prediction`（优先 `console_outputs/predict_one/pred_one.json`，否则 `artifacts/predict_one/pred_one.json`）、`reports`、`technical_dashboard`、`avx2_opt_in`。
- `GET /api/samples` 返回前 30 张 TEST 样本（[`console.py`](../rose_detect/console.py#L720-L737)）。
- 报告生成（`RoseConsole.generate_report`，[`console.py`](../rose_detect/console.py#L1407-L1435)）：写 `rose_leaf_detection_report_<YYYYMMDD_HHMMSS>.html` 与 `rose_leaf_detection_report_latest.html`，并更新 `latest_report.json`（含 `name/latest_name/path/latest_path/bytes/sha256/generated_at/url/latest_url`）。报告为离线单文件 HTML（图片 base64 内嵌、无外部链接），包含数据治理账目、模型与训练、四种特征方案、Linear vs BallTree、5×5 混淆矩阵、误分样本、单图识别、结论与证据文件清单。

### 5.7 启动器与端口

| 场景 | 启动方式 |
| --- | --- |
| 仓库（Windows） | `rose-console.cmd` 或 `python -m rose_detect console` |
| 仓库（WSL/Linux） | `./rose-console.sh` 或 `python3 -m rose_detect console` |
| Windows dist | `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-console.cmd`（或 `rose-detect.cmd console`） |
| WSL dist | `/home/chy/rose-detect-dist-linux/rose-console.sh`（或 `rose-detect.sh console`） |
| 端口被占用 | 追加 `--port 8766`（或其它空闲端口） |
| 不自动开浏览器 | 追加 `--no-browser` |

### 5.8 真实 GUI 实测（已有证据）

来自 [`docs/DUAL_PLATFORM_USER_MANUAL.md`](DUAL_PLATFORM_USER_MANUAL.md#L124-L137) 与 [`docs/OPTIMIZATION_REPORT.md`](OPTIMIZATION_REPORT.md#L557-L572)，原始日志 [`artifacts/logs/gui_browser_test.log`](../artifacts/logs/gui_browser_test.log)：

- Microsoft Edge `160.0.4443.35`（headless + CDP）真实打开并点击操控台：页面标题“玫瑰花叶病虫害检测 · 可视化操控台”，51 个按钮、8 个页签。
- 导入数据集按钮：显示原始图片总数 2458 张，五类为黑斑病 335、霜霉病 316、干叶 712、健康叶 668、虫孔 427。
- 样本单图识别：`0 · 黑斑病`、`K=1，β=0，叶容量=16`、`PASS (0 diffs)`、Top-1 样本 22、距离 0.010225；上传 `R00006.jpg`：`0 · 黑斑病`、Top-1 样本 29、距离 0.031474。
- 批量测试：任务 `success` exit 0，页面显示 490 张 / 489 正确 / 99.80%，误判 `R02422`，在线/离线一致性 20 张最大特征误差 `3.725290298461914e-8`。
- 系统自检：3 步全部 `success`、exit 0，日志含 `"passed":34`、`"failed":0`。
- 打印 PDF：Edge `Page.printToPDF` 生成 [`artifacts/console_reports/rose_leaf_detection_report_printed.pdf`](../artifacts/console_reports/rose_leaf_detection_report_printed.pdf)，5,777,133 bytes，`%PDF-1.4`，SHA-256 `27221ba503983e4e6adcd78aa18cd1609e6886f8ae7c3c39285bc886ba851752`。
- 真实截图：[`docs/screenshots/console_overview.png`](screenshots/console_overview.png)、`console_dataset_imported.png`、`console_results.png`、`console_predict.png`、`console_batch.png`、`console_report_page.png`。
- 空 artifacts 一键完整训练（`full_pipeline`）：任务 `state=success`、`exit_code=0`，10/10 步 exit 0，总耗时 1371.708 s（约 22.86 分钟），任务快照 [`artifacts/logs/full_pipeline_gui_verify.json`](../artifacts/logs/full_pipeline_gui_verify.json)。

### 5.9 操控台故障排查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 浏览器没有自动弹出 | 终端环境不支持 `webbrowser.open` | 手动打开终端打印的地址（默认 `http://127.0.0.1:8765/`） |
| 端口被占用（Address already in use） | 已有实例或其它程序占用 8765 | `--port 8766` 重启；Windows 可用 `Get-NetTCPConnection -LocalPort 8765` 查占用进程 |
| 页面显示“数据集：未导入” | `console_state.json` 无记录且默认候选目录不存在 | 在“1. 导入数据集”输入目录（如 `C:\Users\13998\OneDrive\Desktop\选题3-数据集`）或上传 ZIP |
| `dataset_root does not exist` / 找不到 `Original_Rose_leaf_Disease_Dataset` | 传入了错误的目录层级或非数据集目录 | 传入包含 `ros/Original_Rose_leaf_Disease_Dataset` 的目录；或直接传 `ros` 目录 |
| 批量测试 `--verify-online-subset` 找不到图片 | manifest 的 `rel_image_key` 基准与导入目录不一致 | 使用当前版本（自动调用 `manifest_dataset_root()`）；或导入 `ros` 这一层目录 |
| WSL `ModuleNotFoundError: No module named 'torch' / 'torchvision'` | WSL 默认 `python3` 是 `/home/chy/pwnenv/bin/python3`（实测 torch 2.15.0+cpu，缺 torchvision、skimage） | 用 WSL dist 自带 `.venv/bin/python`（实测 torch 2.16.0+cu132、torchvision 0.29.2+cu132、CUDA 可用），或按 `requirements.txt` 安装依赖 |
| 中文乱码 | 终端非 UTF-8 | Windows 用 PowerShell 7 / `chcp 65001`；C11 引擎在 Windows 已调用 `SetConsoleOutputCP(CP_UTF8)` |
| 关闭终端后页面打不开 | 操控台是本地常驻进程 | 保持终端运行；重新启动即可 |
| 任务报“已有任务正在运行” | `JobManager` 只允许一个任务 | 等待完成或点击“取消任务”（HTTP 409） |

---

## 6. 构建与发布

### 6.1 源码编译（开发构建）

```powershell
# Windows（PowerShell，MinGW gcc 8.1.0）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
# 输出：build\rose_engine.exe
# 可指定输出：powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Out build\rose_engine.exe
# 带 ASan+UBSan：powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Sanitize -Out build\rose_engine_asan.exe
```

```bash
# Linux / WSL（GCC 15.2.0）
bash scripts/build.sh
# 输出：build/rose_engine
# 可指定输出：bash scripts/build.sh build/rose_engine
```

```bash
# CMake >= 3.16
cmake -S . -B build
cmake --build build
# Debug 带 ASan+UBSan
cmake -S . -B build -DROSE_SANITIZE=ON
cmake --build build
```

- `scripts/build.ps1` 参数：`-Sanitize`（switch）、`-Out`（默认 `build\rose_engine.exe`）；内部用 `Join-Path $root $Out`，会 `New-Item -ItemType Directory -Force` 创建输出目录。
- `scripts/build.sh` 参数：位置参数 1 为输出路径（默认 `$ROOT/build/rose_engine`），添加 `-lm` 链接数学库。

### 6.2 Release 构建（[`scripts/build_release.py`](../scripts/build_release.py)）

**CLI**：

```text
python -B scripts/build_release.py [--repo-root .] [--artifacts artifacts]
                                   [--skip-compile] [--skip-acceptance]
                                   [--skip-predict-one] [--dataset-root <DIR>]
```

- `--repo-root`：源码仓库根目录，默认 `.`（`Path(args.repo_root).resolve()`）。
- `--artifacts`：artifacts 目录，默认 `artifacts`（相对 `--repo-root` 解析）。
- `--skip-compile`：跳过编译，复用已有 `<artifacts>/release/bin/{win/rose_engine.exe|linux/rose_engine}`（不存在则 exit 1）。
- `--skip-acceptance`：跳过 11 项自动验收（若已有 `acceptance_report.json` 仍会读取并写入 manifest）。
- `--skip-predict-one`：跳过单图预测。
- `--dataset-root`：指定包含 `Original_Rose_leaf_Disease_Dataset` 的数据集根目录；省略时依次探测 `%USERPROFILE%\Desktop\选题3-数据集\ros`、`%USERPROFILE%\OneDrive\Desktop\选题3-数据集\ros`、`%USERPROFILE%\OneDrive\Desktop\选题3-数据集`、`%USERPROFILE%\Desktop\选题3-数据集`，以及 `artifacts/work_data/accounting.json` 中记录的 `dataset_root/original_root`。

**行为（按顺序）**：

1. **编译（除非 `--skip-compile`）**：
   - Windows：`<pwsh|powershell> -NoProfile -File <repo>/scripts/build.ps1 -Out artifacts/release/bin/win/rose_engine.exe`；
   - Linux/WSL：`bash <repo>/scripts/build.sh <repo>/artifacts/release/bin/linux/rose_engine`；
   - 输出日志：`artifacts/logs/release_build.log`，并镜像到 `artifacts/release/logs/build_{win|linux}.log`；
   - 只写 `<artifacts>/release/`（`release_dir = artifacts / "release"`），不触碰 `build/`、`dist` 或两套仓库外成品；`--artifacts` 默认 `artifacts`。
2. **引擎检查（始终执行）**：`version`、`test-ds`、`test-ae --e-dist 2.0 --trace`、`test-ae --e-dist 1.5`；raw stdout 写入 `artifacts/release/acceptance/c11_*.json`（Windows）或 `linux_*.json`（Linux），完整命令/exit code/stdout/stderr 写入 `artifacts/logs/release_engine_checks.log`（Windows）或 `artifacts/release/logs/linux_checks.log`（Linux）。校验条件：`test-ds` total ≥ 30 且 failed=0 且 passed=total；`test-ae` K=3→1 霜霉病、K=1→3 健康叶、e-dist=1.5 K=3→1 霜霉病且 `tie_break_level=3`。
3. **11 项自动验收（默认执行）**：设置 `ROSE_ENGINE=<release engine>`，运行 `<sys.executable> -B scripts/acceptance_check.py --dataset-root <dataset_root> --artifacts artifacts --out-dir artifacts/release/acceptance`；日志 `artifacts/logs/release_acceptance.log`；要求 `acceptance_report.json` 中 `passed=true` 且 `failed_count=0`。
4. **单图预测（默认执行）**：取 `artifacts/work_data/split_manifest.csv` 中 `split=TEST` 且 `sample_id` 最小的一行（实测为 `sample_id=6`、`display_id=R00005`、`Original_Rose_leaf_Disease_Dataset/Test/Black Sport/Black_Sport (14).jpg`），设置 `ROSE_ENGINE=<release engine>`，运行 `python -B -m rose_detect predict-one --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --compare-modes --device auto --trace-out ... --out-json ... --figure-out ...`；日志 `artifacts/logs/release_predict_one.log`；要求 `pred_label=0`、`pred_zh=黑斑病`、`compare_modes.equivalent=true` 且 `differences=0`、图片与 trace 文件存在。
5. **写清单 `artifacts/release/RELEASE_MANIFEST.json`**（UTF-8、LF、无 BOM），schema `rose_detect.release_manifest.v1`，字段：
   - `schema`、`generator`（`scripts/build_release.py`）、`built_at`（ISO8601 带时区）、`repo_root`、`platform`（`win`/`linux`）、`dataset_root`；
   - `engines`：`win` / `linux` 各自 `path`、`absolute_path`、`bytes`、`sha256`、`version`、`protocol`、`test_ds_summary`、`test_ae`（`e_dist`、`k3`、`k1`、`variant_e_dist_1.5.k3`）、`test_ae_edist1_5`、`evidence`（原始 JSON 路径）；
   - `release_acceptance`：`passed`、`passed_count`、`total`、`failed_count`、`timestamp`、`report_path`、`executed_this_run`；
   - `predict_one`：`pred_label`、`pred_zh`、`compare_modes_equivalence`、`compare_modes_equivalent`、`compare_modes_differences`、`top1_sample_id`、`top1_dist`、`out_json`、`trace_json`、`figure`、`image`、`executed_this_run`；
   - `commands`：每条实际命令的 `step`、`platform`、`command`、`argv`、`exit_code`、`log`、`stdout_file`、`stdout_bytes`、`stderr_bytes`、`timestamp_start`、`timestamp_end`；
   - `failures`：本次运行失败项列表（全通过为 `[]`）。
6. **stdout JSON 摘要 + 退出码**：全部检查通过返回 0，否则返回 1（仍写日志与清单）。

**本次 Release 包位置与验证结果**（完整证据见 [`artifacts/release/README.md`](../artifacts/release/README.md) 与 [`RELEASE_MANIFEST.json`](../artifacts/release/RELEASE_MANIFEST.json)）：

- 目录：`artifacts/release/`
- Windows 引擎：`artifacts/release/bin/win/rose_engine.exe`，251,258 bytes，SHA-256 `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d`，version `1.0.0`，`test-ds` 34/34。
- Linux 引擎：`artifacts/release/bin/linux/rose_engine`，169,024 bytes，SHA-256 `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1`，version `1.0.0`，`test-ds` 34/34。
- 自动验收（Windows Release 引擎）：`11/11 PASS`，`failed_count=0`，`timestamp=2026-12-30 10:16:56`，报告 `artifacts/release/acceptance/acceptance_report.json`。
- 单图预测（Windows Release 引擎）：`0 黑斑病`，Top-1 `sample_id=22`，`dist=0.010224860657728131`，`--compare-modes` = `PASS (0 diffs)`；输出 `artifacts/release/predict_one/{pred_one.json,trace_one.json,fig3_single_prediction.png}`。
- 一键脚本实测：`python -B scripts/build_release.py` exit 0，`failures: []`；`python -B scripts/build_release.py --skip-compile --skip-acceptance` exit 0。

### 6.3 dist 构建（仓库外成品系统）

`scripts/build_dist.py`（[`scripts/build_dist.py`](../scripts/build_dist.py)）把一个隔离成品写到 `--dist-dir`，包含：

- `engine/rose_engine.exe`（Windows）或 `engine/rose_engine`（Linux）：用同一套严格 flags 重新编译（`--skip-compile` 可复用已有引擎并保持 SHA-256 不变）；
- `app/rose_detect/` + `app/rose_detect-1.0.0.dist-info/METADATA`（19 个文件：18 个 `.py` + METADATA，含 `preflight.py`）；
- `bootstrap.py`：`sys.path.insert(0, app)`，从 `dist_manifest.json` 读并删除 `source_repo` 路径，强制 `ROSE_ENGINE` 指向 dist 引擎，设置 `TORCH_HOME`/`MPLCONFIGDIR` 到 dist `cache/`，导入 `rose_detect`/`rose_detect.cli` 前后两次断言所有 `rose_detect*` 模块 `__file__` 位于 dist 内；
- `rose-detect.cmd/.sh`、`rose-console.cmd/.sh`：以 `python -I bootstrap.py` 启动；
- `.venv/Lib/site-packages/sitecustomize.py`（或 `.venv/lib/pythonX.Y/site-packages/sitecustomize.py`）：兜底把 dist `app` 置顶并移除宿主 editable finder；
- `dist_manifest.json`、`README_DIST.md`、`cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth`（如提供 `--pretrained-cache`）。

`build_dist.py` CLI（[`scripts/build_dist.py`](../scripts/build_dist.py#L376-L384)）：

```text
python scripts/build_dist.py --dist-dir <DIST_DIR>
                              [--repo-root <REPO_ROOT>]
                              [--runtime-python <DIST_PYTHON>]
                              [--pretrained-cache <CONVNEXT_TINY_PTH>]
                              [--extra-cflags ""]
                              [--skip-selfcheck]
                              [--skip-compile]
```

Windows 成品实际命令（[`DIST_DELIVERY.md`](DIST_DELIVERY.md#L44-L50)）：

```powershell
python scripts\build_dist.py --dist-dir "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win" `
  --runtime-python "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\.venv\Scripts\python.exe" `
  --pretrained-cache "C:\Users\13998\.cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth"
```

WSL 成品实际命令（[`DIST_DELIVERY.md`](DIST_DELIVERY.md#L68-L72)）：

```bash
python3 scripts/build_dist.py --dist-dir "/home/chy/rose-detect-dist-linux" \
  --runtime-python "/home/chy/rose-detect-dist-linux/.venv/bin/python" \
  --pretrained-cache "/mnt/c/Users/13998/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth"
```

仓库外全流程训练/测试：`scripts/run_dist_pipeline.py --dist-dir <DIST_DIR> --dataset-root <DATASET_ROOT> [--device cuda] [--train-mode full] [--epochs-warmup 5] [--epochs-finetune 25] [--batch-size 32] [--seed 42]`。已有两套 dist 的 `run/pipeline_summary.json` 显示 9/9 步 exit 0、TEST 489/490、两套各自 11/11 PASS（详见 [`docs/DIST_DELIVERY.md`](DIST_DELIVERY.md) 与 [`artifacts/dist/dist_status.json`](../artifacts/dist/dist_status.json)）。

当前两套 dist 的关键实测（来自已有文件，本轮未重跑）：

| 成品 | 引擎 SHA-256 | TEST | 验收 |
| --- | --- | --- | --- |
| Windows `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win` | `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d`（251,258 bytes） | 489/490 = 0.9979591836734694 | 11/11 PASS（2026-12-29 05:59:34；2026-12-30 换装修复引擎后自检/单图识别复测通过） |
| WSL Linux `/home/chy/rose-detect-dist-linux` | `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1`（169,024 bytes） | 489/490 = 0.9979591836734694 | 11/11 PASS（2026-12-29 06:22:37；2026-12-30 换装修复引擎） |

> 注意：`scripts/build_release.py` **不会**调用 `build_dist.py`，也不会写 dist；它只写 `artifacts/release/**` 与 `artifacts/logs/release_*.log`。两套 dist 保持既有二进制与 SHA-256 不变。

---

## 7. 测试与验收

### 7.1 96 项 Python 测试（9 个文件）

运行方式（在仓库根目录，逐文件直接运行，unittest）：

```powershell
python -B tests\test_data_governance.py
python -B tests\test_traditional.py
python -B tests\test_encoder.py
python -B tests\test_plots.py
python -B tests\test_cli_smoke.py
python -B tests\test_report.py
python -B tests\test_artifacts_integrity.py
python -B tests\test_console.py
python -B tests\test_preflight.py
```

| 文件 | 项数 | 覆盖内容 |
| --- | ---: | --- |
| `tests/test_data_governance.py` | 12 | 多源隔离、P1–P5 优先级与细节、pHash 同源原子性、7:1:2、5× 增强、账目守恒、字节级可复现、BOM/CRLF 读取 |
| `tests/test_traditional.py` | 16 | 64 维特征分组契约、取值范围、常量图/翻转/旋转 sanity、输入不可变、确定性（改名不影响）、特征库端到端 |
| `tests/test_encoder.py` | 7 | 编码器结构/形状/单位范数/无头、零向量安全、ArcFace/SupCon 数值与梯度、在线增强、合成 `neck-only` 与 `full` 训练导出、三轨提取与审计 |
| `tests/test_plots.py` | 15 | 300 DPI、中文、无外部字体依赖、各绘图函数对真实/合成 JSON 的容错、图像非空 |
| `tests/test_cli_smoke.py` | 9 | 统一 CLI 的 9 个业务子命令端到端冒烟（临时目录，不写仓库） |
| `tests/test_report.py` | 8 | 合成仪表盘结构、原始数值保留、缺失容错、无外部链接/硬编码路径、真实 artifacts 仪表盘结构 |
| `tests/test_artifacts_integrity.py` | 7 | 只读检查 artifacts/** 的 JSON 数量、仪表盘哈希与 build_report.log 一致、bench/等价门禁、叶容量、TTA、channels_last、evidence_index、dist_status |
| `tests/test_console.py` | 12 | 静态 UI 无外链、目录/真实数据集统计与 Black Sport 归并、ZIP 安全解压、13 任务目录与 deferred 步骤、报告生成、CLI `console --help`、真实 HTTP 端到端/路径穿越/非法路径、单图预测与非法图片拒绝、合成数据集 HTTP 导入、任务取消无死锁 |
| `tests/test_preflight.py` | 10 | 预检报告结构、必需项缺失阻塞、build 档要求 gcc/cmake/make、引擎缺失时给出构建命令、缓存复用、`enforce_preflight` 仅在阻塞时返回报告、CLI `preflight --json`/文本输出、被阻止时退出码 3 |
| **合计** | **96** | 12 + 16 + 7 + 15 + 9 + 8 + 7 + 12 + 10 |

**本轮实测情况（如实记录）**：

- 完整日志 [`artifacts/logs/python_tests.log`](../artifacts/logs/python_tests.log) 记录 9 个文件 **96/96 全部通过**（`Ran 12/16/15/9/8/7/12/10 tests ... OK`、`TOTAL: 7 passed, 0 failed`、`EXIT_CODE=0` ×9）。
- Release 轮复跑日志 [`artifacts/logs/release_python_tests.log`](../artifacts/logs/release_python_tests.log) 记录 `TOTAL_FILES=9 TOTAL_ELAPSED_SEC=105 ALL_EXIT_ZERO=True`，9 个文件共 **96/96 全部通过**、全部 exit 0。
- 修复记录：`artifacts/analysis/` 中新增的 4 张辅助分析 PNG（`param_change/k1_beta0_linear/fig.png`、`k3_beta05_balltree/fig.png`、`k3_beta0_balltree/fig.png`、`r02422_fig.png`）曾被 `rose_detect/report.py` 的额外图片发现逻辑识别为第 11 个章节 `extra-images`，导致固定 10 章节的 `tests/test_report.py` 断言失败；已在 `rose_detect/report.py` 中把 `analysis` 加入与 `console_outputs`/`console_uploads`/`console_reports` 相同的辅助目录跳过列表（辅助分析图记录在 `docs/COURSE_EVIDENCE_APPENDIX.md`，不嵌入静态仪表盘），随后 `test_report.py` 8/8 通过、`test_artifacts_integrity.py` 7/7 通过，静态仪表盘保持 10 章节、33 图、零外链。
- 本次 Release 产物自身由 `acceptance_check.py` 验证（11/11 PASS，含源码合规、去头审计、路径泄露、C11 测试、实验二等价、混淆矩阵/图、在线离线一致性、300DPI 图等）。

### 7.2 11 项自动验收（Release 引擎，11/11 PASS）

命令：见 §0；报告 [`artifacts/release/acceptance/acceptance_report.json`](../artifacts/release/acceptance/acceptance_report.json)；日志 [`artifacts/logs/release_acceptance.log`](../artifacts/logs/release_acceptance.log)。结果：

| # | 验收项 (`name`) | 结果 | 实测摘要（来自 `release_acceptance.log`） |
| ---: | --- | :---: | --- |
| 1 | `data_accounting_conservation_typo_and_train_only_aug` | PASS | received=2458 excluded=5 train_orig=1717 val=246 test=490 train_aug=6868；black_sport_rows=247 all_label0=True；val/test_aug=0；homology_atomic=True；excluded_reasons P5=5 |
| 2 | `feature_banks_binary_audit_and_manifest_alignment` | PASS | 3 tracks match manifest exactly (n=9321)：traditional track_id=1 dim=64 audit=True；deep_frozen track_id=2 dim=768；deep_trained track_id=3 dim=256 |
| 3 | `encoder_head_strip_and_source_compliance` | PASS | checkpoint keys=186 violations=[] shape_violations=[] params=28346208；banned_imports=[] hardcoded_paths=0 |
| 4 | `val_grid_selection` | PASS | best K*=1, beta*=0.0, grid_size=14, val_acc=0.9959349593495935, val_macro_recall=0.9941176470588236 |
| 5 | `path_leakage_rename_attack` | PASS | sample 6 复制为 `Insect_Hole_FAKE_Black_Spot.jpg`、`Healthy_Leaf_100pct.jpg`：max_feature_diff=0.000e+00, same_pred=True, same_topk=True, same_scores=True, pred=0 黑斑病 |
| 6 | `c11_test_ds_and_test_ae` | PASS | test-ds total=34 failed=0；test-ae K=3 → 1 霜霉病，K=1 → 3，e-dist=1.5 K=3 → 1 level=3 |
| 7 | `exp2_equivalence_and_native_bench` | PASS | verify-equiv samples=490 diffs=0 max_dist_diff=0 lookup_mismatch=0；bench linear_median=425.139ms balltree_median=47.277ms linear_avg_dist=8585.0 balltree_avg_dist=703.4 scaling_ns=[500,1500,4000,8585] |
| 8 | `confusion_matrix_and_confusion_graph_closure` | PASS | test_total=490 correct=489 accuracy=0.997959 graph_edges=1 graph_misclassified=1 edge_weight_sum=1 conservation=True |
| 9 | `online_offline_consistency_min20` | PASS | samples=20 max_feature_diff=3.725e-08 all_topk_match=True all_pred_match=True |
| 10 | `exp1_feature_comparison_and_train_gain` | PASS | traditional 450/490 acc=0.918367 macro=0.910259；deep_frozen 481/490 acc=0.981633；deep_trained 489/490 acc=0.997959 macro=0.997619；deep_trained_orig_only 489/490 |
| 11 | `figures_300dpi_non_empty` | PASS | checked 12 PNGs, all 300 dpi and non-empty=True |

报告末尾输出：`{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}`，exit code 0。

仓库级历史验收报告：[`artifacts/acceptance/acceptance_report.json`](../artifacts/acceptance/acceptance_report.json)（2026-12-29 13:33:54，11/11 PASS）。

### 7.3 Critic 报告路径与裁决

| 报告 | 路径 | 裁决 |
| --- | --- | --- |
| 初版 Critic 终审（Gate C1/C2） | [`docs/CRITIC_REPORT.md`](CRITIC_REPORT.md) | APPROVE（11/11 PASS） |
| 优化轮 Critic 终审 | [`docs/CRITIC_REPORT_OPTIMIZATION.md`](CRITIC_REPORT_OPTIMIZATION.md) | APPROVE |
| 最终交付 Critic 终审 | [`docs/CRITIC_REPORT_FINAL.md`](CRITIC_REPORT_FINAL.md) | APPROVE |
| 操控台 Critic 终审 | [`docs/CRITIC_REPORT_CONSOLE.md`](CRITIC_REPORT_CONSOLE.md) | APPROVE（历史快照） |
| 发布前 Critic 终审 | [`docs/CRITIC_REPORT_RELEASE.md`](CRITIC_REPORT_RELEASE.md) | APPROVE（第三轮，T-01～T-04 已关闭） |

### 7.4 源码合规审计（本轮真实执行）

```powershell
python -B -c "from rose_detect.evidence import audit_source_compliance; r=audit_source_compliance(r'C:\Users\13998\OneDrive\Desktop\123'); print(r['passed'], r['banned_import_hits'], r['hardcoded_path_hits'])"
```

实测输出：`True [] []`，exit code 0。最新审计报告：[`artifacts/acceptance/source_compliance_audit.json`](../artifacts/acceptance/source_compliance_audit.json)（`python_files_scanned` 38 个，包含 `rose_detect/preflight.py`、`scripts/build_release.py`、`scripts/build_course_report_docx.py`、`scripts/course_acceptance_check.py`；`banned_import_hits=[]`、`hardcoded_path_hits=[]`、`passed=true`）。

- 禁用库：`sklearn`、`scikit-learn`、`faiss`、`annoy`、`hnswlib`。
- 硬编码路径正则：`[A-Za-z]:\Users\`、`[A-Za-z]:/Users/`、`/home/<name>/`、`/mnt/<letter>/`（扫描所有 `.py` 与 `c/**/*.c|h`，排除 `__pycache__/.venv/build/artifacts/.git`）。

---

## 8. 课程任务书对应

任务书 [`docs/course_requirements/01_taskbook_extracted.txt`](course_requirements/01_taskbook_extracted.txt)、要求2 [`02_requirements2_extracted.txt`](course_requirements/02_requirements2_extracted.txt)、报告模板 [`03_report_template_extracted.txt`](course_requirements/03_report_template_extracted.txt) 的逐项对应（详细追溯见 [`docs/COURSE_REQUIREMENTS.md`](COURSE_REQUIREMENTS.md)）：

### 8.1 五分类与样本结构

- **五类标准编号**（[`constants.py`](../rose_detect/constants.py#L13-L19)）：0 Black Spot 黑斑病（参考原图 335）、1 Downy Mildew 霜霉病（316）、2 Dry Leaf 干叶（712）、3 Healthy Leaf 健康叶（668）、4 Insect Hole 虫孔（427），原图合计 2,458；增强后参考合计 12,991（任务书参考值，不与原图相加）。
- **本系统实际数据**（[`accounting.json`](../artifacts/work_data/accounting.json)）：实收 2,458、排除 5（P5 同源跨类）、`TRAIN_ORIG=1717`、`VAL=246`、`TEST=490`、`TRAIN_AUG=6868`（仅训练集 5× 增强），manifest 9,321 行。`Black Sport` 目录名已归并到 0 黑斑病。
- **样本记录**：`SampleRecord`（C11）与 manifest 列（Python）包含唯一编号 `sample_id`/`display_id`、图像路径 `rel_image_key`（仅 Python 数据层使用，预测时解码后剥离）、所属集合 `split`、真实类别 `label_id/label_en/label_zh`、特征向量（三轨特征库按 `sample_id` 对齐）；顺序表 `SampleSeqList` 保存逻辑记录并用 `class_counts_orig[5]`/`class_counts_aug[5]` 数组统计。
- **划分与增强**：7:1:2、seed 42、同源簇不可拆分（pHash64 Hamming ≤4 + 32×32 RGB MAE ≤12.0）、仅训练集 5× 增强（水平翻转/垂直翻转/±15° reflect 旋转+亮度+10%/对比度+10%）、VAL/TEST 增强数 = 0。

### 8.2 两种非线性结构与数据结构综合应用

任务书要求至少两种不同的非线性/索引结构；本系统实现并用于核心分类链路的两种主结构：

1. **`MetricBallTree`（度量球树）**：见 §2.2.4；用于高维 256 维深度特征的精确近邻检索，双边环形下界 + 叶内 O(1) 反三角剪枝。
2. **`TopKMaxHeap`（定容大根堆）**：见 §2.2.3；维护 Top-K 近邻，等距时保留较小 `sample_id`，`heap_offer` + `heap_extract_sorted`；为标准堆与全排序提供同一比较器。

额外实现并用于系统/实验：**`SampleHashIndex`**（拉链法哈希表，`sample_id→row_idx`、特征库 9321 行、`dump-vec` 与 `trace-one` 的哈希定位）、**`ConfusionGraph`**（邻接表有向带权图，误分拓扑分析、BFS/DFS、边权守恒、互混对）。

### 8.3 实验一 / 实验二

- **实验一（特征对比 + 训练增益消融）**：固定同一划分、同一 C11 标准化与分类器 `(K*=1, beta*=0.0)`，只改变输入特征：
  - 传统 64 维：450/490 = 91.8367%（macro 0.910259）
  - 深度冻结 768 维：481/490 = 98.1633%（macro 0.978536）
  - 深度微调 256 维：489/490 = 99.7959%（macro 0.997619）
  - 仅原图库微调 256 维：489/490 = 99.7959%
  - 证据：[`artifacts/exp1/exp1_summary.json`](../artifacts/exp1/exp1_summary.json)、`artifacts/exp1/figures/`、混淆矩阵与翻转表。
- **实验二（两种等价结构对比）**：
  - 先等价门禁：`rose_engine verify-equiv --modes linear,balltree,fullsort --split test`，490 样本 0 差异、`max_distance_diff=0`、`lookup_mismatch=0`；
  - 再纯 C11 3 次重复计时取中位数：Linear+Heap `425.139 ms` vs BallTree+Heap `47.277 ms`（加速 8.99×）；
  - 预处理/建索引单列：`preprocess_ms=0.1143999993801117`、`index_build_ms=97.4552999958396`；
  - 关键操作次数：Linear 平均距离计算 `8585`、BallTree `703.3612`、剪枝率 `0.2323`；额外空间：`balltree_total_extra_bytes=21,348,432`、`index_total_extra_bytes=30,747,416`、`hash_extra_bytes=411,280`、`seq_extra_bytes=196,664`；
  - 多规模趋势：`n_train=[500,1500,4000,8585]`；
  - 证据：[`artifacts/exp2/bench.json`](../artifacts/exp2/bench.json)、[`verify_equiv.json`](../artifacts/exp2/verify_equiv.json)、[`artifacts/exp2/figures/fig2_exp2_bench.png`](../artifacts/exp2/figures/fig2_exp2_bench.png)。

### 8.4 报告模板章节对应

| 模板章节 | 对应实现 / 产物 |
| --- | --- |
| 封面、所选方案三 | [`docs/COURSE_DESIGN_REPORT.md`](COURSE_DESIGN_REPORT.md)（若已生成） |
| 1 设计目标与总体方案（图 1） | `artifacts/evidence/fig1_system_flow.png`；`rose_detect/preprocessing.py`、`rose_detect/engine.py` |
| 2 数据准备与特征表示（2.1 五类清点、2.2 样本记录/特征） | `artifacts/work_data/accounting.json`、`split_manifest.csv`、`excluded_audit.csv`；`rose_detect/data_governance.py`；`traditional.py`；`encoder.py`；特征库二进制格式 §2.3 |
| 3 数据结构选型与实现（3.1/3.2/3.3/3.4 图 S1/S2） | 结构一 `MetricBallTree`（§2.2.4，图 [`figS1_balltree_state.png`](../artifacts/evidence/figS1_balltree_state.png)）；结构二 `TopKMaxHeap`（§2.2.3，图 [`figS2_heap_state.png`](../artifacts/evidence/figS2_heap_state.png)）；测试记录 `test-ds` 34 项（§2.7） |
| 4 方案三专页（4.1 视觉模型与特征库、4.2 自主分类与验证选参、4.3 实验一、4.4 流程图 A1/表 A2/图 A3） | `encoder.py`、`features_io.py`；`validate_summary.json`；`exp1_summary.json`；[`trace_one.json`](../artifacts/evidence/trace_one.json)（192/202 步编号追踪）；图 [`figA1_ae_flow.png`](../artifacts/evidence/figA1_ae_flow.png) |
| 5 对照实验与复杂度分析（5.1 正确性、5.2 3 次计时、5.3 理论对照、图 2） | `artifacts/exp2/verify_equiv.json`、`bench.json`；图 [`fig2_exp2_bench.png`](../artifacts/evidence/fig2_exp2_bench.png)；算法复杂度见 §2.2.3/§2.2.4 |
| 6 分类结果与系统演示（6.1 单图与参数变更、6.2 5×5 混淆矩阵、6.3 误分案例、图 3） | [`artifacts/release/predict_one/pred_one.json`](../artifacts/release/predict_one/pred_one.json)、[`fig3_single_prediction.png`](../artifacts/release/predict_one/fig3_single_prediction.png)、`artifacts/predict_batch/predict_batch.json`、`confusion_graph.json`、`misclassified_test.csv`；误分 R02422 分析见 `artifacts/analysis/r02422_analysis.json` |
| 7 总结、分工与运行复现（7.1–7.5，表 P1、图 P2） | 本文件 §9 常见问题、§6 构建与发布、§7 测试与验收；复现命令见 §0/§4/§6；个人过程记录见课程报告（若已生成） |

### 8.5 提交材料对照

| 任务书要求 | 本仓库对应产物 |
| --- | --- |
| 源码 | `c/`、`rose_detect/`、`scripts/`、`tests/`、`CMakeLists.txt`、`pyproject.toml`、`requirements.txt` |
| 运行说明 | [`README.md`](../README.md)、[`docs/DUAL_PLATFORM_USER_MANUAL.md`](DUAL_PLATFORM_USER_MANUAL.md)、本文件、[`artifacts/release/README.md`](../artifacts/release/README.md) |
| 样本划分 | [`artifacts/work_data/split_manifest.csv`](../artifacts/work_data/split_manifest.csv)（9321 行）、[`excluded_audit.csv`](../artifacts/work_data/excluded_audit.csv)、[`accounting.json`](../artifacts/work_data/accounting.json) |
| 特征文件或提取程序 | `artifacts/features/{traditional,deep_frozen,deep_trained}/features_*.bin`；提取程序 `rose_detect/traditional.py`、`rose_detect/encoder.py`、`rose_detect/cli.py` (`extract-features`) |
| 模型或训练参数 | [`artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt`](../artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt)、[`metric_encoder_metadata.json`](../artifacts/train_encoder/models/metric_encoder_metadata.json)、[`train_log.json`](../artifacts/train_encoder/models/train_log.json) |
| 预测表 | [`artifacts/predict_batch/pred_test.csv`](../artifacts/predict_batch/pred_test.csv)、[`confusion_matrix_test.csv`](../artifacts/predict_batch/confusion_matrix_test.csv)、[`misclassified_test.csv`](../artifacts/predict_batch/misclassified_test.csv)；Release 单图 [`artifacts/release/predict_one/pred_one.json`](../artifacts/release/predict_one/pred_one.json) |
| 报告 | `docs/COURSE_DESIGN_REPORT.md` / `docs/COURSE_DESIGN_REPORT.docx`（由课程报告任务生成；若不存在见 `docs/COURSE_REQUIREMENTS.md`） |

---

## 9. 常见问题（FAQ）

### 9.1 端口占用

```powershell
python -B -m rose_detect console --port 8766 --no-browser
```

或使用 `rose-console.cmd --port 8766`。默认监听 `127.0.0.1:8765`；`ConsoleHTTPServer` 已设置 `allow_reuse_address = True`，但同一端口仍不能同时被两个进程监听。

### 9.2 数据集路径 / `rel_image_key` 基准不一致

- 所有命令应使用同一 `--dataset-root`；本系统 manifest 的 `rel_image_key` 形如 `Original_Rose_leaf_Disease_Dataset/Test/...`，因此 `--dataset-root` 应指向包含 `Original_Rose_leaf_Disease_Dataset` 的目录（实测为 `C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros`）。
- `C:\Users\13998\Desktop\选题3-数据集\ros` 是同一位置的目录链接，`Path.resolve()` 解析为 OneDrive 路径；两者文件数（17,894）与样例图 SHA-256 相同。
- 操控台内部用 `manifest_dataset_root()` 自动探测正确基准目录；若在 CLI 中遇到 `dataset_root does not exist` 或 `cannot locate Original_Rose_leaf_Disease_Dataset`，检查路径层级并改传包含该子目录的路径。

### 9.3 WSL 下 Python 依赖

- 实测 WSL 默认 `python3` 为 `/home/chy/pwnenv/bin/python3`（Python 3.13.7），其中 `torch=2.15.0+cpu`、`numpy=2.5.4`、`PIL=12.3.0`、`matplotlib=3.11.2`、`scipy=1.18.1`、`pandas=3.1.0`，但 **`torchvision` 与 `skimage` 缺失**，`torch.cuda.is_available()==False`。
- 运行完整 Python 编排请使用 WSL 成品系统的 `.venv`：`/home/chy/rose-detect-dist-linux/.venv/bin/python`（实测 `torch 2.16.0+cu132`、`torchvision 0.29.2+cu132`、`torch.cuda.is_available()==True`），或按 `requirements.txt` 在目标环境安装依赖。
- 仅运行原生引擎（`version`/`test-ds`/`test-ae`）不需要任何 Python 依赖；Linux 引擎动态依赖仅标准 C 库与 `libm`。

### 9.4 离线权重缓存（ConvNeXt-Tiny）

- 系统在 `rose_detect/encoder.py` 中**绝不联网下载**预训练权重；`_load_pretrained_convnext()` 按以下顺序查找 `convnext_tiny-983f1562.pth`：
  1. `torch.hub.get_dir() / "checkpoints" / <filename>`；
  2. 若设置 `TORCH_HOME`：`$TORCH_HOME/hub/checkpoints/<filename>`；
  3. `~/.cache/torch/hub/checkpoints/<filename>`。
- 若都找不到，抛出 `FileNotFoundError` 并列出所有检查过的路径。
- 本机实测文件大小 `114,419,221` bytes；两套 dist 的 `cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth` 均已放置（SHA-256 `983f1562536e84ff750a1576fb08e54de751dbf2e17c0d8a4a13704341fdcd3d`，见 [`docs/DIST_DELIVERY.md`](DIST_DELIVERY.md)）。
- 在离线环境使用源码仓库时，可把该文件复制到 `%USERPROFILE%\.cache\torch\hub\checkpoints\` 或设置 `TORCH_HOME` 指向包含 `hub/checkpoints/` 的目录。

### 9.5 Git LFS 权重

- `.gitattributes`：`artifacts/train_encoder/models/*.pt filter=lfs diff=lfs merge=lfs -text`
- 编码器权重 `artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt` 为 113,449,035 bytes（Git LFS 对象）；克隆后若文件只是指针文本，请执行 `git lfs install` 与 `git lfs pull`。
- 远端仓库 `https://github.com/chy747/rose-leaf-disease-detection` 的 `main` 分支已上传（含 LFS 对象；见 [`CRITIC_REPORT_RELEASE.md`](CRITIC_REPORT_RELEASE.md) §0.3）。

### 9.6 找不到 `rose_engine` 可执行文件

按 `resolve_engine` 顺序排查：`--engine <path>` → `$env:ROSE_ENGINE` → `build/rose_engine.exe` → `PATH`。最小验证：

```powershell
$env:ROSE_ENGINE = "C:\Users\13998\OneDrive\Desktop\123\artifacts\release\bin\win\rose_engine.exe"
python -B -c "from rose_detect.engine import resolve_engine; print(resolve_engine(None))"
```

### 9.7 中文乱码 / 输出编码

- `rose_detect/cli.py::_configure_stdio()` 把 stdout/stderr 重配为 UTF-8；Windows C11 引擎在 `main()` 开头调用 `SetConsoleOutputCP(CP_UTF8)`，并设置 stdout/stdin 为二进制模式以保持 LF。PowerShell 7 或 `chcp 65001` 可避免终端显示问题。

### 9.8 Release 引擎哈希为何与 dist 不同

Windows PE 每次重新编译会写入新的时间戳，导致 `rose_engine.exe` 的 SHA-256 变化；`RELEASE_MANIFEST.json` 记录的是本次构建的实测值。Linux 引擎本次 Release 与 WSL dist 的 SHA-256 相同（`64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1`）。本次 Windows/Linux 引擎都包含 `rose_tmpfile()` 修复（见 [`ISSUE_WIN_TMPFILE_FIX.md`](ISSUE_WIN_TMPFILE_FIX.md)）。

### 9.9 自动验收为什么需要数据集

`scripts/acceptance_check.py` 第 5 项“路径泄露改名对抗”需要读取 `split_manifest.csv` 首张 TEST 原图；请确保 `--dataset-root` 下有 `Original_Rose_leaf_Disease_Dataset/...` 原始图片。若只验证引擎本身，可用 `--skip-acceptance` 跳过。

---

## 10. 限制、未验证项与交接说明

1. **本轮重跑范围**：本轮完整执行了 Windows Release 编译、Windows/Linux Release 引擎原生检查、Windows Release 引擎 11 项验收与单图预测、`scripts/build_release.py` 默认与 `--skip-compile --skip-acceptance` 两种模式、源码合规审计；并按用户要求在提交 PR 前补测了 Windows 原生 CMake 4.5.2（临时 wheel，configure/build/version/test-ds 全部 exit 0）、WSL CMake 4.2.3（README 原始代码块 exit 0）、全新临时 artifacts 上的完整 5× 训练 + 10 步一键全流程（`full_pipeline` success、exit 0、1651.984 s）、真实浏览器 GUI 点击 + Edge 打印 PDF（8 页、5,782,207 bytes）、GitHub 仓库页面 Edge 渲染截图，详见 [`docs/RESTRICTED_ITEMS_VERIFICATION.md`](RESTRICTED_ITEMS_VERIFICATION.md)。仍未重跑 `scripts/build_dist.py`、`scripts/run_dist_pipeline.py`；两套仓库外 dist 的既有证据见 [`DIST_DELIVERY.md`](DIST_DELIVERY.md)、[`OPTIMIZATION_REPORT.md`](OPTIMIZATION_REPORT.md)、[`DUAL_PLATFORM_USER_MANUAL.md`](DUAL_PLATFORM_USER_MANUAL.md)。
2. **WSL 完整 Python 验收已重跑**：WSL 默认 `python3` 缺少 `torchvision`/`skimage`，因此使用 WSL dist 自带 `.venv`（Python 3.13.7）在 WSL 中执行 `scripts/acceptance_check.py`（`ROSE_ENGINE=artifacts/release/bin/linux/rose_engine`）：11/11 PASS、exit 0；日志 [`artifacts/logs/restricted_wsl_acceptance.log`](../artifacts/logs/restricted_wsl_acceptance.log)，报告 [`artifacts/restricted_checks/wsl_acceptance/acceptance_report.json`](../artifacts/restricted_checks/wsl_acceptance/acceptance_report.json)。Linux Release 引擎本身的 `version`/`test-ds`/`test-ae` 也已真实运行并通过。
3. **`tests/test_report.py` 已恢复全部通过**：并发产生的 `artifacts/analysis/*.png` 曾触发 `extra-images` 章节，而测试固定期望 10 个章节；已在 `rose_detect/report.py` 中把 `analysis` 加入辅助目录跳过列表（与 `console_outputs`/`console_uploads`/`console_reports` 相同），随后 `tests/test_report.py` 8/8 通过、`tests/test_artifacts_integrity.py` 7/7 通过，完整 8 文件 86/86 通过（见 §7.1 与 `artifacts/logs/release_python_tests.log`，`ALL_EXIT_ZERO=True`）。
4. **Release 与 dist 的隔离**：`scripts/build_release.py` 只写 `artifacts/release/**` 与 `artifacts/logs/release_*.log`，不会覆盖 `artifacts/logs/` 下其它日志、`build/`、`dist` 或两套仓库外成品；其输出路径由 `artifacts` 参数推导，未硬编码任何机器绝对路径（源码合规审计通过）。
5. **时间与哈希**：Windows 重新编译后 `rose_engine.exe` SHA-256 可能变化；文档/清单中的哈希以 `artifacts/release/RELEASE_MANIFEST.json` 和 `artifacts/logs/release_build.log` 为准。
6. **DOCX 渲染核验范围**：`docs/COURSE_DESIGN_REPORT.docx` 由 `scripts/build_course_report_docx.py` 使用 python-docx 生成，并通过 python-docx 重新打开核对段落、表格、内嵌图片与关键数字（196 段、38 个表格、9 张内嵌图片）。另用 LibreOffice 26.2.7.3 headless 转为 PDF（exit 0、39 页）并用 pdftoppm 抽查封面与表格页渲染（`docs/screenshots/course_report_page_*.png`）；本机未安装 Microsoft Word，未在 Microsoft Word 中核对分页。

---

## 11. 快速命令索引

```powershell
# 1) 一键构建 + 验证 Release（Windows）
python -B scripts\build_release.py

# 2) 复用已构建 Release 二进制（不重编译）
python -B scripts\build_release.py --skip-compile

# 3) 直接用 Release 引擎
$env:ROSE_ENGINE = "C:\Users\13998\OneDrive\Desktop\123\artifacts\release\bin\win\rose_engine.exe"
& $env:ROSE_ENGINE version
& $env:ROSE_ENGINE test-ds
& $env:ROSE_ENGINE test-ae --e-dist 2.0 --trace
& $env:ROSE_ENGINE test-ae --e-dist 1.5

# 4) 用 Release 引擎跑自动验收
python -B scripts\acceptance_check.py --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros" `
  --artifacts artifacts --out-dir artifacts\release\acceptance

# 5) 启动可视化操控台
rose-console.cmd
# 或：python -B -m rose_detect console --host 127.0.0.1 --port 8765 --no-browser

# 6) 源码合规审计
python -B -c "from rose_detect.evidence import audit_source_compliance; r=audit_source_compliance(r'C:\Users\13998\OneDrive\Desktop\123'); print(r['passed'], r['banned_import_hits'], r['hardcoded_path_hits'])"
```

```bash
# WSL / Linux 侧
export ROSE_ENGINE="/mnt/c/Users/13998/OneDrive/Desktop/123/artifacts/release/bin/linux/rose_engine"
"$ROSE_ENGINE" version
"$ROSE_ENGINE" test-ds
"$ROSE_ENGINE" test-ae --e-dist 2.0 --trace
"$ROSE_ENGINE" test-ae --e-dist 1.5
python3 -B -m rose_detect console --no-browser
```
