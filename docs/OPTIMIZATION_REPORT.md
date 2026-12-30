# 优化与增强报告（联网对标 → 实证 → 采纳 / 拒绝）

> 任务：在不破坏 `docs/SPEC.md` 任何冻结契约、不修改验收口径、不引入被禁止的分类/索引库的前提下，对系统做一轮**可验证的**性能、架构、工程化与可视化优化；每项优化必须有真实的改动与前后实测证据，不能提升的必须如实记录为负结果并拒绝保留。
>
> 工作方式：Supervisor–Worker–Critic。第一轮：Lead 负责联网检索、距离核优化与集成；Worker A（`cli-smoke-test`）负责 9 子命令端到端冒烟测试；Worker B（`dashboard-report`）负责离线单文件 HTML 报告仪表盘；Lead 同时完成实验评估脚本 `scripts/eval_improvements.py`（叶容量扫描 + TTA / 跨轨融合探针）；最后由只读 Critic 子代理独立复核并出具终审。第二轮（本次）：四个研究 Worker 并行联网检索并对标（`research-retrieval` / `research-metric` / `research-runtime` / `research-viz-test`），一个对比判断 Worker（`research-judge`）汇总裁决，随后 Lead 实现 AVX2 opt-in、增强报告与完整性测试、构建并实跑 Windows 与 WSL 两个隔离成品系统。

## 0. 结论速览

| 类型 | 项目 | 结论 | 证据 |
| --- | --- | --- | --- |
| 已实现·性能 | `rose_l2_distance` 四路双精度累加器 | **采纳**：官方 bench Linear+Heap 中位数 591.143 → **425.139 ms**，BallTree+Heap 92.358 → **47.277 ms**，加速比 6.40× → **8.99×**；距离计算次数与剪枝计数保持不变，等价门禁 0 差异 | [../c/src/rose_scaler.c](../c/src/rose_scaler.c)、[../artifacts/exp2/bench.json](../artifacts/exp2/bench.json)、[../artifacts/optimization/bench_before_distance_unroll.json](../artifacts/optimization/bench_before_distance_unroll.json) |
| 已实现·可选加速 | 可选 AVX2 距离核（显式 `-DROSE_ENABLE_AVX2_KERNEL=1`，默认构建不启用，保持纯 ISO C11） | **采纳为 opt-in**：Windows MinGW 默认 431.756/49.968 ms → AVX2 201.425/29.253 ms（2.14×/1.71×）；WSL GCC 15.2 默认 453.020/47.436 ms → AVX2 164.445/23.291 ms（2.75×/2.04×）；确定性计数与剪枝完全一致，等价门禁 0 差异 | [../artifacts/optimization/avx2_opt_in/avx2_opt_in_probe.json](../artifacts/optimization/avx2_opt_in/avx2_opt_in_probe.json)、[../artifacts/optimization/avx2_opt_in_wsl/avx2_opt_in_probe.json](../artifacts/optimization/avx2_opt_in_wsl/avx2_opt_in_probe.json) |
| 已实现·调研 | 四方向并行联网检索 + 对比裁决 | **采纳**：4 个子代理各自用 Brave Search（HTTP 200）+ 一手来源抓取，1 个判断子代理汇总 47 项候选（U01–U47）并给出 ADOPT/REJECT；全部报告在 `docs/research/01…05` | [05_COMPARISON_AND_DECISIONS.md](research/05_COMPARISON_AND_DECISIONS.md) |
| 已实现·工程化 | 离线单文件 HTML 可视化交付报告 | **采纳**：`artifacts/report/dashboard.html`，10 个章节、内联 CSS/JS、33 张图全部 base64 内嵌、零外链 | [../rose_detect/report.py](../rose_detect/report.py)、[../scripts/build_report.py](../scripts/build_report.py)、[../artifacts/report/dashboard.html](../artifacts/report/dashboard.html) |
| 已实现·测试 | 9 子命令端到端 CLI 冒烟测试 | **采纳**：真实子进程 + 真实 `rose_engine.exe`，9/9 通过（约 48–50 s） | [../tests/test_cli_smoke.py](../tests/test_cli_smoke.py) |
| 已实现·正确性 | `evidence_index.json` 自引用哈希修复 | **采纳**：索引 `files[]` 不再包含自身旧哈希，改由 `self_record` 说明；15 个文件哈希复核 0 不一致 | [../rose_detect/evidence.py](../rose_detect/evidence.py)、[../artifacts/evidence/evidence_index.json](../artifacts/evidence/evidence_index.json) |
| 已实现·可视化 | 图 2 柱顶标注固定小数/整数格式 | **采纳**：不再出现科学计数法或 16 位小数（如 `425.14 ms`、`8585`） | [../rose_detect/plots.py](../rose_detect/plots.py) |
| 已实现·接口 | `rose-detect --version` / `python -m rose_detect --version` | **采纳**：输出 `rose-detect 1.0.0` | [../rose_detect/cli.py](../rose_detect/cli.py) |
| 已实现·接口 | `predict-one --leaf-size`（含 `trace-one --leaf-size` 与 `predict_one(leaf_size=...)` 透传） | **采纳**：`python -m rose_detect predict-one --help` 显示 `--leaf-size`；CLI 冒烟测试传 `--leaf-size 2` 并断言 `result.leaf_size == 2` | [../rose_detect/cli.py](../rose_detect/cli.py)、[../rose_detect/predict.py](../rose_detect/predict.py)、[../c/cli/rose_engine_main.c](../c/cli/rose_engine_main.c) |
| 已实现·稳定性 | 编码器推理 uint8 数组拷贝告警修复 | **采纳**：`np.array(..., order="C", copy=True)` 替代只读视图；输出不变，`tests/test_encoder.py` 7/7 通过 | [../rose_detect/encoder.py](../rose_detect/encoder.py) |
| 已评估·保持默认 | 叶容量 `leaf_size` 扫描（4/8/16/32/64/128） | **保持 SPEC 默认 16**：64 在本次实测中最快（43.20 ms，较 16 快约 9%），但平均距离计算增加 5.3%、节点访问结构不同；SPEC 定义默认 16，可通过 `--leaf-size` 显式调优 | [../artifacts/optimization/leaf_size_sweep.json](../artifacts/optimization/leaf_size_sweep.json) |
| 已评估·拒绝 | TTA（水平/垂直翻转平均） | **拒绝**：4 种变体全部 489/490，无提升，且推理成本 ×2–×3 | [../artifacts/optimization/tta_ensemble_probe.json](../artifacts/optimization/tta_ensemble_probe.json) |
| 已评估·拒绝 | 跨轨融合（256 维微调 + 768 维冻结） | **拒绝**：距离融合与特征拼接在全部权重下最高 489/490，无提升 | [../artifacts/optimization/tta_ensemble_probe.json](../artifacts/optimization/tta_ensemble_probe.json) |
| 已评估·拒绝 | `channels_last` 推理 | **拒绝**：RTX 5070 上 batch=64 为 101.394 ms vs contiguous 99.065 ms，batch=1 为 4.399 ms vs 4.472 ms，无一致收益 | [../artifacts/optimization/channels_last_probe.json](../artifacts/optimization/channels_last_probe.json) |
| 已评估·拒绝 | ANN 近似索引（HNSW / IVF / PQ 类） | **拒绝**：本系统硬要求 100% 精确等价（0 差异门禁），在 n=8585、256 维规模下精确球树已降到 47.28 ms；ANN 会引入召回损失且违反等价契约 | 见本报告 §1 |
| 已评估·拒绝 | 球树 float 质心镜像、`-O3`、`-ffast-math`、8 路标量累加器、`restrict`、重训/蒸馏等 | **拒绝**：或触碰冻结结构/编译契约，或实测无收益，或需重训且无证据改善 489/490 | [05_COMPARISON_AND_DECISIONS.md](research/05_COMPARISON_AND_DECISIONS.md) |

### 0.1 受影响路径与规格契约

