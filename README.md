# 基于机器视觉的玫瑰花叶病虫害检测系统

> 方案三 —— 深度视觉特征提取与数据结构优化（创新型）  
> 技术栈：ISO C11 核心数据结构/高维精确索引/监督判别特征加权/核加权自主分类/有向混淆图/原生计时独立引擎 `rose_engine` + Python 3.10+ 编排层（花叶数据治理、仅训练集 5× 增强、ConvNeXt-Tiny 监督度量微调、64 维传统病理特征、子进程通信与 300 DPI 可视化）

代码仓库（main 分支已上传）：<https://github.com/chy747/rose-leaf-disease-detection>  
原始甲方工程设计规格书（754 行）完整保留在 [docs/SPEC.md](docs/SPEC.md)。本 README 说明系统的实际落地结构、构建/运行命令、真实实验数据与验收证据索引。  
补充文档：[双平台使用说明书（乙方版）](docs/DUAL_PLATFORM_USER_MANUAL.md)、[Critic 终审对抗审查报告](docs/CRITIC_REPORT.md)、[优化与增强报告](docs/OPTIMIZATION_REPORT.md)、[优化轮 Critic 终审（APPROVE）](docs/CRITIC_REPORT_OPTIMIZATION.md)、[最终交付 Critic 审查](docs/CRITIC_REPORT_FINAL.md)、[可视化操控台 Critic 终审（历史快照）](docs/CRITIC_REPORT_CONSOLE.md)、[发布前 Critic 终审](docs/CRITIC_REPORT_RELEASE.md)、[双平台成品系统交付报告](docs/DIST_DELIVERY.md)、[多方向调研与对比裁决](docs/research/05_COMPARISON_AND_DECISIONS.md)、[交付记录（可见 PUA 输出，不含评分）](docs/DELIVERY_RECORD.md)、离线可视化仪表盘 [artifacts/report/dashboard.html](artifacts/report/dashboard.html)。

---

## 如何编译、如何使用（从零开始）

### 1) 环境要求

- Windows 10/11 x64（PowerShell）或 WSL2 / Ubuntu Linux
- Python 3.10+（本项目实测 Python 3.12.14 与 3.13.7）
- Python 依赖：`pip install -r requirements.txt`（torch、torchvision、numpy、pillow、matplotlib、scipy、pandas、scikit-image）
- C11 编译器：Windows 用 MinGW-w64 gcc（实测 8.1.0）；Linux/WSL 用 gcc（实测 15.2.0）
- 可选：CMake >= 3.16
- 数据集：任意包含 `Original_Rose_leaf_Disease_Dataset`（内含 `Train/`、`Test/` 与五类文件夹）的目录；本机样例位于 `C:\Users\13998\OneDrive\Desktop\选题3-数据集`，WSL 对应 `/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集`

### 2) 编译 C11 核心引擎 `rose_engine`

