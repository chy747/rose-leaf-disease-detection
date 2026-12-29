# 可视化操控台 Critic 终审报告（Red-Team · 只读）

| 项目 | 内容 |
| --- | --- |
| 角色 | 独立只读 Critic（Red-Team 终审，subagent `critic-console`，受 Agent lead 委派） |
| 被审查仓库 | `C:\Users\13998\OneDrive\Desktop\123`（Windows，非 git 仓库；`git status` 返回 exit 128 `not a git repository`） |
| 审查时间 | 第一轮 2026-12-29 13:37:56 ~ 14:47；第二轮聚焦复核 15:11:00 ~ 15:35（Asia/Shanghai） |
| 冻结基线 | Agent lead 在审查期间多次收尾修改；最终于约 15:10 通知“T-02/T-03/T-04 已全部修复并再次冻结”。仓库文件最后一次变更为 15:09:48（`artifacts\logs\test_console.log`）；截至 15:35 无新变更 |
| **总体裁决** | **APPROVE（通过）** — 无未关闭阻断项；第一轮发现的阻断级问题 T-01 已修复关闭；三项低级别建议 T-02 / T-03 / T-04 均已在最终冻结版修复并经本 Critic 实测复验关闭 |

> 说明：本 Critic 只读审查，唯一写入的文件即本报告 `docs/CRITIC_REPORT_CONSOLE.md`。所有临时脚本/临时目录均位于系统临时目录并在运行后删除。实测两套 dist 时，先备份 `run/artifacts/console_reports/`，结束后已恢复原状（逐文件 SHA-256 与实测前完全一致）。
> 关于 dist 的 `run/artifacts/console_outputs/predict_one/`：按 lead 要求实测 `POST /api/predict_sample 6` 时由服务端重写，重写后的 `fig3_single_prediction.png` 与实现方冻结前报告内嵌图逐字节相同（WIN SHA-256 `696036854f8d5d7225c71251df8f1f9271181a261092b1095baf57d6fceaaa4e`，LINUX SHA-256 `0b236fb6c0f8a264cbea13e772af52355452bc7a65e79ccf52d257ecf97d5bb9`），即内容未发生变化。

---

## 0. 第二轮聚焦复核结论（对应 lead 15:10 通知）

1. **T-02（叶容量为空）— 已修复并复验**
   - 代码：`rose_detect/console.py:1160-1162` 在 `_condense_prediction` 中先取 `doc.get("leaf_size")`，缺失时回退 `p.get("leaf_size", 16)`；`:1172` 输出 `"leaf_size"`；`:1807` 报告渲染 `叶容量 = …`。
   - 数据：`artifacts/predict_one/pred_one.json` 已用当前 `predict-one` 重新生成（10,545 bytes，mtime 14:53:41），顶层含 `leaf_size: 16`。
   - 实测：仓库示例报告与新鲜生成报告均含 `叶容量 = 16`，旧缺陷字符串 `叶容量 = ，` 不再出现；单元级回退实测 `top: 32` / `nested: 24` / `default: 16` 全部正确。
2. **T-03（非 ZIP 上传返回 500）— 已修复并复验**
   - 代码：`rose_detect/console.py:211-231` 的 `safe_extract_zip` 捕获 `zipfile.BadZipFile` 并抛 `ValueError("上传的文件不是有效的 ZIP 压缩包")`（`:217-218`）；`import_dataset_zip_file`（`:1317-1343`）异常时 `shutil.rmtree(dest, ignore_errors=True)`（`:1341-1342`）清理临时提取目录。
   - 实测：仓库 HTTP 与两套 dist HTTP 的 `POST /api/dataset/upload` 非 ZIP 均返回 **400** `{"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}`；穿越 ZIP 仍 400；空上传 400；失败后 `uploads` 目录无 `dataset_*` 残留（仅保留此前真实预测上传的 `20261229_151740_R00006.jpg`）。
3. **T-04（报告图 4 与文字不同源）— 已修复并复验**
   - 代码：`rose_detect/console.py:1838-1857`，`_render_report_html` 先从 `pred_doc_path` 同目录查找 `fig3_single_prediction.png` / `fig3.png`；找不到才回退到 `artifacts/predict_one/fig3_single_prediction.png` 并标注 `图 4：单图预测说明图（基线测试集样本）`。
   - 实测：在临时服务对非基线图片 `R00006.jpg` 调 `POST /api/predict_image` 后生成报告，图 4 base64 与 `console_outputs/predict_one/fig3_single_prediction.png` 完全一致（`uses_latest_figure=True`），未使用基线图（`uses_baseline_figure=False`），无“基线测试集样本”字样；当同目录图不存在时回退到基线图并出现该标注（`T04 fallback to baseline caption: True`）。
4. **回归测试**：`python -B tests\test_console.py` → `Ran 12 tests in 12.214s` / `OK` / exit 0；8 个测试文件共 **86 项**全部通过、全部 `EXIT_CODE=0`。
5. **两套 dist**：`app/rose_detect/console.py` 均为 `c77cd9f9…` 与仓库一致；manifest `package_files_count=18`、`self_checks.passed=True`；真实启动后 `/api/status`（`is_dist=True`、dataset 2458、model True）、`/api/predict_sample 6`（`0 黑斑病`、`leaf_size=16`、`PASS (0 diffs)`）、非 ZIP 上传 400、`/api/report/generate` 报告含 `叶容量 = 16`，服务停止后端口关闭、报告目录已恢复。
6. **最终裁决：APPROVE。**

---

## 1. 被审查产物快照（最终冻结状态）

以下数值均为本 Critic 直接从最终磁盘计算（SHA-256 小写十六进制，时间为本机本地时间）。

| 产物 | 路径 | bytes | sha256 | mtime |
| --- | --- | ---: | --- | --- |
| 操控台后端（最终） | `rose_detect/console.py` | 103,596 | `c77cd9f9f7308e9cd805ecf90e95c7397e2bbf0726a426704fe3b79fa21440f3` | 2026-12-29 14:48:01 |
| 操控台前端 | `rose_detect/console_ui.py` | 44,581 | `f0dae6175895652b0aa53260a1d47a00b2428655b20b6cab22d5240e5eb9b743` | 2026-12-29 13:55:02 |
| CLI | `rose_detect/cli.py` | 20,519 | `02b9bdd852ec1debdd7e4847d3477a68efc9d636b5f48ff446e81d42a78249a5` | 2026-12-29 13:48:44 |
| 技术仪表盘生成器 | `rose_detect/report.py` | 154,439 | `577c7b639a3f27aeb6925a873f0065e743bba11a5ae922cc5daf85589fcc2928` | 2026-12-29 13:31:28 |
| 操控台测试（12 项） | `tests/test_console.py` | 23,655 | `e8318dc604cdd577baa3396b73749c9e100466b37d9f30818aa29e67c9b8d51b` | 2026-12-29 14:51:44 |
| dist 构建脚本 | `scripts/build_dist.py` | 22,021 | `57d7e3020cd1774e5a261b3c067970cfe938de75cfbfca19321477f8d07971d7` | 2026-12-29 13:04:28 |
| 仓库根启动器（Windows） | `rose-console.cmd` | 201 | `4c4da66bea2c1d605bb8977e14d9f674c1a876964bfb426ea420204f1980d634` | 2026-12-29 13:04:43 |
| 仓库根启动器（Linux） | `rose-console.sh` | 220 | `9169631ebf8d54bf5b41fb58cca4b32dbb523426ca89d3ce3d85bbeaefec32c1` | 2026-12-29 13:04:43 |
| 技术仪表盘（最终） | `artifacts/report/dashboard.html` | 11,496,471 | `5cfeea256a89793dc15900719548efd351f35dbf65c9095c38e2fbfb794added` | 2026-12-29 15:05:51 |
| 仪表盘构建日志 | `artifacts/logs/build_report.log` | 365 | `1dc897ae3fd22e292db91d48c4e93eeda64f731267931157c59b7873a1a118a8` | 2026-12-29 15:05:52 |
| 示例检测报告（最新） | `artifacts/console_reports/rose_leaf_detection_report_latest.html` | 6,321,878 | `a0bea18820b8efa16c0967ed333c198b43492acfa2e695e3b5b522b3aa59f406` | 2026-12-29 14:54:02 |
| 示例检测报告（时间戳版） | `artifacts/console_reports/rose_leaf_detection_report_20261229_145402.html` | 6,321,878 | `a0bea18820b8efa16c0967ed333c198b43492acfa2e695e3b5b522b3aa59f406` | 2026-12-29 14:54:02 |
| 旧版示例报告（历史留存） | `artifacts/console_reports/rose_leaf_detection_report_20261229_133408.html` | 6,321,930 | `fb8638b4d9f61e4160b32a1b242ca6e5eacd1ed4139abed6d23dc5790ff9a0e7` | 2026-12-29 13:34:09 |
| 报告元数据 | `artifacts/console_reports/latest_report.json` | 703 | `829f595f7f665e1941d8bae5ec67ba947e322f36e61ee2d28d55c2cc6466d9f0` | 2026-12-29 14:54:02 |
| 基线单图预测 JSON | `artifacts/predict_one/pred_one.json` | 10,545 | `f4a5829c8e55be03073e0c71785ce6f9bdd02285b8abfb646a39a9fbf1db28a2` | 2026-12-29 14:53:41 |
| 基线单图预测图 | `artifacts/predict_one/fig3_single_prediction.png` | 3,156,883 | `696036854f8d5d7225c71251df8f1f9271181a261092b1095baf57d6fceaaa4e` | 2026-12-29 14:53:41 |
| 需求规格 | `docs/SPEC.md` | 82,077 | `b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37` | 2026-12-28 22:53:35 |
| 使用说明书 | `docs/DUAL_PLATFORM_USER_MANUAL.md` | 44,239 | `b883126dfdde3956f80f087eda3c07bbb10334e053ae9dc9c7a639efe22aa317` | 2026-12-29 15:06:33 |
| dist 交付文档 | `docs/DIST_DELIVERY.md` | 22,501 | `07e51e5d898fdf4aff7812b4f1af50073be51d60c9886d4042a94c98dac0944b` | 2026-12-29 15:05:08 |
| 优化与增强报告 | `docs/OPTIMIZATION_REPORT.md` | 64,296 | `d78a2100225be5d1ea4514e8d935acb6a7c4492944cbe33842836191757db033` | 2026-12-29 15:05:08 |
| 交付记录 | `docs/DELIVERY_RECORD.md` | 14,037 | `4575511bfef178e62e32c7f4c4a98186cc4ff49a2dec5c9aa91da6ae042401d4` | 2026-12-29 15:05:08 |
| README | `README.md` | 59,034 | `2e8dd8e7326e533740c98fcdc08667cabdd7a51df8bd659c46cd34ed994dccf9` | 2026-12-29 14:55:39 |
| 源码合规审计 | `artifacts/evidence/source_compliance_audit.json` | 2,866 | `6d39e5b40bfd583200bafc96a9aafee35b29cb264aa8e6d30e731e7d8a269597` | 2026-12-29 13:33:47 |
| 证据索引 | `artifacts/evidence/evidence_index.json` | 4,530 | `b6ad5dcef2a7382137e64485b2f82aef0261187e454f6cdea93980d7f7a48a6f` | 2026-12-29 13:33:47 |
| dist 状态汇总 | `artifacts/dist/dist_status.json` | 17,707 | `75e077503e5fc9f60b0e04b4674f5b7701a007eda6010cf3ec6baf17d51c68ba` | 2026-12-29 14:56:15 |
| 自动验收报告 | `artifacts/acceptance/acceptance_report.json` | 12,841 | `c3c3a8a504f0b64a5db02d25531c751d83a45450740f33c70b16c5240d4c0523` | 2026-12-29 13:33:54 |
| 测试日志（8 个文件） | `artifacts/logs/python_tests.log` | 13,226 | `7094306de7fd8c63f3071b07fb0f2dfb1bce133f4337a88b217f799537aba379` | 2026-12-29 15:08:40 |
| 操控台测试日志 | `artifacts/logs/test_console.log` | 1,577 | `ee6758e9d3950deb4f1c7d48ef36ee634c08ab22587086cb3575981bc600eb4d` | 2026-12-29 15:09:48 |
| Windows dist manifest | `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\dist_manifest.json` | 5,503 | `5c10db0232445aa2d0e7ded1c5debee0139aa5f69f7cf9f79a8846d5ff183cbb` | 2026-12-29 14:55:59 |
| Windows dist `console.py` | `...\rose-detect-dist-win\app\rose_detect\console.py` | 103,596 | `c77cd9f9f7308e9cd805ecf90e95c7397e2bbf0726a426704fe3b79fa21440f3` | 2026-12-29 14:48:01 |
| Windows dist `console_ui.py` | `...\rose-detect-dist-win\app\rose_detect\console_ui.py` | 44,581 | `f0dae6175895652b0aa53260a1d47a00b2428655b20b6cab22d5240e5eb9b743` | 2026-12-29 13:55:02 |
| Windows dist `cli.py` | `...\rose-detect-dist-win\app\rose_detect\cli.py` | 20,519 | `02b9bdd852ec1debdd7e4847d3477a68efc9d636b5f48ff446e81d42a78249a5` | 2026-12-29 13:48:44 |
| Windows dist `report.py` | `...\rose-detect-dist-win\app\rose_detect\report.py` | 154,439 | `577c7b639a3f27aeb6925a873f0065e743bba11a5ae922cc5daf85589fcc2928` | 2026-12-29 13:31:28 |
| Windows dist 引擎 | `...\rose-detect-dist-win\engine\rose_engine.exe` | 248,940 | `84437b5997617723008c1066da429efde7c44750ce7a588e2e2d6dcd2a7cd662` | 2026-12-29 06:24:00 |
| Windows dist 最新报告（实现方留存） | `...\run\artifacts\console_reports\rose_leaf_detection_report_20261229_150148.html` | 6,322,632 | `935e82c55618e5a6473d296380027f256c30c55c4fe679bfb671c3b46c8ccee8` | 2026-12-29 15:01:48 |
| WSL dist manifest | `/home/chy/rose-detect-dist-linux/dist_manifest.json` | 5,283 | `e59be706ff59b4e91974d9dc32fbea6fffc36eeff7df15203ecc6ace90a995d4` | 2026-12-29 14:56:00 |
| WSL dist `console.py` | `/home/chy/rose-detect-dist-linux/app/rose_detect/console.py` | 103,596 | `c77cd9f9f7308e9cd805ecf90e95c7397e2bbf0726a426704fe3b79fa21440f3` | 2026-12-29 14:48:01 |
| WSL dist `console_ui.py` | `/home/chy/rose-detect-dist-linux/app/rose_detect/console_ui.py` | 44,581 | `f0dae6175895652b0aa53260a1d47a00b2428655b20b6cab22d5240e5eb9b743` | 2026-12-29 13:55:02 |
| WSL dist `cli.py` | `/home/chy/rose-detect-dist-linux/app/rose_detect/cli.py` | 20,519 | `02b9bdd852ec1debdd7e4847d3477a68efc9d636b5f48ff446e81d42a78249a5` | 2026-12-29 13:48:44 |
| WSL dist `report.py` | `/home/chy/rose-detect-dist-linux/app/rose_detect/report.py` | 154,439 | `577c7b639a3f27aeb6925a873f0065e743bba11a5ae922cc5daf85589fcc2928` | 2026-12-29 13:31:28 |
| WSL dist 引擎 | `/home/chy/rose-detect-dist-linux/engine/rose_engine` | 168,832 | `1729cafad56d483fa753d0ad9e104c7d3296dd04aa7906b54c64441a64593ed0` | 2026-12-29 06:24:04 |
| WSL dist 最新报告（实现方留存） | `/home/chy/rose-detect-dist-linux/run/artifacts/console_reports/rose_leaf_detection_report_20261229_150209.html` | 6,116,621 | `7af20ecc0f6d1f59f8e42c9f2cdba277e074739f1ff5c64bb8c82e91405fee54` | 2026-12-29 15:02:09 |

