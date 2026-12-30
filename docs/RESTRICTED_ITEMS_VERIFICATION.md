# 受限项与未验证项实测记录（提交 PR 前）

> 本文件记录用户要求“把受限项也都尝试跑一遍才能进行提交 PR”后的逐项真实执行结果。
> 所有命令均在本机（Windows 11 + WSL2 Ubuntu 26.04.1 LTS，2026-12-30 01:30–02:20 Asia/Shanghai）实际执行；
> 原始日志与产物均在 `artifacts/logs/` 与 `artifacts/restricted_checks/` 中。

| # | 受限项 / 未验证项 | 结果 | 证据 |
| ---: | --- | --- | --- |
| 1 | Windows 原生 CMake 构建 | ✅ 通过 | `artifacts/logs/restricted_windows_cmake.log` |
| 2 | WSL / Linux CMake 构建（README 原始代码块） | ✅ 通过 | `artifacts/restricted_checks/cmake_wsl.log` |
| 3 | `python -m pip install -r requirements.txt` | ✅ 通过（隔离 venv + 官方 PyPI；默认镜像缺包） | `artifacts/logs/restricted_pip_install_venv.log`、`artifacts/logs/pip_requirements_dry_run*.log` |
| 4 | WSL 完整 Python 自动验收 | ✅ 通过（11/11） | `artifacts/logs/restricted_wsl_acceptance.log`、`artifacts/restricted_checks/wsl_acceptance/` |
| 5 | 实验二（Linear vs BallTree 原生计时）重跑 | ✅ 通过 | `artifacts/logs/restricted_exp2_rerun.log`、`artifacts/restricted_checks/exp2_rerun_bench.json` |
| 6 | C11 引擎从源码重新编译 | ✅ 通过（34/34） | `artifacts/logs/restricted_build_win.log`、`artifacts/restricted_checks/cmake_wsl.log` |
| 7 | 空 artifacts 完整 5× 训练 + 一键全流程（10 步） | ✅ 通过（10/10 步 exit 0） | `artifacts/logs/restricted_full_pipeline.log`、`artifacts/restricted_checks/full_pipeline_rerun.json` |
| 8 | 真实浏览器 GUI 点击 + 打印 PDF | ✅ 通过 | `artifacts/logs/restricted_gui_browser_test.log`、`artifacts/restricted_checks/rose_gui_report_printed.pdf`、`docs/screenshots/console_fresh_report.png` |
| 9 | DOCX 页面级渲染（Word / LibreOffice） | ⚠️ 部分：LibreOffice 26.2.7.3 渲染通过（39 页）；本机无 Microsoft Word，未在 Word 中验证分页 | `artifacts/logs/restricted_docx_render.log`、`artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf`、`docs/screenshots/course_report_page_*.png` |
| 10 | GitHub 仓库网页视觉渲染 | ✅ 通过（Edge 160 截图已人工查看） | `docs/screenshots/github_repo_page.png` |
| 11 | `scripts/build_dist.py` / `scripts/run_dist_pipeline.py` 重跑 | 未在本轮重跑；既有两套仓库外 dist 证据保留在 `docs/DIST_DELIVERY.md` 与 `artifacts/dist/dist_status.json` | 见 `docs/DIST_DELIVERY.md` |
| 12 | 现场答辩 / 教师评价附录 | 不适用（课程现场环节） | 报告模板附录为教师填写 |
| 13 | Windows 非管理员令牌下引擎运行（用户反馈的 `ROSE_ERR_OUT_OF_MEMORY` / `test-ds` exit 2） | ✅ 已修复并验证 | `docs/ISSUE_WIN_TMPFILE_FIX.md`、`artifacts/logs/tmpfile_fix_verify.log`、`artifacts/logs/tmpfile_fix_console_verify.log` |

---

## 1. Windows 原生 CMake

