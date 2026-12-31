# 答辩必背与现场改参指南

> 依据：`docs/SPEC.md`、`docs/COURSE_DESIGN_REPORT.md`、`rose_detect/` 与 `c/` 真实源码、`artifacts/` 真实运行产物。
> 文中所有数字均可在对应证据文件中核对（见第四部分“数据绑定清单”）。

## 第一部分：核心必背问答

### 1. 为什么只用 Original 原图 2,458 张，不把增强集算进总量？
增强文件名无法追溯同源原图；若某张增强图进入 TEST 而其原图在 TRAIN，就是同源数据泄漏。任务书也规定增强总量不与原图相加。本项目只用 `Original_Rose_leaf_Disease_Dataset`，其余 `Augmented_*` / `Precessed_*` 目录被数据治理层硬性拒绝（`resolve_original_root` 白名单 + `is_variant_dataset_name`），控制台 ZIP 导入同样只接受 Original 根。

### 2. 数据账目如何守恒？
实收 2,458 张 → 排除 5 张（P5 同源跨类）→ 有效 2,453 张；按 7:1:2、seed 42 划分为 TRAIN_ORIG 1,717 / VAL 246 / TEST 490；仅训练集做 5× 确定性增强（6868 行），清单总计 **9,321 行**；VAL/TEST 增强数为 0；5 类守恒断言通过。证据：`artifacts/work_data/accounting.json`、`split_manifest.csv`。

### 3. 深度特征怎么来的？为什么“去头”？
ConvNeXt-Tiny + Projection Neck（768→512→256，L2 单位超球面），共 28,346,208 参数；Stage A 5 轮 + Stage B 9 轮早停（best epoch 8），VAL 余弦近邻准确率 **0.995935**。永久剥离全部 5 类/1000 类分类头，保证分类只依赖度量特征与近邻检索，杜绝分类头记忆标签。

### 4. 三条特征轨道分别是什么？
- 传统 64 维（颜色/纹理/病理比例，纯像素）→ TEST 91.8367%（macro 0.910259）
- 冻结预训练 768 维 → TEST 98.1633%（macro 0.978536）
- 数据集微调 256 维 → TEST **99.7959%**（macro 0.997619）
无 5× 增强检索库消融同为 99.7959%。证据：`artifacts/exp1/exp1_summary.json`。

### 5. VAL 选参为什么 K*=1、β*=0.0？
14 组 (K, β) 网格在 VAL 上全部 245/246；按规则（平局取较小 K，再取较小 β）锁定 K*=1、β*=0.0；VAL acc 0.995935、macro-recall 0.994118。证据：`artifacts/validate/validate_summary.json`。

### 6. 三模式等价门禁是什么？
Linear+Heap / BallTree+Heap / FullSort+Heap 三种检索后端在 490 张 TEST 上必须给出完全一致的预测与 Top-K：`differences=0`、`prediction_mismatches=0`、`topk_mismatches=0`、`max_distance_diff=0`（容差 1e-9）。这是“先等价、后计时”的前提。

### 7. BallTree 为什么快？
8,585 训练样本库上：Linear+Heap 中位 **425.139 ms**，BallTree+Heap **47.277 ms**（加速 **8.99×**）；平均距离计算 **8,585 → 703.36 次/查询**（减少 **12.2×**）；球树整棵剪枝率 **23.23%**。证据：`artifacts/exp2/bench.json`。

### 8. 自编了哪些数据结构？各自职责？
- **MetricBallTree**（环形边界度量球树）：精确 Top-K 检索，剪枝条件保证不丢候选
- **TopKMaxHeap**（定容大根堆）：Top-K 维护，K=1 时退化为单元素
- **SampleHashIndex**（链地址哈希）：`sample_id → 特征库行号`
- **SeqList**（顺序表）：特征库行存储
- **ConfusionGraph**（有向带权图）：误分分析，BFS / 守恒校验 / 最大误分对
全部为 ISO C11 实现（`c/src/rose_*.c`），严格编译 `-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`。

