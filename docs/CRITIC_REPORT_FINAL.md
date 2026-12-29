# 最终交付独立 Critic 审查报告（CRITIC_REPORT_FINAL）

[PUA-DIAGNOSIS] 问题是：需要对 CF-01…CF-05 的修复做独立复核，并确认多方向检索、AVX2 opt-in、74 项 Python 测试、C11 原生测试、仓库外 Windows/WSL 两套成品系统、仪表盘与证据链继续满足交付要求；证据是：本报告全部命令均为真实执行，输出与退出码逐项记录，修复项均有磁盘字节/SHA-256 与运行时输出佐证；下一步动作是：逐项给出复核结论与最终裁决。

▎[⬜ Jobs 味] A players hire A players. 功能能跑只是入场券，证据链里对不上的数字同样不能签收——这份报告只认磁盘上的真实字节、真实退出码和可复现命令。

- 角色：最终交付独立的只读 Critic（Red-Team 终审）
- 审查时间：首轮 2026-12-29 06:27–06:52；CF-01…CF-05 复核 2026-12-29 06:55–07:07（Asia/Shanghai）
- 审查仓库：`C:\Users\13998\OneDrive\Desktop\123`（不是 Git 工作区，`git status` 返回 `fatal: not a git repository`）
- 审查性质：只读核验；唯一写入的本仓库文件为本报告 `docs/CRITIC_REPORT_FINAL.md`
- 审查原则：只采信本轮实际命令输出、退出码、文件字节与 SHA-256；不修改源码、测试、artifacts、dist 或其它文档

## 总体裁决：**APPROVE**

核心功能与两套仓库外成品系统均已真实跑通：74 项 Python 测试全部通过、C11 `test-ds` 34/34、`test-ae` A–E 正确、仓库验收 11/11 PASS、AVX2 opt-in 复测通过、Windows 与 WSL 两套 dist 的 9 步流水线与 11/11 验收均有真实落盘产物，且两套 dist 均能真实完成单图推理。

上一轮提出的 5 项 REJECT 工单（CF-01…CF-05）已逐项独立复核并全部关闭：测试日志现已完整覆盖 7 个测试文件共 74 项且均 `EXIT_CODE=0`；优化报告改为 8/8 并已重建嵌入的 dashboard；报告 04 的检索计数已纠正；两套 dist 的产物规模已写明验收前后口径；两个 dist 的 venv 已通过 `sitecustomize.py` 隔离宿主 editable finder，裸 `python -I` 与正式 launcher 均从 dist 导入并运行成功。本轮未发现新的阻断项。

---

## 1. 被审查产物快照

本轮复核开始时仓库共 277 个文件、185,771,179 bytes（包含上一次报告及与任务相关的归档/缓存文件）；复核过程中的临时输出全部在系统临时目录。写入本报告之前，与本轮初始快照逐文件比对结果为 `added=[] removed=[] changed=[]`；唯一被更新的仓库文件即为本报告。以下为关键文件当前元数据（mtime 为 UTC）。

### 1.1 文档

| 路径 | bytes | SHA-256 | mtime (UTC) |
| --- | ---: | --- | --- |
| `README.md` | 54745 | `54e4ed66c7b9a801821bbd083686c2a8dab4cd1190b4da172d429a047686b1ee` | 2026-12-28 22:59:21 |
| `docs/SPEC.md` | 82077 | `b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37` | 2026-12-28 14:53:35 |
| `docs/OPTIMIZATION_REPORT.md` | 54283 | `765798158a5b26624c14e7cc4900d9c98804f58e976dfe7e7bf0a52f16c82ead` | 2026-12-28 23:00:05 |
| `docs/DIST_DELIVERY.md` | 17191 | `5757cfa59681f5b72ca33439e63d3afce322389ebbfb8492f10a88b88b72c99b` | 2026-12-28 22:58:39 |
| `docs/DELIVERY_RECORD.md` | 11214 | `9b660174e6947b6734296090058de71845b5169e1af2a453d3db9a538f7ec8aa` | 2026-12-28 22:59:21 |
| `docs/CRITIC_REPORT_OPTIMIZATION.md` | 16798 | `83ca188769bbe909cf797de92716b2809ce1aeb8f5283b7bd90e0706eba3c461` | 2026-12-28 20:19:47 |
| `docs/research/01_retrieval_indexing_c.md` | 95010 | `d2ccdd2a7af9cff45bfdc4a90a29b84d45259b654c63eb2ca2d6e1e16b78a4d6` | 2026-12-28 21:05:11 |
| `docs/research/02_metric_learning_inference.md` | 67834 | `6f19a75677917aaef1b89ac130069f95f28eb484957cc481b3a5e8a6a8538468` | 2026-12-28 20:50:28 |
| `docs/research/03_runtime_build_packaging.md` | 93208 | `a3ffd33ef21899c31d21086f90a880ebca68fe772ecd06310e03b794382946f7` | 2026-12-28 20:57:11 |
| `docs/research/04_visualization_testing_engineering.md` | 102351 | `10b401a17c579bc0786a7c8d7f2a20c8a184d3ad2ff015a8bfa13d05ecee4abb` | 2026-12-28 22:27:57 |
| `docs/research/05_COMPARISON_AND_DECISIONS.md` | 117355 | `5312fd86bf5b933fe00884638b7a2191074734caaeca1d3181178afa3410b6c7` | 2026-12-28 21:24:18 |

### 1.2 源码与构建产物

| 路径 | bytes | SHA-256 | mtime (UTC) |
| --- | ---: | --- | --- |
| `c/src/rose_scaler.c` | 16138 | `562258c8029587703f3500d13eef351f8b15487398dd0c1b526e5c9005f0c857` | 2026-12-28 21:23:30 |
| `scripts/eval_avx2_opt_in.py` | 12029 | `0741703de077cacd455c10e48381a17a6b48fe7a11838c9e18b508d2f98e0e86` | 2026-12-28 21:27:50 |
| `scripts/build_dist.py` | 19106 | `64a0d72c2d892c07f5b636b76af3406ad77da4ed76c1a97f6dab8e3d74864cab` | 2026-12-28 22:55:20 |
| `scripts/run_dist_pipeline.py` | 18218 | `b5ad7efb8571e4c0f44a505f1747fdda614e45b2e4343f16f98cef183da7e7c9` | 2026-12-28 21:30:58 |
| `scripts/build_dist_status.py` | 6721 | `22160cdac38595cbeddd477d838cf81f7fd3e23997e86b728027d61ad05c0477` | 2026-12-28 22:23:48 |
| `rose_detect/report.py` | 154113 | `e6bdb2201f9c164926d0af2840e5e7e5c5d0be49b3ba6784bd7a440b8e9b8dac` | 2026-12-28 21:31:58 |
| `tests/test_report.py` | 46920 | `dc9a9723fde645b1e00d895570e2574112f5c323ef8070be4eee5d3caa068887` | 2026-12-28 21:31:29 |
| `tests/test_artifacts_integrity.py` | 26838 | `9a7ac2a41febd40b9defb6e6d83084fbc108c61fe77d66640afb7009ef6968cd` | 2026-12-28 21:40:14 |
| `build/rose_engine.exe` | 248940 | `fbc1d288637d3030aa74a57edb419173584454f34b88d5776234809f557fc3b0` | 2026-12-28 21:23:49 |

### 1.3 仓库 artifacts 与 dist 关键产物