Windows（PowerShell）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
# 输出：build\rose_engine.exe
```

WSL / Linux（bash）：

```bash
bash scripts/build.sh
# 输出：build/rose_engine
```

> 默认构建为纯 ISO C11 标量核；可选 AVX2 距离核需要显式加 `-DROSE_ENABLE_AVX2_KERNEL=1` 编译（见 [docs/OPTIMIZATION_REPORT.md](docs/OPTIMIZATION_REPORT.md) 与 [docs/DIST_DELIVERY.md](docs/DIST_DELIVERY.md)）。

可选 CMake（>= 3.16）：

```bash
cmake -S . -B build
cmake --build build
# Debug 带 ASan+UBSan：cmake -S . -B build -DROSE_SANITIZE=ON && cmake --build build
```

验证引擎（Windows 示例，Linux 去掉 `.exe`）：

```powershell
.\build\rose_engine.exe version
.\build\rose_engine.exe test-ds      # 期望 total=34 passed=34 failed=0
.\build\rose_engine.exe test-ae --e-dist 2.0 --trace
```

### 2.1) Release 构建与工程师资料（补充）

```powershell
# Windows：编译 Release 引擎 → 引擎检查 → 11 项自动验收 → 单图预测 → 写 RELEASE_MANIFEST.json
python -B scripts\build_release.py
# 复用已构建的 Release 引擎（不重新编译）
python -B scripts\build_release.py --skip-compile
```

WSL / Linux 使用 `python3 -B scripts/build_release.py`（默认编译 `artifacts/release/bin/linux/rose_engine`；`--skip-compile --skip-acceptance` 可复用已有二进制并跳过验收）。脚本只写 `artifacts/release/**` 与 `artifacts/logs/release_*.log`，不会覆盖 dist 引擎。

- 工程师技术说明：[docs/ENGINEER_TECHNICAL_NOTES.md](docs/ENGINEER_TECHNICAL_NOTES.md)
- 课程设计报告：[docs/COURSE_DESIGN_REPORT.md](docs/COURSE_DESIGN_REPORT.md)、[docs/COURSE_DESIGN_REPORT.docx](docs/COURSE_DESIGN_REPORT.docx)
- 课程需求追溯矩阵：[docs/COURSE_REQUIREMENTS.md](docs/COURSE_REQUIREMENTS.md)
- 课程报告证据附录：[docs/COURSE_EVIDENCE_APPENDIX.md](docs/COURSE_EVIDENCE_APPENDIX.md)
- Release 包说明：[artifacts/release/README.md](artifacts/release/README.md)
- Release 清单（`rose_detect.release_manifest.v1`）：[artifacts/release/RELEASE_MANIFEST.json](artifacts/release/RELEASE_MANIFEST.json)

课程要求自动验收（42 项，输出 JSON 与日志）：

```powershell
python -B scripts\course_acceptance_check.py --repo-root . --artifacts artifacts --out artifacts\course_acceptance\course_acceptance_report.json
```

### 3) 安装 Python 依赖（CPU / CUDA 二选一）

依赖已拆分为「公共依赖」+「CPU 或 CUDA 版 torch」两份，**按机器类型二选一**（`requirements.txt` 已改为 CPU 可装版本）：

| 机器 | 命令（依次执行） |
| --- | --- |
| **无 GPU / 只想跑推理** | `python -m pip install --index-url https://pypi.org/simple -r requirements.txt` |
| **NVIDIA GPU（CUDA 12.8）** | `python -m pip install -r requirements-cu128.txt` 然后 `python -m pip install -r requirements-common.txt` |
| 只想看结果、不装 torch | 直接启动操控台（`preflight --profile browse`，见 §3.1） |

> ⚠ `+cu128` 是 PyTorch 专用索引的本地版本号，**PyPI 上没有**；旧版 `requirements.txt` 写死了 `torch==2.11.0+cu128`，导致任何机器直接 `pip install -r requirements.txt` 都失败。现已修正：
> - `requirements.txt` = 公共依赖 + CPU 版 `torch==2.16.0 / torchvision==0.29.2`（PyPI 可装）；
> - `requirements-cpu.txt` / `requirements-cu128.txt` = 两种 torch 构建，均带 `--extra-index-url` 指向 PyTorch 官方索引；
> - `requirements-common.txt` = 与 torch 无关的公共依赖。

> 如果使用本机交付的 **Windows 成品系统** `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win` 或 **WSL 成品系统** `/home/chy/rose-detect-dist-linux`，它们已自带隔离的 `.venv`、已编译引擎、已训练模型与预训练权重缓存，无需再安装依赖。

### 3.1) 运行前环境预检（preflight，缺失依赖会阻止启动）

系统在**启动操控台或执行任何业务子命令之前**会自动做一次运行环境预检；缺失必需项时直接阻止继续使用，并把安装命令打印出来（可直接复制执行）。

```powershell
# 只检查，不启动系统；有必需项缺失时退出码为 3
python -m rose_detect preflight
python -m rose_detect preflight --json
# 从源码编译引擎的档位：gcc / cmake / make 变为必需项
python -m rose_detect preflight --profile build
```

检查分两类：

| 档位 | 必需项（缺失即阻止） | 建议项（缺失只提醒） |
| --- | --- | --- |
| `runtime`（默认，使用已编译引擎） | Python >= 3.10；`numpy`、`pillow`、`torch`、`torchvision`；可执行的 `rose_engine` | `matplotlib`、`scipy`、`pandas`、`scikit-image`；`gcc`、`cmake`、`make`；数据集目录 |
| `build`（从源码编译 C11 引擎） | Python >= 3.10；`gcc` / `clang` / `cl`、`cmake`（>= 3.16）、`make` / `mingw32-make` / `ninja` | Python 运行包、`rose_engine`（尚未编出属正常）、数据集目录 |

源码构建脚本 `scripts/build.ps1`、`scripts/build.sh`、`scripts/build_dist.py` 在编译前都会执行 `preflight --profile build` 门禁：缺 `gcc` / `cmake` / `make` 时阻止编译并打印可复制的安装命令（`build_dist.py` 可加 `--skip-preflight`，三者均可用 `ROSE_SKIP_PREFLIGHT=1` 跳过）。

本机实测缺失项与安装命令示例（Windows 未装 CMake 时会这样提示，命令可直接复制）：

```powershell
winget install -e --id Kitware.CMake
python -m pip install --index-url https://pypi.org/simple cmake
```

WSL / Ubuntu：

```bash
sudo apt-get update && sudo apt-get install -y cmake build-essential make
```

相关开关与入口：

- 跳过门禁（仅在已确认环境可用时使用）：`python -m rose_detect console --skip-preflight` 或设置环境变量 `ROSE_SKIP_PREFLIGHT=1`；
- 操控台页面：**7. 系统自检 → 7.1 运行环境预检**，逐项显示状态，并给出“📋 复制命令”按钮；
- HTTP 接口：`GET /api/preflight`（`?refresh=1` 强制重新检查）；
- 详细说明与实测证据：[docs/ENV_PREFLIGHT.md](docs/ENV_PREFLIGHT.md)。

### 4) 启动可视化操控台（推荐，全部按钮操作）

Windows：

```powershell
.\rose-console.cmd
# 等价：python -m rose_detect console
```

WSL / Linux：

```bash
./rose-console.sh
# 等价：python3 -m rose_detect console
```

浏览器自动打开 `http://127.0.0.1:8765/`（只监听本机，纯离线）。可选参数：`--host 127.0.0.1`、`--port 8765`、`--dataset-root "<数据集目录>"`、`--artifacts "<结果目录>"`、`--no-browser`。

![可视化操控台 · 系统概览](docs/screenshots/console_overview.png)

### 5) 命令行方式（可选，供自动化/复查）

```powershell
python -m rose_detect --help
python -m rose_detect prepare-data --help
python -m rose_detect predict-one --help
# 单图预测示例（完整参数见 docs/DUAL_PLATFORM_USER_MANUAL.md 第 5 节）
python -m rose_detect predict-one --image "<IMAGE_FILE>" `
  --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt `
  --train-bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --compare-modes
```

### 6) 界面实拍（由真实 Edge 浏览器打开操控台操作时截取）

| 导入数据集 | 结果对比 |
| --- | --- |
| ![导入数据集](docs/screenshots/console_dataset_imported.png) | ![结果对比](docs/screenshots/console_results.png) |

| 单图识别 | 批量测试 |
| --- | --- |
| ![单图识别](docs/screenshots/console_predict.png) | ![批量测试](docs/screenshots/console_batch.png) |

![检测报告](docs/screenshots/console_report_page.png)

---

## 快速开始：可视化操控台（不需要敲命令）

给什么都不懂的乙方：**双击 `rose-console.cmd`（Windows）** 或 **运行 `./rose-console.sh`（WSL/Linux）**，浏览器会自动打开 `http://127.0.0.1:8765/`。页面全部是中文按钮，没有命令行输入框。

| 你要做的事 | 页面上的按钮 |
| --- | --- |
| 导入数据集（本机目录或 ZIP） | **1. 导入数据集** → 填路径或选 ZIP →“导入此目录”/“上传并导入 ZIP” |
| 用数据集重新训练（可选） | **2. 训练与评测** →“一键完整训练并评测（并生成报告）” |
| 输出对比结果 | **3. 结果对比**：四种特征方案对比、Linear vs BallTree、5×5 混淆矩阵、误判明细 |
| 单张玫瑰叶片识别 | **4. 单图识别** → 选择图片 →“开始识别” |
| 490 张测试集批量测试 | **5. 批量测试** →“开始批量测试（约 15–30 秒）” |
| 交出一份检测报告 | **6. 检测报告** →“生成玫瑰花叶病虫害检测报告”→“打开检测报告”（可打印为 PDF） |

启动方式（备查）：

```powershell
# Windows 仓库
rose-console.cmd
# 或
rose-detect.cmd console
# Windows 仓库外成品系统
C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-console.cmd
```

```bash
# WSL / Linux 仓库
./rose-console.sh
# 或
./rose-detect.sh console
# WSL Linux 仓库外成品系统
/home/chy/rose-detect-dist-linux/rose-console.sh
```

- 默认只监听 `127.0.0.1:8765`，纯离线本地运行，不引用任何 CDN、外部字体或外部脚本。
- 生成的检测报告在 `<artifacts>/console_reports/rose_leaf_detection_report_<时间>.html`（同时写一份 `rose_leaf_detection_report_latest.html`）。
- 原离线技术仪表盘 [artifacts/report/dashboard.html](artifacts/report/dashboard.html) **保留为技术文档**；操控台生成的检测报告是面向乙方/甲方的正式检测报告，两者并存、互不替代。
- 详细图文操作见 [docs/DUAL_PLATFORM_USER_MANUAL.md](docs/DUAL_PLATFORM_USER_MANUAL.md) 中的“可视化操控台”章节。

---

## 0. 交付摘要（全部为真实运行结果）

| 项目 | 实测结果 | 证据文件 |
| --- | --- | --- |
| 数据治理（Original 唯一数据源） | 实收 2458 → 排除 5（P5 同源跨类）→ TRAIN_ORIG 1717 / TRAIN_AUG 6868 / VAL 246 / TEST 490；manifest 共 9321 行；`VAL/TEST` 增强数 = 0 | [artifacts/work_data/accounting.json](artifacts/work_data/accounting.json) |
| 深度度量编码器 | ConvNeXt-Tiny + Projection Neck（768→512→256），28,346,208 参数；Stage A 5 轮 + Stage B 9 轮（早停），best epoch 8，VAL 余弦近邻准确率 **0.995935**；永久剥离全部 5 类/1000 类分类头 | [artifacts/train_encoder/models/metric_encoder_metadata.json](artifacts/train_encoder/models/metric_encoder_metadata.json) |
| VAL 选参 | 14 组网格全部 245/246；按指定破平规则选出 **K\*=1，β\*=0.0**，VAL acc **0.995935**，macro-recall **0.994118** | [artifacts/validate/validate_summary.json](artifacts/validate/validate_summary.json) |
| 实验一（TEST 490） | 传统 64 维 **91.8367%**（macro 0.910259）；冻结预训练 768 维 **98.1633%**（macro 0.978536）；数据集微调 256 维 **99.7959%**（macro 0.997619）；无 5× 增强检索库消融 99.7959% | [artifacts/exp1/exp1_summary.json](artifacts/exp1/exp1_summary.json) |
| 实验二（TEST 490，0 差异门禁） | 8585 训练样本库：Linear+Heap 中位数 **425.139 ms**，BallTree+Heap **47.277 ms**（加速 **8.99×**）；平均距离计算 **8585 → 703.36 次/查询**（减少 **12.2×**）；球树剪枝率 **23.23%** | [artifacts/exp2/bench.json](artifacts/exp2/bench.json) |
| 优化与可视化 | 距离核四路双精度累加：官方 bench 591.143 / 92.358 ms → **425.139 / 47.277 ms**（6.40× → **8.99×**）；离线单文件 HTML 仪表盘（10 章节、33 图内嵌、零外链） | [docs/OPTIMIZATION_REPORT.md](docs/OPTIMIZATION_REPORT.md)、[artifacts/report/dashboard.html](artifacts/report/dashboard.html) |
| 多方向联网检索与对比 | 4 个研究子代理 + 1 个判断子代理；Brave Search 检索全部 HTTP 200（7 + 7 + 11 + 6 组查询）；4 份方向报告 + 1 份对比裁决（47 项候选 U01–U47） | [docs/research/05_COMPARISON_AND_DECISIONS.md](docs/research/05_COMPARISON_AND_DECISIONS.md) |
| 可选 AVX2 距离核（默认不启用） | 默认构建纯 ISO C11：425.139 / 47.277 ms；显式 `-DROSE_ENABLE_AVX2_KERNEL=1`：Windows 201.425 / 29.253 ms（2.14×/1.71×），WSL 164.445 / 23.291 ms（2.75×/2.04×）；确定性计数一致、490 TEST 0 差异 | [docs/OPTIMIZATION_REPORT.md](docs/OPTIMIZATION_REPORT.md)、[avx2_opt_in_probe.json](artifacts/optimization/avx2_opt_in/avx2_opt_in_probe.json) |
| 仓库外隔离成品系统（Windows + WSL） | Windows dist 与 WSL dist 各自完成 prepare-data → full GPU 训练 → 三轨特征 → validate → exp1 → exp2 → predict-one → predict-batch → export-evidence → 验收；两套均为 **TEST 489/490 = 99.7959%**、**11/11 PASS**；`python -I bootstrap.py` 强制从 dist 加载包与引擎 | [docs/DIST_DELIVERY.md](docs/DIST_DELIVERY.md)、[artifacts/dist/dist_status.json](artifacts/dist/dist_status.json) |
| 可视化操控台（零命令行） | `rose_detect/console.py`（纯标准库 `ThreadingHTTPServer`）+ `rose_detect/console_ui.py`（离线中文单页）；8 大功能区：系统概览、导入数据集、训练与评测、结果对比、单图识别、批量测试、检测报告、系统自检；支持本机目录导入与 ZIP 上传、后台任务日志、中文检测报告导出；`console` 子命令 + `rose-console.cmd/.sh` 启动器；Windows dist 与 WSL dist 均可启动并真实完成自检、单图识别与报告生成 | [rose_detect/console.py](rose_detect/console.py)、[rose_detect/console_ui.py](rose_detect/console_ui.py)、[tests/test_console.py](tests/test_console.py) |
| 批量评测 | TEST 489/490 正确，准确率 **99.7959%**；混淆矩阵行合计 `[67,63,142,134,84]` 与清单逐类一致；唯一误分：虫孔 → 健康叶 | [artifacts/predict_batch/predict_batch.json](artifacts/predict_batch/predict_batch.json) |
| 单图在线预测 | 样例 R00005 预测 `0 黑斑病`；Top-1 近邻 sample_id=22，距离 0.0102249；`--compare-modes` = `PASS (0 diffs)`；编号追踪 192 步 | [artifacts/predict_one/pred_one.json](artifacts/predict_one/pred_one.json) |
| 单图 vs 批量一致性 | 随机 20 张 TEST：特征最大绝对误差 **3.725e-08**（< 1e-5），Top-K 顺序与预测类别 100% 一致 | [artifacts/predict_batch/online_offline_consistency.json](artifacts/predict_batch/online_offline_consistency.json) |
| C11 原生测试 | `test-ds` **34/34 通过**；`test-ae` K=3→`1 霜霉病`、K=1→`3 健康叶`、e-dist=1.5→`1 霜霉病`（tie_break_level=3）；ASan+UBSan+LSan 下 test-ds/test-ae/verify-equiv/bench 全部 exit 0、零泄漏 | [artifacts/evidence/c11_test_ds.json](artifacts/evidence/c11_test_ds.json)、[artifacts/evidence/asan_ubsan_run.txt](artifacts/evidence/asan_ubsan_run.txt) |
| 自动化验收矩阵（SPEC 11.2） | **11/11 PASS** | [artifacts/acceptance/acceptance_report.json](artifacts/acceptance/acceptance_report.json) |

---

## 1. 仓库目录结构

```
.
├── CMakeLists.txt                 # CMake >= 3.16 构建（C11 严格选项 / Debug ASan+UBSan）
├── pyproject.toml                 # Python 包与 rose-detect 控制台入口
├── requirements.txt               # 公共依赖 + CPU 版 torch（默认入口，PyPI 可装）
├── requirements-common.txt        # 与 torch 无关的公共依赖
├── requirements-cpu.txt           # CPU 版 torch/torchvision（PyTorch CPU 索引）
├── requirements-cu128.txt         # CUDA 12.8 版 torch/torchvision（PyTorch cu128 索引）
├── rose-detect.cmd / .sh          # 统一 CLI 包装（等价 python -m rose_detect）
├── rose-console.cmd / .sh         # 可视化操控台启动器（等价 python -m rose_detect console）
├── c/                               # ISO C11 静态库 librosecore + 原生引擎 rose_engine
│   ├── include/                   # 冻结头文件：rose_types.h / rose_seqlist.h / rose_hash.h /
│   │                               #   rose_scaler.h / rose_heap.h / rose_balltree.h / rose_graph.h /
│   │                               #   rose_bank.h / rose_engine.h / rose_util.h / rose_tests.h
│   ├── src/                       # 13 个 C11 源文件（核心库 + 原生测试 + A-E 验收）
│   └── cli/rose_engine_main.c     # 11 个原生子命令 + version/help 分发器
├── rose_detect/                   # Python 编排层
│   ├── constants.py               # 五类标签映射、枚举常量、冻结路径常量
│   ├── preprocessing.py           # 统一无路径预处理（EXIF→RGB→224×224 双线性，禁 CenterCrop）
│   ├── data_governance.py         # prepare-data：多源隔离/P1-P5/同源聚类/7:1:2/仅 TRAIN 5× 增强
│   ├── traditional.py             # 64 维传统花叶病理特征 + 特征库写出
│   ├── encoder.py                 # ConvNeXt-Tiny + Projection Neck，ArcFace+SupCon 两阶段微调、去头、提取
│   ├── features_io.py             # FEATURE_BANK_BIN / QUERY_VEC_BIN / SCALER_BIN / CSV / JSON / 5 项审计
│   ├── engine.py                  # subprocess 调用 rose_engine 的桥接
│   ├── experiments.py             # validate / exp1-features / exp2-structures
│   ├── predict.py                 # predict-one / predict-batch（含在线离线一致性）
│   ├── evidence.py                # export-evidence（C11 测试、追踪、8 张图、去头与源码合规审计）
│   ├── plots.py                   # 300 DPI 中文出版级可视化
│   ├── report.py                  # 离线单文件 HTML 可视化交付报告（内联 CSS/JS + base64 图）
│   ├── console.py                 # 可视化操控台后端（纯标准库 HTTP 服务、任务队列、报告生成、数据集导入）
│   ├── console_ui.py              # 可视化操控台前端（离线中文单页 HTML/CSS/JS，无外链）
│   ├── preflight.py               # 运行环境预检（缺依赖时阻止启动并打印可复制的安装命令）
│   ├── cli.py / __main__.py       # 9 个业务子命令 + console + preflight 统一入口
├── tests/                         # Python 单元/集成测试（data_governance 12 / traditional 16 / encoder 7 /
│                                    #   plots 15 / cli_smoke 9 / report 8 / artifacts_integrity 7 / console 12 / preflight 10 / review_fixes 36 / demo_package 2 / code_level_fixes 6 = 140 项）
├── scripts/
│   ├── build.ps1 / build.sh       # Windows MinGW / Linux-WSL 构建
│   ├── eval_improvements.py       # 叶容量扫描 + TTA/跨轨融合探针
│   ├── eval_channels_last.py      # channels_last 推理布局探针
│   ├── eval_avx2_opt_in.py        # 可选 AVX2 距离核 A/B 探针（默认 vs 宏=1）
│   ├── build_dist.py              # 仓库外成品系统构建（engine + app + bootstrap + manifest）
│   ├── run_dist_pipeline.py       # 在 dist 内跑 9 子命令完整训练/测试并汇总
│   ├── build_dist_status.py       # 汇总 Windows/WSL dist 状态到 artifacts/dist/dist_status.json
│   ├── build_report.py            # 生成 artifacts/report/dashboard.html
│   ├── acceptance_check.py        # SPEC 11.2 自动验收矩阵
│   ├── build_demo_package.py      # 零依赖 Windows 免编译演示包（引擎 + 特征库 + bat + 校验和）
│   ├── build_course_report_docx.py  # 课程设计报告 Markdown -> DOCX
│   └── reproduce_all.ps1          # 一键全流程复现
├── docs/                           # SPEC.md（甲方原始规格书，未改动）/ CRITIC_REPORT.md /
│                                    #   OPTIMIZATION_REPORT.md / CRITIC_REPORT_OPTIMIZATION.md /
│                                    #   DIST_DELIVERY.md / DELIVERY_RECORD.md / research/01…05 /
│                                    #   DEFENSE_QA_GUIDE.md / PPT_OUTLINE.md / MAINLINE.md / COMPARISON_REPORT.md
├── build/rose_engine.exe          # Windows 已编译原生引擎
└── artifacts/                     # 全部真实产物（见下文索引）
    ├── work_data/                 # manifest / excluded_audit / accounting / variant_diff / demo_samples(25)
    ├── train_encoder/models/      # 去头编码器 .pt + metadata + head_strip_audit + train_log
    ├── features/{traditional,deep_frozen,deep_trained}/   # 3 个 FEATURE_BANK_BIN + 审计 JSON
    ├── validate/                  # scaler.bin / selection_table.csv/json / validate_summary.json
    ├── exp1/                      # 4 轨道预测 CSV/CM/翻转表/summary/figures
    ├── exp2/                      # verify_equiv.json / bench.json / exp2_summary.json / figures
    ├── predict_one/              # pred_one.json / trace_one.json / fig3_single_prediction.png
    ├── predict_batch/            # pred_test.csv / confusion_matrix_test.csv / confusion_graph.json /
    │                               #   cm_verification.json / online_offline_consistency.json / filter_pair_4_3.csv
    ├── evidence/                 # test-ds/test-ae/trace-one/dump-vec/静态审计/8 张 300DPI 图/asn 日志
    ├── acceptance/               # acceptance_report.json 与路径泄露改名测试
    ├── optimization/             # leaf_size_sweep.json / leaf_raw/*.json / tta_ensemble_probe.json /
    │                               #   channels_last_probe.json / avx2_opt_in*/ / bench_before_distance_unroll.json / microbench_distance.*
    ├── dist/                     # dist_status.json（Windows + WSL 两套成品状态汇总）
    ├── report/                   # dashboard.html（离线单文件可视化报告）
    ├── console_reports/          # 操控台生成的《玫瑰花叶病虫害检测报告》HTML（含 latest）
    └── logs/                      # 全部 CLI 运行日志