- 机器初始状态：`Get-Command cmake` 无结果，`where.exe cmake` exit 1，常见安装目录均不存在（见日志）。
- 尝试安装：`python -m pip install --index-url https://pypi.org/simple --target <TEMP>\rose_cmake_pkg cmake` → **exit 0**，安装 `cmake-4.5.2`（43.9 MB wheel）。
- 执行：
  - `cmake --version` → **exit 0**，`cmake version 4.5.2`；
  - `cmake -S <TEMP>\rose_cmake_src -B <TEMP>\rose_cmake_src\build -G "MinGW Makefiles" -DCMAKE_BUILD_TYPE=Release` → **exit 0**，`-- Build files have been written to: ...`；
  - `cmake --build <TEMP>\rose_cmake_src\build` → **exit 0**，`[100%] Built target rose_engine`；
  - 生成的 `rose_engine.exe version` → **exit 0**，`{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}`；
  - 生成的 `rose_engine.exe test-ds` → **exit 0**，`summary={"total":34,"passed":34,"failed":0}`。
- 结论：**Windows 原生 CMake 已实际验证通过**（使用临时安装的 CMake 4.5.2，未修改宿主 PATH / 仓库 `build/rose_engine.exe`）。

## 2. WSL / Linux CMake

- WSL 已有 `cmake 4.2.3`、`gcc 15.2.0`。
- 按 README 原始代码块在临时副本执行：
  - `cmake -S . -B build -DROSE_SANITIZE=ON` → **CONFIGURE_EXIT=0**；
  - `cmake --build build` → **BUILD_EXIT=0**，`[100%] Built target rose_engine`；
  - `./build/rose_engine version` → **VERSION_EXIT=0**，`{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}`。

## 3. `python -m pip install -r requirements.txt`

- 本机默认 pip 配置为 `https://pypi.tuna.tsinghua.edu.cn/simple`；执行 `python -m pip install --dry-run -r requirements.txt` → **exit 1**，真实错误：`ERROR: No matching distribution found for setuptools<82`（该镜像对 `setuptools` 返回 `from versions: none`）。
- 使用官方 PyPI：`python -m pip install --dry-run -r requirements.txt --index-url https://pypi.org/simple` → **exit 0**，输出 `Would install setuptools-81.0.0`。
- 在隔离 venv（`python -m venv --system-site-packages <TEMP>\rose_pip_venv` → exit 0）中真实执行：
  - `<venv>\Scripts\python.exe -m pip install -r requirements.txt --index-url https://pypi.org/simple` → **exit 0**，`Successfully installed setuptools-81.0.0`；
  - `-m pip check` → **exit 0**，`No broken requirements found.`；
  - 导入全部依赖 → **exit 0**，`IMPORTS_OK 2.11.0+cu128 0.26.0+cu128 2.3.5`。
- 结论：requirements.txt 的锁定版本在当前环境已全部满足；本机默认镜像缺 `setuptools<82`，改用官方 PyPI 即成功。
  README 已补充 `--index-url https://pypi.org/simple` 与 CUDA 12.8 首次安装命令。

## 4. WSL 完整 Python 自动验收

命令（WSL 使用仓库外 WSL dist 自带 `.venv`，因为 WSL 系统 Python 缺少 `torchvision` / `skimage`）：

```bash
cd /mnt/c/Users/13998/OneDrive/Desktop/123
ROSE_ENGINE=/mnt/c/Users/13998/OneDrive/Desktop/123/artifacts/release/bin/linux/rose_engine \
/home/chy/rose-detect-dist-linux/.venv/bin/python -B scripts/acceptance_check.py \
  --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集/ros" \
  --artifacts /mnt/c/Users/13998/OneDrive/Desktop/123/artifacts \
  --out-dir /mnt/c/Users/13998/OneDrive/Desktop/123/artifacts/restricted_checks/wsl_acceptance
```

- **exit code 0**；输出末行 `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}`；Python 3.13.7，Linux Release 引擎。
- 报告 `artifacts/restricted_checks/wsl_acceptance/acceptance_report.json`（timestamp `2026-12-30 01:40:02`）。

## 5. 实验二重跑（不覆盖基线）