| 路径 | bytes | SHA-256 | mtime (UTC) |
| --- | ---: | --- | --- |
| `artifacts/exp2/bench.json` | 4929 | `18802495991e15a8e388856853fff35d451a35c70f544233f2a760b12ad81695` | 2026-12-28 19:30:52 |
| `artifacts/optimization/bench_before_distance_unroll.json` | 4942 | `25318c26d30b925304631e384ed1d6561b1fcca542f4c15ed72c7158386db5da` | 2026-12-28 18:22:11 |
| `artifacts/optimization/leaf_size_sweep.json` | 16983 | `282480b09bf36d86d43d04e16303990f5852bbd69d6c44c4659d00e89b0298c0` | 2026-12-28 19:36:00 |
| `artifacts/optimization/tta_ensemble_probe.json` | 10153 | `65e5ecb33ee98031cd89c7bfd915daaf212c75f016b1d5f5b77e7973074f976f` | 2026-12-28 19:37:31 |
| `artifacts/optimization/channels_last_probe.json` | 4970 | `b6b44d0d255894a168a1cee2a61486b8b637bcb47238ffb964cb20e64b8b7b69` | 2026-12-28 20:06:16 |
| `artifacts/optimization/avx2_opt_in/avx2_opt_in_probe.json` | 8145 | `94a09e8cd5f8f0f56feeaab7d2a8ddbea5031a8b2d1c2048640493e8776536a5` | 2026-12-28 21:28:30 |
| `artifacts/optimization/avx2_opt_in_wsl/avx2_opt_in_probe.json` | 7955 | `899f78e5a570aedcaf2f905a52ccb16e83decf97d8c39a646c85221761dc95d8` | 2026-12-28 21:30:08 |
| `artifacts/optimization/microbench_distance.c` | 1694 | `6dcd95cb1ebb27d93d820a2e0502c4f4a1c174d7751b1118cb4bf35448791e11` | 2026-12-28 19:37:58 |
| `artifacts/optimization/microbench_distance.txt` | 503 | `d6a01769dc9993b3f28ed54732f0795a8542842c1cf074ec22c95cb8fd6b80b5` | 2026-12-28 19:37:59 |
| `artifacts/acceptance/acceptance_report.json` | 12841 | `a437b3123d2b03d2c46d0d7edab751af204512b1b8a45e701a08d6d2059a7ad5` | 2026-12-28 22:59:44 |
| `artifacts/report/dashboard.html` | 11483358 | `36c7ad8a6f22379c7084bfdb9c3f6f0313bf68042ddc81533f65011903a9354f` | 2026-12-28 23:00:17 |
| `artifacts/logs/build_report.log` | 365 | `b372fda046a6ea9526cceaeef244b5431ec3c8ca691c3715a9122ee8a826c8e2` | 2026-12-28 23:00:17 |
| `artifacts/logs/python_tests.log` | 11577 | `0a4580172f61e08611bff62b1accb2ef648f4b28b1055f79e0d25ccdc95e409e` | 2026-12-28 22:56:53 |
| `artifacts/logs/test_cli_smoke.log` | 2424 | `73427de8bcebb57c094982013c71a7cd54299dda5ac7d20df183c08ca549a797` | 2026-12-28 22:57:35 |
| `artifacts/logs/test_report.log` | 1041 | `37f78160e4f396afc7bb0a3db9f938fc56dbbd5f5a6eef3fdd8bde980d810aeb` | 2026-12-28 22:57:37 |
| `artifacts/logs/test_artifacts_integrity.log` | 1010 | `2e3f9ab3698c9dc80ab0da4d8a7a35e3ef504549c3125654218ecca8019495d6` | 2026-12-28 22:57:38 |
| `artifacts/dist/dist_status.json` | 17791 | `87518d206755b2d16c1d2a4a36acfb1fc8eb6c09dc48c9b25bc52c0e8fde08ec` | 2026-12-28 22:24:22 |
| `artifacts/evidence/evidence_index.json` | 4530 | `b786bdeb7d10caa4d4916a0aa3125f85d8b245bbc8a62153f813e1f4ddb5a6eb` | 2026-12-28 22:59:38 |
| `artifacts/evidence/asan_ubsan_run.txt` | 1672 | `39e27e9ac419271256e566bfe31f8a85a4c5b92898515a8dea350b0a59c8ddb8` | 2026-12-28 20:09:46 |
| `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\dist_manifest.json` | 6417 | `0725518473592f07c482b1378993205a37e400f42cd8e6dd83f23c46f7be55bc` | 2026-12-28 22:24:00 |
| `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe` | 248940 | `84437b5997617723008c1066da429efde7c44750ce7a588e2e2d6dcd2a7cd662` | 2026-12-28 22:24:00 |
| `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\pipeline_summary.json` | 19151 | `90f32f5be6a7ae77daa1d166877e741d52a763dcbb15c438840b3e14809b2cd5` | 2026-12-28 21:58:59 |
| `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts\acceptance\acceptance_report.json` | 13696 | `970a2a7e2ae3cac3aa3a287850c2634ea739e17b22e2fc59c593e6a02196d1ce` | 2026-12-28 21:59:34 |
| `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt` | 113449035 | `90a1f1946a4012521c2356f62d078f506eac2c16a136c17af2e44e1068c5cbb1` | 2026-12-28 21:52:57 |
| `\\wsl.localhost\Ubuntu\home\chy\rose-detect-dist-linux\dist_manifest.json` | 6111 | `506b8703e02d10017cea7a809e62bd5b52491bc7f8e5667ab0a9a30c296f80f3` | 2026-12-28 22:24:05 |
| `\\wsl.localhost\Ubuntu\home\chy\rose-detect-dist-linux\engine\rose_engine` | 168832 | `1729cafad56d483fa753d0ad9e104c7d3296dd04aa7906b54c64441a64593ed0` | 2026-12-28 22:24:04 |
| `\\wsl.localhost\Ubuntu\home\chy\rose-detect-dist-linux\run\pipeline_summary.json` | 17069 | `654dd04579c908428b9c8abb45a3ed5581541db1acacbd90d1d1ae9c00b9445a` | 2026-12-28 22:21:42 |
| `\\wsl.localhost\Ubuntu\home\chy\rose-detect-dist-linux\run\artifacts\acceptance\acceptance_report.json` | 13201 | `5617da511b2bd7db1ee7ef86090145d5d9bdffdf89d185dd18a376218be2cad8` | 2026-12-28 22:22:37 |
| `\\wsl.localhost\Ubuntu\home\chy\rose-detect-dist-linux\run\artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt` | 113449035 | `5a24d293c20e0bce747e21476afc3051254f1698be305c7e779da92f62c76929` | 2026-12-28 22:15:44 |
| `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\.venv\Lib\site-packages\sitecustomize.py` | 786 | `47e405b092c8d9a1a34edfed11283af41323bbd2e5ab5ee1992a32e73c40f4a1` | 2026-12-28 22:55:28 |
| `\\wsl.localhost\Ubuntu\home\chy\rose-detect-dist-linux\.venv\lib\python3.13\site-packages\sitecustomize.py` | 786 | `47e405b092c8d9a1a34edfed11283af41323bbd2e5ab5ee1992a32e73c40f4a1` | 2026-12-28 22:55:30 |

---

## 2. 逐项检查表

### 2.1 测试完整性、C11 原生测试与验收

