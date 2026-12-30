# 成品系统交付报告（仓库外独立构建：Windows + WSL Linux）

> 目标：在**仓库源码目录之外**分别编译并运行两套成品系统，使用 `C:\Users\13998\OneDrive\Desktop\选题3-数据集` 完成真实训练、测试与验收，确保验收时既有源码仓库，又有可直接运行的 Windows 成品与 WSL Linux 成品。
>
> 生成时间：2026-12-29（Asia/Shanghai）
> 结构化状态：[../artifacts/dist/dist_status.json](../artifacts/dist/dist_status.json)
> 仓库官方验收：[../artifacts/acceptance/acceptance_report.json](../artifacts/acceptance/acceptance_report.json)（11/11 PASS）

## 0. 结论速览

| 成品系统 | 位置（仓库外） | 运行时 | C11 引擎 | 全流程训练+测试 | 自动验收 |
| --- | --- | --- | --- | --- | --- |
| **Windows** | `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win` | Python 3.12.14 + torch 2.11.0+cu128（CUDA: RTX 5070 Ti Laptop GPU） | `engine\rose_engine.exe`，251,258 bytes，SHA-256 `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d` | 9/9 步骤 exit 0；TEST **489/490 = 0.9979591836734694** | **11/11 PASS**（2026-12-29 05:59:34；2026-12-30 换装修复引擎后自检与单图识别复测通过） |
| **WSL Linux** | `/home/chy/rose-detect-dist-linux` | Python 3.13.7 + torch 2.16.0+cu132（CUDA: RTX 5070 Ti Laptop GPU） | `engine/rose_engine`，169,024 bytes，SHA-256 `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1` | 9/9 步骤 exit 0；TEST **489/490 = 0.9979591836734694** | **11/11 PASS**（2026-12-29 06:22:37；2026-12-30 换装修复引擎） |

两套成品均通过 `python -I bootstrap.py` 启动，`bootstrap.py` 强制 `ROSE_ENGINE` 指向各自 dist 的引擎，并在导入前后断言所有 `rose_detect*` 模块都来自各自 dist 的 `app/`；运行时不从源码仓库导入任何 `.py`。

