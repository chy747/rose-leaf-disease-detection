# 优化轮交付独立 Critic 终审报告（第二轮复审）

- 角色：独立只读 Critic（Red-Team 终审）
- 审查对象：优化轮交付（C11 距离核与 trace-one、Python 编排/报告/测试、离线仪表盘、证据链与文档）
- 审查仓库：`C:\Users\13998\OneDrive\Desktop\123`
- 本轮复审时间：2026-12-29 04:14–04:22（Asia/Shanghai）
- 审查原则：只读业务源码、测试与 artifacts；仅覆盖写入本报告 `docs/CRITIC_REPORT_OPTIMIZATION.md`，未修改源码、测试、artifacts 或其它文档。

## 总体裁决：**APPROVE（通过）**

上一轮 REJECT 的 5 项工单（OPT-1…OPT-5）已逐项真实修复并通过独立复核；本轮未发现新的阻断项。重新运行的全部测试、C 引擎命令、`predict-one --leaf-size 64`、文档链接、仪表盘内嵌文本相等性、证据索引和验收矩阵均通过。

| 上一轮工单 | 问题摘要 | 本轮复核结果 | 状态 |
| --- | --- | --- | --- |
| OPT-1 | `predict-one --leaf-size` 文档声称存在但 CLI 不支持 | CLI 已新增并透传；真实运行 `--leaf-size 64` exit 0，返回 `result.leaf_size=64`；冒烟测试 `--leaf-size 2` 通过；C `trace-one` 已支持 | **已关闭** |
| OPT-2 | TTA/融合被写成“全部 489/490” | README §14 与 DELIVERY_RECORD 已改为 TTA 4 变体全部 489/490；融合 w=0.0 为 481/490，w=0.1…1.0 为 489/490 | **已关闭** |
| OPT-3 | 仪表盘内嵌旧版优化报告/旧自身哈希 | 重建后 `build_report.log` 的 bytes/sha256 与 HTML 一致；内嵌正文反转义后与当前 `docs/OPTIMIZATION_REPORT.md` 完全相等（29704 chars，421 行） | **已关闭** |
| OPT-4 | `channels_last` 数字无证据产物 | 新增 `scripts/eval_channels_last.py`、`artifacts/optimization/channels_last_probe.json`、`artifacts/logs/eval_channels_last.log`；报告已更新为新实测值并引用证据 | **已关闭** |
| OPT-5 | README 称“全部 CLI 标准输出为 JSON”与 `--version` 冲突 | README 第 210 行已限定为“9 个业务子命令标准输出为 UTF-8 JSON；`--version`/`--help` 为 argparse 纯文本” | **已关闭** |

## 本轮状态快照

仓库仍不是 Git 工作区（`git status --short` 返回 `fatal: not a git repository ...`，exit 128），以下以实际文件内容、字节数、SHA-256 与时间戳核验。

| 文件 | 字节数 | 最后修改时间 | SHA-256 |
| --- | ---: | --- | --- |
| `docs/OPTIMIZATION_REPORT.md` | 39779 | 2026-12-29 04:12:09 | `52E53E83C304CC365ED5BDBB8AA3DBAD110CC6B3C17C4020CFFE8C5BF09E74D9` |
| `README.md` | 50283 | 2026-12-29 04:12:09 | `D5672EB50796C7C4AF308935462EF3739A8AAED6A5667818D9D25B4BFDDB93FD` |
| `docs/DELIVERY_RECORD.md` | 8175 | 2026-12-29 04:12:09 | `0CB580CFE88D563C8F5D217FDF8706294943B93A6FB83606B24EF18F28B2183E` |
| `artifacts/report/dashboard.html` | 11371469 | 2026-12-29 04:12:24 | `F7865A86563829D8A38D4D00D4C28BEA92FB21FC70D035E704E50BE472B84ED5` |
| `artifacts/logs/build_report.log` | 365 | 2026-12-29 04:12:24 | `88394CDD3591DF4A46D75986839B32F87B47D868509F4C8672E8308D388E2CEF` |
| `artifacts/optimization/channels_last_probe.json` | 4970 | 2026-12-29 04:06:16 | `B6B44D0D255894A168A1CEE2A61486B8B637BCB47238FFB964CB20E64B8B7B69` |
| `artifacts/logs/eval_channels_last.log` | 519 | 2026-12-29 04:06:16 | `7F1C8C50163AAC5E40AB5A7211362B0CE61BC8B26BD1F015068CF90C32C308F1` |
| `scripts/eval_channels_last.py` | 5749 | 2026-12-29 04:05:31 | `B0403131F89032EBEF61CCD33FF886CBCC286049AEE247931B929A1FC96E0DBB` |
| `artifacts/evidence/evidence_index.json` | 4530 | 2026-12-29 04:08:25 | `27C33320D3E35C13336E50880EB517FA670295FB443A8C5229600AE6D4DAA652` |
| `artifacts/acceptance/acceptance_report.json` | 12841 | 2026-12-29 04:08:31 | `7B71C62E03D1549C983ECD2AE3A7D71C1C84D4DB2508F18C18DB79A021574027` |
| `docs/SPEC.md` | 82077 | 2026-12-28 22:53:35 | `B648B0ACD5524032A4CA346748C8B64EC0D0C381F799A28C4FD20B5B7CB31D37` |