| 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | ---: | --- | --- | --- |
| Python 3.12 | `python --version` | 0 | `Python 3.12.14` | 通过 | 命令输出 |
| 数据治理测试 | `python -B tests\test_data_governance.py` | 0 | `Ran 12 tests in 1.523s` / `OK` | 通过（12/12） | 命令输出 |
| 传统特征测试 | `python -B tests\test_traditional.py` | 0 | `Ran 16 tests in 0.829s` / `OK` | 通过（16/16） | 命令输出 |
| 编码器测试 | `python -B tests\test_encoder.py` | 0 | `TOTAL: 7 passed, 0 failed in 19.82s` | 通过（7/7） | 命令输出 |
| 绘图测试 | `python -B tests\test_plots.py` | 0 | `Ran 15 tests in 7.028s` / `OK`；`[font] selected = Microsoft YaHei` | 通过（15/15） | 命令输出 |
| CLI 冒烟测试 | `python -B tests\test_cli_smoke.py` | 0 | `Ran 9 tests in 38.918s` / `OK`；9 个 `[CLI-SMOKE]` 步骤全部 `exit=0` | 通过（9/9） | 命令输出 |
| 报告测试 | `python -B tests\test_report.py` | 0 | `Ran 8 tests in 2.089s` / `OK`（本轮复核重跑） | 通过（8/8） | 命令输出 |
| artifacts 完整性测试 | `python -B tests\test_artifacts_integrity.py` | 0 | `Ran 7 tests in 0.300s` / `OK`；`[test_artifacts_integrity] tests=7 failures=0 errors=0 skipped=0`；`parsed 65 JSON files`（本轮复核重跑） | 通过（7/7） | 命令输出 |
| Python 测试合计 | 以上 7 个文件求和 | 均 0 | `12 + 16 + 7 + 15 + 9 + 8 + 7 = 74` 项全部通过 | 通过（74/74） | 命令输出；`artifacts/logs/python_tests.log` |
| 归档测试日志完整性（CF-01 复核） | Python 只读解析 `artifacts/logs/*.log` | 0 | `python_tests.log`（11577 bytes）含 7 个测试段：12/16/7/15/9/8/7，合计 74，全部 `EXIT_CODE=0`；`test_cli_smoke.log` `Ran 9 tests in 42.269s OK`；`test_report.log` `Ran 8 tests in 2.136s OK`；`test_artifacts_integrity.log` `Ran 7 tests in 0.504s OK`；README §11.1 列出四个日志，四个文件均存在 | **通过（CF-01 已关闭）** | `artifacts/logs/python_tests.log`、`test_cli_smoke.log`、`test_report.log`、`test_artifacts_integrity.log` |
| C11 `test-ds` | `.\build\rose_engine.exe test-ds` | 0 | `{"command":"test-ds","ok":true,"summary":{"total":34,"passed":34,"failed":0},...}` | 通过（34/34） | 命令输出 |
| C11 `test-ae` | `.\build\rose_engine.exe test-ae --e-dist 2.0 --trace` | 0 | `ok=True e_dist=2`；K=3 `pred_label=1` `霜霉病` `votes=[0,2,0,1,0]` `sorted_neighbors=[(1003,1),(1004,1),(1002,2)]`；K=1 `pred_label=3` `健康叶`；e-dist=1.5 K=3 `pred_label=1` `votes=[1,1,0,1,0]` `tie_break_level=3` | 通过（A–E 与手算一致） | 命令输出 |
| 仓库验收报告（只读核对） | 读取 `artifacts/acceptance/acceptance_report.json` | 0 | `passed=True total=11 passed_count=11 failed_count=0 timestamp=2026-12-29 06:59:44`；exp2 detail `linear_median=425.139ms balltree_median=47.277ms`；`verify-equiv samples=490 diffs=0`；文件 SHA-256 `a437b3123d2b03d2c46d0d7edab751af204512b1b8a45e701a08d6d2059a7ad5` | 通过（11/11） | `artifacts/acceptance/acceptance_report.json` |
| 仓库验收独立重跑（不写仓库 artifacts） | `python -B scripts\acceptance_check.py --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros" --artifacts artifacts --out-dir "C:\Users\13998\AppData\Local\Temp\critic_acceptance_round2_3103ca20"` | 0 | 11 行 `[PASS]`；末行 `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}` | 通过（11/11）；该脚本读取已有 `artifacts/exp2/bench.json`，因此另行实跑了鉴权 bench/verify-equiv | 临时目录 `C:\Users\13998\AppData\Local\Temp\critic_acceptance_round2_3103ca20\acceptance_report.json` |

### 2.2 四方向联网检索真实性

统计命令（Python 只读解析 `docs/research/*.md`）与本轮现场抽查结果：

- `01_retrieval_indexing_c.md`：**7 组唯一 Brave 查询**，7/7 标为 HTTP 200；§8 表共 33 行记录（1 行为重定向链），其中 28 个 HTTP 200 = 7 Brave + 21 一手/参考，另有 2 个 403、2 个 404、2 个 PDF 不支持；有横向对比表 §4 与 5 个候选改进。
- `02_metric_learning_inference.md`：**7 组唯一 Brave 查询**，7/7 HTTP 200；附录 A 列出 45 次抓取，43 个 HTTP 200（7 Brave + 36 一手/文档），1 个 403，1 个跨域重定向；有横向对比表 §4 与 6 个候选。
- `03_runtime_build_packaging.md`：**11 组唯一 Brave 查询**（Q1–Q11），11/11 HTTP 200；§3 一手来源表 31 行（27 个 HTTP 200、4 个 HTTP 404），并有横向对比表 §4 与隔离打包方案；50 个唯一 URL 的汇总数未逐一重新联网抓取。
- `04_visualization_testing_engineering.md`：**6 组唯一 Brave 查询（7 次调用）**，6/6 查询均标 HTTP 200；§2 有 31 条 `- URL：... — HTTP 200` 的一手来源条目，另加 `https://gradio.app/quickstart/` HTTP 200（空正文），因此至少记录 **32 个一手 HTTP 200**；失败记录含 3 个 404、1 个 403、1 个跨域重定向。有横向对比表 §4 与 C1–C7 候选。`docs/OPTIMIZATION_REPORT.md:74` 已更新为这一正确口径（CF-03 已关闭）。
- `05_COMPARISON_AND_DECISIONS.md`：`U01`–`U47` 共 **47 个唯一编号，无缺号、无多余编号**；有跨方向比较表与逐项采纳/拒绝裁决。

Brave 查询总数核对：`7 + 7 + 11 + 6 = 31`，与 `README.md:21`、`docs/OPTIMIZATION_REPORT.md:71-74` 的声称完全一致（04 的 6 组唯一查询对应 7 次调用）。