> 更新（2026-12-30）：修复 Windows 非管理员环境下 MinGW `tmpfile()` 写 `C:\` 根目录导致 `test-ds` exit 2 / `trace-one` `ROSE_ERR_OUT_OF_MEMORY` 的问题（见 [ISSUE_WIN_TMPFILE_FIX.md](ISSUE_WIN_TMPFILE_FIX.md)），并已替换两套 dist 的引擎、重写 `dist_manifest.json` 与 `artifacts/dist/dist_status.json`。本文下方引用的历史构建日志 JSON 为 2026-12-29 原始构建输出，其中的旧哈希仅作历史记录；当前哈希以上表、`dist_manifest.json` 与 `artifacts/dist/dist_status.json` 为准。

---

## 1. 隔离架构

由 [../scripts/build_dist.py](../scripts/build_dist.py) 生成（Windows / Linux 通用）：

| 组件 | Windows 成品 | WSL Linux 成品 |
| --- | --- | --- |
| dist 根目录 | `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win` | `/home/chy/rose-detect-dist-linux` |
| 编译后 C11 引擎 | `engine\rose_engine.exe`（MinGW gcc 8.1.0，`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`，默认纯 C11 标量核） | `engine/rose_engine`（GCC 15.2.0，同一组严格 flags，默认纯 C11 标量核） |
| Python 包副本 | `app\rose_detect\` + `app\rose_detect-1.0.0.dist-info\METADATA`（19 个文件：18 个 `.py` + `METADATA`，含 `preflight.py`） | `app/rose_detect/` + `app/rose_detect-1.0.0.dist-info/METADATA`（19 个文件：18 个 `.py` + `METADATA`，含 `preflight.py`） |
| 隔离启动器 | `rose-detect.cmd` → `"%~dp0.venv\Scripts\python.exe" -I "%~dp0bootstrap.py" %*`；`rose-console.cmd` → 同上追加 `console %*`（可视化操控台） | `rose-detect.sh` → `exec "$DIR/.venv/bin/python" -I "$DIR/bootstrap.py" "$@"`；`rose-console.sh` → 同上追加 `console "$@"`（可视化操控台） |
| 隔离引导 | `bootstrap.py`：`sys.path.insert(0, app)`；读取 `dist_manifest.json` 删除 `source_repo` 路径；强制 `os.environ["ROSE_ENGINE"]` 为 dist 引擎；设置 `TORCH_HOME` / `MPLCONFIGDIR` 到 dist `cache/`；导入 `rose_detect` 与 `rose_detect.cli` 前后两次断言所有 `rose_detect*` 模块 `__file__` 位于 dist 内 | 同左 |
| venv 兜底隔离 | `.venv\Lib\site-packages\sitecustomize.py`（由 `scripts/build_dist.py` 生成）：即使直接运行裸 `.venv\Scripts\python.exe -I`，也会在 site 初始化时把 dist `app` 置顶并移除宿主 editable finder；实测 `rose_detect.__file__` 位于 dist、`under_repo=False` | `.venv/lib/python3.13/site-packages/sitecustomize.py` 同左；实测 `rose_detect.__file__` 位于 dist |
| 离线预训练权重缓存 | `cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth`（114,419,221 bytes，SHA-256 `983f1562536e84ff750a1576fb08e54de751dbf2e17c0d8a4a13704341fdcd3d`） | `cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth`（同一官方权重副本） |
| 构建清单 | `dist_manifest.json`（5,789 bytes）：平台、源仓库、引擎 SHA-256、19 个包文件 SHA-256、launcher/console_launcher、自检结果（含 `console --help`） | `dist_manifest.json`（5,569 bytes）：同字段 |
| 运行时依赖 | dist 内 `.venv`（`--system-site-packages`，11.4 MB）继承本机全局 torch 2.11.0+cu128 / torchvision 0.26.0+cu128 / numpy 2.3.5 / matplotlib 3.11.2 等 | dist 内独立 `.venv`（约 6.0 GB）：torch 2.16.0+cu132、torchvision 0.29.2+cu132、matplotlib 3.11.2、numpy 2.6.0、Pillow 13.0.0、scipy 1.18.1、pandas 3.1.2、scikit-image 0.26.0 |

隔离自检（两套 dist 均通过）：`engine version` 返回 `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}`，`engine test-ds` 返回 `{"total":34,"passed":34,"failed":0}`，`<launcher> --version` 返回 `rose-detect 1.0.0`。

---

## 2. 构建命令（真实运行）

> 注：以下两段是首次完整编译构建时的原始输出（当时包文件为 16 个，尚未包含操控台）；加入操控台后的最终增量重建输出见本节末尾“2026-12-29 13:05 增量重建”。

Windows（实际在仓库目录执行，输出到仓库外）：

```powershell
python scripts\build_dist.py --dist-dir "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win" `
  --runtime-python "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\.venv\Scripts\python.exe" `
  --pretrained-cache "C:\Users\13998\.cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth"
```

真实输出（[../artifacts/logs/build_dist_win.log](../artifacts/logs/build_dist_win.log)）：

```text
[build_dist] repo=C:\Users\13998\OneDrive\Desktop\123
[build_dist] dist=C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win
[build_dist] runtime_python=C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\.venv\Scripts\python.exe
[build_dist] compiled C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe (exit 0)
[build_dist] copied package: 16 files
[build_dist] copied pretrained weights: C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth
[build_dist] self-check passed: True
[build_dist] wrote C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\dist_manifest.json (6417 bytes)
{"ok": true, "dist_dir": "C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win", "engine": "C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win\\engine\\rose_engine.exe", "engine_sha256": "84437b5997617723008c1066da429efde7c44750ce7a588e2e2d6dcd2a7cd662", "package_files": 16, "self_checks_passed": true, "manifest": "C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win\\dist_manifest.json"}
```

WSL Linux（在 `/mnt/c/Users/13998/OneDrive/Desktop/123` 下用 `python3` 执行）：

```bash
python3 scripts/build_dist.py --dist-dir "/home/chy/rose-detect-dist-linux" \
  --runtime-python "/home/chy/rose-detect-dist-linux/.venv/bin/python" \
  --pretrained-cache "/mnt/c/Users/13998/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth"