### 1.1 审查期间并发变更与冻结时间线（如实记录）

审查期间实现方持续收尾修改并多次重建 dist / dashboard。本报告以 15:10 第二次冻结通知后的最终磁盘状态为准，所有受影响项均已重跑。

| 时间 | 观察到的变更 | 当时大小 / 哈希 | 处理方式 |
| --- | --- | --- | --- |
| 13:38 基线 | 早期版本 | `console.py` 100,533 B `3612b568…`；`console_ui.py` 44,715 B `6368e191…`；`test_console.py` 19,456 B `e22c3e79…` | 建立只读基线 |
| 13:38:37–13:39:49 | 流式 ZIP 上传等修改 | `console.py` 102,327 B `cb26666d…`；`console_ui.py` 44,740 B `5450bb27…`；`test_console.py` 20,909 B | 在此版本实测发现 T-01 |
| 13:41:17–13:41:19 | 两套 dist 首次重建 | manifest 5,503 / 5,283 B | 继续核验 |
| 13:47 左右 | 本 Critic 向 lead 报告 `/api/job/cancel` 死锁 | — | — |
| 13:48:44–13:58:16 | `cli.py` 支持 console `--engine`；`console_ui.py` 默认设备 auto 等；`console.py` 修复 T-01；新增第 12 项测试 | `console.py` 102,386 B `f4b9d58e…`；`console_ui.py` 44,581 B `f0dae617…`；`cli.py` 20,519 B `02b9bdd8…`；`test_console.py` 22,858 B `89f7da72…` | 重跑 12 / 86 项测试与 HTTP |
| 13:59:38–13:59:39 | 文档统一为 12 项 / 86 项 | — | 核对文档一致性 |
| 14:00:42–14:00:47 | 两套 dist 第二次重建 | manifest 5,503 / 5,283 B | 重新核验 dist |
| 14:17:27–14:31:51 | 文档与 `dashboard.html` 多轮同步（最终 11,495,818 B `d73062f1…`、文档 86/12 等） | dashboard 11,495,818 B `d73062f1…` | 第一轮终审提出 T-02/T-03/T-04 等 |
| 14:48:01 | `console.py` 修复 T-02 / T-03 / T-04 | 103,596 B `c77cd9f9…` | 第二轮复核对象 |
| 14:51:44 | `tests/test_console.py` 新增 T-02/T-03/T-04 断言（仍 12 项） | 23,655 B `e8318dc6…` | 重跑 12 / 86 项测试 |
| 14:53:41 | 重新生成 `artifacts/predict_one/pred_one.json`（含 `leaf_size: 16`） | 10,545 B `f4a5829c…` | 核对示例报告 |
| 14:54:02 | 重新生成仓库示例检测报告 | 6,321,878 B `a0bea188…` | 核对报告内容 |
| 14:55:39–15:06:33 | 文档更新（README / DIST_DELIVERY / OPTIMIZATION_REPORT / DELIVERY_RECORD / DUAL_PLATFORM_USER_MANUAL）与 `dashboard.html` 重建（15:05:51，11,496,471 B `5cfeea25…`） | — | 复核文档链接与声明值 |
| 14:55:59–14:56:00 | 两套 dist 第三次重建（含 `console.py` `c77cd9f9…`） | manifest 5,503 / 5,283 B；dist_status 14:56:15 | 复核 manifest、哈希与 HTTP |
| 14:55:59–15:09:48 | 测试日志刷新（`python_tests.log` 15:08:40、`test_console.log` 15:09:48） | — | 冻结前最后变更 |
| 约 15:10 | lead 通知“T-02/T-03/T-04 已全部修复并请聚焦复核” | — | 第二轮复核：15:11–15:35 重跑所有受影响项，确认无新变更 |

---

## 2. 逐项检查

结论取值：**通过** / **失败** / **受限**。

### A. 代码与 UI

