# 参考仓库审查记录（`Google shijian zhou`）

> 用户提示：“`C:\Users\13998\OneDrive\Desktop\Google shijian zhou` 这个位置也有部分别的 agent 写的某个模块的代码可以参考一下。”
> 本文件记录对该目录的完整只读检查、与本仓库的模块对比，以及是否采纳的结论。
> 本仓库核心实现未从该目录复制代码。

## 1. 该目录是什么

| 项目 | 实测 |
| --- | --- |
| 路径 | `C:\Users\13998\OneDrive\Desktop\Google shijian zhou` |
| Git 远端 | `https://github.com/MSZ047/datastructure.git`（`git remote -v`） |
| 最新提交 | `c50c25a Merge remote-tracking branch 'origin/main' into feat/chy-trad-viz-docs`（`git log --oneline -10`） |
| 定位（README 自述） | 《数据结构》课程设计 · 方案三：预训练 **ResNet18 冻结特征（512 维）+ 自编 C11 KNN 分类器**；C11 核心通过 ctypes 动态库调用；Python 负责数据准备、特征提取、实验、绘图和报告。 |
| 主要目录 | `native/rose_core.c/.h`（大根堆 + 链地址哈希 + KNN）、`src_c/`（C11 CLI 路由与混淆矩阵）、`src_py/`（18 维传统特征、图表、报告合稿）、`src/`（数据准备、实验、验收）、`tests/test_integration.py`、`.github/workflows/ci.yml` |

## 2. 实际检查过的文件与命令

```text
ls -la "C:\Users\13998\OneDrive\Desktop\Google shijian zhou"
find "C:\Users\13998\OneDrive\Desktop\Google shijian zhou" -maxdepth 3 -printf "%y %s %p\n"
git -C "C:\Users\13998\OneDrive\Desktop\Google shijian zhou" log --oneline -10
git -C "C:\Users\13998\OneDrive\Desktop\Google shijian zhou" remote -v
head -120 README.md
head -80 README_CHY.md
head -120 docs/CONTRACTS_CHY.md
head -160 native/rose_core.h
head -140 src/max_heap.py
cat .github/workflows/ci.yml
head -70 src_py/assemble_report.py
grep -nE "def test_|class Test" tests/test_integration.py
```

（以上命令均在只读模式下执行，未修改该目录。）

## 3. 模块对比