## 本轮真实运行的命令与结果

| 检查项 | 实际运行命令 | exit code | 真实输出摘要 | 结论 |
| --- | --- | ---: | --- | --- |
| Python 版本 | `python --version` | 0 | `Python 3.12.14` | 一致 |
| 数据治理测试 | `python tests\test_data_governance.py` | 0 | `Ran 12 tests in 1.471s` / `OK` | 通过 |
| 传统特征测试 | `python tests\test_traditional.py` | 0 | `Ran 16 tests in 0.757s` / `OK` | 通过 |
| 编码器测试 | `python tests\test_encoder.py` | 0 | `TOTAL: 7 passed, 0 failed in 27.28s` | 通过 |
| 绘图测试 | `python tests\test_plots.py` | 0 | `Ran 15 tests in 6.862s` / `OK` | 通过 |
| 报告测试 | `python tests\test_report.py` | 0 | `Ran 7 tests in 1.714s` / `OK` | 通过 |
| CLI 冒烟测试 | `python tests\test_cli_smoke.py` | 0 | 9 个 `[CLI-SMOKE]` 步骤全部 `exit=0`；`predict-one` 行含 `leaf_size=2`；`Ran 9 tests in 39.123s` / `OK` | 通过 |
| 测试总数 | 上述 6 组之和 | — | `12+16+7+15+9+7 = 66` 项全部通过 | 通过 |
| C11 test-ds | `.\build\rose_engine.exe test-ds` | 0 | `command=test-ds ok=True summary={"total":34,"passed":34,"failed":0}` | 通过（34/34） |
| C11 test-ae | `.\build\rose_engine.exe test-ae --e-dist 2.0 --trace` | 0 | `ok=True`；K=3 → label 1 `霜霉病`，votes `0,2,0,1,0`；K=1 → label 3 `健康叶`；e-dist=1.5 → label 1 `霜霉病`，`tie_break_level=3` | 通过（A–E 一致） |
| `predict-one --help` | `python -m rose_detect predict-one --help` | 0 | usage 含 `[--leaf-size LEAF_SIZE]`，选项表含 `--leaf-size LEAF_SIZE` | 通过 |
| `predict-one --leaf-size 64` 真实推理 | `python -m rose_detect predict-one --image "C:\Users\13998\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 64` | 0 | `command=predict-one ok=True leaf_size=64 k=1 beta=0 mode=balltree pred=0 黑斑病 trace_out= figure=` | **OPT-1 通过** |
| 版本命令 | `python -m rose_detect --version`；`rose-detect --version` | 0；0 | 均为 `rose-detect 1.0.0` | 与 README 第 210 行修正一致 |
| 源码合规审计 | `python` 只读调用 `rose_detect.evidence.audit_source_compliance()` | 0 | `passed: True`；`banned_import_hits: []`；`hardcoded_path_hits: []`；扫描 25 个 Python 文件 | 通过（含新脚本） |
| evidence_index 校验 | 只读遍历 `evidence_index.json` 并实时计算磁盘 sha256/bytes | 0 | `files 15 mismatches [] self_listed False`；`self_record` 存在 | 通过 |
| 自动验收矩阵 | 读取 `artifacts/acceptance/acceptance_report.json` | 0 | `passed=true total=11 passed_count=11 failed_count=0 timestamp=2026-12-29 04:08:31`；exp2 detail 为 `linear_median=425.139ms balltree_median=47.277ms` | 通过（11/11） |
| 仪表盘哈希 | Python 重新计算 `dashboard.html` bytes/sha256 并与 `build_report.log` 比较 | 0 | `bytes_match=True`；`sha_match=True`；`bytes=11371469`；`sha256=f7865a86…`；`images=33`；`sections=10` | 通过 |
| 仪表盘内嵌正文 | 提取 HTML `<pre>`、`html.unescape` 后与当前 `docs/OPTIMIZATION_REPORT.md` 比较 | 0 | `EMBED equal=True embedded_chars=29704 current_chars=29704 embedded_lines=421 current_lines=421` | **OPT-3 通过** |
| 仪表盘离线结构 | Python 检查 HTML 原始字节 | 0 | `DOCTYPE=True`；`bom=False`；`crlf=0`；`cr=0`；10 个指定 section；`http=0`、`https=0`、`script_src=0`、`stylesheet=0`；33 个 `<img>` 全部 `data:image/`；含 `425.13920000195503`、`47.2774999961257`、`8.992421342854305`、`99.065`、`101.394`、`2.9802322387695312e-08` | 通过 |
| 文档本地链接 | Python 解析 README + 4 份 docs 的 Markdown 链接 | 0 | README 75/75；CRITIC_REPORT 33/33；OPTIMIZATION_REPORT 52 总/40 本地；DELIVERY_RECORD 24/24；CRITIC_REPORT_OPTIMIZATION 0；`TOTAL_LINKS=184 TOTAL_MISSING=0` | 通过 |
| SPEC 完整性 | `Get-Content docs\SPEC.md` / `Get-FileHash` / `Get-Item` | 0 | 754 行；82077 bytes；SHA-256 `B648B0AC…`；mtime `2026-12-28 22:53:35`；原始标题及关键契约仍在 | 通过（未改） |

