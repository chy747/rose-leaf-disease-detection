# 《数据结构》课程设计 · 独立只读 Critic（Red-Team 终审）报告（第 3 轮 · 最终）

> 第 1 轮初审：REJECT（R-01～R-08）。第 2 轮复核：R-01～R-08 全部关闭；新发现 R-09～R-11，仍 REJECT。第 3 轮（本报告）：R-09～R-11 独立复核关闭，**最终裁决 APPROVE**。所有命令均为本机真实执行，输出为原始值摘录。

## 0. 元信息

| 字段 | 内容 |
| --- | --- |
| 角色 | 独立只读 Critic（Red-Team 终审），只审查、不实现、不修改被审产物 |
| 被审仓库 | `C:\Users\13998\OneDrive\Desktop\123`（WSL：`/mnt/c/Users/13998/OneDrive/Desktop/123`） |
| Git 状态（只读） | 分支 `feat/course-requirements-optimization`，HEAD `45d53da38796ca40fd236ec4d0d4304cfdbf1778`；`git status --porcelain` 60 条（本轮交付的未提交/未跟踪文件；未提交、未推送）。`gh pr list --repo chy747/rose-leaf-disease-detection --state all --json number,title,state` → `[]`，exit 0（PR 尚未创建，将在本报告给出最终结论后由 Lead 执行） |
| 审查时间 | 第 1 轮：2026-12-30 00:53–01:25；第 2 轮：02:23–02:42；第 3 轮（最终）：02:44–02:55（Asia/Shanghai，HKT） |
| 审查快照 | 第 3 轮最终复核 2026-12-30 02:45:41 +08:00；最后一次非本 Critic 的仓库文件写入：`artifacts/course_acceptance/course_acceptance_report.json`、`artifacts/logs/course_acceptance_check.log`（02:44:31），`docs/DUAL_PLATFORM_USER_MANUAL.md`（02:44:12），`artifacts/report/dashboard.html`、`artifacts/logs/build_report.log`（02:44:03）。之后无变化（02:47:08 复核时 `find . -path ./.git -prune -o -type f -newermt "2026-12-30 02:44:35"` 为空）。 |
| 写入约束 | 仅写入 `docs/CRITIC_REPORT_COURSE.md`；未修改源码、测试、README、其它 docs、artifacts、Release、dist 或 Git 状态；未创建 PR；临时文件只写 `%TEMP%` 并已删除。验证过程说明见 §8。 |
| 审查依据 | `docs/course_requirements/01_taskbook_extracted.txt`（任务书）、`02_requirements2_extracted.txt`（要求2.doc）、`03_report_template_extracted.txt`（报告模板，394 行）、`00_previous_user_requests_digest.md` |
| **最终裁决** | **APPROVE** —— 第 1 轮 R-01～R-08 与第 2 轮 R-09～R-11 全部修复并经独立复核关闭；42/42 自动验收、`test_report.py` 8/8、`test_artifacts_integrity.py` 7/7 全部 exit 0；仪表盘哈希与日志一致；`docs/SPEC.md` 未变；无剩余阻塞项。 |

## 1. 最终裁决摘要

| 检查域 | 第 1 轮初审 | 第 2 轮复核 | 第 3 轮最终复核 |
| --- | --- | --- | --- |
| A. 硬性要求覆盖（任务书 / 模板 / 要求2.doc） | 通过（R-05） | 通过 | **通过**：仅方案三；模板 1–7 章、7.5、附录齐全；全部技术点有磁盘证据 |
| B. 数字真实性抽查 | 除 R-04 外通过 | 通过 | **通过**：13 条文档行数/字节声明 0 不一致；关键数值与 JSON/CSV 一致 |
| C. DOCX 可用性 | 部分（R-06） | 通过 | **通过**：191 段、38 表、9 图、42 标题；19 处 `〔请填写〕`；无方案一/二与模板提示 |
| D. 链接与占位符 | 通过 | 通过 | **通过**：17 个 Markdown 文件、495 个本地链接、0 失效；无 PUA 评分/等级/绩效数值 |
| E. Release 与验收 | 通过（R-08 观察） | 通过 | **通过**：Release 两平台引擎 exit 0；42/42 PASS；8/8 与 7/7 测试通过 |
| F. 仪表盘一致性 | 通过 | 通过 | **通过**：11,512,897 bytes / `0039f097…`，与 `build_report.log` 一致；10 章节、33 图、零外链；手册第 293 行同步；`SPEC.md` 未变 |
| G. 源码合规 | 通过 | 通过 | **通过**：`passed=True`、`banned_import_hits=[]`、`hardcoded_path_hits=[]`（36 个 `.py`） |
| H. 限制/未验证项诚实性 | 部分（R-07） | 通过（R-07 关闭） | **通过**：R-09～R-11 已关闭；限制项如实披露 |
| I. Git / PR 状态 | 符合现状 | 符合现状 | **符合现状**：PR 尚未创建（`[]`，exit 0）；文档已如实标注 |

## 2. 全部问题闭环总表（R-01～R-11 全部 CLOSED）

| 编号 | 首次提出 | 问题摘要 | 最终复核证据（独立运行） | 状态 |
| --- | --- | --- | --- | --- |
| R-01 | 第 1 轮 | `ENGINEER_TECHNICAL_NOTES.md` §10 称 `tests/test_report.py` 当前 1 项失败 | 第 990 行已改为“**`tests/test_report.py` 已恢复全部通过**：…随后 `tests/test_report.py` 8/8 通过、`tests/test_artifacts_integrity.py` 7/7 通过，完整 8 文件 86/86 通过（见 §7.1 与 `artifacts/logs/release_python_tests.log`，`ALL_EXIT_ZERO=True`）”；`python -B tests\test_report.py` → exit 0、`Ran 8 tests in 2.457s`、`OK` | **CLOSED** |
| R-02 | 第 1 轮 | 工程师说明两处称 `python_files_scanned` 34 个 | 第 34 行“（扫描 36 个 `.py`，含 `scripts/build_release.py`、`scripts/build_course_report_docx.py`、`scripts/course_acceptance_check.py`）”、第 855 行“（`python_files_scanned` 36 个，…）”；`audit_source_compliance` 实测 `python_files_scanned 36`（exit 0） | **CLOSED** |
| R-03 | 第 1 轮 | 文档中行数/字节数过期 | 最终大小：README 806 行 / 64,845 bytes；ENGINEER_TECHNICAL_NOTES 1,033 行 / 115,678 bytes；COURSE_DESIGN_REPORT.md 789 行 / 100,967 bytes；DOCX 6,946,179 bytes；COURSE_EVIDENCE_APPENDIX 702 行 / 69,698 bytes；DELIVERY_RECORD 190 行 / 27,523 bytes；DUAL_PLATFORM_USER_MANUAL 728 行 / 47,300 bytes；RESTRICTED_ITEMS_VERIFICATION 129 行 / 12,829 bytes。逐条比对 `OK rows: 13 mismatch rows: 0` | **CLOSED** |
| R-04 | 第 1 轮 | 报告 §6.3 类间距 `1.4462249417` 与证据 JSON `1.446224942287484` 不一致 | 报告第 649 行：“…距离 `1.48968881340398`，类间距 `1.446224942287484`”；DOCX 中 `1.446224942287484`=1、`1.4462249417`=0；`artifacts/analysis/r02422_analysis.json::class3_to_class4_gap = 1.446224942287484` | **CLOSED** |
| R-05 | 第 1 轮 | 图 S1/S2 缺“记录人”，图 A1 缺“作者/日期” | 报告第 259 行 `#### 图 S1　MetricBallTree 插入与满叶分裂　　记录人〔请填写〕`；第 273 行 `#### 图 S2　TopKMaxHeap 满堆替换下沉与等距拒绝　　记录人〔请填写〕`；第 356 行 `#### 图 A1　TopKMaxHeap 与 FW-KkNN 分支流程（步骤 01–04）　　作者〔请填写〕　　日期〔请填写〕`；DOCX 中 `记录人〔请填写〕`=3、`作者〔请填写〕`=1、`日期〔请填写〕`=1 | **CLOSED** |
| R-06 | 第 1 轮 | `build_course_report_docx.py --out` 指向仓库外时 exit 1（`ValueError`） | `python -B scripts\build_course_report_docx.py --md docs\COURSE_DESIGN_REPORT.md --out %TEMP%\critic_recheck_docx2\out.docx --log %TEMP%\critic_recheck_docx2\build.log` → exit 0；`ok=True exit_code=0 md_bytes=100967 bytes=6946179 paragraphs=191 tables=38 inline_shapes=9 placeholders=〔请填写〕`；`--help` exit 0 | **CLOSED** |
| R-07 | 第 1 轮 | 未披露 DOCX 未做页面级视觉渲染；`app.xml` 保留模板默认 `Microsoft Macintosh Word` / `<Pages>1</Pages>` | `app.xml`：`<Application>python-docx</Application>`、无 `<Pages>`/`<Words>`/`<Characters>`/`<Lines>`/`<Paragraphs>`/`<TotalTime>`；`core.xml` 写入 title/subject/creator/keywords/description/category/created；LibreOffice 26.2.7.3 headless 渲染 exit 0、38 页（PDF 2,895,900 bytes、sha256 `7d33a1463e141eb0203fbd4f809224621db639a427505c82f28eee590c963277`）；报告 §7.4（第 739 行）、附录 §8 第 8 条（第 702 行）、工程师说明 §10.6（第 993 行）均已披露 | **CLOSED** |
| R-08 | 第 1 轮 | 验收脚本在 Windows 优先用 `build/rose_engine.exe`（`fbc1d288…`）而非 Release 引擎（`699fb714…`） | `find_engine` 已把 `artifacts/release/bin/win/rose_engine.exe` 放在首位；E01–E04 实测 `engine=...\artifacts\release\bin\win\rose_engine.exe sha256=699fb714d169774947c0e787b379b0c4396a1201e9c06cbc65f6b5497fc7f41e` | **CLOSED** |
| R-09 | 第 2 轮 | `COURSE_REQUIREMENTS.md` 11 处报告行号引用失效（报告由 785 行增至 789 行） | 逐条解析全部 `第 N 行起` 与 `第 N 行` 引用，全部命中目标：第 58 行 368→`#### 表 A2`、385→`#### 图 A3`；第 59 行 692→`### 7.2`、741→`### 7.5`、745→`#### 表 P1`、755→`#### 图 P2`；第 87 行 368/385/350→`4.4`/表 A2/图 A3；第 88 行 503→`## 5`；第 89 行 584→`## 6`；第 90 行 657→`## 7`；第 83–86 行 20/64/154/286 仍正确 | **CLOSED** |
| R-10 | 第 2 轮 | `ENGINEER_TECHNICAL_NOTES.md` §10.1/§10.2 仍称完整 5× 训练、CMake、GUI 点击、WSL 验收“未重跑” | §10.1 已改为“并按用户要求在提交 PR 前补测了 Windows 原生 CMake 4.5.2（临时 wheel，configure/build/version/test-ds 全部 exit 0）、WSL CMake 4.2.3（README 原始代码块 exit 0）、全新临时 artifacts 上的完整 5× 训练 + 10 步一键全流程（`full_pipeline` success、exit 0、1651.984 s）、真实浏览器 GUI 点击 + Edge 打印 PDF（8 页、5,782,207 bytes）、GitHub 仓库页面 Edge 渲染截图，详见 [`docs/RESTRICTED_ITEMS_VERIFICATION.md`](RESTRICTED_ITEMS_VERIFICATION.md)”，并保留“仍未重跑 `scripts/build_dist.py`、`scripts/run_dist_pipeline.py`”；§10.2 已改为“**WSL 完整 Python 验收已重跑**：…11/11 PASS、exit 0；日志 `artifacts/logs/restricted_wsl_acceptance.log`”。与 `docs/RESTRICTED_ITEMS_VERIFICATION.md` §1/§2/§4/§7/§8 一致 | **CLOSED** |
| R-11 | 第 2 轮 | `COURSE_REQUIREMENTS.md:131` 快照时间 `02:20` 早于文件最后修改时间 `02:28:11` | 第 131 行已改为“当前快照（2026-12-30 02:45 Asia/Shanghai）：…`docs/ENGINEER_TECHNICAL_NOTES.md` 1,033 行 / 115,678 bytes…”；文件最后修改 02:43:56，快照时间晚于最后写入 | **CLOSED** |

## 3. 第 3 轮（最终）复核命令与原始输出