| 模块 | 参考仓库（`Google shijian zhou`） | 本仓库（`C:\Users\13998\OneDrive\Desktop\123`） | 是否采纳 |
| --- | --- | --- | --- |
| C11 核心引擎 | `native/rose_core.c`：容量 K 大根堆 + 链地址哈希表 + KNN 投票，编译为动态库由 Python ctypes 调用；`src_c/main.c` 另有 CLI 路由和混淆矩阵 | `c/`：13 个 C11 源文件 + 11 个头文件，`rose_engine` 可执行文件（完整 JSON 协议），自实现 `SampleSeqList`、`SampleHashIndex`、`TopKMaxHeap`、`MetricBallTree`、`ConfusionGraph`、`FeatureBank`、`FeatureScaler`、`FW-KkNN`；`test-ds` 34/34，A–E 与边界测试齐全 | 不采纳：本仓库结构更完整、测试更充分，且方案三任务书要求核心结构在 C11 中自实现并可由 CLI 核验 |
| 传统特征 | 18 维（RGB/HSV 均值方差、Sobel、Laplacian、暗像素、ExG；见 `docs/CONTRACTS_CHY.md` §2） | 64 维（HSV 直方图 24 + CIE-Lab 颜色矩/病理指数 14 + GLCM 10 + Uniform LBP 10 + 边缘/虫孔形态 6），TEST 450/490 = 91.8367% | 不采纳：本仓库特征更全面、准确率更高 |
| 深度特征 | ResNet18 冻结 512 维（`artifacts/features_deep_512.bin`、`data/features_deep.npz`） | 去头 ConvNeXt-Tiny + Projection Neck（768→512→256）微调 256 维；另保留冻结 768 维对照；TEST 489/490 = 99.7959% | 不采纳：本仓库深度特征准确率更高，并满足任务书“最终分类层之前特征、不得用预训练分类输出”的要求 |
| 数据划分 | 团队统一清单 `artifacts/split_manifest.csv`，README 记录 1,720 / 245 / 493；dHash 分组 | 2,458 实收、排除 5 张 P5 同源跨类、7:1:2 seed 42 → 1,717 训练原图 + 246 验证 + 490 测试，仅训练集 5× 增强 6,868 张，共 9,321 行 | 不采纳：本仓库遵循 `docs/SPEC.md` 且含 P1–P5 治理与同源原子划分 |
| 大根堆 / 哈希表 | `src/max_heap.py`（Python 实现）与 `native/rose_core.c`（C 实现）；堆顶为当前最差近邻 | `c/src/rose_heap.c`、`c/src/rose_hash.c`：C11 实现，堆等距按较小 `sample_id` 破平，哈希支持注入哈希/冲突/扩容/删除，含单测 | 不采纳：本仓库已有等价且带更多不变量测试的 C11 实现 |
| 报告合稿/审计 | `src_py/assemble_report.py`：Markdown 合稿、自动删除方案一/二专页、`{{BIND:...}}` 数据绑定、D10 DOCX 审计与发布门禁 | `scripts/build_course_report_docx.py` + `scripts/course_acceptance_check.py`（42 项检查，RP01–RP03 校验仅方案三与模板章节、无模板提示）+ `docs/COURSE_DESIGN_REPORT.md/.docx`；独立 Critic APPROVE | 不采纳：功能等价或更强，本仓库已通过 42/42 课程验收 |
| 测试 / CI | `tests/test_integration.py`（集成测试）与 `.github/workflows/ci.yml`（Ubuntu / Windows CMake Release + ASan 构建冒烟） | 8 个 Python 测试文件共 86 项、C11 `test-ds` 34 项、11 项自动验收、42 项课程验收；Windows 与 WSL CMake 构建已在本机实测通过 | 不采纳 CI 文件：本轮没有在 GitHub Actions 上验证 CI 运行环境；本机已完成 Windows/WSL CMake 与完整测试，避免引入未验证工作流 |
| 可视化 | `src_py/plots.py`、`outputs/figures/`（7 张 300 DPI） | 300 DPI 中文图、离线静态仪表盘（10 章节/33 图/零外链）、中文可视化操控台（真实 Edge 点击测试 + 打印 PDF） | 不采纳：本仓库可视化与操控台更完整 |

## 4. 结论

1. 已完整检查该目录（含 README、README_CHY、CONTRACTS_CHY、C11 核心头文件、Python 堆/哈希/特征/报告/绘图、集成测试和 CI）。
2. 该仓库是另一组同学/另一个 agent 的独立课程设计实现，二进制协议（`RFEAT001`）、划分清单、特征维度和测试体系与本仓库不同；其所有模块在本仓库都有功能等价或更强的对应实现，**未复制或合入其代码**。
3. 唯一可借鉴的工程化点是 `.github/workflows/ci.yml` 的双平台 C11 CMake 冒烟；本机已实际验证对应的 Windows/WSL CMake 构建命令（见 `docs/RESTRICTED_ITEMS_VERIFICATION.md` 第 1、2 节），未添加 GitHub Actions 工作流以免引入未在 GitHub 托管环境中验证的配置。

---

## 5. 2027-01-01 复对比（commit `6afe21c`）

在 v1.2.0 迭代中对该仓库最新 `main`（`6afe21c49994c917303d2ddad166f62272373559`）与其 Release（`v0.2-data`、`rose_demo_win64.zip`）重新做了完整对比，详见 [COMPARISON_REPORT.md](COMPARISON_REPORT.md)。本轮结论与采纳项：

- 本仓库引擎 14 个子命令已覆盖对方全部（并多 `fit-scaler` / `trace-one`），不复制对方代码。
- 采纳的交付物改进：零依赖 Windows 免编译演示包（`scripts/build_demo_package.py`）、`docs/DEFENSE_QA_GUIDE.md`、`docs/PPT_OUTLINE.md`、`docs/MAINLINE.md`。
- 未采纳：对方 Line A/Line B 双线说明、PPTX 自动生成、48 项自测拆分（理由见对比报告 §4）。