| 路径 / 契约 | 变更 | 是否改变对外结果 |
| --- | --- | --- |
| `c/src/rose_scaler.c` → `rose_l2_distance` | 四路独立 `double` 累加器 + 剩余标量尾循环；每次调用仍只递增一次 `ops->dist_calcs` | 距离公式、返回类型与 `dist_calcs` 计数不变；等价门禁 490 样本 0 差异 |
| `c/src/rose_scaler.c` → `rose_l2_distance` 的可选 AVX2 分支 | `#if defined(__x86_64__) || defined(_M_X64)` + GCC/Clang + `ROSE_ENABLE_AVX2_KERNEL != 0` 时启用，`__attribute__((target("avx2")))` + `__builtin_cpu_supports("avx2")` 运行时派发，末尾 `_mm256_zeroupper()`；未定义宏时完全不编译该分支 | 默认二进制仍为纯 C11 标量核（Linear 425.139 ms / BallTree 47.277 ms）；启用后等价门禁 0 差异、计数不变 |
| `rose_detect/evidence.py` → `export_evidence` | `files[]` 排除 `evidence_index.json` 自身，新增 `self_record` | 证据索引不再含必然过期的自引用哈希；其余字段不变 |
| `rose_detect/plots.py` → `plot_exp2_bench` | 柱顶标注改为固定小数/整数格式（`_ms` / `_int`） | 仅影响图 2 标注文本可读性 |
| `rose_detect/cli.py` → `build_parser` | 新增 `--version` | 新只读选项 |
| `rose_detect/cli.py` → `predict-one`、`rose_detect/predict.py`、`c/cli/rose_engine_main.c` → `trace-one` | 新增并透传 `--leaf-size`（默认 16），`pred_one.json` 顶层结果记录 `leaf_size` | 默认行为不变；仅当显式传参时改变叶容量 |
| `rose_detect/encoder.py` | 3 处 `np.ascontiguousarray` 改为 `np.array(..., order="C", copy=True)` | 去除 PyTorch 只读数组告警；数值不变 |
| `rose_detect/report.py`、`scripts/build_report.py` | 新增离线报告模块与构建脚本 | 新增 `artifacts/report/dashboard.html` |
| `tests/test_cli_smoke.py`、`tests/test_report.py`、`tests/test_artifacts_integrity.py` | 新增 CLI 冒烟测试（9 项）、报告测试（8 项）、只读 artifacts 完整性测试（7 项） | Python 测试从 50 项增至 74 项 |
| `rose_detect/console.py`、`rose_detect/console_ui.py`、`rose_detect/cli.py`（新增 `console` 子命令）、`rose-console.cmd/.sh` | 新增零命令行可视化操控台：纯标准库 `ThreadingHTTPServer` 本地服务、后台任务队列与实时日志、数据集目录/ZIP 导入、结果汇总、单图/批量按钮、中文检测报告生成；离线中文单页 UI（无 CDN/外链） | 新增 `console` 子命令与 `rose-console.cmd/.sh`；原有 9 个业务子命令与输出 JSON 不变；新增 `tests/test_console.py` 12 项，Python 测试增至 86 项 |
| `scripts/eval_improvements.py`、`scripts/eval_channels_last.py`、`scripts/eval_avx2_opt_in.py` | 新增叶容量扫描 + TTA/融合探针、`channels_last` 推理布局探针、AVX2 opt-in A/B 探针 | 新增 `artifacts/optimization/` 产物 |
| `scripts/build_dist.py`、`scripts/run_dist_pipeline.py`、`scripts/build_dist_status.py` | 新增仓库外成品系统构建、dist 内全流程训练/测试、双平台状态汇总脚本 | 新增 Windows / WSL 两套隔离 dist 与 `artifacts/dist/dist_status.json` |
| `docs/research/01…05_*.md` | 新增四方向调研报告 + 对比裁决（117,355 bytes） | 文档层（记录真实 Brave URL/HTTP 状态与一手来源） |
| `docs/OPTIMIZATION_REPORT.md`、`docs/CRITIC_REPORT_OPTIMIZATION.md` | 新增优化报告与 Critic 终审 | 文档层 |
| SPEC 契约 | 未修改 `docs/SPEC.md`、未修改数据治理/特征维度/五类标签/模型结构/距离核公式/分类与投票规则/破平规则/验收阈值 | 全部既有验收 11/11 PASS |

---

## 1. 联网调研与成熟方案对比

检索日期：2026-12-29。`web_search` 工具在当前会话返回 401 无法使用，故直接对以下公开页面执行 `web_fetch`，均返回 HTTP 200（Gradio 原指南页跨域重定向到 `https://gradio.app`，改抓 `https://gradio.app/quickstart/` 返回 200）。