```

真实输出（[../artifacts/logs/build_dist_wsl.log](../artifacts/logs/build_dist_wsl.log)）：

```text
[build_dist] repo=/mnt/c/Users/13998/OneDrive/Desktop/123
[build_dist] dist=/home/chy/rose-detect-dist-linux
[build_dist] runtime_python=/home/chy/rose-detect-dist-linux/.venv/bin/python
[build_dist] compiled /home/chy/rose-detect-dist-linux/engine/rose_engine (exit 0)
[build_dist] copied package: 16 files
[build_dist] copied pretrained weights: /home/chy/rose-detect-dist-linux/cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth
[build_dist] self-check passed: True
[build_dist] wrote /home/chy/rose-detect-dist-linux/dist_manifest.json (6111 bytes)
{"ok": true, "dist_dir": "/home/chy/rose-detect-dist-linux", "engine": "/home/chy/rose-detect-dist-linux/engine/rose_engine", "engine_sha256": "1729cafad56d483fa753d0ad9e104c7d3296dd04aa7906b54c64441a64593ed0", "package_files": 16, "self_checks_passed": true, "manifest": "/home/chy/rose-detect-dist-linux/dist_manifest.json"}
```

> 说明：WSL 环境原有 `/home/chy/pwnenv` 中 `torch` 为 2.15.0+cpu、缺少 `torchvision`，且存在同名的 `triton` 二进制分析包；为保证 Linux 成品能完成 GPU 全流程训练，dist 内建立了独立 `.venv`（`torch 2.16.0+cu132` + `torchvision 0.29.2+cu132`，经 WSL 的 `libcuda` 实测 `torch.cuda.is_available() == True`，设备 `NVIDIA GeForce RTX 5070 Ti Laptop GPU`）。这属于运行环境准备，不修改仓库或系统全局环境。

> **2026-12-29 13:05 增量重建（加入可视化操控台）**：使用 `--skip-compile` 复用两个已验证的引擎二进制（SHA-256 不变），重新复制 18 个包文件、生成 `rose-console.cmd`/`rose-console.sh` 并更新 manifest。真实输出：
>
> ```text
> [build_dist] reused C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe (exit 0)
> [build_dist] copied package: 18 files
> [build_dist] sitecustomize: C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\.venv\Lib\site-packages\sitecustomize.py
> [build_dist] copied pretrained weights: C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth
> [build_dist] self-check passed: True
> [build_dist] wrote C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\dist_manifest.json (5503 bytes)
> {"ok": true, "dist_dir": "C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win", "engine": "C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win\\engine\\rose_engine.exe", "engine_sha256": "84437b5997617723008c1066da429efde7c44750ce7a588e2e2d6dcd2a7cd662", "package_files": 18, "launcher": "C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win\\rose-detect.cmd", "console_launcher": "C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win\\rose-console.cmd", "self_checks_passed": true, "manifest": "C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win\\dist_manifest.json"}
> ```
>
> ```text
> [build_dist] reused /home/chy/rose-detect-dist-linux/engine/rose_engine (exit 0)
> [build_dist] copied package: 18 files
> [build_dist] sitecustomize: /home/chy/rose-detect-dist-linux/.venv/lib/python3.13/site-packages/sitecustomize.py
> [build_dist] copied pretrained weights: /home/chy/rose-detect-dist-linux/cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth
> [build_dist] self-check passed: True
> [build_dist] wrote /home/chy/rose-detect-dist-linux/dist_manifest.json (5283 bytes)
> {"ok": true, "dist_dir": "/home/chy/rose-detect-dist-linux", "engine": "/home/chy/rose-detect-dist-linux/engine/rose_engine", "engine_sha256": "1729cafad56d483fa753d0ad9e104c7d3296dd04aa7906b54c64441a64593ed0", "package_files": 18, "launcher": "/home/chy/rose-detect-dist-linux/rose-detect.sh", "console_launcher": "/home/chy/rose-detect-dist-linux/rose-console.sh", "self_checks_passed": true, "manifest": "/home/chy/rose-detect-dist-linux/dist_manifest.json"}
> ```

---

## 3. 仓库外全流程训练与测试

两套成品均使用同一份 [../scripts/run_dist_pipeline.py](../scripts/run_dist_pipeline.py) 驱动，每步真实调用 `runtime_python -I bootstrap.py <subcommand> ...`，所有输出写入 `<dist>/run/artifacts/`，不覆盖源码仓库 `artifacts/`。

### 3.1 Windows 成品

真实命令（[../artifacts/logs/dist_win_pipeline.log](../artifacts/logs/dist_win_pipeline.log)）：

```powershell
python -u scripts\run_dist_pipeline.py --dist-dir "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win" `
  --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" `
  --device cuda --train-mode full --epochs-warmup 5 --epochs-finetune 25 --batch-size 32 --seed 42