| 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | ---: | --- | --- | --- |
| Brave 查询计数 | Python 只读脚本解析 `docs/research/*.md` 中 `https://search.brave.com/search?q=` | 0 | `01: 7`、`02: 7`、`03: 11`、`04: 6`（排除说明性占位 `...`）；合计 31 | 通过（与 7+7+11+6 一致） | 命令输出；`docs/research/01…04` |
| Brave 现场抽查 | `web_fetch("https://search.brave.com/search?q=exact+nearest+neighbor+ball+tree+pruning+lower+bound")` | —（工具返回成功，非 shell 退出码） | `Fetched https://search.brave.com/search?q=exact+nearest+neighbor+ball+tree+pruning+lower+bound (HTTP 200)`；页面实际出现 PracHub 的 ball-tree 问答、arXiv 2302.10626 等与 01 文档 Q1 一致的结果 | 通过（真实联网检索，非仅凭记忆） | 本轮工具输出 |
| 一手来源现场抽查 | `web_fetch("https://scikit-learn.org/stable/modules/neighbors.html")`、`web_fetch("https://docs.pytorch.org/docs/2.16/generated/torch.autograd.grad_mode.inference_mode.html")`、`web_fetch("https://arxiv.org/abs/2302.10626")` | —（工具返回成功） | 三次均输出 `Fetched ... (HTTP 200)`；页面正文分别包含 01/02/03 引用的 BallTree/leaf_size、inference_mode、2302.10626 摘要内容 | 通过（抽查 1 个 Brave + 3 个一手来源均 HTTP 200） | 本轮工具输出 |
| MCP fetch 限制记录 | `mcp__fetch__fetch` 请求上述 Brave/scikit-learn/pytorch/arxiv URL | —（工具报错，无 shell exit code） | 4 次均 `Refused to fetch ... resolves to 198.18.1.94/198.18.1.81/198.18.1.99/198.18.1.82, which is not a public address`；改用 `web_fetch` 后均 HTTP 200 | 受限但已绕开，非交付缺陷 | 本轮工具输出 |
| 文档结构与候选 | 读取 5 份 research 文档并解析标题/表格/U 编号 | 0 | 5 份均含横向对比表与候选/裁决章节；05 含完整 U01–U47 | 通过 | `docs/research/01…05` |
| 报告 04 计数修复复核（CF-03） | `python -B -c "import pathlib; t=pathlib.Path('docs/research/04_visualization_testing_engineering.md').read_text(encoding='utf-8'); s=t.split('## 2. 一手来源笔记')[1].split('### 2.4')[0]; print('url_bullets=',sum(1 for l in s.splitlines() if l.strip().startswith('- URL：'))); print('gradio_quickstart_200=', 'gradio.app/quickstart/' in s and 'HTTP 200' in s); print('failure_404=',s.count('HTTP 404'),'failure_403=',s.count('HTTP 403'))"` | 0 | `url_bullets= 31`；`gradio_quickstart_200= True`；`failure_404= 3 failure_403= 1`；`docs/OPTIMIZATION_REPORT.md:74` 内容与之一致，旧的“33 个一手来源中 28 个 HTTP 200”已删除 | **通过（CF-03 已关闭）** | `docs/OPTIMIZATION_REPORT.md:74`、`docs/research/04_visualization_testing_engineering.md` |

### 2.3 AVX2 opt-in 与默认纯 C11

| 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | ---: | --- | --- | --- |
| 源码宏条件 | 读取 `c/src/rose_scaler.c:9-38,40-49` | 0 | 第 9 行：`#if (defined(__x86_64__) || defined(_M_X64)) && (defined(__GNUC__) || defined(__clang__)) && defined(ROSE_ENABLE_AVX2_KERNEL) && (ROSE_ENABLE_AVX2_KERNEL != 0)`；第 10 行 `#include <immintrin.h>`；第 35 行 `_mm256_zeroupper();`；第 42 行 `if (__builtin_cpu_supports("avx2"))` | 通过 | `c/src/rose_scaler.c` |
| 预处理隔离 | `gcc -std=c11 -E -Ic\include c\src\rose_scaler.c` / `-DROSE_ENABLE_AVX2_KERNEL=0` / `-DROSE_ENABLE_AVX2_KERNEL=1` 并检索 `rose_l2_distance_avx2`/`_mm256_` | 0 / 0 / 0 | `default_has_avx2_symbol=False`；`macro0_has_avx2_symbol=False`；`macro1_has_avx2_symbol=True` | 通过（默认构建不编译 AVX2 分支） | 命令输出 |
| 二进制指令集检查 | `objdump -d <exe>` 检索 `ymm`/`vzeroupper`/`vsubpd`/`vmulpd`/`vaddpd`/`vcvtps2pd` | 0 / 0 / 0 | `build\rose_engine.exe` 0 匹配；`artifacts\optimization\avx2_opt_in\rose_engine_default.exe` 0 匹配；`...\rose_engine_avx2.exe` 8 匹配（含 `vcvtps2pd ... %ymm0`、`vsubpd %ymm2,%ymm0,%ymm0`） | 通过（默认/AVX2 二进制实际不同） | 命令输出 |
| AVX2 A/B 独立复测 | `python -B scripts\eval_avx2_opt_in.py --repo-root . --artifacts artifacts --out-dir "C:\Users\13998\AppData\Local\Temp\critic_avx2_eb32d28b"` | 0 | `compiled default exit=0 avx2 exit=0`；default Linear `434.982 ms` / BallTree `48.984 ms`；avx2 Linear `197.559 ms` / BallTree `29.740 ms`；`linear_speedup=2.2018`、`balltree_speedup=1.6471`、`deterministic_counters_equal=true`、`both_equivalence_gates_passed=true`；两套均 `test-ds 34/34`、`verify-equiv 490/0`、`max_distance_diff=0` | 通过 | 临时目录 `C:\Users\13998\AppData\Local\Temp\critic_avx2_eb32d28b\avx2_opt_in_probe.json` |
| 已归档 Windows probe 对照 | 读取 `artifacts/optimization/avx2_opt_in/avx2_opt_in_probe.json` | 0 | Windows MinGW gcc 8.1.0：default `431.7559 / 49.9682 ms` → avx2 `201.4249 / 29.2527 ms`，加速 `2.1435× / 1.7082×`；`test-ds 34/34`，`verify 490/0`；确定性计数 `linear_avg_dist_calcs=8585`、`balltree_avg_dist_calcs=703.361224489796`、`nodes_visited=122846`、`nodes_pruned=28533`、`points_pruned_annular=114293`、`prune_rate=0.23226641486088273`，default 与 avx2 全等 | 通过（与文档量级/结果一致） | `artifacts/optimization/avx2_opt_in/avx2_opt_in_probe.json` |
| 已归档 WSL probe 对照 | 读取 `artifacts/optimization/avx2_opt_in_wsl/avx2_opt_in_probe.json` | 0 | WSL GCC 15.2.0：default `453.0203 / 47.4364 ms` → avx2 `164.4446 / 23.2912 ms`，加速 `2.7549× / 2.0367×`；`test-ds 34/34`，`verify 490/0`；确定性计数同上完全一致 | 通过（确定性计数与 Windows 完全相同） | `artifacts/optimization/avx2_opt_in_wsl/avx2_opt_in_probe.json` |
| 默认二进制等价门禁（现场） | `.\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort --split test --out "C:\Users\13998\AppData\Local\Temp\critic_default_build_79838134\verify_equiv.json"` | 0 | `ok=true status=0 samples_checked=490 differences=0 prediction_mismatches=0 topk_mismatches=0 max_distance_diff=0 tolerance=1e-9`；lookup `9321` 样本 `0` mismatch | 通过 | 命令输出 |
| 默认二进制 bench（现场） | `.\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --sizes 500 --out "C:\Users\13998\AppData\Local\Temp\critic_default_build_79838134\bench.json"` | 0 | `linear_median_ms=430.19060000032187`、`balltree_median_ms=48.140600003302097`、`linear_avg_dist_calcs=8585`、`balltree_avg_dist_calcs=703.36122448979597`、`prune_rate=0.23226641486088273`、`equivalence_gate=PASS`；trials Linear `430.1906/441.3590/426.7951`，BallTree `48.7692/48.1406/48.0690` | 通过（约 425/47 ms 量级） | 命令输出 |