| 来源（实际抓取 URL） | 核心信息 | 对本系统的判断 | 采纳 / 拒绝 |
| --- | --- | --- | --- |
| [scikit-learn BallTree 文档](https://scikit-learn.org/stable/modules/generated/sklearn.neighbors.BallTree.html) | 基于 Omohundro 度量球树的一般度量空间精确 KNN 结构，支持多种 metric，Cython 实现，可构建/查询/多查询，适合中低维精确检索 | 与本系统 `MetricBallTree` 的精确球树 + 包围下界剪枝思路一致；但本系统受 SPEC 冻结约束，需要字节级 `OpsCounter`、`dist_calcs` 精确计数、双边环形下界、叶内反三角剪枝、三级破平与 C11 纯自编实现 | 采纳“精确度量球树”原则；保留自编 C11 实现 |
| [FAISS Wiki](https://github.com/facebookresearch/faiss/wiki) | 面向稠密向量的高效相似性检索与聚类库，区分精确检索与 ANN（IVF、HNSW、PQ、OPQ 等），提供 GPU/CPU 索引、索引训练与批量查询 | FAISS 规模优势在百万–十亿级；本系统 `n_train=8585`、256 维，精确扫描 Linear 425 ms、精确球树 47 ms，已满足交互式单图预测；引入 ANN 会产生近似召回损失，破坏 SPEC 的“预测类别/Top-K/距离完全一致”门禁 | 采纳“先建立精确基线再考虑近似”的原则；拒绝 ANN 索引 |
| [HNSW（arXiv:1603.09320）](https://arxiv.org/abs/1603.09320) | 分层可导航小世界图，近似 KNN，对数级缩放，高召回但非穷尽精确 | 适合超大规模高召回场景；本系统验收要求 100% 精确等价（Linear/BallTree/FullSort 三模式 0 差异），HNSW 无法给出 100% 精确保证，且需额外图参数调优 | 拒绝 |
| [Supervised Contrastive Learning（arXiv:2004.11362）](https://arxiv.org/abs/2004.11362) | 有监督对比学习：在嵌入空间把同类样本拉近、异类推远，可提升类内紧凑度与类间可分性 | 本系统编码器已使用 `0.3 × SupCon(τ=0.10)` 与类均衡 ArcFace 联合微调，微调后 256 维 TEST 99.7959% 高于冻结 768 维 98.1633%（+1.63 pp） | 已实现，本轮无需修改 |
| [ArcFace（arXiv:1801.07698）](https://arxiv.org/abs/1801.07698) | 加性角度间隔损失（Additive Angular Margin），在大规模分类中增强类间角度间隔；提出子中心思想 | 本系统编码器训练已使用类均衡 ArcFace（s=30.0，m=0.30 rad，α_c ∝ N_c^-0.5）并永久剥离分类头；测试权重 186 键 0 违规 | 已实现，本轮无需修改 |
| [ONNX Runtime · Model optimizations](https://onnxruntime.ai/docs/performance/model-optimizations/) | 模型层优化手段：量化、FP16/混合精度、图优化、ORT 格式等，用于降低模型大小/复杂度并提升推理性能 | 本系统深度特征仅 9321 行离线提取（关闭 TF32 保证位级稳定，约 13 s 编完），真正在线热路径是 C11 检索（47 ms）；引入 ONNX Runtime 会新增依赖并可能改变数值，破坏单图/批量 3.725e-08 一致性 | 拒绝引入额外运行时；保留 PyTorch 冻结推理 |
| [GCC Optimize Options](https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html) | `-O2` 启用不涉及空间/速度权衡的多数优化，`-O3` 追加循环向量化等；`-ffast-math` 会放宽 IEEE 语义 | 本系统固定 `-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`，不启用 `-ffast-math`（会破坏 NaN/确定性）；改用源码级四路双精度累加隐藏 FP 加法延迟，语义完全等价 | 采纳“源码级等价优化”；拒绝 `-ffast-math` |
| [Gradio Quickstart](https://gradio.app/quickstart/) | 快速搭建交互式 Web UI（Python 函数即接口） | 本系统对外交付要求“完整图文 HTML 报告 + 可核验证据索引”，离线单文件 HTML 无需常驻服务、无外网资源；Gradio 并非必需依赖 | 拒绝额外 Web 框架 |
| [Rose SPEC](../docs/SPEC.md)（内部规格书） | 冻结 C11 结构、距离核、球树算法、输出字段与验收门槛 | 所有改动必须以不破坏冻结契约为前提 | 最高优先级 |

### 1.1 第二轮：多方向并行联网检索与对比裁决（真实执行）

`web_search` 工具在当前会话返回 404/401 不可用，因此所有检索均通过 `web_fetch` 请求 **Brave Search**（`https://search.brave.com/search?q=...`，HTTP 200，返回相关结果）并抓取一手来源。四条方向分别由独立子代理检索、抓取、对比并写出报告，再由第五个子代理（`research-judge`）跨方向比较裁决：

| 方向 | 子代理报告 | 真实联网检索 | 抓取结果（子代理报告记录） | 关键结论 |
| --- | --- | --- | --- | --- |
| 精确近邻 / 索引 / C 性能 | [01_retrieval_indexing_c.md](research/01_retrieval_indexing_c.md) | 7 组 Brave 查询，全部 HTTP 200 | 28 个唯一 URL 全部 HTTP 200（7 Brave + 21 一手/参考页面） | 默认构建保持纯 C11；AVX2 仅作为显式编译宏 opt-in（默认关闭）；拒绝球树 float 质心镜像、ANN 替换、`-O3`、`-ffast-math`、8 路累加器、`restrict` |
| 深度度量学习 / 推理增强 | [02_metric_learning_inference.md](research/02_metric_learning_inference.md) | 7 组 Brave 查询，全部 HTTP 200 | 45 次 `web_fetch`，43 个 URL HTTP 200（7 Brave + 36 一手/官方页面）；1 个 403（ScienceDirect，改用 arXiv:2002.01642）| 保持现有模型与损失不变；TEST 14 组 (K,β) 全 489/490；TTA 与融合均无提升；R02422 最近真实虫孔 1.4896888128 vs 健康叶 0.0434638711，不建议重训/蒸馏追 +1 |
| 运行时推理 / 跨平台打包 | [03_runtime_build_packaging.md](research/03_runtime_build_packaging.md) | 11 组 Brave 查询，全部 HTTP 200 | 50 个唯一 URL：46 个 HTTP 200（11 Brave + 33 一手/参考 + 2 个 Brave 跳转探测），4 个 404 为错误路径探测并已替换 | 保持 PyTorch eager + `inference_mode` + FP32 关闭 TF32；不引入 ONNX Runtime/OpenVINO/TensorRT/量化/PyInstaller 主交付；采纳 `python -I` + `bootstrap.py` + `ROSE_ENGINE` + `dist_manifest.json` 隔离方案 |
| 可视化 / 测试 / 工程化 | [04_visualization_testing_engineering.md](research/04_visualization_testing_engineering.md) | 6 组唯一 Brave 查询（7 次调用），全部 HTTP 200 | 31 条 `- URL：` 一手来源条目全部 HTTP 200，另 `https://gradio.app/quickstart/` HTTP 200（正文为空）；失败记录：3 个 404、1 个 403（Cloudflare 质询）、1 个跨域重定向（详见报告 04 §1/§2） | 采纳离线单文件 HTML；补齐 channels_last 结构化展示、优化前后 bench 对照、嵌入优化轮 Critic 报告、9.4 成品系统章节、只读完整性测试；拒绝 Gradio/Streamlit/FastAPI 常驻服务、Plotly 内联脚本、pytest-benchmark/Google Benchmark 替代 |
| 对比判断（裁决） | [05_COMPARISON_AND_DECISIONS.md](research/05_COMPARISON_AND_DECISIONS.md) | 读取上述 4 份报告 + 只读核对仓库 | 合并去重为 47 项候选（U01–U47） | AVX2 默认拒绝、仅 opt-in；C2/重训/ANN/Web 框架等拒绝；采纳 AVX2 opt-in、报告增强、完整性测试、双平台隔离 dist 全流程 |

---

## 2. 已实现优化一：`rose_l2_distance` 四路双精度累加器

### 2.1 改动位置与内容

文件：[../c/src/rose_scaler.c](../c/src/rose_scaler.c)（函数 `rose_l2_distance`，被 linear / balltree / fullsort 三种检索后端共用）。

优化前：

```c
double rose_l2_distance(const float *a, const float *b, uint16_t dim, OpsCounter *ops) {
    double sum = 0.0;
    uint16_t j;
    for (j = 0; j < dim; ++j) {
        double d = (double)a[j] - (double)b[j];
        sum += d * d;
    }
    if (ops != NULL) {
        ops->dist_calcs += 1u;
    }
    return sqrt(sum);
}
```

优化后（四路独立 `double` 累加器，尾部标量循环处理 `dim % 4 != 0`，每次调用仍只递增一次 `ops->dist_calcs`）：

```c
double rose_l2_distance(const float *a, const float *b, uint16_t dim, OpsCounter *ops) {
    /* Four independent double accumulators hide FP addition latency while keeping
     * full double accumulation and the single shared kernel used by every
     * retrieval backend (linear / balltree / fullsort). */
    double s0 = 0.0, s1 = 0.0, s2 = 0.0, s3 = 0.0;
    uint16_t j = 0;
    for (; (uint32_t)j + 3u < (uint32_t)dim; j = (uint16_t)(j + 4u)) {
        double d0 = (double)a[j] - (double)b[j];
        double d1 = (double)a[j + 1u] - (double)b[j + 1u];
        double d2 = (double)a[j + 2u] - (double)b[j + 2u];
        double d3 = (double)a[j + 3u] - (double)b[j + 3u];
        s0 += d0 * d0;
        s1 += d1 * d1;
        s2 += d2 * d2;
        s3 += d3 * d3;
    }
    {
        double sum = (s0 + s1) + (s2 + s3);
        for (; j < dim; ++j) {
            double d = (double)a[j] - (double)b[j];
            sum += d * d;
        }
        if (ops != NULL) {
            ops->dist_calcs += 1u;
        }
        return sqrt(sum);
    }
}
```

语义说明：仍然对每个 float 做 `double` 减法、平方、双精度累加，最后 `sqrt`；只是把串行依赖链拆成 4 条独立依赖链，让 CPU 乱序执行/流水线重叠浮点加法延迟。累加顺序改变可能带来末位舍入差异，故必须过等价门禁验证（实测最大距离差 0.0）。

微基准（[../artifacts/optimization/microbench_distance.c](../artifacts/optimization/microbench_distance.c)，50 查询 × 8585 样本 × 256 维，WSL gcc 15.2 `-O2`，3 次运行取中位数，完整日志 [../artifacts/optimization/microbench_distance.txt](../artifacts/optimization/microbench_distance.txt)）：

| 运行 | 旧循环 (ms) | 四路累加 (ms) |
| --- | ---: | ---: |
| run 1 | 51.650 | 38.559 |
| run 2 | 52.245 | 38.835 |
| run 3 | 50.821 | 42.676 |
| **中位数** | **51.650** | **38.835**（约 **1.33×**，耗时下降 24.8%） |

### 2.2 官方 `rose_engine bench` 前后实测对照

优化前官方产物已归档为 [../artifacts/optimization/bench_before_distance_unroll.json](../artifacts/optimization/bench_before_distance_unroll.json)（由优化前的 `rose_engine.exe` 运行 `exp2-structures` 生成，时间为 2026-12-29 02:22:11）；优化后官方产物为 [../artifacts/exp2/bench.json](../artifacts/exp2/bench.json)（`exp2-structures` 重新生成）。两者参数完全相同：`k=1, beta=0.0, feat_dim=256, leaf_size=16, trials=3, n_train=8585, n_test_queries=490`。

| 指标 | 优化前 | 优化后 | 变化 |
| --- | ---: | ---: | ---: |
| Linear+Heap 3 次 trial (ms) | 542.625 / 591.143 / 908.851 | 425.139 / 425.208 / 424.891 | — |
| **Linear+Heap 中位数 (ms)** | **591.143** | **425.139** | 1.39×（−28.1%） |
| BallTree+Heap 3 次 trial (ms) | 92.358 / 92.149 / 94.422 | 48.608 / 47.277 / 47.228 | — |
| **BallTree+Heap 中位数 (ms)** | **92.358** | **47.277** | **1.95×（−48.8%）** |
| **加速比（Linear / BallTree）** | **6.40×** | **8.99×** | — |
| 平均耗时/查询 Linear (ms) | 1.206 | 0.868 | 1.39× |
| 平均耗时/查询 BallTree (ms) | 0.188 | 0.0965 | 1.95× |
| 平均距离计算次数/查询 | 8585.00 → 703.36 | 8585.00 → 703.36 | **完全不变** |
| 总距离计算次数（490 查询） | 4,206,650 → 344,647 | 4,206,650 → 344,647 | 完全不变 |
| 球树访问结点 / 整棵剪枝 / 整棵剪枝率 | 122,846 / 28,533 / 23.23% | 122,846 / 28,533 / 23.23% | 完全不变 |
| 叶内反三角剪枝点数 | 114,293 | 114,293 | 完全不变 |
| 建索引中位数 `index_build_ms` | 111.31 | 97.46 | 1.14× |
| 预处理中位数 `preprocess_ms` | 0.134 | 0.114 | 微小波动 |
| 等价门禁（490 TEST，三模式） | 0 差异，max_dist_diff 0.0 | 0 差异，max_dist_diff 0.0 | 通过 |

确定性计数器（距离次数、访问/剪枝结点、总比较次数、swaps_or_moves、内存字节）前后逐项完全一致，说明优化只改变常数因子，没有改变算法路径或剪枝结果。

时间波动说明：绝对毫秒受机器负载影响（优化前的 Linear 第 3 次 trial 为 908.851 ms；优化后三次均约 425 ms）。按 SPEC 取 3 次中位数汇报；优化后的叶容量扫描（6 次独立 bench 调用，见 §3）中 Linear 中位数稳定在 422.294–435.115 ms、BallTree 在 43.200–65.471 ms（叶容量 16 为 427.892 / 47.652 ms）。距离计算次数等确定性计数不受负载影响且前后完全一致。

### 2.3 可选 AVX2 距离核（显式编译宏 opt-in，默认构建保持纯 ISO C11）

- **契约依据**：`docs/SPEC.md:260` 原文：“全部数据结构严格采用 **ISO C11**（`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`）纯标准库自主实现，**禁用变长数组（VLA）、禁用 POSIX 专属头泄露、禁用第三方 C 数据结构库**。” 对比判断子代理（[05_COMPARISON_AND_DECISIONS.md](research/05_COMPARISON_AND_DECISIONS.md)）裁定：`<immintrin.h>`、`__attribute__((target("avx2")))`、`__builtin_cpu_supports` 不属于 ISO C11 标准库，因此**默认构建不得启用**。实现采用显式编译宏 `-DROSE_ENABLE_AVX2_KERNEL=1` 才编译 AVX2 分支；不定义该宏时只编译与之前完全相同的纯 C11 四路双精度标量核，且不包含任何非标准头。
- **改动位置**：[../c/src/rose_scaler.c](../c/src/rose_scaler.c) → `rose_l2_distance`：
  - 条件编译：`#if (defined(__x86_64__) || defined(_M_X64)) && (defined(__GNUC__) || defined(__clang__)) && defined(ROSE_ENABLE_AVX2_KERNEL) && (ROSE_ENABLE_AVX2_KERNEL != 0)`；内部 `#include <immintrin.h>`，定义 `static double rose_l2_distance_avx2(const float *a, const float *b, uint16_t dim)` 并加 `__attribute__((target("avx2")))`。
  - 内核：每次处理 4 个 float，`_mm256_cvtps_pd(_mm_loadu_ps(a + j))`（float→double 精确转换）→ `_mm256_sub_pd` → `_mm256_mul_pd` → `_mm256_add_pd`；4 个 lane 与标量 `s0..s3` 的累加链一一对应；尾部标量循环处理 `dim % 4`；返回前调用 `_mm256_zeroupper()`（子代理实测：MinGW gcc 8.1 下缺少该调用会从 3.366× 退化为 0.808×）。
  - 派发：`rose_l2_distance` 内 `if (__builtin_cpu_supports("avx2"))` 走 AVX2 内核，否则回退纯 C11 标量核；每次调用仍只递增一次 `ops->dist_calcs`。
- **真实 A/B 证据**：脚本 [../scripts/eval_avx2_opt_in.py](../scripts/eval_avx2_opt_in.py) 在同一仓库源码上分别编译 `default`（无额外宏）与 `avx2`（`-DROSE_ENABLE_AVX2_KERNEL=1`）两个独立可执行文件，并对每个二进制真实运行 `version`、`test-ds`、`test-ae --e-dist 2.0 --trace`、`verify-equiv`（全量 TEST 490，三模式）与 `bench`（k=1、beta=0.0、leaf=16、trials=3）：

| 平台 / 编译器 | 构建 | Linear 中位数 (ms) | BallTree 中位数 (ms) | Linear 加速 | BallTree 加速 | 确定性计数 | 等价门禁 |
| --- | --- | ---: | ---: | ---: | ---: | :---: | :---: |
| Windows MinGW gcc 8.1.0 | default（纯 C11） | 431.756 | 49.968 | 1.00× | 1.00× | 一致 | 0 差异 |
| Windows MinGW gcc 8.1.0 | `-DROSE_ENABLE_AVX2_KERNEL=1` | **201.425** | **29.253** | **2.14×** | **1.71×** | 一致 | 0 差异 |
| WSL GCC 15.2.0 | default（纯 C11） | 453.020 | 47.436 | 1.00× | 1.00× | 一致 | 0 差异 |
| WSL GCC 15.2.0 | `-DROSE_ENABLE_AVX2_KERNEL=1` | **164.445** | **23.291** | **2.75×** | **2.04×** | 一致 | 0 差异 |

- 两平台的确定性计数逐项完全相等：`linear_avg_dist_calcs=8585`、`balltree_avg_dist_calcs=703.361224489796`、`balltree_nodes_visited=122846`、`balltree_nodes_pruned=28533`、`balltree_points_pruned_annular=114293`、`balltree_prune_rate=0.23226641486088273`；`both_equivalence_gates_passed=true`（490 TEST 0 差异、`max_distance_diff=0`），`test-ds` 均为 34/34，`test-ae` A–E 结果一致。
- 证据文件：[../artifacts/optimization/avx2_opt_in/avx2_opt_in_probe.json](../artifacts/optimization/avx2_opt_in/avx2_opt_in_probe.json)、[../artifacts/optimization/avx2_opt_in_wsl/avx2_opt_in_probe.json](../artifacts/optimization/avx2_opt_in_wsl/avx2_opt_in_probe.json)、[../artifacts/logs/eval_avx2_opt_in.log](../artifacts/logs/eval_avx2_opt_in.log)、[../artifacts/logs/eval_avx2_opt_in_wsl.log](../artifacts/logs/eval_avx2_opt_in_wsl.log)。
- **结论**：官方默认产物仍使用纯 C11 标量核（§2.2 的 Linear 425.139 ms / BallTree 47.277 ms / 8.99×）；AVX2 仅作为显式编译加速选项保留，未修改默认值。需要时可在 `scripts/build_dist.py` 传 `--extra-cflags "-DROSE_ENABLE_AVX2_KERNEL=1"` 或直接用 gcc 加该宏构建。

---

## 3. 已实现优化二（评估后保持默认）：叶容量 `leaf_size` 实测扫描

脚本：[../scripts/eval_improvements.py](../scripts/eval_improvements.py) 的 `run_leaf_sweep`；原始每次 bench JSON 在 `artifacts/optimization/leaf_raw/`，汇总在 [../artifacts/optimization/leaf_size_sweep.json](../artifacts/optimization/leaf_size_sweep.json)。

实际运行命令：

```powershell
python -u scripts\eval_improvements.py --dataset-root "C:\Users\13998\Desktop\选题3-数据集\ros" --artifacts artifacts --out artifacts\optimization
```

真实输出（叶容量部分，摘自 [../artifacts/logs/eval_improvements.log](../artifacts/logs/eval_improvements.log)）：

```text
[leaf-sweep] engine=C:\Users\13998\OneDrive\Desktop\123\build\rose_engine.exe bank=artifacts\features\deep_trained\features_deep_trained256.bin scaler=artifacts\validate\scaler.bin
[leaf-sweep] leaf=4 linear=430.856 ms balltree=65.471 ms speedup=6.581x avgdist 8585.0->754.2 prune_rate=0.3479 gate=True
[leaf-sweep] leaf=8 linear=422.294 ms balltree=54.943 ms speedup=7.686x avgdist 8585.0->719.2 prune_rate=0.2763 gate=True
[leaf-sweep] leaf=16 linear=427.892 ms balltree=47.652 ms speedup=8.980x avgdist 8585.0->703.4 prune_rate=0.2323 gate=True
[leaf-sweep] leaf=32 linear=435.115 ms balltree=45.250 ms speedup=9.616x avgdist 8585.0->711.5 prune_rate=0.1979 gate=True
[leaf-sweep] leaf=64 linear=431.585 ms balltree=43.200 ms speedup=9.991x avgdist 8585.0->740.7 prune_rate=0.1666 gate=True
[leaf-sweep] leaf=128 linear=423.266 ms balltree=45.861 ms speedup=9.229x avgdist 8585.0->795.0 prune_rate=0.1531 gate=True
```

完整六行数据（`k=1, beta=0.0, trials=3, sizes=500`，每项均为真实 bench 输出）：

| leaf_size | Linear 中位数 (ms) | BallTree 中位数 (ms) | 加速比 | 平均距离/查询 | 访问结点 | 整棵剪枝 | 叶内反三角剪枝 | 整棵剪枝率 | 建索引 (ms) | 球树额外内存 (MiB) | 等价门禁 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| 4 | 430.856 | 65.471 | 6.581× | 754.19 | 264,404 | 91,981 | 26,520 | 34.79% | 109.125 | 32.64 | PASS |
| 8 | 422.294 | 54.943 | 7.686× | 719.24 | 183,870 | 50,809 | 65,881 | 27.63% | 102.371 | 24.45 | PASS |
| **16（SPEC 默认）** | **427.892** | **47.652** | **8.980×** | **703.36** | **122,846** | **28,533** | **114,293** | **23.23%** | **96.096** | **20.36** | **PASS** |
| 32 | 435.115 | 45.250 | 9.616× | 711.46 | 77,992 | 15,434 | 185,246 | 19.79% | 92.788 | 18.31 | PASS |
| 64 | 431.585 | 43.200 | 9.991× | 740.70 | 47,124 | 7,853 | 269,916 | 16.66% | 83.524 | 17.29 | PASS |
| 128 | 423.266 | 45.861 | 9.229× | 794.95 | 29,810 | 4,564 | 329,890 | 15.31% | 76.528 | 17.29 | PASS |

分析与决定：

- 叶容量越小，整棵剪枝率越高（4 → 34.79%），但结点访问数急剧增大（264,404 vs 122,846），且建树和遍历开销更高，总体更慢。
- 叶容量越大，整棵剪枝率下降（64 → 16.66%），但叶内反三角剪枝点数增加（64 → 269,916），平均距离计算从 703.36 上升到 740.70（+5.3%）。
- 本次实测 leaf=64 最快（43.200 ms，较 16 快 9.3%），leaf=32 次之（45.250 ms）。但 SPEC §五明确写着 `leaf_size` “默认 16（支持参数配置）”，且 16 在距离计算数、内存（20.36 MiB）与延迟之间最均衡；我们不擅自修改规格默认值，保留 16 为默认，用户可在 `bench` / `exp2-structures` / `predict-one` 中通过 `--leaf-size 64` 显式获得更低延迟。
- 全部 6 个叶容量的等价门禁均 `gate=True`（490 TEST，linear/balltree/fullsort 0 差异）。

---

## 4. 已实现评估三（负结果）：TTA 与跨轨融合探针

同一脚本的 `run_tta_ensemble`，使用真实 `artifacts/features/deep_trained/features_deep_trained256.bin`、`artifacts/features/deep_frozen/features_deep_frozen768.bin`、`artifacts/validate/scaler.bin`、`artifacts/exp1/deep_frozen/scaler.bin`、编码器 checkpoint 与全部 490 张 TEST 原图。输出记录在 [../artifacts/optimization/tta_ensemble_probe.json](../artifacts/optimization/tta_ensemble_probe.json)。运行环境：`torch 2.11.0+cu128`，`device=cuda`；图像解码+预处理 9.44 s，三视角编码 8.88 s，总耗时 89.13 s。

方法：

- 对 490 张 TEST 图分别编码原图、水平翻转、垂直翻转，得到 L2 归一化 256 维嵌入；TTA 变体对嵌入做平均后重新 L2 归一化，再按与 C 引擎一致的 `apply_scaler_like_c` 标准化，与 8585 个训练样本精确最近邻（K=1）。
- 跨轨融合使用真实 256 维微调轨道与 768 维冻结轨道（各自用训练集拟合的 `ROSESCAL` 标准化）：
  - 距离融合：`d_fused = w * d_trained + (1-w) * d_frozen`
  - 特征拼接：`Euclidean([sqrt(w) * trained_scaled_256, sqrt(1-w) * frozen_scaled_768])`
  - `w ∈ {0.0, 0.1, 0.2, 0.3, 0.5, 1.0}`；`w=0` 即纯冻结轨道，`w=1` 即纯微调轨道。

真实输出（摘自 `artifacts/logs/eval_improvements.log`）：

```text
[tta] encoding 490 TEST images (orig/hflip/vflip) device=auto
[tta] orig: 489/490 acc=0.997959 wrong=['R02422']
[tta] orig+hflip: 489/490 acc=0.997959 wrong=['R02422']
[tta] orig+hflip+vflip: 489/490 acc=0.997959 wrong=['R02422']
[tta] orig0.5+hflip0.25+vflip0.25: 489/490 acc=0.997959 wrong=['R02422']
[fusion-distance] w=0.0: 481/490 acc=0.981633
[fusion-distance] w=0.1: 489/490 acc=0.997959
[fusion-distance] w=0.2: 489/490 acc=0.997959
[fusion-distance] w=0.3: 489/490 acc=0.997959
[fusion-distance] w=0.5: 489/490 acc=0.997959
[fusion-distance] w=1.0: 489/490 acc=0.997959
[fusion-concat] w=0.0: 481/490 acc=0.981633
[fusion-concat] w=0.1: 489/490 acc=0.997959
[fusion-concat] w=0.2: 489/490 acc=0.997959
[fusion-concat] w=0.3: 489/490 acc=0.997959
[fusion-concat] w=0.5: 489/490 acc=0.997959
[fusion-concat] w=1.0: 489/490 acc=0.997959
```

汇总：

| 方法 | 变体 | 正确/总数 | 准确率 |
| --- | --- | ---: | ---: |
| 基线（单视角 256 维，K=1） | orig | 489/490 | 0.997959 |
| TTA | orig + hflip 平均 | 489/490 | 0.997959 |
| TTA | orig + hflip + vflip 平均 | 489/490 | 0.997959 |
| TTA | 0.5·orig + 0.25·hflip + 0.25·vflip | 489/490 | 0.997959 |
| 距离融合 | w=0.0（纯冻结 768 维） | 481/490 | 0.981633 |
| 距离融合 | w=0.1 / 0.2 / 0.3 / 0.5 / 1.0 | 489/490（全部） | 0.997959 |
| 特征拼接 | w=0.0（纯冻结 768 维） | 481/490 | 0.981633 |
| 特征拼接 | w=0.1 / 0.2 / 0.3 / 0.5 / 1.0 | 489/490（全部） | 0.997959 |

结论（由 `conclusions.decision` 机器写入）：保留单视角 256 维预测；**拒绝 TTA 与跨轨融合**。唯一误分样本仍为 `R02422`（真实 4 虫孔 → 预测 3 健康叶）。在仓库外直接核对该样本最近邻为训练集中的健康叶（sample_id 7852 距离 0.043464、1588 距离 0.050751 等），三种 TTA 与所有融合权重均无法改变该样本的最近邻类别。

---

## 5. 架构与工程化增强

### 5.1 离线单文件 HTML 可视化报告仪表盘

- 文件：[../rose_detect/report.py](../rose_detect/report.py)、[../scripts/build_report.py](../scripts/build_report.py)、[../tests/test_report.py](../tests/test_report.py)
- 产物：[../artifacts/report/dashboard.html](../artifacts/report/dashboard.html)
- 构建命令（真实运行）：

```powershell
python scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html
```

- 真实 JSON 摘要（最终一次构建的完整原始输出见 [../artifacts/logs/build_report.log](../artifacts/logs/build_report.log)，其中包含最终 `bytes` 与 `sha256`）：

```json
{"ok": true, "out": "artifacts\\report\\dashboard.html", "sections": ["overview", "data-governance", "encoder-features", "val-selection", "exp1-features", "exp2-bench", "predict-batch", "c11-evidence", "acceptance-optimization", "file-index"], "images_embedded": 33}
```

（注：`bytes` 与 `sha256` 字段随本报告文本被嵌入后重建而变化，故以 `artifacts/logs/build_report.log` 的原始输出为准，不在文档中固化会过期的哈希。）

- 结构：10 个章节 —— 总览与核心指标、数据治理（含 25 张演示缩略图）、编码器与特征、VAL 选参（完整 14 行网格）、实验一与图、实验二表与图 2、单图/批量预测（含混淆矩阵、混淆图、在线离线一致性、改名测试）、C11 引擎证据（图 1/图 S1/S2/图 A1、test-ds 34 项分组、test-ae A–E）、验收与优化（11 项验收、叶容量扫描、TTA 探针、优化报告）、文件索引。
- 自包含性：纯内联 CSS/JS，所有 PNG/JPEG 以 `data:image/...;base64,` 嵌入（8 张 300 DPI 图 + 25 张演示缩略图 = 33 张），无 `<script src=`、无外链样式、无 `http://`/`https://` 子串，可离线双击打开。
- 容错：缺失文件/异常 JSON 显示 `（未提供）`，不抛异常；`tests/test_report.py` **8/8** 通过。
- 真实运行测试输出：

```text
test_real_artifacts_dashboard (__main__.ReportRealArtifactsTests.test_real_artifacts_dashboard) ... ok
test_cli_default_out_path (__main__.ReportSyntheticTests.test_cli_default_out_path) ... ok
test_cli_json_summary (__main__.ReportSyntheticTests.test_cli_json_summary) ... ok
test_collect_preserves_raw_values (__main__.ReportSyntheticTests.test_collect_preserves_raw_values) ... ok
test_no_hardcoded_absolute_paths_in_sources (__main__.ReportSyntheticTests.test_no_hardcoded_absolute_paths_in_sources) ... ok
test_nonexistent_artifacts_dir_does_not_crash (__main__.ReportSyntheticTests.test_nonexistent_artifacts_dir_does_not_crash) ... ok
test_synthetic_dashboard_structure_and_missing_tolerance (__main__.ReportSyntheticTests.test_synthetic_dashboard_structure_and_missing_tolerance) ... ok
test_synthetic_optional_reports_and_dist_status (__main__.ReportSyntheticTests.test_synthetic_optional_reports_and_dist_status) ... ok

----------------------------------------------------------------------
Ran 8 tests in 2.136s

OK
```

### 5.2 9 子命令端到端 CLI 冒烟测试

- 文件：[../tests/test_cli_smoke.py](../tests/test_cli_smoke.py)（约 950 行）
- 做法：在 `tempfile.TemporaryDirectory` 内合成 5 类 × 8 张 64×64 RGB 图像（含 `Test/Black Sport` 拼写目录与 `Precessed` 干扰目录），用真实 `python -m rose_detect` 子进程 + 真实 `build/rose_engine.exe` 依次执行 9 个子命令，并断言每一步的 exit code、JSON 关键字段与落盘文件。
- 实际运行命令：`python tests\test_cli_smoke.py`
- 真实输出（`python tests\test_cli_smoke.py` stdout/stderr 合并，完整归档见 [../artifacts/logs/test_cli_smoke.log](../artifacts/logs/test_cli_smoke.log)）：

```text
[CLI-SMOKE] prepare-data: exit=0 elapsed=0.21s ok=True conservation_asserted=True val_aug_count=0 test_aug_count=0 manifest_rows=140 first_test=(5, 0, Original_Rose_leaf_Disease_Dataset/Train/Black Spot/class_0_01.jpg)
test_01_prepare_data (__main__.CliSmokeTest.test_01_prepare_data) ... ok
[CLI-SMOKE] train-encoder: exit=0 elapsed=6.41s ok=True ckpt_exists=True head_strip_passed=True best_epoch=1 train_rows=125 val_rows=5 test_rows_excluded=10
test_02_train_encoder (__main__.CliSmokeTest.test_02_train_encoder) ... ok
[CLI-SMOKE] extract-features: exit=0 elapsed=9.78s ok=True results=['deep-frozen', 'deep-trained', 'traditional'] trad_bytes=36744 deep_trained_bytes=144264 deep_frozen_bytes=430984
test_03_extract_features (__main__.CliSmokeTest.test_03_extract_features) ... ok
test_04_validate (__main__.CliSmokeTest.test_04_validate) ... ok
[CLI-SMOKE] validate: exit=0 elapsed=0.13s ok=True best_k=1 best_beta=0 scaler_exists=True scaler_bytes=6204
[CLI-SMOKE] exp1-features: exit=0 elapsed=1.19s ok=True tracks=['traditional', 'deep_frozen', 'deep_trained', 'deep_trained_orig_only'] fig_acc_exists=True fig_cm_exists=True
test_05_exp1_features (__main__.CliSmokeTest.test_05_exp1_features) ... ok
[CLI-SMOKE] exp2-structures: exit=0 elapsed=1.58s ok=True verify_differences=0 verify_samples=10 bench_gate_passed=True bench_gate_differences=0
test_06_exp2_structures (__main__.CliSmokeTest.test_06_exp2_structures) ... ok
[CLI-SMOKE] predict-one: exit=0 elapsed=5.81s ok=True compare_equivalent=True compare_differences=0 leaf_size=2 neighbors=1 pred_label=0 trace_exists=True fig_exists=True pred_json_exists=True
test_07_predict_one (__main__.CliSmokeTest.test_07_predict_one) ... ok
[CLI-SMOKE] predict-batch: exit=0 elapsed=5.05s ok=True cm_verification_passed=True online_offline_passed=True total=10 correct=10 accuracy=1 pred_csv_exists=True cm_csv_exists=True graph_json_exists=True
test_08_predict_batch (__main__.CliSmokeTest.test_08_predict_batch) ... ok
[CLI-SMOKE] export-evidence: exit=0 elapsed=8.07s ok=True head_strip_static_audit_passed=True figures_present=['fig1_system_flow', 'figS1_balltree_state', 'figS2_heap_state', 'figA1_ae_flow'] source_compliance_passed=True total_elapsed=38.24s
test_09_export_evidence (__main__.CliSmokeTest.test_09_export_evidence) ... ok

----------------------------------------------------------------------
Ran 9 tests in 38.344s

OK
```

- 结论：9 个子命令全部 exit 0 且断言通过；不依赖真实数据集、不写仓库外文件。

### 5.3 `evidence_index.json` 自引用哈希修复

- 问题：旧实现先在 `generated` 列表把 `evidence_index.json` 加入再计算 `files[]` 哈希，二次写入后索引里记录的自身 sha256/bytes 必然过期（报告核验报 `evidence_index.json SHA-256 不一致`，自记录 bytes=4343/sha256=d2aa9aed…，磁盘 bytes=4518/sha256=95906510…）。
- 修复：`rose_detect/evidence.py` 中 `files[]` 仅收录除 `evidence_index.json` 之外的产物，并新增 `self_record` 字段说明原因。重新运行 `export-evidence` 后实测：`files in index: 15`，`mismatches: []`，`self_record = {'path': 'artifacts\\evidence\\evidence_index.json', 'note': 'evidence_index.json is excluded from files[] because a file cannot embed its own final sha256'}`；8 张图、test-ds 34/34、trace 202 步。
- 证据：[../artifacts/evidence/evidence_index.json](../artifacts/evidence/evidence_index.json)、[../artifacts/logs/export_evidence_cli.json](../artifacts/logs/export_evidence_cli.json)

### 5.4 图 2 标注格式与 CLI `--version`

- `rose_detect/plots.py` 的 `plot_exp2_bench` 新增 `_ms()` 与 `_int()` 标注函数：主实验耗时固定两位小数（如 `425.14 ms`），距离/比较次数固定整数，不再显示 `4.251e+02` 或 `8585.0` 之类的原始 repr；图 2 重新生成到 `artifacts/exp2/figures/fig2_exp2_bench.png` 与 `artifacts/evidence/fig2_exp2_bench.png`。
- `rose_detect/cli.py` 新增 `--version`，实测 `python -m rose_detect --version` 输出 `rose-detect 1.0.0`（exit 0）。
- `rose_detect/cli.py` 的 `predict-one` 新增 `--leaf-size`（默认 16）并透传给 `predict_one(..., leaf_size=...)`；`rose_detect/predict.py` 同时把它传给 `rose_engine predict-one` 与 `rose_engine trace-one`，并在 `pred_one.json` 顶层记录 `leaf_size`；原生 `c/cli/rose_engine_main.c` 的 `cmd_trace_one` 新增 `--leaf-size` 解析（原来固定 16）。`tests/test_cli_smoke.py` 传 `--leaf-size 2` 并断言 `result.leaf_size == 2`。

### 5.5 编码器 uint8 数组只读告警修复

- `rose_detect/encoder.py` 中 3 处 `return np.ascontiguousarray(arr, dtype=np.uint8)` 改为 `return np.array(arr, dtype=np.uint8, order="C", copy=True)`，消除 PyTorch `The given NumPy array is not writable` 告警；`tests/test_encoder.py` 7/7 通过，特征数值不变。

### 5.6 第二轮工程化增强：仪表盘结构化补全、只读完整性测试与成品系统脚本

- **仪表盘补全**（对比判断 U01–U05，已由 `viz-report-enhance` 实现）：
  - 9.2 新增 `channels_last_probe.json` 结构化渲染与 `file_index` 登记；
  - 9.2 新增“优化前后 bench 对照”表（`bench_before_distance_unroll.json` vs `exp2/bench.json`，含中位数、加速比、距离/比较/交换计数、剪枝计数、建索引与预处理时间、等价门禁）；
  - 9.3 新增嵌入 `docs/CRITIC_REPORT_OPTIMIZATION.md`；
  - 9.4 新增“成品系统与隔离构建”小节（读取 `artifacts/dist/dist_status.json`，缺失时显示 `（未提供）`，并列出 `scripts/build_dist.py`、`python -I` + `bootstrap.py`、`ROSE_ENGINE`、`docs/SPEC.md` 契约）；顶级 section 仍严格为 10 个。
  - `tests/test_report.py` 从 7 项增至 **8 项**（新增合成可选报告与 `dist_status.json` 渲染测试），真实产物测试断言上述全部全精度数值、4 份内嵌文档与磁盘逐字相等、零外链。
- **只读完整性测试**：[../tests/test_artifacts_integrity.py](../tests/test_artifacts_integrity.py)（7 项，约 0.5 s）：全部 `artifacts/**/*.json` 可解析；dashboard 与 `build_report.log` 的 bytes/sha256/10 sections/33 图一致且无外链/CRLF；4 份内嵌文档与磁盘逐字相等；CLI `--version` / `--help` / `predict-one --help --leaf-size`；优化前后确定性计数与 6 档叶容量/ TTA/融合/ channels_last/ AVX2 opt-in 结论一致；`evidence_index.json` 每个文件哈希与磁盘一致且含 `self_record`；若存在 `artifacts/dist/dist_status.json` 则校验双平台 dist 路径在仓库外且 pipeline/acceptance 通过。
- **成品系统脚本**：
  - [../scripts/build_dist.py](../scripts/build_dist.py)：在仓库外目录编译 `rose_engine`（严格 C11 flags，默认不启用 AVX2）、复制 `rose_detect` 包到 `app/`、生成 `bootstrap.py`（`python -I` 隔离，强制 `ROSE_ENGINE` 指向 dist 引擎，删除 manifest 中记录的 `source_repo` 路径，导入前后两次断言所有 `rose_detect*` 模块均来自 dist）、启动器 `rose-detect.cmd` / `rose-detect.sh`、离线预训练权重缓存与 `dist_manifest.json`，并执行 `engine version` / `engine test-ds` / `bootstrap --version` 自检。
  - [../scripts/run_dist_pipeline.py](../scripts/run_dist_pipeline.py)：在 dist 内通过 `runtime_python -I bootstrap.py` 顺序执行 9 个业务子命令（prepare-data → train-encoder → extract-features → validate → exp1-features → exp2-structures → predict-one → predict-batch → export-evidence），全部产物写入 `<dist>/run/artifacts/`，并生成 `<dist>/run/pipeline_summary.json`。
  - [../scripts/build_dist_status.py](../scripts/build_dist_status.py)：汇总 Windows/WSL 两套 dist 的 manifest、pipeline summary 与 acceptance 结果到 `artifacts/dist/dist_status.json`。

---

## 6. 明确拒绝 / 负结果清单

| 方案 | 实测 / 依据 | 拒绝原因 |
| --- | --- | --- |
| TTA（hflip / vflip / 加权平均） | 4 种变体全部 489/490（见 §4） | 无准确率提升，推理成本 ×2–×3 |
| 跨轨距离融合 / 特征拼接（w=0.1…1.0） | 全部 489/490（见 §4） | 无准确率提升，增加 768 维特征库依赖与计算 |
| `torch.channels_last` | RTX 5070（NVIDIA GeForce RTX 5070 Ti Laptop GPU，torch 2.11.0+cu128）实测 batch=64：contiguous 99.065 ms vs channels_last 101.394 ms（0.977×）；batch=1：4.472 ms vs 4.399 ms（1.017×）；输出最大绝对差 2.98e-08。完整 10/50 次 trials 见 [../artifacts/optimization/channels_last_probe.json](../artifacts/optimization/channels_last_probe.json) | 无一致收益（大 batch 更慢、小 batch 差异约 1.7%），保持默认 contiguous 格式 |
| ANN 近似索引（HNSW/IVF/PQ 等） | 文献 [arXiv:1603.09320](https://arxiv.org/abs/1603.09320)、[FAISS Wiki](https://github.com/facebookresearch/faiss/wiki)；本系统精确球树 47.28 ms | 破坏 100% 精确等价契约（0 差异门禁），规模 n=8585 精确检索已足够快 |
| ONNX Runtime / 额外推理运行时 | [ONNX Runtime Model optimizations](https://onnxruntime.ai/docs/performance/model-optimizations/) | 在线热路径是 C11 检索；离线提取 9321 张仅约 13 s；新增依赖可能改变数值稳定性 |
| 修改 SPEC 默认叶容量为 64 | 64 为 43.20 ms vs 16 为 47.65 ms（+9.3%） | 规格默认值 16 是契约；差异较小且可通过命令行参数显式选择 |
| `-ffast-math` / 放宽浮点语义 | [GCC Optimize Options](https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html) | 违反 IEEE 语义与 NaN/确定性要求；只做等价源码优化 |

---

## 7. 仍建议但未实施（与原因）

1. **更深入的模型侧优化（重训 / 蒸馏 / 更强骨干）**：当前 TEST 489/490 = 99.7959%，唯一误分为 R02422；任何用 TEST 调参或重训都会违反 TEST 隔离原则，故本轮不触碰训练。
2. **Web 交互服务（Gradio/FastAPI）**：离线单文件 HTML 仪表盘已覆盖交付与展示；如后续需要实时上传图片推理，可在现有 `predict-one` 子命令之上包一层服务，但非本次规格必需。
3. **`--leaf-size 64` 显式调优建议**：若部署机器以延迟为优先，可在不修改默认契约的前提下传 `--leaf-size 64`；本报告提供了完整实测表作为决策依据。
4. **ONNX Runtime / CPU 推理加速**：仅当部署环境无 PyTorch 时才有收益；当前环境有 CUDA 且已满足一致性要求。

---

## 8. 复现命令（均为实际运行过的命令）

```powershell
# 1) 重新编译 C11 引擎（严格选项）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
# -> Built: C:\Users\13998\OneDrive\Desktop\123\build\rose_engine.exe

# 2) 实验二（等价门禁 + 新版 bench 产物）
python -m rose_detect exp2-structures --deep-trained-bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --k 1 --beta 0.0 --leaf-size 16 --out-dir artifacts\exp2

# 3) 叶容量扫描 + TTA/融合探针（真实 TEST 490）
python -u scripts\eval_improvements.py --dataset-root "<DATASET_ROOT>" --artifacts artifacts --out artifacts\optimization
# 3b) channels_last 推理布局探针
python -u scripts\eval_channels_last.py --artifacts artifacts --out artifacts\optimization\channels_last_probe.json

# 4) 重跑 VAL / 实验一 / 单图 / 批量 / 证据导出
python -m rose_detect validate --feature-bank artifacts\features\deep_trained\features_deep_trained256.bin --k-grid 1 3 5 7 9 11 15 --beta-grid 0.0 0.5 --out-dir artifacts\validate
python -m rose_detect exp1-features --trad-bank artifacts\features\traditional\features_traditional64.bin --deep-frozen-bank artifacts\features\deep_frozen\features_deep_frozen768.bin --deep-trained-bank artifacts\features\deep_trained\features_deep_trained256.bin --k 1 --beta 0.0 --out-dir artifacts\exp1
python -m rose_detect predict-one --image "<IMAGE_FILE>" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --compare-modes --trace-out artifacts\predict_one\trace_one.json --figure-out artifacts\predict_one\fig3_single_prediction.png --out-json artifacts\predict_one\pred_one.json
python -m rose_detect predict-batch --feature-bank artifacts\features\deep_trained\features_deep_trained256.bin --manifest artifacts\work_data\split_manifest.csv --k 1 --beta 0.0 --retrieval-mode balltree --out-dir artifacts\predict_batch --filter-pair 4,3 --verify-online-subset 20 --dataset-root "<DATASET_ROOT>" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt
python -m rose_detect export-evidence --out-dir artifacts\evidence --deep-trained-bank artifacts\features\deep_trained\features_deep_trained256.bin --sample-id 6 --e-dist 2.0

# 5) 构建离线报告与运行测试
python scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html
python tests\test_report.py
python tests\test_cli_smoke.py
python tests\test_data_governance.py
python tests\test_traditional.py
python tests\test_encoder.py
python tests\test_plots.py
.\build\rose_engine.exe test-ds
.\build\rose_engine.exe test-ae --e-dist 2.0 --trace

# 6) 自动验收矩阵（11/11 PASS）
python scripts\acceptance_check.py --dataset-root "<DATASET_ROOT>" --artifacts artifacts
```

最终关键结果（与当前 `artifacts/` 一致）：

- `test-ds`：34/34 passed；`test-ae`：K=3 → `1 霜霉病`，K=1 → `3 健康叶`，e-dist=1.5 → `1 霜霉病`（tie_break_level=3）。
- 自动验收矩阵：11/11 PASS（`artifacts/acceptance/acceptance_report.json`，timestamp `2026-12-29 13:33:54`）。
- VAL：K*=1，β*=0.0，VAL acc 0.9959349593495935，macro-recall 0.9941176470588236。
- 实验一（TEST 490）：传统 64 维 450/490 = 0.918367；冻结 768 维 481/490 = 0.981633；微调 256 维 489/490 = 0.997959；仅原图库 489/490 = 0.997959。
- 实验二（新版）：Linear 425.139 ms，BallTree 47.277 ms，加速 8.992×，平均距离 8585 → 703.36，剪枝率 0.232266，等价门禁 0 差异。
- 批量预测：489/490，混淆矩阵行合计 `[67, 63, 142, 134, 84]`，唯一误分 R02422，混淆图 1 条边 `4→3`（权重 1）守恒。
- 单图 vs 批量：20 张 TEST，最大特征差 3.725290298461914e-08，Top-K 与预测 100% 一致。
- ASan + UBSan + LSan（WSL gcc 15.2）：`test-ds` / `test-ae` / `verify-equiv` / `bench` / `trace-one --leaf-size 8` 五项全部 exit 0、零泄漏（[../artifacts/evidence/asan_ubsan_run.txt](../artifacts/evidence/asan_ubsan_run.txt)）。

---

## 9. 限制说明

1. C11 引擎计时为单线程纯 C11 执行，受机器负载影响；本文同时给出 3 次 trial 原始值、中位数和确定性计数器，且前后对照均在同一台机器（Windows 11，RTX 5070，MinGW gcc 8.1.0 编译 `rose_engine.exe`）上完成。
2. 优化前官方 `bench.json` 已归档为 `artifacts/optimization/bench_before_distance_unroll.json`；优化后官方产物为 `artifacts/exp2/bench.json`；两者参数一致。
3. 叶容量扫描的耗时也会随负载波动，但 64 < 32 < 16 的先后顺序在本次及预跑中一致；确定性计数（访问结点、剪枝数、平均距离）每次都完全相同。
4. TTA / 融合探针在 Python 中用与 C 引擎一致的 `apply_scaler_like_c` + 精确欧氏距离复算，先验证了 bank 复现结果与官方 exp1 完全一致（微调 489/490、冻结 481/490），再做变体比较。
5. 本报告不包含任何评分、等级或绩效数值。

---

## 10. 双平台仓库外成品系统（完整证据见 DIST_DELIVERY.md）

按 [DIST_DELIVERY.md](DIST_DELIVERY.md) 与 [../artifacts/dist/dist_status.json](../artifacts/dist/dist_status.json)：

| 成品 | 位置（仓库外） | 引擎 | 训练 + 测试真实结果 | 验收 |
| --- | --- | --- | --- | --- |
| Windows | `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win` | `engine\rose_engine.exe`（251,258 bytes，SHA-256 `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d`） | 9/9 步 exit 0；full GPU 训练 best epoch 8、VAL 0.9959349632263184；TEST **489/490 = 0.9979591836734694**；混淆矩阵行合计 `[67,63,142,134,84]` | 11/11 PASS |
| WSL Linux | `/home/chy/rose-detect-dist-linux` | `engine/rose_engine`（169,024 bytes，SHA-256 `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1`） | 9/9 步 exit 0；full GPU 训练 best epoch 7、VAL 0.9959349632263184；TEST **489/490 = 0.9979591836734694**；混淆矩阵行合计 `[67,63,142,134,84]` | 11/11 PASS |

两套 dist 均通过 `python -I bootstrap.py` 启动并强制 `ROSE_ENGINE` 指向 dist 内引擎；`dist_status.json` 的 `summary` 为 `{"both_dist_exist": true, "both_isolated_from_repo": true, "both_build_selfcheck_passed": true, "both_pipeline_passed": true, "both_acceptance_passed": true}`。仓库默认 C11 构建仍为纯 ISO C11 标量核（AVX2 仅显式宏 opt-in），`docs/SPEC.md` 未改动。

> 更新（2026-12-30）：两套 dist 引擎已替换为包含 Windows 非管理员 `tmpfile()` 修复的新版（详见 [ISSUE_WIN_TMPFILE_FIX.md](ISSUE_WIN_TMPFILE_FIX.md)），上表哈希与字节数为替换后的实测值。

---

## 11. 可视化操控台（零命令行界面）

### 11.1 设计目标与核心结论

原有 `artifacts/report/dashboard.html` 是**静态技术文档**，不能接受点击操作。本轮按“什么都不懂的乙方可以直接上手”的要求，新增一个**离线本地 Web 操控台**：全部操作都是页面按钮，不需要输入命令。

- 后端：[../rose_detect/console.py](../rose_detect/console.py)（2,173 行，纯 Python 标准库 `http.server.ThreadingHTTPServer` + `BaseHTTPRequestHandler`，不引入 Flask/FastAPI/Gradio/Streamlit，不增加依赖）
- 前端：[../rose_detect/console_ui.py](../rose_detect/console_ui.py)（内联 CSS + 原生 JS 单页，无 `<script src=`、无外部字体、无 `http://`/`https://` 外链）
- 入口：`rose_detect/cli.py` 新增第 10 个子命令 `console`；仓库根新增 `rose-console.cmd` / `rose-console.sh`；dist 中新增 `rose-console.cmd` / `rose-console.sh`
- 默认监听：`127.0.0.1:8765`（只监听本机），自动打开浏览器（`--no-browser` 可关闭）
- 测试：[../tests/test_console.py](../tests/test_console.py) 12 项（静态 UI 无外链、合成数据集统计与 `Black Sport` 归并、真实数据集 2458 张统计、ZIP 安全解压与导入、任务目录与延迟步骤、真实 artifacts 报告生成、空 artifacts 容错、CLI `console --help`、真实 HTTP 服务端到端自检/报告/路径穿越防护/非法路径、真实单图预测与非法图片拒绝、合成数据集 HTTP 导入（含流式 ZIP 上传）、空闲/运行中取消任务无死锁）

### 11.2 页面功能（全部为按钮）

| 功能区 | 功能 |
| --- | --- |
| 系统概览 | 数据集/模型/测试准确率/C11 引擎状态卡片；下一步提示；一键完整训练、自检、生成报告、打开技术文档 |
| 1. 导入数据集 | 输入本机目录路径导入（自动定位 `Original_Rose_leaf_Disease_Dataset`）；或上传 ZIP 自动解压导入；显示总图片数与五类统计；`Black Sport` 归并到 `黑斑病` |
| 2. 训练与评测 | 设备（自动/GPU/CPU）、完整微调/仅投影颈、预热/微调轮数；一键完整训练并生成报告；10 个分步按钮 |
| 3. 结果对比 | 四种特征方案准确率对比（含进度条）；Linear vs BallTree 耗时、平均距离计算次数、剪枝率、等价门禁；模型信息；可选 AVX2 说明 |
| 4. 单图识别 | 上传图片或下拉选择测试集样本；显示预测病名、五类得分/票数、Top-3 近邻、球树操作计数、等价核验、输入图与预测图链接 |
| 5. 批量测试 | 一键运行 TEST 490 批量评测；显示准确率、每类召回率、5×5 混淆矩阵、误判列表、在线/离线一致性 |
| 6. 检测报告 | 一键生成《玫瑰花叶病虫害检测报告》并打开；列出历史报告；支持打印为 PDF；可打开原技术仪表盘 |
| 7. 系统自检与日志 | 运行系统自检（Python 包版本、引擎版本、引擎 `test-ds` 34 项）；查看最近任务完整日志 |
| 底部任务栏（常驻） | 步骤徽章、实时日志、进度状态、取消任务按钮；长任务（训练约 24 分钟）在前端轮询显示，不阻塞页面 |

### 11.3 API 一览

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/` | 操控台单页 HTML |
| GET | `/api/status` | 系统/引擎/数据集/模型/任务状态 |
| GET | `/api/job` | 当前任务步骤、日志、退出码、结果 |
| POST | `/api/job/start` | 启动任务 `{task, params}`（13 种任务：`selfcheck`、`prepare`、`train`、`extract`、`validate`、`exp1`、`exp2`、`predict_one`、`predict_batch`、`export_evidence`、`generate_report`、`quick_evaluate`、`full_pipeline`） |
| POST | `/api/job/cancel` | 取消当前任务 |
| POST | `/api/dataset/import` | 按目录路径导入数据集 `{path}` |
| POST | `/api/dataset/upload` | 上传 ZIP 原始字节，安全解压并导入 |
| GET | `/api/results` | 汇总 exp1/exp2/validate/predict_batch/predict_one/模型/报告列表/AVX2 等 |
| GET | `/api/samples` | 前 30 张 TEST 样本（供下拉选择识别） |
| POST | `/api/predict_image` | 上传图片原始字节，保存到 `console_uploads/`，调用 `predict-one` 并把结果保存到 `console_outputs/predict_one/` |
| POST | `/api/predict_sample` | 对指定 `sample_id` 的 TEST 样本执行 `predict-one` |
| POST | `/api/report/generate` | 生成中文检测报告 HTML（写入 `console_reports/`） |
| GET | `/api/reports` | 历史检测报告列表 |
| GET | `/api/report/download?name=...` | 打开/下载指定检测报告（限定在 `console_reports/` 内） |
| GET | `/api/artifact_file?path=...` | 打开 artifacts 内图片/文件（带路径穿越防护） |
| GET | `/api/technical_doc` | 打开原技术仪表盘 `dashboard.html` |

### 11.4 检测报告内容

`RoseConsole.generate_report()` 读取当前 artifacts 实际产物生成单文件离线中文 HTML：

1. 报告头：生成时间、系统版本、数据集路径、原始数据集目录、分析产物目录
2. 核心指标卡片：独立测试集准确率、最优特征方案、较传统特征提升、C11 球树检索加速
3. 数据来源与治理：2458 收到 / 5 排除 / 1717 训练原图 / 246 VAL / 490 TEST / 6868 训练增强；五类分布表；排除原因；VAL/TEST 增强=0
4. 模型与训练结果：ConvNeXt-Tiny + Projection Neck（768→256）、28,346,208 参数、best epoch、VAL 0.995935、去头审计、权重 SHA-256；VAL 选参 K*=1、β*=0.0
5. 对比结果：
   - 四种特征方案：91.84% / 98.16% / 99.80% / 99.80% + 翻转计数 + 图
   - Linear vs BallTree：425.139 / 47.277 ms、平均距离 8585 → 703.36、剪枝率 23.23%、等价门禁 490 样本 0 差异 + 图
   - 测试集批量评测：490 张、489 正确、99.80%、每类精确率/召回率/F1、5×5 混淆矩阵、唯一误判（R02422 虫孔→健康叶）、在线/离线一致性抽检 + 图
6. 单图识别：预测类别（`0 黑斑病`）、五类得分/票数、Top-3 近邻、球树操作计数、等价核验、输入图（缩略）与预测图
7. 结论与建议、使用建议
8. 主要证据文件清单与状态

报告不包含任何外部链接、脚本或字体；全部图片以 `data:image/...;base64,` 内嵌，可直接打印为 A4 PDF。

### 11.5 本轮真实运行结果（操控台）

- 仓库 `python -B tests\\test_console.py`：12 项全部通过（`Ran 12 tests ... OK`，exit 0；完整输出见 `artifacts/logs/python_tests.log` 与 `artifacts/logs/test_console.log`）
- 仓库 HTTP 服务实测：`GET /` 200（含“可视化操控台”）、`GET /api/status` 200（engine.ok=True、dataset.valid=True、model.ready=True）、`GET /api/results` 200（4 tracks）、`POST /api/job/start {"task":"selfcheck"}` → 3 步全部 success，exit 0，日志含 `"passed":34` 与 `"failed":0`；`POST /api/job/cancel`（空闲）→ 200 且 state=idle；`POST /api/predict_sample {"sample_id":6}` → `0 黑斑病`、`PASS (0 diffs)`、Top-1 sample_id=22、dist=0.010224860657728131；仓库示例报告 `artifacts/console_reports/rose_leaf_detection_report_latest.html` 为 6,321,878 bytes、SHA-256 `49fe3a6b0b95456299559e1866fb4a7cd9e5043bf72294186e1b4d7384637f62`
- `/api/artifact_file?path=../rose_detect/cli.py` → HTTP 400 `{"ok": false, "error": "非法路径"}`；非法数据集路径 → HTTP 400 `{"ok": false, "error": "目录不存在：..."}`；未知任务 → HTTP 400 `{"ok": false, "error": "未知任务：no_such_task"}`
- 仓库数据集导入：`valid=True`、`total_images=2458`、`class_counts={'黑斑病': 335, '霜霉病': 316, '干叶': 712, '健康叶': 668, '虫孔': 427}`；原始目录名 `Black Sport` 与 `Black Spot` 合并统计
- ZIP 上传合成数据集：`valid=True`、`total_images=4`、`class_counts={'黑斑病': 2, '健康叶': 2}`；包含 `../evil.txt` 的恶意 ZIP 被 `safe_extract_zip` 拒绝且不写到目标目录外
- Windows dist 操控台（仓库外成品，`run/artifacts`）：`GET /api/status` 200（`is_dist=True`、引擎为 dist 内 `engine\rose_engine.exe`）；生成报告 6,322,632 bytes（`rose_leaf_detection_report_20261229_165806.html`，SHA-256 前缀 `88a1564866ab487e`）；`predict_sample 6` → `0 黑斑病`、`PASS (0 diffs)`、Top-1 22（0.010224860657728131）；空闲取消 200/idle；自检 3 步 exit 0 且 `"passed":34`
- WSL dist 操控台（仓库外成品，`run/artifacts`）：`GET /api/status` 200（`is_dist=True`、引擎为 dist 内 `engine/rose_engine`）；生成报告 6,116,621 bytes（`rose_leaf_detection_report_20261229_165844.html`，SHA-256 前缀 `00a0bcf228dabd03`）；`predict_sample 6` → `0 黑斑病`、`PASS (0 diffs)`、Top-1 289（0.012523144805518454）；空闲取消 200/idle；自检 3 步 exit 0 且 `"passed":34`
- 前端 JS 语法：提取内联 `<script>`（21,111 字符）经 `node --check` 检查，exit 0；HTML 中 `<script>` 1 个、`<style>` 1 个、`<section>` 8 对、`http://`/`https://` 均为 0
- 健壮性修复（Critic 复核建议）：非 ZIP 上传返回 HTTP 400 `{"ok": false, "error": "上传的文件不是有效的 ZIP 压缩包"}`；缺失 `leaf_size` 的旧预测 JSON 回退为 16，报告显示 `叶容量 = 16`；报告 §四的图 4 优先使用与文字结果同一次预测的图（`console_outputs/predict_one/fig3_single_prediction.png`），不存在时才回退基线图并注明。
- 真实浏览器 GUI 实测（Edge 160.0.4443.35 headless + CDP）：真实点击 8 个页签/51 个按钮；点击“导入此目录”→ 页面显示 2458 张；结果页渲染四方案与球树对比；点击样本识别 → `0 · 黑斑病`、`PASS (0 diffs)`、Top-1 22；通过文件选择上传 `R00006.jpg` → `0 · 黑斑病`、`PASS (0 diffs)`、Top-1 29；点击“开始批量测试”→ 任务 `success` exit 0，页面显示 489/490、99.80%、5×5 混淆矩阵、R02422；点击“运行系统自检”→ 3 步 `success`、exit 0、日志含 `"passed":34`、`"failed":0`；点击生成报告后用 Edge `Page.printToPDF` 打印出 `artifacts/console_reports/rose_leaf_detection_report_printed.pdf`（5,777,133 bytes，文件头 `%PDF-1.4`）。截图存于 `docs/screenshots/`，完整日志见 `artifacts/logs/gui_browser_test.log`。
- GUI 实测发现并修复的集成缺陷：仓库现有 `split_manifest.csv` 的 `rel_image_key` 是相对内层 `ros` 目录记录的（`Original_Rose_leaf_Disease_Dataset/Test/...`），而操控台默认导入的是父目录 `选题3-数据集`，导致 `predict-batch --verify-online-subset` 使用 `Path(dataset_root)/rel` 找不到图片（首次 GUI 点击“开始批量测试”任务 `failed` exit 1）。修复：`RoseConsole.manifest_dataset_root()` 用首行 manifest 探测能解析 `rel_image_key` 的基准目录，并传给 `train-encoder` / `extract-features` / `predict-batch`；修复后同一按钮实测 `BATCH_JOB success 0`，页面显示 489/490、99.80%。
- 空 artifacts 一键完整训练（通过概览页按钮启动 `full_pipeline`，临时 artifacts 目录）：任务 `state=success`、`exit_code=0`，**10/10 步全部 exit 0**，总耗时 **1371.708 s（约 22.86 分钟）**：prepare-data 283.05 s、train-encoder 707.655 s（best epoch 8、`best_val_acc=0.9959349632263184`、`best_val_margin_ratio=1154.974109020147`、28,346,208 参数）、extract-features 334.113 s、validate 0.753 s（K*=1、β*=0.0）、exp1 3.791 s（450/481/489/489）、exp2 12.164 s（Linear 468.3205 ms / BallTree 52.1321 ms，约 8.98×，等价门禁 0 差异）、predict-one 8.195 s、predict-batch 12.532 s（TEST 489/490）、export-evidence 9.311 s、generate-report 0.143 s。任务快照见 `artifacts/logs/full_pipeline_gui_verify.json`。
- 仓库示例检测报告最终版：`artifacts/console_reports/rose_leaf_detection_report_20261229_164747.html`（及 `latest`），6,321,878 bytes，SHA-256 `49fe3a6b0b95456299559e1866fb4a7cd9e5043bf72294186e1b4d7384637f62`。
- GitHub 仓库：<https://github.com/chy747/rose-leaf-disease-detection>（main 分支已上传，包含源码、C11 引擎、操控台、双平台 dist 构建脚本与 README 编译/使用说明；`docs/SPEC.md` 未修改）。
