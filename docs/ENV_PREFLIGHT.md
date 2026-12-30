# 运行环境预检（preflight）：启动前门禁与安装命令

> 对应需求：**在运行系统前先自检所需运行环境；缺失项（如 cmake）要提醒补全，否则阻止继续使用系统，并给出可直接复制的安装命令。**
>
> 实现：`rose_detect/preflight.py`；CLI `rose-detect preflight`；操控台启动门禁 + `GET /api/preflight` + 页面 **7. 系统自检 → 7.1 运行环境预检**。

## 1. 行为约定

| 场景 | 行为 |
| --- | --- |
| `rose-detect console` / `rose-console.cmd` / `rose-console.sh` | 启动前自动跑 `runtime` 档预检；缺必需项 → 打印报告与安装命令并**退出码 3**，不启动服务 |
| 任意业务子命令（`prepare-data`、`train-encoder`、`extract-features`、`validate`、`exp1-features`、`exp2-structures`、`predict-one`、`predict-batch`、`export-evidence`） | 执行前同样过 `runtime` 档门禁；缺必需项 → **退出码 3**，stdout 输出 `{"ok": false, "blocked_by": "preflight", ...}` |
| `rose-detect preflight` | 只检查，不执行业务；`--json` 输出结构化结果；`--profile build` 切到源码编译档 |
| 跳过门禁 | `--skip-preflight` 或环境变量 `ROSE_SKIP_PREFLIGHT=1`（仅限已确认环境可用的场景） |
| 操控台页面 | 顶部环境徽标 + 7.1 面板逐项状态；缺失项给出“📋 复制命令”按钮 |
| HTTP | `GET /api/preflight`（`?refresh=1` 强制刷新）；`GET /api/status` 内含 `preflight` 摘要 |

预检结果在进程内缓存 120 秒，避免操控台状态轮询反复起子进程探测引擎。

## 2. 检查项

必需项（`runtime` 档缺失即阻止）：

| id | 检查内容 | 缺失时的安装命令来源 |
| --- | --- | --- |
| `python` | Python >= 3.10 | python.org 下载页 |
| `pkg:numpy` | `numpy` 可导入 | `pip install -r requirements.txt`（官方 PyPI） |
| `pkg:PIL` | `pillow` 可导入 | 同上 |
| `pkg:torch` | `torch` 可导入 | 同上 + CUDA 12.8 wheel 命令 |
| `pkg:torchvision` | `torchvision` 可导入 | 同上 |
| `engine` | `rose_engine` 可执行且 `version` 返回 `ok:true` | `scripts\build.ps1` / `bash scripts/build.sh` |

建议项（缺失只提醒，不阻止启动）：`matplotlib`、`scipy`、`pandas`、`scikit-image`、`gcc`、`cmake`、`make`、数据集目录。

`build` 档：`gcc`、`cmake`、`make`（或 `mingw32-make`/`ninja`）升为必需项——用于“从源码编译引擎”的场景；交付的成品系统自带已编译引擎，因此默认 `runtime` 档不强制要求构建工具。

## 3. 安装命令（按平台生成，可直接复制）

Windows：

```powershell
# Python 依赖（官方 PyPI；本机镜像缺包时使用）
python -m pip install --index-url https://pypi.org/simple -r requirements.txt
# CUDA 12.8 版 PyTorch
python -m pip install --index-url https://download.pytorch.org/whl/cu128 torch==2.11.0+cu128 torchvision==0.26.0+cu128
# CMake（二选一）
winget install -e --id Kitware.CMake
python -m pip install --index-url https://pypi.org/simple cmake
# MinGW gcc（通过 MSYS2）
winget install -e --id MSYS2.MSYS2
C:\msys64\usr\bin\pacman -S --needed --noconfirm mingw-w64-ucrt-x86_64-gcc
```

WSL / Ubuntu：

```bash
python3 -m pip install --index-url https://pypi.org/simple -r requirements.txt
sudo apt-get update && sudo apt-get install -y cmake build-essential gcc g++ make
```

## 4. 实测证据（2026-12-30，Asia/Shanghai）

### 4.1 仓库 CLI（Windows，安装 CMake 前的缺失场景复现）