## 五项工单逐项证据

### OPT-1：`predict-one --leaf-size` 与 `trace-one --leaf-size`

- `rose_detect/cli.py:113` 新增 `p.add_argument("--leaf-size", type=int, default=16)`；`rose_detect/cli.py:361` 调用 `predict_one(..., leaf_size=args.leaf_size, ...)`。
- `rose_detect/predict.py:60-61` 校验 `leaf_size >= 1`；第 86-87 行把 `--leaf-size` 传给原生 `predict-one`；第 113-114 行把同一值传给原生 `trace-one`；第 128 行把 `leaf_size` 写入返回结果（`pred_one.json` 顶层字段）。
- `c/cli/rose_engine_main.c:1937` 默认 `ROSE_DEFAULT_LEAF_SIZE`，第 1971-1974 行解析 `--leaf-size` 并传入 `rose_engine_load`；帮助第 2409 行已列出 `[--leaf-size 16]`。
- `tests/test_cli_smoke.py:741-762` 传入 `--leaf-size 2` 并断言 `result.leaf_size == 2`；本轮 `python tests\test_cli_smoke.py` exit 0，输出行：
  `[CLI-SMOKE] predict-one: exit=0 elapsed=5.80s ok=True compare_equivalent=True compare_differences=0 leaf_size=2 neighbors=1 pred_label=0 trace_exists=True fig_exists=True pred_json_exists=True`
- 另外真实执行了 `--leaf-size 64`（见上表），exit 0，返回 `leaf_size=64`、`pred=0 黑斑病`。
- ASan/UBSan/LSan 记录现为 5 条命令全部 exit 0，其中第 17 行 `trace-one ... --leaf-size 8` 输出 `steps_count=302`、exit 0（`artifacts/evidence/asan_ubsan_run.txt`）。

### OPT-2：TTA/融合准确率表述