| 编号 | 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | --- | ---: | --- | --- | --- |
| A-01 | UI 无外链/外部脚本/外部字体（精确命令） | `python -B -c "from rose_detect.console_ui import build_html; p=build_html(); print(len(p), p.count('http://'), p.count('https://'), p.count('<script src='))"` | 0 | `38717 0 0 0` | 通过 | `rose_detect/console_ui.py` |
| A-02 | UI 无 `<link>`/`@import`/`url(...)`、按钮/表单/页签统计 | `python -B -c` 统计脚本 | 0 | `ui_chars=38717 ui_utf8_bytes=44385 http=0 https=0 script_src=0 link=0 import=0 url_paren=0`；`buttons=51 inputs=5 selects=3 textareas=0 onclick=43`；`tabs=overview,dataset,train,results,predict,batch,report,system`；`input_types=text,file,number,number,file`；`has_jobDock=True has_cancel_button=True`；`labels_present=True` | 通过（唯一文本输入为数据集目录路径 `#datasetPath`，不是命令行/Shell 输入框） | `rose_detect/console_ui.py:117-124, 175, 180, 204-205, 247, 299-308` |
| A-03 | 8 大功能区 + 底部任务栏 | 代码审阅 `rose_detect/console_ui.py` | — | 8 个导航页签：系统概览、1. 导入数据集、2. 训练与评测、3. 结果对比、4. 单图识别、5. 批量测试、6. 检测报告、7. 系统自检与日志；`<div id="jobDock">` 固定在底部，含步骤芯片、日志 `<pre id="jobLog">`、`取消任务` 按钮 | 通过 | `rose_detect/console_ui.py:117-124, 299-308` |
| A-04 | 前端 JS 语法 | 提取 `<script>` 到 `%TEMP%\critic_console_js_*.js` 后执行 `node --check <file>`（node v24.22.3） | 0（提取 0 / 检查 0） | `extracted_chars 21111`；`EXTRACT_EXIT=0`；`NODE_CHECK_EXIT=0`；`js_cleaned=True` | 通过 | 本报告 §2.A 详细输出 |
| A-05 | HTTP API 端点齐全 | `python -B` 对源码断言 19 个端点字符串 | 0 | `ENDPOINTS checked=19 missing=[]`（`/`、`/index.html`、`/favicon.ico`、`/api/status`、`/api/job`、`/api/job/start`、`/api/job/cancel`、`/api/dataset/import`、`/api/dataset/upload`、`/api/results`、`/api/samples`、`/api/predict_image`、`/api/predict_sample`、`/api/report/generate`、`/api/reports`、`/api/report/download`、`/api/artifact_file`、`/api/technical_doc`、`/api/upload_image`） | 通过 | `rose_detect/console.py:2000-2179`（GET 路由 2006-2079，POST 路由 2098-2179） |
| A-06 | `safe_extract_zip` 防路径穿越 + 非 ZIP 中文错误（T-03） | `python -B` 直接调用 `safe_extract_zip` 测试非 ZIP、`../evil.txt`、`..\evil.txt`、`a/../../evil2.txt`、绝对路径、合法 ZIP | 0 | `T03 nonzip safe_extract_zip ValueError: 上传的文件不是有效的 ZIP 压缩包`；`T03 traversal ValueError: 不安全的 ZIP 条目：../evil.txt`；`ZIP nested_traversal -> ValueError: 不安全的 ZIP 条目：a/../../evil2.txt evil_created=False`；`ZIP abs_path -> ValueError: 不安全的 ZIP 条目：C:/evil3.txt evil_created=False`；`T03 valid: b'hello'` | 通过（T-03 已修复） | `rose_detect/console.py:211-231`（`BadZipFile` 217-218，`relative_to` 校验 223-227） |
| A-07 | `build_steps("full_pipeline", {})` 返回 10 个 deferred 步骤 | `python -B` 调用 `RoseConsole.build_steps` | 0 | `FULL_PIPELINE n=10 all_deferred=True`；步骤：数据预处理 / 训练编码器 / 提取三轨特征 / VAL 选参 / 实验一（特征对比） / 实验二（检索对比） / 单图预测（测试集首张） / 批量测试 TEST 490 张 / 导出证据 / 生成检测报告 | 通过 | `rose_detect/console.py:1017-1063`（full_pipeline 分支 1051-1063） |
| A-08 | `_step_extract`、`_step_predict_one`、`_step_export_evidence` 产物路径前后一致 | `python -B` 打印三步命令关键参数并断言 | 0 | `PATH_CONSISTENT predict_one_json=True figure=True extract_out=C:\Users\13998\OneDrive\Desktop\123\artifacts\features`；`PREDICT_ONE out-json=...\artifacts\predict_one\pred_one.json figure-out=...\artifacts\predict_one\fig3_single_prediction.png trace-out=...\artifacts\predict_one\trace_one.json`；`EXPORT_EVIDENCE out-dir=...\artifacts\evidence pred-one-json=...\artifacts\predict_one\pred_one.json` | 通过 | `rose_detect/console.py:873-891, 959-966, 992-1012` |
| A-09 | `report.py` 的 `extra_images` 跳过三个操控台运行目录 | `python -B` 在临时 artifacts 放置 `console_outputs/...png`、`console_uploads/x.png`、`console_reports/x.png`、`other/x.png`，调用 `collect_report_data` | 0 | `extra_images: [('other/extra.png', 'discovered')]`；`EXTRA_IMAGES ['other/x.png']`；`contains console_outputs: False`、`contains console_uploads: False`、`contains console_reports: False` | 通过 | `rose_detect/report.py:747-767`（`_console_runtime_dirs` 位于 750 行） |
| A-10 | `cli.py` 新增 `console` 子命令，原有 9 个业务子命令保留 | `python -B -m rose_detect --help`；`python -B -m rose_detect console --help`；`python -B -m rose_detect --version` | 0 / 0 / 0 | 子命令集合 `{prepare-data,train-encoder,extract-features,validate,exp1-features,exp2-structures,predict-one,predict-batch,export-evidence,console}`；console 选项 `--host --port --artifacts --dataset-root --no-browser --engine`；`rose-detect 1.0.0` | 通过 | `rose_detect/cli.py:152-158, 445-458` |
| A-11 | 仓库根启动器可运行 | `& .\rose-console.cmd --help` | 0 | `REPO_LAUNCHER_EXIT=0 FIRST=usage: rose-detect console [-h] [--host HOST] [--port PORT]`；`rose-console.cmd` 内容 `python -m rose_detect console %*`，`rose-console.sh` 内容 `exec python3 -m rose_detect console "$@"` | 通过 | `rose-console.cmd`、`rose-console.sh` |
| A-12 | T-02 `leaf_size` 回退（单元级） | `python -B` 调用 `_condense_prediction` 三种输入（顶层 leaf_size=32；仅 prediction.leaf_size=24；两者皆无） | 0 | `T02 leaf_size top: 32`；`T02 leaf_size nested: 24`；`T02 leaf_size default: 16`；`T02 report has 叶容量 = 16: True` | 通过（T-02 已修复） | `rose_detect/console.py:1160-1162, 1172, 1807` |
| A-13 | T-04 图 4 同目录优先 + 回退基线带标注（单元级） | `python -B` 构造 `console_outputs/predict_one/pred_one.json` + 同目录唯一 PNG，再删除该 PNG 观察回退 | 0 | `T04 uses latest figure: True caption baseline present when latest exists: False caption plain present: True`；`T04 fallback to baseline caption: True unique gone: True`；`T04 default baseline caption: False default leaf_size=16: True`（默认从 `artifacts/predict_one/pred_one.json` 同目录取图，使用普通图注） | 通过（T-04 已修复） | `rose_detect/console.py:1838-1857` |

#### §2.A 详细原始输出

A-01 / A-02 / A-04：

```text
38717 0 0 0
UI_EXIT=0
ui_chars=38717 ui_utf8_bytes=44385 http=0 https=0 script_src=0 link=0 import=0 url_paren=0
buttons=51 inputs=5 selects=3 textareas=0 onclick=43
tabs=overview,dataset,train,results,predict,batch,report,system
input_types=text,file,number,number,file
has_jobDock=True has_cancel_button=True
labels_present=True
EXIT=0
extracted_chars 21111
NODE_CHECK_EXIT=0
js_cleaned=True
```

A-06 / A-07 / A-08 / A-09 / A-12 / A-13：

```text
T03 nonzip safe_extract_zip ValueError: 上传的文件不是有效的 ZIP 压缩包
T03 traversal ValueError: 不安全的 ZIP 条目：../evil.txt
T03 valid: b'hello'
pred_one keys: ['image', 'encoder_ckpt', 'train_bank', 'scaler', 'k', 'beta', 'leaf_size', 'retrieval_mode', 'query_vector', 'query_vector_norm', 'prediction', 'trace_out', 'figure']
pred_one leaf_size: 16 prediction keys: ['command', 'ok', 'status', 'mode', 'k_requested', 'k_used', 'beta', 'feat_dim', 'pred_label', 'pred_en', 'pred_zh', 'scores', 'votes', 'dist_sum', 'tie_break_level', 'neighbors', 'ops', 'compare_modes']
pred_one pred: 0 黑斑病
T02 leaf_size top: 32
T02 leaf_size nested: 24
T02 leaf_size default: 16
T04 uses latest figure: True caption baseline present when latest exists: False caption plain present: True
T02 report has 叶容量 = 16: True
T04 fallback to baseline caption: True unique gone: True
T04 default baseline caption: False default leaf_size=16: True
CLEANED True
ENDPOINTS checked=19 missing=[]
FULL_PIPELINE n=10 all_deferred=True
PATH_CONSISTENT predict_one_json=True figure=True extract_out=C:\Users\13998\OneDrive\Desktop\123\artifacts\features
EXTRA_IMAGES ['other/x.png']
STATIC_EXIT=0
REPO_LAUNCHER_EXIT=0 FIRST=usage: rose-detect console [-h] [--host HOST] [--port PORT]
```

---

### B. 测试与真实 HTTP

