# Release 包：`rose_engine` 1.0.0（Windows + Linux/WSL）

本目录是 **Release 版 C11 核心引擎**及其真实验收证据，由 [`scripts/build_release.py`](../../scripts/build_release.py) 生成。

- 结构化清单：`RELEASE_MANIFEST.json`（schema `rose_detect.release_manifest.v1`）
- 引擎版本：`1.0.0`，协议 `ROSE_ENGINE_JSON_V1`
- 清单生成时间（`built_at`）：`2026-12-30T10:17:05+08:00`
- 数据集根目录：`C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros`（`C:\Users\13998\Desktop\选题3-数据集\ros` 为同一位置的目录链接，解析后为 OneDrive 路径）
- 本目录只写 `artifacts/release/` 与 `artifacts/logs/release_*.log`，**不会覆盖**仓库外的 Windows / WSL dist 引擎。

---

## 1. 目录结构

```text
artifacts/release/
├── RELEASE_MANIFEST.json            # 引擎字节数/SHA-256/版本/原生测试摘要/验收/单图/全部命令
├── README.md                         # 本文件
├── run_logged.py                     # 单命令日志捕获小工具（记录命令、exit code、完整 stdout/stderr）
├── bin/
│   ├── win/rose_engine.exe          # Windows Release 引擎（MinGW gcc 8.1.0，纯 C11 标量核）
│   └── linux/rose_engine             # Linux/WSL Release 引擎（GCC 15.2.0，纯 C11 标量核）
├── acceptance/
│   ├── c11_version.json             # Windows Release 引擎 `version` 原始 stdout
│   ├── c11_test_ds.json             # Windows Release 引擎 `test-ds` 原始 stdout（34/34）
│   ├── c11_test_ae.json             # Windows Release 引擎 `test-ae --e-dist 2.0 --trace` 原始 stdout
│   ├── c11_test_ae_edist1_5.json    # Windows Release 引擎 `test-ae --e-dist 1.5` 原始 stdout
│   ├── linux_version.json           # Linux Release 引擎 `version` 原始 stdout
│   ├── linux_test_ds.json           # Linux Release 引擎 `test-ds` 原始 stdout（34/34）
│   ├── linux_test_ae.json           # Linux Release 引擎 `test-ae --e-dist 2.0 --trace` 原始 stdout
│   ├── linux_test_ae_edist1_5.json  # Linux Release 引擎 `test-ae --e-dist 1.5` 原始 stdout
│   ├── acceptance_report.json       # 用 Windows Release 引擎跑出的 11 项自动验收报告（11/11 PASS）
│   ├── head_strip_static_audit.json # 去头静态审计（编码器权重）
│   ├── path_leak_rename_test.json   # 改名对抗防泄露测试
│   └── source_compliance_audit.json # 源码合规审计（禁用库 / 硬编码路径）
├── predict_one/
│   ├── pred_one.json                # Release 引擎单图预测完整结果（K=1, beta=0.0, leaf_size=16, --compare-modes）
│   ├── trace_one.json               # Release 引擎 trace-one 编号追踪（192 步）
│   └── fig3_single_prediction.png   # 图 3 单图预测复合演示图（300 DPI）
└── logs/
    ├── build_win.log                # 本次 Windows Release 编译命令与完整输出
    ├── build_linux.log              # Linux Release 编译命令与完整输出
    └── linux_checks.log             # Linux Release 引擎 4 项检查（命令/exit code/完整 stdout/stderr）
```

与之配套的仓库级日志（`artifacts/logs/`）：