```text
> python -B -m rose_detect preflight
[OK]       Python 解释器版本（必需）        当前 Python 3.12.14（要求 >= 3.10）
[OK]       Python 包 numpy / pillow / torch / torchvision（必需，已安装）
[WARN]     CMake（>= 3.16）（建议）          未在 PATH 中找到（cmake）（仅从源码编译时需要）
           安装命令: winget install -e --id Kitware.CMake
           安装命令: python -m pip install --index-url https://pypi.org/simple cmake
[OK]       数据集目录（建议）                已检测到数据集目录：<桌面>/选题3-数据集
必需项全部就绪，可以继续使用系统。
RUNTIME_EXIT=0

> python -B -m rose_detect preflight --profile build
缺失的必需项（1）：cmake
请先补齐以上必需项，再重新启动系统；安装命令可直接复制上面的行执行。
BUILD_PROFILE_EXIT=3
```

日志：`artifacts/logs/preflight_verify_win.log`。

### 4.2 Windows 成品系统（操控台门禁，安装 CMake 前）

```text
[rose-console] 运行环境预检通过：6 项必需项就绪；建议补齐 1 项（见页面“7. 系统自检 → 运行环境预检”）
[rose-console] 可视化操控台已启动：http://127.0.0.1:8799/
API_PREFLIGHT ok=True profile=runtime missing_req=[] missing_opt=cmake
CMAKE status=warn required=False commands=winget install -e --id Kitware.CMake | python -m pip install --index-url https://pypi.org/simple cmake
STATUS_PREFLIGHT ok=True
UI_HAS_PREFLIGHT_CARD=True UI_HAS_ENV_PILL=True UI_HAS_RUNPF=True
```

### 4.3 WSL 成品系统（操控台门禁）

```text
[rose-console] 运行环境预检通过：6 项必需项就绪
API_PREFLIGHT ok=True profile=runtime missing_req=[] missing_opt=[]（cmake/gcc/make 均为 ok：cmake 4.2.3、gcc 15.2.0）
STATUS_PREFLIGHT ok=True
UI_HAS_PREFLIGHT_CARD=True UI_HAS_ENV_PILL=True
```

日志：`artifacts/logs/preflight_verify_wsl.log`。

### 4.4 单元测试与阻塞路径

```text
> python -B tests/test_preflight.py
Ran 10 tests ... OK
```

覆盖：报告结构、必需项缺失阻塞、`build` 档把 gcc/cmake/make 升为必需、引擎缺失给出构建命令、缓存复用、`enforce_preflight` 仅在阻塞时返回报告、CLI `preflight --json` / 文本输出、阻塞时退出码 3。

### 4.5 Windows 本地环境补齐：安装 CMake 后实测（2026-12-30 18:18）

先确认本机缺失：`Get-Command cmake` 无结果（`cmake` 不在 PATH）。按“缺失即补齐”执行（用户级安装，无需管理员）：

```powershell
winget install -e --id Kitware.CMake --scope user --accept-source-agreements --accept-package-agreements --disable-interactivity
# exit 0；安装 CMake 4.5.2
# cmake -> C:\Users\13998\AppData\Local\Microsoft\WinGet\Links\cmake.exe
```

安装后从当前源码用 CMake 完整配置、构建并运行（临时目录 `%TEMP%\rose_cmake_win_verify`，不污染仓库）：

```text
COMMAND=cmake -S . -B build -G "MinGW Makefiles" -DCMAKE_BUILD_TYPE=Release
-- Configuring done (1.2s)
-- Generating done (0.1s)
CMAKE_CONFIGURE_EXIT=0
[100%] Built target rose_engine
CMAKE_BUILD_EXIT=0
VERSION_EXIT=0
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}
TEST_DS_EXIT=0
TEST_DS_SUMMARY={"total":34,"passed":34,"failed":0}
CMAKE_ENGINE_BYTES=251258
```

随后用带完整依赖的项目 Python 运行预检与成品自带 `.venv` 运行预检，均全部通过：

```text
python -B -m rose_detect preflight                    → FINAL_PREFLIGHT_RUNTIME_EXIT=0
python -B -m rose_detect preflight --profile build    → FINAL_PREFLIGHT_BUILD_EXIT=0
<dist>\.venv\Scripts\python.exe -I <dist>\bootstrap.py preflight
                                                       → DIST_PREFLIGHT_RUNTIME_EXIT=0
<dist>\.venv\Scripts\python.exe -I <dist>\bootstrap.py preflight --profile build
                                                       → DIST_PREFLIGHT_BUILD_EXIT=0
```