```

---

## 2. 运行环境与构建

### 2.1 实测软硬件

- Windows 11 x64，24 逻辑核，16 GB RAM，NVIDIA GeForce RTX 5070 12 GB（CUDA 12.8）
- Python 3.12.14：`torch==2.11.0+cu128`、`torchvision==0.26.0+cu128`、`numpy==2.3.5`、`pillow==12.3.0`、`matplotlib==3.11.2`、`scipy==1.18.1`、`pandas==3.0.1`、`scikit-image==0.26.0`
- 另一台审查机（Python 3.14.2，无 GPU）：`torch==2.16.0`（CPU）、`torchvision==0.29.2`（CPU）按 `requirements.txt` 可安装并可完成推理（训练可用 `--train-mode neck-only` 或 CPU 慢速）
- Windows C 编译器：MinGW-w64 `gcc 8.1.0`
- WSL Ubuntu 24：`gcc 15.2.0`（ASan+UBSan+LSan 体检）、`cmake`、`make`
- 数据集：`<DATASET_ROOT>`（实测 `C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros`，仅读取 `Original_Rose_leaf_Disease_Dataset`）

### 2.2 C11 严格编译

```powershell
# Windows（MinGW gcc）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
# 输出：build\rose_engine.exe
```

```bash
# Linux / WSL
bash scripts/build.sh
# 输出：build/rose_engine
```

CMake（>= 3.16）：

```bash
cmake -S . -B build -DROSE_SANITIZE=ON     # Debug：-fsanitize=address,undefined -fno-omit-frame-pointer -g
cmake --build build
```

固定编译选项（Windows/Linux 均零错误零警告）：`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`；MinGW 额外 `-D__USE_MINGW_ANSI_STDIO=1` 以支持 `%llu`/`%zu`；源码同时显式 `-finput-charset=UTF-8 -fexec-charset=UTF-8`。无 VLA、无 POSIX 专属头泄露（`#ifdef _WIN32` 隔离 `windows.h/io.h`，Linux 使用 `clock_gettime(CLOCK_MONOTONIC)`，Windows 使用 `QueryPerformanceCounter`）。

### 2.3 Python 依赖

```powershell
python -m pip install -r requirements.txt
python -m pip install -e . --no-deps
```

统一 CLI 入口：`rose-detect <subcommand> ...` 或 `python -m rose_detect <subcommand> ...`（二者等价）。

---

## 3. 一键复现与全部命令

### 3.1 一键全流程

```powershell
pwsh scripts\reproduce_all.ps1 -DatasetRoot "<DATASET_ROOT>" -Device cuda -TrainMode full
```

### 3.2 分步命令（均为本项目实际运行过的命令）

```powershell
# 1) 数据治理 + 仅训练集 5× 增强 + 变体差异审计
python -m rose_detect prepare-data --dataset-root "<DATASET_ROOT>" --out-dir artifacts\work_data `
  --audit-variant-root "<DATASET_ROOT>\Precessed_Rose_Leaf_Dataset" --seed 42 --ratios 0.7 0.1 0.2 --aug-factor 5

# 2) 监督度量微调（两阶段，VAL 早停，永久去头）
python -m rose_detect train-encoder --dataset-root "<DATASET_ROOT>" --manifest artifacts\work_data\split_manifest.csv `
  --out-dir artifacts\train_encoder --seed 42 --device cuda --train-mode full `
  --epochs-warmup 5 --epochs-finetune 25 --batch-size 32

# 3) 三轨特征提取（256 主轨 / 768 冻结消融 / 64 传统对标）
python -m rose_detect extract-features --dataset-root "<DATASET_ROOT>" --manifest artifacts\work_data\split_manifest.csv `
  --track all --out-dir artifacts\features --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt `
  --device cuda --batch-size 64

# 4) VAL 选参 (K*, beta*)
python -m rose_detect validate --feature-bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --k-grid 1 3 5 7 9 11 15 --beta-grid 0.0 0.5 --out-dir artifacts\validate

# 5) 实验一：特征轨道对照 + 深度训练增益消融
python -m rose_detect exp1-features --trad-bank artifacts\features\traditional\features_traditional64.bin `
  --deep-frozen-bank artifacts\features\deep_frozen\features_deep_frozen768.bin `
  --deep-trained-bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --k 1 --beta 0.0 --out-dir artifacts\exp1

# 6) 实验二：等价门禁 + 纯 C11 三次计时 + 多规模曲线
python -m rose_detect exp2-structures --deep-trained-bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --k 1 --beta 0.0 --leaf-size 16 --out-dir artifacts\exp2

# 7) 单图在线推理（解码后剥离路径；双模式等价核验；编号追踪；复合演示图）
python -m rose_detect predict-one --image "<IMAGE_FILE>" `
  --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt `
  --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin `
  --k 1 --beta 0.0 --retrieval-mode balltree --compare-modes `
  --trace-out artifacts\predict_one\trace_one.json --figure-out artifacts\predict_one\fig3_single_prediction.png `
  --out-json artifacts\predict_one\pred_one.json

# 8) 批量评测 TEST + 5×5 混淆矩阵核验 + 混淆图 + ≥20 张在线离线一致性
python -m rose_detect predict-batch --feature-bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --manifest artifacts\work_data\split_manifest.csv --k 1 --beta 0.0 --retrieval-mode balltree `
  --out-dir artifacts\predict_batch --filter-pair 4,3 --verify-online-subset 20 `
  --dataset-root "<DATASET_ROOT>" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt

# 9) 导出全套证据（C11 测试、A–E、追踪、8 张 300DPI 图、去头与源码合规静态审计）
python -m rose_detect export-evidence --out-dir artifacts\evidence `
  --deep-trained-bank artifacts\features\deep_trained\features_deep_trained256.bin --sample-id 6 --e-dist 2.0

# 10) 自动验收矩阵
python scripts\acceptance_check.py --dataset-root "<DATASET_ROOT>" --artifacts artifacts

# 11) 叶容量扫描 + TTA/跨轨融合探针（约 2 分钟）
python scripts\eval_improvements.py --dataset-root "<DATASET_ROOT>" --artifacts artifacts --out artifacts\optimization

# 11b) 可选 AVX2 距离核 A/B（默认构建 vs -DROSE_ENABLE_AVX2_KERNEL=1，仅写 artifacts\optimization\avx2_opt_in）
python scripts\eval_avx2_opt_in.py --repo-root . --artifacts artifacts --out-dir artifacts\optimization\avx2_opt_in

# 12) 离线单文件 HTML 可视化报告
python scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html

# 13) 仓库外双平台成品系统（在各自平台执行；详见 docs\DIST_DELIVERY.md）
python scripts\build_dist.py --dist-dir "<DIST_DIR>" --runtime-python "<DIST_DIR>\.venv\Scripts\python.exe" --pretrained-cache "<CONVNEXT_TINY_PTH>"
python scripts\run_dist_pipeline.py --dist-dir "<DIST_DIR>" --dataset-root "<DATASET_ROOT>" --device cuda --train-mode full --seed 42
python scripts\build_dist_status.py --repo-root . --out artifacts\dist\dist_status.json --windows-dist "<WIN_DIST_DIR>" --wsl-dist "<WSL_DIST_UNC_PROBE_PATH>"

# 14) 可视化操控台（浏览器点击按钮，无需命令）
rose-console.cmd
# 或：rose-detect.cmd console --host 127.0.0.1 --port 8765
```

原生引擎可直接单步调试/ASan 运行：

```powershell
.\build\rose_engine.exe version
.\build\rose_engine.exe test-ds
.\build\rose_engine.exe test-ae --e-dist 2.0 --trace
.\build\rose_engine.exe test-ae --e-dist 1.5
```

9 个业务子命令的标准输出为 UTF-8 JSON；`--version` / `--help` 为 argparse 纯文本；新增 `console` 为常驻本地 Web 服务（默认 `http://127.0.0.1:8765/`），不属于输出 JSON 的业务子命令。所有写入文件（CSV/JSON）均为 UTF-8、LF、无 BOM。

---

## 4. 数据治理与仅训练集增强（SPEC 第 3 章）

实现：[rose_detect/data_governance.py](rose_detect/data_governance.py)