| 日志 | 内容 |
| --- | --- |
| `artifacts/logs/release_engine_checks.log` | Windows Release 引擎 4 项检查（`version`、`test-ds`、`test-ae --e-dist 2.0 --trace`、`test-ae --e-dist 1.5`）的命令、exit code 与完整 stdout/stderr |
| `artifacts/logs/release_acceptance.log` | 设置 `ROSE_ENGINE` 指向 Windows Release 引擎后运行 `scripts/acceptance_check.py` 的完整输出（exit 0） |
| `artifacts/logs/release_predict_one.log` | `python -B -m rose_detect predict-one`（`ROSE_ENGINE` 指向 Windows Release 引擎）的命令、exit code 与完整输出 |
| `artifacts/logs/release_build.log` | `scripts/build_release.py` 调用 `scripts/build.ps1 -Out artifacts/release/bin/win/rose_engine.exe` 的编译命令与完整输出 |
| `artifacts/logs/release_build_release.log` | `python -B scripts/build_release.py` 的完整 JSON 摘要（exit 0） |

---

## 2. 如何用 Release 引擎运行

引擎解析顺序（`rose_detect/engine.py` 的 `resolve_engine`）：显式 `--engine` 参数 → 环境变量 `ROSE_ENGINE` → 仓库 `build/` 等候选路径 → `PATH`。

### 2.1 Windows（PowerShell，在仓库根目录）

```powershell
$env:ROSE_ENGINE = "C:\Users\13998\OneDrive\Desktop\123\artifacts\release\bin\win\rose_engine.exe"

& $env:ROSE_ENGINE version
& $env:ROSE_ENGINE test-ds
& $env:ROSE_ENGINE test-ae --e-dist 2.0 --trace

python -B -m rose_detect --version
python -B -m rose_detect predict-one --help

# 用 Release 引擎跑 11 项自动验收
python -B scripts\acceptance_check.py --dataset-root "C:\Users\13998\Desktop\选题3-数据集\ros" --artifacts artifacts --out-dir artifacts\release\acceptance
```

### 2.2 WSL / Linux（bash）

```bash
export ROSE_ENGINE="/mnt/c/Users/13998/OneDrive/Desktop/123/artifacts/release/bin/linux/rose_engine"

"$ROSE_ENGINE" version
"$ROSE_ENGINE" test-ds
"$ROSE_ENGINE" test-ae --e-dist 2.0 --trace

python3 -B -m rose_detect --version
python3 -B -m rose_detect predict-one --help
```

> 说明：引擎本身是零依赖可执行文件（Linux 仅链接标准 C 库与 `libm`）。在 WSL 中运行完整 Python 编排（特征提取 / 预测）需要按 `requirements.txt` 安装 torch、torchvision、numpy、pillow、matplotlib、scipy 等依赖，或使用自带 `.venv` 的 WSL 成品系统（见 `docs/DUAL_PLATFORM_USER_MANUAL.md`）。

### 2.3 重新构建 / 复验 Release 包

```powershell
# 默认：编译当前平台 Release 引擎 → 引擎检查 → 11 项验收 → 单图预测 → 写 RELEASE_MANIFEST.json
python -B scripts\build_release.py

# 复用已构建的 Release 引擎（不重新编译）
python -B scripts\build_release.py --skip-compile

# 跳过 11 项自动验收（只做引擎检查与单图预测）
python -B scripts\build_release.py --skip-compile --skip-acceptance
```

```bash
# Linux / WSL：默认调用 bash scripts/build.sh artifacts/release/bin/linux/rose_engine
python3 -B scripts/build_release.py --skip-compile --skip-acceptance --skip-predict-one
```

- Windows 默认编译命令：`pwsh -NoProfile -File scripts/build.ps1 -Out artifacts/release/bin/win/rose_engine.exe`
- Linux 默认编译命令：`bash scripts/build.sh <repo>/artifacts/release/bin/linux/rose_engine`
- 其它参数：`--repo-root <DIR>`、`--artifacts <DIR>`、`--dataset-root <DIR>`、`--skip-predict-one`。
- 脚本只写 `artifacts/release/**` 与 `artifacts/logs/release_*.log`，不触碰 dist 引擎。

---

## 3. 测试结果表（真实运行）