```

真实输出末行：

```text
{"ok": true, "passed": true, "pipeline_summary": "C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win\\run\\pipeline_summary.json", "test_accuracy": 0.9979591836734694, "predict_batch_correct": 489, "predict_batch_total": 490, "exp2_linear_ms": 470.70549999922514, "exp2_balltree_ms": 52.491899996995926}
```

各步骤真实耗时与退出码（`C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\pipeline_summary.json`）：

| 步骤 | 命令 | exit | 耗时 (s) | 关键实测结果 |
| ---: | --- | ---: | ---: | --- |
| 1 | `prepare-data` | 0 | 282.698 | 2458 实收 / 5 排除 / TRAIN_ORIG 1717 / VAL 246 / TEST 490 / TRAIN_AUG 6868 / manifest 9321；`val_aug_count=0`、`test_aug_count=0` |
| 2 | `train-encoder` | 0 | 794.186 | `full` GPU 模式；best epoch **8**；`best_val_acc=0.9959349632263184`；`best_val_margin_ratio=1154.974109020147`；`num_params_total=28346208`；`train_rows=8585`、`val_rows=246`、`test_rows_excluded_from_training=490`；186 键去头审计通过 |
| 3 | `extract-features --track all` | 0 | 313.281 | 三轨特征库 n=9321，dim=64/768/256 |
| 4 | `validate` | 0 | 0.837 | `K*=1, beta*=0.0`；VAL acc `0.9959349593495935`，macro-recall `0.9941176470588236` |
| 5 | `exp1-features` | 0 | 4.669 | traditional 450/490=0.918367；deep_frozen 481/490=0.981633；deep_trained 489/490=0.997959；deep_trained_orig_only 489/490=0.997959 |
| 6 | `exp2-structures` | 0 | 12.294 | Linear 470.705 ms vs BallTree 52.492 ms（8.97×）；平均距离 8585 → 703.36；剪枝率 0.232266；三模式等价门禁 490 样本 0 差异、max_dist_diff 0.0 |
| 7 | `predict-one` | 0 | 7.939 | `0 黑斑病`；Top-1 sample_id=22，dist=0.010224860657728131；`--compare-modes` = `PASS (0 diffs)` |
| 8 | `predict-batch` | 0 | 12.972 | TEST **489/490 = 0.9979591836734694**；混淆矩阵 `[[67,0,0,0,0],[0,63,0,0,0],[0,0,142,0,0],[0,0,0,134,0],[0,0,0,1,83]]`；行合计 `[67,63,142,134,84]` |
| 9 | `export-evidence` | 0 | 8.492 | test-ds 34/34；test-ae K=3→霜霉病、K=1→3、e-dist=1.5→1；追踪 202 步；去头审计 passed；源码合规 passed；15 个证据文件 |

- 产物规模：`pipeline_summary.json` 统计口径（`acceptance_check.py` 写入 `acceptance/` 之前）为 29 个 JSON、22 个 CSV，合计 169,810,390 bytes；验收完成后 `run/artifacts/` 实际为 103 个文件、33 个 JSON、22 个 CSV，合计 169,834,781 bytes（多出的 4 个 JSON 为 `acceptance/acceptance_report.json`、`head_strip_static_audit.json`、`path_leak_rename_test.json`、`source_compliance_audit.json`）。
- 自动验收：`python scripts\acceptance_check.py --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" --artifacts "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts"`（并设 `ROSE_ENGINE` 指向 Windows dist 引擎）→ 末行 `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}`，完整日志 [../artifacts/logs/dist_win_acceptance.log](../artifacts/logs/dist_win_acceptance.log)。

### 3.2 WSL Linux 成品

真实命令（[../artifacts/logs/dist_wsl_pipeline.log](../artifacts/logs/dist_wsl_pipeline.log)）：

```bash
cd "/mnt/c/Users/13998/OneDrive/Desktop/123"
python3 -u scripts/run_dist_pipeline.py --dist-dir /home/chy/rose-detect-dist-linux \
  --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集" \
  --device cuda --train-mode full --epochs-warmup 5 --epochs-finetune 25 --batch-size 32 --seed 42
```

真实输出末行：

```text
{"ok": true, "passed": true, "pipeline_summary": "/home/chy/rose-detect-dist-linux/run/pipeline_summary.json", "test_accuracy": 0.9979591836734694, "predict_batch_correct": 489, "predict_batch_total": 490, "exp2_linear_ms": 479.1417970000766, "exp2_balltree_ms": 36.793414999963716}
```