- **多源隔离**：只接受 `Original_Rose_leaf_Disease_Dataset`；`Precessed` 仅用于 `--audit-variant-root` 差异审计，`Augmented` 彻底排除。
- **标签映射**：按规范化英文名查表（拒绝目录遍历顺序）；`Black Sport`/`Black Spot` 均映射到 `0 黑斑病`，未命中进入 P1 并被审计/不分配类别。
- **互斥排除优先级**（每张图只扣一次）：`P1_UNMAPPED_LABEL` → `P2_CORRUPT_IMAGE` → `P3_SHA256_LABEL_CONFLICT` → `P4_SHA256_EXACT_DUP` → `P5_HOMOLOGY_LABEL_CONFLICT`。
- **同源聚类（Homology Guard）**：64-bit pHash64（32×32 灰度 DCT-II，8×8 低频块，中位数阈值），Hamming ≤ 4 候选对再用 32×32 RGB 像素 MAE ≤ 12.0 复核，然后并查集聚类；同源簇在 `7:1:2` 分层划分中为不可拆分原子。详细设计原因见 §13.1。
- **仅 TRAIN 5× 增强**：每张 TRAIN 有效原图确定性生成 4 张副本：`aug_1` 水平翻转、`aug_2` 垂直翻转、`aug_3` +15° reflect 填充旋转 + 亮度 +10%、`aug_4` −15° reflect 填充旋转 + 对比度 +10%；`VAL/TEST` 增强数严格为 0。
- **规范化编号**：内部 `sample_id` 为连续正整数；展示编号原图 `R00000`–`R02452`，增强图 `A00000_1`–`A02452_4`（定长补零，字典序与数值序一致）。
- **轻量演示包**：每类 5 张共 25 张 TEST 样例图缩放到 512×512 JPEG（合计 0.96 MB），位于 `artifacts/work_data/demo_samples/`，不提交 GB 级原图。

### 4.1 实测账目（5 类守恒全部通过）

| 类别 | 标准名 / 中文 | 实收 received | 排除 excluded | TRAIN_ORIG | VAL | TEST | TRAIN_AUG (5×) | 含增强合计 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | Black Spot / 黑斑病 | 335 | 0 | 234 | 34 | 67 | 936 | 1271 |
| 1 | Downy Mildew / 霜霉病 | 316 | 0 | 221 | 32 | 63 | 884 | 1200 |
| 2 | Dry Leaf / 干叶 | 712 | 0 | 499 | 71 | 142 | 1996 | 2708 |
| 3 | Healthy Leaf / 健康叶 | 668 | 0 | 467 | 67 | 134 | 1868 | 2536 |
| 4 | Insect Hole / 虫孔 | 427 | 5 | 296 | 42 | 84 | 1184 | 1606 |
| 合计 | — | **2458** | **5** | **1717** | **246** | **490** | **6868** | **9321** |

- 每类断言：`received − excluded == TRAIN_ORIG + VAL + TEST`；总行数 `9321 = 2453 + 6868`。
- 排除原因：`P5_HOMOLOGY_LABEL_CONFLICT = 5`（全部为 Insect Hole vs Healthy Leaf 近重复对，保留类内多数标签，详见 [excluded_audit.csv](artifacts/work_data/excluded_audit.csv)），其余 P1–P4 均为 0。
- 同源簇：共 2441 个，其中多成员簇 12 个。
- 变体差异审计（Precessed vs Original，2711 条）：`present_changed=2192`、`missing_in_variant=266`、`extra_in_variant=253`，见 [variant_diff.csv](artifacts/work_data/variant_diff.csv)。

---

## 5. 深度度量编码器（SPEC 4.2）

实现：[rose_detect/encoder.py](rose_detect/encoder.py)

| 项目 | 实际配置与结果 |
| --- | --- |
| 骨干 | `torchvision.models.convnext_tiny` (`IMAGENET1K_V1`)，`avgpool → LayerNorm2d → Flatten` 输出 768 维 |
| 投影颈 | `Linear(768→512) → LayerNorm → GELU → Dropout(0.2) → Linear(512→256) → L2Normalize`，推理输出严格单位球面 256 维 float32 |
| 参数规模 | 骨干 27,820,128 + 投影颈 526,080 = **28,346,208** |
| 训练目标 | 类均衡 ArcFace（s=30.0，m=0.30 rad，α_c ∝ N_c^-0.5）+ 0.3 × SupCon（τ=0.10） |
| 两阶段 | Stage A 5 轮冻结骨干（lr=1e-3）；Stage B 解冻 features[4:] + top_norm，骨干 lr=1e-4 / 颈 lr=5e-4，余弦退火、梯度裁剪 max_norm=2.0、patience=6 |
| 数据使用 | TRAIN 8585 行（含 5× 增强）；VAL 246 行仅用于每轮余弦最近邻验证与早停；TEST 490 行显式排除 |
| 最优结果 | best epoch **8**，`best_val_acc = 0.9959349632263184`，`best_val_margin_ratio = 1154.974`；共训练 14 轮后早停（5 warmup + 9 finetune） |
| 去头审计 | 186 个 state_dict 键全部为 `backbone.*` / `top_norm.*` / `neck.*`；`violations=[]`，`violating_tensors=[]`，无 5×256 / 1000×768 等分类头张量 |
| 权重落盘 | `artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt`（108.19 MB）<br>`checkpoint_sha256 = 0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a`<br>`state_dict_sha256 = fd1d283e4d76299277bd9a9a4d4c001fbfa9acfefa3b504d32eb1a2cd00fd70a` |
| 冻结基线（消融） | `FrozenConvNeXtBackbone`：同一预训练 ConvNeXt-Tiny 去掉 classifier，输出 768 维 avgpool 特征，不参与微调 |
| 推理精度 | 推理时禁用 TF32（`cudnn.allow_tf32=False`、`matmul.allow_tf32=False`、`float32_matmul_precision="highest"`），单图 vs 批量最大误差 3.725e-08 |
| 复算/断网 | 权重本地缓存 + `load_encoder` 纯本地加载；checkpoint sha256 与 metadata 校验一致，无任何联网调用 |

> 硬件自适应兜底：`--train-mode neck-only` 先缓存冻结骨干 768 维特征，再在 CPU/GPU 上训练 Projection Neck（含 ArcFace+SupCon、余弦退火与早停），已由 `tests/test_encoder.py` 的 `test_train_encoder_neck_only_export_and_inference` 与 `test_train_encoder_full_mode_cpu` 验证。

---

## 6. 三轨特征库与 VAL 选参

三轨特征库均按 manifest 顺序（9321 行）写入 `FEATURE_BANK_BIN`（track_id 1/2/3），并全部通过 5 项质量审计（行数、sample_id 唯一、维度、无 NaN/Inf、无零范数）：

| 轨道 | track_id | 维度 | 文件 | 大小 | 审计结果 |
| --- | ---: | ---: | --- | ---: | --- |
| traditional | 1 | 64 | [features_traditional64.bin](artifacts/features/traditional/features_traditional64.bin) | 2,442,166 B | passed；min_norm=56.343，max_norm=99.860 |
| deep_frozen | 2 | 768 | [features_deep_frozen768.bin](artifacts/features/deep_frozen/features_deep_frozen768.bin) | 28,690,102 B | passed |
| deep_trained | 3 | 256 | [features_deep_trained256.bin](artifacts/features/deep_trained/features_deep_trained256.bin) | 9,600,694 B | passed；min_norm=max_norm=1.000000（单位超球面） |

传统 64 维特征固定分组（[traditional.py](rose_detect/traditional.py)）：HSV 直方图 24 + CIE-Lab 颜色矩/病理指数 14 + 多尺度 GLCM 10 + 旋转不变 Uniform LBP 10 + Sobel/Laplacian 边缘与虫孔形态 6。

### 6.1 VAL 网格选参（246 张无增强 VAL）

- 网格：K ∈ {1,3,5,7,9,11,15} × β ∈ {0.0,0.5}，共 14 组。
- 实测：**全部 14 组均为 245/246 = 0.995935，macro-recall = 0.994118**。
- 按规格破平规则（VAL 准确率最高 → macro-recall 最高 → 较小 K → 较小 β）锁定 **K\* = 1，β\* = 0.0**。
- 完整选参表：[artifacts/validate/selection_table.csv](artifacts/validate/selection_table.csv)、[artifacts/validate/selection_table.json](artifacts/validate/selection_table.json)、标准化参数 [artifacts/validate/scaler.bin](artifacts/validate/scaler.bin)。

---

## 7. 实验一：特征轨道对照与训练增益消融（SPEC 8.1）

固定同一 `TRAIN(5×)/VAL/TEST` 划分、同一 C11 `FeatureScaler`（仅 TRAIN 拟合 Z-Score + Fisher γ=0.25 + L2）与同一 `FW-KkNN` 参数（K=1，β=0.0），唯一自变量为输入特征轨道：

| 轨道 | 特征维度 | 训练/检索库增强 | TEST 正确/参评 | 准确率 | Macro-Recall |
| --- | ---: | :---: | ---: | ---: | ---: |
| 传统特征 traditional | 64 | 5× | 450 / 490 | **91.8367%** | 0.910259 |
| 冻结预训练 ConvNeXt-Tiny deep_frozen | 768 | 5× | 481 / 490 | **98.1633%** | 0.978536 |
| 数据集微调深度度量 deep_trained | 256 | 5× | 489 / 490 | **99.7959%** | 0.997619 |
| deep_trained 仅原图检索库（无 5× 增强） | 256 | 仅原图 | 489 / 490 | **99.7959%** | 0.997619 |

逐样本翻转统计（traditional vs deep_trained，490 张）：
- 传统错 → 深度对：**40**
- 传统对 → 深度错：**1**
- 两者都对：**449**
- 两者都错：**0**

> 说明：在 VAL 选出的 K=1 下，检索库是否包含 5× 增强副本对最终 Top-1 没有改变（均为 489/490）；这是真实结果，未做任何修饰。微调 256 维相对冻结 768 维提升 +1.63 个百分点，相对传统 64 维提升 +7.96 个百分点。

- 预测 CSV / 混淆矩阵 / 翻转表：`artifacts/exp1/{traditional,deep_frozen,deep_trained,deep_trained_orig_only}/`、[exp1_accuracy_table.csv](artifacts/exp1/exp1_accuracy_table.csv)、[exp1_flip_table.csv](artifacts/exp1/exp1_flip_table.csv)
- 图：`artifacts/exp1/figures/fig_exp1_accuracy.png`、`artifacts/exp1/figures/fig_confusion_pair.png`

---

## 8. 实验二：固定深度特征下等价数据结构对比（SPEC 8.2）

固定 deep_trained 256 维特征、全量 5× 增强训练索引 `n_train=8585`、K=1、β=0.0、叶容量 16、统一距离核 `rose_l2_distance`。

> 本轮已对统一距离核 `rose_l2_distance` 做四路双精度累加优化（语义不变，等价门禁 0 差异）。优化前后的完整对照、叶容量扫描与 TTA/融合负结果见 [docs/OPTIMIZATION_REPORT.md](docs/OPTIMIZATION_REPORT.md)；优化前官方 bench 原始 JSON 归档于 [artifacts/optimization/bench_before_distance_unroll.json](artifacts/optimization/bench_before_distance_unroll.json)。

### 8.1 等价门禁（先等价、后计时）

| 检查 | 实测 |
| --- | --- |
| 三模式（Linear+Heap / BallTree+Heap / FullSort）全量 TEST | 490 / 490 样本；预测类别差异 0；Top-K 差异 0；最大距离差 **0.0**（阈值 1e-9） |
| `SampleSeqList` 顺序扫描 vs `SampleHashIndex` 哈希查找（全库 9321） | 命中 9321，失配 **0**；顺序比较 43,445,181 次，哈希比较 10,685 次 |
| `bench` 内置等价门禁 | `passed=true, samples_checked=490, differences=0, max_distance_diff=0.0` |

