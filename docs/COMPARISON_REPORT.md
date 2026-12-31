# 对比报告：MSZ047/datastructure vs 本项目

> 对比时间：2027-01-01（v1.2.0 迭代）。对比对象：https://github.com/MSZ047/datastructure（default branch `main`，克隆提交 `6afe21c49994c917303d2ddad166f62272373559`，2026-12-31）。
> 本仓库基线：`27c5e9117b3c103e234540bf87105296ee64f4a7`（v1.1.0，PR #4）。

## 1. 对比方法

- 源码：`git clone --depth 1 https://github.com/MSZ047/datastructure.git` 到临时目录逐目录阅读（README、docs/MAINLINE.md、docs/DEFENSE_QA_GUIDE.md、docs/PPT_OUTLINE_CHY.md、docs/CONTRACTS_CHY.md、src_c、src_py、tests、report/）。
- Release：`gh release list/view/download` 拉取 `v0.2-data` 与 `v0.1-data*`，解包核对 `v0.2-data.zip`（5,661,883 B）与 `rose_demo_win64.zip`（6,061,695 B）内容。
- 本仓库：`c/cli/rose_engine_main.c --help`、`rose_engine test-ds`、`pytest tests -q`、`artifacts/` 与 `docs/` 清单。

## 2. 现状对比

| 维度 | MSZ047/datastructure | 本项目（v1.1.0） | 判定 |
| --- | --- | --- | --- |
| 特征与模型 | 冻结 ResNet18 512 维 + 18 维传统特征 | ConvNeXt-Tiny 去头 256 维（微调）+ 768 维冻结 + 64 维传统 | 各有路线；本项目多一轨微调特征与三轨消融 |
| C11 引擎子命令 | test-ds / test-ae / verify-equiv / select-k / predict-one / predict-batch / bench / dump-vec / graph-analyze / cm-from-csv | 14 个：上述全部 + fit-scaler / trace-one / version / help（含 `ROSEQRY1` 查询向量、`--compare-modes`） | **本项目覆盖对方** |
| C 自测项 | test-ds（HJC 48 项 + 堆/哈希/混淆图）+ ctest 5 目标 + 22 项集成 | test-ds 34 项（含哈希冲突/堆边界/球树等价/混淆图/缩放器）+ 134 项 Python 测试 | 数量各有所长，覆盖等价 |
| 数据资产 Release | `v0.2-data`（特征与划分资产包 5.66 MB）独立发布 | Release 含双端引擎 + 验收 JSON + 证据（不含特征库资产包） | 对方可借鉴（独立数据资产包） |
| 免编译演示包 | `rose_demo_win64.zip`：exe + 特征库 + queries + 01~06.bat + 使用说明 | **无** | **缺口 → 本次补齐** |
| 答辩问答指南 | `docs/DEFENSE_QA_GUIDE.md`（必背题 + 改参表 + 模拟流程） | **无** | **缺口 → 本次补齐** |
| PPT 大纲 | `docs/PPT_OUTLINE_CHY.md`（10 页蓝图 + 演示清单 + 数据绑定） | **无** | **缺口 → 本次补齐** |
| 正式主线说明 | `docs/MAINLINE.md` | **无** | **缺口 → 本次补齐** |
| 课程报告/PPT | `report/` 含课程设计报告 docx + 答辩 PPTX | `docs/COURSE_DESIGN_REPORT.md/.docx` + `artifacts/report/dashboard.html`（无 PPTX） | 报告齐全；PPTX 暂不自动生成（大纲已补） |
| 工程化 | build.bat/build.sh + CMake；Windows demo 包 | 控制台（离线 Web）+ 环境预检三档 + 双端 dist + 发布/验收脚本 | 本项目工程化更深 |
| 文档过程证据 | docs/process_logs、reviews、report_drafts、analysis、design | CRITIC_REPORT*、COURSE_EVIDENCE_APPENDIX、DELIVERY_RECORD | 各有体系 |

## 3. 可改进点与本次落地

| # | 改进点（来源） | 落地 | 验证 |
| --- | --- | --- | --- |
| 1 | 零依赖 Windows 免编译演示包（对标 `rose_demo_win64.zip`） | 新增 `scripts/build_demo_package.py` → `rose-demo-win64-<ver>.zip`：引擎 + 256 维特征库 + scaler + 3 个 TEST 查询向量（`ROSEQRY1`）+ `01_test_ds.bat`~`06_graph_analyze.bat` + `使用说明_看这里.txt` + `SHA256SUMS.txt` | 解压后逐条运行 6 个 bat：全部 `EXIT_CODE=0`（test-ds 34/34、predict-batch 489/490、verify-equiv 0 differences、graph-analyze 守恒 ok）；新增 `tests/test_demo_package.py` 2 项 |
| 2 | 答辩必背与现场改参指南（对标 `DEFENSE_QA_GUIDE.md`） | 新增 `docs/DEFENSE_QA_GUIDE.md`（16 题 + 现场命令 + 40 分钟流程 + 数据绑定） | 数字逐条绑定 `artifacts/` 产物 |
| 3 | 答辩 PPT 大纲（对标 `PPT_OUTLINE_CHY.md`） | 新增 `docs/PPT_OUTLINE.md`（10 页 + 演示清单 + 数据绑定 + 备份检查表） | 大纲数字与产物一致 |
| 4 | 正式交付主线说明（对标 `MAINLINE.md`） | 新增 `docs/MAINLINE.md`（权威/辅助目录、子命令、发布校验、版本约定） | 与 README 目录结构一致 |
| 5 | 实验报告更新（用户要求） | `docs/COURSE_DESIGN_REPORT.md` 新增 7.6 节（v1.1.0 修复 + v1.2.0 对比改进），重新生成 `COURSE_DESIGN_REPORT.docx`，重建 `artifacts/report/dashboard.html` | `build_course_report_docx.py` / `build_report.py` 执行成功 |
| 6 | 数据资产独立 Release（可选借鉴） | 暂不实施：本仓库特征库已在仓库内，Release 已含双端引擎与验收证据；如需独立数据包可按 `rose-release-*.zip` 方式另发 | — |

## 4. 未采纳项与理由

- 对方“Line A/Line B 双线”划分：本仓库无历史原型目录，`MAINLINE.md` 已明确权威/辅助目录，无需双线说明。
- 对方 PPTX 自动生成：本仓库已有报告 docx + dashboard，PPT 由大纲人工制作更合适。
- 对方 48 项 HJC 自测拆分方式：本项目 test-ds 34 项 + 134 项 Python 测试已覆盖等价门禁与全部数据结构，不为了数字堆测试。

## 5. 结论

本项目在引擎能力、工程化（控制台/预检/双端 dist）、测试与验收矩阵上已强于对比对象；差距集中在“交付物形态”——免编译演示包与答辩/主线文档。本次 v1.2.0 已全部补齐并经本地验证。

## 6. 代码级复对比（v1.3.0）

针对“只看子命令数量与交付物不够”的反馈，v1.3.0 对双方源码做了逐模块代码级对比（算法/数据结构实现/框架/错误处理/测试策略），结论与落地见 [CODE_LEVEL_COMPARISON.md](CODE_LEVEL_COMPARISON.md)。