- `README.md:603` 当前文本：“TTA 4 种变体全部 489/490；跨轨融合在 w=0.0（纯冻结 768 维）为 481/490，w=0.1/0.2/0.3/0.5/1.0 均为 489/490——均未超过单视角 256 维基线 489/490”。
- `docs/DELIVERY_RECORD.md:84` 当前文本：“TTA 4 变体全部 489/490，跨轨融合 w=0.0 为 481/490、w=0.1/0.2/0.3/0.5/1.0 均为 489/490（未超过基线 489/490），如实拒绝”。
- 实际 `artifacts/optimization/tta_ensemble_probe.json`：
  - TTA：`('orig',489,490)`、`('orig+hflip',489,490)`、`('orig+hflip+vflip',489,490)`、`('orig0.5+hflip0.25+vflip0.25',489,490)`；
  - 距离融合：`(0.0,481,490)`，`(0.1,489,490)`、`(0.2,489,490)`、`(0.3,489,490)`、`(0.5,489,490)`、`(1.0,489,490)`；
  - 特征拼接：`(0.0,481,490)`，其余权重均为 `(w,489,490)`。
- 与 `artifacts/logs/eval_improvements.log:13,19` 的 `w=0.0: 481/490` 一致。

### OPT-3：离线仪表盘与当前优化报告

- `artifacts/logs/build_report.log` 当前内容：
  `{"ok": true, "out": "artifacts\\report\\dashboard.html", "bytes": 11371469, "sha256": "f7865a86563829d8a38d4d00d4c28bea92fb21fc70d035e704e50be472b84ed5", "sections": ["overview", "data-governance", "encoder-features", "val-selection", "exp1-features", "exp2-bench", "predict-batch", "c11-evidence", "acceptance-optimization", "file-index"], "images_embedded": 33}`
- 实际文件 `artifacts/report/dashboard.html`：11,371,469 bytes，SHA-256 `f7865a86563829d8a38d4d00d4c28bea92fb21fc70d035e704e50be472b84ed5`，与日志完全一致。
- 内嵌的 `docs/OPTIMIZATION_REPORT.md` 反转义后与当前文件逐行相等：`EMBED equal=True embedded_chars=29704 current_chars=29704 embedded_lines=421 current_lines=421`；旧版曾有的 4 行差异及旧哈希 `11328507/554bf701…` 已不存在。
- HTML 结构通过：`<!DOCTYPE html>` 开头、无 BOM/CRLF、10 个 `<section id=...>`、33 张图全部 data URI、无 `http://`/`https://`、无 `<script src=`、无 `<link rel="stylesheet"`。
- `（未提供）` 共 14 处，与上一轮一致，均为说明文字或异构来源本来不存在的字段，不是缺失必备章节。

### OPT-4：`channels_last` 证据

- 新脚本：`scripts/eval_channels_last.py`（149 行），只读加载 checkpoint，对 batch=64 做 10 次计时、batch=1 做 50 次计时，写 `artifacts/optimization/channels_last_probe.json`，并计算输出最大绝对差。
- 原始日志 `artifacts/logs/eval_channels_last.log`：
  - `[channels_last] batch=64 contiguous=99.065 ms channels_last=101.394 ms speedup=0.977x`
  - `[channels_last] batch=1  contiguous=4.472 ms channels_last=4.399 ms speedup=1.017x`
  - `[channels_last] output max abs diff=2.980232e-08 decision=keep default contiguous format (channels_last shows no consistent gain)`
- JSON 精确值：batch=64 contiguous `99.06454999872949` ms vs channels_last `101.39365000213729` ms；batch=1 contiguous `4.471500000363449` ms vs channels_last `4.398850000143284` ms；最大绝对差 `2.9802322387695312e-08`；`cuda_device_name="NVIDIA GeForce RTX 5070 Ti Laptop GPU"`；`conclusions.channels_last_faster_on_both_batch_sizes=false`。
- `docs/OPTIMIZATION_REPORT.md:22` 的摘要和 `:347` 的完整证据行与 JSON 一致（第 347 行明确写出完整 GPU 名称）；`eval_channels_last.err` 为 0 字节；源码合规审计扫描 25 个 Python 文件无硬编码路径命中。

### OPT-5：README CLI 输出说明

- `README.md:210` 当前文本：`9 个业务子命令的标准输出为 UTF-8 JSON；--version / --help 为 argparse 纯文本；所有写入文件（CSV/JSON）均为 UTF-8、LF、无 BOM。`
- 真实运行 `python -m rose_detect --version` 与 `rose-detect --version` 均输出 `rose-detect 1.0.0`、exit 0。