### 2.4 Windows 成品系统（仓库外）

| 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | ---: | --- | --- | --- |
| 仓库外与 manifest | Python 只读校验 `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win` | 0 | `under_repo=False`；manifest `rose_detect.dist_manifest.v1`、`version=1.0.0`、`built_at=2026-12-28T22:24:00Z`；engine `248940 bytes` SHA-256 `84437b5997617723008c1066da429efde7c44750ce7a588e2e2d6dcd2a7cd662` 与磁盘一致；16/16 `package_files` 字节数和 SHA-256 全部一致；预训练权重 `114419221 bytes` SHA-256 一致；`self_checks_passed=True` | 通过 | `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\dist_manifest.json` |
| 版本命令 | `& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-detect.cmd" --version` | 0 | `rose-detect 1.0.0` | 通过 | 命令输出 |
| dist 引擎自检 | `& "$win\engine\rose_engine.exe" version`；`& "$win\engine\rose_engine.exe" test-ds` | 0；0 | `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}`；test-ds `ok=true summary={"total":34,"passed":34,"failed":0}` | 通过 | 命令输出 |
| `python -I` 导入位置（bootstrap 等价） | `"$win\.venv\Scripts\python.exe" -I -`，脚本先 `sys.path.insert(0, r"$win\app")` 再 `import rose_detect` | 0 | `rose_detect.__file__=C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\app\rose_detect\__init__.py`；`under_dist=True`；`under_repo=False` | 通过（按 `bootstrap.py` 契约） | 命令输出 |
| 裸 `.venv python -I`（CF-05 复核） | `"$win\.venv\Scripts\python.exe" -I -B -`，脚本直接 `import rose_detect`，不插入 `dist\app` | 0 | `rose_detect.__file__=C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\app\rose_detect\__init__.py`；`under_dist=True`；`under_repo=False`；`editable_finders=[]`；`sys_path_head=['C:\\Users\\13998\\OneDrive\\Desktop\\rose-detect-dist-win\\app', ...]` | **通过（CF-05 已关闭）**；dist `.venv\Lib\site-packages\sitecustomize.py`（786 bytes，SHA-256 `47e405b0…`）在 site 初始化时置顶 dist/app 并移除宿主 editable finder | 命令输出；`C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\.venv\Lib\site-packages\sitecustomize.py` |
| 正式 launcher 抗 `PYTHONPATH` | `PYTHONPATH=C:\Users\13998\OneDrive\Desktop\123 rose-detect.cmd --version`（cwd=`%TEMP%`） | 0 | `rose-detect 1.0.0`；bootstrap 通过来源断言 | 通过 | 命令输出 |
| `predict-one --help` | `& "$win\rose-detect.cmd" predict-one --help` | 0 | 显示 `--image/--encoder-ckpt/--train-bank/--scaler/--k/--beta/--retrieval-mode/--leaf-size/--out-json/--trace-out/--device/--engine` | 通过 | 命令输出 |
| Windows dist 真实单图推理 | `& "$win\rose-detect.cmd" predict-one --image "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg" --encoder-ckpt "$win\run\artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt" --train-bank "$win\run\artifacts\features\deep_trained\features_deep_trained256.bin" --scaler "$win\run\artifacts\validate\scaler.bin" --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --out-json "C:\Users\13998\AppData\Local\Temp\critic_win_predict_e7612a82\pred_one.json" --trace-out "C:\Users\13998\AppData\Local\Temp\critic_win_predict_e7612a82\trace_one.json"` | 0 | `pred_label=0`、`pred_en=Black Spot`、`pred_zh=黑斑病`、`k_used=1`、`top1 sample_id=22`、`dist=0.010224860657728131`；`ops`: `dist_calcs=420, comparisons=486, nodes_visited=189, nodes_pruned=45, points_pruned_annular=246`；写出的临时 JSON 8377 bytes | 通过（预测合理且与 pipeline 一致） | `C:\Users\13998\AppData\Local\Temp\critic_win_predict_e7612a82\pred_one.json` |
| Windows pipeline 产物核对 | 解析 `run/pipeline_summary.json` | 0 | `passed=True`；9 步 `exit=0`；`config.device=cuda`、`train_mode=full`；`accounting_totals={received:2458,excluded:5,train_orig:1717,val:246,test:490,train_aug:6868,manifest_rows:9321}`；`train_encoder.best_epoch=8`、`best_val_acc=0.9959349632263184`、`best_val_margin_ratio=1154.974109020147`、`num_params_total=28346208`、`train_rows=8585`、`val_rows=246`、`test_rows_excluded_from_training=490`；`validate_best.k=1,beta=0,accuracy=0.9959349593495935`；`predict_batch.correct=489,total=490,accuracy=0.9979591836734694`；`exp2_linear=470.70549999922514 ms`、`exp2_balltree=52.491899996995926 ms`；`artifact_files.json_count=29,csv_count=22,total_bytes=169810390` | 通过（与 `DIST_DELIVERY.md` 数字及验收前口径一致，见 CF-04 关闭项） | `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\pipeline_summary.json` |
| Windows dist 验收 | 读取 `run/artifacts/acceptance/acceptance_report.json` | 0 | `passed=True total=11 passed_count=11 failed_count=0 timestamp=2026-12-29 05:59:34`；exp2 detail `bench linear_median=470.705ms balltree_median=52.492ms`；`TEST 489/490` | 通过（11/11） | `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts\acceptance\acceptance_report.json` |
| Windows 文档数字核对 | 对照 `docs/DIST_DELIVERY.md:13,113-124` | 0 | engine `248,940` bytes/SHA 一致；9 步耗时 `282.698/794.186/313.281/0.837/4.669/12.294/7.939/12.972/8.492` 秒与 summary 逐项一致；470.7055/52.4919 ms 一致；文档已写明验收前 29 JSON/22 CSV/169,810,390 bytes 与验收后 103 文件/33 JSON/22 CSV/169,834,781 bytes，并列出 4 个 `acceptance/` JSON 文件名 | **通过（CF-04 已关闭）** | `docs/DIST_DELIVERY.md:124`、`run/pipeline_summary.json` |

### 2.5 WSL Linux 成品系统（仓库外）