| # | 检查项 | 真实命令 | exit | 真实输出摘要 | 结论 |
| ---: | --- | --- | ---: | --- | --- |
| 1 | 课程自动验收（独立复跑，输出到临时文件，不覆盖正式报告） | `python -B scripts\course_acceptance_check.py --repo-root . --artifacts artifacts --out %TEMP%\critic_course_final3.json` | 0 | `[SUMMARY] total=42 passed=42 failed=0 overall=PASS`；`passed=42 failed=0 total=42 ts=12/30/2026 2:45:41`；`E01`–`E04` 使用 `artifacts\release\bin\win\rose_engine.exe sha256=699fb714…`；`T01` `dashboard bytes=11512897, sha256=0039f097…，与 build_report.log 完全一致`；`T02` `sections=10, base64 图=33, http://=0, https://=0, <script src=0`；`T03` `lines=754, bytes=82077, sha256=b648b0ac…`；`M04` `COURSE_DESIGN_REPORT.md=100967 bytes, COURSE_DESIGN_REPORT.docx=6946179 bytes` | 通过（42/42） |
| 2 | 报告测试 | `python -B tests\test_report.py` | 0 | `Ran 8 tests in 2.457s`、`OK`（8 项 ok） | 通过（8/8） |
| 3 | artifacts 完整性测试 | `python -B tests\test_artifacts_integrity.py` | 0 | `[test_all_artifacts_json_parse] parsed 123 JSON files under artifacts/ in 0.0411s`；`[test_artifacts_integrity] tests=7 failures=0 errors=0 skipped=0 elapsed=0.7657s`；`Ran 7 tests in 0.762s`、`OK` | 通过（7/7） |
| 4 | R-09 行号引用逐条解析 | python 解析 `docs/COURSE_REQUIREMENTS.md` 全部 `第 N 行` 引用并打印 `docs/COURSE_DESIGN_REPORT.md` 对应行 | 0 | 368→`#### 表 A2　同一输入的手算与程序跟踪`；385→`#### 图 A3　代码与运行记录`；350→`### 4.4　算法流程图与逐步核验（所选方案填写）`；503→`## 5　对照实验与复杂度分析`；584→`## 6　分类结果与系统演示`；657→`## 7　总结、分工与运行复现`；692→`### 7.2　个人分工与答辩准备`；741→`### 7.5　个人过程记录与迭代佐证`；745→`#### 表 P1　阶段成果与个人贡献`；755→`#### 图 P2　一次修改或边界验证`；20/64/154/286 仍对应第 1–4 章 | 通过 |
| 5 | 文档内所有行数/字节声明比对 | python 逐条比对 `（N 行 / M bytes）` 与 `（M bytes）` 与磁盘 | 0 | `OK rows: 13 mismatch rows: 0` | 通过 |
| 6 | 仪表盘哈希与日志 | `sha256sum artifacts/report/dashboard.html`；`cat artifacts/logs/build_report.log` | 0 | `0039f0973978338b92efa76f49a53f352091ba54b40efdf3760aa217f68f68a9  artifacts/report/dashboard.html`；日志 `{"ok": true, "out": "artifacts\\report\\dashboard.html", "bytes": 11512897, "sha256": "0039f097…", "sections": […10 项…], "images_embedded": 33}` | 通过 |
| 7 | 仪表盘内容独立解析 | python 解析 `dashboard.html` | 0 | `bytes 11512897`；`h2 10`；`img tags 33`；`base64 33`；`http 0 0`；`script src 0`；`link 0`；10 个 section id 全部存在 | 通过 |
| 8 | 手册哈希同步 | `grep -n "0039f097" docs/DUAL_PLATFORM_USER_MANUAL.md` | 0 | 第 293 行：`当前最终构建（2026-12-30 02:46 左右，已包含课程设计优化轮与受限项补测交付）：**11,512,897 bytes**，SHA-256 0039f0973978338b92efa76f49a53f352091ba54b40efdf3760aa217f68f68a9，与 artifacts\logs\build_report.log 一致。` | 通过 |
| 9 | `SPEC.md` 完整性 | `wc -l -c docs/SPEC.md`；`sha256sum docs/SPEC.md` | 0 | `754 82077 docs/SPEC.md`；`b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37` | 通过 |
| 10 | 本地 Markdown 链接 | python 链接检查（README + docs/*.md） | 0 | `files 17 links 495 broken 0` | 通过 |
| 11 | PUA 评分/等级/绩效数值扫描 | python 正则扫描 README、COURSE_REQUIREMENTS、COURSE_DESIGN_REPORT、COURSE_EVIDENCE_APPENDIX、ENGINEER_TECHNICAL_NOTES、DELIVERY_RECORD、DUAL_PLATFORM_USER_MANUAL、RESTRICTED_ITEMS_VERIFICATION、release README | 0 | 全部 `pua_nums: []`；无任何 PUA 评分/等级/绩效数值 | 通过 |
| 12 | DOCX 重新打开检查 | python-docx 读取 `docs\COURSE_DESIGN_REPORT.docx` | 0 | `paragraphs: 191 tables: 38 inline_shapes: 9 headings: 42`；`placeholders: 19 {'〔请填写〕'}`；`〔概括五分类任务`=0、`建议完成实验后填写`=0、`〔填写〕`=0、`〔插入`=0、`仅选本方案的组保留本页`=0、`□　方案一`=0、`□　方案二`=0；`scheme_three: True`；`1.446224942287484`=1、`1.4462249417`=0、`记录人〔请填写〕`=3、`作者〔请填写〕`=1、`日期〔请填写〕`=1、`LibreOffice 26.2.7.3`=1 | 通过 |
| 13 | DOCX 包内 `app.xml` | python zipfile 读取 `docProps/app.xml` | 0 | `Application: python-docx`；`app.xml has Pages: False` | 通过 |
| 14 | Windows Release 引擎 4 项 | `artifacts\release\bin\win\rose_engine.exe version` / `test-ds` / `test-ae --e-dist 2.0 --trace` / `test-ae --e-dist 1.5` | 0（4 条） | `win sha256=699fb714d169774947c0e787b379b0c4396a1201e9c06cbc65f6b5497fc7f41e`；`version_exit=0`；`win_test_ds_exit=0`，`{"total":34,"passed":34,"failed":0}`；`win_test_ae20_exit=0`，`k3=1/霜霉病 k1=3/健康叶`；`win_test_ae15_exit=0`，`k3=1/霜霉病 tie=3` | 通过 |
| 15 | Linux Release 引擎 4 项（WSL） | `./artifacts/release/bin/linux/rose_engine version` / `test-ds` / `test-ae --e-dist 2.0 --trace` / `test-ae --e-dist 1.5` | 0（4 条） | `1729cafad56d483fa753d0ad9e104c7d3296dd04aa7906b54c64441a64593ed0`；`linux_version_exit=0`；`linux_test_ds_exit=0`，`{'total': 34, 'passed': 34, 'failed': 0}`；`linux_test_ae20_exit=0`，`k3= 1 霜霉病 k1= 3 健康叶`；`linux_test_ae15_exit=0`，`k3= 1 霜霉病 tie= 3` | 通过 |
| 16 | PR 状态 | `/home/chy/.local/bin/gh pr list --repo chy747/rose-leaf-disease-detection --state all --json number,title,state` | 0 | `[]` | PR 尚未创建（如实记录；本审查未创建 PR） |

## 4. 前两轮实测记录（仍然有效，二进制/产物未变）

### 4.1 第 2 轮关键命令（R-01～R-08 复核）

| 检查项 | 真实命令 | exit | 真实输出摘要 | 结论 |
| --- | --- | ---: | --- | --- |
| 课程自动验收（第 2 轮，02:25:06） | `python -B scripts\course_acceptance_check.py --repo-root . --artifacts artifacts --out %TEMP%\critic_course_recheck.json` | 0 | 42/42 PASS；与仓库正式报告逐 check 对比 `detail diffs: 0` | 通过 |
| 源码合规 | `python -B -c "from rose_detect.evidence import audit_source_compliance; r=audit_source_compliance(r'C:\Users\13998\OneDrive\Desktop\123'); print('passed', r['passed']); print('python_files_scanned', len(r['python_files_scanned'])); print('banned', r['banned_import_hits']); print('hardcoded', r['hardcoded_path_hits'])"` | 0 | `passed True`；`python_files_scanned 36`；`banned []`；`hardcoded []` | 通过 |
| 单图在线预测 | `python -B -m rose_detect predict-one --image "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --device auto --compare-modes --out-json %TEMP%\critic_pred_k1_recheck.json` | 0 | `pred=0 黑斑病 top1=22 dist=0.010224860657728131 scores=9474.38253006709,0,0,0,0 votes=1,0,0,0,0 tie=1 compare=PASS (0 diffs)`；`query_norm=0.99999999050745` | 通过 |
| DOCX 构建到仓库外临时目录 | `python -B scripts\build_course_report_docx.py --md docs\COURSE_DESIGN_REPORT.md --out %TEMP%\critic_recheck_docx2\out.docx --log %TEMP%\critic_recheck_docx2\build.log` | 0 | `ok=True exit_code=0 md_bytes=100967 bytes=6946179 paragraphs=191 tables=38 inline_shapes=9 placeholders=〔请填写〕` | 通过 |
| Release manifest 字节数/SHA-256 | python 现算 `artifacts/release/bin/win/rose_engine.exe` 与 `artifacts/release/bin/linux/rose_engine` | 0 | win `248940/248940 match True`、`699fb714… match True`；linux `168832/168832 match True`、`1729cafa… match True` | 通过 |
| Release 引擎 11 项验收（`ROSE_ENGINE`=Windows Release） | `python -B scripts\acceptance_check.py --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros" --artifacts artifacts --out-dir %TEMP%\critic_release_acceptance` | 0 | `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}` | 通过 |
| LibreOffice 渲染 / PDF | `cat artifacts/logs/restricted_docx_render.log`；`pdfinfo artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf` | 0 | `SOFFICE_EXIT=0`；`Pages: 38`；`Producer: LibreOffice 26.2.7.3 (X86_64)`；A4；`File size: 2895900 bytes`；sha256 `7d33a146…` | 通过 |
| 受限项补测日志核对 | 读取 `artifacts/logs/restricted_*.log`、`pip_requirements_dry_run*.log`、`artifacts/restricted_checks/*.json` | 0 | Windows CMake 4.5.2 build + `test-ds 34/34`；WSL CMake `CONFIGURE_EXIT=0 BUILD_EXIT=0 VERSION_EXIT=0`；pip `Successfully installed setuptools-81.0.0`、`No broken requirements found.`；WSL 验收 `passed=True 11/11`（2026-12-30 01:40:02）；实验二重跑 `equivalence_gate.passed=true, differences=0`，Linear 473.6032000007108 ms / BallTree 52.20019999984652 ms（9.0728×）；完整流程 `state success exit 0 elapsed 1651.984`、10/10 步 exit 0、新 checkpoint `191b31ed…`、VAL 0.9959349632263184、TEST 489/490；GUI PDF 5,782,207 bytes、8 页 | 与 `docs/RESTRICTED_ITEMS_VERIFICATION.md` 一致 |

### 4.2 硬性要求覆盖与数字真实性（最终汇总）

| 检查项 | 真实命令 / 证据 | exit | 真实输出摘要 | 结论 |
| --- | --- | ---: | --- | --- |
| 仅方案三、无方案一/二勾选行或专页 | `course_acceptance_check.py`（RP01–RP03）；python-docx 文本统计 | 0 | RP01/RP02/RP03 PASS；DOCX `方案一`=0、`方案二`=0、`□`=0、`仅选本方案的组保留本页`=0、`〔概括五分类任务`=0、`建议完成实验后填写`=0 | 通过 |
| 模板 1–7 章、7.5、附录全部落点 | python-docx：191 段、38 表、9 图、42 标题；报告 789 行；`COURSE_REQUIREMENTS.md` RT-01～RT-10 | 0 | 1.1/1.2/1.3、2.1/2.2、3.1/3.2/3.3/3.4（图 S1/S2）、4.1/4.2/4.3、4.4（图 A1/表 A2/图 A3）、5.1/5.2/5.3（图 2）、6.1（图 3）/6.2/6.3、7.1–7.5（表 P1/图 P2/答辩准备）、两个教师附录均在报告中 | 通过 |
| 任务书硬性技术点 | `artifacts/work_data/accounting.json`、`split_manifest.csv`、`artifacts/exp1/exp1_summary.json`、`artifacts/exp2/verify_equiv.json`、`artifacts/exp2/bench.json`、`artifacts/validate/validate_summary.json`、`metric_encoder_metadata.json`、`pred_one.json`、`predict_batch.json` | 0 | 五类 0–4（335/316/712/668/427）；2,458/5/1,717/246/490/6,868/9,321；seed 42、7:1:2、VAL/TEST 增强 0、增强父样本全部 TRAIN_ORIG；标准化仅训练集 n_train=8585、zero_variance_dims=0；arch=convnext_tiny、embedding_dim=256、backbone_dim=768、best_epoch=8、checkpoint `0e2ec806…`、`test_rows_used_for_training=false`；≥2 种非线性结构（MetricBallTree、TopKMaxHeap、SampleHashIndex、ConfusionGraph）；A–E：K=3→C/D/B→1 霜霉病，K=1→C→3 健康叶，1.5→tie_break_level=3；实验一 450/481/489/489（/490）；实验二 490 样本 0 差异、linear 425.13920000195503 ms vs balltree 47.2774999961257 ms、平均距离 8585→703.361224489796、剪枝率 0.23226641486088273；VAL 14 组 245/246、K*=1/β*=0.0；批量 489/490=0.9979591836734694、行合计 `[67,63,142,134,84]`、唯一误分 2423（4→3） | 通过 |
| 要求2.doc 四项 | `docs/research/01…05_*.md`、`docs/OPTIMIZATION_REPORT.md`、`docs/DELIVERY_RECORD.md`、`docs/DUAL_PLATFORM_USER_MANUAL.md`、`docs/ENGINEER_TECHNICAL_NOTES.md`、`docs/COURSE_DESIGN_REPORT.md`、`artifacts/release/**`、`docs/RESTRICTED_ITEMS_VERIFICATION.md` | 0 | 联网检索与 47 项候选裁决、Supervisor–Worker–Critic 记录、指定数据集 `…\选题3-数据集\ros` 训练测试、两平台 Release 引擎实际编译（win 248,940 bytes / linux 168,832 bytes）、README/乙方说明书/工程师说明/实验报告（独立完成）均存在；PR 尚未创建 | 通过（PR 待 Lead 执行） |
| 仪表盘与 SPEC | `sha256sum artifacts/report/dashboard.html docs/SPEC.md` | 0 | 仪表盘 11,512,897 bytes / `0039f0973978338b92efa76f49a53f352091ba54b40efdf3760aa217f68f68a9`，与 `build_report.log` 一致，10 章节 / 33 图 / 0 外链；SPEC 754 行 / 82,077 bytes / `b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37` | 通过 |

## 5. 最终快照（被审查交付物）

| 文件 | bytes | 行 | SHA-256 | 最后修改 |
| --- | ---: | ---: | --- | --- |
| `docs/COURSE_DESIGN_REPORT.md` | 100,967 | 789 | `2cebc6ee33cd1a2dbebb1792fbc5f4e9bce9f3d9da235a74bd18ca6d89484644` | 2026-12-30 01:59:25 |
| `docs/COURSE_DESIGN_REPORT.docx` | 6,946,179 | — | `004c0d8866e1bb3366ac2cdc3a059ab205185ed6055d4e4cd9bfa5b58a7be393` | 2026-12-30 02:00:22 |
| `docs/COURSE_REQUIREMENTS.md` | 63,021 | 134 | `e8f6b3b547294d9cdf6dedef051289f91b9b21088e7c541f9ddc970049251083` | 2026-12-30 02:43:56 |
| `docs/COURSE_EVIDENCE_APPENDIX.md` | 69,698 | 702 | `8443f57e9c1dd04948ee8f6af790054f469aaab933d35944bce813faf75d9ace` | 2026-12-30 01:59:25 |
| `docs/ENGINEER_TECHNICAL_NOTES.md` | 115,678 | 1,033 | `af3a1b5b01abb1ac905526baa308d98cece7bc42200951ae6b99b0fd656e5ffa` | 2026-12-30 02:43:29 |
| `docs/DELIVERY_RECORD.md` | 27,523 | 190 | `999c15cf128531380c37f4c2d36aa363314a1583760cda52491f67403286c69a` | 2026-12-30 02:43:56 |
| `docs/DUAL_PLATFORM_USER_MANUAL.md` | 47,300 | 728 | `eca864231c7a07025ec06a4a68b0a42d061c851f34502de6e2545f115a3da044` | 2026-12-30 02:44:12 |
| `docs/RESTRICTED_ITEMS_VERIFICATION.md` | 12,829 | 129 | `1f88d1d91cae5d6748bcdcf30a44d24ebd548582ae1838b01a18c35efb1877b2` | 2026-12-30 02:27:53 |
| `README.md` | 64,845 | 806 | `7fed97f2e766d61978942ed5d431681c0123d2a795cceeef98f0865c1b5e5997` | 2026-12-30 02:18:35 |
| `artifacts/report/dashboard.html` | 11,512,897 | — | `0039f0973978338b92efa76f49a53f352091ba54b40efdf3760aa217f68f68a9` | 2026-12-30 02:44:03 |
| `docs/SPEC.md` | 82,077 | 754 | `b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37` | 2026-12-28 22:53:35 |
| `scripts/course_acceptance_check.py` | 80,013 | — | `f1b8b0b37a9f7d5006746f140ae78778b1b1cd9fc72fb76935ee2e320ef40d04` | 2026-12-30 01:31:51 |
| `scripts/build_course_report_docx.py` | 22,763 | — | `5783287cde9315e8498042f9dd6a56d130d2077d8ce7e806ef6866379878c39d` | 2026-12-30 01:32:35 |
| `scripts/build_release.py` | 27,753 | — | `c9c9fde215d13dd07f5d9d5afd873d11b3baa63f2c491b61bda82e2ce2e03582` | 2026-12-30 00:31:08 |
| `artifacts/course_acceptance/course_acceptance_report.json` | 20,105 | — | `b407de555572435f845838c3bc28f4849c084c4cc056dd0e9c0415415ae0a130` | 2026-12-30 02:44:31 |
| `artifacts/release/RELEASE_MANIFEST.json` | 12,643 | — | `e9650a362caec7f0bc4c73f59983b97ced8ce169d0a2b789a54784e1e847aa7c` | 2026-12-30 00:37:08 |

> 审查快照时间：2026-12-30 02:45:41 +08:00。`docs/CRITIC_REPORT_COURSE.md` 自身在写入后不再参与被测文件哈希。

## 6. 受限 / 未验证项（如实记录）

1. **Microsoft Word 页面级分页未核对**：本机未安装 Microsoft Word；已用 LibreOffice 26.2.7.3 headless 渲染 38 页 PDF（exit 0，`artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf`，sha256 `7d33a146…`）并抽查 `docs/screenshots/course_report_page_01/10/17.png`（本审查目视核对第 1 页：封面基本信息表与“☑ 方案三”）。报告 §7.4、附录 §8 第 8 条、工程师说明 §10.6 均已披露。注：`soffice` 为 Lead 通过 apt 系统级安装（`/usr/bin/soffice`，Ubuntu 26.04.1 LTS），不属于仓库文件变更。
2. **`scripts/build_dist.py` / `scripts/run_dist_pipeline.py` 未在本轮重跑**：两套仓库外 dist 的既有证据保留在 `docs/DIST_DELIVERY.md`、`artifacts/dist/dist_status.json`（Windows/WSL 均 `pipeline_passed=true`、`all_steps_exit_zero=true`、TEST 489/490）。
3. **未重新执行 GPU 训练 / 真实浏览器点击 / WSL 验收**：本轮通过读取与核对 Lead 生成的原始日志、JSON、PDF、截图验证（见 §4.1、`docs/RESTRICTED_ITEMS_VERIFICATION.md`）；未由本 Critic 重新跑 GPU 训练或浏览器（报告 §5 的受限项补测为 Lead 执行）。
4. **未重跑完整 86 项 Python 测试**：本审查两次独立运行 `tests/test_report.py`（8/8，exit 0）与 `tests/test_artifacts_integrity.py`（7/7，exit 0）；`artifacts/logs/python_tests.log` 记录 8 个文件 86/86 全部通过，`artifacts/logs/release_python_tests.log` 记录 `TOTAL_FILES=8 ... ALL_EXIT_ZERO=True`。
5. **GitHub PR 尚未创建**：`gh pr list ... --state all` → `[]`，exit 0；Lead 将在本报告给出最终结论后创建 PR 并更新记录。
6. **现场答辩 / 教师填写附录**：属课程现场环节，不适用自动验证。

## 7. 验证过程说明（透明记录）

- 第 2 轮复核时，为验证 R-06 执行过一次 `build_course_report_docx.py --out %TEMP%\…` 但未显式传 `--log`，脚本默认写入 `artifacts/logs/course_report_build.log`（02:25:51）；随即恢复为正式构建应有内容（`command` 为正式命令、`docx` 为 `docs/COURSE_DESIGN_REPORT.docx`、`sha256` 为正式 DOCX 的 `004c0d88…`、2,597 bytes 与原始一致），之后临时构建均显式把 `--log` 指向 `%TEMP%`。第 3 轮未再写入除 `docs/CRITIC_REPORT_COURSE.md` 以外的任何文件。
- 第 3 轮所有临时输出（`%TEMP%\critic_course_final3.json`、`%TEMP%\critic_recheck_docx2\`、`%TEMP%\critic_docx_final3.py` 等）均已删除。
- 本报告所有结论基于 2026-12-30 02:45:41 +08:00 的磁盘快照；审查期间 Lead 的并发修改（最后为 02:44:31 的 `artifacts/course_acceptance/course_acceptance_report.json` 与 02:44:12 的 `docs/DUAL_PLATFORM_USER_MANUAL.md`）已包含在快照内。

## 8. 最终结论

**最终裁决：APPROVE**

- 第 1 轮 R-01～R-08 与第 2 轮 R-09～R-11 **全部修复并经独立复核关闭**（§2）。
- 42/42 课程自动验收在本审查独立运行下通过（exit 0，02:45:41，与仓库正式报告一致）；`tests/test_report.py` 8/8（exit 0）；`tests/test_artifacts_integrity.py` 7/7（exit 0）；Release 两平台引擎 4 项检查全部 exit 0；`RELEASE_MANIFEST.json` 的字节数/SHA-256 与磁盘一致；`docs/SPEC.md` 仍为 754 行 / 82,077 bytes / `b648b0ac…`；`artifacts/report/dashboard.html` 为 11,512,897 bytes / `0039f097…`，与 `build_report.log` 一致，10 章节、33 张 base64 图、零外链；`docs/DUAL_PLATFORM_USER_MANUAL.md:293` 已同步；无 PUA 评分/等级/绩效数值。
- **剩余风险（不阻塞放行）**：Microsoft Word 中的页面级分页未在 Word 中核对（LibreOffice 38 页替代，已披露）；`scripts/build_dist.py` / `scripts/run_dist_pipeline.py` 未在本轮重跑（既有两套 dist 证据保留）；GitHub PR 尚未创建，待 Lead 执行。

## 第四轮复核：Windows 非管理员 tmpfile 修复（2026-12-30）

> ▎ [🔴 华为味] 以客户为中心，力出一孔：本轮为只读独立复核，一切结论以本机真实命令和原始输出为准，证据化交账。

- 复核角色：只读独立复核人（Critic）
- 复核时间：2026-12-30 09:55–10:15（Asia/Shanghai）
- 被审仓库：`C:\Users\13998\OneDrive\Desktop\123`（WSL：`/mnt/c/Users/13998/OneDrive/Desktop/123`）
- 写入边界：本轮只向本文件追加本节；未修改任何源码、二进制、Release、dist、测试、脚本或其它文档；所有探针与临时输出仅写入 `%TEMP%` / `/tmp`。
- 旧值声明：**本文件前三轮中出现的旧引擎/旧包/旧 dashboard 哈希与旧字节数（以及更早 Critic 报告中的同类值）均为修复前历史值**，不是当前交付物；当前值见 §4.4，历史值清单见 §4.9。

### 4.1 复核结论摘要与最终裁决

**最终裁决：REJECT**

不通过的原因在交付一致性与交付通道，不是引擎修复失效：

1. **R-12（严重级别：高）**：GitHub Release `v1.0.0-course` 上仍挂着修复前的旧压缩包（旧 Windows 包 3,298,311 bytes / `18c85a8e…`，旧 Linux 包 3,291,667 bytes / `5950fca5…`），但多份当前交付文档声称已更新为修复后的新包。
2. **R-13（严重级别：中）**：`artifacts/release/README.md` 与 `docs/ENGINEER_TECHNICAL_NOTES.md` 仍残留修复前的 Release 时间戳（`2026-12-30T00:37:08+08:00` / `2026-12-30 00:37:00`），当前实际为 `2026-12-30T09:32:54+08:00` / `2026-12-30 09:32:45`。
3. **R-14（严重级别：低/中）**：`docs/COURSE_REQUIREMENTS.md` 与 `docs/DIST_DELIVERY.md` 残留过期字节数（47,327 / 33,325 / 5,503 / 5,283）。

已独立复核通过的部分：

- `c/` 下无残留裸 `tmpfile()` 调用；`rose_tmpfile()` 的 Windows/POSIX 两端实现合理、无资源泄漏；`cmd_trace_one` 已将临时文件创建失败（`ROSE_ERR_IO`，exit 2）与内存不足（`ROSE_ERR_OUT_OF_MEMORY`）分开。
- 修复后的 Windows / Linux Release 引擎 `version` 均 exit 0，`test-ds` 均 exit 0、34/34。
- 任务点名的全部文件实际字节数/SHA-256 与任务给定值、`RELEASE_MANIFEST.json`、`PACKAGES.json`、`artifacts/dist/dist_status.json` 一致；本地压缩包内的引擎哈希与 `SHA256SUMS.txt` 校验通过。
- `python -B tests\test_report.py`（8/8）、`python -B tests\test_artifacts_integrity.py`（7/7）、`python -B scripts\course_acceptance_check.py ... --out %TEMP%\critic_tmpfile_course.json`（42/42）全部 exit 0。
- `docs/SPEC.md` 仍为 754 行 / 82,077 bytes / `b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37`，与期望一致。
- 根因与修复已用独立探针 + 受限令牌 + 旧 HEAD 源码重新编译独立复现与验证（§4.7）。
- 其余低风险/信息级发现：R-15、R-16、R-17（§4.8）。

### 4.2 复核项 1：静态检查（裸 tmpfile、rose_tmpfile 两端实现、trace-one 错误分离）

#### 4.2.1 无残留裸 `tmpfile()` 调用

命令：

```bash
grep -rnE '(^|[^_a-zA-Z0-9])tmpfile\s*\(' c
```

退出码：0（仅匹配到注释）

原始输出：

```text
c/include/rose_util.h:23: *                  never uses the drive root, unlike MinGW tmpfile() which
```

结论：`c/` 下没有裸 `tmpfile()` 函数调用；唯一匹配是 `c/include/rose_util.h` 中解释原因的注释。

#### 4.2.2 `rose_tmpfile` 定义与调用点

命令：

```bash
grep -rn 'rose_tmpfile' c
```

原始输出：

```text
c/cli/rose_engine_main.c:2033:    tmp = rose_tmpfile();
c/cli/rose_engine_main.c:2355:        FILE *tf = rose_tmpfile();
c/include/rose_util.h:28:FILE *rose_tmpfile(void);
c/src/rose_platform.c:46:FILE *rose_tmpfile(void) {
c/src/rose_tests.c:329:            FILE *tf = rose_tmpfile();
c/src/rose_tests.c:1121:        tf = rose_tmpfile();
c/src/rose_tests.c:1406:    FILE *tests_buf = rose_tmpfile();
c/src/rose_tests.c:1449:            tf = rose_tmpfile();
c/src/rose_tests.c:1459:            tf = rose_tmpfile();
c/src/rose_tests.c:1481:            tf = rose_tmpfile();
c/src/rose_tests.c:1489:            tf = rose_tmpfile();
```

调用点数与 `docs/ISSUE_WIN_TMPFILE_FIX.md` 一致：`c/src/rose_tests.c` 7 处（329/1121/1406/1449/1459/1481/1489），`c/cli/rose_engine_main.c` 2 处（2033/2355）。

#### 4.2.3 实现与错误处理代码检查

| 检查点 | 源码位置 | 实测/源码事实 | 结论 |
| --- | --- | --- | --- |
| Windows `rose_tmpfile` | `c/src/rose_platform.c:46-87` | `GetTempPathA` 写入 `char dir[MAX_PATH+1]`，失败/超长回退 `.\`，补尾随 `\`；最多 128 次尝试，文件名 `%srosetmp_%d_%lu_%u.tmp`（目录 + pid + `GetTickCount()` + 静态计数器）；`_open(path, _O_RDWR \| _O_CREAT \| _O_EXCL \| _O_BINARY \| _O_TEMPORARY, _S_IREAD \| _S_IWRITE)`；`_fdopen(fd, "w+b")` 失败则 `_close(fd)` 返回 NULL；`_O_TEMPORARY` 关闭即删。不触碰盘符根目录。 | 合理 |
| POSIX `rose_tmpfile` | `c/src/rose_platform.c:88-113` | `getenv("TMPDIR")` 为空则 `/tmp`；模板 `%s/rose_tmp_XXXXXX`；`mkstemp`；`fdopen(fd, "w+b")` 失败则 `close(fd)` + `unlink(tmpl)`；成功后立即 `unlink(tmpl)`，关闭 fd 时释放。 | 合理，无泄漏 |
| 受限制令牌下的探测行为 | 独立探针（§4.7） | 受限令牌下 `tmpfile()` 返回 NULL（`errno=13`），`rose_tmpfile()` 在 `%TEMP%` 成功创建并读回 `hello-rose`，关闭后无残留。 | 通过 |
| `rose_run_test_ds` 临时文件错误 | `c/src/rose_tests.c:1405-1417` | `FILE *tests_buf = rose_tmpfile(); if (tests_buf == NULL \|\| out == NULL) return ROSE_ERR_IO;`，`ROSE_ERR_IO` 数值为 2。 | 符合旧行为；`out == NULL` 分支存在轻微泄漏（R-16） |
| `cmd_trace_one` 错误分离 | `c/cli/rose_engine_main.c:2026-2040` | `nbuf == NULL` → `print_error("trace-one", ROSE_ERR_OUT_OF_MEMORY, "out of memory")`；`tmp == NULL` → 释放 `nbuf`/`q_scaled`/`qvec_owned`/`eng` 后 `print_error("trace-one", ROSE_ERR_IO, "cannot create temporary file for trace")`。 | 已分开 |
| `cmd_trace_one` 强制临时文件失败实测 | `TMPDIR=/nonexistent_rose_tmpdir ./artifacts/release/bin/linux/rose_engine trace-one ...` | exit 2；stdout `{"command":"trace-one","ok":false,"status":2,"status_name":"ROSE_ERR_IO","error":"cannot create temporary file for trace"}`；stderr `rose_engine trace-one: cannot create temporary file for trace (ROSE_ERR_IO)`；输出文件未创建（`outfile exists: no`）。 | 通过 |
| `cmd_graph_analyze` 临时文件错误 | `c/cli/rose_engine_main.c:2353-2374, 2381` | `FILE *tf = rose_tmpfile(); if (tf != NULL) { ... }`，NULL 时不报错，后续仍打印 `"ok":true` 并返回 0；实测强制失败时输出文件为 0 bytes（见 R-15）。 | 不符合错误语义（低风险） |

### 4.3 复核项 2：Windows / WSL 实际运行引擎

| # | 命令 | exit | 原始关键输出 | 结论 |
| ---: | --- | ---: | --- | --- |
| 1 | `artifacts\release\bin\win\rose_engine.exe version` | 0 | `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}` | 通过 |
| 2 | `artifacts\release\bin\win\rose_engine.exe test-ds` | 0 | `WIN_TEST_DS_OK=True SUMMARY=34/34 failed=0` | 通过 |
| 3 | `./artifacts/release/bin/linux/rose_engine version`（WSL） | 0 | `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}` | 通过 |
| 4 | `./artifacts/release/bin/linux/rose_engine test-ds`（WSL） | 0 | `LINUX_TEST_DS_OK=True SUMMARY=34/34 failed=0` | 通过 |
| 5 | `./build/rose_engine.exe version` / `test-ds`（额外核对） | 0 / 0 | version 正常；`{'total': 34, 'passed': 34, 'failed': 0}` | 通过 |

原始输出片段（Windows）：

```text
WIN_VERSION_EXIT=0
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}
WIN_TEST_DS_EXIT=0
WIN_TEST_DS_OK=True SUMMARY=34/34 failed=0
```

原始输出片段（WSL）：

```text
LINUX_VERSION_EXIT=0
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}
LINUX_TEST_DS_EXIT=0
LINUX_TEST_DS_OK=True SUMMARY=34/34 failed=0
```

### 4.4 复核项 3：字节数 / SHA-256 与各清单一致性

#### 4.4.1 实际文件哈希与字节数（本机实测）

命令：`sha256sum <files>`、`stat -c '%s %n' <files>`、`wc -l -c <docs>`。

| 文件 | 实际 bytes / 行 | 实际 SHA-256 | 期望值 / 结论 |
| --- | ---: | --- | --- |
| `artifacts/release/bin/win/rose_engine.exe` | 250,234 | `21335c37c47be86cd37f377363ba06e9a2884080370933bab3b89682c138229b` | 与任务给定值一致，通过 |
| `artifacts/release/bin/linux/rose_engine` | 169,024 | `9b97bc48bf20feadb26bd9dac96bcee1bf1882097676c20b76af86fe7a92bb21` | 与任务给定值一致，通过 |
| `artifacts/release/packages/rose-release-1.0.0-win-x64.zip` | 3,299,173 | `da5b6e29435c45b62ad6e087919c3b83a9c6e482ec1f3347c931eb65812fe380` | 与任务给定值一致，通过 |
| `artifacts/release/packages/rose-release-1.0.0-linux-x64.tar.gz` | 3,292,548 | `e7a6546c276eb6364a57ee7f2c42371be69b53062c07cf06dbed54f150752b33` | 与任务给定值一致，通过 |
| `artifacts/report/dashboard.html` | 11,519,086 | `7177bf94e7be100fd6a2936ad7a5f52e05f45ee96980bab497b05767e2f4331e` | 与任务给定值一致，通过 |
| `docs/COURSE_DESIGN_REPORT.md` | 102,702 bytes / 796 行 | `74338cf05991355d62300ebb11ae4efcfa5f315ae27d943881a5625395f32567` | 与任务给定值一致，通过 |
| `docs/COURSE_DESIGN_REPORT.docx` | 6,947,660 | `3594c3c7b11f84efc7a601fe566a0947dc6f97e1bf44fa672120f24c55fb38f5` | 与任务给定值一致；196 个顶层段落、38 个表、9 个媒体/绘图；LibreOffice PDF 39 页，通过 |
| `docs/ENGINEER_TECHNICAL_NOTES.md` | 116,122 bytes / 1,033 行 | `1d396e4effbf7975f0614662cb35075c94d84725d986ace6e89d4903008e4355` | 与任务给定值一致，通过 |
| `docs/COURSE_EVIDENCE_APPENDIX.md` | 70,364 bytes / 703 行 | `306a014581bd79f24509c968f4190bbc02ebc44a12bba194cf7f6a7dfbe26065` | 与任务给定值一致，通过 |
| `docs/DELIVERY_RECORD.md` | 33,359 bytes / 213 行 | `eb19e8605f26263326ced8f5806527ef957240e2017969ea25f5dc0a6542b8c0` | 与任务给定值一致，通过 |
| `docs/SPEC.md` | 82,077 bytes / 754 行 | `b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37` | 与期望值一致，通过 |
| `build/rose_engine.exe` | 250,234 | `aa9c8071f27b103687358fffd288a8d5af20634096db278c5e1df7df15b839c9` | 与 `ISSUE_WIN_TMPFILE_FIX.md` 值一致，通过 |
| 仓库外 Windows dist `engine\rose_engine.exe` | 250,234 | `21335c37c47be86cd37f377363ba06e9a2884080370933bab3b89682c138229b` | 与 Release 一致，通过 |
| 仓库外 WSL dist `engine/rose_engine` | 169,024 | `9b97bc48bf20feadb26bd9dac96bcee1bf1882097676c20b76af86fe7a92bb21` | 与 Release 一致，通过 |

DOCX 结构实测原始输出（只读解析 `word/document.xml`）：

```text
Counter({'p': 196, 'tbl': 38, 'sectPr': 1})
top-level w:p = 196
tables = 38
drawings = 9
media files: 9
pdf /Type /Page count approx: 39
```

#### 4.4.2 Release manifest / README / dist_status / PACKAGES 核对

| 产物 | 当前实际值 | 结论 |
| --- | --- | --- |
| `artifacts/release/RELEASE_MANIFEST.json` | `built_at=2026-12-30T09:32:54+08:00`；win `bytes=250234 sha256=21335c37…`；linux `bytes=169024 sha256=9b97bc48…`；`release_acceptance={passed:True, passed_count:11, total:11, failed_count:0, timestamp:'2026-12-30 09:32:45', report_path:'artifacts/release/acceptance/acceptance_report.json', executed_this_run:True}`；`failures=[]` | 与磁盘一致 |
| `artifacts/release/acceptance/acceptance_report.json` | `passed=True, total=11, passed_count=11, failed_count=0`；末项 `timestamp='2026-12-30 09:32:45'` | 与 manifest 一致 |
| `artifacts/release/packages/PACKAGES.json` | 生成的 `generated_at=2026-12-30T09:40:27+0800`；win zip `3299173 / da5b6e29…`；linux tar.gz `3292548 / e7a6546c…`；`contents` 24 项含 `SHA256SUMS.txt` | 与磁盘一致 |
| `artifacts/dist/dist_status.json` | `generated_at=2026-12-30T01:34:53Z`；windows engine `250234 / 21335c37…`；wsl engine `169024 / 9b97bc48…`；`summary` 五项 `both_*` 全部 `true` | 与 dist 实际文件一致 |
| `artifacts/release/README.md` 引擎表（第 133–134 行） | Windows 250,234 / `21335c37…`；Linux/WSL 169,024 / `9b97bc48…` | 一致 |
| `artifacts/release/README.md` 时间字段（第 7、126 行） | `built_at` 写 `2026-12-30T00:37:08+08:00`、验收写 `2026-12-30 00:37:00` | **不一致，R-13** |

压缩包独立解压验证（临时目录，不修改仓库）：

```text
zip engine: 21335c37c47be86cd37f377363ba06e9a2884080370933bab3b89682c138229b  /tmp/tmp.x3PYBVWg2B/win/bin/win/rose_engine.exe
tar engine: 9b97bc48bf20feadb26bd9dac96bcee1bf1882097676c20b76af86fe7a92bb21  /tmp/tmp.x3PYBVWg2B/linux/bin/linux/rose_engine
WIN_SHA_CHECK_EXIT=0
LINUX_SHA_CHECK_EXIT=0
zip manifest built_at: 2026-12-30T09:32:54+08:00 21335c37c47be86cd37f377363ba06e9a2884080370933bab3b89682c138229b 9b97bc48bf20feadb26bd9dac96bcee1bf1882097676c20b76af86fe7a92bb21
tar manifest built_at: 2026-12-30T09:32:54+08:00 21335c37c47be86cd37f377363ba06e9a2884080370933bab3b89682c138229b 9b97bc48bf20feadb26bd9dac96bcee1bf1882097676c20b76af86fe7a92bb21
zip members count: 24 files
tar entries: 24
```

### 4.5 复核项 4：测试与课程自动验收

| # | 命令 | exit | 原始关键输出 | 结论 |
| ---: | --- | ---: | --- | --- |
| 1 | `python -B tests\test_report.py` | 0 | `Ran 8 tests in 2.321s`；`OK`（8 项全部 `... ok`） | 通过 |
| 2 | `python -B tests\test_artifacts_integrity.py` | 0 | `[test_all_artifacts_json_parse] parsed 125 JSON files under artifacts/ in 0.0415s`；`[test_artifacts_integrity] tests=7 failures=0 errors=0 skipped=0 elapsed=0.7684s`；`Ran 7 tests in 0.765s`；`OK` | 通过 |
| 3 | `python -B scripts\course_acceptance_check.py --repo-root . --artifacts artifacts --out %TEMP%\critic_tmpfile_course.json` | 0 | `[SUMMARY] total=42 passed=42 failed=0 overall=PASS`；`[OUTPUT] C:\Users\13998\AppData\Local\Temp\critic_tmpfile_course.json`（20,187 bytes） | 通过 |
| 4 | 读 `artifacts/logs/release_python_tests.log` | — | `TOTAL_FILES=8 TOTAL_ELAPSED_SEC=97.62 ALL_EXIT_ZERO=True`（8 个文件的各 `EXIT_CODE=0`） | 既有日志核对通过（本轮未重跑全量 86 项） |
| 5 | 读 `artifacts/logs/course_acceptance_check.log` | — | `[SUMMARY] total=42 passed=42 failed=0 overall=PASS` | 与独立运行一致 |
| 6 | 读 `artifacts/logs/acceptance_check.log` | — | `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}` | 与 Release 验收一致 |

课程验收原始输出摘录（本轮独立运行）：

```text
[PASS] T01_dashboard_log_match — dashboard bytes=11519086, sha256=7177bf94e7be100fd6a2936ad7a5f52e05f45ee96980bab497b05767e2f4331e，与 build_report.log 完全一致
[PASS] T03_spec_integrity — lines=754, bytes=82077, sha256=b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37
[PASS] M04_course_report_files — COURSE_DESIGN_REPORT.md=102702 bytes, COURSE_DESIGN_REPORT.docx=6947660 bytes
[PASS] R01_release_binaries — Windows PE32+ 魔数 MZ 正确；Linux ELF 魔数 7f454c46 正确；win=250234 bytes, linux=169024 bytes
[PASS] R02_release_manifest — schema=rose_detect.release_manifest.v1, built_at=2026-12-30T09:32:54+08:00, engines=['win', 'linux']
[SUMMARY] total=42 passed=42 failed=0 overall=PASS
[OUTPUT] C:\Users\13998\AppData\Local\Temp\critic_tmpfile_course.json
```

### 4.6 复核项 5：`docs/ISSUE_WIN_TMPFILE_FIX.md` 结论与 `docs/SPEC.md`

#### 4.6.1 `docs/SPEC.md`

```text
$ wc -l -c docs/SPEC.md
  754 82077 docs/SPEC.md
$ sha256sum docs/SPEC.md
b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37  docs/SPEC.md
```

结论：与任务要求的期望值完全一致，未被修改。

#### 4.6.2 ISSUE 文档逐项核对

| ISSUE 文档结论 | 独立核对证据 | 结论 |
| --- | --- | --- |
| 根因是 MinGW `tmpfile()` 在盘符根目录创建文件，非管理员进程无权限 | 独立探针（MinGW gcc 8.1.0）实测提权下 `TMPFILE_PATH=\\?\C:\t15ek`；受限令牌下 `TMPFILE_NULL errno=13`；`git archive HEAD c` 编译的旧预修复引擎在受限令牌下 `OLD_TEST_DS_EXIT=2`、`OLD_TRACE_ONE_EXIT=8` 且 `{"command":"trace-one","ok":false,"status":8,"status_name":"ROSE_ERR_OUT_OF_MEMORY","error":"out of memory"}`（§4.7）。 | 被证据支持 |
| `rose_tmpfile()` 在 Windows `%TEMP%` 创建、关闭即删；POSIX `mkstemp`+立即 `unlink` | 源码 `c/src/rose_platform.c:46-113`；独立探针在提权与受限令牌下均创建于 `%TEMP%\rosetmp_*.tmp`，读回 `hello-rose`，关闭后无 `rosetmp_*` / `rose_tmp_*` 残留。 | 被证据支持 |
| `cmd_trace_one` 已将临时文件失败改报 `ROSE_ERR_IO`，与 OOM 分开 | 源码 `c/cli/rose_engine_main.c:2026-2040`；强制 `TMPDIR` 失败实测 exit 2、`status_name=ROSE_ERR_IO`、`error="cannot create temporary file for trace"`（§4.2.3）。 | 被证据支持 |
| Windows 重建后 `build/rose_engine.exe` 250,234 bytes / `aa9c8071…` | `stat` + `sha256sum` 实测一致。 | 被证据支持 |
| Release 证据 `built_at=2026-12-30T09:32:54+08:00`、Windows / Linux 引擎哈希、11/11 验收 timestamp `09:32:45`、单图预测 `0 黑斑病` / Top-1 22 / `0.010224860657728131` | 实测 manifest、acceptance_report、pred_one.json 均一致；`pred_one.json` 的 `prediction.neighbors[0]={rank:1,sample_id:22,row_idx:21,label:0,label_zh:'黑斑病',dist:0.010224860657728131}`，`compare_modes.equivalence='PASS (0 diffs)'`。 | 被证据支持 |
| `trace_one.json` 192 步、`dist_status.json` 五项 `both_*` 全 true | `trace_one.json` 的 `steps` 长度 192；`dist_status.json` summary 五项均 `true`。 | 被证据支持 |
| 已重新生成并上传 GitHub Release 资产（第 35 行及 README/DELIVERY_RECORD 同类表述） | 2026-12-30 通过 GitHub API 实时核对，Release `v1.0.0-course` 的资产仍是修复前旧包（`18c85a8e…` / `5950fca5…`）；本轮时间范围（09:55–10:15）之后没有上传记录。 | **不被证据支持，R-12** |
| “`scripts\build.ps1` exit 0 …（`artifacts/logs/tmpfile_fix_rebuild_repo.log`）”（第 47 行） | 该日志内容是直接 `gcc` 命令 + `BUILD_EXIT=0`，没有 `build.ps1` 调用记录；Release 引擎的 `build_win.log` 才记录 `pwsh … scripts/build.ps1`。 | 日志引用不精确（R-17，低） |

### 4.7 独立的根因/修复复现实验

为避免只依赖文档，本轮在 `%TEMP%\critic_tmpfile` 内编译了两个临时探针，并用同一 `gcc` 重新编译了 `git archive HEAD c` 的修复前源码（均写入 `%TEMP%`，未触碰仓库文件）。

编译器版本：

```text
gcc.exe (x86_64-win32-seh-rev0, Built by MinGW-W64 project) 8.1.0
```

#### 4.7.1 提权上下文（当前 DSH 进程）

```text
$ whoami /groups | Select-String 'Mandatory Label'
Mandatory Label\High Mandatory Level Label            S-1-16-12288
```

探针输出：

```text
--- elevated tmpfile_probe ---
TMPFILE_PATH=\\?\C:\t15ek
ELEV_TMPFILE_EXIT=0
--- elevated rose_tmpfile_probe ---
ROSE_TMPFILE_PATH=\\?\C:\Users\13998\AppData\Local\Temp\rosetmp_40356_6180781_1.tmp
ROSE_READBACK_LEN=10 ROSE_READBACK=hello-rose
ROSE_CLOSED
ELEV_ROSE_EXIT=0
```

#### 4.7.2 受限令牌 `runas /trustlevel:0x20000`

执行命令：

```text
runas.exe /trustlevel:0x20000 "cmd.exe /c C:\Users\13998\AppData\Local\Temp\critic_tmpfile\limited_run.cmd"
```

受限令牌 `whoami /groups` 关键原始行：

```text
Mandatory Label\High Mandatory Level Label            S-1-16-12288
BUILTIN\Administrators               Alias            S-1-5-32-544                                        Group used for deny only
```

说明：本机 `runas /trustlevel:0x20000` 令牌仍显示 `High Mandatory Level`，但 `BUILTIN\Administrators` 为 `Group used for deny only`；该受限令牌下标准 `tmpfile()` 仍因无法在 `C:\` 根目录创建文件而返回 `EACCES`（`errno=13`），与用户普通进程下无法写盘符根目录的现象一致。

探针与修复后 Release 引擎输出：

```text
=== tmpfile_probe ===
TMPFILE_NULL errno=13
TMPFILE_PROBE_EXIT=1
=== rose_tmpfile_probe ===
ROSE_TMPFILE_PATH=\\?\C:\Users\13998\AppData\Local\Temp\rosetmp_35520_6302515_1.tmp
ROSE_READBACK_LEN=10 ROSE_READBACK=hello-rose
ROSE_CLOSED
ROSE_PROBE_EXIT=0
=== engine version ===
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}
VERSION_EXIT=0
=== engine test-ds ===
TEST_DS_EXIT=0
=== engine trace-one ===
{"command":"trace-one","ok":true,"status":0,"out":"C:\\Users\\13998\\AppData\\Local\\Temp\\critic_tmpfile\\limited_trace.json","pred_label":0,"pred_en":"Black Spot","pred_zh":"黑斑病","k_used":1,"tie_break_level":1,"steps_count":192}
TRACE_ONE_EXIT=0
=== done ===
LIMITED_TEST_DS_OK=True SUMMARY=34/34 failed=0
```

结论：同一受限令牌下，标准 `tmpfile()` 失败（`errno=13`），而修复后的 `rose_tmpfile()` 与 Release 引擎均正常工作。

#### 4.7.3 用修复前 HEAD 源码复现原始故障

`git archive HEAD c` 取出的修复前源码用同一 flags 编译，产物 248,940 bytes（与旧 Release 引擎大小一致）。

提权下：

```text
OLD_ELEV_TEST_DS_EXIT=0
OLD_ELEV_TEST_DS_OK=True SUMMARY=34/34 failed=0
{"command":"trace-one","ok":true,"status":0,"out":"C:\\Users\\13998\\AppData\\Local\\Temp\\critic_tmpfile\\old_elev_trace.json","pred_label":0,"pred_en":"Black Spot","pred_zh":"黑斑病","k_used":1,"tie_break_level":1,"steps_count":192}
OLD_ELEV_TRACE_EXIT=0
```

受限令牌下：

```text
=== old engine test-ds under restricted token === 
OLD_TEST_DS_EXIT=2 
=== old engine trace-one under restricted token === 
{"command":"trace-one","ok":false,"status":8,"status_name":"ROSE_ERR_OUT_OF_MEMORY","error":"out of memory"}
rose_engine trace-one: out of memory (ROSE_ERR_OUT_OF_MEMORY)
OLD_TRACE_ONE_EXIT=8 
=== done === 
OLD_LIMITED_TEST_DS_RAW_LEN=0
```

结论：与用户报告完全一致（`test-ds` exit 2；`trace-one` status 8 / `ROSE_ERR_OUT_OF_MEMORY` / exit 8）。

#### 4.7.4 临时文件清理

```text
$ ls -la /mnt/c/Users/13998/AppData/Local/Temp/rosetmp_* 2>/dev/null
NO_WIN_ROSETMP_LEFTOVERS
$ ls -la /tmp/rose_tmp_* 2>/dev/null
NO_POSIX_ROSE_TMP_LEFTOVERS
```

结论：Windows `_O_TEMPORARY` 与 POSIX 立即 `unlink` 均无残留文件。

### 4.8 发现的问题（R-12～R-17）

| 编号 | 严重级别 | 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- | --- | --- |
| R-12 | **高** | GitHub Release `v1.0.0-course` 资产仍是修复前旧包，但文档声称已更新 | 实时 API `GET https://api.github.com/repos/chy747/rose-leaf-disease-detection/releases/502907743/assets`：linux `name=rose-release-1.0.0-linux-x64.tar.gz, size=3291667, digest=sha256:5950fca5f5c7a6b79aee007ba74180ed136302a0817d389b36027670d07d872a, updated_at=2026-12-29T19:24:45Z`；win `name=rose-release-1.0.0-win-x64.zip, size=3298311, digest=sha256:18c85a8ed3701fb3cb1d6aaef9d238fc49d3d0358b84ea346d768fcd5aaa95e7, updated_at=2026-12-29T19:24:45Z`。`artifacts/restricted_checks/github_release_view.json` 也记录同一组旧值。对照本地新包 3,299,173 / `da5b6e29…` 与 3,292,548 / `e7a6546c…`。声称已更新的文档：`artifacts/release/README.md:150`、`docs/DELIVERY_RECORD.md:172,200`、`docs/ISSUE_WIN_TMPFILE_FIX.md:35`。 | 从 GitHub Release 下载的用户会得到不含 `rose_tmpfile()` 修复的旧 Windows 引擎，仍会在非管理员环境触发本 bug；交付证据与真实 Release 不一致。 | 把新压缩包重新上传/替换 GitHub Release 两个资产（并刷新 `github_release_view.json`），然后重新核对 API 的 size/digest；或者明确把 Release 资产标为历史旧包并修正全部文档。 |
| R-13 | **中** | 当前交付文档残留修复前 Release 时间戳 | `artifacts/release/README.md:7`：`清单生成时间（built_at）：2026-12-30T00:37:08+08:00`；实际 `RELEASE_MANIFEST.json` `built_at=2026-12-30T09:32:54+08:00`。`artifacts/release/README.md:126`：`11/11 PASS（2026-12-30 00:37:00）`；实际 `release_acceptance.timestamp=2026-12-30 09:32:45`。`docs/ENGINEER_TECHNICAL_NOTES.md:29,478,725` 也写 `2026-12-30 00:37:00`。 | 读者会误认为当前引擎/验收是修复前 00:37 的构建；与当前 manifest 及 acceptance_report 矛盾。 | 将上述位置统一更新为 `2026-12-30T09:32:54+08:00` 与 `2026-12-30 09:32:45`（或明确标注为历史值）。 |
| R-14 | **低/中** | 当前交付文档中若干文件字节数过期 | `docs/COURSE_REQUIREMENTS.md:72,101`：`docs/DUAL_PLATFORM_USER_MANUAL.md` 写 `728 行 / 47,327 bytes`；实际 `728 行 / 47,344 bytes`。`docs/COURSE_REQUIREMENTS.md:103`：`docs/DELIVERY_RECORD.md` 写 `213 行，33,325 bytes`；实际 `213 行 / 33,359 bytes`。`docs/DIST_DELIVERY.md:35`：两套 `dist_manifest.json` 写 `5,503 bytes` / `5,283 bytes`；实际 Windows `5,579 bytes`、WSL `5,359 bytes`（因修复后 manifest 增加 `engine.compile` 与 `engine.updated_at`）。命令：`wc -l -c` / `stat -c '%s %n'` 实测。 | 文档数字与实际文件不一致，影响课程要求矩阵与快照可信度。 | 更新为实际值；若需保留旧值，移到历史说明中并注明。 |
| R-15 | **低** | `graph-analyze` 在 `rose_tmpfile()` 失败时静默成功 | `c/cli/rose_engine_main.c:2353-2374`：`FILE *tf = rose_tmpfile(); if (tf != NULL) { ... }`，NULL 时跳过写 JSON，但第 2381 行仍打印 `{"command":"graph-analyze","ok":true,...}` 并返回 0。实测 `TMPDIR=/nonexistent_rose_tmpdir ./artifacts/release/bin/linux/rose_engine graph-analyze --cm-csv <tmp>/cm.csv --out <tmp>/g_fail.json` → `GRAPH_FAIL_EXIT=0`，stdout `ok:true`，`fail out bytes: 0`。 | 临时目录不可写时用户得到空 `--out` 文件却被报告为成功；不影响 `trace-one` 主路径，但错误语义不一致。 | 在 `tf == NULL` 时释放资源、关闭 `fo` 并 `return print_error("graph-analyze", ROSE_ERR_IO, "cannot create temporary file for graph");`（或回退到直接写 `fo`）。 |
| R-16 | **低** | `rose_run_test_ds` 的 `out == NULL` 分支泄漏 `FILE*`；快照临时文件失败静默降级 | `c/src/rose_tests.c:1406-1417`：若 `tests_buf` 非 NULL 而 `out == NULL`，直接 `return ROSE_ERR_IO` 未 `fclose(tests_buf)`；唯一调用点是 `c/cli/rose_engine_main.c:253` 的 `rose_run_test_ds(stdout)`，CLI 不可达。`c/src/rose_tests.c:1449-1494`：S1/S2 快照的 `rose_tmpfile()` 为 NULL 时静默使用 `"{}"`，相关测试仍可能通过。 | 当前 CLI 不可触发，属边界健壮性/可诊断性问题。 | 先判断 `out == NULL` 再创建，或创建后失败时 `fclose(tests_buf)`；快照失败可记录并让对应项失败。 |
| R-17 | **低/信息** | ISSUE 文档对 `build/rose_engine.exe` 的编译证据引用不精确 | `docs/ISSUE_WIN_TMPFILE_FIX.md:47` 写“`scripts\build.ps1` exit 0 …（`artifacts/logs/tmpfile_fix_rebuild_repo.log`）”，但该日志显示直接 `gcc` 命令 + `BUILD_EXIT=0`，无 `build.ps1` 调用；Release 引擎的 `artifacts/release/logs/build_win.log` 才记录 `pwsh -NoProfile -File scripts/build.ps1 -Out artifacts/release/bin/win/rose_engine.exe`。 | 证据引用链不精确，不影响二进制本身（哈希实测一致）。 | 修正引用为实际 build.ps1 日志，或在文档中写明该文件由直接 gcc 命令重建。 |

### 4.9 旧前三轮历史值说明

**明确声明：本文件第 1～3 轮（以及更早的 `CRITIC_REPORT_*.md`）中出现的以下旧值均为修复前历史值，不是当前交付物：**

| 类别 | 旧值（修复前历史） | 当前值（本轮实测） |
| --- | --- | --- |
| Windows Release/dist 引擎 | 248,940 bytes / `699fb714d169774947c0e787b379b0c4396a1201e9c06cbc65f6b5497fc7f41e` | 250,234 bytes / `21335c37c47be86cd37f377363ba06e9a2884080370933bab3b89682c138229b` |
| Linux Release/dist 引擎 | 168,832 bytes / `1729cafad56d483fa753d0ad9e104c7d3296dd04aa7906b54c64441a64593ed0` | 169,024 bytes / `9b97bc48bf20feadb26bd9dac96bcee1bf1882097676c20b76af86fe7a92bb21` |
| Windows Release 包 | 3,298,311 bytes / `18c85a8ed3701fb3cb1d6aaef9d238fc49d3d0358b84ea346d768fcd5aaa95e7` | 3,299,173 bytes / `da5b6e29435c45b62ad6e087919c3b83a9c6e482ec1f3347c931eb65812fe380` |
| Linux Release 包 | 3,291,667 bytes / `5950fca5f5c7a6b79aee007ba74180ed136302a0817d389b36027670d07d872a` | 3,292,548 bytes / `e7a6546c276eb6364a57ee7f2c42371be69b53062c07cf06dbed54f150752b33` |
| 技术仪表盘 `dashboard.html` | 11,512,897 bytes / `0039f0973978338b92efa76f49a53f352091ba54b40efdf3760aa217f68f68a9`（更早：11,514,879 bytes / `e861908b9e0cd981c06f1f69fb2c0aebaa3d54414c036f3e418b02beb2d19f24`） | 11,519,086 bytes / `7177bf94e7be100fd6a2936ad7a5f52e05f45ee96980bab497b05767e2f4331e` |
| 仓库外 dist manifest 旧引擎哈希 | `84437b5997617723008c1066da429efde7c44750ce7a588e2e2d6dcd2a7cd662`（Windows）、`1729cafa…`（WSL） | 250,234 / `21335c37…`、169,024 / `9b97bc48…` |

补充说明：

- `docs/DIST_DELIVERY.md` 第 65、87、101、111 行保留了旧构建日志 JSON（含 `84437b59…`、`1729cafa…`），该文件第 18 行已明确注明“以下引用的历史构建日志 JSON 为 2026-12-29 原始构建输出，其中的旧哈希仅作历史记录；当前哈希以上表、`dist_manifest.json` 与 `artifacts/dist/dist_status.json` 为准”，符合“旧值只出现在历史构建日志引用且已注明”的要求。
- 本文件 §0–§8 的旧快照（如 `docs/COURSE_DESIGN_REPORT.md` 789 行 / 100,967 bytes、DOCX 6,946,179 bytes、`dashboard.html` 11,512,897 bytes）同样是第 3 轮时点的历史快照，本轮不再作为当前值。

### 4.10 本轮未重跑 / 未验证项

1. **未重跑 Windows 操控台 HTTP 自检与上传图片识别**：只读核对了既有 `artifacts/logs/tmpfile_fix_console_verify.log`（`SELFCHECK_STATE=success EXIT=0`、3/3 步成功、`PREDICT_SAMPLE_6_OK=True RESULT=0 黑斑病 TOP1=22`、`PREDICT_IMAGE_DRY_LEAF_4_OK=True RESULT=2 干叶 TOP1=727`）以及 dist 引擎哈希与 Release 一致；本轮未启动操控台服务。
2. **未重跑 GPU 训练 / 完整 9 步 dist pipeline**：不在本轮 tmpfile 修复复核范围；既有证据见 `artifacts/dist/dist_status.json` 与 `docs/DIST_DELIVERY.md`。
3. **未重新执行 `tests/test_console.py` 等全量 86 项测试**：仅重跑了任务指定的 `test_report.py`、`test_artifacts_integrity.py` 与 `course_acceptance_check.py`；全量日志 `artifacts/logs/release_python_tests.log` 为 `TOTAL_FILES=8 ... ALL_EXIT_ZERO=True`（既有记录）。
4. **GitHub Release 状态为复核时刻快照**：本轮通过 GitHub API 实时读取到的两个资产仍是旧包（R-12）；若 Lead 在上报后重新上传，请以新的 API 读取结果为准。

> ▎ [🔴 华为味] 复盘：修复本体经独立复现过关，但交付通道和当前文档未闭环——军令状里的“全部通道”没有交齐。先补齐 GitHub Release 资产与过期数值，再谈放行。

## 第五轮复核：R-12～R-17 修复复核（2026-12-30）

> ▎ [🔴 华为味] 以客户为中心，力出一孔：本轮为最新 HEAD 上的只读独立复核，所有结论以本机真实命令、退出码和原始输出为准；先交证据，再下结论。

- 复核角色：只读独立复核人（Critic）
- 复核时间：2026-12-30 10:29–10:44（Asia/Shanghai）
- 被审仓库：`C:\Users\13998\OneDrive\Desktop\123`（WSL：`/mnt/c/Users/13998/OneDrive/Desktop/123`）
- 被审版本：HEAD `f2f7526b6140be9aae8f50a9faf5b07c4e14467a`（分支 `feat/course-requirements-optimization`）；PR #2 `https://github.com/chy747/rose-leaf-disease-detection/pull/2`（API 实测 `state=open`）；`main` 实测为 `df6e64360b9ad6de17a839675434947611497074`
- 写入边界：本轮只向本文件追加本节；未修改任何源码、二进制、Release、dist、测试、脚本或其它文档；临时输出均写入 `%TEMP%` 或 `/tmp`
- 旧值声明：**本文件第 1～3 轮以及第 4 轮中的所有旧引擎/旧包/旧 dashboard 哈希与旧字节数均为当时的历史值**；第 5 轮当前值见 §5.4 与 §5.2。第 4 轮的 `250,234 / 21335c37…` 等值在本轮 R-15/R-16 重新编译后也已成为历史值

### 5.1 最终裁决

**最终裁决：REJECT**

- **R-12～R-17 全部经独立复核关闭**：GitHub Release 新资产、R-13/R-14 文档时间戳/字节数、R-15 `graph-analyze` 错误路径、R-16 `rose_run_test_ds` 路径、R-17 构建日志均已有真实证据。
- **阻断项 R-18（严重级别：低）**：当前交付文档 `docs/RESTRICTED_ITEMS_VERIFICATION.md:117` 仍写旧 PDF `2,895,900 bytes` / SHA-256 `7d33a146…`，实际 `artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf` 为 `2,911,329 bytes` / SHA-256 `d2cd0f97…`，且同一节第 116 行已写 `Pages: 39`。这是一处未标注为历史的过期当前值，需修正后再放行。
- **观察项 R-19（严重级别：信息/低）**：强制临时目录不可用时 `test-ds` 退出码 2 但 stdout/stderr 为空（`cmd_test_ds` 直接返回 `rose_run_test_ds(stdout)`，早期 `ROSE_ERR_IO` 路径没有 `print_error`）；不是虚假成功，但诊断信息弱于 `graph-analyze` / `trace-one`。

### 5.2 当前关键实测值（本轮最终状态）

| 项目 | 实测字节数 | 实测 SHA-256 | 文档/声明值 | 结论 |
| --- | ---: | --- | --- | --- |
| `build/rose_engine.exe` | 251,258 | `8eebc066491bcbb1b26ca57075e55949a05e5958c47adabf37801e3e0fdda457` | 同左 | 通过 |
| `artifacts/release/bin/win/rose_engine.exe` | 251,258 | `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d` | 同左 | 通过 |
| 仓库外 Windows dist `engine\rose_engine.exe` | 251,258 | `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d` | 同左 | 通过 |
| `artifacts/release/bin/linux/rose_engine` | 169,024 | `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1` | 同左 | 通过 |
| 仓库外 WSL dist `engine/rose_engine` | 169,024 | `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1` | 同左 | 通过 |
| `artifacts/release/packages/rose-release-1.0.0-win-x64.zip` | 3,299,752 | `db533e49a340ce55ae6f3dfe17473a23074ee3d511f1e3716d323cbb7ce434aa` | 同左 | 通过 |
| `artifacts/release/packages/rose-release-1.0.0-linux-x64.tar.gz` | 3,293,325 | `aab966f8515a65071bf9636a11c25059aaa31dd956b7bbb533b689f984489b14` | 同左 | 通过 |
| `artifacts/report/dashboard.html` | 11,520,139 | `6b61b6e7178b3d06210413860d0fbc1d08397cecd89c989873dcb71b9cf6771e` | 同左 | 通过 |
| `docs/COURSE_DESIGN_REPORT.md` | 102,702（796 行） | `74338cf05991355d62300ebb11ae4efcfa5f315ae27d943881a5625395f32567` | 796 行 / 102,702 bytes | 通过 |
| `docs/COURSE_DESIGN_REPORT.docx` | 6,947,660 | `3594c3c7b11f84efc7a601fe566a0947dc6f97e1bf44fa672120f24c55fb38f5` | 同左 | 通过（196 顶层段落、38 表、9 图） |
| `docs/ENGINEER_TECHNICAL_NOTES.md` | 116,122（1,033 行） | `b079e0f8748079f43771d7787dc238e69ecdafc709fcc4a83dc6f1cae49a3467` | 1,033 行 / 116,122 bytes | 通过 |
| `docs/COURSE_EVIDENCE_APPENDIX.md` | 70,364（703 行） | `306a014581bd79f24509c968f4190bbc02ebc44a12bba194cf7f6a7dfbe26065` | 703 行 / 70,364 bytes | 通过 |
| `docs/DELIVERY_RECORD.md` | 34,392（214 行） | `83295ba8e32e3f6f5d8c8028dbbcbb45c2288410d7156140f9aa3f97c2b5e08a` | 214 行 / 34,392 bytes | 通过 |
| `docs/COURSE_REQUIREMENTS.md` | 65,125（135 行） | `8c9d80bd7a6d816960cda6786001b0c5339dae71bdfd653652c0865c740a5c2d` | — | 通过 |
| `docs/DUAL_PLATFORM_USER_MANUAL.md` | 47,347（728 行） | `67a2346601086bed5bd8c699c917a9ca29ccaefbf1fc2511c7f8d9677ac60574` | 728 行 / 47,347 bytes | 通过 |
| `docs/DIST_DELIVERY.md` | 23,650（242 行） | `e10266e3ee7dbe5216871f2e552a17d154520bfebfe68983bf2927454b29837c` | — | 通过 |
| `docs/ISSUE_WIN_TMPFILE_FIX.md` | 8,225（68 行） | `a637e1c7993acc9a2d50ccd411021f85889d84ef3c74d9dac0eb183695213693` | 68 行 / 8,225 bytes | 通过 |
| `docs/RESTRICTED_ITEMS_VERIFICATION.md` | 13,129（130 行） | `45fe8ba6bf8c5684c2b395dbfa191ad462128ab8487bce58f817e82f88aed1b8` | 130 行 / 13,129 bytes | 通过 |
| `README.md` | 64,845（806 行） | `7fed97f2e766d61978942ed5d431681c0123d2a795cceeef98f0865c1b5e5997` | 806 行 / 64,845 bytes | 通过 |
| `docs/SPEC.md` | 82,077（754 行） | `b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37` | 同左 | 通过 |
| `artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf` | 2,911,329 | `d2cd0f97b9aba381672774419b234c692f9baead95e385c4378bb90d9dc58c67` | 文档写 2,895,900 / `7d33a146…` | **不一致，R-18** |

### 5.3 复核项 1：静态检查与强制失败实验

#### 5.3.1 无裸 `tmpfile()` 残留

命令：

```bash
grep -rnE '(^|[^_a-zA-Z0-9])tmpfile\s*\(' c
```

退出码：0（仅命中注释）

原始输出：

```text
c/include/rose_util.h:23: *                  never uses the drive root, unlike MinGW tmpfile() which
```

结论：`c/` 下无裸 `tmpfile()` 函数调用；仅 `c/include/rose_util.h:23` 的说明注释包含 `tmpfile()` 字样。

`grep -rn 'rose_tmpfile' c` 原始输出：

```text
c/cli/rose_engine_main.c:2033:    tmp = rose_tmpfile();
c/cli/rose_engine_main.c:2355:        FILE *tf = rose_tmpfile();
c/include/rose_util.h:28:FILE *rose_tmpfile(void);
c/src/rose_platform.c:46:FILE *rose_tmpfile(void) {
c/src/rose_tests.c:329:            FILE *tf = rose_tmpfile();
c/src/rose_tests.c:1121:        tf = rose_tmpfile();
c/src/rose_tests.c:1420:    tests_buf = rose_tmpfile();
c/src/rose_tests.c:1452:            tf = rose_tmpfile();
c/src/rose_tests.c:1465:            tf = rose_tmpfile();
c/src/rose_tests.c:1490:            tf = rose_tmpfile();
c/src/rose_tests.c:1501:            tf = rose_tmpfile();
```

#### 5.3.2 R-15 代码路径（`cmd_graph_analyze`）

`c/cli/rose_engine_main.c:2353-2369` 当前实现：

```c
FILE *tf = rose_tmpfile();
char *dump;
if (tf == NULL) {
    fclose(fo);
    cg_free(&g);
    return print_error("graph-analyze", ROSE_ERR_IO, "cannot create temporary file for graph");
}
(void)cg_dump_json(&g, tf, total);
dump = read_tmpfile_string(tf);
fclose(tf);
if (dump == NULL) {
    fclose(fo);
    cg_free(&g);
    return print_error("graph-analyze", ROSE_ERR_IO, "cannot read temporary graph output");
}
```

结论：`rose_tmpfile() == NULL` 与 `read_tmpfile_string() == NULL` 均关闭 `fo`、释放 `cg` 并返回 `ROSE_ERR_IO`，不再打印 `ok:true`。代码检查通过；`rose_tmpfile() == NULL` 路径已实测，`read_tmpfile_string() == NULL` 路径为代码检查（未强制 malloc 失败）。

#### 5.3.3 R-16 代码路径（`rose_run_test_ds`）

`c/src/rose_tests.c:1417-1423` 当前实现：

```c
if (out == NULL) {
    return ROSE_ERR_IO;
}
tests_buf = rose_tmpfile();
if (tests_buf == NULL) {
    return ROSE_ERR_IO;
}
```

快照失败记录：`c/src/rose_tests.c:1514-1521`：

```c
if (s1_failed) {
    t_record(&ctx, "MetricBallTree", "s1_snapshot_tmpfile", 0,
             "cannot create or read temporary file for S1 snapshot");
}
if (s2_failed) {
    t_record(&ctx, "TopKMaxHeap", "s2_snapshot_tmpfile", 0,
             "cannot create or read temporary file for S2 snapshot");
}
```

结论：`out == NULL` 在创建临时文件前检查，不再泄漏 `FILE*`；S1/S2 快照失败会记录为失败测试，使 `ok:false` 且返回非零。

#### 5.3.4 强制失败实测（Windows 与 WSL）

| 平台/命令 | exit | 原始关键输出 | 结论 |
| --- | ---: | --- | --- |
| Windows 正常 `artifacts\release\bin\win\rose_engine.exe test-ds` | 0 | `WIN_TEST_DS_OK=True TOTAL=34 PASSED=34 FAILED=0` | 通过 |
| Windows 正常 `build\rose_engine.exe test-ds` | 0 | `BUILD_TEST_DS_OK=True TOTAL=34 PASSED=34 FAILED=0` | 通过 |
| WSL 正常 `./artifacts/release/bin/linux/rose_engine test-ds` | 0 | `LINUX_TEST_DS_OK=True TOTAL=34 PASSED=34 FAILED=0` | 通过 |
| Windows 正常 `graph-analyze` | 0 | `{"command":"graph-analyze","ok":true,"status":0,...,"num_edges":1,"total_misclassified":1,"total_samples":51,"conservation_ok":true,...}`，输出 1,487 bytes | 通过 |
| WSL 正常 `graph-analyze` | 0 | 同结构 JSON，输出 1,487 bytes | 通过 |
| Windows `TEMP=TMP=C:\nonexistent_rose_tmpdir_xyz`：`graph-analyze` | 2 | stdout `{"command":"graph-analyze","ok":false,"status":2,"status_name":"ROSE_ERR_IO","error":"cannot create temporary file for graph"}`；stderr `rose_engine graph-analyze: cannot create temporary file for graph (ROSE_ERR_IO)`；输出文件 0 bytes | 通过 |
| Windows 同上：`trace-one` | 2 | stdout `{"command":"trace-one","ok":false,"status":2,"status_name":"ROSE_ERR_IO","error":"cannot create temporary file for trace"}`；stderr `rose_engine trace-one: cannot create temporary file for trace (ROSE_ERR_IO)` | 通过 |
| Windows 同上：`test-ds` | 2 | `STDOUT_BYTES=0 STDERR_BYTES=0`（无输出，退出码 2） | 非零退出；见 R-19 |
| WSL `TMPDIR=/nonexistent_rose_tmpdir`：`graph-analyze` | 2 | stdout `{"command":"graph-analyze","ok":false,"status":2,"status_name":"ROSE_ERR_IO","error":"cannot create temporary file for graph"}`；stderr `rose_engine graph-analyze: cannot create temporary file for graph (ROSE_ERR_IO)`；输出文件 0 bytes | 通过 |
| WSL 同上：`trace-one` | 2 | stdout `{"command":"trace-one","ok":false,"status":2,"status_name":"ROSE_ERR_IO","error":"cannot create temporary file for trace"}`；stderr `rose_engine trace-one: cannot create temporary file for trace (ROSE_ERR_IO)` | 通过 |
| WSL 同上：`test-ds` | 2 | `STDOUT_BYTES=0 STDERR_BYTES=0`（无输出，退出码 2） | 非零退出；见 R-19 |

`test-ds` 正常/失败的原始输出片段：

```text
WIN_TEST_DS_EXIT=0
WIN_TEST_DS_OK=True TOTAL=34 PASSED=34 FAILED=0
BUILD_TEST_DS_EXIT=0
BUILD_TEST_DS_OK=True TOTAL=34 PASSED=34 FAILED=0
LINUX_TEST_DS_EXIT=0
LINUX_TEST_DS_OK=True TOTAL=34 PASSED=34 FAILED=0
WIN_TEST_DS_FAIL_EXIT=2
STDOUT_BYTES=0 STDERR_BYTES=0
LINUX_TEST_DS_FAIL_EXIT=2
STDOUT_BYTES=0 STDERR_BYTES=0
```

临时文件残留检查：

```text
NO_WIN_ROSETMP_LEFTOVERS
NO_POSIX_ROSE_TMP_LEFTOVERS
```

#### 5.3.5 R-16 快照失败路径的独立注入实验

为直接验证 S1/S2 快照失败分支，在 `%TEMP%` 中用 `-Wl,--wrap=rose_tmpfile` 注入包装函数：前 3 次调用（`rose_run_test_ds` 的 `tests_buf`、`run_cm_tests` 的临时文件、`run_graph_tests` 的临时文件）调用真实 `__real_rose_tmpfile()`，第 4 次起返回 `NULL`（对应 S1/S2 快照）。

命令：

```bash
gcc -std=c11 -O2 -Wall -Wextra -I c/include -o "$D/wrap_test_ds" "$D/wrap_main.c" c/src/*.c -Wl,--wrap=rose_tmpfile -lm
"$D/wrap_test_ds" > "$D/out.json" 2> "$D/out.err"
```

原始输出：

```text
WRAP_BUILD_EXIT=0
WRAP_RUN_EXIT=1
STDERR:
WRAP_OK= False
WRAP_SUMMARY= {'total': 36, 'passed': 34, 'failed': 2}
WRAP_FAILED_TESTS= [('MetricBallTree', 's1_snapshot_tmpfile', 'cannot create or read temporary file for S1 snapshot'), ('TopKMaxHeap', 's2_snapshot_tmpfile', 'cannot create or read temporary file for S2 snapshot')]
S1= {} S2= {}
```

结论：快照失败被准确记录为两个失败测试，`ok:false`，退出码 1；R-16 的 S1/S2 分支实测有效。

### 5.4 复核项 2：全部哈希/字节数与文档一致性

#### 5.4.1 哈希与字节数实测命令

```bash
sha256sum build/rose_engine.exe artifacts/release/bin/win/rose_engine.exe \
  artifacts/release/bin/linux/rose_engine \
  artifacts/release/packages/rose-release-1.0.0-win-x64.zip \
  artifacts/release/packages/rose-release-1.0.0-linux-x64.tar.gz \
  artifacts/release/RELEASE_MANIFEST.json artifacts/report/dashboard.html \
  docs/COURSE_DESIGN_REPORT.md docs/COURSE_DESIGN_REPORT.docx \
  docs/ENGINEER_TECHNICAL_NOTES.md docs/COURSE_EVIDENCE_APPENDIX.md \
  docs/DELIVERY_RECORD.md docs/COURSE_REQUIREMENTS.md \
  docs/DUAL_PLATFORM_USER_MANUAL.md docs/DIST_DELIVERY.md \
  docs/ISSUE_WIN_TMPFILE_FIX.md docs/RESTRICTED_ITEMS_VERIFICATION.md docs/SPEC.md
stat -c '%s %n' <same files>
wc -l -c <docs>
```

原始输出中与任务点名文件对应的值已逐项列于 §5.2；所有 4 类引擎/包/仪表盘/文档哈希均与 Lead 给出的最终值和 `RELEASE_MANIFEST.json` 一致：

```text
8eebc066491bcbb1b26ca57075e55949a05e5958c47adabf37801e3e0fdda457  build/rose_engine.exe
4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d  artifacts/release/bin/win/rose_engine.exe
64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1  artifacts/release/bin/linux/rose_engine
db533e49a340ce55ae6f3dfe17473a23074ee3d511f1e3716d323cbb7ce434aa  artifacts/release/packages/rose-release-1.0.0-win-x64.zip
aab966f8515a65071bf9636a11c25059aaa31dd956b7bbb533b689f984489b14  artifacts/release/packages/rose-release-1.0.0-linux-x64.tar.gz
6b61b6e7178b3d06210413860d0fbc1d08397cecd89c989873dcb71b9cf6771e  artifacts/report/dashboard.html
b648b0acd5524032a4ca346748c8b64ec0d0c381f799a28c4fd20b5b7cb31d37  docs/SPEC.md
```

#### 5.4.2 Release / dist / packages 清单核对

| 产物 | 当前实际值 | 结论 |
| --- | --- | --- |
| `artifacts/release/RELEASE_MANIFEST.json` | `built_at=2026-12-30T10:17:05+08:00`；win `251258 / 4460ed49…`；linux `169024 / 64526be3…`；`release_acceptance={passed:True, passed_count:11, total:11, failed_count:0, timestamp:'2026-12-30 10:16:56', report_path:'artifacts/release/acceptance/acceptance_report.json', executed_this_run:True}`；`failures=[]` | 通过 |
| `artifacts/release/packages/PACKAGES.json` | `generated_at=2026-12-30T10:17:41+0800`；win zip `3299752 / db533e49…`；linux tar.gz `3293325 / aab966f8…`；contents 含 `SHA256SUMS.txt` | 通过 |
| `artifacts/dist/dist_status.json` | `generated_at=2026-12-30T02:17:23Z`；Windows `251258 / 4460ed49…`；WSL `169024 / 64526be3…`；`summary` 五项 `both_*` 全部 `true`；两套 dist 的 `built_at` 仍为 2026-12-29T08:56:16Z/22Z，但引擎 `updated_at=2026-12-30T09:34:12+08:00` | 通过 |
| `artifacts/release/README.md` | 第 7 行 `built_at=2026-12-30T10:17:05+08:00`；第 126 行验收 `2026-12-30 10:16:56`；第 133-134 行引擎 `251,258 / 4460ed49…`、`169,024 / 64526be3…` | 通过 |
| `docs/ENGINEER_TECHNICAL_NOTES.md` | 第 29/478/725 行验收时间 `2026-12-30 10:16:56`；引擎哈希 `4460ed49…` / `64526be3…`；第 130-133 行与 `build/rose_engine.exe` `8eebc066…` 一致 | 通过 |
| `docs/COURSE_REQUIREMENTS.md` | 第 72/101 行说明书 `728 行 / 47,347 bytes`；第 103/131 行 `DELIVERY_RECORD.md` `214 行 / 34,392 bytes`；第 131 行快照其余值均与本轮实测一致；PR #1 `MERGED`（main `df6e6436…`，API 验证）、PR #2 OPEN（API 验证） | 通过 |
| `docs/DIST_DELIVERY.md` | 第 35 行 dist manifest `5,584 bytes` / `5,364 bytes`，与实际一致（`stat` 实测 5,584 / 5,364） | 通过 |
| `docs/DUAL_PLATFORM_USER_MANUAL.md` | 第 250/267 行引擎 `251,258 / 4460ed49…`、`169,024 / 64526be3…`；第 293 行 dashboard `11,520,139 bytes` / `6b61b6e7178b3d06210413860d0fbc1d08397cecd89c989873dcb71b9cf6771e`，与 `artifacts/logs/build_report.log`（`"bytes": 11520139, "sha256": "6b61b6e7178b3d06210413860d0fbc1d08397cecd89c989873dcb71b9cf6771e"`）一致 | 通过 |

#### 5.4.3 压缩包独立解压与校验

命令：

```bash
unzip -q artifacts/release/packages/rose-release-1.0.0-win-x64.zip -d "$D/win"
tar -xzf artifacts/release/packages/rose-release-1.0.0-linux-x64.tar.gz -C "$D/linux"
(cd "$D/win" && sha256sum -c SHA256SUMS.txt)
(cd "$D/linux" && sha256sum -c SHA256SUMS.txt)
```

原始输出：

```text
UNZIP_EXIT=0
TAR_EXIT=0
4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d  /tmp/tmp.rjMKVny9QC/win/bin/win/rose_engine.exe
64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1  /tmp/tmp.rjMKVny9QC/linux/bin/linux/rose_engine
251258 /tmp/tmp.rjMKVny9QC/win/bin/win/rose_engine.exe
169024 /tmp/tmp.rjMKVny9QC/linux/bin/linux/rose_engine
WIN_SHA_CHECK_EXIT=0
LINUX_SHA_CHECK_EXIT=0
64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1  bin/linux/rose_engine
4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d  bin/win/rose_engine.exe
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}
PACKED_LINUX_VERSION_EXIT=0
PACKED_LINUX_TDS_EXIT=0
PACKED_LINUX_TDS True {'total': 34, 'passed': 34, 'failed': 0}
```

Windows 侧解压并运行：

```text
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}
PACKED_WIN_VERSION_EXIT=0
PACKED_WIN_TDS_EXIT=0
PACKED_WIN_TDS_OK=True TOTAL=34 PASSED=34 FAILED=0
NO_WIN_ROSETMP_LEFTOVERS
```

#### 5.4.4 过期当前值扫描与 R-18

用 Python 扫描 `README.md`、`docs/*.md`（排除 `CRITIC_REPORT*`）、`artifacts/release/README.md` 中所有 `` `<path>`（...bytes...）`` 声明，并与磁盘实际字节数/行数比较。唯一真实不一致：

```text
docs/RESTRICTED_ITEMS_VERIFICATION.md:117: artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf | inner=2,895,900 bytes，SHA-256 `7d33a1463e141eb0203fbd4f809224621db639a427505c82f28eee590c963277` | actual size=2911329
```

实测该 PDF：

```text
$ pdfinfo artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf
Pages:           39
File size:       2911329 bytes
$ sha256sum artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf
d2cd0f97b9aba381672774419b234c692f9baead95e385c4378bb90d9dc58c67  artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf
$ stat -c '%s %y %n' artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf
2911329 2026-12-30 09:43:18.760841800 +0800 artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf
```

结论：`docs/RESTRICTED_ITEMS_VERIFICATION.md:117` 的 `2,895,900 bytes` / `7d33a146…` 是上一版 38 页 PDF 的旧值；同一节第 116 行已正确写 `Pages: 39`，但大小/哈希未同步（R-18）。

其余此前发现过的当前值均已修正并核对一致：

- `47,344`、`33,900`、`34,166`、`5,579`、`5,359`、`250,234`、`21335c37…`、`9b97bc48…`、`da5b6e29…`、`e7a6546c…`、`7177bf94…`、`725ddac1…`、`09:32:54`、`09:32:45`、`00:37` 在非 Critic 当前文档中均为 0 命中（历史 Critic 报告与 `docs/DIST_DELIVERY.md` 已注明的历史日志除外）。

### 5.5 复核项 3：GitHub Release 实时核对

实时请求：

```text
GET https://api.github.com/repos/chy747/rose-leaf-disease-detection/releases/tags/v1.0.0-course
→ release id=503323661, tag_name=v1.0.0-course
→ target_commitish=da11a8a6c9bc6811aab39755bc9ac659f1e6ae09
→ published_at=2026-12-30T02:27:48Z

GET https://api.github.com/repos/chy747/rose-leaf-disease-detection/releases/503323661/assets
→ linux: name=rose-release-1.0.0-linux-x64.tar.gz, size=3293325, digest=sha256:aab966f8515a65071bf9636a11c25059aaa31dd956b7bbb533b689f984489b14, state=uploaded, updated_at=2026-12-30T02:27:47Z
→ win:   name=rose-release-1.0.0-win-x64.zip, size=3299752, digest=sha256:db533e49a340ce55ae6f3dfe17473a23074ee3d511f1e3716d323cbb7ce434aa, state=uploaded, updated_at=2026-12-30T02:27:43Z
```

对比结果：

| 对比项 | GitHub API 实时值 | 本地包实际值 | `github_release_view.json` | 结论 |
| --- | --- | --- | --- | --- |
| targetCommitish | `da11a8a6c9bc6811aab39755bc9ac659f1e6ae09` | 本地 HEAD 之后含该提交（`git rev-parse da11a8a` 同值） | `da11a8a6c9bc6811aab39755bc9ac659f1e6ae09` | 通过 |
| win zip | `3299752 / db533e49…` | `3299752 / db533e49…` | `3299752 / db533e49…` | 通过 |
| linux tar.gz | `3293325 / aab966f8…` | `3293325 / aab966f8…` | `3293325 / aab966f8…` | 通过 |
| 发布时间 | `2026-12-30T02:27:48Z` | — | `publishedAt=2026-12-30T02:27:48Z` | 通过 |

说明：Release 的 `targetCommitish` 指向修复提交 `da11a8a`，而不是后续仅改文档的 HEAD `f2f7526`；Release 正文已说明“本 Release 对应修复提交 `da11a8a…`”，与资产内容一致，不属于不一致。

另实测 GitHub API：

- `GET https://api.github.com/repos/chy747/rose-leaf-disease-detection/pulls/2`：`number=2, state=open, head.ref=feat/course-requirements-optimization`
- `GET https://api.github.com/repos/chy747/rose-leaf-disease-detection/git/ref/heads/main`：`{"sha":"df6e64360b9ad6de17a839675434947611497074","type":"commit"}`，与 `docs/COURSE_REQUIREMENTS.md:105,106,128,133` 的 PR #1 MERGED / PR #2 OPEN 记录一致。

### 5.6 复核项 4：测试重跑

| # | 命令 | exit | 原始关键输出 | 结论 |
| ---: | --- | ---: | --- | --- |
| 1 | `python -B tests\test_report.py` | 0 | 8 项全部 `... ok`；`Ran 8 tests in 2.293s`；`OK` | 通过（8/8） |
| 2 | `python -B tests\test_artifacts_integrity.py` | 0 | `[test_all_artifacts_json_parse] parsed 125 JSON files under artifacts/ in 0.0414s`；`[test_artifacts_integrity] tests=7 failures=0 errors=0 skipped=0 elapsed=0.3680s`；`Ran 7 tests in 0.364s`；`OK` | 通过（7/7） |
| 3 | `python -B scripts\course_acceptance_check.py --repo-root . --artifacts artifacts --out %TEMP%\critic5_final\critic_course5_final.json` | 0 | `[SUMMARY] total=42 passed=42 failed=0 overall=PASS`；`[OUTPUT] C:\Users\13998\AppData\Local\Temp\critic5_final\critic_course5_final.json`（20,187 bytes） | 通过（42/42） |
| 4 | 读 `artifacts/logs/release_python_tests.log` | — | `TOTAL_FILES=8 TOTAL_ELAPSED_SEC=93.43 ALL_EXIT_ZERO=True`（8 个文件各 `EXIT_CODE=0`） | 既有日志核对通过 |
| 5 | 读 `artifacts/logs/course_acceptance_check.log` | — | `[SUMMARY] total=42 passed=42 failed=0 overall=PASS` | 与独立运行一致 |
| 6 | 读 `artifacts/logs/acceptance_check.log` | — | `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}` | 通过 |
| 7 | 读 `artifacts/logs/course_acceptance_source_compliance.log` | — | `compliance True 36 [] []` | 通过 |

课程验收原始输出摘录（本轮独立运行）：

```text
[PASS] R02_release_manifest — schema=rose_detect.release_manifest.v1, built_at=2026-12-30T10:17:05+08:00, engines=['win', 'linux']
[PASS] RP01_report_scheme_three — 报告含方案三专页；不含方案一/方案二勾选页或专页；仅选本方案的组保留本页不超过 1 次
[PASS] RP02_report_sections — 模板要求的 15 个章节标题全部存在
[PASS] RP03_report_no_template_prompts — 未残留模板提示（“〔概括五分类任务”、“建议完成实验后填写”均不存在）
[SUMMARY] total=42 passed=42 failed=0 overall=PASS
[OUTPUT] C:\Users\13998\AppData\Local\Temp\critic5_final\critic_course5_final.json
```

### 5.7 R-12～R-19 逐项结论

| 编号 | 第 4 轮问题摘要 | 本轮独立复核证据 | 本轮结论 |
| --- | --- | --- | --- |
| R-12 | GitHub Release 资产仍为修复前旧包 | API 实时值：targetCommitish `da11a8a…`；win `3,299,752 / db533e49…`；linux `3,293,325 / aab966f8…`；与本地包及 `github_release_view.json` 全部一致（§5.5） | **CLOSED** |
| R-13 | Release 时间戳残留 00:37 | `artifacts/release/README.md:7,126` 及 `docs/ENGINEER_TECHNICAL_NOTES.md:29,478,725` 均为 `10:17:05` / `10:16:56`，与 manifest 一致（§5.4.2） | **CLOSED** |
| R-14 | 当前文档字节数过期（manual / delivery / dist manifest） | 说明书 `728 / 47,347`、DELIVERY_RECORD `214 / 34,392`、dist manifest `5,584 / 5,364` 均与实际一致（§5.4.2） | **CLOSED** |
| R-15 | `graph-analyze` 临时文件失败仍 `ok:true` | 源码 `c/cli/rose_engine_main.c:2355-2368`；Windows/Linux 强制失败均 exit 2、`ROSE_ERR_IO`、JSON `ok:false`，正常 exit 0（§5.3.2、§5.3.4） | **CLOSED** |
| R-16 | `rose_run_test_ds` `out == NULL` 泄漏；快照失败静默降级 | 源码 `c/src/rose_tests.c:1417-1423, 1514-1521`；`--wrap=rose_tmpfile` 注入实验 exit 1、`ok:false`、`total=36 passed=34 failed=2`、失败测试为 `s1_snapshot_tmpfile` / `s2_snapshot_tmpfile`（§5.3.3、§5.3.5） | **CLOSED** |
| R-17 | ISSUE 文档引用 `build.ps1` 与日志不符 | `artifacts/logs/tmpfile_fix_rebuild_repo.log` 第 2 行 `COMMAND=powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1`、第 5 行 `BUILD_EXIT=0`、第 14 行 `BUILD_SHA256=8eebc066…`、第 15 行 `BUILD_BYTES=251258`；`docs/ISSUE_WIN_TMPFILE_FIX.md:49` 引用一致 | **CLOSED** |
| **R-18** | （本轮新发现）`RESTRICTED_ITEMS_VERIFICATION.md:117` 的 PDF 字节数/SHA-256 过期 | 文档写 `2,895,900 bytes` / `7d33a146…`；实际 `2,911,329 bytes` / `d2cd0f97…`（`pdfinfo` 39 页，mtime 2026-12-30 09:43:18 +0800）。同节第 116 行已写 `Pages: 39`。 | **OPEN（阻断放行）** |
| **R-19** | （本轮观察）`test-ds` 强制临时目录失败时无任何 stdout/stderr | Windows `TEMP/TMP` 无效与 WSL `TMPDIR` 无效均：exit 2、`STDOUT_BYTES=0 STDERR_BYTES=0`。`c/cli/rose_engine_main.c:250-254` `cmd_test_ds` 直接 `return rose_run_test_ds(stdout)`，`c/src/rose_tests.c:1417-1423` 返回 `ROSE_ERR_IO` 前未打印。 | **观察项（非阻断）** |

R-18 建议：把 `docs/RESTRICTED_ITEMS_VERIFICATION.md:117` 的 `2,895,900 bytes` 改为 `2,911,329 bytes`，`7d33a1463e141eb0203fbd4f809224621db639a427505c82f28eee590c963277` 改为 `d2cd0f97b9aba381672774419b234c692f9baead95e385c4378bb90d9dc58c67`（或重新渲染并记录新值）。

R-19 建议（可选）：`cmd_test_ds` 在 `rose_run_test_ds` 返回非 0 时调用 `print_error("test-ds", st, "cannot create temporary file for test-ds")`，与 `graph-analyze` / `trace-one` 的诊断输出保持一致。

### 5.8 旧值说明（历史值，不作为当前值）

**本文件前三轮以及第四轮中的以下旧值均为历史值（修复前或第 4 轮重建前），不是当前交付物：**

- 第 1～3 轮旧引擎：Windows `248,940 bytes / 699fb714d169774947c0e787b379b0c4396a1201e9c06cbc65f6b5497fc7f41e`；Linux `168,832 bytes / 1729cafad56d483fa753d0ad9e104c7d3296dd04aa7906b54c64441a64593ed0`
- 第 1～3 轮旧包：Windows `3,298,311 bytes / 18c85a8ed3701fb3cb1d6aaef9d238fc49d3d0358b84ea346d768fcd5aaa95e7`；Linux `3,291,667 bytes / 5950fca5f5c7a6b79aee007ba74180ed136302a0817d389b36027670d07d872a`
- 第 1～3 轮旧 dashboard：`11,512,897 bytes / 0039f0973978338b92efa76f49a53f352091ba54b40efdf3760aa217f68f68a9`（更早 `11,514,879 bytes / e861908b9e0cd981c06f1f69fb2c0aebaa3d54414c036f3e418b02beb2d19f24`）
- 第 4 轮当前值（本轮因 R-15/R-16 重新编译而成为历史）：Windows 引擎 `250,234 / 21335c37…`、Linux 引擎 `169,024 / 9b97bc48…`、仓库 build `250,234 / aa9c8071…`、win zip `3,299,173 / da5b6e29…`、linux tar.gz `3,292,548 / e7a6546c…`、dashboard `11,519,086 / 7177bf94…`、Release `built_at=09:32:54` / acceptance `09:32:45`、manual `47,344 bytes`、DELIVERY_RECORD `33,359 bytes`、dist manifest `5,579 / 5,359 bytes`
- 第 4 轮 GitHub Release 旧资产：`3,298,311 / 18c85a8e…`、`3,291,667 / 5950fca5…`

### 5.9 未重跑 / 限制说明

1. 未重跑 Windows 操控台 HTTP 自检与上传图片识别；只读核对 `artifacts/logs/tmpfile_fix_console_verify.log`（`SELFCHECK_STATE=success EXIT=0`、`PREDICT_SAMPLE_6_OK=True RESULT=0 黑斑病 TOP1=22`、`PREDICT_IMAGE_DRY_LEAF_4_OK=True RESULT=2 干叶 TOP1=727`）以及 dist 引擎哈希。
2. 未重跑 GPU 训练 / 完整 9 步 dist pipeline；既有证据见 `artifacts/dist/dist_status.json` 与 `docs/DIST_DELIVERY.md`。
3. 未重跑全量 8 文件 86 项 Python 测试；本轮重跑任务指定的 `test_report.py`、`test_artifacts_integrity.py` 与 `course_acceptance_check.py`，其余全量结果来自 `artifacts/logs/release_python_tests.log`（`TOTAL_FILES=8 TOTAL_ELAPSED_SEC=93.43 ALL_EXIT_ZERO=True`）。
4. GitHub Release 状态为 2026-12-30 10:29–10:44 复核时的实时 API 快照。

> ▎ [🔴 华为味] 复盘：R-12～R-17 六项已用命令和原始输出逐项闭环；但 `docs/RESTRICTED_ITEMS_VERIFICATION.md:117` 的旧 PDF 大小/哈希仍是当前文档里的硬伤。证据链不齐不交账，修正后复审放行。

## 第六轮复核：R-18 关闭确认（2026-12-30）

> ▎ [🔴 华为味] 以客户为中心，力出一孔：R-18 是本轮唯一阻断项，逐字节重新实测，命令和原始输出如下。

- 复核角色：只读独立复核人（Critic）
- 复核时间：2026-12-30 10:47–10:52（Asia/Shanghai）
- 被审仓库：`C:\Users\13998\OneDrive\Desktop\123`（WSL：`/mnt/c/Users/13998/OneDrive/Desktop/123`）
- 被审版本：HEAD `5a82d9700f567df53a6af274b0eb27c62cdb266e`（PR #2 head；`git log -1` 提交信息 `docs: fix LibreOffice PDF digest and record R-19 observation; add fifth critic round`）
- 写入边界：本轮只向本文件追加本节；未修改任何源码、二进制、Release、dist、测试、脚本或其它文档；临时输出均写入 `%TEMP%`

### 6.1 R-18 独立复核（RESTRICTED_ITEMS_VERIFICATION.md 与 PDF）

命令与原始输出：

```text
$ wc -l -c docs/RESTRICTED_ITEMS_VERIFICATION.md
    131 13508 docs/RESTRICTED_ITEMS_VERIFICATION.md
$ sha256sum docs/RESTRICTED_ITEMS_VERIFICATION.md
23077483f2b595fdb9df0acada9c034220be6cb180fb948adaa7bf8161da94f3  docs/RESTRICTED_ITEMS_VERIFICATION.md
$ sed -n '116,118p' docs/RESTRICTED_ITEMS_VERIFICATION.md
- `soffice -env:UserInstallation=file:///mnt/c/Users/13998/AppData/Local/Temp/rose_lo_profile --headless --convert-to pdf --outdir <OUT> docs/COURSE_DESIGN_REPORT.docx` → **SOFFICE_EXIT=0**；`pdfinfo` 显示 **Pages: 39**，Title 为《数据结构》课程设计报告：基于机器视觉的玫瑰花叶病虫害检测系统，Author 为 `〔请填写〕`，Producer 为 `LibreOffice 26.2.7.3 (X86_64)`。
- 用 `pdftoppm` 抽查封面、结构表页、图 A1/表 A2 页：`docs/screenshots/course_report_page_01.png`、`course_report_page_10.png`、`course_report_page_17.png`；完整 PDF 副本 `artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf`（2,911,329 bytes，SHA-256 `d2cd0f97b9aba381672774419b234c692f9baead95e385c4378bb90d9dc58c67`）。
- 如实说明：本机没有 Microsoft Word，未在 Word 中核对分页；DOCX 的 `docProps/app.xml` 已去除模板默认的 `Microsoft Macintosh Word` / `<Pages>1</Pages>`，元数据为 `python-docx`。
$ stat -c '%s %y %n' artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf
2911329 2026-12-30 09:43:18.760841800 +0800 artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf
$ sha256sum artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf
d2cd0f97b9aba381672774419b234c692f9baead95e385c4378bb90d9dc58c67  artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf
$ pdfinfo artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf | grep -E 'Pages|File size|CreationDate|Producer'
Producer:        LibreOffice 26.2.7.3 (X86_64)
CreationDate:    Wed Dec 30 09:43:08 2026 HKT
Pages:           39
File size:       2911329 bytes
```

文档值与实测值对比：

| 对象 | 文档声明 | 本机实测 | 结论 |
| --- | --- | --- | --- |
| `docs/RESTRICTED_ITEMS_VERIFICATION.md` | HEAD 描述为 131 行 / 13,508 bytes（`docs/COURSE_REQUIREMENTS.md:131` 快照同步） | 131 行 / 13,508 bytes / SHA-256 `23077483f2b595fdb9df0acada9c034220be6cb180fb948adaa7bf8161da94f3` | 一致 |
| `artifacts/restricted_checks/COURSE_DESIGN_REPORT_libreoffice.pdf` | `2,911,329 bytes` / `d2cd0f97b9aba381672774419b234c692f9baead95e385c4378bb90d9dc58c67`（`RESTRICTED_ITEMS_VERIFICATION.md:117`） | `2,911,329 bytes` / `d2cd0f97b9aba381672774419b234c692f9baead95e385c4378bb90d9dc58c67`；`Pages: 39` | 一致，R-18 关闭 |
| 旧 PDF 值残留检查 | 不应在当前文档出现 | `grep -rn "2,895,900\|7d33a146" README.md docs/*.md artifacts/release/README.md`（排除 Critic 报告）→ `NO_OLD_PDF_VALUES_IN_CURRENT_DOCS` | 已清除 |

同时确认：
- `docs/COURSE_REQUIREMENTS.md:131` 当前快照（`2026-12-30 10:50 Asia/Shanghai`）已记录 `docs/RESTRICTED_ITEMS_VERIFICATION.md` `131 行 / 13,508 bytes`，与磁盘一致；该文件实测 135 行 / 65,125 bytes / SHA-256 `86303eb4806be6aae64ac0c13f8352be912e2608aca554a7464909e9f20a5d83`。
- `docs/RESTRICTED_ITEMS_VERIFICATION.md` §11 已记录 R-19 非阻断观察：“已知非阻断观察（R-19）：当临时目录完全不可用时，`rose_engine test-ds` 在 `rose_run_test_ds` 顶部返回 `ROSE_ERR_IO`（退出码 2），该早退路径不打印错误文本（stdout/stderr 均为空）；`trace-one` 与 `graph-analyze` 会输出明确的 `ROSE_ERR_IO` JSON。正常临时目录（包括 Windows 普通用户 `%TEMP%`）不受影响。”
- 用 Python 对 `README.md`、`docs/*.md`（排除 `CRITIC_REPORT*`）、`artifacts/release/README.md` 重新扫描所有 `` `<path>`（...bytes...）`` 声明并与磁盘比较，排除非大小语义的误匹配后无任何不一致。

**R-18 结论：CLOSED。**

### 6.2 回归测试重跑

| # | 命令 | exit | 原始关键输出 | 结论 |
| ---: | --- | ---: | --- | --- |
| 1 | `python -B tests\test_report.py` | 0 | 8 项全部 `... ok`；`Ran 8 tests in 2.334s`；`OK` | 通过（8/8） |
| 2 | `python -B tests\test_artifacts_integrity.py` | 0 | `[test_all_artifacts_json_parse] parsed 125 JSON files under artifacts/ in 0.0432s`；`[test_artifacts_integrity] tests=7 failures=0 errors=0 skipped=0 elapsed=0.4076s`；`Ran 7 tests in 0.403s`；`OK` | 通过（7/7） |
| 3 | `python -B scripts\course_acceptance_check.py --repo-root . --artifacts artifacts --out %TEMP%\critic6_final\critic_course6_final.json` | 0 | `[SUMMARY] total=42 passed=42 failed=0 overall=PASS`；`[OUTPUT] C:\Users\13998\AppData\Local\Temp\critic6_final\critic_course6_final.json`（20,187 bytes） | 通过（42/42） |

课程验收原始输出尾部：

```text
[PASS] M06_markdown_links — 检查 19 个 Markdown 文件、506 个本地链接，全部存在
[PASS] R01_release_binaries — Windows PE32+ 魔数 MZ 正确；Linux ELF 魔数 7f454c46 正确；win=251258 bytes, linux=169024 bytes
[PASS] R02_release_manifest — schema=rose_detect.release_manifest.v1, built_at=2026-12-30T10:17:05+08:00, engines=['win', 'linux']
[PASS] RP01_report_scheme_three — 报告含方案三专页；不含方案一/方案二勾选页或专页；仅选本方案的组保留本页不超过 1 次
[PASS] RP02_report_sections — 模板要求的 15 个章节标题全部存在
[PASS] RP03_report_no_template_prompts — 未残留模板提示（“〔概括五分类任务”、“建议完成实验后填写”均不存在）
[SUMMARY] total=42 passed=42 failed=0 overall=PASS
[OUTPUT] C:\Users\13998\AppData\Local\Temp\critic6_final\critic_course6_final.json
```

测试后检查仓库文件：`find . -path ./.git -prune -o -type f -newermt "2026-12-30 10:48:00" -print | sort` 在写入本节前为空，说明本轮测试未写入仓库文件（本轮唯一写入仍为 `docs/CRITIC_REPORT_COURSE.md`）。

### 6.3 逐项状态与最终裁决

| 编号 | 状态 | 证据 |
| --- | --- | --- |
| R-12 | CLOSED（第 5 轮） | GitHub Release `v1.0.0-course` 实时 API 与本地包/`github_release_view.json` 一致 |
| R-13 | CLOSED（第 5 轮） | Release README / ENGINEER_TECHNICAL_NOTES 时间戳 `10:17:05` / `10:16:56` 与 manifest 一致 |
| R-14 | CLOSED（第 5 轮） | 说明书 `47,347`、DELIVERY_RECORD `34,392`、dist manifest `5,584 / 5,364` 与实测一致 |
| R-15 | CLOSED（第 5 轮） | 强制 `TEMP/TMP` / `TMPDIR` 无效时 `graph-analyze` exit 2、`ROSE_ERR_IO` JSON；正常 exit 0 |
| R-16 | CLOSED（第 5 轮） | `--wrap=rose_tmpfile` 注入：exit 1、`ok:false`、`total=36 passed=34 failed=2`、失败项 `s1_snapshot_tmpfile` / `s2_snapshot_tmpfile` |
| R-17 | CLOSED（第 5 轮） | `tmpfile_fix_rebuild_repo.log` 含 `COMMAND=...scripts\build.ps1`、`BUILD_EXIT=0`、`BUILD_SHA256=8eebc066…`、`BUILD_BYTES=251258` |
| R-18 | **CLOSED（本轮）** | 文档 `2,911,329 bytes / d2cd0f97…` 与实测 PDF `2,911,329 bytes / d2cd0f97…`、`Pages: 39` 一致；旧值 `2,895,900` / `7d33a146` 在当前文档中 0 命中 |
| R-19 | 已记录观察项（非阻断） | `RESTRICTED_ITEMS_VERIFICATION.md` §11 已如实记录；`test-ds` 强制失败 exit 2 且无 stdout/stderr，非虚假成功 |

**最终裁决：APPROVE**

- R-12～R-18 全部关闭，R-19 已按观察项如实记录。
- 第 6 轮独立重跑：`test_report.py` 8/8 exit 0，`test_artifacts_integrity.py` 7/7 exit 0，`course_acceptance_check.py` 42/42 exit 0（输出到 `%TEMP%` 临时文件）。
- 本文件第 1～5 轮中的旧引擎/旧包/旧 dashboard 哈希与旧字节数均为历史值，当前值以第 5 轮 §5.2/§5.4 与本轮 §6.1 的实测值为准。