| 编号 | 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | --- | ---: | --- | --- | --- |
| B-01 | `tests\test_console.py` 全部通过（最终冻结版） | `python -B tests\test_console.py` | 0 | 12 项全部 `ok`；`Ran 12 tests in 12.214s`；`OK` | 通过（注：最初交接说明 11 项，冻结版为 12 项：新增 `test_http_job_cancel_idle_and_running_no_deadlock`，并增加 T-02/T-03/T-04 断言） | `tests/test_console.py`、`artifacts/logs/test_console.log` |
| B-02 | 8 个测试文件合计（最终冻结版） | 逐个 `python -B tests\<file>` | 全部 0 | `test_data_governance.py` 12，`test_traditional.py` 16，`test_encoder.py` 7，`test_plots.py` 15，`test_cli_smoke.py` 9，`test_report.py` 8，`test_artifacts_integrity.py` 7，`test_console.py` 12 → `TOTAL_TESTS=86`，每文件 exit 0 | 通过（注：最初交接说明合计 85 项，冻结版 86 项） | `artifacts/logs/python_tests.log` |
| B-03 | `GET /` | 真实 `ThreadingHTTPServer`（`create_server(host="127.0.0.1", port=0, ...)`），`urllib` 请求 | 0 | `[GET /] status=200 bytes=44385 title=True console=True http=0 https=0 script_src=0`（“玫瑰花叶病虫害检测”“可视化操控台”均存在） | 通过 | `rose_detect/console.py:2006-2008` |
| B-04 | `GET /api/status` | 同上 | 0 | `[GET /api/status] status=200 ok=True is_dist=False engine.ok=True engine.version=1.0.0 model.ready=True dataset.valid=True total=2458 artifacts=C:\Users\13998\OneDrive\Desktop\123\artifacts`；`class_counts={"黑斑病": 335, "霜霉病": 316, "干叶": 712, "健康叶": 668, "虫孔": 427}` | 通过 | `rose_detect/console.py:2012-2014, 1067-1102` |
| B-05 | `GET /api/results` | 同上 | 0 | `[GET /api/results] status=200 tracks=4 pb=489/490 acc=0.9979591836734694 latest_leaf=16 latest_pred=0/黑斑病`；tracks = traditional 91.84% / deep_frozen 98.16% / deep_trained 99.80% / deep_trained_orig_only 99.80% | 通过 | `rose_detect/console.py:2018-2020, 1201-1270` |
| B-06 | `GET /api/samples` | 同上 | 0 | `[GET /api/samples] status=200 count=30 first={'sample_id': 6, 'display_id': 'R00005', 'label_zh': '黑斑病', 'label_en': 'Black Spot', 'file_name': 'Black_Sport (14).jpg'}` | 通过 | `rose_detect/console.py:2021-2023, 716-733` |
| B-07 | `GET /api/technical_doc` | 同上 | 0 | `[GET /api/technical_doc] status=200 bytes=11496471`（与最终技术仪表盘 11,496,471 bytes 一致） | 通过 | `rose_detect/console.py:2027-2033` |
| B-08 | `POST /api/job/start {"task":"selfcheck"}` → 轮询 `/api/job` | 同上 | 0 | `state=success exit_code=0 steps=[('检查 Python 包版本', 'success', 0), ('检查 C11 引擎版本', 'success', 0), ('运行 C11 引擎原生测试（test-ds）', 'success', 0)] passed34=True failed0=True` | 通过（3 步均 success，日志含 `"passed":34` 与 `"failed":0`） | `rose_detect/console.py:1017-1024, 2135-2140` |
| B-09 | 运行中重复启动任务 | 同上 | 0（业务返回 409） | `[POST /api/job/start while running] status=409 body={"ok": false, "error": "已有任务正在运行，请等待完成或先点击“取消任务”。"}` | 通过 | `rose_detect/console.py:2087-2088`（`do_POST` 捕获 `RuntimeError` 返回 409）、`JobManager.start:310` |
| B-10 | `POST /api/job/cancel` 空闲/运行中（T-01 修复后回归） | 同上 + 临时慢任务 | 0 | `[POST /api/job/cancel running] status=200 ok=True`；`[GET /api/job after cancel] state=cancelled steps=[('slow', 'cancelled')]`；`[GET /api/status after cancel] status=200`；空闲 cancel 200 且 `state=idle`（全新服务测试） | 通过（T-01 已关闭） | `rose_detect/console.py:346-362` |
| B-11 | `POST /api/report/generate` + `GET` 报告 URL | 同上（先做过 predict_sample 6） | 0 | `[POST /api/report/generate] status=200 bytes=6321897 GET=200 leaf16=True http=0 https=0 dataimg=5`；无 report 早期生成：6,321,878 bytes（与示例一致，见 C） | 通过（含 `叶容量 = 16`；无外链；5 张 base64 图） | `rose_detect/console.py:2174-2176, 1374-1404` |
| B-12 | `GET /api/reports` 与 `GET /api/report/download` | 同上 | 0 | `[GET /api/reports] status=200 count=1 names=['rose_leaf_detection_report_20261229_152348.html']`；`[GET /api/report/download latest] status=200 bytes=6321897` | 通过 | `rose_detect/console.py:2024-2026, 2060-2078` |
| B-13 | `POST /api/predict_sample {"sample_id":6}` | 同上 | 0 | `[POST /api/predict_sample 6] status=200 pred=0/黑斑病 leaf_size=16 eq=PASS (0 diffs) top1=22 figure_url=/api/artifact_file?path=predict_one/fig3_single_prediction.png`；`image_data_url` 前缀 `data:image/jpeg;base64,/9j/4AA` | 通过（`leaf_size=16`） | `rose_detect/console.py:2159-2171` |
| B-14 | `POST /api/predict_image`（非法图片 / 非基线真实图片） | 同上：`b"this is not an image"`；`artifacts/work_data/demo_samples/Black_Spot/R00006.jpg` | 0 | 非法：`status=400 body={"ok": false, "error": "不是有效的图片文件：cannot decode image: cannot identify image file <_io.BytesIO object at 0x000001F990E7FF10>"}`；真实：`status=200 pred=0/黑斑病 leaf_size=16 eq=PASS (0 diffs) top1=29` | 通过（非法图片 400） | `rose_detect/console.py:2152-2158, 1280-1297` |
| B-15 | `/api/artifact_file` 路径穿越防护 | 同上：`../rose_detect/cli.py`、`..\rose_detect\cli.py`、`../../docs/SPEC.md`、`C:\Windows\win.ini`、合法/缺失路径 | 0 | `../rose_detect/cli.py` → `status=400 body={"ok": false, "error": "非法路径"}`；`..\rose_detect\cli.py` → 400；`../../docs/SPEC.md` → 400；`C:\Windows\win.ini` → 400；`exp1/exp1_summary.json` → 200（JSON）；`exp1/missing.json` → 404 `{"ok": false, "error": "文件不存在"}` | 通过 | `rose_detect/console.py:2035-2058` |
| B-16 | `/api/report/download` 路径穿越防护 | 同上 | 0 | `../rose_detect/cli.py` → 400；`..\..\README.md` → 400；`..%2f..%2fREADME.md` → 400；`foo.txt` → 400；`missing.html` → 404；生成的报告 → 200（6,321,897 bytes） | 通过 | `rose_detect/console.py:2060-2078` |
| B-17 | `/api/dataset/upload` 非 ZIP / 穿越 ZIP / 空上传（T-03 修复后） | 同上：`b"not a zip file"`；ZIP 含 `../evil.txt`；空 body | 0 | 非 ZIP：`status=400 body={"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}`；穿越 ZIP：`status=400 body={"ok": false, "error": "不安全的 ZIP 条目：../evil.txt"} evil_exists=False`；空上传：`status=400 body={"ok": false, "error": "上传的 ZIP 内容为空"}`；失败后 `uploads_after=['20261229_151740_R00006.jpg']`（无临时 ZIP/dataset 残留） | 通过（T-03 已关闭） | `rose_detect/console.py:2103-2134, 1317-1343` |
| B-18 | `/api/dataset/import` 无效路径 / 未知任务 | 同上 | 0 | `[POST /api/dataset/import missing] status=400 body={"ok": false, "error": "目录不存在：...\\missing"}`；`[POST /api/job/start unknown] status=400 body={"ok": false, "error": "未知任务：no_such_task"}` | 通过 | `rose_detect/console.py:2098-2101, 2135` |
| B-19 | `GET /favicon.ico`、未知接口 | 同上 | 0 | `GET /favicon.ico status=204 bytes=0`；`GET /api/nope status=404 body={"ok": false, "error": "未知接口：/api/nope"}` | 通过 | `rose_detect/console.py:2009-2011, 2179` |
| B-20 | 真实 CLI 启动 `python -B -m rose_detect console`（含 `--engine`）并停止 | 临时 Python 子进程：`python -B -m rose_detect console --host 127.0.0.1 --port 53827 --no-browser --dataset-root "<选题3-数据集>" --engine "C:\Users\13998\OneDrive\Desktop\123\build\rose_engine.exe"` | 0 | `[CLI launch] pid=49732 port=53827 status_ok=True engine.ok=True engine.path=C:\Users\13998\OneDrive\Desktop\123\build\rose_engine.exe model.ready=True dataset.valid=True total=2458 is_dist=False engine_is_requested=True`；`GET / status=200 bytes=44385 title=True`；`PORT_CLOSED=True (connect_ex=10035)` | 通过 | `rose_detect/cli.py:445-458` |
| B-21 | 测试与审查未污染仓库 artifacts | 与 15:10 冻结后磁盘快照逐文件比对 SHA-256 | 0 | 仓库内除本报告外无任何测试/审查产生的文件新增或改动；最近变更均为实现方在 15:09:48 之前的日志/文档/源码更新 | 通过 | 本报告 §2.E.13 |
| B-22 | T-04 真实 HTTP 端到端：非基线 `R00006.jpg` 单图识别后生成的报告使用同一次预测的图 4 | 临时服务：`POST /api/predict_image`（R00006.jpg）→ `POST /api/report/generate` → `GET` 报告 | 0 | `[POST /api/predict_image R00006.jpg] status=200 pred=0/黑斑病 leaf_size=16 eq=PASS (0 diffs) top1=29`；`console figure bytes=686532 equals_baseline_figure=False`；`[POST /api/report/generate after R00006] status=200 bytes=3026381 GET=200 contains_leaf16=True uses_latest_figure=True uses_baseline_figure=False baseline_caption=False`；`report pred text: True` | 通过（图 4 与 §四文字结果同源） | `rose_detect/console.py:1838-1857` |

#### §2.B 详细原始输出

B-01（`python -B tests\test_console.py`）：

```text
test_http_dataset_import_synthetic (__main__.ConsoleHTTPTests.test_http_dataset_import_synthetic) ... ok
test_http_end_to_end_selfcheck_report_and_security (__main__.ConsoleHTTPTests.test_http_end_to_end_selfcheck_report_and_security) ... ok
test_http_job_cancel_idle_and_running_no_deadlock (__main__.ConsoleHTTPTests.test_http_job_cancel_idle_and_running_no_deadlock) ... ok
test_http_predict_sample_and_invalid_image_upload (__main__.ConsoleHTTPTests.test_http_predict_sample_and_invalid_image_upload) ... ok
test_cli_help_lists_console (__main__.ConsoleStaticTests.test_cli_help_lists_console) ... ok
test_inspect_dataset_synthetic_merges_black_sport (__main__.ConsoleStaticTests.test_inspect_dataset_synthetic_merges_black_sport) ... ok
test_inspect_real_dataset (__main__.ConsoleStaticTests.test_inspect_real_dataset) ... ok
test_report_generation_empty_artifacts_no_crash (__main__.ConsoleStaticTests.test_report_generation_empty_artifacts_no_crash) ... ok
test_report_generation_real_artifacts (__main__.ConsoleStaticTests.test_report_generation_real_artifacts) ... ok
test_task_catalog_and_deferred_full_pipeline (__main__.ConsoleStaticTests.test_task_catalog_and_deferred_full_pipeline) ... ok
test_ui_html_static_assets_and_chinese_buttons (__main__.ConsoleStaticTests.test_ui_html_static_assets_and_chinese_buttons) ... ok
test_zip_extraction_safe_and_dataset_import (__main__.ConsoleStaticTests.test_zip_extraction_safe_and_dataset_import) ... ok

----------------------------------------------------------------------
Ran 12 tests in 12.214s

OK
TEST_CONSOLE_EXIT=0
```

B-02（8 个测试文件，最终冻结版）：

```text
FILE=test_data_governance.py EXIT=0 COUNT=12 SEC=1.7 TAIL=Ran 12 tests in 1.482s ||  || OK
FILE=test_traditional.py EXIT=0 COUNT=16 SEC=0.9 TAIL=Ran 16 tests in 0.738s ||  || OK
FILE=test_encoder.py EXIT=0 COUNT=7 SEC=23.2 TAIL=[PASS] test_train_encoder_full_mode_cpu (4.98s) || [PASS] test_extract_deep_features_feature_banks (5.97s) || TOTAL: 7 passed, 0 failed in 20.16s
FILE=test_plots.py EXIT=0 COUNT=15 SEC=10.8 TAIL=  [PNG OK] pred_minimal.png: 314198 bytes, 4706x2812 px, dpi=(299.9994, 299.9994) ||   [PNG OK] pred_no_evidence.png: 314198 bytes, 4706x2812 px, dpi=(299.9994, 299.9994) ||   [PNG OK] heap_no_reject.png: 315133 bytes, 4189x2607 px, dpi=(299.9994, 299.9994)
FILE=test_cli_smoke.py EXIT=0 COUNT=9 SEC=41.4 TAIL=Ran 9 tests in 41.188s ||  || OK
FILE=test_report.py EXIT=0 COUNT=8 SEC=2.3 TAIL=Ran 8 tests in 2.124s ||  || OK
FILE=test_artifacts_integrity.py EXIT=0 COUNT=7 SEC=0.4 TAIL=Ran 7 tests in 0.318s ||  || OK
FILE=test_console.py EXIT=0 COUNT=12 SEC=14.8 TAIL=Ran 12 tests in 14.456s ||  || OK
TOTAL_TESTS=86
```

B-03 ~ B-14（仓库最终冻结版真实 HTTP 输出）：

```text
[GET /] status=200 bytes=44385 title=True console=True http=0 https=0 script_src=0
[GET /api/status] status=200 ok=True is_dist=False engine.ok=True engine.version=1.0.0 model.ready=True dataset.valid=True total=2458 artifacts=C:\Users\13998\OneDrive\Desktop\123\artifacts
[GET /api/results] status=200 tracks=4 pb=489/490 acc=0.9979591836734694 latest_leaf=16 latest_pred=0/黑斑病
[POST /api/job/start selfcheck] status=200 state=running
  [GET /api/job] state=success exit_code=0 steps=[('检查 Python 包版本', 'success', 0), ('检查 C11 引擎版本', 'success', 0), ('运行 C11 引擎原生测试（test-ds）', 'success', 0)] passed34=True failed0=True
[POST /api/job/cancel idle] status=200 ok=True state=success
[POST /api/job/cancel running] status=200 ok=True
  [GET /api/job after cancel] state=cancelled steps=[('slow', 'cancelled')]
[POST /api/report/generate baseline] status=200 bytes=6321878 GET=200 contains_leaf16=True contains_caption_plain=True contains_baseline_caption=False http=0 https=0 dataimg=5
[GET /api/samples] status=200 count=30 first={'sample_id': 6, 'display_id': 'R00005', 'label_zh': '黑斑病', 'label_en': 'Black Spot', 'file_name': 'Black_Sport (14).jpg'}
[GET /api/technical_doc] status=200 bytes=11496471
[POST /api/predict_sample 6] status=200 pred=0/黑斑病 leaf_size=16 eq=PASS (0 diffs) top1=22 figure_url=/api/artifact_file?path=predict_one/fig3_single_prediction.png
[POST /api/report/generate] status=200 bytes=6321897 GET=200 leaf16=True http=0 https=0 dataimg=5
[GET /api/reports] status=200 count=1 names=['rose_leaf_detection_report_20261229_152348.html']
[GET /api/report/download latest] status=200 bytes=6321897
[POST /api/job/start while running] status=409 body={"ok": false, "error": "已有任务正在运行，请等待完成或先点击“取消任务”。"}
[POST /api/job/cancel running] status=200 ok=True
[GET /api/job after cancel] state=cancelled steps=[('slow', 'cancelled')]
[GET /api/status after cancel] status=200
TEMP_CLEANED True
```

B-20（CLI 真实启动）：