### 8.2 主实验：Linear+Heap vs BallTree+Heap（纯 C11 3 次重复计时取中位数）

| 指标 | Linear+Heap | BallTree+Heap | 对比 |
| --- | ---: | ---: | ---: |
| 3 次耗时 (ms) | 425.139 / 425.208 / 424.891 | 48.608 / 47.277 / 47.228 | — |
| **中位数耗时 (ms)** | **425.139** | **47.277** | **8.99× 加速** |
| 平均耗时/查询 (ms) | 0.868 | 0.0965 | 8.99× |
| 平均距离计算次数/查询 | 8585.00 | 703.36 | **减少 12.2×** |
| 总距离计算次数（490 查询） | 4,206,650 | 344,647 | — |
| 总比较次数 | 4,331,600 | 346,751 | — |
| swaps_or_moves | 8,305 | 2,939 | — |
| 球树访问结点数 / 整棵剪枝数 | 0 / 0 | 122,846 / 28,533 | 剪枝率 **23.23%** |
| 叶内 O(1) 反三角剪枝点数 | 0 | 114,293 | — |
| 预处理（scaler，全部 490 查询）中位数 | 0.114 ms | 0.114 ms | 相同预处理 |
| 建索引中位数 (`index_build_ms`) | 0（共享矩阵） | 97.46 ms | — |

- 理论解释：线性扫描每查询必然计算 8585 次 256 维欧氏距离（O(N·D)）；`MetricBallTree` 用双边环形下界 `lb = max(0, d(q,c) − r_max, r_min − d(q,c))` 与动态阈值 `τ = heap_top_dist` 整棵剪枝，并在叶内用 `|d(q,c) − r_p| > τ + 1e-12` 做 O(1) 反三角剪枝，因此平均距离计算从 8585 降到 703.36，壁钟耗时降到 11.1%。剪枝率 = 整棵剪枝结点数 / 访问结点数 = 28533 / 122846。
- 注意：绝对毫秒受机器负载影响，均按规格记录 3 次 trial 并取中位数；距离计算次数、访问/剪枝结点数等确定性计数不受负载影响，优化前后完全一致。

### 8.3 辅助实验 A：样本库索引（SeqScan vs Hash，全库 9321）

| 指标 | SeqScan | Hash |
| --- | ---: | ---: |
| 3 次耗时 (ms) | 14.914 / 14.404 / 13.919 | 0.124 / 0.089 / 0.0857 |
| **中位数耗时 (ms)** | **14.404** | **0.089**（约 162× 更快） |
| 总比较次数 | 43,445,181 | 10,685 |
| 平均比较次数/查找 | 4661.0 | 1.146 |
| 命中 / 失配 | 9321 / 0 | 9321 / 0 |
| 哈希表参数 | — | bucket_count=32768，load_factor=0.2845，collision_count=1243，max_chain_len=4 |

### 8.4 辅助实验 B：Top-K 维护（FullSort vs MaxHeap）

| 指标 | FullSort（手写归并排序） | TopKMaxHeap |
| --- | ---: | ---: |
| 3 次耗时 (ms) | 805.254 / 793.028 / 764.637 | 425.139 / 425.208 / 424.891 |
| **中位数耗时 (ms)** | **793.028** | **425.139**（约 1.87× 更快） |
| 总比较次数 | 46,900,592 | 4,331,600 |
| swaps_or_moves | 114,350,810 | 8,305 |

### 8.5 多规模趋势（N = 500 / 1500 / 4000 / 8585，其余参数固定）

| n_train | Linear 中位数 (ms) | BallTree 中位数 (ms) | Linear 距离计算 | BallTree 距离计算 | BallTree 平均距离/查询 | 球树剪枝率 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 | 23.26 | 8.08 | 245,000 | 60,214 | 122.89 | 21.12% |
| 1500 | 72.39 | 12.34 | 735,000 | 94,223 | 192.29 | 20.65% |
| 4000 | 194.93 | 21.70 | 1,960,000 | 163,092 | 332.84 | 23.04% |
| 8585 | 422.12 | 47.52 | 4,206,650 | 344,647 | 703.36 | 23.23% |

### 8.6 字节级内存口径（bytes）

| 分项 | 字节数 | 说明 |
| --- | ---: | --- |
| 共享基础空间 `shared_base_bytes` | 9,600,694 | FEATURE_BANK_BIN 全部字节（头+ids+features+labels+splits） |
| 标准化训练矩阵 `scaled_train_bytes` | 8,791,040 | 仅 TRAIN 8585×256 float32 |
| 球树元数据 `balltree_meta_bytes` | 4,571,216 | nodes + centers_pool + perm/sample_ids/labels/point_radii + 句柄 |
| 球树按叶重排特征 `balltree_reordered_feats_bytes` | 16,777,216 | 8585×256 float32 连续缓存 |
| 球树总额外 `balltree_total_extra_bytes` | 21,348,432 | 元数据 + 重排缓存 |
| 哈希索引 `hash_extra_bytes` | 411,280 | bucket_count×sizeof(ptr) + size×sizeof(HashNode) |
| 顺序表 `seq_extra_bytes` | 196,664 | capacity×sizeof(SampleRecord) + 头 |
| 纯索引元数据 `index_meta_bytes` | 13,970,200 | 球树元数据 + hash + seq + scaled_train |
| 含重排缓存索引总额外 `index_total_extra_bytes` | 30,747,416 | `index_meta_bytes + reordered_feats_bytes` |
| 查询栈/堆 `query_stack_heap_bytes` | 1,072 | K×sizeof(HeapItem)×2 + dim×sizeof(float) |

- 图 2（300 DPI 中文）：[artifacts/exp2/figures/fig2_exp2_bench.png](artifacts/exp2/figures/fig2_exp2_bench.png)（同时复制到 [artifacts/evidence/fig2_exp2_bench.png](artifacts/evidence/fig2_exp2_bench.png)）
- 完整原始 JSON：`bench.json` / `verify_equiv.json` / `exp2_summary.json`（含每次 trial、每规模、每字段原始值）。

---

## 9. 单图预测、批量评测与混淆图（SPEC 6 / 8.3）

### 9.1 单图在线预测（样例 R00005，真实 TEST 原图）

命令见 §3.2 第 7 步。实测输出（[artifacts/predict_one/pred_one.json](artifacts/predict_one/pred_one.json)）：

- 预测：**`0 黑斑病`（Black Spot）**
- `k_requested=1, k_used=1, beta=0.0, mode=balltree, feat_dim=256`
- `scores = [9474.382530067087, 0, 0, 0, 0]`；`votes = [1, 0, 0, 0, 0]`
- Top-1 近邻：`sample_id=22`，类别 0 黑斑病，距离 `0.010224860657728133`
- `ops`：`dist_calcs=420, comparisons=486, swaps_or_moves=3, nodes_visited=189, nodes_pruned=45, points_pruned_annular=246, extra_bytes=48`
- `--compare-modes`：Linear 与 BallTree 的类别、Top-K 编号、距离、score 完全一致，`"equivalence": "PASS (0 diffs)"`
- 编号化追踪：`artifacts/predict_one/trace_one.json` 共 192 步（Step 01 哈希定位 → Step 02 标准化 → Step 03..191 球树分支 → Step Final 投票结论）

### 9.2 批量评测与 5×5 混淆矩阵

- TEST 总数 **490**，正确 **489**，准确率 **0.9979591836734694**
- 行合计 `[67, 63, 142, 134, 84]`，与清单 TEST 各类数量 `[67, 63, 142, 134, 84]` 完全一致
- 对角线之和 = 67+63+142+134+83 = 489；489/490 = 0.997959…

| 真实 \ 预测 | 0 黑斑病 | 1 霜霉病 | 2 干叶 | 3 健康叶 | 4 虫孔 | 行合计 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 黑斑病 | 67 | 0 | 0 | 0 | 0 | 67 |
| 1 霜霉病 | 0 | 63 | 0 | 0 | 0 | 63 |
| 2 干叶 | 0 | 0 | 142 | 0 | 0 | 142 |
| 3 健康叶 | 0 | 0 | 0 | 134 | 0 | 134 |
| 4 虫孔 | 0 | 0 | 0 | 1 | 83 | 84 |

- 唯一误分：`sample_id=2423, display_id=R02422`，真实 4 虫孔 → 预测 3 健康叶（见 [misclassified_test.csv](artifacts/predict_batch/misclassified_test.csv)）
- `--filter-pair 4,3` 导出：[filter_pair_4_3.csv](artifacts/predict_batch/filter_pair_4_3.csv)

### 9.3 ConfusionGraph（邻接表有向带权图）

由上述 5×5 矩阵构建：[confusion_graph.json](artifacts/predict_batch/confusion_graph.json)

- `num_edges = 1`，`total_misclassified = 1`，`total_samples = 490`，`conservation_ok = true`
- 唯一边：`4 虫孔 → 3 健康叶`，权重 1
- `top_edges = [4→3(1)]`；`mutual_pairs = []`；BFS/DFS 简单路径均已导出（无环安全）。

### 9.4 在线 / 离线一致性（20 张随机 TEST，seed=42）

- 特征最大绝对误差：**3.725290298461914e-08**（要求 < 1e-5）
- 20/20：`feature_ok=true`、`pred_match=true`、`topk_match=true`
- 证据：[online_offline_consistency.json](artifacts/predict_batch/online_offline_consistency.json)

### 9.5 防路径/文件名泄露对抗测试

把 sample_id=6 的 TEST 图像字节复制到无关目录并改名为 `Insect_Hole_FAKE_Black_Spot.jpg`、`Healthy_Leaf_100pct.jpg`，分别运行 `predict-one`：
- 特征最大绝对差 **0.0**，Top-K 编号、得分、票数、预测类别完全一致（均为 `0 黑斑病`）
- 证据：[artifacts/acceptance/path_leak_rename_test.json](artifacts/acceptance/path_leak_rename_test.json)

### 9.6 图 3 单图预测复合演示图

[artifacts/predict_one/fig3_single_prediction.png](artifacts/predict_one/fig3_single_prediction.png)

---

## 10. C11 引擎实现说明（SPEC 第 5、7 章）

### 10.1 模块与冻结接口