各步骤真实耗时与退出码（`/home/chy/rose-detect-dist-linux/run/pipeline_summary.json`）：

| 步骤 | 命令 | exit | 耗时 (s) | 关键实测结果 |
| ---: | --- | ---: | ---: | --- |
| 1 | `prepare-data` | 0 | 260.746 | 2458 实收 / 5 排除 / TRAIN_ORIG 1717 / VAL 246 / TEST 490 / TRAIN_AUG 6868 / manifest 9321；`val_aug_count=0`、`test_aug_count=0` |
| 2 | `train-encoder` | 0 | 691.233 | `full` GPU 模式（torch 2.16.0+cu132）；best epoch **7**；`best_val_acc=0.9959349632263184`；`best_val_margin_ratio=659.4455657163318`；`num_params_total=28346208`；`train_rows=8585`、`val_rows=246`、`test_rows_excluded_from_training=490`；186 键去头审计通过 |
| 3 | `extract-features --track all` | 0 | 304.390 | 三轨特征库 n=9321，dim=64/768/256 |
| 4 | `validate` | 0 | 0.823 | `K*=1, beta*=0.0`；VAL acc `0.9959349593495935`，macro-recall `0.99375` |
| 5 | `exp1-features` | 0 | 4.786 | traditional 450/490=0.918367；deep_frozen 481/490=0.981633；deep_trained 489/490=0.997959；deep_trained_orig_only 489/490=0.997959 |
| 6 | `exp2-structures` | 0 | 12.004 | Linear 479.142 ms vs BallTree 36.793 ms（13.02×）；平均距离 8585 → 509.94；剪枝率 0.261921；三模式等价门禁 490 样本 0 差异、max_dist_diff 0.0 |
| 7 | `predict-one` | 0 | 9.754 | `0 黑斑病`；Top-1 sample_id=289，dist=0.012523144805518454；`--compare-modes` = `PASS (0 diffs)` |
| 8 | `predict-batch` | 0 | 13.024 | TEST **489/490 = 0.9979591836734694**；混淆矩阵与行合计 `[67,63,142,134,84]` 同仓库结果 |
| 9 | `export-evidence` | 0 | 10.566 | test-ds 34/34；test-ae A–E 一致；追踪 184 步；去头审计 passed；源码合规 passed；15 个证据文件 |

- 产物规模：`pipeline_summary.json` 统计口径（`acceptance_check.py` 写入 `acceptance/` 之前）为 29 个 JSON、22 个 CSV，合计 168,908,683 bytes；验收完成后 `run/artifacts/` 实际为 103 个文件、33 个 JSON、22 个 CSV，合计 168,932,380 bytes（多出的 4 个 JSON 同为 `acceptance/` 下 4 个文件）。
- 自动验收：在 WSL 中用 dist `.venv/bin/python` 运行 `scripts/acceptance_check.py --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集" --artifacts "/home/chy/rose-detect-dist-linux/run/artifacts"`，并设 `ROSE_ENGINE=/home/chy/rose-detect-dist-linux/engine/rose_engine` → 末行 `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}`，完整日志 [../artifacts/logs/dist_wsl_acceptance.log](../artifacts/logs/dist_wsl_acceptance.log)。

### 3.3 两套成品的差异说明（如实记录）

- Windows dist 与仓库模型 state_dict 完全一致（`state_dict_sha256=fd1d283e4d76299277bd9a9a4d4c001fbfa9acfefa3b504d32eb1a2cd00fd70a`），`best_epoch=8`，因此 `predict-one` 的 Top-1 sample_id=22 与仓库一致。
- WSL dist 使用 torch 2.16.0+cu132，训练数值路径与 Windows 的 torch 2.11.0+cu128 略有差异，best epoch=7、`state_dict_sha256=08717d5cd03c1f5731b33093c094b55953fab71539a88b191a7e0dc4b34e79bc`，因此单图 Top-1 近邻为 sample_id=289；但 VAL（245/246）与 TEST（489/490）与仓库结果一致，混淆矩阵完全一致。
- 两套 dist 的 exp2 绝对毫秒不同（Windows 470.705/52.492 ms；WSL 479.142/36.793 ms；仓库官方 425.139/47.277 ms），属于机器负载与不同模型权重的正常波动；两者等价门禁均为 490 样本 0 差异，距离计数 8585 保持不变。