```text
[CLI launch] pid=49732 port=53827 status_ok=True engine.ok=True engine.path=C:\Users\13998\OneDrive\Desktop\123\build\rose_engine.exe model.ready=True dataset.valid=True total=2458 is_dist=False engine_is_requested=True
  GET / status=200 bytes=44385 title=True
  GET /favicon.ico status=204 bytes=0
  GET /api/nope status=404 body={"ok": false, "error": "未知接口：/api/nope"}
  GET /api/artifact_file traversal status=400 body={"ok": false, "error": "非法路径"}
  GET /api/report/download traversal status=400 bytes=47
  PORT_CLOSED=True (connect_ex=10035)
```

---

### C. 检测报告质量

| 编号 | 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | --- | ---: | --- | --- | --- |
| C-01 | 仓库示例报告快照与元数据一致 | 读取 `latest_report.json` + 计算 SHA-256 | 0 | `existing bytes=6321878 sha256=a0bea18820b8efa16c0967ed333c198b43492acfa2e695e3b5b522b3aa59f406`；`latest_report.json`: `bytes: 6321878`, `sha256: a0bea188…`, `generated_at: 2026-12-29 14:54:02`, `name: rose_leaf_detection_report_20261229_145402.html` | 通过 | `artifacts/console_reports/rose_leaf_detection_report_latest.html`、`latest_report.json` |
| C-02 | `RoseConsole.generate_report(tempdir)` 与示例报告一致（时间戳归一化） | `python -B` 生成到临时目录并比较 | 0 | `fresh bytes=6321878 sha256=47728c6d2f492701ae20f1ca1f72dedb8d0b54b6482996755f241f0b10921f48 fresh_equals_existing_modulo_timestamp=True` | 通过（仅生成时间戳不同导致 SHA 不同） | `rose_detect/console.py:1374-1404` |
| C-03 | 数据集与治理账目（2458 / 5 / 1717 / 246 / 490 / 6868 / 9321） | 解析报告表格 | 0 | 报告 §一表格：`收到原图 \| 2458 \| 质量/同源冲突排除 \| 5`；`训练原图 \| 1717 \| 验证集 VAL \| 246`；`独立测试集 TEST \| 490 \| 训练集增强图（仅训练集） \| 6868`；`清单总行数 \| 9321 \| 同源簇总数 / 多成员簇 \| 2441 / 12`；五类分布表完整（黑斑病 335/0/234/34/67/936/1271，霜霉病 316/0/221/32/63/884/1200，干叶 712/0/499/71/142/1996/2708，健康叶 668/0/467/67/134/1868/2536，虫孔 427/5/296/42/84/1184/1606） | 通过 | 报告 §一；源值 `artifacts/work_data/accounting.json` |
| C-04 | 四特征对比（91.84% / 98.16% / 99.80% / 99.80%，提升 +7.96 / +1.63 百分点） | 解析报告 §三 3.1 表格与 §五结论 | 0 | 表格：`传统特征（64 维） traditional 64 450 / 490 91.84% 0.9103 基线`；`冻结预训练 ConvNeXt-Tiny（768 维，未微调基线） deep_frozen 768 481 / 490 98.16% 0.9785 +6.33 pp`；`数据集微调深度度量特征（256 维，仅训练集 5× 增强） deep_trained 256 489 / 490 99.80% 0.9976 +7.96 pp`；`深度度量特征（256 维，仅原图检索库，无 5× 增强） deep_trained_orig_only 256 489 / 490 99.80% 0.9976 +7.96 pp`；结论：`较传统 64 维特征（91.84%）提升 7.96 个百分点，较冻结预训练 768 维特征（98.16%）提升 1.63 个百分点` | 通过 | 报告 §三 3.1 与 §五；源值 `artifacts/exp1/exp1_summary.json` |
| C-05 | 检索对比（425.139 / 47.277 ms，8.99×，8585 → 703.36，23.23%，490 样本 0 差异） | 解析报告 §三 3.2 表格 | 0 | `耗时中位数 \| 425.139 ms \| 47.277 ms \| 球树快 8.99×`；`平均每查询耗时 \| 0.8676 ms \| 0.0965 ms \| —`；`平均距离计算次数 / 查询 \| 8585.00 \| 703.36 \| 减少 12.21×`；`比较次数 / 移动或交换次数 \| 4331600 / 8305 \| 346751 / 2939 \| —`；`访问结点 / 整棵剪枝 / 环带剪枝 \| — \| 122846 / 28533 / 114293 \| 整棵剪枝率 23.23%`；`等价门禁（预测 / Top-K / 距离） \| PASS：检查 490 张，差异 0，最大距离差 0.0 \| 模式：linear, balltree, fullsort` | 通过 | 报告 §三 3.2；源值 `artifacts/exp2/bench.json` |
| C-06 | 批量测试 489/490 = 99.80%、5×5 混淆矩阵、误判 R02422（虫孔→健康叶） | 解析报告 §三 3.3 | 0 | `测试集共 490 张，识别正确 489 张，准确率 99.80%（K = 1，β = 0，检索方式 = balltree）。混淆矩阵自检：通过。`；分类表：黑斑病 67/67 100.00%、霜霉病 63/63 100.00%、干叶 142/142 100.00%、健康叶 134/134 99.26%、虫孔 84/83 98.81%；5×5 矩阵行：`[67,0,0,0,0]`、`[0,63,0,0,0]`、`[0,0,142,0,0]`、`[0,0,0,134,0]`、`[0,0,0,1,83]`；误判表 `R02422 \| 2423 \| 虫孔 \| 健康叶 \| 0.043463871116496085`；在线/离线抽检 20 张，最大特征误差 `3.725290298461914e-08`（容差 1e-05），Top-K 全部一致 = True，预测全部一致 = True | 通过 | 报告 §三 3.3；源值 `artifacts/predict_batch/predict_batch.json`、`misclassified_test.csv` |
| C-07 | 单图预测（0 黑斑病，PASS (0 diffs)，叶容量 = 16） | 解析报告 §四 | 0 | `预测结果 0 · 黑斑病`；`英文类别：Black Spot　\|　K = 1，β = 0，叶容量 = 16，等价核验：PASS (0 diffs)`；五类得分：黑斑病 9474.3825（票 1），其余 0.0000（票 0）；最近邻 1：样本 22，黑斑病，0.010225；球树操作：访问结点 189，整棵剪枝 45，环带剪枝 246，距离计算 420 次；图 4 图注 `图 4：单图预测说明图` | 通过（T-02 已修复） | 报告 §四；`rose_detect/console.py:1160-1162, 1807` |
| C-08 | 五类中文名、结论与建议、无外链、图片 base64 内嵌 | 报告字符串与计数检查 | 0 | `五类中文名 True`；`结论与建议 True`；`无外链 True`（`http://=0 https://=0`）；`图片 base64 内嵌 True`（`data:image/=5`）；`单图 0 黑斑病 True`；`PASS (0 diffs) True`；`检查 490 张，差异 0 True` | 通过 | 报告全文 |
| C-09 | T-02 修复核验：报告“叶容量”不再为空 | 报告字符串检查 + `pred_one.json` 检查 | 0 | `叶容量 = 16 True`；`旧缺陷 叶容量为空 False`（`"叶容量 = ，" in plain` 为 False）；`pred_one leaf_size: 16` | 通过（原 T-02 已修复） | `rose_detect/console.py:1160-1162`；`artifacts/predict_one/pred_one.json` |
| C-10 | T-04 修复核验：报告图 4 与 §四文字同源 | 临时服务对 `R00006.jpg` 做 `predict_image` 后生成报告，检查内嵌图 base64 | 0 | `uses_latest_figure=True uses_baseline_figure=False baseline_caption=False`；报告内嵌图与 `console_outputs/predict_one/fig3_single_prediction.png`（686,532 bytes，非基线图）一致 | 通过（原 T-04 已修复） | `rose_detect/console.py:1838-1857` |
| C-11 | T-03 修复核验：报告/HTTP 非 ZIP 错误码 | HTTP 测试（仓库 + dist） | 0 | 仓库/Windows/WSL 均：`status=400 body={"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}` | 通过（原 T-03 已修复） | `rose_detect/console.py:211-231, 1317-1343` |

#### §2.C 详细原始输出

```text
existing bytes=6321878 sha256=a0bea18820b8efa16c0967ed333c198b43492acfa2e695e3b5b522b3aa59f406
fresh bytes=6321878 sha256=47728c6d2f492701ae20f1ca1f72dedb8d0b54b6482996755f241f0b10921f48 fresh_equals_existing_modulo_timestamp=True
CHECK 五类中文名                        True
CHECK 2458                         True
CHECK 5                            True
CHECK 1717                         True
CHECK 246                          True
CHECK 490                          True
CHECK 6868                         True
CHECK 9321                         True
CHECK 91.84%                       True
CHECK 98.16%                       True
CHECK 99.80%                       True
CHECK +7.96 pp                     True
CHECK 1.63 个百分点                    True
CHECK 425.139                      True
CHECK 47.277                       True
CHECK 8.99×                        True
CHECK 8585                         True
CHECK 703.36                       True
CHECK 23.23%                       True
CHECK 检查 490 张，差异 0                True
CHECK 489/490                      True
CHECK 5×5 混淆矩阵                    True
CHECK R02422 虫孔->健康叶            True
CHECK 单图 0 黑斑病                    True
CHECK PASS (0 diffs)               True
CHECK 叶容量 = 16                     True
CHECK 结论与建议                        True
CHECK 无外链                          True
CHECK 图片 base64 内嵌                True
CHECK 旧缺陷 叶容量为空                    False
http://=0 https://=0 data:image/=5
caption_plain=True caption_baseline=False
CLEANED True
```

T-04 真实 HTTP 复现（非基线图片 `R00006.jpg`）：

```text
non-baseline image: C:\Users\13998\OneDrive\Desktop\123\artifacts\work_data\demo_samples\Black_Spot\R00006.jpg True 33173
[POST /api/predict_image R00006.jpg] status=200 pred=0/黑斑病 leaf_size=16 eq=PASS (0 diffs) top1=29
console_outputs/predict_one/pred_one.json leaf_size=16 pred=0/黑斑病
console figure bytes=686532 equals_baseline_figure=False
[POST /api/report/generate after R00006] status=200 bytes=3026381 GET=200 contains_leaf16=True uses_latest_figure=True uses_baseline_figure=False baseline_caption=False
  report pred text: True report mentions R00006 or image: False
```

---

### D. 两套仓库外成品系统