| 模块 | 文件 | 关键函数 / 结构 |
| --- | --- | --- |
| 状态码 / 常量 / OpsCounter / SampleRecord / RoseSplit / RoseRetrievalMode | [c/include/rose_types.h](c/include/rose_types.h) | `ROSE_NUM_CLASSES=5`、`ROSE_DIST_EPS=1e-12` 等，字段与规格逐项一致 |
| 零 malloc 标签映射 | [c/src/rose_label_map.c](c/src/rose_label_map.c) | `label_en` / `label_cn` / `label_from_en`（大小写、空白归一；`Black Sport→0`；未知→-1） |
| 零 malloc 混淆矩阵 | [c/src/rose_confusion.c](c/src/rose_confusion.c) | `cm_zero/cm_add/cm_total/cm_correct/cm_accuracy/cm_export_csv/cm_filter_pair_print`，越界返回 `ROSE_ERR_INVALID_ARG` 不写内存 |
| 顺序表 | [c/src/rose_seqlist.c](c/src/rose_seqlist.c) | `SampleSeqList` 初始容量 64、倍增扩容、`class_counts_orig/aug[5]`、`sl_find_linear`、`sl_verify` |
| 监督标准化 | [c/src/rose_scaler.c](c/src/rose_scaler.c) | `rose_scaler_fit`（仅 TRAIN/TRAIN_AUG；总体 std；零方差 `inv_std=0` 输出 `z=0`；Fisher γ=0.25；L2 eps 1e-12）、`rose_scaler_transform_one`、`rose_scaler_save/load`（`ROSESCAL` v2，40 字节头） |
| 唯一距离核 | [c/src/rose_scaler.c](c/src/rose_scaler.c) | `rose_l2_distance`：double 累加平方差 + `sqrt`，递增 `ops->dist_calcs` |
| 拉链哈希 | [c/src/rose_hash.c](c/src/rose_hash.c) | `SampleHashIndex`、`RoseHashFn` 可注入、默认 SplitMix32、`hash_put/get/delete`、负载因子 >0.75 双倍 `hash_rehash`、`collision_count/max_chain_len`、`hash_dump_buckets_json` |
| 定容大根堆 | [c/src/rose_heap.c](c/src/rose_heap.c) | `HeapItem`/`TopKMaxHeap`、`heap_item_worse`（\|Δdist\|>1e-12 比距离，否则 sample_id 大者更差 → 等距保留小编号）、迭代 `heap_sift_up/down`、`heap_offer`、`heap_extract_sorted`、`heap_verify_invariant`、`heap_dump_state_json`、`merge_sort_items`、`topk_full_sort` |
| 环形边界度量球树 | [c/src/rose_balltree.c](c/src/rose_balltree.c) | `BallNode`/`MetricBallTree`、`bt_build`（质心 + 两点最远对划分）、`bt_insert`（祖先质心不变，仅更新半径/count，连续切片平移，满叶 `bt_split_leaf`）、`bt_knn_search(_traced)`（双边下界、近子优先、叶内 `|d(q,c)-r_p| > τ+1e-12` 反三角剪枝）、`bt_verify_invariants`、`bt_dump_state_json` |
| 有向带权混淆图 | [c/src/rose_graph.c](c/src/rose_graph.c) | `ConfusionGraph`、`cg_build_from_cm`、`cg_verify_conservation`、`cg_bfs_reachability`、`cg_dfs_all_simple_paths`、`cg_top_edges`、`cg_mutual_pairs`、`cg_dump_json` |
| 特征库 / 查询向量二进制 | [c/src/rose_bank.c](c/src/rose_bank.c) | `FEATURE_BANK_BIN`（64 字节头 + uint32 ids + float32 features + int8 labels + uint8 splits）、`QUERY_VEC_BIN`（16 字节头 + float32），严格校验 magic/version/dtype/track/dim/文件长度 |
| 引擎与 FW-KkNN | [c/src/rose_engine.c](c/src/rose_engine.c) | 不透明 `RoseEngine`；`rose_engine_predict_vector(engine, raw_vec, dim, k, beta, mode, result, neighbors, cap)`——参数中无路径、无真实标签；`pi_c=(N_train/(5*N_train_c))^beta`；`score=Σ pi_c/(d_r²+1e-6)`；`votes`；`dist_sum` 累加真实开方距离；三级破平：score(容差 1e-12) → dist_sum(容差 1e-12) → label id 小者 |
| 原生测试 / A–E | [c/src/rose_tests.c](c/src/rose_tests.c)、[c/src/rose_ae.c](c/src/rose_ae.c) | 34 项测试 + A–E 手算验收 + S1/S2 快照 |
| 原生 CLI | [c/cli/rose_engine_main.c](c/cli/rose_engine_main.c) | `test-ds / test-ae / fit-scaler / select-k / verify-equiv / predict-one / predict-batch / bench / trace-one / dump-vec / graph-analyze / cm-from-csv` + `version/help`；Windows `SetConsoleOutputCP(CP_UTF8)`、stdout/stdin 二进制模式保证 LF |

### 10.2 二进制协议常量

| 构件 | 格式 |
| --- | --- |
| `FEATURE_BANK_BIN` | 64 字节头：`magic[8]="ROSEFEAT"`, `version(u32)=2`, `track_id(u32)`（1=trad64,2=deep_frozen768,3=deep_trained256）, `num_samples(u32)`, `feat_dim(u32)`, `dtype(u32)=1`, `reserved[36]`；随后 `uint32 sample_ids[n]`、`float32 features[n*d]`、`int8 labels[n]`、`uint8 splits[n]`（0=TRAIN_ORIG,1=VAL,2=TEST,3=TRAIN_AUG）。无任何路径字节。 |
| `QUERY_VEC_BIN` | 16 字节头：`magic[8]="ROSEQRY1"`, `feat_dim(u32)`, `dtype(u32)=1`；随后 `float32 vec[feat_dim]`。 |
| `SCALER_BIN` | 40 字节头：`magic[8]="ROSESCAL"`, `version(u32)=2`, `feat_dim(u32)`, `eps_std(f64)`, `fisher_gamma(f64)`, `enable_fisher(u32)`, `l2_norm(u32)=1`；随后 `double mean[D]`, `double inv_std[D]`, `double fisher_weight[D]`, `uint32 train_class_counts[5]`。 |
| `METRIC_ENCODER_CKPT` | PyTorch dict：`format="ROSE_METRIC_ENCODER_V1"`, `arch="convnext_tiny"`, `state_dict`（仅 `backbone.*/top_norm.*/neck.*`）, `metadata`（含 checkpoint_sha256）。 |
| `PRED_CSV` | 严格 25 列：`sample_id,display_id,split,true_label,true_label_zh,pred_label,pred_label_zh,is_correct,k_used,beta_used,retrieval_mode,top1_neighbor_id,top1_dist,score_0..score_4,votes_0..votes_4,tie_break_level,dist_evals`。 |

### 10.3 原生测试与 A–E 验收

`rose_engine test-ds`：34/34 通过，覆盖 label_map、confusion_matrix、SampleSeqList、rose_l2_distance、FeatureScaler、SampleHashIndex、TopKMaxHeap、MetricBallTree、ConfusionGraph、FeatureBank、FW-KkNN、RoseEngine 端到端。
- 分组计数：label_map 2、confusion_matrix 2、SampleSeqList 1、distance 1、FeatureScaler 4、SampleHashIndex 4、TopKMaxHeap 4、MetricBallTree 6、ConfusionGraph 4、FeatureBank 1、FW-KkNN 4、RoseEngine 1。
- 快照：`s1_balltree_before`（7 结点）→ `s1_balltree_after_insert`（9 结点，动态插入触发满叶分裂）；`s2_heap_before` → `s2_heap_after_replace`（堆顶替换 + 下沉）。
- 边界覆盖：空训练集、全重合零展布、查询点与训练点重合、K > N 截断、球面临界点 `|d-τ|≈1e-12` 不误剪、注入常值哈希三键冲突链、链头/链中/链尾/不存在删除、双向环 DFS 防死循环、全零误分图、真实开方 `dist_sum`、三级破平。

`rose_engine test-ae --e-dist 2.0 --trace` 手算对照（查询点 (0,0)，A→E 输入，K=3，sample_id A=1001…E=1005）：

| 轮次 | 样本 | 距离 | 动作与原因 | 堆数组（操作后，按数组下标） |
| ---: | --- | ---: | --- | --- |
| 1 | A (4,0) 类 0 | 4.0 | insert：堆未满，尾插 | `[A:4.0]` |
| 2 | B (0,2) 类 1 | 2.0 | insert：堆未满，尾插 | `[A:4.0, B:2.0]` |
| 3 | C (1,0) 类 3 | 1.0 | insert：堆未满，尾插 | `[A:4.0, B:2.0, C:1.0]` |
| 4 | D (0,-1) 类 1 | 1.0 | replace：D(1.0) 替换堆顶 A(4.0) 并下沉，与更差孩子 B(2.0) 交换 | `[B:2.0, D:1.0, C:1.0]` |
| 5 | E (2,0) 类 0 | 2.0 | reject：与堆顶 B 等距且 sample_id 更大（1005>1002） | `[B:2.0, D:1.0, C:1.0]` |
| 结论 | — | — | 排序近邻 C(1003,1.0), D(1004,1.0), B(1002,2.0) → 1 类 2 票 | K=3 输出 **`1 霜霉病`**；K=1 输出 **`3 健康叶`** |

抽查变体 `--e-dist 1.5`：E(1.5) 替换 B，堆数组 `[E:1.5, D:1.0, C:1.0]`；排序近邻 C(1003,1.0), D(1004,1.0), E(1005,1.5)；三类各 1 票，距离和 0 类 1.5 / 1 类 1.0 / 3 类 1.0 → 1 与 3 平局取较小类别号 → **`1 霜霉病`**（`tie_break_level=3`）。

### 10.4 ASan + UBSan + LSan 体检（WSL gcc 15.2）

在 `-fsanitize=address,undefined -fno-omit-frame-pointer -g` 下运行 `test-ds`、`test-ae`、`verify-equiv`（全量 TEST 490）、`bench` 与 `trace-one --leaf-size 8`，五项均 exit 0，零越界、零 UB、零泄漏。完整日志：[artifacts/evidence/asan_ubsan_run.txt](artifacts/evidence/asan_ubsan_run.txt)，原始 JSON 输出在 `artifacts/evidence/asan/`。

---

## 11. 测试与验收

### 11.1 测试命令与结果

```powershell
python tests\test_data_governance.py   # Ran 12 tests ... OK (EXIT_CODE=0)
python tests\test_traditional.py       # Ran 16 tests ... OK (EXIT_CODE=0)
python tests\test_encoder.py           # TOTAL: 7 passed, 0 failed (EXIT_CODE=0)
python tests\test_plots.py             # Ran 15 tests ... OK (EXIT_CODE=0)
python tests\test_cli_smoke.py         # Ran 9 tests ... OK (EXIT_CODE=0)
python tests\test_report.py            # Ran 8 tests ... OK (EXIT_CODE=0)
python tests\test_artifacts_integrity.py  # Ran 7 tests ... OK (EXIT_CODE=0)
python tests\test_console.py           # Ran 12 tests ... OK (EXIT_CODE=0)
python tests\test_preflight.py         # Ran 10 tests ... OK (EXIT_CODE=0)
python tests\test_review_fixes.py      # Ran 36 tests ... OK (EXIT_CODE=0)
python tests\test_demo_package.py      # Ran 2 tests ... OK (EXIT_CODE=0)
python tests\test_code_level_fixes.py  # Ran 6 tests ... OK (EXIT_CODE=0)
.\build\rose_engine.exe test-ds        # 34 passed, 0 failed
.\build\rose_engine.exe test-ae --e-dist 2.0 --trace
```

共 **140** 项 Python 测试（12 + 16 + 7 + 15 + 9 + 8 + 7 + 12 + 10 + 36 + 2 + 6；实测 `python -m pytest tests -q`：140 passed, 68 subtests passed）。完整测试日志：[artifacts/logs/python_tests.log](artifacts/logs/python_tests.log)、`artifacts/logs/test_cli_smoke.log`、`artifacts/logs/test_report.log`、`artifacts/logs/test_artifacts_integrity.log`、`artifacts/logs/test_console.log`。

### 11.2 自动验收矩阵（SPEC 11.2，11/11 PASS）

运行：`python scripts\acceptance_check.py --dataset-root "<DATASET_ROOT>" --artifacts artifacts`
报告：[artifacts/acceptance/acceptance_report.json](artifacts/acceptance/acceptance_report.json)