### 9. 怎么防止文件名/路径/标签泄漏？
引擎接口 `rose_engine_predict_vector` 只接收像素特征向量，不接收路径与标签；防泄漏改名对抗测试把图复制成误导性文件名后，预测/特征/得分全字段一致（`artifacts/acceptance/path_leak_rename_test.json`）。

### 10. 为什么有拒识阈值？置信度是概率吗？
模型是封闭集 5 类分类，拒识按 VAL 95 分位标定 top-1 距离阈值 `tau_abs`（`artifacts/validate/reject_thresholds.json`，由 `scripts/calibrate_reject_thresholds.py` 生成）；界面展示的是近邻距离 softmax 的相对置信度，**不是概率**。`tau_ratio` 因批处理 CSV 不含逐查询异类次近邻暂为 null（仅启用绝对距离拒识）。

### 11. 运行前环境预检怎么工作？
`preflight` 三档：`runtime`（缺 numpy/pillow/torch/torchvision/引擎 → 退出码 3 并打印可复制安装命令）、`build`（缺 gcc/cmake/make 阻断源码构建）、`browse`（控制台可浏览，识别/训练入口禁用并显示安装命令）。控制台页面“7.1 运行环境预检”逐项展示 + 一键复制命令；`GET /api/preflight` 可刷新。

### 12. 控制台做了哪些安全加固？
Host / Origin / Sec-Fetch-Site 三重校验（防 CSRF / DNS rebinding）；JSON 接口强制 `Content-Type: application/json`；上传 2GB 上限、解压 4GB 实际字节流式记账（防伪造头 zip bomb）、6 万文件上限；路径穿越校验；`--host 0.0.0.0` 启动时打印无鉴权警告。

### 13. 训练/识别设备怎么保证“强制 GPU”真的生效？
设备偏好持久化写入 `console_state.json`（导入数据集合并写入，不覆盖）；一键训练/提取/单图/批量/quick_evaluate 全链路透传 `--device`；`resolve_device("cuda")` 在 CUDA 不可用时直接报错而不是静默回退 CPU；训练日志打印实际设备与显存；训练前显存预检（不足时提示 neck-only / 降 batch / CPU）。

### 14. 一键训练为什么不再“卡死”？
旧版 `prepare_data` 全程无输出，在 OneDrive 同步目录下极慢；新版输出 7 阶段进度（每 250 张扫描/500 同源扫描一行），JobManager 每 60 秒无输出打印心跳（已运行秒数 + pid）。

### 15. 测试与验收证据？
- Python：`python -m pytest tests -q` → **140 passed, 68 subtests passed**（含 `test_review_fixes.py` 36 项、`test_demo_package.py` 2 项、`test_code_level_fixes.py` 6 项）
- C11：`rose_engine test-ds` **34/34**；ASan+UBSan+LSan 下 test-ds/test-ae/verify-equiv/bench 全部 exit 0、零泄漏
- 自动验收矩阵：**11/11 PASS**（`artifacts/acceptance/acceptance_report.json`）
- 双端 dist：Windows 与 WSL 各完成全流程，TEST 均为 **489/490 = 99.7959%**

### 16. 演示包是什么？
`rose-demo-win64-<version>.zip`：`rose_engine.exe` + 256 维特征库 + scaler + 3 个 TEST 查询向量 + `01_test_ds.bat` ~ `06_graph_analyze.bat` + 使用说明 + `SHA256SUMS.txt`。目标机器无需 Python / CMake / MinGW / 原图，双击 bat 即可演示（SmartScreen 提示时“更多信息→仍要运行”）。

## 第二部分：现场改参与演示命令