| 编号 | 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | --- | ---: | --- | --- | --- |
| D-01 | Windows dist manifest：18 个包文件、`console_launcher`、自检、包哈希与仓库一致 | `python -B` JSON 校验 + 逐文件 SHA-256 | 0 | `package_files_count=18`；`built_at=2026-12-29T05:55:59Z version=1.0.0`；`isolation.console_launcher=C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-console.cmd`；`self_checks.passed=True`；`dist_console_help={'returncode': 0, 'has_port_flag': True, 'has_no_browser_flag': True, 'stderr': ''}`；`engine_test_ds={'returncode': 0, 'summary': {'total': 34, 'passed': 34, 'failed': 0}, 'ok': True}`；`WIN_MANIFEST bytes=5503 sha256=5c10db02… package_files=18 bad=[] repo_diff=[]`；`WIN_CONSOLE_IN_MANIFEST [('rose_detect/console.py', 103596, 'c77cd9f9…'), ('rose_detect/console_ui.py', 44581, 'f0dae617…')]` | 通过 | `...\rose-detect-dist-win\dist_manifest.json` |
| D-02 | Windows dist `rose-console.cmd --help` | `cmd /c ".\rose-console.cmd --help"`；`& '<dist>\rose-console.cmd' --help` | 0 / 0 | `CMD_DOT_EXIT=0`；`AMP_EXIT=0 LINES=13 FIRST=usage: rose-detect console [-h] [--host HOST] [--port PORT]`。裸名 `cmd /c "rose-console.cmd --help"` 因当前宿主 `NoDefaultCurrentDirectoryInExePath=1` 返回 exit 1（见 T-06，非产品缺陷） | 通过（附宿主环境说明 T-06） | `rose-console.cmd`（dist，110 bytes） |
| D-03 | Windows dist 引擎 `test-ds` | `& '<dist>\engine\rose_engine.exe' test-ds` | 0 | `ENGINE_TESTDS_EXIT=0`；`ok True summary {'total': 34, 'passed': 34, 'failed': 0}` | 通过 | `engine\rose_engine.exe` |
| D-04 | Windows dist 真实启动 + `/api/status` + `predict_sample 6` + 非 ZIP 上传 + `/api/report/generate` + 停止 | `subprocess.Popen(["cmd.exe","/c",".\\rose-console.cmd","--port","50928","--no-browser","--dataset-root","C:\\Users\\13998\\OneDrive\\Desktop\\选题3-数据集"])`，`urllib` 请求后 `taskkill /PID <pid> /T /F` | 0 | `GET /api/status status=200 ok=True is_dist=True engine.ok=True engine.path=...\rose-detect-dist-win\engine\rose_engine.exe model.ready=True dataset.valid=True total=2458 artifacts=...\rose-detect-dist-win\run\artifacts`；`engine_inside_dist=True artifacts_inside_dist_run_artifacts=True`；`POST /api/predict_sample 6 status=200 pred=0/黑斑病 leaf_size=16 eq=PASS (0 diffs) top1=22`；`POST /api/dataset/upload non-zip status=400 body={"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}`；`POST /api/report/generate status=200 name=rose_leaf_detection_report_20261229_152020.html bytes=6322632 sha256=9544af60a940b8c3c951dfbe8113eca14a3ff711624b503762d51341fef67daf GET=200 leaf16=True baseline_caption=False http=0 https=0 dataimg=5`；`POST /api/job/cancel status=200 ok=True`；`PORT_CLOSED=True (connect_ex=10035)`；`RESTORED_REPORTS_IDENTICAL=True` | 通过（测试后进程已停止、端口关闭、报告目录已恢复） | dist `run/artifacts/console_reports/`；本报告 §2.D 详细输出 |
| D-05 | WSL Linux dist manifest：18 个包文件、`console_launcher`、自检、包哈希与仓库一致 | `bash` + `python3` 校验 | 0 | `package_files_count=18`；`built_at=2026-12-29T05:56:00Z`；`isolation.console_launcher=/home/chy/rose-detect-dist-linux/rose-console.sh`；`self_checks.passed=True`；`dist_console_help={'returncode': 0, 'has_port_flag': True, 'has_no_browser_flag': True, 'stderr': ''}`；`engine_test_ds={'returncode': 0, 'summary': {'total': 34, 'passed': 34, 'failed': 0}, 'ok': True}`；`LINUX_MANIFEST bytes=5283 sha256=e59be706… package_files=18 bad=[] repo_diff=[]` | 通过 | `/home/chy/rose-detect-dist-linux/dist_manifest.json` |
| D-06 | WSL dist `rose-console.sh --help` | `cd /home/chy/rose-detect-dist-linux && ./rose-console.sh --help` | 0 | `CONSOLE_HELP_EXIT=0`；usage 列出 `--host --port --artifacts --dataset-root --no-browser --engine` | 通过 | `/home/chy/rose-detect-dist-linux/rose-console.sh` |
| D-07 | WSL dist 引擎 `test-ds` | `./engine/rose_engine test-ds` | 0 | `ENGINE_TESTDS_EXIT=0`；`ok True summary {'total': 34, 'passed': 34, 'failed': 0}` | 通过 | `/home/chy/rose-detect-dist-linux/engine/rose_engine` |
| D-08 | WSL dist 真实启动 + `/api/status` + `predict_sample 6` + 非 ZIP 上传 + `/api/report/generate` + 停止 | `nohup ./rose-console.sh --port 59451 --no-browser --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集" &`，`python3 urllib` 请求后 `kill` | 0 | `GET /api/status status=200 ok=True is_dist=True engine.ok=True engine.path=/home/chy/rose-detect-dist-linux/engine/rose_engine model.ready=True dataset.valid=True total=2458 artifacts=/home/chy/rose-detect-dist-linux/run/artifacts`；`engine_inside_dist=True artifacts_inside_dist_run_artifacts=True`；`POST /api/predict_sample 6 status=200 pred=0/黑斑病 leaf_size=16 eq=PASS (0 diffs) top1=289`；`POST /api/dataset/upload non-zip status=400 body={"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}`；`POST /api/report/generate status=200 name=rose_leaf_detection_report_20261229_152117.html bytes=6116621 sha256=47c9671538c90ac42d7a0087876a332fb6066b949470423904e5beabfb1158d8 GET=200 leaf16=True baseline_caption=False http=0 https=0 dataimg=5`；`POST /api/job/cancel status=200 ok=True`；`LISTEN 0 5 127.0.0.1:59451 ... users:(("python",pid=805,fd=3))`；`KILLED pid=805`；`PORT_CLOSED 59451`；`RESTORED_REPORTS_IDENTICAL=True` | 通过（测试后进程已停止、端口关闭、报告目录已恢复） | `/home/chy/rose-detect-dist-linux/run/artifacts/console_reports/` |
| D-09 | 两套 dist `app/rose_detect/*.py` 与仓库逐字节一致 | Python/Shell 逐文件比较（17 个 `.py`） | 0 | `WIN_MANIFEST ... bad=[] repo_diff=[]`；`LINUX_MANIFEST ... bad=[] repo_diff=[]`；`find app/rose_detect -name '*.py' \| wc -l` → `17` | 通过 | 两套 dist 的 `app/rose_detect/` |
| D-10 | 两套 dist 实现方留存的最新报告与 lead 声明一致 | 对 dist 报告目录计算 SHA-256 | 0 | Windows `rose_leaf_detection_report_20261229_150148.html` 6,322,632 bytes `935e82c55618e5a6473d296380027f256c30c55c4fe679bfb671c3b46c8ccee8`；WSL `rose_leaf_detection_report_20261229_150209.html` 6,116,621 bytes `7af20ecc0f6d1f59f8e42c9f2cdba277e074739f1ff5c64bb8c82e91405fee54` | 通过 | 两套 dist `run/artifacts/console_reports/` |

#### §2.D 详细原始输出

Windows dist：

```text
WIN_MANIFEST bytes=5503 sha256=5c10db0232445aa2d0e7ded1c5debee0139aa5f69f7cf9f79a8846d5ff183cbb package_files=18 bad=[] repo_diff=[] passed=True console_launcher=C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-console.cmd dist_console_help={'returncode': 0, 'has_port_flag': True, 'has_no_browser_flag': True, 'stderr': ''}
WIN_CONSOLE_IN_MANIFEST [('rose_detect/console.py', 103596, 'c77cd9f9f7308e9cd805ecf90e95c7397e2bbf0726a426704fe3b79fa21440f3'), ('rose_detect/console_ui.py', 44581, 'f0dae6175895652b0aa53260a1d47a00b2428655b20b6cab22d5240e5eb9b743')]
LAUNCH pid=39432 port=50928
[WIN GET /api/status] status=200 ok=True is_dist=True engine.ok=True engine.path=C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe model.ready=True dataset.valid=True total=2458 artifacts=C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts
  engine_inside_dist=True artifacts_inside_dist_run_artifacts=True
[WIN POST /api/predict_sample 6] status=200 pred=0/黑斑病 leaf_size=16 eq=PASS (0 diffs) top1=22
[WIN POST /api/dataset/upload non-zip] status=400 body={"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}
[WIN POST /api/report/generate] status=200 name=rose_leaf_detection_report_20261229_152020.html bytes=6322632 sha256=9544af60a940b8c3c951dfbe8113eca14a3ff711624b503762d51341fef67daf GET=200 leaf16=True baseline_caption=False http=0 https=0 dataimg=5
[WIN POST /api/job/cancel] status=200 ok=True
PORT_CLOSED=True (connect_ex=10035)
RESTORED_REPORTS_IDENTICAL=True
TEMP_CLEANED=True
```

Windows dist 留存报告哈希（实测前，且实测后已恢复为完全一致）：

```text
latest_report.json (747, '949cd813d43ec61a72a7af5af925389064cad23883e0451e7a3414ac4bf32b79')
rose_leaf_detection_report_20261229_131214.html (6322686, 'efbcfdc1e0c036a7dd4b7c12c7ff793dcf807806a7d6426f5ffdff6c65a5ee14')
rose_leaf_detection_report_20261229_132530.html (6322686, '9541a63c31b27ce0e478a5f4b0b3f6cd9e81568652c16a46ceab126e3b5cc9e8')
rose_leaf_detection_report_20261229_140141.html (6322686, 'ee0524d99f4fe3056833dfc8601c9f503193eff535cd5a40bcff76684017e99e')
rose_leaf_detection_report_20261229_150148.html (6322632, '935e82c55618e5a6473d296380027f256c30c55c4fe679bfb671c3b46c8ccee8')
rose_leaf_detection_report_latest.html (6322632, '935e82c55618e5a6473d296380027f256c30c55c4fe679bfb671c3b46c8ccee8')
```

WSL Linux dist：

```text
LINUX_MANIFEST bytes=5283 sha256=e59be706ff59b4e91974d9dc32fbea6fffc36eeff7df15203ecc6ace90a995d4 package_files=18 bad=[] repo_diff=[] passed=True console_launcher=/home/chy/rose-detect-dist-linux/rose-console.sh dist_console_help={'returncode': 0, 'has_port_flag': True, 'has_no_browser_flag': True, 'stderr': ''}
LINUX_CONSOLE_IN_MANIFEST [('rose_detect/console.py', 103596, 'c77cd9f9f7308e9cd805ecf90e95c7397e2bbf0726a426704fe3b79fa21440f3'), ('rose_detect/console_ui.py', 44581, 'f0dae6175895652b0aa53260a1d47a00b2428655b20b6cab22d5240e5eb9b743')]
CONSOLE_HELP_EXIT=0
ENGINE_TESTDS_EXIT=0
ok True summary {'total': 34, 'passed': 34, 'failed': 0}
LAUNCH pid=805 port=59451
[LINUX GET /api/status] status=200 ok=True is_dist=True engine.ok=True engine.path=/home/chy/rose-detect-dist-linux/engine/rose_engine model.ready=True dataset.valid=True total=2458 artifacts=/home/chy/rose-detect-dist-linux/run/artifacts
  engine_inside_dist=True artifacts_inside_dist_run_artifacts=True
[LINUX POST /api/predict_sample 6] status=200 pred=0/黑斑病 leaf_size=16 eq=PASS (0 diffs) top1=289
[LINUX POST /api/dataset/upload non-zip] status=400 body={"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}
[LINUX POST /api/report/generate] status=200 name=rose_leaf_detection_report_20261229_152117.html bytes=6116621 sha256=47c9671538c90ac42d7a0087876a332fb6066b949470423904e5beabfb1158d8 GET=200 leaf16=True baseline_caption=False http=0 https=0 dataimg=5
[LINUX POST /api/job/cancel] status=200 ok=True
PY_CHECK_EXIT=0
LISTEN 0      5           127.0.0.1:59451      0.0.0.0:*    users:(("python",pid=805,fd=3))
KILLED pid=805
PORT_CLOSED 59451
RESTORED_REPORTS_IDENTICAL=True
TEMP_CLEANED=True
```

WSL dist 留存报告哈希（实测前，且实测后已恢复为完全一致）：