| 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | ---: | --- | --- | --- |
| 仓库外与 manifest | WSL 内 Python 只读校验 `/home/chy/rose-detect-dist-linux` | 0 | `UNDER_REPO=no`；manifest `6111 bytes`、`version=1.0.0`、`built_at=2026-12-28T22:24:05Z`；engine `168832 bytes` SHA-256 `1729cafad56d483fa753d0ad9e104c7d3296dd04aa7906b54c64441a64593ed0` 与磁盘一致；16/16 package files 一致；权重 `114419221 bytes` SHA-256 一致；`self_checks_passed=True` | 通过 | `/home/chy/rose-detect-dist-linux/dist_manifest.json` |
| 版本/帮助命令 | `/home/chy/rose-detect-dist-linux/rose-detect.sh --version`；`... rose-detect.sh predict-one --help` | 0；0 | `rose-detect 1.0.0`；help 正常显示 `--image ... --engine` | 通过 | 命令输出 |
| dist 引擎自检 | `/home/chy/rose-detect-dist-linux/engine/rose_engine version`；`... test-ds` | 0；0 | `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}`；`ENGINE_TEST_DS True {'total': 34, 'passed': 34, 'failed': 0}` | 通过 | 命令输出 |
| `python -I` 导入位置（CF-05 复核） | `/home/chy/rose-detect-dist-linux/.venv/bin/python -I -B -`，脚本直接 `import rose_detect`，不插入 `dist\app` | 0 | `rose_detect.__file__=/home/chy/rose-detect-dist-linux/app/rose_detect/__init__.py`；`under_dist=True`；`under_repo=False`；`editable_finders=[]`；`sys_path_head=['/home/chy/rose-detect-dist-linux/app', ...]` | **通过（CF-05 已关闭）**；dist `.venv/lib/python3.13/site-packages/sitecustomize.py`（786 bytes，SHA-256 `47e405b0…`）存在且生效 | 命令输出；`/home/chy/rose-detect-dist-linux/.venv/lib/python3.13/site-packages/sitecustomize.py` |
| 正式 launcher 抗 `PYTHONPATH` | `cd /tmp; PYTHONPATH=/mnt/c/Users/13998/OneDrive/Desktop/123 /home/chy/rose-detect-dist-linux/rose-detect.sh --version` | 0 | `rose-detect 1.0.0` | 通过 | 命令输出 |
| WSL dist 真实单图推理 | `/home/chy/rose-detect-dist-linux/rose-detect.sh predict-one --image '/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集/ros/Original_Rose_leaf_Disease_Dataset/Test/Black Sport/Black_Sport (14).jpg' --encoder-ckpt /home/chy/rose-detect-dist-linux/run/artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt --train-bank /home/chy/rose-detect-dist-linux/run/artifacts/features/deep_trained/features_deep_trained256.bin --scaler /home/chy/rose-detect-dist-linux/run/artifacts/validate/scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --out-json /tmp/critic_wsl_predict_wayBUR/pred_one.json --trace-out /tmp/critic_wsl_predict_wayBUR/trace_one.json > /tmp/critic_wsl_predict_wayBUR/stdout.json 2> /tmp/critic_wsl_predict_wayBUR/stderr.txt` | 0 | `EXIT_CODE=0`；`STDOUT_BYTES=8975 STDERR_BYTES=0 OUT_BYTES=8269 TRACE_BYTES=59344`；`pred_label=0`、`pred_en=Black Spot`、`pred_zh=黑斑病`、`k_used=1`；`top1 sample_id=289`、`dist=0.012523144805518454`；`ops`: `dist_calcs=343, comparisons=435, nodes_visited=163, nodes_pruned=51, points_pruned_annular=161` | 通过（预测合理且与 pipeline 一致） | `/tmp/critic_wsl_predict_wayBUR/pred_one.json` |
| WSL pipeline 产物核对 | 解析 `/home/chy/rose-detect-dist-linux/run/pipeline_summary.json` | 0 | `passed=True`；9 步 `exit=0`；`config.device=cuda`、`train_mode=full`；`train_encoder.best_epoch=7`、`best_val_acc=0.9959349632263184`、`best_val_margin_ratio=659.4455657163318`、`num_params_total=28346208`、`train_rows=8585`、`val_rows=246`、`test_rows_excluded_from_training=490`；`validate_best.k=1,beta=0,accuracy=0.9959349593495935,macro_recall=0.99375`；`predict_batch.correct=489,total=490,accuracy=0.9979591836734694`；`exp2_linear=479.1417970000766 ms`、`exp2_balltree=36.793414999963716 ms`；`artifact_files.json_count=29,csv_count=22,total_bytes=168908683` | 通过（与 `DIST_DELIVERY.md` 数字及验收前口径一致，见 CF-04 关闭项） | `/home/chy/rose-detect-dist-linux/run/pipeline_summary.json` |
| WSL dist 验收 | 读取 `run/artifacts/acceptance/acceptance_report.json` | 0 | `passed=True total=11 passed_count=11 failed_count=0 timestamp=2026-12-29 06:22:37`；exp2 detail `bench linear_median=479.142ms balltree_median=36.793ms`；`TEST 489/490` | 通过（11/11） | `/home/chy/rose-detect-dist-linux/run/artifacts/acceptance/acceptance_report.json` |
| WSL 文档数字核对 | 对照 `docs/DIST_DELIVERY.md:14,139-158` | 0 | engine `168,832` bytes/SHA 一致；9 步耗时 `260.746/691.233/304.390/0.823/4.786/12.004/9.754/13.024/10.566` 秒与 summary 一致；479.1418/36.7934 ms 一致；文档已写明验收前 29 JSON/22 CSV/168,908,683 bytes 与验收后 103 文件/33 JSON/22 CSV/168,932,380 bytes | **通过（CF-04 已关闭）** | `docs/DIST_DELIVERY.md:158`、`run/pipeline_summary.json` |

补充说明：WSL 的 `05_exp1_features.err`、`06_exp2_structures.err`、`07_predict_one.err`、`09_export_evidence.err` 非空，但内容全部是 `UserWarning: Glyph ... missing from font(s) DejaVu Sans` 的中文字体字形警告；所有步骤 `returncode=0`、无错误/异常，且生成图为非空。这是 WSL 环境字体缺字警告，不影响结论。

### 2.6 仪表盘与证据链

| 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | ---: | --- | --- | --- |
| dashboard 与 build log 哈希 | Python 读取 `artifacts/report/dashboard.html` 与 `artifacts/logs/build_report.log` | 0 | `bytes=11483358`；`sha256=36c7ad8a6f22379c7084bfdb9c3f6f0313bf68042ddc81533f65011903a9354f`；与 log 的 `bytes=11483358, sha256=36c7ad8a...` 完全一致；`ok=true` | 通过 | `artifacts/logs/build_report.log`、`artifacts/report/dashboard.html` |
| 10 sections / 33 图 / 离线结构 | Python 正则检查 HTML 原始字节 | 0 | `sections=10`（`overview,data-governance,encoder-features,val-selection,exp1-features,exp2-bench,predict-batch,c11-evidence,acceptance-optimization,file-index`）；`img_src_data=33`；`crlf_count=0`；`http_literal=0`、`https_literal=0`；`script_src=0`；`link_stylesheet=0`；generic `data:image/...;base64,` 文本出现 34 次，其中 1 次在嵌入的优化报告说明文字中，非图片标签 | 通过 | `artifacts/report/dashboard.html` |
| 4 份嵌入文档逐字相等 | Python 提取 `<summary>docs/...` 后 `<pre class="code-block">`，`html.unescape` 后与磁盘比较 | 0 | `docs/OPTIMIZATION_REPORT.md embedded_len=40146 disk_len=40146 exact_equal=True`；`docs/CRITIC_REPORT.md 8542 True`；`docs/CRITIC_REPORT_OPTIMIZATION.md 12899 True`；`docs/DELIVERY_RECORD.md 8075 True` | 通过（CF-02 已关闭） | `artifacts/report/dashboard.html` 与 `docs/*.md` |
| dist_status 结构化渲染 | 检查 HTML 中 `both_pipeline_passed`、dist 路径与 9.4 上下文 | 0 | `both_pipeline_passed count=3`、`both_dist_exist count=3`、`both_acceptance_passed count=3`；`9.4 成品系统与隔离构建` 中出现 `rose_detect.dist_status.v1`、`C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win`、`/home/chy/rose-detect-dist-linux`、`isolated_from_repo true`、`all_steps_exit_zero true`、`acceptance ... 11/11` | 通过（非仅字符串粘贴，按 JSON 字段渲染为表格） | `artifacts/report/dashboard.html` |
| evidence_index 哈希 | Python 遍历 `artifacts/evidence/evidence_index.json` 的 `files[]` 并重算磁盘 bytes/SHA-256 | 0 | `files_count=15`；15 个条目 `exists=True`、`bytes` 一致、`sha_ok=True`；`mismatches=[] all_ok=True`；`trace_one_summary.steps_count=202`；`self_record={'path':'artifacts\\evidence\\evidence_index.json','note':'evidence_index.json is excluded from files[] because a file cannot embed its own final sha256'}` | 通过（独立重跑后 15/15 一致，trace 202 步） | `artifacts/evidence/evidence_index.json` |
| ASan/UBSan 记录 | 读取 `artifacts/evidence/asan_ubsan_run.txt` 与 `artifacts/evidence/asan/*.json` | 0 | 5 条命令均 `exit=0`：test-ds、test-ae、verify-equiv、bench、trace-one；summary `test-ds 34/34`、`verify-equiv diffs 0 samples 490`、`bench gate True`、`trace-one pred_label 0 steps 302` | 通过（记录完整且 JSON 可解析） | `artifacts/evidence/asan_ubsan_run.txt` |