```powershell
# 1) 数据结构自测（34/34）
.\rose_engine.exe test-ds

# 2) A–E 手算样例与现场改 E 距离（--e-dist 1.5）
.\rose_engine.exe test-ae --e-dist 2.0 --trace
.\rose_engine.exe test-ae --e-dist 1.5

# 3) 全量 TEST 批量预测（489/490）
.\rose_engine.exe predict-batch --bank artifacts\features_deep_trained256.bin --split test --k 1 --beta 0.0 --mode balltree --scaler artifacts\validate\scaler.bin --out-pred out_pred.csv --out-cm out_cm.csv --filter-pair 4,3

# 4) 单查询向量 + 三模式等价核验
.\rose_engine.exe predict-one --train-bank artifacts\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --query-bin queries\q_00006.bin --k 1 --beta 0.0 --mode balltree --compare-modes

# 5) 三模式全测试集等价门禁
.\rose_engine.exe verify-equiv --bank artifacts\features_deep_trained256.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort --split test --scaler artifacts\validate\scaler.bin

# 6) 混淆图分析
.\rose_engine.exe graph-analyze --cm-csv out_cm.csv --out out_graph.json

# 6b) 由逐图预测 CSV 重建混淆矩阵 + 误分清单 + 筛对
\rose_engine.exe cm-from-csv --pred-csv out_pred.csv --cm-out out_cm2.csv --mis-out out_mis.csv --filter-pair 4,3

# 7) 可视化操控台（源码环境）
python -m rose_detect console --host 127.0.0.1 --port 8765
```

## 第三部分：40 分钟模拟答辩流程单

| 时间 | 环节 | 要点 |
| --- | --- | --- |
| 0–3 min | 开场与定位 | 方案三：深度视觉特征 + 自编 C11 数据结构；整图单标签五分类 |
| 3–8 min | 数据治理 | 2458→2453→1717/246/490；增强仅训练集；守恒与防泄漏 |
| 8–15 min | 特征与选参 | 三轨对照；VAL 14 组网格；K*=1、β*=0.0 |
| 15–22 min | 数据结构与算法 | 球树/大根堆/哈希/顺序表/混淆图；三模式等价 0 差异 |
| 22–28 min | 对照实验 | 425.139 ms → 47.277 ms（8.99×）；距离计算减少 12.2× |
| 28–35 min | 现场演示 | 01~06 bat 或控制台：test-ds、test-ae 改参、predict-batch、verify-equiv |
| 35–40 min | 问答 | 拒识阈值、显存预检、控制台安全、环境预检 |

## 第四部分：数据绑定清单（数字 → 证据文件）

| 数字 | 值 | 证据 |
| --- | --- | --- |
| 原图/排除/有效 | 2458 / 5 / 2453 | `artifacts/work_data/accounting.json` |
| 划分 | 1717 / 246 / 490 | `artifacts/work_data/split_manifest.csv` |
| 清单总行 | 9321 | `artifacts/work_data/split_manifest.csv` |
| 深度特征 | ConvNeXt-Tiny + Neck 256 维，28,346,208 参数 | `artifacts/train_encoder/models/metric_encoder_metadata.json` |
| VAL 选参 | K*=1, β*=0.0, 0.995935 | `artifacts/validate/validate_summary.json` |
| 实验一 | 91.8367% / 98.1633% / 99.7959% | `artifacts/exp1/exp1_summary.json` |
| 实验二 | 425.139 → 47.277 ms，8.99×，703.36 次/查询 | `artifacts/exp2/bench.json` |
| TEST 准确率 | 489/490 = 99.7959% | `artifacts/predict_batch/predict_batch.json` |
| 单图样例 | R00005 → 黑斑病，0 diffs | `artifacts/predict_one/pred_one.json` |
| C11 自测 | 34/34 | `artifacts/evidence/c11_test_ds.json` |
| 验收矩阵 | 11/11 PASS | `artifacts/acceptance/acceptance_report.json` |
| 测试总数 | 140 passed | `python -m pytest tests -q` |

## 第五部分：防意外预案

- 演示机无 GPU：`--train-mode neck-only` 或 CPU；推理不受影响（单图约 5–10 秒）。
- 特征库/权重缺失：控制台状态页会标红并给出修复命令；不要现场重训。
- 路径含中文/空格：bat 已用 `%~dp0` 引号包裹；建议解压到英文短路径。
- 误操作：控制台“取消任务”终止当前子进程；重启控制台即可恢复。