| # | 验收项 | 结果 | 实测摘要 |
| ---: | --- | :---: | --- |
| 1 | 账目守恒、拼写兼容与仅训练集增强 | PASS | 2458 实收 / 5 排除；Black Sport 全部 label 0；VAL/TEST 增强=0；同源簇原子；5 类守恒 |
| 2 | 特征库二进制审计与清单对齐 | PASS | 3 轨均为 9321 行，dim 64/768/256，sample_id/label/split 与清单一致，5 项审计通过 |
| 3 | 深度去头与源码合规审计 | PASS | 186 键 0 违规、0 违规张量；banned imports=[]；hardcoded paths=0 |
| 4 | VAL 网格选参 | PASS | 14 组网格，K*=1，β*=0.0，VAL acc=0.995935，macro=0.994118 |
| 5 | 防信息泄露改名对抗 | PASS | 改名为 `Insect_Hole_FAKE_Black_Spot.jpg` / `Healthy_Leaf_100pct.jpg`：max feature diff=0.0，pred/Top-K/scores 全一致 |
| 6 | C11 数据结构与 A–E 单元测试 | PASS | test-ds 34/34；K=3→1 霜霉病，K=1→3，e-dist=1.5→1（level 3） |
| 7 | 实验二等价性与原生计时 | PASS | verify-equiv 490 样本 0 差异，max dist diff=0；lookup mismatch=0；3 次计时完整 |
| 8 | 混淆矩阵与混淆图闭环 | PASS | 490 样本，489 正确，准确率 0.997959；行合计 `[67,63,142,134,84]`；图边权 1=总误分 |
| 9 | 单图 / 批量一致性 ≥20 张 | PASS | 20 张，max feature diff=3.725e-08，Top-K 与预测 100% 一致 |
| 10 | 实验一特征对照与训练增益 | PASS | 4 条轨道完整；深度 256 维 99.7959% > 传统 64 维 91.8367% |
| 11 | 300 DPI 中文图非空 | PASS | 12 张 PNG（evidence 8 + exp1/exp2/predict_one），全部 ~300 DPI 且非空 |

---

## 12. 交付物清单对照（SPEC 11.3）

- [x] ISO C11 核心引擎源码（CMakeLists.txt、librosecore 13 个源文件、rose_engine 原生测试与计时程序、`build/rose_engine.exe`）
- [x] Python 数据治理与仅训练集增强、深度度量编码器微调与提取、64 维传统特征、subprocess 编排、9 子命令 CLI 与 300 DPI 可视化源码（requirements.txt 版本锁定）
- [x] 样本划分清单 CSV（含 TRAIN_AUG 映射）、异常/同源排除审计 CSV、每类 5 张共 25 张轻量演示样例集
- [x] 已永久剥离分类头的深度度量编码器权重（本地缓存可断网推理）、三轨可复现特征库与监督标准化参数 `SCALER_BIN`
- [x] 逐图预测 CSV、实验一（含训练增益消融）与实验二（主/辅对照与多规模曲线）完整记录表、双 5×5 混淆矩阵、`ConfusionGraph` 分析结果
- [x] 图 1/2/3、图 S1/S2 操作前后结构状态图、图 A1、第 4.4 节编号化步骤追踪日志、Critic 验收报告（[docs/CRITIC_REPORT.md](docs/CRITIC_REPORT.md)、[artifacts/acceptance/acceptance_report.json](artifacts/acceptance/acceptance_report.json)）
- [x] 优化与增强报告（[docs/OPTIMIZATION_REPORT.md](docs/OPTIMIZATION_REPORT.md)）、离线单文件 HTML 仪表盘（[artifacts/report/dashboard.html](artifacts/report/dashboard.html)）、9 子命令 CLI 冒烟测试（[tests/test_cli_smoke.py](tests/test_cli_smoke.py)）
- [x] 多方向联网调研与对比裁决（[docs/research/05_COMPARISON_AND_DECISIONS.md](docs/research/05_COMPARISON_AND_DECISIONS.md)）、双平台仓库外隔离成品系统（[docs/DIST_DELIVERY.md](docs/DIST_DELIVERY.md)、[artifacts/dist/dist_status.json](artifacts/dist/dist_status.json)）、AVX2 opt-in 评估（[docs/OPTIMIZATION_REPORT.md](docs/OPTIMIZATION_REPORT.md)）
- [x] 可视化操控台（[rose_detect/console.py](rose_detect/console.py)、[rose_detect/console_ui.py](rose_detect/console_ui.py)、`rose-console.cmd/.sh`、`rose-detect console`、[tests/test_console.py](tests/test_console.py)）：零命令行导入数据集、训练/评测、结果对比、单图识别、批量测试与中文检测报告导出，仓库与两套 dist 均已实测
- [x] 一键复现脚本 `scripts/reproduce_all.ps1` 与运行说明（本 README）

### 图表产物索引

| 图 | 文件 | 内容 |
| --- | --- | --- |
| 图 1 | [artifacts/evidence/fig1_system_flow.png](artifacts/evidence/fig1_system_flow.png) | 系统总体流程图（离线建库/在线单图边界、C11 进程边界） |
| 图 2 | [artifacts/evidence/fig2_exp2_bench.png](artifacts/evidence/fig2_exp2_bench.png) | 实验二综合对比（主实验/平均距离与剪枝率/辅 A/辅 B/多规模/内存） |
| 图 3 | [artifacts/evidence/fig3_single_prediction.png](artifacts/evidence/fig3_single_prediction.png) | 单图预测复合演示（原图 + 预测 + Top-K + score/votes） |
| 图 S1 | [artifacts/evidence/figS1_balltree_state.png](artifacts/evidence/figS1_balltree_state.png) | MetricBallTree 动态插入满叶分裂前后状态对比 |
| 图 S2 | [artifacts/evidence/figS2_heap_state.png](artifacts/evidence/figS2_heap_state.png) | TopKMaxHeap 满堆替换下沉与等距拒绝对照（A–E） |
| 图 A1 | [artifacts/evidence/figA1_ae_flow.png](artifacts/evidence/figA1_ae_flow.png) | KNN/大根堆带分支流程图（步骤 01–04）与 A–E 结果 |
| 实验一图 | [artifacts/evidence/fig_exp1_accuracy.png](artifacts/evidence/fig_exp1_accuracy.png) | 各特征轨道准确率/宏平均召回率 |
| 双混淆矩阵 | [artifacts/evidence/fig_confusion_pair.png](artifacts/evidence/fig_confusion_pair.png) | 传统 64 维 vs 深度微调 256 维 5×5 热力图 |
| 编号追踪 | [artifacts/evidence/trace_one.json](artifacts/evidence/trace_one.json) | sample_id=6 的 Step 01..Final 逐步追踪 |

---

## 13. 关键设计决策与偏差说明

### 13.1 同源感知哈希：pHash64 + 像素级复核（防白底玫瑰叶误链）

- 需求指定 64-bit 感知哈希（dHash/pHash），Hamming ≤ 4 并查集聚类。实际数据上我们发现：直接使用 dHash 并对全数据集单链接并查集，会把 617 张跨 5 类的不同玫瑰叶图片串成一个巨大“同源簇”（dHash 在白底叶片图上丢失细节，类间距离 ≤ 4 的假阳性被传递闭包放大），从而错误排除 510 张（20.7%）——这显然违背“同源近重复”语义。
- 改用更稳健的 **pHash64（32×32 灰度 2D DCT-II，取 8×8 低频块并对中位数二值化）**，并保留 **Hamming ≤ 4** 粗筛；对候选对追加 **32×32 RGB 像素 MAE ≤ 12.0** 复核后才 union。实测结果：2441 个同源簇，12 个多成员簇，仅 5 张因跨类近重复被 P5 排除（全部是 Insect Hole vs Healthy Leaf），无大规模错误链。该阈值与原因记录在 `accounting.json` 的 `homology_criteria` 中。
- 同源簇在 `7:1:2` 划分中作为原子单元整体归入同一集合，验收测试已断言无同源簇跨集合拆分。

### 13.2 推理精度：关闭 TF32 保证单图/批量一致性

- 初版在 GPU 默认 TF32 下，`predict-one`（batch=1）与 `predict-batch`（batch=64）的最大特征差为 6.79e-05，超过规格 1e-05。定位为 cuDNN TF32 卷积的精度差异；在推理路径统一关闭 TF32（并重提三轨深度特征库）后，20 张抽检最大差降为 **3.725e-08**，满足要求。训练阶段不受影响。

### 13.3 K*=1，β*=0.0

- 这是按规格选参规则如实得到的结论：14 组 `(K, β)` 在 VAL 上均为 245/246，规则规定平局取较小 K，再取较小 β。因此最终配置 K=1。类均衡先验 β、平方反距离核、三级破平仍在 C11 单元测试（`Fw-KkNN` 4 项）、A–E 等权投票与合成端到端测试中完整覆盖；切换到 K>1 只需改 `--k/--beta` 即走同一代码路径。
- 同理，`deep_trained_orig_only`（仅原图检索库）在 K=1 下与 5× 增强库准确率相同（489/490），如实报告，未做任何选择性展示。

### 13.4 数据与演示包体积

- 原数据集约 3.56 GB，未纳入仓库。提交的 25 张演示样例缩放为 512×512 JPEG（0.96 MB），深度特征库、标准化参数与去头编码器权重均为紧凑离线产物（总 artifacts 约 175 MB，其中权重 108 MB、离线报告约 11 MB）。

---

## 14. 已知限制

1. **仅一个 TEST 误分样本**：sample_id=2423（虫孔）被预测为健康叶；未对该图做进一步病斑可视化归因（系统任务不要求像素级定位/分割）。
2. **external-split 分支**：已实现并通过合成单测（合法清单、缺行、同源拆散报错），但本次真实数据使用默认 7:1:2 seed=42 分层划分。
3. **TRAIN_AUG 图像不单独落盘**：由 `rel_image_key + aug_tag` 确定性在内存生成（同一函数用于传统/深度特征提取与训练预加载），避免额外数 GB 磁盘开销；清单中的增强行可完全复现。
4. **GPU 全微调耗时约 15.3 分钟**（RTX 5070，14 轮），CPU `neck-only` 兜底路径已实现并通过测试，但本次主模型使用 GPU `full` 模式训练。
5. **C 引擎计时为单线程纯 C11 执行**：不同机器/负载下绝对毫秒会有波动，故均记录 3 次试验与中位数，且等价性在计时前单独门禁。
6. **叶容量**：SPEC 默认 16；实测 leaf=64 在本次扫描中最快（43.20 ms vs 47.65 ms），但会增加平均距离计算（740.70 vs 703.36），因此保留默认 16，可用 `--leaf-size 64` 显式切换（`bench` / `exp2-structures` / `predict-one` 均支持）。TTA 4 种变体全部 489/490；跨轨融合在 w=0.0（纯冻结 768 维）为 481/490，w=0.1/0.2/0.3/0.5/1.0 均为 489/490——均未超过单视角 256 维基线 489/490，详见 [docs/OPTIMIZATION_REPORT.md](docs/OPTIMIZATION_REPORT.md)。
7. **AVX2 距离核为显式 opt-in**：SPEC 第 260 行要求纯 ISO C11 标准库实现，因此默认构建不编译 `<immintrin.h>` 分支（默认二进制为纯 C11 标量核，425.139 / 47.277 ms）；仅当显式传 `-DROSE_ENABLE_AVX2_KERNEL=1` 时才启用 AVX2（Windows 201.425 / 29.253 ms；WSL 164.445 / 23.291 ms，均 490 TEST 0 差异、确定性计数不变）。证据见 [docs/OPTIMIZATION_REPORT.md](docs/OPTIMIZATION_REPORT.md) §2.3。
8. **两套成品系统在仓库外**：Windows dist 位于 `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win`，WSL dist 位于 `/home/chy/rose-detect-dist-linux`；二者各自完成 full GPU 训练与全部测试，但属于不同运行环境（torch 2.11.0+cu128 vs 2.16.0+cu132），WSL 单图 Top-1 近邻 ID 与 Windows 不同（测试集准确率同为 489/490）。详见 [docs/DIST_DELIVERY.md](docs/DIST_DELIVERY.md)。