### 2.7 源码合规与文档一致性

| 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | ---: | --- | --- | --- |
| 源码合规审计 | `python -B -` 调用 `rose_detect.evidence.audit_source_compliance()` | 0 | `passed=True`；`banned_import_hits=[]`；`hardcoded_path_hits=[]`；扫描 30 个 Python 文件 | 通过 | 命令输出；`artifacts/acceptance/acceptance_report.json` 同步为 `banned_imports=[] hardcoded_paths=0` |
| 本地 Markdown 链接 | Python 解析 `README.md` + `docs/**/*.md`（含本报告）并检查相对路径 | 0 | `files_scanned=13 local_links_checked=229 missing=0` | 通过 | 命令输出 |
| SPEC 未修改 | Python 读取 `docs/SPEC.md` 原始字节 | 0 | `bytes=82077 lines=754 sha256=B648B0ACD5524032A4CA346748C8B64EC0D0C381F799A28C4FD20B5B7CB31D37` | 通过（与给定值逐字一致） | `docs/SPEC.md` |
| README 声称核对 | 对照本轮实测与 `README.md:21,542,612,624-625` | 0 | 74 项实测通过；`artifacts` 目录实测 `183,125,748 bytes = 174.64 MiB`（“约 175 MB”按 MiB 口径一致）；AVX2 默认关闭已用预处理/反汇编验证；两套 dist 路径、489/490、11/11 均与磁盘一致；§11.1 已列出四个真实存在的日志 | 通过（CF-01、CF-02 已关闭） | `README.md`、命令输出 |
| 占位符/假数字排查 | 搜索文档中的未完成占位与真实产物比对 | 0 | 未发现 `TODO/FIXME` 冒充完成；研究文档中的检索 URL 可复现（4 个现场抽查均 HTTP 200）；上一轮 5 项不一致均已逐项修复并复核，当前无剩余工单 | 通过 | 本报告第 3 节 |

### 2.8 用户原始要求逐项对照

| 用户要求 | 核验结果 | 结论 |
| --- | --- | --- |
| “成功联网搜索” | 4 份方向报告均记录 Brave URL + HTTP 200；本轮现场 `web_fetch` 抽查 1 个 Brave URL 与 3 个一手 URL 均 HTTP 200；`mcp__fetch__fetch` 的私网拒绝也如实记录 | 通过 |
| “多个方向分别检索对比” | `01`/`02`/`03`/`04` 四份方向报告 + `05_COMPARISON_AND_DECISIONS.md` 判断报告均存在；05 含完整 U01–U47（47 项）与采纳/拒绝裁决 | 通过 |
| “Supervisor–Worker–Critic / 多个子代理执行不同方向” | 仓库文档明确写出 Supervisor–Worker–Critic 与 4 个研究 Worker + 1 个判断 Worker 的分工；4+1 份独立文档与候选汇总均已落盘；本 Critic 只读复核完成 | 通过（按可见产物） |
| “WSL Linux + Windows 两套仓库外成品系统，用数据集训练和测试，两环境都能正常运行” | Windows dist 位于 `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win`，WSL dist 位于 `/home/chy/rose-detect-dist-linux`；两者 manifest 哈希、完整 9 步流水线、full GPU 训练日志、TEST 489/490、VAL、11/11 验收、真实 `predict-one` 均核验通过；Windows best epoch 8，WSL best epoch 7；两套混淆矩阵与行合计一致 | 通过（功能与隔离运行均成立） |

---


## 3. 工单列表（复核结论）

**无未关闭工单。** 上一轮提出的 CF-01…CF-05 已全部修复并独立复核关闭；“原问题”列为上一轮旧状态，“本轮独立实测”列为本轮命令输出。