```text
0efcd40a583f93863fb4535da9ab4ec8a37d7fc60b0151386033428da2516945  .../console_reports/latest_report.json
3aab1052512eea7480fb50691db937ef9fd0a200320587c0d8d449978eabcf3c  .../rose_leaf_detection_report_20261229_131258.html
62d309bf9bd3e0e26024e584ce523b5d3cca22083b0df3f5b8829bc9e84e39b4  .../rose_leaf_detection_report_20261229_132550.html
65620a7d18186f45774e3a6b3799f0d2802f1be890bc8b61b25890f5e08200be  .../rose_leaf_detection_report_20261229_140206.html
7af20ecc0f6d1f59f8e42c9f2cdba277e074739f1ff5c64bb8c82e91405fee54  .../rose_leaf_detection_report_20261229_150209.html
7af20ecc0f6d1f59f8e42c9f2cdba277e074739f1ff5c64bb8c82e91405fee54  .../rose_leaf_detection_report_latest.html
```

> 说明：Windows dist 在 `cmd /c ".\rose-console.cmd --help"` 下 exit 0；当前宿主 `NoDefaultCurrentDirectoryInExePath=1` 使裸名 `rose-console.cmd` 不可解析（T-06）。

---

### E. 文档一致性与不破坏既有证据

| 编号 | 检查项 | 真实命令 | exit code | 真实输出摘要 | 结论 | 证据路径 |
| --- | --- | --- | ---: | --- | --- | --- |
| E-01 | 5 份文档中所有本地 Markdown 链接存在 | `python -B` 正则提取 `[text](target)`，忽略 http(s)/mailto/# 与代码块，`Path.resolve()` 检查 | 0 | `docs total_links=244 local=232 missing=0 []` | 通过 | `README.md`、`docs/DUAL_PLATFORM_USER_MANUAL.md`、`docs/DIST_DELIVERY.md`、`docs/OPTIMIZATION_REPORT.md`、`docs/DELIVERY_RECORD.md` |
| E-02 | 文档测试总数与操控台项数（86 / 12） | 字符串检查 5 份文档 | 0 | `86 项` → `['README.md', 'docs/DUAL_PLATFORM_USER_MANUAL.md', 'docs/OPTIMIZATION_REPORT.md', 'docs/DELIVERY_RECORD.md']`；`12 项` → `['docs/DUAL_PLATFORM_USER_MANUAL.md', 'docs/OPTIMIZATION_REPORT.md', 'docs/DELIVERY_RECORD.md']`；陈旧值 `85 项`、`tests/test_console.py 11 项` 均为 `hits=[]` | 通过（最初任务说明为 85/11，冻结版为 86/12） | 上述 5 份文档 |
| E-03 | dist package_files=18、manifest bytes 5503/5283 | 文档检查 + 实际 manifest 文件 | 0 | `docs/DIST_DELIVERY.md` 含 `5503`、`5283`、`18 个`；实际 Windows manifest 5,503 bytes、Linux manifest 5,283 bytes；两套 `package_files_count=18` | 通过 | `docs/DIST_DELIVERY.md:98,108`；两份 `dist_manifest.json` |
| E-04 | 仓库示例报告 6,321,878 bytes / SHA `a0bea188…` | 计算磁盘哈希 + 文档检查 | 0 | 磁盘 `6321878` / `a0bea18820b8efa16c0967ed333c198b43492acfa2e695e3b5b522b3aa59f406`；与 `latest_report.json` 一致；`docs/OPTIMIZATION_REPORT.md:560` 写明 `6,321,878 bytes、SHA-256 a0bea188…` | 通过 | `artifacts/console_reports/`、`docs/OPTIMIZATION_REPORT.md:560` |
| E-05 | 文档中的 dashboard 值 | 检查 `docs/DUAL_PLATFORM_USER_MANUAL.md:278` 与磁盘 | 0 | 磁盘：`11496471` / `5cfeea256a89793dc15900719548efd351f35dbf65c9095c38e2fbfb794added`；文档：`当前最终构建（2026-12-29 15:05 左右，已包含操控台交付后的更新）：**11,496,471 bytes**，SHA-256 \`5cfeea256a89793dc15900719548efd351f35dbf65c9095c38e2fbfb794added\`，与 \`artifacts\logs\build_report.log\` 一致。`；上一轮值 `11,495,818` / `d73062f1…` 在 5 份文档中 `hits=[]` | 通过（与最初任务说明的 11,495,468 / `5a4f7d20…` 不同，因后续重建；文档已同步） | `docs/DUAL_PLATFORM_USER_MANUAL.md:278` |
| E-06 | `docs/SPEC.md` 未修改 | `Get-Item`/`Get-Content`/`Get-FileHash` | 0 | `SPEC lines=754 bytes=82077 sha256=b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37 mtime=2026-12-28 22:53:35` | 通过 | `docs/SPEC.md` |
| E-07 | 原技术仪表盘 10 sections / 33 张 base64 图 / 零外链 / 与 build_report.log 一致 | `python -B` 解析 HTML 与 log | 0 | `dashboard bytes=11496471 sha256=5cfeea256a89793dc15900719548efd351f35dbf65c9095c38e2fbfb794added`；`build_report.log bytes=11496471 sha256=5cfeea25… match_bytes=True match_sha=True`；`dashboard http://=0 https://=0 <script src=0 <link=0 data:image/=36`；`sections(10)=['overview','data-governance','encoder-features','val-selection','exp1-features','exp2-bench','predict-batch','c11-evidence','acceptance-optimization','file-index'] match_log=True`；`base64 img tags=33` | 通过 | `artifacts/report/dashboard.html`、`artifacts/logs/build_report.log` |
| E-08 | 4 份嵌入文档与磁盘逐字相等 | 提取 dashboard 中 4 个 `<pre class="code-block">` 并 `html.unescape`，与磁盘逐字比较 | 0 | `DOC docs/OPTIMIZATION_REPORT.md: embedded_chars=46499 disk_chars=46499 equal=True`；`DOC docs/CRITIC_REPORT.md: embedded_chars=8542 disk_chars=8542 equal=True`；`DOC docs/CRITIC_REPORT_OPTIMIZATION.md: embedded_chars=12899 disk_chars=12899 equal=True`；`DOC docs/DELIVERY_RECORD.md: embedded_chars=9921 disk_chars=9921 equal=True` | 通过 | `rose_detect/report.py:625-630, 3528-3546` |
| E-09 | `artifacts/evidence/source_compliance_audit.json` | `python -B` 读取并统计 | 0 | `source_compliance True 33 [] []`；`passed=True`，扫描 33 个 `.py`，`banned_import_hits=[]`，`hardcoded_path_hits=[]` | 通过 | `artifacts/evidence/source_compliance_audit.json` |
| E-10 | `artifacts/evidence/evidence_index.json` 15 个文件哈希 | `python -B` 逐文件比对 bytes/sha256 | 0 | `evidence_index files=15 mismatches=0` | 通过 | `artifacts/evidence/evidence_index.json` |
| E-11 | `artifacts/dist/dist_status.json` summary 全 true、package_files_count=18 | `python -B` 读取 | 0 | `dist_status generated_at=2026-12-29T06:56:15Z summary={'both_dist_exist': True, 'both_isolated_from_repo': True, 'both_build_selfcheck_passed': True, 'both_pipeline_passed': True, 'both_acceptance_passed': True} win_pkg=18 wsl_pkg=18 win_built_at=2026-12-29T06:55:59Z wsl_built_at=2026-12-29T06:56:00Z` | 通过 | `artifacts/dist/dist_status.json` |
| E-12 | `artifacts/acceptance/acceptance_report.json` 11/11 PASS 及时间戳 | `python -B` 读取 | 0 | `acceptance True 11 11 2026-12-29 13:33:54`；11 项全部 passed，failed_count=0 | 通过 | `artifacts/acceptance/acceptance_report.json` |
| E-13 | 测试/审查不污染既有 artifacts | 与冻结后磁盘快照逐文件比对 SHA-256 | 0 | 仅实现方在 15:05:08–15:09:48 更新了文档、dashboard、测试日志；本 Critic 的测试/HTTP 审查未在仓库产生任何新文件或改动 | 通过 | 本报告 §2.B.21 |
| E-14 | `tests/test_report.py`、`tests/test_artifacts_integrity.py` 通过 | 见 B-02 | 0 / 0 | `test_report.py`: `Ran 8 tests in 2.124s` / `OK`；`test_artifacts_integrity.py`: `Ran 7 tests in 0.318s` / `OK` | 通过 | `artifacts/logs/test_report.log`、`artifacts/logs/test_artifacts_integrity.log` |
| E-15 | 文档中的两套 dist 最新报告与磁盘一致 | 哈希比较 | 0 | `docs/DIST_DELIVERY.md:231-232` 与 `docs/DUAL_PLATFORM_USER_MANUAL.md:102,115` 写 Windows `rose_leaf_detection_report_20261229_150148.html` 6,322,632 bytes 前缀 `935e82c55618e5a6`、WSL `rose_leaf_detection_report_20261229_150209.html` 6,116,621 bytes 前缀 `7af20ecc0f6d1f59`；与磁盘实测一致 | 通过 | `docs/DIST_DELIVERY.md:231-232`、`docs/DUAL_PLATFORM_USER_MANUAL.md:102,115` |

#### §2.E 详细原始输出

```text
docs total_links=244 local=232 missing=0 []
DOCPAT 85 项                                                                   hits=[]
DOCPAT 11 项（可视化操控台）                                                           hits=[]
DOCPAT 11,496,471                                                             hits=['docs/DUAL_PLATFORM_USER_MANUAL.md']
DOCPAT 5cfeea256a89793dc15900719548efd351f35dbf65c9095c38e2fbfb794added       hits=['docs/DUAL_PLATFORM_USER_MANUAL.md']
DOCPAT 6,321,878                                                             hits=['docs/OPTIMIZATION_REPORT.md']
DOCPAT a0bea18820b8efa16c0967ed333c198b43492acfa2e695e3b5b522b3aa59f406       hits=['docs/OPTIMIZATION_REPORT.md']
DOCPAT 11,495,818                                                             hits=[]
DOCPAT d73062f1046634cbde83bd3f8aa593beb72f433402f8884ee47bd733391ccb6a       hits=[]
DOCPAT 6,321,930                                                             hits=[]
DOCPAT fb8638b4d9f61e4160b32a1b242ca6e5eacd1ed4139abed6d23dc5790ff9a0e7       hits=[]
source_compliance True 33 [] []
evidence_index files 15 mismatches 0
dist_status generated_at 2026-12-29T06:56:15Z summary {'both_dist_exist': True, 'both_isolated_from_repo': True, 'both_build_selfcheck_passed': True, 'both_pipeline_passed': True, 'both_acceptance_passed': True} win_pkg 18 wsl_pkg 18 win built_at 2026-12-29T06:55:59Z wsl built_at 2026-12-29T06:56:00Z
acceptance True 11 11 2026-12-29 13:33:54
docs total_links=244 local=232 missing=0 []
```

---

## 3. 工单列表

