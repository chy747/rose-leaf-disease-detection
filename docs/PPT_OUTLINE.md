# 答辩 PPT 大纲（10 页蓝图）

> 配套：`docs/DEFENSE_QA_GUIDE.md`；数字全部绑定 `artifacts/` 真实产物（见每页“数据绑定”）。

## 1. 10 页逐页设计蓝图

| 页 | 标题 | 要点 | 数据绑定 |
| --- | --- | --- | --- |
| 1 | 封面 | 基于机器视觉的玫瑰花叶病虫害检测系统 · 方案三（深度视觉特征 + 数据结构优化） | `README.md` |
| 2 | 问题与目标 | 整图单标签五分类；输入像素输出类别；不读文件名/路径/标签 | `docs/SPEC.md` |
| 3 | 数据治理 | Original 2458 → 排除 5 → 有效 2453；1717/246/490；仅训练集 5× 增强，清单 9321 行 | `artifacts/work_data/accounting.json` |
| 4 | 特征与选参 | 三轨对照 91.8367% / 98.1633% / 99.7959%；VAL 14 组网格 → K*=1, β*=0.0 | `artifacts/exp1/exp1_summary.json`、`artifacts/validate/validate_summary.json` |
| 5 | 数据结构设计 | MetricBallTree（环形边界度量球树）、TopKMaxHeap、SampleHashIndex、SeqList、ConfusionGraph | `c/src/rose_*.c` |
| 6 | 算法正确性 | 三模式等价门禁 490 样本 0 差异；test-ds 34/34；A–E 手算样例 | `artifacts/exp2/bench.json`、`artifacts/evidence/c11_test_ds.json` |
| 7 | 实验二：性能 | 425.139 ms → 47.277 ms（8.99×）；距离计算 8585 → 703.36（12.2×）；剪枝率 23.23% | `artifacts/exp2/bench.json` |
| 8 | 系统与工程化 | C11 引擎 14 子命令 + Python 编排 + 离线控制台 + 双端 dist + 免编译演示包 | `README.md`、`docs/MAINLINE.md` |
| 9 | 安全与健壮性 | Host/Origin/Sec-Fetch 校验；上传/解压配额；路径穿越防护；环境预检三档；显存预检 | `rose_detect/console.py`、`rose_detect/preflight.py` |
| 10 | 结论与展望 | 去头度量特征 + 精确球树/大根堆在保持等价的同时显著降开销；局限与改进方向 | `docs/COURSE_DESIGN_REPORT.md` §7 |

## 2. 现场实机演示清单

1. **一键演示包（Windows 免编译）**：解压 `rose-demo-win64-*.zip`，双击 `01_test_ds.bat` → 34/34 PASS。
2. **现场改参**：`02_test_ae.bat`（E=2.0 与 `--e-dist 1.5`，K=3 均预测 1 霜霉病）。
3. **批量评测**：`03_predict_batch.bat` → 490 张、489 正确、混淆矩阵含 (4,3) 筛选对。
4. **单查询 + 三模式等价**：`04_predict_one.bat`（`--compare-modes`）与 `05_verify_equiv.bat`（0 differences）。
5. **混淆图**：`06_graph_analyze.bat` → 1 条误分边、守恒 ok。
6. **可视化操控台**：`python -m rose_detect console` → 系统自检 / 单图识别 / 生成报告。

## 3. 数据绑定清单（严禁手工估算）

- 所有百分比、耗时、样本数均取自 `artifacts/` 下的 JSON；PPT 中每个数字标注来源文件。
- 单图样例：R00005 → `0 黑斑病`，Top-1 近邻 sample_id=22，距离 0.0102249。
- 验收矩阵 11/11 PASS：`artifacts/acceptance/acceptance_report.json`。
- 测试：140 passed（Python）、test-ds 34/34（C11）。

## 4. 答辩日备份检查表

- [ ] 演示包已解压到英文短路径，`01~06.bat` 可运行
- [ ] 控制台可在 127.0.0.1:8765 启动并完成自检
- [ ] 关键 JSON 已本地备份（断网可看）
- [ ] 备用截图：`docs/screenshots/`、`artifacts/report/dashboard.html`
- [ ] 关闭占用 GPU 的其他程序（如现场演示训练）