| 编号 | 原严重级别 | 文件/行号 | 原问题（旧声称值 vs 旧实际值） | 本轮独立实测（命令/输出摘要，exit code） | 状态 / 放行条件 |
| --- | --- | --- | --- | --- | --- |
| **CF-01** | 中 | `README.md:542`、`docs/DELIVERY_RECORD.md:95`、`artifacts/logs/python_tests.log` | 声称日志是 74 项完整测试证据；旧 `python_tests.log` 实际仅 6 组 66 项（12+16+7+15+9+7），旧 report 为 7 项、缺 integrity 测试 | `python -B -c` 解析日志：`python_tests.log`（11577 bytes）含 7 组 `12/16/7/15/9/8/7 = 74`，每段均 `EXIT_CODE=0`；`test_cli_smoke.log` `Ran 9 tests in 42.269s OK`（2424 bytes）；`test_report.log` `Ran 8 tests in 2.136s OK`（1041 bytes）；`test_artifacts_integrity.log` `Ran 7 tests in 0.504s OK`（1010 bytes）；exit 0；README §11.1 列出全部四个日志且均存在 | **已关闭**；无剩余条件 |
| **CF-02** | 中 | `docs/OPTIMIZATION_REPORT.md:308-324`；`artifacts/report/dashboard.html` | §5.1 声称 `tests/test_report.py` 7/7、`Ran 7 tests in 1.701s`；实际 8/8，文档内部矛盾 | 现场 `python -B tests\test_report.py` exit 0：`Ran 8 tests in 2.089s / OK`；文档 §5.1 已改为 **8/8** 并列出 8 个真实测试名与 `Ran 8 tests in 2.136s / OK`；dashboard 现为 `11483358 bytes`、SHA-256 `36c7ad8a6f22379c7084bfdb9c3f6f0313bf68042ddc81533f65011903a9354f`，与 `build_report.log` 完全一致；4 份嵌入文档（OPT 40146 / CRITIC 8542 / CRITIC_OPT 12899 / DELIVERY_RECORD 8075 chars）`html.unescape` 后与磁盘逐字相等 | **已关闭**；无剩余条件 |
| **CF-03** | 低 | `docs/OPTIMIZATION_REPORT.md:74`、`docs/research/04_visualization_testing_engineering.md` | §1.1 声称报告 04 为“41 次 fetch、33 个一手来源中 28 个 HTTP 200”；正文实际至少 32 个一手 HTTP 200 | 本轮复核命令 exit 0，输出 `url_bullets= 31`、`gradio_quickstart_200= True`、`failure_404= 3 failure_403= 1`；§1.1 已改为“31 条 `- URL：` 一手来源全部 HTTP 200，另 `https://gradio.app/quickstart/` HTTP 200（正文为空）；失败记录：3 个 404、1 个 403（Cloudflare 质询）、1 个跨域重定向”，旧错误数字已删除 | **已关闭**；无剩余条件 |
| **CF-04** | 低 | `docs/DIST_DELIVERY.md:124`、`:158` | 文档仅写 29 JSON / 22 CSV / 169,810,390 bytes（Win）与 168,908,683 bytes（WSL），未说明这是验收前口径；验收后实际多 4 个 JSON | 独立计数 exit 0：Windows `ALL 103 files / 169834781 bytes / 33 JSON / 22 CSV`，`NO_ACCEPTANCE 99 / 169810390 / 29 / 22`；WSL `ALL 103 / 168932380 / 33 / 22`，`NO_ACCEPTANCE 99 / 168908683 / 29 / 22`；文档已写明两套口径并列出 4 个 `acceptance/` JSON 文件名 | **已关闭**；无剩余条件 |
| **CF-05** | 中（环境耦合） | `scripts/build_dist.py:324-340`（`write_sitecustomize`）；两套 dist `.venv/.../sitecustomize.py` | Windows dist 裸 `.venv\Scripts\python.exe -I` 因 `--system-site-packages` 与宿主全局 editable finder 解析到仓库 `rose_detect`；正式 launcher 通过 | `scripts/build_dist.py` 新增 `write_sitecustomize()` 并向两套 dist venv 写入 786 bytes、SHA-256 `47e405b092c8d9a1a34edfed11283af41323bbd2e5ab5ee1992a32e73c40f4a1` 的 `sitecustomize.py`。Windows 裸 `-I -B`：exit 0，`rose_detect.__file__=C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\app\rose_detect\__init__.py`，`under_dist=True`、`under_repo=False`、`editable_finders=[]`；WSL 裸 `-I -B`：exit 0，`/home/chy/rose-detect-dist-linux/app/rose_detect/__init__.py`，同样 `under_dist=True`、`under_repo=False`、`editable_finders=[]`。两套正式 launcher `--version` 均 exit 0 输出 `rose-detect 1.0.0`；manifest 保持原 bytes/SHA（Win 6417/`072551…`，WSL 6111/`506b87…`）且 engine/16 package files 校验一致 | **已关闭**；无剩余条件 |

---

## 4. 最终裁决与放行条件

**最终裁决：APPROVE（通过）。**

- 测试与契约：7 个 Python 测试文件合计 **74/74** 通过；C11 `test-ds` **34/34**；`test-ae` A–E 正确；仓库自动验收 **11/11 PASS**（时间戳 `2026-12-29 06:59:44`）；临时目录独立重跑验收也 exit 0、11/11 PASS。
- 优化与正确性：AVX2 为显式 opt-in，默认二进制经预处理与反汇编确认无 AVX2 指令；本轮现场 AVX2 A/B 复测 exit 0，default 434.982/48.984 ms → avx2 197.559/29.740 ms，两套 490 TEST 0 差异、确定性计数一致；默认 `build/rose_engine.exe` 现场 `verify-equiv` 0 差异、`bench` gate PASS（430.191/48.141 ms）。
- 成品系统：Windows dist 与 WSL dist 均在仓库外，manifest 的 engine 与 16 个 package 文件哈希全部匹配；两套 9 步 pipeline 全部 exit 0、`passed=true`、TEST **489/490 = 0.9979591836734694**、VAL **0.9959349632263184**（Windows best epoch 8 / WSL best epoch 7）、dist 验收 **11/11 PASS**（Windows `05:59:34`，WSL `06:22:37`）；两套 dist 真实 `predict-one` 均 exit 0 且预测 `0 黑斑病`。
- 证据链：dashboard `11,483,358 bytes` / SHA-256 `36c7ad8a6f22379c7084bfdb9c3f6f0313bf68042ddc81533f65011903a9354f` 与 `build_report.log` 一致；10 sections、33 个 `<img>` base64 图、无外链/CRLF；4 份嵌入文档与磁盘逐字相等；`evidence_index.json` 15/15 哈希一致且含 `self_record`；ASan/UBSan 记录 5 条命令 exit 0；源码合规 `passed=True`、`banned_import_hits=[]`、`hardcoded_path_hits=[]`；本地 Markdown 链接 229/229 存在；`docs/SPEC.md` 仍为 754 行、82,077 bytes、SHA-256 `B648B0ACD5524032A4CA346748C8B64EC0D0C381F799A28C4FD20B5B7CB31D37`。
- 放行条件：**无剩余放行条件**；CF-01…CF-05 全部关闭，未发现新的阻断项。

---

## 5. 未能在当前环境验证的项与限制

1. **未从零重新执行两套 dist 的完整训练流水线**：Windows 与 WSL 的 `run/pipeline_summary.json`、每步 stdout/stderr 日志、`metric_encoder_metadata.json`、checkpoint 文件哈希和 `train_log.json` 均已读取核对；两套各 13 个 epoch（5 warmup + 8 finetune，Windows best epoch 8，WSL best epoch 7）有真实训练记录。因完整训练耗时远大于本次审查预算，未重新训练；两套 dist 的真实 `predict-one` 已现场运行。
2. **未逐一重新联网抓取全部 31 组 Brave 查询与全部一手 URL**：已统计文档结构，现场用 `web_fetch` 抽查 1 个 Brave URL 和 3 个一手 URL，均 HTTP 200；其余依据文档中逐条列出的 URL/HTTP 状态与抓取日志核对。当前环境 `mcp__fetch__fetch` 对 198.18.x.x 私网解析拒绝，`web_fetch` 可用。
3. **未重新运行 WSL 上的 AVX2 A/B 脚本**：已读取并核对 WSL probe JSON、对应 engine 二进制 SHA-256 与确定性计数；Windows 上已现场运行 `eval_avx2_opt_in.py` 并复核两套 probe 的结果一致性。
4. **未重新运行两套 dist 的 `acceptance_check.py`**：已直接读取两套 `acceptance_report.json`（11/11、时间戳、exp2 detail），并读取对应 `dist_*_acceptance.log`；仓库版的验收已用临时 `--out-dir` 独立重跑并得到 11/11。
5. **未重新运行全部 7 个 Python 测试文件**：本轮重新运行了受变更影响的 `tests/test_report.py`（8/8，exit 0）与 `tests/test_artifacts_integrity.py`（7/7，exit 0）；其余 5 个测试文件自首轮实测 74 项通过以来字节未变，且本轮已核对完整归档 `python_tests.log`（7 个文件、74 项、全部 `EXIT_CODE=0`）。

---

## 6. 只读审查声明

- 除本报告 `docs/CRITIC_REPORT_FINAL.md` 外，未修改、删除或新增任何仓库文件、测试、artifacts、dist 或其它文档。
- 本轮开始快照为 277 个文件、185,771,179 bytes；写入本报告之后仓库仍为 277 个文件，仅 `docs/CRITIC_REPORT_FINAL.md` 的 SHA-256/bytes 发生变化，其余 276 个文件字节与 SHA-256 不变。
- 本报告中的数值均来自本轮真实命令输出或磁盘文件的实测字节/SHA-256，不是从文档复制后未经核对的声称值。