## 原有核心正确性与数值复核（未回归）

- **bench 主实验**：`artifacts/exp2/bench.json` 仍为 Linear 中位数 `425.13920000195503 ms`、BallTree `47.2774999961257 ms`、`equivalence_gate={'passed': True, 'samples_checked': 490, 'differences': 0, 'max_distance_diff': 0.0, ...}`；优化前归档仍为 Linear `591.1429999992251 ms`、BallTree `92.35830000042915 ms`。
- **确定性计数器**：上一轮已验证优化前后完全一致，本轮相关 artifacts 未变：`344647 / 703.361224489796 / 122846 / 28533 / 114293 / 0.23226641486088273`。
- **叶容量扫描**：`leaf_size_sweep.json` 与 6 个 `leaf_raw/bench_leaf{4,8,16,32,64,128}.json` 未变，6/6 匹配；leaf=64 为 `43.19950000196695 ms`，leaf=16 为 `47.652000002563 ms`，6 档 `equivalence_gate` 均为 passed=true。
- **R02422 最近邻**：本轮只读复算 `sample_id=2423`（display `R02422`）的最近邻为 `7852` label=3 距离约 `0.04346387`（0.043464）和 `1588` label=3 距离约 `0.05075088`（0.050751），与报告一致。
- **C 距离核**：`c/src/rose_scaler.c:9-36` 未变；四路 `double` 累加器、尾部循环、单次 `ops->dist_calcs` 递增仍满足上一轮静态分析与 `dim=0..65535` 边界检查；`build/rose_engine.exe` 已重建（mtime 04:05:40，源文件 `c/cli/rose_engine_main.c` mtime 04:04:56），本轮 test-ds/test-ae 均通过。
- **证据链**：`artifacts/evidence/evidence_index.json` 15 个文件 sha256/bytes 全部与磁盘一致（0 mismatch），`self_record` 存在且自身不在 `files[]`；`asan_ubsan_run.txt` 5 条命令全部 exit 0，summary 正常；`acceptance_report.json` 11/11 PASS，timestamp `2026-12-29 04:08:31`。
- **交付契约**：交付文档未见 PUA 评分/等级数值；`P5` 为数据排除原因、`L2` 为归一化术语，`docs/SPEC.md:41` 的课程评分描述属于冻结规格原文。新脚本无硬编码绝对路径（`hardcoded_path_hits=[]`）。文档中的 `<DATASET_ROOT>`/`<IMAGE_FILE>` 是通用复现命令占位符，实际实测路径与 artifacts 均已给出且存在。

## 非阻断备注

- CLI 冒烟测试本轮实测 `39.123s`，归档 `artifacts/logs/test_cli_smoke.log` 为 `37.658s`，报告 §5.2 摘录的数值来自另一轮真实运行（`Ran 9 tests in 38.344s`）。三组均 9/9 通过、全部 exit 0，差异仅为机器负载下的耗时波动，不影响结论。
- `artifacts/report/dashboard.html` 的通道布局探针设备全名为 `NVIDIA GeForce RTX 5070 Ti Laptop GPU`；报告第 347 行已准确注明，摘要处使用“RTX 5070”是显卡系列的简写。
- 本轮未重新生成 `artifacts/predict_one/pred_one.json`（它是早先的样例产物）；新 `predict-one` 行为已通过临时冒烟产物和 `--leaf-size 64` 实时调用验证。如希望该静态样例也带新字段 `leaf_size`，需在后续全量流水线中重新运行 README §3.2 第 7 步，不属于本轮五项修复的阻断项。

## 最终裁决与放行

**最终裁决：APPROVE（通过）。**

上一轮 OPT-1…OPT-5 全部关闭；本轮 66 项 Python 测试、`test-ds` 34/34、`test-ae` A–E、`predict-one --leaf-size 64`、源码合规审计、证据索引 15/15、验收 11/11、离线仪表盘结构/内嵌相等性及 184 条本地文档链接均通过。无剩余阻断项，允许放行。

### 本轮仅写出的文件

- `docs/CRITIC_REPORT_OPTIMIZATION.md`（本报告）