- 命令：`python -B -m rose_detect exp2-structures --deep-trained-bank artifacts\features\deep_trained\features_deep_trained256.bin --k 1 --beta 0.0 --leaf-size 16 --out-dir <TEMP>\rose_exp2_rerun` → **exit 0**。
- 等价门禁：`passed=true, samples_checked=490, differences=0, max_distance_diff=0.0, modes=["linear","balltree","fullsort"]`。
- 计时（3 次中位数）：Linear **473.6032000007108 ms**，BallTree **52.200199999846518 ms**（约 **9.07×**）；距离计算次数 4,206,650 → 344,647（平均 8585 → 703.361224489796/查询）。
- 与基线结论一致；绝对值受机器负载影响，基线以 `artifacts/exp2/bench.json` 为准。

## 6. C11 引擎重新编译

- `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Out "artifacts\restricted_checks\rose_engine_rebuild.exe"` → **exit 0**（严格 C11 flags 见日志）；随后 `version` **exit 0**、`test-ds` **exit 0**（34/34）；重新编译的临时二进制记录 SHA-256 后已删除，未改动仓库 `build/rose_engine.exe`。
- WSL CMake 也重新编译并通过（见第 2 节）；Release 引擎另见 `artifacts/release/RELEASE_MANIFEST.json`（Windows PE 251,258 bytes，Linux ELF 169,024 bytes；包含 `rose_tmpfile()` 修复）。

## 7. 空 artifacts 完整 5× 训练 + 一键全流程

- 在全新临时 artifacts 目录上，通过操控台 HTTP API 启动：
  `POST /api/job/start` with `{"task":"full_pipeline","params":{"device":"auto","train_mode":"full","epochs_warmup":5,"epochs_finetune":25}}`（job id `3726e3a8b9e9`）。
- **state=success，exit_code=0，elapsed_sec=1651.984（约 27 分 32 秒）**，10/10 步全部 success、exit 0：
  1. 数据预处理 304.978 s
  2. 训练编码器 939.021 s
  3. 提取三轨特征 357.994 s
  4. VAL 选参 0.807 s
  5. 实验一 3.950 s
  6. 实验二 12.847 s
  7. 单图预测 8.956 s
  8. 批量测试 13.767 s
  9. 导出证据 9.518 s
  10. 生成检测报告 0.142 s
- 新模型（best epoch 8，`best_val_acc=0.9959349632263184`，VAL 245/246；TEST 489/490 = 0.9979591836734694）。
- 与基线差异（如实记录）：新训练得到的 checkpoint SHA-256 为 `191b31ed5a82f31268fe031dba78f22e5fd246d4d55912d9d3c6cbc245e84c5f`，与仓库提交的主权重 `0e2ec806…` 不同（同一数据/seed 下 GPU 训练存在数值非确定性）；VAL 最优参数、VAL 准确率与 TEST 489/490 均一致。新 exp2 计时为 Linear 486.0257 ms / BallTree 55.5095 ms（8.756×），绝对时间随负载变化。
- 新生成的检测报告：`rose_leaf_detection_report_20261230_020640.html`，6,334,811 bytes，SHA-256 `725ce7b35fcd8b1b3d94d8239b492ae7e1c8906ce956bf9c5a2ebe11bc9d038d`（临时目录；快照与路径记录在 JSON 中）。

## 8. 真实浏览器 GUI 点击 + 打印 PDF

- 重新启动操控台（指向第 7 节刚训练出的临时 artifacts），用 ego-browser 真实打开 `http://127.0.0.1:8798/`：
  - 页面显示：`数据集：已导入（2458 张）`、`模型：已就绪（VAL 99.59%）`、`任务：空闲`；
  - 点击“3. 结果对比”：读取到四方案 91.84% / 98.16% / 99.80% / 99.80%，检索对比 486.026 ms vs 55.510 ms（8.76×），等价门禁 `PASS（0 差异）`；
  - 点击“4. 单图识别”并点击“识别下拉框选中的测试集样本”：页面显示 `识别结果 0 · 黑斑病`、`K=1，β=0，叶容量=16`、`线性扫描 vs 球树等价核验：PASS (0 diffs)`、`黑斑病 9474.3825 1`、`Top-3 1 22 黑斑病 0.010225`；
  - 点击“6. 检测报告”并点击“生成玫瑰花叶病虫害检测报告”：`#reportStatus` 显示 `✅ 检测报告已生成： rose_leaf_detection_report_20261230_021500.html（6334827 字节）`。
