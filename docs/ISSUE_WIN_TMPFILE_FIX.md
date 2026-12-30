# Windows 非管理员运行时报 `ROSE_ERR_OUT_OF_MEMORY` / `test-ds` exit 2 的根因与修复

> 触发：用户在本机运行 Windows 成品系统 `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win` 时，操控台“系统自检”第 3 步 `rose_engine.exe test-ds` 退出码 2；单图识别 `rose_engine trace-one ...` 返回 `{"command":"trace-one","ok":false,"status":8,"status_name":"ROSE_ERR_OUT_OF_MEMORY","error":"out of memory"}`、退出码 8。用户质疑单图识别是否真实可用。

## 1. 根因（已实测确认）

**不是模型问题、不是数据问题、不是内存不足，而是 Windows 上 MinGW `tmpfile()` 把临时文件建在 `C:\` 根目录，普通非管理员进程无权限创建文件。**

- 用 MinGW gcc 8.1 编译一个最小 C 程序调用标准 `tmpfile()`，再用 `GetFinalPathNameByHandleW` 读取真实路径，输出：
  ```text
  tmpfile path: \\?\C:\tq50
  ```
  即 `tmpfile()` 创建的是当前盘根目录下的文件（`C:\tqNN`）。
- 本会话的 DSH 进程运行在提权上下文（`whoami /groups` 显示 `Mandatory Label\High Mandatory Level`，可写 `C:\` 根目录），因此此前在提权环境中的测试全部通过；用户正常双击启动的控制台是普通中等完整性进程，无法在 `C:\` 根目录创建文件，`tmpfile()` 返回 `NULL`。
- 两个报错正好对应两个调用点：
  1. `c/src/rose_tests.c::rose_run_test_ds`：`FILE *tests_buf = tmpfile(); if (tests_buf == NULL || out == NULL) return ROSE_ERR_IO;` —— `ROSE_ERR_IO` 数值为 2，故系统自检第 3 步显示“退出码 2、耗时 0.1s”。
  2. `c/cli/rose_engine_main.c::cmd_trace_one`：`tmp = tmpfile(); if (nbuf == NULL || tmp == NULL) { ... return print_error("trace-one", ROSE_ERR_OUT_OF_MEMORY, "out of memory"); }` —— 把 `tmpfile()` 失败误报成内存不足（数值 8），故单图识别显示 `ROSE_ERR_OUT_OF_MEMORY`。
- 复现（非管理员受限令牌 `runas /trustlevel:0x20000`，旧版 dist 引擎）：
  ```text
  TEST_DS_EXIT=2
  {"command":"trace-one","ok":false,"status":8,"status_name":"ROSE_ERR_OUT_OF_MEMORY","error":"out of memory"}
  rose_engine trace-one: out of memory (ROSE_ERR_OUT_OF_MEMORY)
  TRACE_ONE_EXIT=8
  ```
  与用户截图完全一致。

## 2. 修复内容

1. 在 `c/include/rose_util.h` 增加 `FILE *rose_tmpfile(void);`。
2. 在 `c/src/rose_platform.c` 实现 `rose_tmpfile()`：
   - Windows：使用 `GetTempPathA` 取得 `%TEMP%`（失败时回退当前目录），以 `_open(..., _O_RDWR | _O_CREAT | _O_EXCL | _O_BINARY | _O_TEMPORARY, ...)` + `_fdopen(fd, "w+b")` 创建；`_O_TEMPORARY` 在关闭时自动删除，不再触碰 `C:\` 根目录。
   - POSIX：在 `$TMPDIR` 或 `/tmp` 下 `mkstemp()`，`fdopen()` 后立即 `unlink()`，关闭时自动释放。
3. 将 `c/src/rose_tests.c`（7 处）与 `c/cli/rose_engine_main.c`（2 处，含 `trace-one`）中的所有 `tmpfile()` 替换为 `rose_tmpfile()`。
4. `cmd_trace_one` 区分错误：`nbuf == NULL` 才报 `ROSE_ERR_OUT_OF_MEMORY`；临时文件创建失败改报 `ROSE_ERR_IO`，错误文本为 `cannot create temporary file for trace`。
5. `c/cli/rose_engine_main.c::cmd_graph_analyze` 处理临时文件失败：`rose_tmpfile()` 返回 `NULL` 时关闭输出文件并报 `ROSE_ERR_IO`（`cannot create temporary file for graph`），不再静默跳过 JSON 并打印 `ok:true`；读取临时文件失败报 `ROSE_ERR_IO`（`cannot read temporary graph output`）。
6. `c/src/rose_tests.c::rose_run_test_ds` 先检查 `out == NULL` 再创建临时文件；若 S1/S2 快照临时文件创建或读取失败，记入失败测试 `s1_snapshot_tmpfile` / `s2_snapshot_tmpfile`，使 `test-ds` 输出 `ok:false` 并返回非零退出码，不再静默降级为 `"{}"`。
7. 重新编译写入所有交付通道：仓库 `build/rose_engine.exe`、`artifacts/release/bin/win/rose_engine.exe`、`artifacts/release/bin/linux/rose_engine`、Windows dist 引擎、WSL dist 引擎与两个 `dist_manifest.json`；并重新生成 `RELEASE_MANIFEST.json`、`artifacts/release/packages/` 压缩包与 GitHub Release 资产。

## 3. 修复后验证（全部真实执行）

- `rose_tmpfile` 行为探针（MinGW C11）：
  ```text
  FOUND_TEMP_FILE=rosetmp_8556_4141218_1.tmp SIZE=0
  FOUND_COUNT=1
  READBACK=hello-rose
  CLOSED
  ```
  即临时文件确实创建在 `%TEMP%`，可写可读，关闭后由 `_O_TEMPORARY` 自动删除。
- Windows 重新编译：`scripts\build.ps1` exit 0；`build/rose_engine.exe` 251,258 bytes，SHA-256 `8eebc066491bcbb1b26ca57075e55949a05e5958c47adabf37801e3e0fdda457`；`version` exit 0、`test-ds` 34/34 exit 0、`test-ae` 两个变体 exit 0（`artifacts/logs/tmpfile_fix_rebuild_repo.log`）。
- WSL CMake + ASan/UBSan 重新编译：`cmake -S . -B build -DROSE_SANITIZE=ON` exit 0、`cmake --build build` exit 0、`version` exit 0、`test-ds` 34/34 exit 0、`trace-one` exit 0（`artifacts/logs/tmpfile_fix_verify_linux.log`）。
- 非管理员受限令牌（把修复后的引擎放到 dist 后重跑同一 `.cmd`）：`test-ds` 输出 34/34、`TEST_DS_EXIT=0`；`trace-one` 输出 `{"command":"trace-one","ok":true,"status":0,...}`、`TRACE_ONE_EXIT=0`（`artifacts/logs/tmpfile_fix_verify.log`）。
- 操控台 HTTP 真实调用（修复后的 Windows dist 引擎）：
  - `selfcheck`：state=success，exit 0，3/3 步成功（含 `test-ds` exit 0）；
  - `/api/predict_sample {"sample_id":6}`：`0 黑斑病`，Top-1 sample 22，距离 0.0102248606577281；
  - `/api/predict_image` 上传 `Dry_Leaf (4).jpg`：`2 干叶`，Top-1 sample 727，距离 1.46243078982617E-07；
  - 日志：`artifacts/logs/tmpfile_fix_console_verify.log`。
- 临时文件不可用时的错误路径（强制把 `TEMP`/`TMP` 指向不存在的 `Z:\no_such_rose_dir`）：
  - `trace-one`：`{"command":"trace-one","ok":false,"status":2,"status_name":"ROSE_ERR_IO","error":"cannot create temporary file for trace"}`，退出码 2；
  - `graph-analyze`：`{"command":"graph-analyze","ok":false,"status":2,"status_name":"ROSE_ERR_IO","error":"cannot create temporary file for graph"}`，退出码 2；
  - `test-ds`：退出码 2（`ROSE_ERR_IO`）；
  - Linux ASan 构建配合 `TMPDIR=/nonexistent_rose_tmpdir` 同样得到 `graph-analyze` exit 2 且 stdout 为上面的 `ROSE_ERR_IO` JSON；正常临时目录下 `graph-analyze` exit 0、`ok:true`。
- Release 证据（重建后）：`RELEASE_MANIFEST.json` `built_at=2026-12-30T10:17:05+08:00`；Windows Release 引擎 251,258 bytes / SHA-256 `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d`；Linux Release 引擎 169,024 bytes / SHA-256 `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1`；Release 引擎 11/11 验收 PASS（timestamp `2026-12-30 10:16:56`）；Release 单图预测 R00005 → `0 黑斑病`、Top-1 22、dist `0.010224860657728131`、`PASS (0 diffs)`。
- 最终压缩包：`rose-release-1.0.0-win-x64.zip` 3,299,752 bytes / SHA-256 `db533e49a340ce55ae6f3dfe17473a23074ee3d511f1e3716d323cbb7ce434aa`；`rose-release-1.0.0-linux-x64.tar.gz` 3,293,325 bytes / SHA-256 `aab966f8515a65071bf9636a11c25059aaa31dd956b7bbb533b689f984489b14`；解压后 `sha256sum -c SHA256SUMS.txt` 与双端引擎 `version`/`test-ds` 均 exit 0。
- Dist 证据：Windows dist 引擎 251,258 bytes / SHA-256 `4460ed49…`；WSL dist 引擎 169,024 bytes / SHA-256 `64526be3…`；`artifacts/dist/dist_status.json` 已重新生成，`both_dist_exist / both_isolated_from_repo / both_build_selfcheck_passed / both_pipeline_passed / both_acceptance_passed` 全部 `true`。

## 4. 结论

单图识别功能真实可用；旧版在 Windows 普通（非管理员）用户下因 `tmpfile()` 写 `C:\` 根目录失败而不可用，并因错误码复用被误报为 `ROSE_ERR_OUT_OF_MEMORY`。修复后，在普通受限令牌下 `test-ds`、`trace-one`、操控台系统自检与上传图片单图识别均实际通过；临时文件不可用时 `trace-one`、`graph-analyze`、`test-ds` 均明确报 `ROSE_ERR_IO`（退出码 2），不再出现虚假成功。建议用户使用包含本修复的新版 dist 引擎（`artifacts/release` 或更新后的 `rose-detect-dist-win` / `rose-detect-dist-linux`）。