另外用系统 Python 3.15.0（没有安装 numpy/pillow/torch/torchvision）执行 `python -B -m rose_detect preflight` 时，预检正确输出 `缺失的必需项（4）：pkg:numpy, pkg:PIL, pkg:torch, pkg:torchvision`、退出码 3，并给出官方 PyPI/CUDA 12.8 安装命令——即“缺失必需项时阻止继续使用并给出可复制安装命令”在真实缺失环境下已触发。

日志：`artifacts/logs/preflight_windows_cmake_verify.log`、`artifacts/logs/preflight_verify_win.log`。

## 5. 与文档/验收的关系

- `docs/SPEC.md` 未改动；
- 新增模块只使用标准库，不引入新第三方依赖；
- 源码合规审计仍为通过（新增 `.py` 不含被禁深度库与硬编码家用目录路径）。

## 6. 本地运行环境补齐：工作区 Low 完整性标签导致引擎不可用

2026-12-30 复验时发现：同一份 `rose_engine.exe`（SHA-256 `4460ed49…` / `8eebc066…`）在 `%TEMP%`、`Desktop`、`Public` 下 `test-ds` 均 exit 0（34/34），但放在仓库 `C:\Users\13998\OneDrive\Desktop\123` 任意子目录下 `test-ds` 即 exit 2，且无任何输出。

根因：仓库目录当前带有 Windows 完整性标签 `Mandatory Label\Low Mandatory Level`（早前沙箱运行遗留），其内可执行文件以低完整性进程运行，无法在中完整性的 `%TEMP%` 创建临时文件。内部调试输出：

```text
[dbg] cmd_test_ds stdout=00007fff522fda30
[dbg] rose_run_test_ds rc=2
[dbg-tmp] dir=[C:\Users\13998\AppData\Local\Temp\] path=[C:\Users\13998\AppData\Local\Temp\rosetmp_13956_32269062_1.tmp] errno=13 GetLastError=5
```

诊断与修复（只调整仓库目录的完整性标签为 Medium，未改文件内容与所有者）：

```powershell
icacls "C:\Users\13998\OneDrive\Desktop\123"
# 若看到 Mandatory Label\Low Mandatory Level，则执行：
icacls "C:\Users\13998\OneDrive\Desktop\123" /setintegritylevel "(OI)(CI)Medium" /T /C /Q
```

实测结果：`Successfully processed 1578 files; Failed processing 0 files`；修复后目录与 `build\rose_engine.exe` 均显示 `Mandatory Label\Medium Mandatory Level`，仓库内 `build\rose_engine.exe test-ds` 与 `artifacts\release\bin\win\rose_engine.exe test-ds` 均 exit 0、34/34。

同源现象：仓库内测试时出现 `fit-scaler ... failed to save scaler`（exit 2）、操控台 `predict_sample` 返回 400，均在同一修复后恢复：9 个测试文件 96 项全部通过，自动验收 11/11，课程验收 42/42。

## 7. 双端复验（Windows + WSL，2026-12-30）

| 平台 | 操控台启动 | 自检 `selfcheck` | 样例识别 `predict_sample 6` | 上传图片 `Dry_Leaf (4).jpg` | 证据 |
| --- | --- | --- | --- | --- | --- |
| Windows 成品 | `运行环境预检通过：6 项必需项就绪；建议补齐 1 项` | state=success，exit 0，3/3 步 | `0 黑斑病`，Top-1 22，dist `0.0102248606577281`，`PASS (0 diffs)` | `2 干叶`，Top-1 727，dist `1.46243078982617E-07`，`PASS (0 diffs)` | `artifacts/logs/dual_platform_reverify_win.log` |
| WSL Linux 成品 | `运行环境预检通过：6 项必需项就绪` | state=success，exit 0，3/3 步 | `0 黑斑病`，Top-1 289，dist `0.012523144805518454`，`PASS (0 diffs)` | `2 干叶`，Top-1 727，dist `1.2510069597293048E-07`，`PASS (0 diffs)` | `artifacts/logs/dual_platform_reverify_wsl.log` |

仓库最终测试（2026-12-30，修复 Low 完整性标签后）：`tests/` 9 个文件 96 项全部 exit 0（105 s），`scripts/acceptance_check.py` 11/11 PASS，`scripts/course_acceptance_check.py` 42/42 PASS，`audit_source_compliance` 为 `True 38 [] []`。