- 用 Microsoft Edge 160 headless `--print-to-pdf` 打印该报告：**exit 0**，5,782,207 bytes，`%PDF-1.4`，8 页，SHA-256 `1252eed825936e5e3bd084717e8349603214c002e9cb9c4c1b2208be91624239`；保存为 `artifacts/restricted_checks/rose_gui_report_printed.pdf`。
- 截图：`docs/screenshots/console_fresh_report.png`（174,162 bytes，SHA-256 `00872ecb…`）。完整动作与原始 DOM 文本见 `artifacts/logs/restricted_gui_browser_test.log`。

## 9. DOCX 页面级渲染

- 本机原本无 Word / LibreOffice / pandoc；通过 `sudo apt-get -y --no-install-recommends install libreoffice-writer` 安装 LibreOffice 26.2.7.3（exit 0）。
- `soffice -env:UserInstallation=file:///mnt/c/Users/13998/AppData/Local/Temp/rose_lo_profile --headless --convert-to pdf --outdir <OUT> docs/COURSE_DESIGN_REPORT.docx` → **SOFFICE_EXIT=0**；`pdfinfo` 显示 **Pages: 39**，Title 为《数据结构》课程设计报告：基于机器视觉的玫瑰花叶病虫害检测系统，Author 为 `〔请填写〕`，Producer 为 `LibreOffice 26.2.7.3 (X86_64)`。
- 用 `pdftoppm` 抽查封面、结构表页、图 A1/表 A2 页：`docs/screenshots/course_report_page_01.png`、`course_report_page_10.png`、`course_report_page_17.png`；完整 PDF 副本 `artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf`（2,911,329 bytes，SHA-256 `d2cd0f97b9aba381672774419b234c692f9baead95e385c4378bb90d9dc58c67`）。
- 如实说明：本机没有 Microsoft Word，未在 Word 中核对分页；DOCX 的 `docProps/app.xml` 已去除模板默认的 `Microsoft Macintosh Word` / `<Pages>1</Pages>`，元数据为 `python-docx`。

## 10. GitHub 仓库网页视觉渲染

- 命令：`msedge.exe --headless=new --disable-gpu --no-sandbox --user-data-dir=<TEMP>\edge_profile_github_render --window-size=1440,1100 --virtual-time-budget=15000 --screenshot=docs/screenshots/github_repo_page.png https://github.com/chy747/rose-leaf-disease-detection` → **exit 0**。
- 产物：`docs/screenshots/github_repo_page.png`，1440×1100，140,610 bytes，SHA-256 `9df1d1268ea633fb9a7573e6c8b2fb02e6021f0cb0075a12923408b7bb076d92`；截图显示仓库 public、main 分支、4 commits、根目录文件列表。已通过图片查看确认渲染正常。
- 备注：`--dump-dom` 在同一 Edge 版本中返回 exit 0 但 stdout 0 字节，故以真实渲染截图和 GitHub API 校验为准。

## 11. 未在本轮重跑 / 不适用项

- `scripts/build_dist.py` 与 `scripts/run_dist_pipeline.py`：本轮未重跑（两套仓库外成品系统之前已构建并验收 11/11，记录在 `docs/DIST_DELIVERY.md`、`artifacts/dist/dist_status.json`）。
- 现场答辩与教师填写附录：属于课程现场环节，不适用自动验证。
- Microsoft Word 中的分页核对：本机无 Word，已用 LibreOffice 26.2.7.3 渲染 39 页替代验证。
- 已知非阻断观察（R-19）：当临时目录完全不可用时，`rose_engine test-ds` 在 `rose_run_test_ds` 顶部返回 `ROSE_ERR_IO`（退出码 2），该早退路径不打印错误文本（stdout/stderr 均为空）；`trace-one` 与 `graph-analyze` 会输出明确的 `ROSE_ERR_IO` JSON。正常临时目录（包括 Windows 普通用户 `%TEMP%`）不受影响。