9. **数据集/成品位于 OneDrive 等云同步目录时会显著变慢**：数据预处理需逐张读取原图并计算 SHA-256/pHash，云占位文件按需下载会拖慢数倍（旧版因全程无输出而表现为“卡死十小时”）。新版已提供 7 阶段进度输出与 60 秒静默心跳；仍建议把数据集与 dist 放在本地磁盘。
10. **封闭集 5 类分类**：模型只在 5 类玫瑰叶病害上训练，拒识仅按 VAL 95 分位标定的 top-1 距离阈值触发（`artifacts/validate/reject_thresholds.json`），界面展示的是近邻距离 softmax 相对置信度而非概率；非目标图片不保证全部拒识。

---

## 15. v1.1.0 修复摘要（用户反馈 + 评审问题清单）

### 15.1 用户反馈三项（均含根因）

| 反馈 | 根因（旧版） | 修复（v1.1.0） |
| --- | --- | --- |
| 强制使用 GPU 没效果，CPU 也几乎没占用 | ① 单图/批量预测硬编码 `--device auto`，不跟随强制选择；② 训练卡在步骤 1 时 GPU/CPU 都轮不到；③ 导入数据集会覆盖 state 丢失设备偏好 | 设备偏好持久化且合并写入；一键训练/提取/单图/批量/quick_evaluate 全链路传 `--device`；`resolve_device("cuda")` 不可用时直接报错（不静默回退 CPU）；训练日志打印实际设备与显存 |
| 一键完整训练卡在 [步骤 1/10] 数据预处理十小时无动静 | `prepare_data` 旧版全程零输出（单线程逐张读图 + SHA-256/pHash），在 OneDrive 同步目录下极慢；JobManager 无输出可显示 | 7 阶段 stderr 进度（每 250 张扫描/500 同源扫描一行，stderr 合并进日志）；JobManager 每 60 秒静默心跳（含已运行秒数与 pid）；界面不再“看起来死了” |
| 使用前自检环境，缺失时给出安装命令并阻止使用 | 旧版仅检查文件存在 | `preflight` 三档：`runtime`（缺 numpy/pillow/torch/torchvision/引擎 → 退出码 3 并打印可复制安装命令）、`build`（缺 gcc/cmake/make → 阻断源码构建）、`browse`（仅要求 Python，控制台可浏览但禁用识别/训练并显示安装命令）；`build.ps1`/`build.sh`/`build_dist.py` 均已接入 build 档门禁 |

### 15.2 评审清单 P0–P3 对照

| 编号 | 修复 | 主要位置 |
| --- | --- | --- |
| P0-1 | 权重校验（LFS 指针 / <10MB 损坏 / SHA-256 不匹配均判未就绪并给修复命令） | `console.py: inspect_checkpoint_file / model_info / _require_model` |
| P0-2 | 变体目录白名单：Augmented/Precessed 永不作为原图根；ZIP 导入仅接受 Original 目录并显式报错 | `data_governance.resolve_original_root`、`console.import_dataset_zip_file` |
| P0-3 | requirements 拆分：common / cpu / cu128；默认 requirements.txt 为 PyPI 可装 CPU 版（torch 2.16.0 / torchvision 0.29.2 已核对 PyPI 存在） | `requirements*.txt`、README §3 |
| P1-1 | Host/Origin/Sec-Fetch-Site 三重校验（CSRF / DNS rebinding），JSON 接口强制 Content-Type: application/json | `console.py _guard / _read_json_body` |
| P1-2 | 上传 2GB 上限、解压 4GB 实际字节记账（流式计数，防伪造头 zip bomb）、6 万文件上限、磁盘余量 3× 检查、上传目录占用展示与一键清理、变体子树解压后即删、保留最近 2 份 | `console.py safe_extract_zip / _read_body / import_dataset_zip_file / clean_uploads` |
| P1-3 | 拒识：VAL 95 分位 top-1 距离阈值 `tau_abs`（`artifacts/validate/reject_thresholds.json`）+ 距离 softmax 相对置信度展示；标定脚本 `scripts/calibrate_reject_thresholds.py` | `predict.py assess_rejection / softmax_confidence` |
| P1-4 | 准确率来源标注：predict_batch.json 记录 manifest_sha256/host/generated_at，状态页区分“本机现场评测 / 历史产物” | `console.py _accuracy_source`、`predict.py predict_batch` |
| P2-1 | `.gitignore` 已忽略 console_uploads / console_outputs / console_state | `.gitignore` |
| P2-2 | 生成端不再向 `latest_report.json` 写绝对路径；读取端兼容旧记录并回退到 `reports_dir/name` | `console.py generate_report / _normalize_report_meta` |
| P2-3 | preflight 三档；缺 torch 时控制台仍可浏览，仅禁用识别/训练入口；CLI 层放行 console 命令 | `preflight.py`、`cli.py`、`console.py console_main` |
| P2-4 | 单图识别增加实时耗时提示与设备透传（仍为同步子进程，避免改动现有接口契约） | `console_ui.py predictUploadedFile / predictSample` |
| P2-5 | 报告内联图降采样 800px / JPEG q85、保留最近 5 份、latest 用硬链接/拷贝而非重复渲染 | `console.py REPORT_IMAGE_MAX_SIZE / REPORT_KEEP_LATEST` |
| P3-1 | 训练前显存预检：full 模式显存不足直接报错并给出 neck-only / 降 batch / CPU 建议 | `encoder.py estimate_vram_gb / check_vram` |
| P3-2 | 前端 500 错误脱敏（屏蔽本机家目录路径、截断 800 字） | `console.py _sanitize_error_text` |
| P3-3 | 非回环绑定启动时打印无鉴权警告；`_guard` 对非环回 bind 仅放行 localhost/IP 字面量 | `console.py console_main / _guard`、`cli.py` |
| P3-4 | 前端插值统一 `esc()`、CSP 与 X-Frame-Options/Referrer-Policy 头 | `console_ui.py`、`console.py` |

---

## 16. v1.2.0 对比改进摘要（对标 MSZ047/datastructure）

对比对象与证据详见 [docs/COMPARISON_REPORT.md](docs/COMPARISON_REPORT.md)。结论：本项目在引擎能力（14 子命令覆盖对方全部）、工程化（离线控制台 + 环境预检三档 + 双端 dist）与测试验收上已强于对方；差距集中在交付物形态，本轮补齐：

| 改进 | 交付物 | 验证 |
| --- | --- | --- |
| Windows 免编译演示包（零依赖，对标 `rose_demo_win64.zip`） | `scripts/build_demo_package.py` → `artifacts/release/packages/rose-demo-win64-<ver>.zip`：`rose_engine.exe` + 256 维特征库 + scaler + 3 个 TEST 查询向量（`ROSEQRY1`）+ `01_test_ds.bat`~`06_graph_analyze.bat` + `使用说明_看这里.txt` + `SHA256SUMS.txt` | 解压后 6 个 bat 全部 `EXIT_CODE=0`（test-ds 34/34、predict-batch 489/490、predict-one 黑斑病、verify-equiv 0 differences、graph-analyze 守恒 ok）；`tests/test_demo_package.py` 2 项通过 |
| 答辩必背与现场改参指南 | `docs/DEFENSE_QA_GUIDE.md`（16 题 + 现场命令 + 40 分钟流程 + 数据绑定） | 数字绑定 `artifacts/` 真实产物 |
| 答辩 PPT 大纲 | `docs/PPT_OUTLINE.md`（10 页 + 演示清单 + 数据绑定 + 备份检查表） | 同上 |
| 正式交付主线说明 | `docs/MAINLINE.md`（权威/辅助目录、子命令、发布校验、版本约定） | 与目录结构一致 |
| 对比报告 | `docs/COMPARISON_REPORT.md`（源码 + release 资产逐项对比、改进落地、未采纳理由） | 证据可复核 |
| 实验报告更新 | `docs/COURSE_DESIGN_REPORT.md` 新增 7.6 节；重新生成 `COURSE_DESIGN_REPORT.docx`；重建 `artifacts/report/dashboard.html` | `build_course_report_docx.py` / `build_report.py` 执行成功 |

发布：PR #5 + Release `v1.2.0-course`（含 `rose-release-1.2.0-win-x64.zip`、`rose-release-1.2.0-linux-x64.tar.gz` 与 `rose-demo-win64-1.2.0.zip`）。

---

## 17. v1.3.0 代码级对比改进摘要（算法/框架/实现细节）

对比对象与逐项 `文件:行号` 证据见 [docs/CODE_LEVEL_COMPARISON.md](docs/CODE_LEVEL_COMPARISON.md)。本轮不看子命令数量，直接读双方源码，发现并修复的代码级差距：

| 差距（对方做法 → 我方旧实现） | 本轮修复 | 验证 |
| --- | --- | --- |
| CLI 数字解析：对方 `parse_u32_strict` 逐字符数字校验；我方 `strtoul/strtod` 接受前导空白、`+`、十六进制浮点 | `parse_u32` / `parse_int` / `parse_double_str` 改为严格解析（显式溢出检查） | `tests/test_code_level_fixes.py`；`--k ' 1'`、`--beta 0x1p0` 均被拒 |
| CSV 列表解析：我方 `strtok` 会吞掉空项（`1,,3` → `[1,3]`）并静默截断超额项 | `split_csv_u32/double` 改为显式逗号扫描：空项/超长/超额一律报错；`verify-equiv --modes` 同 | `--ks '1,,3'`、`--modes 'linear,,balltree'` 被拒 |
| 溢出保护：对方 `data_io.c` 与 `hash_table.c` 有 `SIZE_MAX` 守卫；我方特征库期望大小直接相乘、`hash_init` 未守卫、桶数倍增可能溢出 | `rose_bank.c` uint64 溢出守卫；`rose_hash.c hash_init` 分配守卫；`rose_engine.c` 桶数倍增守卫 | WSL CMake Release/ASan ctest 4/4 |
| 分配失败：我方 `verify-equiv` 的 `calloc` 未判空 | 全部检查并清理返回 `ROSE_ERR_OUT_OF_MEMORY` | 同上 |
| 工具能力：对方有 `cm-from-csv`（预测 CSV 重建混淆矩阵）；我方缺 | 新增 `rose_cm_csv` C 模块与 `cm-from-csv` 子命令（严格表头列名解析、坏行计数、误分 CSV、筛对 JSON；坏行存在时 exit 3） | 真实 predict-batch 输出：490/489/99.7959%，筛对 (4,3) → `[2423]`；`test_rose_cm_csv` ctest |
| 框架：对方 CMake 有 CTest 5 目标 + Ubuntu/Windows CI；我方无 ctest、无 CI | `CMakeLists.txt` 新增 `include(CTest)` + 4 个 ctest 目标（version / test-ds / test-ae / cm_csv）；新增 `c/tests/test_rose_cm_csv.c` 独立单测；新增 `.github/workflows/ci.yml`（Ubuntu Release + ASan 两套 CMake/CTest） | WSL 实跑两套构建 ctest 均 4/4；Windows `build.ps1` 编译成功 |

新增子命令：`cm-from-csv --pred-csv <CSV> --cm-out <CSV> [--mis-out <CSV>] [--filter-pair u,v]`；引擎子命令总数 14 → **15**。

发布：PR #6 + Release `v1.3.0-course`（含 `rose-release-1.3.0-win-x64.zip`、`rose-release-1.3.0-linux-x64.tar.gz` 与 `rose-demo-win64-1.3.0.zip`）。