| 编号 | 严重级别 | 状态 | 文件/行号 | 声称值 vs 实际值 | 复现命令与真实输出 | 放行条件 |
| --- | --- | --- | --- | --- | --- | --- |
| T-01 | **阻断（已修复）** | **已关闭（修复并复验）** | `rose_detect/console.py:243`（`self._lock = threading.Lock()`）、`:346-362`（`cancel()`）、`:255-259`（`_log()`）、`:267-268`（`snapshot()`） | 声称：`/api/job/cancel` 与 UI“取消任务”按钮可用。实际（修复前版本 102,327 B，SHA `cb26666d21eb9992e0a710fcb8c32df8e4d2bedfa84b013378eeec449f757db4`，13:39:12）：`cancel()` 持有非重入 `Lock` 时调用 `snapshot()`（再次 `with self._lock`）或 `_log()`（再次 `with self._lock`），导致永久死锁；空闲和运行中均复现，且之后 `/api/job`、`/api/status` 也永久挂起。 | 修复前复现（临时脚本 `create_server` + `urllib`）：`[idle_cancel] POST /api/job/cancel -> TimeoutError: timed out`；`[idle_cancel] GET /api/job -> TimeoutError: timed out`；`[idle_cancel] GET /api/status -> TimeoutError: timed out`；`[running_cancel] POST /api/job/cancel -> TimeoutError: timed out`；`[running_cancel] GET /api/job -> TimeoutError: timed out`；`[running_cancel] GET /api/status -> TimeoutError: timed out`。修复后（`f4b9d58e…` 及当前 `c77cd9f9…`）：`[idle] POST /api/job/cancel -> status=200 ok=True state=idle elapsed=0.02s`；`[running] final job state=cancelled exit_code=None steps=[('long-step', 'cancelled')]`；`[GET /api/status after cancel] status=200`；新增回归测试 `tests/test_console.py` `test_http_job_cancel_idle_and_running_no_deadlock` 通过。 | 保留回归测试且最终测试套件通过；当前满足 → 关闭。 |
| T-02 | 低（非阻断） | **已关闭（修复并复验）** | 修复位置：`rose_detect/console.py:1160-1162`（`leaf_size = doc.get("leaf_size")` → `p.get("leaf_size", 16)`）、`:1172`、`:1807`；`rose_detect/console_ui.py:651` | 声称：报告/UI 单图预测显示叶容量。修复前实际：`artifacts/predict_one/pred_one.json` 无 `leaf_size`，报告显示 `叶容量 = ，`。修复后实际：`pred_one.json`（10,545 B，`f4a5829c…`）顶层 `leaf_size: 16`，报告显示 `叶容量 = 16`；无 `叶容量 = ，`。 | 复现（当前）：`python -B` 临时生成报告并检查 `"叶容量 = 16" in text` → `True`；`"叶容量 = ，" in text` → `False`；单元回退测试：`T02 leaf_size top: 32`、`T02 leaf_size nested: 24`、`T02 leaf_size default: 16`；`python -B tests\test_console.py` 12 项通过（含新断言）。 | 已满足 → 关闭。 |
| T-03 | 低（非阻断） | **已关闭（修复并复验）** | 修复位置：`rose_detect/console.py:211-231`（`safe_extract_zip`，`BadZipFile` 217-218）、`:1317-1343`（`import_dataset_zip_file` 失败清理 1341-1342）、`:2103-2134`（`/api/dataset/upload`） | 声称：非 ZIP 上传有中文错误提示。修复前实际：HTTP 500 `{"ok": false, "error": "BadZipFile: File is not a zip file"}`。修复后实际：仓库、Windows dist、WSL dist 均返回 400 `{"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}`；失败后无 `dataset_*`/临时 ZIP 残留；穿越 ZIP 仍 400；空上传 400。 | 复现（当前）：`safe_extract_zip(nonzip, dest)` → `ValueError: 上传的文件不是有效的 ZIP 压缩包`；HTTP `POST /api/dataset/upload?filename=notzip.zip` body `b"not a zip file"` → `status=400 body={"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}`；`uploads_after=['20261229_151740_R00006.jpg']`（无残留）。 | 已满足 → 关闭。 |
| T-04 | 低（非阻断） | **已关闭（修复并复验）** | 修复位置：`rose_detect/console.py:1838-1857`（`_render_report_html` 优先 `Path(pred_doc_path).parent / fig3_single_prediction.png` / `fig3.png`，回退基线才加“（基线测试集样本）”） | 声称：报告 §四文字与图 4 同源。修复前实际：最新预测文字取 `console_outputs/predict_one/pred_one.json`，图 4 固定为 `artifacts/predict_one/fig3_single_prediction.png`。修复后实际：对非基线 `R00006.jpg` 做 `predict_image` 后报告 `uses_latest_figure=True uses_baseline_figure=False baseline_caption=False`；同目录图缺失时 `T04 fallback to baseline caption: True unique gone: True`。 | 复现（当前）：临时服务 `POST /api/predict_image`（`R00006.jpg`）→ `POST /api/report/generate` → 报告内嵌图 base64 等于 `console_outputs/predict_one/fig3_single_prediction.png` → `uses_latest_figure=True`；对无图情况 `_render_report_html` → `图 4：单图预测说明图（基线测试集样本）` 出现。 | 已满足 → 关闭。 |
| T-05 | 信息（非缺陷） | 记录（已更新） | 交付说明 vs 磁盘 | 最初任务说明：11 项 / 85 项、dashboard 11,495,468 B / `5a4f7d20…`、示例报告 6,321,930 B / `fb8638b4…`。最终冻结版：12 项 / 86 项（新增取消死锁回归测试）；dashboard **11,496,471 B / `5cfeea256a89793dc15900719548efd351f35dbf65c9095c38e2fbfb794added`**；示例报告 **6,321,878 B / `a0bea18820b8efa16c0967ed333c198b43492acfa2e695e3b5b522b3aa59f406`**（时间戳版 `rose_leaf_detection_report_20261229_145402.html`）；旧 `rose_leaf_detection_report_20261229_133408.html`（6,321,930 B / `fb8638b4…`）作为历史运行产物保留。 | `Get-Item artifacts\report\dashboard.html` → `Length 11496471`；`Get-FileHash ... -Algorithm SHA256` → `5cfeea25…`；`Select-String -Path docs\*.md -Pattern '11,496,471'` → 仅 `DUAL_PLATFORM_USER_MANUAL.md:278`；`Select-String -Path docs\*.md -Pattern '11,495,818'` → 无命中。 | 无需处理（文档与磁盘一致）。 |
| T-06 | 环境说明（非缺陷） | 记录 | 宿主环境 `NoDefaultCurrentDirectoryInExePath=1` | 当前宿主设置 `NoDefaultCurrentDirectoryInExePath=[1]`，因此在 `cmd` 中裸名执行 `rose-console.cmd --help` 报 `'rose-console.cmd' is not recognized as an internal or external command`（exit 1）；这不是 dist 缺陷：`cmd /c ".\rose-console.cmd --help"` exit 0，`& '<dist>\rose-console.cmd' --help` exit 0，PowerShell 下 `.\rose-console.cmd` 直接执行也 exit 0。 | `cmd /c "rose-console.cmd --help"` → `'rose-console.cmd' is not recognized as an internal or external command, operable program or batch file.` / `CONSOLE_HELP_EXIT=1`；`cmd /c ".\rose-console.cmd --help"` → `CMD_DOT_EXIT=0`；`& 'C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-console.cmd' --help` → `AMP_EXIT=0`。 | 无需处理；如需裸名调用可清除该环境变量或用 `.\` 前缀。 |

> 非阻断项汇总：T-02、T-03、T-04 均已修复并经本 Critic 实测关闭；当前无开放缺陷工单。仅保留信息记录 T-05、T-06。

---

## 4. 最终裁决与放行条件

- **总体裁决：APPROVE。**
- **阻断项**：无未关闭阻断项。T-01（`/api/job/cancel` 死锁，在 `cb26666d…` 版本上实测复现）已由实现方在 `f4b9d58e…` 版本修复，并在最终 `c77cd9f9…` 版本上复验通过；新增第 12 项测试 `test_http_job_cancel_idle_and_running_no_deadlock` 通过。
- **非阻断项**：T-02、T-03、T-04 均已在最终冻结版（`c77cd9f9…`）修复并由本 Critic 复验关闭。
- **放行条件**：无（已满足）。建议后续版本保留 `tests/test_console.py` 的 12 项回归测试（含取消死锁回归、`叶容量 = 16`、非 ZIP 上传 400、非法图片 400、路径穿越防护等）以及 `rose_detect/console.py` 中 `safe_extract_zip`、`_condense_prediction`、`_render_report_html` 三处修复。
- **最终核验时间**：2026-12-29 15:35（Asia/Shanghai）；当时 `rose_detect/console.py` SHA-256 为 `c77cd9f9f7308e9cd805ecf90e95c7397e2bbf0726a426704fe3b79fa21440f3`，两套 dist 的 `app/rose_detect/console.py` 与之逐字节一致，manifest package_files_count=18、self_checks.passed=True。

---

## 5. 未能在当前环境中验证的项（受限项）及原因

| 项目 | 状态 | 原因与替代验证 |
| --- | --- | --- |
| 在真实 GUI 浏览器中逐个点击 51 个按钮与 8 个页签 | **受限** | 本会话没有浏览器自动化/GUI 点击验证工具；已替代完成：HTML 离线静态检查（0 个 `http://`/`https://`/`<script src=`/`<link`/`@import`/`url(`）、提取 `<script>` 后 `node --check` exit 0、`GET /` 实际 HTTP 返回、以及 51 个按钮背后的全部后端 API 真实 `urllib` 调用（含 `selfcheck` 任务、取消、报告生成、单图/样本预测、ZIP 导入、路径穿越防护等）。 |
| 浏览器“打印 → 另存为 PDF”的 A4 打印效果 | **受限** | 无真实浏览器渲染环境；已核对报告 HTML/CSS 中包含 `@media print` 打印样式（`rose_detect/console.py:1510`）。 |
| 通过浏览器真实选择文件并上传（`<input type="file">`） | **受限** | 无浏览器；已用等价 HTTP 请求验证 `/api/dataset/upload`（合法/非 ZIP/穿越 ZIP/空 ZIP）与 `/api/predict_image`（合法/非法图片）。 |
| JavaScript 运行时交互（`onclick` 前端状态切换、轮询 UI 渲染） | **受限** | 仅做 `node --check` 语法检查与静态阅读，未在浏览器中执行 DOM；相关 API 响应已在真实 HTTP 服务上验证。 |
| Windows 裸名 `cmd /c "rose-console.cmd --help"` | **受限（宿主环境）** | 宿主设置 `NoDefaultCurrentDirectoryInExePath=1`（见 T-06）；改用 `.\rose-console.cmd --help` 与完整路径调用均 exit 0。 |
| 真实 GPU 训练（`full_pipeline` 的 train 步骤） | **未运行** | 本轮未重跑 24 分钟 GPU 训练；原有训练产物与 `full_pipeline` 步骤定义已核对（A-07/A-08），既有测试 `test_cli_smoke.py` 9 项（含 CPU 训练/提取/评测）全部通过。 |

---

## 6. 审查结论摘要

- 总体裁决：**APPROVE**。
- 真实命令 exit code 汇总：A-01 `0`、A-02 `0`、A-04 提取 `0` + `node --check` `0`、A-05 `0`、A-06 `0`、A-07 `0`、A-08 `0`、A-09 `0`、A-10 `0/0/0`、A-11 `0`、A-12 `0`、A-13 `0`；B-01 `0`、B-02 8 个文件全部 `0`（86 tests）、B-03~B-19 全部 `0`、B-20 `0`、B-21 `0`、B-22 `0`；C-01~C-11 `0`；D-01~D-10 全部 `0`（含 `cmd /c ".\rose-console.cmd --help"` `0`、`& full path --help` `0`、Windows/Linux `engine test-ds` `0`、Windows/Linux HTTP 服务 `0`）；E-01~E-15 全部 `0`；`& .\rose-console.cmd --help`（仓库根）`0`。
- 唯一非零：`cmd /c "rose-console.cmd --help"` 裸名因宿主 `NoDefaultCurrentDirectoryInExePath=1` 返回 `1`（T-06，非产品缺陷）。
- 无仓库文件被本 Critic 修改（除本报告外）；两套 dist 的 `run/artifacts/console_reports/` 已恢复为实测前状态（逐文件 SHA-256 一致）。