---

## 4. 直接使用成品系统

Windows：

```powershell
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-detect.cmd" --version
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-detect.cmd" predict-one --help
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-detect.cmd" predict-one --image "<IMAGE_FILE>" `
  --encoder-ckpt "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt" `
  --train-bank "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts\features\deep_trained\features_deep_trained256.bin" `
  --scaler "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts\validate\scaler.bin" `
  --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16
```

WSL Linux：

```bash
/home/chy/rose-detect-dist-linux/rose-detect.sh --version
/home/chy/rose-detect-dist-linux/rose-detect.sh predict-one --help
```

成品内完整结果 JSON：`C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\pipeline_summary.json` 与 `/home/chy/rose-detect-dist-linux/run/pipeline_summary.json`；验收报告：`<dist>/run/artifacts/acceptance/acceptance_report.json`。

---

## 5. 可视化操控台（零命令行界面，两套成品均已实测）

操控台为纯标准库本地 Web 服务（`rose_detect/console.py` + `rose_detect/console_ui.py`），默认 `http://127.0.0.1:8765/`，离线、无外链。成品启动入口：

- Windows 成品：`C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-console.cmd`（或 `rose-detect.cmd console`）
- WSL Linux 成品：`/home/chy/rose-detect-dist-linux/rose-console.sh`（或 `rose-detect.sh console`）

两套成品的真实 HTTP 实测（`--no-browser --port 8786/8787 --dataset-root <数据集>`，2026-12-29 16:58 终测）：

| 项目 | Windows 成品 | WSL Linux 成品 |
| --- | --- | --- |
| `GET /api/status` | 200，`is_dist=True`，`engine.ok=True`，引擎为 dist 内 `engine\rose_engine.exe`，`artifacts` 为 dist `run\artifacts`，dataset True 2458，model True | 200，`is_dist=True`，`engine.ok=True`，引擎为 dist 内 `engine/rose_engine`，`artifacts` 为 dist `run/artifacts`，dataset True 2458，model True |
| `GET /` | 200，44,385 bytes，含“可视化操控台” | 200，44,385 bytes，含“可视化操控台” |
| `POST /api/report/generate` | 200，`rose_leaf_detection_report_20261229_165806.html`，6,322,632 bytes，SHA-256 前缀 `88a1564866ab487e` | 200，`rose_leaf_detection_report_20261229_165844.html`，6,116,621 bytes，SHA-256 前缀 `00a0bcf228dabd03` |
| `GET` 生成的报告 | 200，6,322,632 bytes，标题出现 2 次 | 200，6,116,621 bytes，标题出现 2 次 |
| `POST /api/predict_sample {"sample_id":6}` | 200，`0 黑斑病`，`PASS (0 diffs)`，Top-1 sample_id=22，dist=0.010224860657728131 | 200，`0 黑斑病`，`PASS (0 diffs)`，Top-1 sample_id=289，dist=0.012523144805518454 |
| `POST /api/job/start {"task":"selfcheck"}` | 3 步全部 `success`，exit 0，日志含 `"passed":34` | 3 步全部 `success`，exit 0，日志含 `"passed":34` |

生成的报告保存在 `<dist>/run/artifacts/console_reports/`（同时有 `rose_leaf_detection_report_latest.html`），单图预测输出在 `<dist>/run/artifacts/console_outputs/predict_one/`。原有离线技术仪表盘（源码仓库 `artifacts\report\dashboard.html`）保持不变，在操控台里通过“📚 打开技术文档仪表盘”按钮读取。

给乙方的完整点击说明见 [DUAL_PLATFORM_USER_MANUAL.md](DUAL_PLATFORM_USER_MANUAL.md)“零、零命令上手：可视化操控台”。

补充（2026-12-29 17:00）：真实 Edge 浏览器 GUI 点击、打印 PDF 与空 artifacts 一键完整 GPU 训练已实测并通过，详见 [DUAL_PLATFORM_USER_MANUAL.md](DUAL_PLATFORM_USER_MANUAL.md) §0.5.1、[OPTIMIZATION_REPORT.md](OPTIMIZATION_REPORT.md) §11.5 与 `artifacts/logs/gui_browser_test.log`、`artifacts/logs/full_pipeline_gui_verify.json`。GitHub 仓库（main 分支已上传）：<https://github.com/chy747/rose-leaf-disease-detection>。