| 检查项 | Windows Release 引擎 | Linux/WSL Release 引擎 | 证据 |
| --- | --- | --- | --- |
| `version` | exit 0 · `1.0.0` / `ROSE_ENGINE_JSON_V1` | exit 0 · `1.0.0` / `ROSE_ENGINE_JSON_V1` | `acceptance/c11_version.json`、`acceptance/linux_version.json` |
| `test-ds` | exit 0 · **34/34 passed, 0 failed** | exit 0 · **34/34 passed, 0 failed** | `acceptance/c11_test_ds.json`、`acceptance/linux_test_ds.json` |
| `test-ae --e-dist 2.0 --trace` | exit 0 · K=3 → `1 霜霉病`；K=1 → `3 健康叶` | exit 0 · K=3 → `1 霜霉病`；K=1 → `3 健康叶` | `acceptance/c11_test_ae.json`、`acceptance/linux_test_ae.json` |
| `test-ae --e-dist 1.5` | exit 0 · K=3 → `1 霜霉病`（`tie_break_level=3`） | exit 0 · K=3 → `1 霜霉病`（`tie_break_level=3`） | `acceptance/c11_test_ae_edist1_5.json`、`acceptance/linux_test_ae_edist1_5.json` |
| 11 项自动验收矩阵（SPEC 11.2，Release 引擎） | **11/11 PASS**（2026-12-30 10:16:56） | 未在 WSL 重跑 Python 验收（Linux Release 引擎已单独完成上述原生检查） | `acceptance/acceptance_report.json` |
| 单图预测（Release 引擎，`K=1, β=0.0, leaf_size=16, --compare-modes, device=auto`） | exit 0 · `0 黑斑病`；Top-1 `sample_id=22`，`dist=0.010224860657728131`；`compare_modes` = `PASS (0 diffs)`（equivalent=true, differences=0） | — | `predict_one/pred_one.json`、`predict_one/trace_one.json`、`predict_one/fig3_single_prediction.png` |

引擎文件（写入 `RELEASE_MANIFEST.json`）：

| 平台 | 路径 | 字节数 | SHA-256 |
| --- | --- | ---: | --- |
| Windows | `artifacts/release/bin/win/rose_engine.exe` | 251,258 | `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d` |
| Linux/WSL | `artifacts/release/bin/linux/rose_engine` | 169,024 | `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1` |

> 说明：Windows PE 重新编译会更新内嵌时间戳，导致 SHA-256 变化；任何重新构建后请以 `RELEASE_MANIFEST.json` 中的实测值为准。Linux 引擎的 SHA-256 与 WSL dist 中的 `engine/rose_engine` 相同（同一份编译产物）。本次两平台引擎均已包含 Windows 非管理员 `tmpfile()` 修复（见 `docs/ISSUE_WIN_TMPFILE_FIX.md`）。

---

## 4. 双端打包文件

`artifacts/release/packages/` 中存放两个平台的发布压缩包（内容为 `artifacts/release/` 下除 `packages/` 外的全部文件 + `SHA256SUMS.txt`，包含 Windows/Linux 引擎、`RELEASE_MANIFEST.json`、原始验收 JSON、编译日志与单图预测证据）：

| 平台 | 文件 | 说明 |
| --- | --- | --- |
| Windows x64 | `artifacts/release/packages/rose-release-1.0.0-win-x64.zip` | ZIP；含 `bin/win/rose_engine.exe` 与全部 Release 证据 |
| Linux / WSL x64 | `artifacts/release/packages/rose-release-1.0.0-linux-x64.tar.gz` | tar.gz；含 `bin/linux/rose_engine` 与全部 Release 证据 |
| 校验清单 | `artifacts/release/packages/PACKAGES.json` | 两个压缩包的字节数、SHA-256 与包内文件清单 |

GitHub Release：<https://github.com/chy747/rose-leaf-disease-detection/releases/tag/v1.0.0-course>（已上传上述两个压缩包作为 Release 资产）。

解压后可在包根目录执行 `sha256sum -c SHA256SUMS.txt`（Windows PowerShell 可用 `Get-FileHash` 逐项比对）复核包内文件完整性。
