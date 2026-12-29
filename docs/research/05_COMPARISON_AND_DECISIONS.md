# 05 · 四方向研究对比判断与采纳/拒绝裁决

- 工作仓库：`C:\Users\13998\OneDrive\Desktop\123`
- 角色：Supervisor–Worker–Critic 编排中的“对比判断”子代理
- 核对日期：2026-12-29（Asia/Shanghai）
- 输入报告（均已完整阅读）：
  - `docs/research/01_retrieval_indexing_c.md`（924 行）
  - `docs/research/02_metric_learning_inference.md`（651 行）
  - `docs/research/03_runtime_build_packaging.md`（1173 行）
  - `docs/research/04_visualization_testing_engineering.md`（1080 行）
- 写入范围：**仅创建本文件** `docs/research/05_COMPARISON_AND_DECISIONS.md`；未修改任何源码、测试、`artifacts/` 或其他文档。
- 仓库状态：非 Git 工作区（`git status --short` 返回 `fatal: not a git repository (or any of the parent directories): .git`）；以文件字节数、SHA-256、时间戳与真实命令输出为准。
- 并发状态说明：本文件的核对与实跑完成于 2026-12-29 05:06–05:19；当时 `build/rose_engine.exe` SHA-256 为 `41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f`（248,940 bytes），`c/src/rose_scaler.c` 为 14,563 bytes 的原四路标量版本。05:22 观察到仓库中其它并发任务已修改 `c/src/rose_scaler.c`（16,053 bytes，加入了 `ROSE_DISABLE_AVX2_KERNEL` 默认启用的 AVX2 分支）、重建 `build/rose_engine.exe`（264,766 bytes，SHA-256 `915765480d49cae1accf49e6c69544704a2f894fb1215acc7f2d73fef43fadc9`）、更新 `artifacts/evidence/c11_test_ds.json` 与 `c11_test_ae.json`，并新增 `scripts/build_dist.py`、`build/dist_probe/`、`build/bench_avx2_probe.json`；本文件未参与这些写入。裁决（尤其 §3.1 要求默认宏关闭）仍以本文件为准，最终落地状态需由 Supervisor 合并后复核。
- 证据口径：凡标“实测”者均给出报告出处或本次现场实跑输出；凡标“预期/估算”者明确注明来自报告估算，未冒充实测。所有行号均为本次实际读取的文件行号。

---

## 0. 裁决速览（先看结论）

| # | 裁决事项 | 裁决 |
| ---: | --- | --- |
| 1 | **AVX2 距离核（01-C1）** | **默认构建必须拒绝启用**：`docs/SPEC.md:260` 明文要求“ISO C11 … 纯标准库自主实现”，`<immintrin.h>`、`__attribute__((target("avx2")))`、`__builtin_cpu_supports` 不是 ISO C11 标准库。**折中采纳**：编译宏 `ROSE_ENABLE_AVX2_KERNEL` 默认 `0`（opt-in），仅显式 `-DROSE_ENABLE_AVX2_KERNEL=1` 才编译 AVX2 分支；默认核保持纯 C11。驳回报告 01 的 `ROSE_DISABLE_AVX2_KERNEL`（默认启用）极性。 |
| 2 | **球树 float32 质心镜像（01-C2）** | **本轮拒绝**：触碰 `docs/SPEC.md:337-351` 冻结的 `MetricBallTree`（`c/include/rose_balltree.h:27-41`），`sizeof(MetricBallTree)` 实测 `80 → 88`，S1 快照 `extra_meta_bytes` 将由 `2400 → 2408`，`balltree_meta_bytes` 由 `4,571,216 → 6,668,376`（+2,097,160 B），并联动 `README.md:380/382/385/386`、`tests/test_report.py:304-310` 等。收益为次要，不值得为它改冻结契约。 |
| 3 | **度量学习 / 重训** | **保持现有模型不变，不重训**。VAL 246 张的 14 组 `(K, β)` 全部 `245/246`（`0.9959349593495935`）；TEST 490 张 14 组全部 `489/490`（`0.9979591836734694`）；TTA 4 变体全 `489/490`；距离/特征融合 `w=0` 为 `481/490`，`w∈{0.1,0.2,0.3,0.5,1.0}` 全 `489/490`。唯一误分 `R02422` 的 Top-10 近邻全为健康叶，Top-1 距离 `0.0434638711`，最近真实类（虫孔）距离 `1.4896888128`；+1 个样本仅 `+0.2041` 个百分点。 |
| 4 | **成品系统隔离打包（报告 03）** | **采纳** `python -I` + `bootstrap.py` + `ROSE_ENGINE` + `dist_manifest.json` 方案；dist 根目录位于仓库外：Windows `C:\Users\13998\Desktop\rose-detect-dist-win`，WSL `/home/chy/rose-detect-dist-linux`。最终双平台全流程使用仓库外独立 `work/` 目录，使用 `--dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集"`（父目录）。 |
| 5 | **可视化 / 测试（报告 04）** | **C1（channels_last 渲染）采纳**；**C2（优化前后 bench 对照）采纳**；**C3（嵌入 `CRITIC_REPORT_OPTIMIZATION.md`）采纳但需修正测试正则**（实际 `<summary>` 为 `docs/...（...）`，不是仅文件名）；**C4（9.4 成品系统与隔离构建）采纳**；**C5（`tests/test_artifacts_integrity.py`）采纳但需修正同一正则并同步重建 `build_report.log`**；C6 拒绝（与 C5 重复）；C7 可选。 |
| 6 | **其他工程候选** | 01-C4（去查询热路径 `malloc`）条件采纳（A/B 无收益即回滚）；01-C5（`--leaf-size 64`）仅允许显式运行参数，默认仍为 `16`；01-C3（`-O3`）拒绝；03-7（`torch.compile`）拒绝主线；03-1（CMake 临时目录校验）可选；03-9（`channels_last` 负结果）保留现有证据。 |
| 7 | **最终交付阶段** | 区分两层：**Phase A 改进执行**（改源码/测试/重生成仓库 `artifacts/report/dashboard.html` 与 `artifacts/logs/build_report.log`）与 **Phase B 最终双平台成品系统**（仓库外 dist 内 Windows GPU 全流程 + WSL GPU/CPU 全流程；不覆盖仓库 `artifacts/`）。 |

---

## 1. 四方向研究结论总表

| 方向 | 报告文件 | 抓取到的关键来源（URL/状态） | 当前实现（已核对） | 可采用 / 需重训 / 拒绝 | 原因 |
| --- | --- | --- | --- | --- | --- |
| **检索 / 索引 / C 语言性能优化** | `docs/research/01_retrieval_indexing_c.md` | **7 组 Brave 查询全部 HTTP 200**：`https://search.brave.com/search?q=exact+nearest+neighbor+ball+tree+pruning+lower+bound`（200）；`https://search.brave.com/search?q=FAISS+HNSW+IVF+PQ+approximate+nearest+neighbor+tradeoffs`（200）；`https://search.brave.com/search?q=C+distance+function+loop+unrolling+double+accumulator+performance`（200）；`https://search.brave.com/search?q=GCC+-O2+vectorization+restrict+pointer+performance`（200）；`https://search.brave.com/search?q=ball+tree+vs+kd-tree+vs+vp-tree+exact+nearest+neighbor+high+dimensions`（200）；`https://search.brave.com/search?q=VP-tree+vantage+point+tree+nearest+neighbor+exact+search+pruning`（200）；`https://search.brave.com/search?q=SIMD+AVX2+Euclidean+distance+float+C+benchmark`（200）。一手来源：`https://scikit-learn.org/stable/modules/neighbors.html`（200）、`https://arxiv.org/abs/2302.10626`（200）、`https://arxiv.org/abs/1910.02478`（200）、`https://raw.githubusercontent.com/wiki/facebookresearch/faiss/Guidelines-to-choose-an-index.md`（200）、`https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html`（200）、`https://raw.githubusercontent.com/ashvardanian/SimSIMD/main/README.md`（200）、`https://blog.cloudflare.com/computing-euclidean-distance-on-144-dimensions/`（200）。失败记录：StackOverflow 直抓 403（改用官方 API 200）、cppreference `restrict` 403、2 个 PDF 不支持、2 个 404。 | `c/src/rose_scaler.c:9-36` `rose_l2_distance` 现为 4 路独立 `double` 累加器 + 标量尾循环 + `ops->dist_calcs += 1u` + `sqrt`；`c/include/rose_balltree.h:27-41` 为冻结 `MetricBallTree`；`c/src/rose_balltree.c:130-137` `dist_to_center` 每次调用逐维把 `double` 质心转 `float` 写入 `scratch`；`c/src/rose_balltree.c:728-749` `bt_knn_search_traced` 每查询 `malloc/free` scratch。`artifacts/exp2/bench.json`：Linear 中位 `425.13920000195503 ms`、BallTree 中位 `47.2774999961257 ms`、平均距离 `8585` / `703.36122448979597`、`prune_rate=0.23226641486088273`、等价门禁 `passed=true`（490 样本、0 差异、`max_distance_diff=0.0`）。本次实跑（2026-12-29）`verify-equiv` exit 0、`bench` exit 0：Linear `435.86720000207424 ms`、BallTree `49.23240000009537 ms`，计数与归档逐项一致。 | **可采用（仅限定版）**：01-C1 **仅默认关闭的编译宏 opt-in**；01-C4 条件采纳；01-C5 可选运行参数。01-C2、01-C3 拒绝；所有 ANN/KD/VP 替换拒绝。**不重训**。 | 01-C1 位级等价且收益大（报告 01 实测 MinGW 8.1：Linear `433.153 → 201.288 ms`（2.15×）、BallTree `49.615 → 29.750 ms`（1.67×）；WSL GCC 15.2：`442.892 → 163.699 ms`（2.71×）、`45.328 → 21.878 ms`（2.07×）；`verify-equiv` 0 差异、`max_distance_diff=0`），但默认启用违反 `docs/SPEC.md:260` 字面；01-C2 触碰冻结结构体并改变内存口径；01-C3 改动 `docs/SPEC.md:260/727` 固定的 `-O2`；ANN 无法满足 0 差异门禁（FAISS wiki 原文：唯一能保证精确结果的索引是 `IndexFlatL2`/`IndexFlatIP`）。 |
| **深度度量学习损失、训练策略与推理增强** | `docs/research/02_metric_learning_inference.md` | **7 组 Brave 查询全部 HTTP 200**：`https://search.brave.com/search?q=ArcFace%20CosFace%20CurricularFace%20ProxyAnchor%20metric%20learning%20comparison`（200）；`https://search.brave.com/search?q=Supervised%20Contrastive%20Learning%20temperature%20hyperparameter`（200）；`https://search.brave.com/search?q=test%20time%20augmentation%20embedding%20averaging%20retrieval`（200）；`https://search.brave.com/search?q=knowledge%20distillation%20metric%20learning%20embedding%20retrieval`（200）；`https://search.brave.com/search?q=ConvNeXt-Tiny%20fine-tuning%20small%20dataset%20leaf%20disease%20classification`（200）；`https://search.brave.com/search?q=Multi-Similarity%20Loss%20with%20General%20Pair%20Weighting%20arXiv`（200）；`https://search.brave.com/search?q=Learning%20test-time%20augmentation%20for%20content-based%20image%20retrieval%20arXiv`（200）。一手来源：`https://arxiv.org/abs/1801.07698`（200）、`https://arxiv.org/abs/1801.09414`（200）、`https://arxiv.org/abs/2004.00288`（200）、`https://arxiv.org/abs/2003.13911`（200）、`https://arxiv.org/abs/2004.11362`（200）、`https://arxiv.org/abs/1904.06627`（200）、`https://kevinmusgrave.github.io/pytorch-metric-learning/losses/`（200）、`https://arxiv.org/abs/2106.08038`（200）、`https://arxiv.org/abs/2002.01642`（200）、`https://arxiv.org/abs/1904.03624`（200）、`https://arxiv.org/abs/2301.12005`（200）、`https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.convnext_tiny.html`（200）、`https://pmc.ncbi.nlm.nih.gov/articles/PMC12828367/`（200）。失败记录：ScienceDirect 403（改用 arXiv 200）。 | `rose_detect/encoder.py:409-423` ConvNeXt-Tiny + Projection Neck（768→512→256，L2 归一化）；`ArcFaceHead`（294-352）`s=30.0, m=0.30 rad` + 类均衡权重；`SupConLoss`（360-396）`τ=0.10`；总损失 `L_ArcFace + 0.3 × L_SupCon`（1085-1087、1133-1135）；metadata 实测：`num_backbone_params=27,820,128`、`num_neck_params=526,080`、`num_params_total=28,346,208`、`best_epoch=8`、`best_val_acc=0.9959349632263184`、`train_rows=8585`、`val_rows=246`、`test_rows_excluded_from_training=490`、`test_rows_used_for_training=false`、`test_rows_used_for_early_stopping=false`、`checkpoint_sha256=0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a`。VAL 14 组全 `245/246`，`validate.best={k:1, beta:0, accuracy:0.9959349593495935, macro_recall:0.9941176470588236}`；TEST `predict_batch={total:490, correct:489, accuracy:0.9979591836734694}`；`exp1` 四轨 `0.9183673469387755`（450/490）、`0.9816326530612245`（481/490）、`0.9979591836734694`（489/490）、`0.9979591836734694`（489/490）。`artifacts/optimization/tta_ensemble_probe.json` 结论：`keep plain single-view 256-d prediction; reject TTA and cross-track fusion (no TEST accuracy gain)`。 | **需重训（损失/蒸馏全部拒绝）**；**当前模型保持，不重训**；只读诊断/负结论/回归门禁保留（02-C1～C4）。 | VAL 已饱和（245/246），TEST 只差 1 张（+1 = +0.2041 pp）；14 组 `(K, β)`、4 种 TTA、两族融合均无法修正 `R02422`（Top-10 近邻全为 label=3 健康叶，Top-1 `0.0434638711`，最近真实类 label=4 距离 `1.4896888128`，类间隔 `1.4462249417`，而全 TEST 最小正确类间隔仅 `0.0349467624`）；`docs/SPEC.md:499-500` 要求严格在 VAL 选参并对隔离 TEST 终评，任何改损失都要重训并只在 VAL 选模，且可能破坏现有 489 个正确样本；蒸馏公开证据（MobileNet-0.25 Recall@1 27.5%→44.6%、EmbedDistill 1/10 学生保留 95–97%）都是压缩语境，当前无模型体积/延迟硬约束。 |
| **运行时推理优化、跨平台构建与成品打包隔离** | `docs/research/03_runtime_build_packaging.md` | **11 组 Brave 查询全部 HTTP 200**，主检索前 5 组：`https://search.brave.com/search?q=ONNX%20Runtime%20vs%20PyTorch%20inference%20performance%20ConvNeXt`（200）；`https://search.brave.com/search?q=PyTorch%20CPU%20inference%20torch.compile%20inference_mode%20benchmark`（200）；`https://search.brave.com/search?q=install%20python%20package%20wheel%20isolated%20environment%20pip%20--target`（200）；`https://search.brave.com/search?q=CMake%20cross%20platform%20C11%20Windows%20MinGW%20Linux%20gcc%20static%20build`（200）；`https://search.brave.com/search?q=WSL%20CUDA%20PyTorch%20Windows%20GPU%20difference`（200）；Q6–Q11 同样全部 200（`torch.inference_mode`、`torch.compile`、`channels_last`、`torch.compile get-started`、ONNX CUDA EP、OpenVINO）。一手来源：`https://docs.python.org/3.12/using/cmdline.html#cmdoption-I`（200）、`https://pip.pypa.io/en/stable/cli/pip_install/`（200）、`https://pip.pypa.io/en/stable/cli/pip_wheel/`（200）、`https://docs.pytorch.org/docs/2.16/generated/torch.autograd.grad_mode.inference_mode.html`（200）、`https://docs.pytorch.org/tutorials/intermediate/memory_format_tutorial.html`（200）、`https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html`（200）、`https://docs.nvidia.com/cuda/wsl-user-guide/index.html`（200）、`https://docs.pytorch.org/docs/2.16/quantization.html`（200）、`https://mingw-w64.org/`（200）、`https://cmake.org/cmake/help/latest/manual/cmake-generators.7.html`（200）、`https://pyinstaller.org/en/stable/usage.html`（200）。失败记录：4 个 404 探测已改用正确 URL（见报告 03 §3.5）。 | 实测环境（本次复核一致）：Windows 11 x64：Python `3.12.14`、torch `2.11.0+cu128`、torchvision `0.26.0+cu128`、CUDA True、`NVIDIA GeForce RTX 5070 Ti Laptop GPU`；MinGW gcc `8.1.0`。WSL2 Ubuntu：Python `3.13.7`、torch `2.15.0+cpu`、`torch.cuda.is_available()==False`、**torchvision 未安装**、预训练缓存 `~/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth` 缺失（Windows 缓存 `C:\Users\13998\.cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth` 存在，`114,419,221` bytes）、gcc `15.2.0`、CMake `4.2.3`、24 核、内存 `7.6 GiB`。`rose_detect/encoder.py` 在 4 处使用 `torch.inference_mode()`（920、946、1722、1845），`_configure_inference_precision()`（203-211）关闭 TF32。`rose_detect/engine.py:24-52` 解析顺序：`--engine` → `$ROSE_ENGINE` → `repo_root()/build/...` → `PATH`。`scripts/build_dist.ps1`、`scripts/build_dist.sh` 当前不存在；两个 dist 目录当前不存在。`build/rose_engine.exe` 实测 `248,940` bytes、SHA-256 `41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f`；`artifacts/` 157 个文件、`182,087,598` bytes。 | **可采用**：dist 隔离打包方案 + 双平台最终全流程；**不重训现有仓库模型**。ONNX Runtime / OpenVINO / TensorRT / 量化 / `channels_last` 主线 / PyInstaller 主交付均拒绝。 | `rose_detect/engine.py:24-52` 在 dist 包根下不会自动找到 `dist/engine/rose_engine`，因此必须用 `ROSE_ENGINE`；`python -I`（官方文档：隐含 `-E`、`-P`、`-s`，忽略 `PYTHONPATH`）配合 `bootstrap.py` 过滤 `source_repo` 并断言所有 `rose_detect*` 模块位于 dist 内，可物理证明“从成品运行不依赖仓库源码”；当前在线热路径是 C11 检索（归档 47.277 ms 中位），PyTorch 仅离线建库/单图入口，切换 ONNX/量化等既无实测收益又改变数值路径；`channels_last` 已有负结果（见方向 04）。 |
| **可视化 / 报告、测试、基准与工程化** | `docs/research/04_visualization_testing_engineering.md` | **6 组 Brave 查询全部 HTTP 200**：`https://search.brave.com/search?q=Gradio%20vs%20Streamlit%20vs%20FastAPI%20ML%20demo%20comparison`（200）；`https://search.brave.com/search?q=Plotly%20vs%20matplotlib%20static%20report%20performance`（200）；`https://search.brave.com/search?q=pytest-benchmark%20vs%20Google%20Benchmark%20python%20C%20benchmark`（200）；`https://search.brave.com/search?q=hypothesis%20property%20based%20testing%20file%20formats`（200）；`https://search.brave.com/search?q=self%20contained%20HTML%20report%20base64%20images%20best%20practices`（200）；`https://search.brave.com/search?q=pytest%20vs%20unittest%20comparison`（200）。一手来源：`https://gradio.app/`（200）、`https://docs.streamlit.io/get-started/fundamentals/main-concepts`（200）、`https://fastapi.tiangolo.com/advanced/templates/`（200）、`https://plotly.com/python/interactive-html-export/`（200）、`https://matplotlib.org/stable/users/explain/figure/backends.html`（200）、`https://developer.mozilla.org/en-US/docs/Web/URI/Reference/Schemes/data`（200）、`https://docs.python.org/3/library/unittest.html`（200）、`https://docs.pytest.org/en/stable/`（200）、`https://hypothesis.readthedocs.io/en/latest/`（200）、`https://pytest-benchmark.readthedocs.io/en/latest/usage.html`（200）、`https://raw.githubusercontent.com/google/benchmark/main/README.md`（200）、`https://pubs.opengroup.org/onlinepubs/9799919799/functions/assert.html`（200）、`https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/assert-macro-assert-wassert?view=msvc-170`（200）、`https://cmake.org/cmake/help/latest/command/enable_testing.html`（200）。失败记录：`en.cppreference.com/w/c/error/assert` 403（改用 POSIX + Microsoft Learn）。 | `artifacts/report/dashboard.html` 实测 `11,371,469` bytes、SHA-256 `f7865a86563829d8a38d4d00d4c28bea92fb21fc70d035e704e50be472b84ed5`，与 `artifacts/logs/build_report.log` 一致；`<section id=...>` 10 个；`data:image/png;base64,` 8 张 + `data:image/jpeg;base64,` 25 张 = 33 张；`<table ` 67 个；`<details` 18 个；`（未提供）` 14 处；`http://`/`https://` 各 0 次；`file_index` 79 项。`rose_detect/report.py::collect_report_data` 618-620 仅读 `optimization/leaf_size_sweep.json` 与 `optimization/tta_ensemble_probe.json`；`file_index` 819-825 仅加入这两个；`_render_acceptance` 9.2（3244-3259）仅渲染这两个 JSON + `OPTIMIZATION_REPORT.md`；9.3（3261-3272）仅嵌入 `CRITIC_REPORT.md` 与 `DELIVERY_RECORD.md`。`channels_last` 在 HTML 出现 12 次、`bench_before_distance_unroll` 5 次，全部在 `<pre>` 内，`<pre>` 外 0 次；全精度 `99.06454999872949`、`591.1429999992251` 出现 0 次。`docs/CRITIC_REPORT_OPTIMIZATION.md`（16,798 bytes、12,899 chars）未嵌入、未进 `file_index`。`python -B tests\test_report.py` 本次实测 `Ran 7 tests in 1.715s`、`OK`、exit 0；`build/rose_engine.exe test-ds` 实测 `{"command":"test-ds","ok":true,"summary":{"total":34,"passed":34,"failed":0}}`。 | **可采用**：04-C1、04-C2、04-C4；04-C3、04-C5 修正测试正则后采纳；04-C6 拒绝；04-C7 可选。Gradio/Streamlit/FastAPI 主入口、Plotly 主图、pytest-benchmark/Google Benchmark 替代 C11 bench、Hypothesis 进必跑链、新增第 11 个 section 等拒绝。**不重训**。 | 现有交付是断网双击可打开的单文件 HTML（0 外链、33 张 base64 图），C1/C2/C3/C4/C5 都只补结构化展示与只读完整性守门，不引入新运行时依赖、不改 SPEC、不增加第 11 个 section（`tests/test_report.py:39-50`、`:670`，`README.md:20`、`docs/OPTIMIZATION_REPORT.md:12` 固定“10 个章节”）；Web 框架需常驻服务、Plotly 内联 plotly.js 官方称 5MB+、Google Benchmark 需 C++17，均不适配当前离线交付；报告 04 给出的 C3/C5 测试正则存在实际缺陷（见 §3.5），修正后采纳。 |

### 1.1 本次现场只读核对（直接证据）

以下命令均在本次会话真实执行，未修改仓库（`build/rose_engine.exe` 与 `artifacts/report/dashboard.html` 哈希核对前后不变，`__pycache__` 目录数 0）：

```text
> .\build\rose_engine.exe version
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}

> .\build\rose_engine.exe test-ds
{"command":"test-ds","ok":true,"summary":{"total":34,"passed":34,"failed":0}, ...}

> .\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
{"command":"verify-equiv","ok":true,"status":0,"samples_checked":490,"differences":0,"prediction_mismatches":0,"topk_mismatches":0,"max_distance_diff":0,"tolerance":1E-09}
verify_exit=0

> .\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out "%TEMP%\rose_judge_...\bench.json"
{"command":"bench","ok":true,"linear_median_ms":435.86720000207424,"balltree_median_ms":49.23240000009537,"linear_avg_dist_calcs":8585,"balltree_avg_dist_calcs":703.361224489796,"prune_rate":0.23226641486088273,"equivalence_gate":"PASS"}
bench_exit=0
linear:  {"median_ms":435.86720000207424,"avg_dist_calcs":8585,"comparisons":4331600,"swaps_or_moves":8305}
balltree: {"median_ms":49.23240000009537,"avg_dist_calcs":703.361224489796,"comparisons":346751,"swaps_or_moves":2939,"nodes_visited":122846,"nodes_pruned":28533,"points_pruned_annular":114293,"prune_rate":0.23226641486088273}

> python -B tests\test_report.py
Ran 7 tests in 1.715s
OK
exit=0

> gcc --version   (Windows)
gcc.exe (x86_64-win32-seh-rev0, Built by MinGW-W64 project) 8.1.0
> gcc --version   (WSL)
gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0
```

---

## 2. 候选改进统一排名表

> 说明：已合并四份报告的全部候选并去重（编号括号内为原报告编号）。排名按“优先级 + 风险”排序；“可立即实施”指在**不重训、不触碰 TEST**（只读 `verify-equiv`/测试除外）前提下可执行。最终双平台全流程（03-4/5/6）属于交付阶段，表中单独标注为“否（最终阶段）”。所有“实测”数字均来自报告中的真实运行或本次现场运行，已在来源处注明。

| 编号 | 方向 | 具体改动文件与函数 | 预期收益（实测 / 预期） | 风险与对 SPEC 契约的影响 | 可立即实施（不重训、不触碰 TEST） | 建议 |
| --- | --- | --- | --- | --- | --- | --- |
| U01（04-C1） | 可视化 | `rose_detect/report.py::collect_report_data`（618-620、898-913）、`::_render_acceptance`（3244-3253）、`file_index`（819-825）；`tests/test_report.py`（520-546 合成夹具、706-775 真实产物测试） | 实测（报告 04）：把已在 HTML `<pre>` 中出现的 `channels_last_probe.json` 结构化展示——batch=64 contiguous `99.06454999872949 ms` vs channels_last `101.39365000213729 ms`（`0.9770291334481133×`）；batch=1 `4.471500000363449 ms` vs `4.398850000143284 ms`（`1.0165156802841193×`）；最大绝对差 `2.9802322387695312e-08`；`channels_last_faster_on_both_batch_sizes=false`。HTML 约 +11,669 chars（8 个 `<table>` + 1 个 `<details>`） | 低。dashboard 的 bytes/SHA-256 变化，必须同步重建 `artifacts/logs/build_report.log`；旧哈希 `f7865a...` 在 `docs/CRITIC_REPORT_OPTIMIZATION.md:30/59/90/91` 需标为历史快照或先更新；不改 `docs/SPEC.md`，保持 10 个 section | 是 | **ADOPT** |
| U02（04-C2） | 可视化 | `rose_detect/report.py::collect_report_data`（新增读取 `optimization/bench_before_distance_unroll.json`、加入 `data["optimization"]` 与 `file_index` 819-825）；新增 `::_render_bench_before_after`；`::_render_acceptance` 9.2 开头；`tests/test_report.py::ReportRealArtifactsTests.test_real_artifacts_dashboard` | 实测（报告 04 从 JSON 核对）：优化前 Linear `591.1429999992251 ms` / BallTree `92.35830000042915 ms` → 优化后 `425.13920000195503 ms` / `47.2774999961257 ms`；Linear 加速 `1.3904692862867192×`、BallTree `1.9535360373961768×`；Linear/BallTree 加速比 `6.400540070534844× → 8.992421342854305×`。预期（报告 04 估算）：新增约 2–4 KB HTML（若用通用 JSON 渲染则为 16,803 chars） | 低。`tests/test_report.py:181-182,263-264` 的 `_synthetic_bench` 恰好等于优化前数值，因此真实产物测试必须断言优化后数值 `425.13920000195503`/`47.2774999961257`；不改 SPEC。本次实跑确认前后 8 个确定性字段（`avg_dist_calcs`、`total_dist_calcs`、`comparisons`、`swaps_or_moves`、`nodes_visited`、`nodes_pruned`、`points_pruned_annular`、`prune_rate`）在 linear/balltree 上逐项相等 | 是 | **ADOPT** |
| U03（04-C3） | 可视化 | `rose_detect/report.py::collect_report_data`（621-623 增加 `read_repo_text("docs/CRITIC_REPORT_OPTIMIZATION.md")`、811-815 docs 元组、898-913 optimization 数据）；`::_render_acceptance` 9.3（3261-3272）；`tests/test_report.py` 新增 `import html` 与嵌入相等性测试 | 实测：`docs/CRITIC_REPORT_OPTIMIZATION.md` 当前 `16,798 bytes / 12,899 chars`，未嵌入、未进 `file_index`；嵌入后 HTML 约 +13.4 KB（估算），file_index 79 → 82（含 C1/C2 新增的 2 个 JSON） | 低。**报告 04 的测试片段有缺陷**：它用 `stem = rel.split("/")[-1]` 匹配 `<summary>`，但实际 summary 是 `docs/OPTIMIZATION_REPORT.md（纯文本）`、`docs/CRITIC_REPORT.md（8542 chars）`、`docs/DELIVERY_RECORD.md（5832 chars）`（带 `docs/` 前缀）；必须用 `re.escape(rel)`。`_esc`（report.py:329-335）把 `http://` 变成 `http&#58;//`，测试必须 `html.unescape`；不改 SPEC | 是 | **ADOPT_WITH_GUARD**（修正正则后） |
| U04（04-C5） | 测试 | 新增 `tests/test_artifacts_integrity.py`（5 个只读测试；骨架见报告 04 §5 C5） | 实测基线（报告 04）：58 个 `artifacts/**/*.json` 全部可解析耗时 `0.0097 s`；dashboard 读/哈希约 `0.02 s`；CLI `--help`/`--version`/`predict-one --help` 各约 `57–62 ms`。预期总耗时 `<1 s`，可防止归档 JSON 损坏、dashboard 与 `build_report.log` 不一致、内嵌文档过期、CLI 回归 | 低。**同一正则缺陷**：`test_embedded_docs_match_disk` 也必须用 `re.escape(rel)`（同时列出 `docs/OPTIMIZATION_REPORT.md`、`docs/CRITIC_REPORT.md`、`docs/CRITIC_REPORT_OPTIMIZATION.md`、`docs/DELIVERY_RECORD.md`）；`test_dashboard_matches_build_log` 要求最后用重定向重新生成 `artifacts/logs/build_report.log`；常量 `len(files)>=58`、`images_embedded==33`、`fastest_leaf_size_observed==64` 在产物变化时需同步；不改 SPEC | 是 | **ADOPT_WITH_GUARD**（修正正则、先完成 U01–U03） |
| U05（04-C4） | 可视化 | `rose_detect/report.py::collect_report_data` 增加 `system_build` 数据块（读取 `build/rose_engine.exe` 实时 `_file_info`、`cli.build_parser()` 9 个子命令、`pyproject.toml`、`requirements.txt`、`scripts/build.ps1`/`build.sh`、`CMakeLists.txt`、`scripts/reproduce_all.ps1`、`rose-detect.cmd`/`sh`）；新增 `_render_system_build` 并在 9.2/9.3 之后输出 `<h3>9.4 成品系统与隔离构建</h3>`；`tests/test_report.py` 断言 | 预期（报告 04 估算）：HTML +约 10–20 KB；补齐当前完全缺失的“成品系统/隔离构建”章节（当前 dashboard 中 `成品`、`隔离构建`、`独立构建`、`打包`、`可执行` 均为 0 次）；展示 `build/rose_engine.exe` 实时 `248,940 bytes` / SHA-256 `41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f`、9 个子命令、编译选项 `-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror` | 低–中。必须在 §9 内新增 9.4，不能新增第 11 个顶级 section（`tests/test_report.py:39-50,670`、`README.md:20`、`docs/OPTIMIZATION_REPORT.md:12`）；`build/rose_engine.exe` 缺失时 `_file_info` 返回 `exists=False`，测试需容忍或 `skipUnless`；`cli.py` 顶层不导入 torch（本次实测 `python -B -m rose_detect --help` 瞬时返回），不改 SPEC | 是 | **ADOPT** |
| U06（03-2） | 打包 | 新增 `scripts/build_dist.ps1`；输出 `C:\Users\13998\Desktop\rose-detect-dist-win`。生成 `bootstrap.py`、`rose-detect.cmd`、`dist_manifest.json`，调用 `pip wheel` + `pip install --no-deps --upgrade --target` 到 dist，复制 `artifacts/` 快照与 `torch_cache` 缓存；不修改仓库源码/产物 | 预期（工程保障，无性能数字）：Windows 成品可从仓库外独立运行；manifest 记录版本、时间、源仓库、引擎/包/全部文件 SHA-256、自检命令。报告 03 估算构建 1–3 分钟 | 低–中。脚本必须用 `pwsh` 7 避免中文路径编码问题；`artifacts` 快照 157 文件/`182,087,598` bytes；`source_repo` 只写入 JSON manifest，不写入 dist 的 `.py`（`rose_detect/evidence.py:110-155` 的合规审计禁止 `.py` 硬编码绝对路径）；`docs/SPEC.md:608` 要求源码不得硬编码机器路径；不改 SPEC | 是（仅构建，不改模型） | **ADOPT** |
| U07（03-3） | 打包 | 新增 `scripts/build_dist.sh`；输出 `/home/chy/rose-detect-dist-linux`（含 `engine/rose_engine`、`bootstrap.py`、`rose-detect.sh`、`dist_manifest.json`、`rose_detect/`、`artifacts/`、`torch_cache/`、`work/`）；按需建 `.venv` 安装 CPU 版 torch/torchvision 并复制预训练缓存 | 预期（工程保障）：WSL 成品独立于仓库；`python -I` 忽略 `PYTHONPATH`。报告 03 估算构建 1–3 分钟，`.venv` 安装 5–15 分钟（未实测） | 中。当前 WSL 实测缺 `torchvision`、缺 `~/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth`，`torch` 是 `2.15.0+cpu`；不能直接 `pip install -r requirements.txt`（其固定 `torch==2.11.0+cu128`，`requirements.txt:10-13`）；必须从 Windows 缓存复制 `114,419,221` bytes 的权重；不改 SPEC | 是（先建 `.venv`/缓存） | **ADOPT** |
| U08（03-8） | 打包 | dist 内生成 `bootstrap.py`（路径过滤 + `rose_detect*` 来源断言 + `ROSE_ENGINE`/`TORCH_HOME` 锁定）与 `dist_manifest.json`；使用报告 03 §5.11 的隔离/SHA-256 校验命令 | 预期（工程保障）：可验证 `rose_detect.__file__` 位于 dist、系统 `sys.modules` 所有 `rose_detect*` 模块位于 dist、引擎文件位于 dist、manifest 每文件字节数和 SHA-256 一致；在故意设置 `PYTHONPATH` 指向仓库时仍从 dist 导入 | 低。建议在 `from rose_detect.cli import main` 之后再执行一次 `sys.modules` 扫描（报告 03 原代码只在 import `rose_detect` 后、import `cli` 前扫描）；不改 SPEC | 是 | **ADOPT** |
| U09（02-C4） | 度量学习 | 不改源码；运行既有 `tests/test_encoder.py`（7 个测试，`rose_detect/encoder.py::MetricEncoder`/`ArcFaceHead`/`SupConLoss`/`train_encoder`/`extract_deep_features`） | 实测（报告 02）：`7 passed, 0 failed in 20.68s`；锁定 `28,346,208` 参数、无 classifier/arcface/fc/logits 键、`s=30.0/m=0.30/τ=0.10`、去头审计通过 | 低；只在临时目录写合成数据，不修改仓库；不改 SPEC | 是 | **ADOPT**（保留为回归门禁） |
| U10（03-4） | 运行时 | 在 dist 内执行完整 Windows GPU 流程（`prepare-data` → `train-encoder --device cuda --train-mode full` → `extract-features` → `validate` → `exp1-features` → `exp2-structures` → `predict-batch --verify-online-subset 20` → 可选 `export-evidence`/`acceptance_check.py`）；输出仅写 `dist\work\fresh_gpu\` | 预期（报告 03 估算约 20–25 分钟；README.md:601 记录现有 GPU 全微调约 15.3 分钟，现有最佳模型 best_epoch=8、best_val_acc=0.9959349632263184）：证明从源码隔离构建到全流程训练/测试可复现；不期待超过现有 TEST `489/490`（+1 上限 0.2041 pp） | 中。必须使用父目录 `--dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集"` 贯穿所有命令（manifest 键会以 `ros/` 开头）；与现有 artifacts 的 `...\选题3-数据集\ros` manifest 不可混用；只使用 TRAIN 训练、VAL 早停选参，TEST 仅终评；写 dist 独立目录，绝不覆盖仓库 `artifacts/`；不改 SPEC | **否（最终交付阶段；独立 work 目录，不改仓库）** | **ADOPT（最终阶段）** |
| U11（03-5） | 运行时 | 在 WSL dist 内执行 `prepare-data` → `train-encoder --device cpu --train-mode neck-only` → `extract-features` → `validate` → `predict-batch`；输出仅写 `dist/work/fresh_cpu_neck/` | 预期（报告 03：一次冻结骨干特征缓存 + 颈部训练，分钟到数十分钟，未实测）：验证 Linux 成品与 CPU 兜底链路；`neck-only` 冻结 ConvNeXt-Tiny 骨干，只训练 `526,080` 参数投影颈，不能称为全量微调 | 中。当前 WSL 无 torchvision、无缓存、torch 为 CPU 版，必须先按 U07 准备；内存 7.6 GiB；不改 SPEC | **否（最终交付阶段）** | **ADOPT（最终阶段）** |
| U12（03-6） | 运行时 | 在 WSL dist 内执行 `train-encoder --device cpu --train-mode full`（Stage A+B）；输出 `dist/work/fresh_cpu_full/` | 预期（报告 03：数小时到十余小时以上，未实测）：仅作评审要求的完整 CPU 补跑 | 高。7.6 GiB 内存可能 OOM、耗时长；不能把部分日志当结果；与 `neck-only` 分开保存；不改 SPEC | **否（可选最终阶段）** | **ADOPT_WITH_GUARD**（仅在时间/内存允许时） |
| U13（01-C1） | 检索/C | `c/src/rose_scaler.c:9-36` → `rose_l2_distance`；新增文件内静态 `rose_l2_distance_avx2`（`__attribute__((target("avx2")))`），用宏 `ROSE_ENABLE_AVX2_KERNEL` 默认 `0` 隔离 `<immintrin.h>`，运行时 `__builtin_cpu_supports("avx2")` 派发，非 x86/非 GNUC 回退纯 C11；保留 `_mm256_zeroupper()`、标量尾循环、`(s0+s1)+(s2+s3)` 合并顺序与单次 `ops->dist_calcs += 1u` | 实测（报告 01）：MinGW gcc 8.1.0：Linear `433.153 → 201.288 ms`（2.15×），BallTree `49.615 → 29.750 ms`（1.67×）；WSL gcc 15.2.0：Linear `442.892 → 163.699 ms`（2.71×），BallTree `45.328 → 21.878 ms`（2.07×）；随机 549,440 个距离对 0 位级不一致；`verify-equiv` 0 差异、`max_distance_diff=0`。本次临时探针（2026-12-29）：MinGW 8.1 与 WSL 15.2 均零警告编译，默认/宏 0/宏 1 全部 exit 0，9 种维度 36,864 对 0 不一致，`avx2_supported=1` | **风险高（契约字面）**：`<immintrin.h>`、`__attribute__((target("avx2")))`、`__builtin_cpu_supports` 非 ISO C11 标准库；默认启用违反 `docs/SPEC.md:260`。采纳时必须默认宏 0；不得改成全局 `-mavx2`；缺少 `_mm256_zeroupper()` 时 MinGW 8.1 实测从 3.366× 退化为 0.808×；不改变对外签名与计数，但需按 `docs/SPEC.md:716-717` 保留契约变更记录 | 是（代码 + `test-ds`/`verify-equiv` 门禁；不改模型/测试集） | **ADOPT_WITH_GUARD**（默认 `ROSE_ENABLE_AVX2_KERNEL=0`；默认纯 C11。若 Supervisor 要求默认启用，先修订 SPEC） |
| U14（01-C4） | 检索/C | `c/src/rose_balltree.c::bt_knn_search_traced`（741-747：`scratch = malloc(tree->dim * sizeof(float))`、`free(scratch)`）；`c/src/rose_engine.c::rose_engine_predict_vector_traced`（515 `q_scaled`、525 `heap_init` → `calloc`、530 `sorted` malloc） | 未实测；预期（报告 01）仅为微秒级常数收益（<1%），必须 A/B 实测后才保留；`dist_calcs` 等计数必须逐项不变 | 低。若用 `float scratch[ROSE_MAX_DIM]`（`ROSE_MAX_DIM=4096`，`c/include/rose_types.h:23`）栈占用 16 KiB；大 K/大 dim 必须保留堆回退；不改 SPEC；不改签名 | 是（门禁验证） | **ADOPT_WITH_GUARD**（仅当 bench 可测收益且 ASan/UBSan 全绿；否则回滚） |
| U15（01-C5） | 检索/C | 无需改代码：已有 CLI `rose_engine bench/predict-one/trace-one --leaf-size`（`c/include/rose_types.h:17` `ROSE_DEFAULT_LEAF_SIZE 16u` 不变） | 实测（既有 `artifacts/optimization/leaf_size_sweep.json`）：leaf=64 BallTree `43.19950000196695 ms` vs leaf=16 `47.652000002563 ms`（约 −9.3%）；平均距离/查询 `740.7020408163265` vs `703.361224489796`（+5.3%）；6 档等价门禁全部 PASS | 低。**严禁把默认 16 改成 64**；高平均距离在更大 N 上可能抵消收益；数据依赖；不改 SPEC（显式运行参数） | 是 | **ADOPT_WITH_GUARD**（仅显式 `--leaf-size 64` 运行参数，默认 16） |
| U16（03-1） | 打包 | 不改仓库文件：在仓库外临时目录执行 `cmake -S <repo> -B /tmp/rose-cmake -DROSE_SANITIZE=OFF && cmake --build /tmp/rose-cmake -j2`（`CMakeLists.txt:1-61` 已有 C11 flags，但没有 `enable_testing()`/`add_test()`） | 预期（报告 03）：验证 CMake 构建路径与脚本 flags 一致；无性能收益；5–20 秒估算 | 低。Windows 当前无 `cmake` 命令（本次 `Get-Command cmake` 为空）；只能在 WSL 执行；临时目录必须在仓库外；不改 SPEC | 是 | **ADOPT_WITH_GUARD**（可选工程校验） |
| U17（04-C7） | 测试 | `CMakeLists.txt` 末尾增加 `include(CTest)` 与 `add_test(NAME rose_engine_test_ds COMMAND rose_engine test-ds)`、`add_test(NAME rose_engine_test_ae COMMAND rose_engine test-ae --e-dist 2.0 --trace)` | 预期（报告 04）：`ctest` 可发现 2 个原生测试；无运行时性能收益 | 低–中。仅 WSL 有 CMake 4.2.3；新增 `build_ctest/` 需清理；不替代 `scripts/build.ps1`/`build.sh` 主路径；不改 SPEC | 是 | **ADOPT_WITH_GUARD**（可选，不纳入必做） |
| U18（03-9） | 运行时 | 保持既有 `scripts/eval_channels_last.py` 与 `artifacts/optimization/channels_last_probe.json`；不改变模型/默认布局（`rose_detect/encoder.py` 保持 contiguous） | 实测（既有 JSON）：batch=64 contiguous `99.06454999872949 ms` vs channels_last `101.39365000213729 ms`（0.977×）；batch=1 `4.471500000363449` vs `4.398850000143284 ms`（1.017×）；max abs diff `2.9802322387695312e-08`；结论 `channels_last_faster_on_both_batch_sizes=false` | 低；不引入任何改动；不改 SPEC | 是（已有证据） | **ADOPT**（保留负结论，不启用 channels_last） |
| U19（02-C1） | 度量学习 | 不改源码；只读诊断 `build/rose_engine.exe trace-one`（样本 2423/R02422）与 `rose_detect/features_io.py::read_feature_bank/read_scaler_bin/apply_scaler_like_c` | 实测（报告 02）：`R02422` Top-5（及只读扫描 Top-10）全为 label=3 健康叶，Top-1 `0.0434638711`（sample 7852）；最近 class 4 距离 `1.4896888128`（sample 8403）；类间隔 `1.4462249417`；全 TEST Top-1 距离 mean=`0.0161035254`、p95=`0.0312520449`、p99=`0.0544198079`、max=`0.3045121221`；最小正确类间隔 `0.0349467624` | 低；这是 TEST 上只读诊断，不得据此调参；输出只写 `$env:TEMP`；不改 SPEC | 是（只读；已完成） | **ADOPT**（保留为证据） |
| U20（02-C2） | 度量学习 | 不改源码；使用既有 `validate/selection_table.json` 与 `build/rose_engine.exe predict-batch` 做 K/β 只读稳健性核验 | 实测（报告 02）：VAL 14 组全 `245/246`；TEST `K∈{1,3,5,7,9,11,15} × β∈{0.0,0.5}` 14 组全部 `489/490`，唯一误分均为 `R02422`；正式选参仍为 `K*=1, β*=0.0` | 低；测试输出仅写临时目录；不能替代 VAL 选参；不改 SPEC | 是（只读；已完成） | **ADOPT**（归档证据） |
| U21（02-C3） | 度量学习 | 不改源码；保留 `artifacts/optimization/tta_ensemble_probe.json` 与 `docs/OPTIMIZATION_REPORT.md` 负结论；`scripts/eval_improvements.py::run_tta_ensemble` 仅作只读复现 | 实测（既有 JSON）：4 个 TTA 变体全部 `489/490`；距离融合/特征拼接 `w=0.0` 为 `481/490`，`w=0.1/0.2/0.3/0.5/1.0` 全部 `489/490`；`conclusions.decision="keep plain single-view 256-d prediction; reject TTA and cross-track fusion (no TEST accuracy gain)"` | 低；**禁止上线 TTA/跨轨融合**；不得用 TEST 选择最佳变体；不改 SPEC | 是（已有结论） | **ADOPT**（归档负结论并禁止上线） |
| U22（01-C2） | 检索/C | `c/include/rose_balltree.h:27-41` `MetricBallTree` 新增 `float *centers_f32`；`c/src/rose_balltree.c::bt_reserve_nodes`/`bt_build_node`/`bt_compute_leaf_geometry`/`dist_to_center`/`bt_free`/`bt_extra_bytes_meta`；同步 `README.md:380/382/385/386`、`tests/test_report.py:304-310` | 实测（报告 01）：WSL 单独 C2：BallTree `45.328 → 40.307 ms`（−11.1%）；MinGW C1+C2：BallTree `49.615 → 18.918 ms`（相对 C1 29.750 再降 36.4%，相对基线 2.62×）；WSL C1+C2：BallTree `45.328 → 17.671 ms`（相对 C1 21.878 再降 19.2%）。内存 `balltree_meta_bytes` `4,571,216 → 6,668,376`（+2,097,160 B） | **高（契约）**：修改 `docs/SPEC.md:337-351` 冻结结构体；`sizeof(MetricBallTree)` 本次实测 `80`，新增指针后 `88`；`artifacts/evidence/c11_test_ds.json` 的 S1 快照 `extra_meta_bytes=2400/extra_total_bytes=2528` 将变为 `2408/2536`；`bt_extra_bytes_meta`（852-861）公式与所有内存字段变化；需按 `docs/SPEC.md:716-717` 申请契约变更 | 否（需 Supervisor/甲方批准冻结结构变更；本轮不做） | **REJECT**（本轮；若未来批准改 SPEC §5.2 再评估） |
| U23（01-C3） | 运行时 | `scripts/build.ps1:12-19`、`scripts/build.sh:7-11`、`CMakeLists.txt:29-36,50-57` 的 `-O2` 改 `-O3` 做 A/B（不改源码） | 实测（报告 01，MinGW 8.1 临时基线）：Linear `433.153 → 431.503 ms`（约 −0.4%），BallTree `49.615 → 46.433 ms`（约 −6.4%）；WSL GCC 15.2 主循环仍为标量 | **违反 `docs/SPEC.md:260/727` 固定 `-O2`**；需全量重新验证 `test-ds`/`verify-equiv`/`bench`/ASan；收益小且与 C1 交互 | 否（需批准修改构建契约） | **REJECT** |
| U24（02-C5） | 度量学习 | `rose_detect/encoder.py` 新增 CosFace/CurricularFace/ProxyAnchor/Multi-Similarity/InfoNCE 损失并替换 `_train_epoch_full`/`_train_epoch_cached_neck` 中的 `ArcFaceHead`/`SupConLoss`；需重训并重新出特征库 | 未实测；理论上 TEST 最多 `+1/490 = +0.2041 pp`（即 490/490），无任何证据；当前 VAL 已 `245/246` 饱和 | **高**：需重训全部 8,585 行 × 多 epoch；可能破坏现有 489 个正确样本；`docs/SPEC.md:499-500` 禁止用 TEST 选模；`docs/SPEC.md:35` 永久去头红线；需同步冻结契约文档 | 否（需重训） | **REJECT** |
| U25（02-C6） | 度量学习 | 新增教师-学生蒸馏代码（`rose_detect/encoder.py` 或新脚本），教师为当前 `MetricEncoder`；需训练学生并重新做去头审计 | 未实测；公开证据仅为压缩（MobileNet-0.25 Recall@1 27.5%→44.6%、EmbedDistill 1/10 学生保留 95–97% 教师性能，报告 02 §3.3）；当前 28.35M 参数不是在线瓶颈（在线热路径为 C11 检索 47.277 ms 中位） | **高**：新增训练链路与超参；学生可能低于 489/490；需重训；无模型体积/延迟硬约束；不改则无收益 | 否（需重训；仅未来压缩项目） | **REJECT**（当前不做） |
| U26（03-7） | 运行时 | 新增 `scripts/probe_torch_compile.py`，对 `MetricEncoder` 比较 eager / `torch.compile(mode="default")` / `mode="reduce-overhead"`，输出 `work/optimization_probe/*.json`；不改 `rose_detect/` 默认路径 | 未实测；报告 03 引 PyTorch CPU 博客多线程几何平均 1.20×–1.73×（TorchBench 1.39×、Hugging Face 1.20×、TIMM 1.73×），但那是 Intel CPU 基准，不能外推到本机 ConvNeXt-Tiny；当前编码器不是在线瓶颈 | 中高：冷启动/重编译、融合改变浮点顺序（需重测 1e-5 门限）、`reduce-overhead` 增内存、Windows Inductor 依赖本地编译器；仅隔离探针，不进主线 | 是（只读探针） | **REJECT**（主线不采纳；如做仅作隔离探针） |
| U27（04-C6） | 测试 | `scripts/build_report.py::main` 增加 `--check` 与 `missing`/`errors` 摘要字段（当前 69-80 行无条件调用 `build_dashboard`） | 预期（报告 04）：只读校验现有 HTML 的 bytes/sha256 与 `build_report.log`、内嵌文档、section/image 数；约 0.4 s 估算 | 低；与 U04（C5）功能重叠；增加脚本 CLI 面；不改 SPEC | 是 | **REJECT**（已有 C5 覆盖，避免重复维护） |
| U28 | 检索 | 用 HNSW / IVF / IVF-PQ / OPQ / LSH 替换精确检索（例如新增索引模块并改写 `rose_detect`/`c` 检索路径） | FAISS wiki 原文：唯一能保证精确结果是 `IndexFlatL2`/`IndexFlatIP`；HNSW 为 approximate KNN；PQ 有损压缩。当前 `verify-equiv` 要求 0 差异、`max_distance_diff≤1e-9`，任何近似都会失败 | **违反 `docs/SPEC.md:555/558` 等价门禁与 `docs/SPEC.md:475` 单变量控制红线**；需新结构/参数；不改善精确性 | 否 | **REJECT** |
| U29 | 检索 | 用 KD-Tree 或 VP-Tree 替换 `MetricBallTree`（`c/src/rose_balltree.c` 及冻结头 `c/include/rose_balltree.h`） | scikit-learn 文档：KD tree 在 D>15 时 `auto` 直接选 brute，`D>20` 成本趋近 `O[DN]`；arXiv:1910.02478：KD-tree/VP-tree/cover-tree 只在低维表现好。当前 `dim=256`、`n_train=8585`，`prune_rate=0.232266` | **违反 SPEC §5.2 冻结结构与全部不变量/追踪字段**；无证据优于当前双边球树下界 + 叶内反三角剪枝 | 否 | **REJECT** |
| U30 | 运行时 | 在 `scripts/build.ps1`/`build.sh`/`CMakeLists.txt` 加入 `-ffast-math`/`-Ofast`/`-fassociative-math`/`-funsafe-math-optimizations`/`-freciprocal-math` | GCC 官方文档：`-ffast-math` 可能对依赖 IEEE/ISO 数学规则的程序产生不正确输出；`-fassociative-math` 违反 ISO C/C++ 并可能改变结果；`-freciprocal-math` 损失精度。会破坏 0 差异门禁、`ROSE_TIE_TOL=1e-12` 与 NaN/确定性 | **违反 `docs/SPEC.md:473-475`（真实欧氏距离、double 累加）与等价门禁** | 否 | **REJECT** |
| U31 | 运行时 | 全局追加 `-mavx2` 或 `-march=native`（不加 intrinsics） | 报告 01 本地实测：GCC 15.2 `-O2 -mavx2` 主循环仍标量，仅尾循环 `vmulpd`，收益≈0；`-march=native` 绑定构建机，无 AVX2 CPU 会非法指令崩溃 | **违反 `docs/SPEC.md:260/727` 固定编译选项**；破坏可移植性 | 否 | **REJECT** |
| U32 | 检索/C | `c/src/rose_scaler.c::rose_l2_distance` 改为 8 路 `double` 累加器（循环步长 8、树形合并） | 实测（报告 01 run D，WSL GCC 15.2 `-O2 -fno-tree-vectorize`）：8 路 `60.371 ms` vs 4 路 `59.918 ms`，`0.992×`（无收益）；改变浮点求和顺序，不能保证位级等价 | **违反等价验证与 double 累加口径的风险**；尾循环/代码体积增大；Stack Overflow S10/S12 与 NumKong 建议避免过度展开 | 是但无收益 | **REJECT** |
| U33 | 检索/C | `c/src/rose_scaler.c::rose_l2_distance` 参数加 `restrict` | 实测（报告 01，WSL GCC 15.2 `-O2`）：加/不加 `restrict` 汇编 `diff` 为空（IDENTICAL）；该函数只读 `a/b`，无写回别名需要消除；收益 0% | 若未来调用者传入重叠缓冲区则为 UB；无收益 | 是 | **REJECT** |
| U34 | 检索/C | 对 `rose_l2_distance` 或 `bench` 做 loop interchange / 批量查询分块 | `rose_l2_distance` 只有单层 `dim` 循环，没有可交换的嵌套循环；`predict-one` 单查询，`bench` 是 490 次独立调用；批量 API 需重构接口与基准口径 | 改变 API/基准口径可能违反 SPEC；无实测收益 | 否（需改基准/接口） | **REJECT** |
| U35 | 运行时 | 对单个查询的距离计算/训练样本扫描使用多线程或 OpenMP（`rose_engine.c` / `rose_scaler.c`） | 报告 01：单查询 n=8585 仅约 703 次距离计算，线程开销大于收益；会改变纯 C11 计时口径与 `OpsCounter` 确定性 | **违反 `docs/SPEC.md:558` 纯 C11 内部 3 次重复计时与确定性计数**；无收益 | 否 | **REJECT** |
| U36 | 检索/C | 在球树结点中增加每维 min/max（AABB 包围盒）下界，需扩展 `BallNode`/`MetricBallTree` | 未实测；报告 01 估计每结点额外 O(D) 计算（256 维 gap）与约 `2048×256×2×4 ≈ 4 MiB` 内存；高维多数维 gap=0，收益不确定且可能更慢 | 若加字段则违反 `docs/SPEC.md:337-351` 冻结结构；无证据前不应做 | 否 | **REJECT** |
| U37 | 检索/C | 把 `MetricBallTree.centers_pool` 从 `double *` 改为 `float *` | 报告 01：虽可减半质心内存，但直接改冻结字段类型会破坏 `bt_dump_state_json` 与所有读取 double 质心的代码/快照；即使 C2 获批也应新增 `centers_f32` 镜像而不是改类型 | **违反 SPEC §5.2 冻结结构与快照契约** | 否 | **REJECT** |
| U38 | 检索/C | 用 `float` 累加平方差（8 路 float SIMD 等）替代 `double` 累加 | 报告 01/NumKong：Float32 输入应 upcast Float64 累加才可降低 5–10× 误差；float 累加可能改变距离末位、触发 1e-9 等价门禁与 1e-12 破平问题 | **违反 `docs/SPEC.md:473-475`“使用 double 累加平方差”** | 否 | **REJECT** |
| U39 | 检索/C | 将 `c/include/rose_types.h:17` `ROSE_DEFAULT_LEAF_SIZE` 从 `16u` 改为 `64u`（或把 `--leaf-size 64` 设为默认） | 实测（报告 01/既有 `leaf_size_sweep.json`）：leaf=64 BallTree `43.19950000196695 ms` vs leaf=16 `47.652000002563 ms`（−9.3%），但平均距离 `740.7020408163265` vs `703.361224489796`（+5.3%） | **违反 SPEC 默认 16**（`docs/SPEC.md:350` 注释与 `c/include/rose_types.h:17`）；只能作为显式参数（U15） | 否 | **REJECT** |
| U40 | 运行时 | 引入 ONNX Runtime / OpenVINO / TensorRT 或 PyTorch/ORT 量化作为主推理后端，替换 `rose_detect/encoder.py` 的 PyTorch eager 路径 | 报告 03：ORT 量化官方明确不是无损（“Quantization is not a loss-less transformation”）；ORT CUDA EP 默认 `use_tf32=1`；TensorRT 默认 TF32、FP16/INT8 有精度损失；OpenVINO 面向 Intel CPU/GPU；当前在线热路径是 C11 检索（47.277 ms），PyTorch 仅离线建库/单图入口 | **改变数值路径，需重做 3.725e-08/1e-5 一致性、去头与验收**；新增依赖/版本耦合；无当前实测收益 | 否 | **REJECT**（当前主线） |
| U41 | 打包 | 用 PyInstaller `--onedir`/`--onefile` 作为主交付方式（替代 dist 目录 + `bootstrap.py`） | 报告 03：torch/torchvision 收集复杂、包体巨大、onefile 每次解压启动慢；官方文档说明输出绑定操作系统与 Python 版本；PyInstaller 不打包 glibc | 高维护复杂度；隐藏导入遗漏风险；无必要（显式 dist + `-I` 已隔离）；不改 SPEC 但增加交付风险 | 是（技术可行） | **REJECT**（不作为主交付；可选二次封装） |
| U42 | 可视化 | 引入 Gradio / Streamlit / FastAPI + Jinja2 作为报告/交付主入口 | 报告 04：Gradio 默认本地服务 `http://127.0.0.1:7860`；Streamlit 需 `streamlit run` 本地 server、交互触发整脚本重跑；FastAPI 需 uvicorn/模板目录；当前离线单文件 HTML 无服务、无外链 | 与“断网双击打开、单文件可哈希归档”的交付契约不符；新增依赖与端口；当前报告已 10 章节/33 图/0 外链 | 是（技术可行） | **REJECT**（主入口；未来上传推理可另行薄包） |
| U43 | 可视化 | 把主图换成 Plotly 交互图 | Plotly 官方文档：默认 `write_html` 内联 Plotly.js，文件 5MB+；静态导出需 Kaleido ≥1.0 + Chrome/Chromium | 体积暴涨、破坏 300 DPI PNG 与零外链验收口径；当前整页 11,371,469 bytes 已含 8 张 PNG + 25 张 JPEG | 是（技术可行） | **REJECT** |
| U44 | 测试 | 用 pytest-benchmark 或 Google Benchmark 替代 `rose_engine bench` 的 C11 3 次 trial 中位数与 `microbench_distance.c` | pytest-benchmark README 原文：“This plugin benchmarks functions and only that”；Google Benchmark 需 C++17 与 Google Test；当前项目纯 ISO C11 | **违反 `docs/SPEC.md:260` 纯 C11、无 C++ 依赖**；计时统计口径与 SPEC 冻结的 3 次中位数不一致 | 是（需 C++ 工具链） | **REJECT** |
| U45 | 测试 | 把 Hypothesis 加入必跑测试链 | 报告 04：本机 Windows 实测 `ModuleNotFoundError: No module named 'hypothesis'`，`requirements.txt` 未锁定；现有 66 项 Python 测试 + 34 项 C 测试已覆盖核心路径 | 新增非确定性依赖与运行时间；可能 flaky；不改 SPEC 但增加供应链 | 是（需安装） | **REJECT**（可作为可选固定 seed 测试） |
| U46 | 测试/可视化 | 把 66 项 unittest 迁移为 pytest 纯函数风格；新增第 11 个顶级 section；全量嵌入 `leaf_raw/*.json` 与 `microbench_distance.c`；用 `assert()`/CUnit/GoogleTest 替换 `c/src/rose_tests.c` 的 `TestCtx/t_record`；新增重跑训练/全量推理慢测试；把 base64 图拆成外部文件或 CDN | 报告 04：现有 README/日志命令为 `python tests\test_*.py`，`tests/test_report.py:39-50/670` 锁定 10 sections，`leaf_size_sweep.json` 的 `rows` 已含 6 档摘要，`TestCtx/t_record` 输出结构化 JSON 且 `test-ds` 34/34，MDN 文档确认 `data:` URL 适用于内嵌且当前 11.37MB 远低于浏览器限制 | 增加维护面/破坏测试/报告口径；`assert()` 在 `NDEBUG` 下失效且首个失败即 abort；无收益 | 是（技术可行） | **REJECT** |
| U47 | 度量学习/测试 | 用 TEST 调 `K`、`β`、阈值、TTA 权重或融合权重；为唯一误分 `R02422` 做单样本特例/类别阈值；上线 TTA 或跨轨融合；重新开启 TF32 或绕过永久去头/使用 logits；不重训直接改 SupCon 温度/权重 | 报告 02：TEST 14 组 `(K, β)` 全部 `489/490`；TTA 4 变体 `489/490`；融合 `w=0` `481/490`、其余 `489/490`；`R02422` 最近真实虫孔 `1.4896888128` vs 健康叶 `0.0434638711`，全 TEST 最小正确类间隔 `0.0349467624`；+1 样本 `+0.2041 pp`。当前单图/批量最大特征差 `3.725e-08`（`artifacts/predict_batch/online_offline_consistency.json`，报告 02 引用） | **违反 `docs/SPEC.md:499-500` TEST 隔离、`docs/SPEC.md:35/219-223/737` 去头与零分类头红线**；会造成选择泄露/数值不稳定；无证据提升 | 否（明确禁止） | **REJECT** |

---

## 3. 重点裁决

### 3.1 AVX2 距离核（报告 01 C1）

#### 3.1.1 契约原文（逐字引用）

`docs/SPEC.md:260` 原文：

> 全部数据结构严格采用 **ISO C11**（`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`）纯标准库自主实现，**禁用变长数组（VLA）、禁用 POSIX 专属头泄露、禁用第三方 C 数据结构库**。

`docs/SPEC.md:35` 相关原文（该行完整表格行）：

> | **预训练与训练合规红线** | 深度网络在**仅增强后的 `TRAIN` 集合**上进行监督度量表征微调以大幅提升花叶病害判别率，但在导出特征提取器前**必须永久剥离临时训练分类头**，推理阶段仅输出纯视觉嵌入向量；**严禁**直接使用预训练模型或神经分类头输出作为最终分类结果，**严禁**调用 `scikit-learn`/`FAISS` 等现成库替代核心分类器与自编数据结构。 |

`docs/SPEC.md:473-475` 原文：

> - **唯一底层距离核 `rose_l2_distance(const float *a, const float *b, uint16_t dim, OpsCounter *ops)`**：
>   使用 `double` 累加平方差并返回真实欧氏距离 $\sqrt{\sum_{j=0}^{D-1}(a_j - b_j)^2}$，同时递增 `ops->dist_calcs`。
>   - **严格单变量控制红线**：所有等价检索后端**必须调用完全相同的 `rose_l2_distance` 函数**，严禁仅对比较组启用提前终止或独占指令优化。

`docs/SPEC.md:555` 原文：

> | `rose_engine verify-equiv` | `--bank <FEATURE_BANK_BIN>` `--k <K>` `--beta <B>` `--modes linear,balltree[,fullsort]` | 逐样本核对全量 `TEST` 的预测类别、Top-$K$ 编号序列与距离（误差 $\le 10^{-9}$），发现任何差异返回非零退出码 `ROSE_ERR_EQUIVALENCE`。 |

`docs/SPEC.md:558` 原文：

> | `rose_engine bench` | `--bank <FEATURE_BANK_BIN>` `--k <K>` `--beta <B>` `--leaf-size 16` `--trials 3` `--out <BENCH_JSON>` | 先过 100% 等价门禁，再于纯 C11 内部执行 3 次重复计时取中位数（主实验 `Linear+Heap vs BallTree+Heap` + 辅实验 `SeqScan vs Hash` 与 `FullSort vs Heap` + 多规模 $N$ 曲线），输出完整 `BENCH_JSON`。 |

`docs/SPEC.md:727` 原文：

> 1. **C11 严苛零警告编译**：`CMake >= 3.16`，采用 `-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror` 编译 `librosecore` 与独立可执行程序 `rose_engine`，禁用 VLA 与 POSIX 专属头泄露，零错误零警告。

`docs/SPEC.md:716-717` 原文：

> 1. **契约只读铁律**：Wave 1/2 全部 `Worker` 严禁单方面修改 `Supervisor` 在 Phase 0 冻结的 C11 头文件、二进制文件头与 JSON 协议字段。
> 2. **变更升级仲裁**：任何 `Worker` 发现契约缺陷须向 `Supervisor` 提交变更申请；由 `Supervisor` 统一修订冻结契约并同步全部受影响 `Worker` 与 `Critic`。

#### 3.1.2 裁决分析

1. **“标准库”的严格含义**：C11 的“标准库”（ISO/IEC 9899:2011 §7）不包含 `<immintrin.h>`；`__attribute__((target("avx2")))` 与 `__builtin_cpu_supports` 是 GCC/Clang 编译器扩展，不是 ISO C11 语法。`-std=c11 -Wpedantic -Werror` 能零警告编译（本次已实测），只说明 GCC 把 `__attribute__`/`__builtin_*` 当作实现命名空间扩展接受，不等于它们是 ISO C11 标准。因此，**默认构建启用 AVX2 分支不能算“纯标准库实现”**。
2. **“禁用 POSIX 专属头泄露”不是对其他平台头的许可**：该条是额外禁令，不能反推 `<immintrin.h>` 合法。
3. **单变量控制红线未被破坏**：所有检索后端仍调用同一个 `rose_l2_distance`（`c/src/rose_scaler.c:9-36`），宏保护只在函数内部增加静态内核与运行时派发，不改变签名、不改变计数（每次调用仍只 `ops->dist_calcs += 1u`）。
4. **数值等价性有实测支撑**：报告 01 实测 549,440 个随机距离对 0 个位级不一致，`verify-equiv` 0 差异、`max_distance_diff=0`；四路 lane 与标量 `s0..s3` 一一对应，`(s0+s1)+(s2+s3)` 合并顺序一致，`_mm256_zeroupper()` 必须保留（报告 01 实测：MinGW 8.1 缺少该调用时 0.808×，加上后 3.366×）。本次临时探针也在两套编译器上验证了位级一致（见下）。
5. **约束必须默认关闭**：如果作为默认实现，就违反了 `docs/SPEC.md:260` 的字面要求，并可能需要 `docs/SPEC.md:716-717` 的契约变更流程。**因此明确表态：拒绝默认启用；接受默认关闭的编译期 opt-in 分支作为折中。**

#### 3.1.3 本次现场可行性探针（真实命令与输出）

在系统临时目录（不在仓库内）构造与报告 01 相同机制的 `probe.c`，分别用 MinGW gcc 8.1.0 与 WSL gcc 15.2.0 编译 3 个变体（未定义宏、`-DROSE_ENABLE_AVX2_KERNEL=0`、`-DROSE_ENABLE_AVX2_KERNEL=1`），flags 与 `scripts/build.ps1:12-19` / `scripts/build.sh:7-11` 一致（`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`），并比较 `dim ∈ {1,2,3,4,5,7,16,255,256}` 共 36,864 对随机 `float` 向量与标量核的 `double` 结果位级一致性。真实输出：

```text
# Windows / MinGW gcc 8.1.0
default_build_exit=0
macro0_build_exit=0
avx2_build_exit=0
backend=pure-c11-default-build avx2_supported=-1 checked=36864 mismatches=0
backend=pure-c11-default-build avx2_supported=-1 checked=36864 mismatches=0
backend=avx2-enabled-build avx2_supported=1 checked=36864 mismatches=0
default_run_exit=0
macro0_run_exit=0
avx2_run_exit=0
temp_cleaned=True
```

```text
# WSL / gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0
default_build_exit=0
macro0_build_exit=0
avx2_build_exit=0
backend=pure-c11-default-build avx2_supported=-1 checked=36864 mismatches=0
backend=pure-c11-default-build avx2_supported=-1 checked=36864 mismatches=0
backend=avx2-enabled-build avx2_supported=1 checked=36864 mismatches=0
default_run_exit=0
macro0_run_exit=0
avx2_run_exit=0
temp_cleaned=yes
```

> 说明：探针代码中的 AVX2 分支使用 `#if defined(ROSE_ENABLE_AVX2_KERNEL) && ROSE_ENABLE_AVX2_KERNEL && defined(__GNUC__) && (defined(__x86_64__) || defined(__i386__))` 包裹 `#include <immintrin.h>`，内核为 `__attribute__((target("avx2")))` 静态函数，循环内 `_mm256_cvtps_pd(_mm_loadu_ps(...))`、`_mm256_sub_pd`、`_mm256_mul_pd`、`_mm256_add_pd`，返回前 `_mm256_zeroupper()`，尾部保留标量循环。临时文件与可执行文件均已删除。

#### 3.1.4 明确的采纳边界（必须写入 Worker 任务）

- **默认核**：纯 C11 4 路标量实现，二进制中不得包含 AVX2 路径（当前 `build/rose_engine.exe` 用 `objdump -d` 实测 `ymm` 匹配 0 次、`vzeroupper` 0 次，可作为对照）。
- **可选分支**：宏名 `ROSE_ENABLE_AVX2_KERNEL`，默认未定义/`0`；保护条件必须包含 `defined(__GNUC__)` 与 `(defined(__x86_64__) || defined(__i386__))`（MSVC 不定义 `__GNUC__`，自动走纯 C11；不要保留只有 `__builtin_cpu_supports` 却无 GCC/Clang 保护的 `_M_X64` 分支）；`<immintrin.h>` 只能在该保护块内 include；运行时检查 `__builtin_cpu_supports("avx2")`；`_mm256_zeroupper()` 不可省略；不得修改 `docs/SPEC.md:260/727` 的编译 flags；不得全局加 `-mavx2`/`-march=native`。
- **双构建门禁**：默认构建与 `-DROSE_ENABLE_AVX2_KERNEL=1` 构建都必须零警告并满足：`test-ds` 34/34；`verify-equiv` `ok=true, status=0, samples_checked=490, differences=0, prediction_mismatches=0, topk_mismatches=0, max_distance_diff<=1e-09`；`bench` `equivalence_gate` PASS，且 `avg_dist_calcs` 为 Linear `8585`、BallTree `703.36122448979597`，`comparisons` 为 `4331600/346751`，`swaps_or_moves` 为 `8305/2939`，`nodes_visited=122846`，`nodes_pruned=28533`，`points_pruned_annular=114293`，`prune_rate=0.23226641486088273`。
- **若 Supervisor 或甲方要求默认开启**：必须先按 `docs/SPEC.md:716-717` 提交契约变更、修订 `docs/SPEC.md:260` 与 `727`（以及 README/报告口径）后再改默认宏；在修订前默认必须为纯 C11。

### 3.2 C2 球树质心 float 镜像：修改冻结结构与内存字节口径不值得

**裁决：本轮 REJECT，不做。**

依据：

1. **冻结契约**：`docs/SPEC.md:337-351` 定义了 `MetricBallTree` 的完整字段（与 `c/include/rose_balltree.h:27-41` 一致）；`docs/SPEC.md:716-717` 规定 Worker 不得单方面修改 Phase 0 冻结的 C11 头文件，变更需向 Supervisor 提交申请。
2. **收益是真实但次要的**（报告 01，实测于临时副本）：
   - 仅 C2（WSL GCC 15.2）：BallTree `45.328 → 40.307 ms`（−11.1%），Linear `440.436 ms`（无变化）。
   - C1+C2（MinGW 8.1）：BallTree `49.615 → 18.918 ms`（相对基线 2.62×；相对单独 C1 的 `29.750 ms` 再降 36.4%）；Linear `200.304 ms`（相对基线 2.16×）。
   - C1+C2（WSL GCC 15.2）：BallTree `45.328 → 17.671 ms`（相对基线 2.57×；相对单独 C1 的 `21.878 ms` 再降 19.2%）；Linear `158.581 ms`。
3. **代价扩散到冻结契约与全部证据口径**：
   - `c/include/rose_balltree.h:27-41` 新增 8 字节指针；本次实测 `sizeof(MetricBallTree)=80`，修改后为 `88`。
   - `c/src/rose_balltree.c:852-861` `bt_extra_bytes_meta` 公式需增加 `node_capacity * dim * sizeof(float)`；`artifacts/exp2/bench.json` 的 `balltree_meta_bytes` 从 `4,571,216` 变为 `6,668,376`（+2,097,160 B），`balltree_total_extra_bytes` `21,348,432 → 23,445,592`，`index_meta_bytes` `13,970,200 → 16,067,360`，`index_total_extra_bytes` `30,747,416 → 32,844,576`（报告 01 §7.2 实测）。
   - `artifacts/evidence/c11_test_ds.json` 的 S1 快照当前 `extra_meta_bytes=2400`、`extra_total_bytes=2528`（本次读取确认），因 `sizeof(MetricBallTree)` +8 将变为 `2408/2536`，`test-ds` 输出会变化。
   - 需同步 `README.md:380/382/385/386`、`tests/test_report.py:304-310` 的合成夹具数字以及重新生成 `artifacts/exp2/bench.json` 等。
4. **结论**：C1 本身在本裁决下默认关闭，C2 只是 C1 之上的次级优化；为约 11%–36% 的 BallTree 收益改动冻结结构、内存口径和文档/测试链，风险与维护成本不成比例。只有在 Supervisor 正式修订 SPEC §5.2 并决定启用 C1/C2 时才值得重新立项。

### 3.3 度量学习 / 重训：保持现有模型不变

**裁决：是，保持现有模型（`artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt`）不变，不做任何重训。**

依据（均来自真实文件/产物）：

1. **当前模型已达当前数据/协议下的高位**：metadata `best_epoch=8`、`best_val_acc=0.9959349632263184`（245/246）、`num_params_total=28,346,208`、`checkpoint_sha256=0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a`；VAL 246 张的 14 组 `(K, β)` 全部 `245/246`（`0.9959349593495935`），按规则选 `K*=1, β*=0.0`；TEST 490 张 `predict_batch`: `total=490, correct=489, accuracy=0.9979591836734694`，宏平均召回 `0.9976190476190476`。实验一四轨准确率：`traditional 450/490 (0.9183673469387755)`、`deep_frozen 481/490 (0.9816326530612245)`、`deep_trained 489/490 (0.9979591836734694)`、`deep_trained_orig_only 489/490 (0.9979591836734694)`。
2. **推理侧所有选项已测尽且无收益**：VAL 14 组、TEST 14 组 `(K, β)` 全部不变（`489/490`）；4 个 TTA 变体全 `489/490`；距离融合与特征拼接 `w=0.0` 为 `481/490`，`w=0.1/0.2/0.3/0.5/1.0` 全 `489/490`；`artifacts/optimization/tta_ensemble_probe.json` 机器结论明确 `keep plain single-view 256-d prediction; reject TTA and cross-track fusion (no TEST accuracy gain)`。
3. **唯一误分 `R02422` 不是可在推理侧安全修正的边界样本**：Top-5（及 Top-10）近邻全为 label=3 健康叶，Top-1 距离 `0.0434638711`（sample 7852）；最近真实类 label=4 距离 `1.4896888128`（sample 8403）；类间隔 `1.4462249417`；全 TEST 最小正确类间隔只有 `0.0349467624`（sample 183）。为它加阈值或特例必然先伤及大量更近的正确样本。且 +1 个样本仅 `1/490 = 0.2041` 个百分点。
4. **任何损失改动都需重训且违反选择纪律**：当前训练损失是 `ArcFace(s=30.0, m=0.30 rad, 类均衡 α_c∝N_c^-0.5) + 0.3 × SupCon(τ=0.10)`（`rose_detect/encoder.py:294-396,1051-1135`）；CosFace/CurricularFace/ProxyAnchor/Multi-Similarity/InfoNCE 均未实现，必须重训，且只能在 VAL 选模（`docs/SPEC.md:499-500`）；当前 VAL 已饱和，公开文献的增益来自其他数据/规模，不能作为本项目承诺。重训还可能破坏现有 489 个正确样本。
5. **蒸馏只有压缩意义**：报告 02 检索到的收益（MobileNet-0.25 Recall@1 27.5%→44.6%、EmbedDistill 1/10 学生保留 95–97% 教师性能）均为小模型保持检索质量；当前 28.35M 参数不是在线瓶颈（在线热路径是 C11 检索 47.277 ms 中位），无模型体积/延迟硬约束。
6. **硬红线不可触碰**：永久去头、零分类头、推理无 logits、无 `sklearn`/`FAISS` 替代核心（`docs/SPEC.md:35,219-223,737`）必须继续由 `tests/test_encoder.py` 7/7 与去头审计守护；本次不修改编码器与 checkpoint。

### 3.4 成品系统隔离打包：采纳报告 03 方案

**裁决：采纳。** 启动器用 `python -I` 启动 dist 内的 `bootstrap.py`，显式设置 `ROSE_ENGINE` 指向 dist 内引擎，`bootstrap.py` 过滤 `source_repo`、把 dist 根置顶 `sys.path`、断言全部 `rose_detect*` 模块与引擎位于 dist 内；`dist_manifest.json` 记录全部文件 SHA-256 与自检命令。

#### 3.4.1 为什么必须显式设置 `ROSE_ENGINE`

`rose_detect/engine.py:24-52` 的 `resolve_engine` 顺序是：显式 `--engine` → `$ROSE_ENGINE` → `repo_root()/build/rose_engine(.exe)` 及 `build/bin|Debug|Release` → `repo_root()/c/rose_engine*` → `shutil.which("rose_engine")`。在 dist 中，`rose_detect/engine.py` 的 `repo_root()` 是 `dist`，dist 没有 `build/` 或 `c/`，因此不设置 `ROSE_ENGINE` 会报 `FileNotFoundError`（`rose_detect/engine.py:48-52` 原文：`rose_engine executable not found. Build it first ... or set the ROSE_ENGINE environment variable.`）。

#### 3.4.2 最终目录结构

Windows：`C:\Users\13998\Desktop\rose-detect-dist-win`

```text
C:\Users\13998\Desktop\rose-detect-dist-win\
├─ rose-detect.cmd                 # 启动器：设置 ROSE_ENGINE / TORCH_HOME / PYTHONPATH 清空后 python -I bootstrap.py
├─ bootstrap.py                     # 路径隔离 + rose_detect* 导入来源断言 + ROSE_ENGINE 校验 + 调用 rose_detect.cli:main
├─ dist_manifest.json               # schema=rose-detect-dist-manifest/v1；platform=windows-x86_64；含全部 files[] 的 bytes/sha256
├─ engine\
│  └─ rose_engine.exe               # MinGW gcc 8.1.0 编译的 PE x86_64（当前仓库 build/rose_engine.exe 为 248,940 bytes / 41d37931...）
├─ rose_detect\                     # pip wheel + pip install --no-deps --target 的独立包副本
├─ rose_detect-1.0.0.dist-info\
├─ scripts\
│  └─ acceptance_check.py           # 从仓库复制的验收矩阵脚本（不改逻辑）
├─ artifacts\                       # 只读快照（当前 157 文件 / 182,087,598 bytes；含 report/dashboard.html 与 logs/build_report.log）
├─ torch_cache\hub\checkpoints\
│  └─ convnext_tiny-983f1562.pth  # 从 Windows 缓存复制（114,419,221 bytes）
└─ work\                            # 运行输出（训练/测试/自检），可删除重建
```

WSL Linux：`/home/chy/rose-detect-dist-linux`

```text
/home/chy/rose-detect-dist-linux/
├─ rose-detect.sh                   # 启动器：优先 $DIST_DIR/.venv/bin/python，其次 $ROSE_PYTHON，再次 /home/chy/pwnenv/bin/python3；python -I bootstrap.py
├─ bootstrap.py
├─ dist_manifest.json               # platform=linux-x86_64
├─ engine\
│  └─ rose_engine                    # WSL gcc 15.2.0 编译的 ELF x86_64
├─ rose_detect\
├─ rose_detect-1.0.0.dist-info\
├─ scripts\
│  └─ acceptance_check.py
├─ artifacts\                       # 只读快照
├─ torch_cache\hub\checkpoints\
│  └─ convnext_tiny-983f1562.pth
├─ .venv\                            # 推荐：CPU 版 torch==2.15.0+cpu + torchvision 等
└─ work\
```

#### 3.4.3 构建与自检命令

Windows：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_dist.ps1
```

WSL：

```bash
bash /mnt/c/Users/13998/OneDrive/Desktop/123/scripts/build_dist.sh

# WSL 依赖与离线权重（当前实测缺 torchvision 与缓存）
/home/chy/.pyenv/versions/3.13.7/bin/python3 -m venv /home/chy/rose-detect-dist-linux/.venv
/home/chy/rose-detect-dist-linux/.venv/bin/python -m pip install --upgrade pip
/home/chy/rose-detect-dist-linux/.venv/bin/python -m pip install --index-url https://download.pytorch.org/whl/cpu "torch==2.15.0+cpu" torchvision
/home/chy/rose-detect-dist-linux/.venv/bin/python -m pip install "numpy>=1.24" "pillow>=9.0" "matplotlib>=3.7" "scipy>=1.10" "pandas" "scikit-image" pytest
mkdir -p /home/chy/rose-detect-dist-linux/torch_cache/hub/checkpoints
cp "/mnt/c/Users/13998/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth" /home/chy/rose-detect-dist-linux/torch_cache/hub/checkpoints/
```

> 注意：仓库 `requirements.txt:10-13` 固定的是 Windows CUDA 版 `torch==2.11.0+cu128`/`torchvision==0.26.0+cu128`，不可直接装到 WSL CPU 环境；若 CPU 索引没有 `torch==2.15.0+cpu`，去掉 pin 让 pip 解析，并把实际版本写入 `dist_manifest.json`。

Windows 自检（故意不在仓库 cwd）：

```powershell
$DIST = "C:\Users\13998\Desktop\rose-detect-dist-win"
Set-Location C:\
& "$DIST\rose-detect.cmd" --version
& "$DIST\engine\rose_engine.exe" version
& "$DIST\engine\rose_engine.exe" test-ds
& "$DIST\engine\rose_engine.exe" test-ae --e-dist 2.0 --trace
& "$DIST\engine\rose_engine.exe" test-ae --e-dist 1.5
$env:PYTHONPATH = "C:\Users\13998\OneDrive\Desktop\123"   # 必须被 -I 忽略
& "$DIST\rose-detect.cmd" --version
python -I "$DIST\scripts\acceptance_check.py" --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros" --artifacts "$DIST\artifacts" --out-dir "$DIST\work\selfcheck\acceptance_existing"
python -I -c "import hashlib,json,pathlib; r=pathlib.Path(r'C:\Users\13998\Desktop\rose-detect-dist-win'); m=json.loads((r/'dist_manifest.json').read_text(encoding='utf-8')); bad=[x['path'] for x in m['files'] if not (r/x['path']).is_file() or (r/x['path']).stat().st_size!=x['bytes'] or hashlib.sha256((r/x['path']).read_bytes()).hexdigest()!=x['sha256']]; print({'ok':not bad,'checked':len(m['files']),'bad':bad}); raise SystemExit(bool(bad))"
```

WSL 自检：

```bash
DIST="$HOME/rose-detect-dist-linux"
cd "$DIST"
"$DIST/rose-detect.sh" --version
"$DIST/engine/rose_engine" version
"$DIST/engine/rose_engine" test-ds
"$DIST/engine/rose_engine" test-ae --e-dist 2.0 --trace >/tmp/rose_ae2.json
"$DIST/engine/rose_engine" test-ae --e-dist 1.5 >/tmp/rose_ae15.json
PYTHONPATH="/mnt/c/Users/13998/OneDrive/Desktop/123" "$DIST/rose-detect.sh" --version
"$DIST/.venv/bin/python" -I "$DIST/scripts/acceptance_check.py" --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集/ros" --artifacts "$DIST/artifacts" --out-dir "$DIST/work/selfcheck/acceptance_existing"
```

验收（报告 03 §5.11 门禁）：

- `--version` → `rose-detect 1.0.0`；`engine version` → `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}`。
- `test-ds` → `total=34 passed=34 failed=0`；`test-ae --e-dist 2.0` K=3→霜霉病、K=1→健康叶；`--e-dist 1.5` K=3→霜霉病、`tie_break_level=3`。
- 快照 `predict-batch` → `total=490 correct=489 accuracy=0.9979591836734694`；带 `--verify-online-subset 20` 时 `online_offline_passed=true`。
- 快照验收矩阵 → `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}`（注意：快照 manifest 的 `rel_image_key` 相对 `...\选题3-数据集\ros` 生成，必须传 `ros` 子目录）。
- 在设置 `PYTHONPATH` 指向仓库的情况下，仍从 dist 导入（`bootstrap.py` 断言成功）。

#### 3.4.4 对报告 03 方案的补充要求

1. `bootstrap.py` 在 `from rose_detect.cli import main` 之后再重复一次 `sys.modules` 的 `rose_detect*` 来源扫描（原代码 468-481 行仅在 import `rose_detect` 后、import `cli` 前扫描）。
2. `pip wheel` 建议加 `--no-build-isolation`（本次实测 Windows `setuptools 84.2.1`、WSL `setuptools 80.10.2`，均满足 `pyproject.toml:2` 的 `setuptools>=61`，可避免构建时联网）。
3. dist 的 `artifacts/` 快照应在所有仓库产物（包括重建后的 `dashboard.html`、`build_report.log`）定稿之后复制；Windows dist 的 `artifacts` 当前为 157 文件、`182,087,598` bytes。
4. 不要把 `requirements.txt` 原样搬到 WSL；不要把 `...\选题3-数据集` 父目录 manifest 与 `...\选题3-数据集\ros` 的既有 manifest 混用；Windows dist 复用系统 Python 3.12 的 torch（`-I` 不隔离系统 site-packages，只隔离 `rose_detect` 与用户 site），WSL 可用 dist 内 `.venv` 隔离 CPU 依赖。

### 3.5 可视化 / 测试：报告 04 C1/C2/C3/C5（及 C4）的裁决

| 候选 | 裁决 | 依据 |
| --- | --- | --- |
| **04-C1（渲染 `channels_last_probe`）** | **ADOPT** | 当前 `rose_detect/report.py:618-620`、`819-825`、`898-913`、`3244-3253` 只处理 `leaf_size_sweep.json` 与 `tta_ensemble_probe.json`；实测 dashboard 中 `channels_last` 12 次、`channels_last_probe` 5 次全部在 `<pre>` 内，`99.06454999872949` 出现 0 次。结构化渲染后可展示 batch64 `99.06454999872949` vs `101.39365000213729 ms`（0.977×）、batch1 `4.471500000363449` vs `4.398850000143284 ms`（1.017×）、最大差 `2.9802322387695312e-08`、结论 `channels_last_faster_on_both_batch_sizes=false`。`_render_generic_json(channels_last_probe)` 本次实测 `11,669` chars、8 个 `<table>` + 1 个 `<details>`。 |
| **04-C2（优化前后 bench 对照）** | **ADOPT** | 当前 `bench_before_distance_unroll.json` 的 `591.1429999992251` 在 dashboard 出现 0 次；新增 `_render_bench_before_after` 后可展示 Linear `591.1429999992251 → 425.13920000195503 ms`（`1.3904692862867192×`）、BallTree `92.35830000042915 → 47.2774999961257 ms`（`1.9535360373961768×`）、加速比 `6.400540070534844 → 8.992421342854305`。本次已核对前后 8 个确定性字段在 linear/balltree 全部相等；参数 `k=1, beta=0, feat_dim=256, leaf_size=16, trials=3, n_train=8585, n_test_queries=490` 一致。`tests/test_report.py:181-182,263-264` 的 `_synthetic_bench` 用的是优化前数值，真实测试必须断言优化后数值。 |
| **04-C3（嵌入 `CRITIC_REPORT_OPTIMIZATION.md`）** | **ADOPT_WITH_GUARD** | 当前 `CRITIC_REPORT_OPTIMIZATION.md` 未嵌入（dashboard 中出现 3 次仅为其它嵌入文档的文字提及）且不在 `file_index`（79 项）；文件当前 16,798 bytes / 12,899 chars。**报告 04 的测试正则必须修正**：实际 summary 带有 `docs/` 前缀（例如 `docs/OPTIMIZATION_REPORT.md（纯文本）`、`docs/CRITIC_REPORT.md（8542 chars）`、`docs/DELIVERY_RECORD.md（5832 chars）`）。本次实测：用 `stem = rel.split("/")[-1]` 匹配 0 个；用 `re.escape(rel)` 匹配 3 个且 `html.unescape` 后逐字等于磁盘。`_esc`（`report.py:329-335`）会把 `http://` 写成 `http&#58;//`，测试需 `html.unescape`。`tests/test_report.py` 目前尚未 `import html`，需补。 |
| **04-C4（9.4 成品系统与隔离构建）** | **ADOPT** | 当前 dashboard 中 `成品`/`隔离构建`/`独立构建`/`打包`/`可执行` 均为 0 次；`SECTION_SPECS`（`report.py:55-66`）固定 10 个 section，`tests/test_report.py:39-50` 与 `:670`、`README.md:20`、`docs/OPTIMIZATION_REPORT.md:12` 都锁定 10 个章节。因此必须在 §9 内新增 9.4 子节，而不是第 11 个顶级 section。`cli.py` 顶层只 import argparse/json/sys/pathlib/typing，不加载 torch（`build_parser()` 13.4 ms 报告实测）；`build/rose_engine.exe` 缺失时需容忍显示 `（未提供）`。 |
| **04-C5（`tests/test_artifacts_integrity.py`）** | **ADOPT_WITH_GUARD** | 5 个只读测试的实测基础成立：58 个 `artifacts/**/*.json` 全部可解析、耗时 `0.0097 s`；dashboard `11,371,469` bytes 与 `build_report.log` 一致；现有 3 个嵌入文档等于磁盘；3 个 CLI 命令 exit 0（约 57–62 ms）。**必须修正与 C3 相同的 `<summary>` 正则缺陷**，并在 C1–C3 合并后把 `docs/CRITIC_REPORT_OPTIMIZATION.md` 加入 `test_embedded_docs_match_disk`；`test_dashboard_matches_build_log` 依赖最后用 `python -u scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html 1> artifacts\logs\build_report.log`（与 `scripts/reproduce_all.ps1:86` 一致）重建日志。 |
| **04-C6（`build_report.py --check`）** | **REJECT** | 与 04-C5 检查内容重复，增加脚本 CLI 面与维护成本；若未来需要单独只读校验，可在 C5 之外再立项。 |
| **04-C7（CMake/CTest）** | **ADOPT_WITH_GUARD** | 可行的低收益开发便利项；仅 WSL 有 CMake 4.2.3，Windows 无 cmake；不影响现有 `scripts/build.ps1`/`build.sh` 产物。 |

**重建次序（避免哈希自指）**：

1. 先更新 `docs/CRITIC_REPORT_OPTIMIZATION.md` 中旧的 dashboard 哈希描述（第 30、59、90–91 行的 `f7865a...`/`11,371,469` 标注为“优化轮首次生成时的历史快照，后续重建会变化”），或由 Supervisor 决定保留历史值并明确说明。
2. 修改 `rose_detect/report.py` 与测试（C1–C5），确保 `tests/test_report.py`、`tests/test_artifacts_integrity.py` 通过。
3. 最后重建正式产物：`python -u scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html 1> artifacts\logs\build_report.log`；此后不再修改被嵌入文档，否则重新执行本步。
4. 验收：dashboard 10 个 section、33 张 data image、0 个 `http://`/`https://`、`file_index` 82 项（原 79 + `channels_last_probe.json` + `bench_before_distance_unroll.json` + `docs/CRITIC_REPORT_OPTIMIZATION.md`）、`dist/` 快照后续再复制。

---

## 4. 给 Supervisor 的执行计划

### 4.0 任务总览与互斥写域

| 阶段 | Worker 任务 | 允许修改的文件/目录（互斥写域） | 依赖 | 互斥说明 |
| --- | --- | --- | --- | --- |
| Phase 0 | W0 基线备份 | 仓库外 `C:\Users\13998\Desktop\rose-backup-<ts>\`（只复制，不改仓库） | 无 | 最先执行 |
| Phase A | W1 AVX2 默认关闭宏（U13） | `c/src/rose_scaler.c`（+ 重新生成 `build/rose_engine.exe`） | W0 | 不改头文件、不改 build 脚本 |
| Phase A | W2 仪表盘 C1–C5（U01–U05） | `rose_detect/report.py`、`tests/test_report.py`、新建 `tests/test_artifacts_integrity.py`、`artifacts/report/dashboard.html`、`artifacts/logs/build_report.log` | W0、W3 | 不改 `docs/CRITIC_REPORT_OPTIMIZATION.md`；最终重建需在 W3 改完该文档之后 |
| Phase A | W3 文档哈希同步 | `docs/CRITIC_REPORT_OPTIMIZATION.md`（仅标注历史快照/更新时间，不改技术结论） | W0 | 只改这一个文档；必须在 W2 最终重建之前完成 |
| Phase A | W4 成品隔离构建脚本（U06–U08） | 新建 `scripts/build_dist.ps1`、`scripts/build_dist.sh`；输出仅仓库外 `C:\Users\13998\Desktop\rose-detect-dist-win*`、`/home/chy/rose-detect-dist-linux*` | W1、W2 完成后（确保复制的 `artifacts/` 与引擎是最新） | 不改现有 `scripts/build.ps1`、`scripts/build.sh`、`CMakeLists.txt` |
| Phase A（可选） | W5 查询热路径去 malloc（U14） | `c/src/rose_balltree.c`、`c/src/rose_engine.c`（+ 重新生成 `build/rose_engine.exe`） | W0、W1 之后 | 仅当 A/B 有收益才保留；否则回滚 |
| Phase B | W6 Windows 成品 GPU 全流程（U10） | 仅 `C:\Users\13998\Desktop\rose-detect-dist-win\work\fresh_gpu\`（及 `work\selfcheck\`） | W4 完成 | 绝不写仓库 `artifacts/` |
| Phase B | W7 WSL 成品 CPU/GPU 全流程（U11/U12） | 仅 `/home/chy/rose-detect-dist-linux\work\fresh_cpu_neck\`、`fresh_cpu_full\`、`.venv\`、`torch_cache\`、`work\selfcheck\` | W4 完成；U07 依赖准备好 | 绝不写仓库 `artifacts/` |
| 收尾 | W8 终验与记录 | 只读（可在仓库外写记录），不改仓库文件 | W2/W4/W6/W7 | 核对哈希/测试/输出 |

> 注意：仓库没有 Git，无法用 `git diff` 审阅；每个 Worker 在修改前自行保留该文件副本（或由 W0 备份），并在交付时报告修改前后的 SHA-256。

### 4.1 Phase 0：基线备份与哈希（W0）

- **允许写域**：仅仓库外 `C:\Users\13998\Desktop\rose-backup-<timestamp>\`；仓库内只读。
- **命令**：

```powershell
$ts = Get-Date -Format "yyyyMMdd-HHmmss"
$bak = "C:\Users\13998\Desktop\rose-backup-$ts"
New-Item -ItemType Directory -Force -Path $bak | Out-Null
Copy-Item -LiteralPath `
  "C:\Users\13998\OneDrive\Desktop\123\c", `
  "C:\Users\13998\OneDrive\Desktop\123\rose_detect", `
  "C:\Users\13998\OneDrive\Desktop\123\scripts", `
  "C:\Users\13998\OneDrive\Desktop\123\tests", `
  "C:\Users\13998\OneDrive\Desktop\123\docs", `
  "C:\Users\13998\OneDrive\Desktop\123\build", `
  "C:\Users\13998\OneDrive\Desktop\123\artifacts" `
  -Destination $bak -Recurse
Get-FileHash "$bak\build\rose_engine.exe" -Algorithm SHA256
Get-FileHash "$bak\artifacts\report\dashboard.html" -Algorithm SHA256
```

- **验收标准**：备份内 `build/rose_engine.exe` SHA-256 为 `41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f`；`artifacts/report/dashboard.html` SHA-256 为 `f7865a86563829d8a38d4d00d4c28bea92fb21fc70d035e704e50be472b84ed5`；备份内 `artifacts` 为 157 文件、`182,087,598` bytes。
- **回滚方式**：Phase A/B 出现异常时，从 `$bak` 对应文件覆盖回仓库（覆盖后核对 SHA-256；若 `build/rose_engine.exe` 被重新构建，覆盖回原二进制后再运行 `.\build\rose_engine.exe version` 应返回 `1.0.0`）。

### 4.2 Phase A：改进执行（代码修改 + 测试 + 产物重生成）

#### A1（W1）：AVX2 默认关闭的 opt-in 距离核（U13）

- **允许修改**：仅 `c/src/rose_scaler.c`（可重新生成 `build/rose_engine.exe`）。
- **禁止修改**：`c/include/rose_balltree.h`、`c/include/rose_types.h`、`docs/SPEC.md`、`scripts/build.ps1`、`scripts/build.sh`、`CMakeLists.txt`、测试、artifacts。
- **实现要求**：
  - 宏名 `ROSE_ENABLE_AVX2_KERNEL`，**默认未定义/0**；保护条件 `#if defined(ROSE_ENABLE_AVX2_KERNEL) && ROSE_ENABLE_AVX2_KERNEL && defined(__GNUC__) && (defined(__x86_64__) || defined(__i386__))`；
  - 保护块内才 `#include <immintrin.h>`；静态函数 `__attribute__((target("avx2"))) double rose_l2_distance_avx2(...)`；4 路 `double` 累加器与标量 `s0..s3` 对应，尾部标量循环与当前一致，返回值前 `_mm256_zeroupper()`；
  - `rose_l2_distance` 内运行时 `if (__builtin_cpu_supports("avx2"))` 派发；替代路径保持纯 C11；
  - 每次调用仍恰好 `ops->dist_calcs += 1u`；不得改签名、不得改计数、不得改 `(s0+s1)+(s2+s3)` 合并顺序；
  - 不得采用报告 01 的 `ROSE_DISABLE_AVX2_KERNEL` 默认启用极性。
- **必须运行的验证命令**：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
.\build\rose_engine.exe test-ds
.\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
.\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out "$env:TEMP\rose_bench_default.json"

$srcs = Get-ChildItem c\src\*.c | ForEach-Object { $_.FullName }
& gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror `
  -D__USE_MINGW_ANSI_STDIO=1 -DROSE_ENABLE_AVX2_KERNEL=1 `
  -finput-charset=UTF-8 -fexec-charset=UTF-8 "-Ic\include" `
  -o "$env:TEMP\rose_engine_avx2.exe" @srcs c\cli\rose_engine_main.c
& "$env:TEMP\rose_engine_avx2.exe" test-ds
& "$env:TEMP\rose_engine_avx2.exe" verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
& "$env:TEMP\rose_engine_avx2.exe" bench --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out "$env:TEMP\rose_bench_avx2.json"
```

WSL 对照（输出到 `/tmp`，不覆盖仓库）：

```bash
bash scripts/build.sh /tmp/rose_engine_wsl
/tmp/rose_engine_wsl test-ds
/tmp/rose_engine_wsl verify-equiv --bank artifacts/features/deep_trained/features_deep_trained256.bin --scaler artifacts/exp2/scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror -DROSE_ENABLE_AVX2_KERNEL=1 -finput-charset=UTF-8 -fexec-charset=UTF-8 -I c/include c/src/*.c c/cli/rose_engine_main.c -o /tmp/rose_engine_wsl_avx2 -lm
/tmp/rose_engine_wsl_avx2 test-ds
/tmp/rose_engine_wsl_avx2 verify-equiv --bank artifacts/features/deep_trained/features_deep_trained256.bin --scaler artifacts/exp2/scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
```

- **验收标准**：
  - 默认、`-DROSE_ENABLE_AVX2_KERNEL=0`、`-DROSE_ENABLE_AVX2_KERNEL=1` 三种编译均 exit 0 且零警告零错误；
  - 默认与 opt-in 构建 `test-ds` 均为 `summary.total=34, passed=34, failed=0`；
  - `verify-equiv` 均为 `ok=true, status=0, samples_checked=490, differences=0, prediction_mismatches=0, topk_mismatches=0, max_distance_diff<=1e-09`；
  - `bench` 均 `equivalence_gate` PASS，且 `linear.avg_dist_calcs=8585`、`balltree.avg_dist_calcs=703.36122448979597`、`linear.comparisons=4331600`、`balltree.comparisons=346751`、`linear.swaps_or_moves=8305`、`balltree.swaps_or_moves=2939`、`balltree.nodes_visited=122846`、`balltree.nodes_pruned=28533`、`balltree.points_pruned_annular=114293`、`balltree.prune_rate=0.23226641486088273`；
  - 默认构建 `objdump -d build\rose_engine.exe` 中 `ymm` 与 `vzeroupper` 匹配数仍为 0（当前基线实测均为 0）；
  - 默认构建同机 bench 中位数不低于改前基线（记录 3 次中位数，波动属正常；opt-in 构建的收益参考报告 01：MinGW 201.288/29.750 ms，WSL 163.699/21.878 ms）。
- **回滚方式**：从 `$bak\c\src\rose_scaler.c` 覆盖回 `c/src/rose_scaler.c`，运行 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1` 重新生成 `build/rose_engine.exe`；再运行 `test-ds` 与 `verify-equiv` 确认 34/34 与 0 差异。由于重建会改变 `build/rose_engine.exe` 的哈希，若需恢复原二进制请同时从 `$bak\build\rose_engine.exe` 覆盖。

#### A2（W3 → W2）：文档哈希同步 + 仪表盘 C1–C5

**A2a（W3，先做）**：

- **允许修改**：仅 `docs/CRITIC_REPORT_OPTIMIZATION.md`。
- **改动**：将第 30、59、90–91 行的旧 dashboard 哈希/bytes 明确标注为“优化轮首次生成时的历史快照（后续重建后请以 `artifacts/logs/build_report.log` 为准）”，避免 C3 嵌入后留下“当前值”误导；不要改动技术结论。
- **验收**：文件仍为合法 Markdown，内容包含 `docs/CRITIC_REPORT_OPTIMIZATION.md` 原结论；`python -B -c "from pathlib import Path; print(len(Path('docs/CRITIC_REPORT_OPTIMIZATION.md').read_text(encoding='utf-8')))"` 记录新字符数（原 12,899 chars）。
- **回滚**：从 `$bak\docs\CRITIC_REPORT_OPTIMIZATION.md` 覆盖回。

**A2b（W2，在 A2a 之后）**：

- **允许修改**：`rose_detect/report.py`、`tests/test_report.py`、新建 `tests/test_artifacts_integrity.py`、重新生成的 `artifacts/report/dashboard.html` 与 `artifacts/logs/build_report.log`。
- **禁止修改**：`docs/SPEC.md`、`docs/CRITIC_REPORT_OPTIMIZATION.md`、`c/`、其它 artifacts。
- **实现要求**：按 §3.5 完成 U01–U05；特别注意：
  - `collect_report_data`（`report.py:618-623` 附近）增加 `channels_last_probe`、`bench_before_distance_unroll`、`critic_report_optimization_md`；`data["optimization"]`（898-913）加入对应键和 `critic_report_optimization_path`；`file_index` 的 docs 元组（811-815）加入 `"docs/CRITIC_REPORT_OPTIMIZATION.md"`，`opt_rel` 元组（819-825）加入 `"optimization/channels_last_probe.json"`、`"optimization/bench_before_distance_unroll.json"`。
  - `_render_acceptance`：9.2 开头渲染 before/after 对照表；9.2 末尾渲染 `channels_last_probe.json`；9.3 的 `for label, key in (...)`（3263-3266）加入 `("docs/CRITIC_REPORT_OPTIMIZATION.md", "critic_report_optimization_md")`；末尾追加 9.4 `_render_system_build`（不要新增第 11 个 `SECTION_SPECS`）。
  - `tests/test_report.py`：补 `import html`；所有嵌入文档/摘要正则使用 `re.escape(rel)` 全相对路径；新增断言值（`99.06454999872949`、`101.39365000213729`、`4.471500000363449`、`4.398850000143284`、`2.9802322387695312e-08`、`591.1429999992251`、`425.13920000195503`、`92.35830000042915`、`47.2774999961257`、`6.400540070534844`、`8.992421342854305`、`9.4 成品系统与隔离构建`）。
  - `tests/test_artifacts_integrity.py`：5 个只读测试；嵌入文档列表含 4 份 docs；dashboard vs `build_report.log` 的 bytes/sha256/sections/images=33 一致；58 个 JSON 可解析；CLI `--help`/`--version`/`predict-one --help` exit 0。
- **必须运行的验证命令**：

```powershell
python -B tests\test_report.py
python -B tests\test_artifacts_integrity.py
python -B tests\test_plots.py
python -B tests\test_cli_smoke.py
python -u scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html 1> artifacts\logs\build_report.log
python -B tests\test_report.py
python -B tests\test_artifacts_integrity.py
```

- **验收标准**：
  - `tests/test_report.py` 7/7（或新增后更多）exit 0；`tests/test_artifacts_integrity.py` 5/5 exit 0；`tests/test_plots.py` 15/15 exit 0；`tests/test_cli_smoke.py` 9/9 exit 0（此前实测约 44.263 s）；
  - `artifacts/logs/build_report.log` 的 `bytes`、`sha256` 与 `artifacts/report/dashboard.html` 完全一致；`sections` 仍为 10 个（顺序与 `SECTION_ORDER` 相同）；`images_embedded=33`；
  - HTML 中 `http://`、`https://`、`<script src=`、`<link rel="stylesheet"` 均为 0；`file_index` 为 82 项（原 79 + 3）；
  - 全精度数值 `99.06454999872949`、`101.39365000213729`、`4.471500000363449`、`4.398850000143284`、`2.9802322387695312e-08`、`591.1429999992251`、`425.13920000195503`、`92.35830000042915`、`47.2774999961257`、`6.400540070534844`、`8.992421342854305` 均存在；
  - 4 个嵌入文档（含 `CRITIC_REPORT_OPTIMIZATION.md`）反转义后与磁盘逐字相等；无硬编码绝对路径（`test_no_hardcoded_absolute_paths_in_sources` 通过）。
- **回滚方式**：从 `$bak` 覆盖回 `rose_detect/report.py`、`tests/test_report.py`、`artifacts/report/dashboard.html`、`artifacts/logs/build_report.log`，删除 `tests/test_artifacts_integrity.py`；运行 `python -B tests\test_report.py` 确认 7/7。

#### A3（W4）：成品隔离构建脚本（U06–U08）

- **允许修改/创建**：`scripts/build_dist.ps1`（新）、`scripts/build_dist.sh`（新）；运行输出仅允许在仓库外 `C:\Users\13998\Desktop\rose-detect-dist-win*`、`/home/chy/rose-detect-dist-linux*`。
- **禁止修改**：现有 `scripts/build.ps1`、`scripts/build.sh`、`CMakeLists.txt`、`c/`、`rose_detect/`、`tests/`、`artifacts/`、`docs/`。
- **实现要求**：按报告 03 §5.2/5.4/5.5/5.6/5.7/5.10/5.11；`bootstrap.py` 的 `rose_detect*` 扫描在 `from rose_detect.cli import main` 后再做一次；`pip wheel` 加 `--no-build-isolation`（两平台 setuptools 已 >=61）；manifest 记录所有文件；dist 根目录禁止放任何 `.py` 硬编码路径。
- **必须运行的验证命令**：见 §3.4.3 的 Windows/WSL 构建、自检、manifest 校验命令；WSL 先按 §3.4.3 建 `.venv` 与复制缓存。
- **验收标准**：见 §3.4.3 验收门禁；另检查 `dist_manifest.json` 的 `engine.sha256` 与实际 `engine` 文件一致，`artifacts_snapshot.files=157`、`bytes=182087598`（以最终 artifacts 为准，若 W2 重建后字节数变化则按实际值核对）；Windows 设置 `PYTHONPATH` 指向仓库仍从 dist 导入；WSL 同理。
- **回滚方式**：删除两个新脚本并移除/改名 dist 目录（或 `Move-Item` 回 `.bak-*`）；仓库无其它改动。若仅需回滚某次 dist 构建，脚本保留的 `rose-detect-dist-win.bak-<timestamp>` / `...bak-<timestamp>` 可改回原名。

#### A4（W5，可选）：查询热路径去 malloc（U14）

- **允许修改**：仅 `c/src/rose_balltree.c`（`bt_knn_search_traced` 741-747）与 `c/src/rose_engine.c`（`rose_engine_predict_vector_traced` 515-535）。
- **前置**：A1 完成并记录基线；先保存两文件副本。
- **验证命令**：与 A1 相同的 `test-ds`/`verify-equiv`/`bench`，外加：
  - `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Sanitize -Out build\rose_engine_asan.exe`
  - `.\build\rose_engine_asan.exe test-ds`、`verify-equiv`、`bench`
  - 删除 `build\rose_engine_asan.exe` 并重新 `scripts\build.ps1` 生成正式二进制。
- **验收标准**：`dist_calcs`、`avg_dist_calcs`、`nodes_visited`、`nodes_pruned`、`points_pruned_annular`、`comparisons`、`swaps_or_moves` 全部逐项不变；ASan/UBSan/LSan 零错误零泄漏；bench 中位数有可重复（至少 3 次）且 ≥1% 的改善才保留；否则回滚。栈缓冲上限不得造成新越界（建议 `dim<=256`/`k<=64` 用栈，超限回退堆）。
- **回滚方式**：从 `$bak` 覆盖回两个文件，重新运行 `scripts\build.ps1` 与 `test-ds`/`verify-equiv`；删除 `build\rose_engine_asan.exe`。

### 4.3 Phase B：最终双平台成品系统构建与全流程训练/测试（仓库外独立目录）

> **与 Phase A 的区别**：Phase A 是“改进执行”（改代码/测试并重生成仓库仪表盘/日志，不重训模型）；Phase B 是“最终成品交付与全流程重跑训练/测试”，所有输出写入仓库外 dist 的 `work/` 独立目录，使用 `--dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集"`（父目录），**绝不覆盖仓库 `artifacts/` 或编码器权重**。

#### B1（W6）：Windows GPU 全流程

- **允许修改/写入**：仅 `C:\Users\13998\Desktop\rose-detect-dist-win\work\fresh_gpu\`（以及 `work\selfcheck\`）；dist 内 `artifacts/`、`engine/`、`bootstrap.py` 等只读；仓库只读。
- **执行目录**：`Set-Location C:\`（故意不在仓库目录，验证成品不依赖 cwd）。
- **命令**：

```powershell
$DIST = "C:\Users\13998\Desktop\rose-detect-dist-win"
$DATA = "C:\Users\13998\OneDrive\Desktop\选题3-数据集"
$OUT  = "$DIST\work\fresh_gpu"
New-Item -ItemType Directory -Force "$OUT" | Out-Null

& "$DIST\rose-detect.cmd" prepare-data `
  --dataset-root "$DATA" --out-dir "$OUT\work_data" `
  --seed 42 --ratios 0.7 0.1 0.2 --aug-factor 5

& "$DIST\rose-detect.cmd" train-encoder `
  --dataset-root "$DATA" --manifest "$OUT\work_data\split_manifest.csv" `
  --out-dir "$OUT\train_encoder" --seed 42 --device cuda --train-mode full `
  --epochs-warmup 5 --epochs-finetune 25 --batch-size 32

& "$DIST\rose-detect.cmd" extract-features `
  --dataset-root "$DATA" --manifest "$OUT\work_data\split_manifest.csv" `
  --track all --out-dir "$OUT\features" `
  --encoder-ckpt "$OUT\train_encoder\models\metric_encoder_convnext_tiny.pt" `
  --device cuda --batch-size 64

& "$DIST\rose-detect.cmd" validate `
  --feature-bank "$OUT\features\deep_trained\features_deep_trained256.bin" `
  --k-grid 1 3 5 7 9 11 15 --beta-grid 0.0 0.5 --out-dir "$OUT\validate"

$best = Get-Content "$OUT\validate\validate_summary.json" -Raw | ConvertFrom-Json
$k = [int]$best.best.k
$beta = [double]$best.best.beta

& "$DIST\rose-detect.cmd" exp1-features `
  --trad-bank "$OUT\features\traditional\features_traditional64.bin" `
  --deep-trained-bank "$OUT\features\deep_trained\features_deep_trained256.bin" `
  --deep-frozen-bank "$OUT\features\deep_frozen\features_deep_frozen768.bin" `
  --k $k --beta $beta --out-dir "$OUT\exp1"

& "$DIST\rose-detect.cmd" exp2-structures `
  --deep-trained-bank "$OUT\features\deep_trained\features_deep_trained256.bin" `
  --k $k --beta $beta --leaf-size 16 --scaler "$OUT\validate\scaler.bin" --out-dir "$OUT\exp2"

& "$DIST\rose-detect.cmd" predict-batch `
  --feature-bank "$OUT\features\deep_trained\features_deep_trained256.bin" `
  --manifest "$OUT\work_data\split_manifest.csv" `
  --k $k --beta $beta --retrieval-mode balltree `
  --scaler "$OUT\validate\scaler.bin" `
  --out-dir "$OUT\predict_batch" --verify-online-subset 20 `
  --dataset-root "$DATA" `
  --encoder-ckpt "$OUT\train_encoder\models\metric_encoder_convnext_tiny.pt" `
  --device cuda
```

- **可选补全 `acceptance_check.py` 所需证据（若直接对 `$OUT` 验收）**：先运行 `predict-one` 生成单图与图（`--figure-out "$OUT\predict_one\fig3_single_prediction.png" --out-json "$OUT\predict_one\pred_one.json"`），再运行 `export-evidence`（`--out-dir "$OUT\evidence" --deep-trained-bank ... --exp1-summary "$OUT\exp1\exp1_summary.json" --bench-json "$OUT\exp2\bench.json" --pred-one-json "$OUT\predict_one\pred_one.json" --encoder-ckpt ... --scaler "$OUT\validate\scaler.bin" --sample-id <测试样本 sample_id>`），最后：
  - `python -I "$DIST\scripts\acceptance_check.py" --dataset-root "$DATA" --artifacts "$OUT" --out-dir "$OUT\acceptance"`
  - 注意：若只生成了 §5.8A 的最小产物（缺 `evidence/`、图、`predict_one/`），不要直接对该 `$OUT` 跑 11 项验收矩阵；改用 dist 内只读 `artifacts/` 快照 + `--dataset-root "...\选题3-数据集\ros"` 跑 11/11，并对 `$OUT` 用 `predict-batch`/`online_offline_consistency.json`/`verify-equiv` 单独验收。

- **验收标准**：
  - 所有命令 exit 0；
  - `$OUT\work_data\split_manifest.csv` 第一条数据 `rel_image_key` 以 `ros/Original_Rose_leaf_Disease_Dataset/` 开头（父目录口径；与仓库现有 manifest 的 `Original_Rose_leaf_Disease_Dataset/...` 不同）；
  - `$OUT\train_encoder\models\metric_encoder_metadata.json` 记录 `train_mode="full"`、`device="cuda"`、`seed=42`、`test_rows_used_for_training=false`、`test_rows_used_for_early_stopping=false`，并记录 `checkpoint_sha256`、`best_epoch`、`best_val_acc`；
  - `$OUT\validate\validate_summary.json` 给出 `K*`、`β*`；
  - `$OUT\predict_batch\predict_batch.json` 的 `total=490`，记录实际 `correct`/`accuracy`（基线为 `489/490`、`0.9979591836734694`；不得为了达到该数调整 TEST）；
  - `$OUT\predict_batch\online_offline_consistency.json` 的 `passed=true`、`len(rows)>=20`、`feature_max_abs_diff < 1e-5`、全部 `topk_match/pred_match=true`；
  - `$OUT\exp2\verify_equiv.json` `differences=0`、`max_distance_diff<=1e-09`；
  - `$OUT\exp1\exp1_summary.json` 含 4 条轨道（`traditional`/`deep_frozen`/`deep_trained`/`deep_trained_orig_only`）；
  - 仓库 `artifacts/`、`build/rose_engine.exe` 哈希与 Phase 0 一致（Phase B 不得改仓库）。
- **回滚方式**：删除 `$DIST\work\fresh_gpu\` 即可重来；dist 内只读 `artifacts/` 未被修改；若误覆盖 dist，使用 `.bak-*` 恢复。

#### B2（W7）：WSL GPU / CPU 全流程

- **允许修改/写入**：仅 `/home/chy/rose-detect-dist-linux/work/fresh_cpu_neck/`、`fresh_cpu_full/`、`work/selfcheck/`、`.venv/`、`torch_cache/`；仓库只读。
- **当前能力（本次实测）**：WSL `torch 2.15.0+cpu`、`torch.cuda.is_available() == False`、无 torchvision、无 `~/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth`。必须先完成 §3.4.3 的 `.venv` 与缓存准备；若要用 WSL GPU，必须另行在 WSL `.venv` 安装 CUDA 版 PyTorch/torchvision（当前未安装，不可假设存在），NVIDIA WSL 指南要求只在 Windows 安装显示驱动、让 `/usr/lib/wsl/lib/libcuda.so` 映射进 WSL。
- **WSL CPU 推荐命令（neck-only）**：

```bash
DIST="$HOME/rose-detect-dist-linux"
DATA="/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集"
OUT="$DIST/work/fresh_cpu_neck"
mkdir -p "$OUT"

"$DIST/rose-detect.sh" prepare-data --dataset-root "$DATA" --out-dir "$OUT/work_data" --seed 42 --ratios 0.7 0.1 0.2 --aug-factor 5

"$DIST/rose-detect.sh" train-encoder --dataset-root "$DATA" --manifest "$OUT/work_data/split_manifest.csv" --out-dir "$OUT/train_encoder" --seed 42 --device cpu --train-mode neck-only --epochs-warmup 5 --epochs-finetune 25 --batch-size 32 --no-progress

"$DIST/rose-detect.sh" extract-features --dataset-root "$DATA" --manifest "$OUT/work_data/split_manifest.csv" --track all --out-dir "$OUT/features" --encoder-ckpt "$OUT/train_encoder/models/metric_encoder_convnext_tiny.pt" --device cpu --batch-size 64

"$DIST/rose-detect.sh" validate --feature-bank "$OUT/features/deep_trained/features_deep_trained256.bin" --k-grid 1 3 5 7 9 11 15 --beta-grid 0.0 0.5 --out-dir "$OUT/validate"

K="$("$DIST/.venv/bin/python" -c "import json; print(int(json.load(open('$OUT/validate/validate_summary.json'))['best']['k']))")"
BETA="$("$DIST/.venv/bin/python" -c "import json; print(float(json.load(open('$OUT/validate/validate_summary.json'))['best']['beta']))")"

"$DIST/rose-detect.sh" predict-batch --feature-bank "$OUT/features/deep_trained/features_deep_trained256.bin" --manifest "$OUT/work_data/split_manifest.csv" --k "$K" --beta "$BETA" --retrieval-mode balltree --scaler "$OUT/validate/scaler.bin" --out-dir "$OUT/predict_batch" --verify-online-subset 20 --dataset-root "$DATA" --encoder-ckpt "$OUT/train_encoder/models/metric_encoder_convnext_tiny.pt" --device cpu
```

- **WSL CPU 完整性命令（可选，full）**：把 `--train-mode neck-only` 改为 `--train-mode full`，`OUT="$DIST/work/fresh_cpu_full"`，预计数小时到十余小时以上（未实测），7.6 GiB 内存可能 OOM。
- **WSL GPU 变体（仅当已安装 CUDA 版 torch 且 `torch.cuda.is_available()==True`）**：把 `--device cpu` 改为 `--device cuda`、`--train-mode neck-only` 可改为 `full`；准备与 Windows B1 相同，输出到 `fresh_gpu` 独立目录。
- **验收标准**：与 B1 相同的结构/仅 TRAIN 训练/`verify-equiv` 0 差异/在线离线一致/`total=490`；额外：`metric_encoder_metadata.json` 中 `train_mode` 与 `device` 必须如实记录（`neck-only` 不得写成 `full`），冻结骨干只训练 `526,080` 参数投影颈；若只跑 neck-only，不得声称复现了 GPU full 模型。
- **回滚方式**：删除 `fresh_cpu_neck`/`fresh_cpu_full`/`fresh_gpu` 目录重来；不触碰 dist 的 `artifacts/` 快照与仓库。

#### B3（W8）：终验与交付记录

- **允许写域**：只读；如需要，可将验收输出写到仓库外 `C:\Users\13998\Desktop\rose-final-check-<ts>\`（不要新增/修改仓库文档，除非 Supervisor 另行授权）。
- **必须运行的验证命令**：
  - 仓库：`.\build\rose_engine.exe version`、`test-ds`、`verify-equiv`（同 A1）；
  - 测试：`python -B tests\test_report.py`、`python -B tests\test_artifacts_integrity.py`、`python -B tests\test_plots.py`、`python -B tests\test_encoder.py`、`python -B tests\test_cli_smoke.py`、`python -B tests\test_data_governance.py`、`python -B tests\test_traditional.py`（合计 66 项 + 新增完整性测试）；
  - dist：§3.4.3 两平台自检与 manifest 校验；
  - Phase B：B1/B2 的验收 JSON 与文件哈希。
- **验收标准**：所有命令 exit 0；仓库中除已批准修改文件外无新增/改动（以 Phase 0 备份逐文件 SHA-256 比对）；最终交付记录列出 Windows/WSL dist 的 `dist_manifest.json`、`engine.sha256`、包 wheel sha256、各阶段真实数值；不得把 WSL CPU `neck-only` 写成 GPU `full`；不得用 TEST 调参。

### 4.4 并行度与执行顺序建议

1. W0 备份 → W1（AVX2 宏）与 W3（文档哈希同步）可并行；W2（仪表盘代码）可与 W1 并行，但最终重建要等 W3。
2. W4（dist 构建脚本）在 W1/W2 完成后执行（其 `artifacts` 快照与 `engine` 需包含最新产物）。
3. W5（去 malloc，可选）与 W2/W3 可并行，但必须早于 W4 的最终 dist 构建。
4. Phase B 的 B1（Windows GPU）与 B2（WSL CPU）写域互斥、可并行；但 WSL CPU 训练会占满 24 核/内存，若同时跑 Windows GPU 可能互相拖慢，建议先 B1 后 B2，或限制并行度。

---

## 5. 明确拒绝的方向与原因

| 被拒绝方向 | 相关报告/证据 | 拒绝原因 |
| --- | --- | --- |
| 用 HNSW / IVF / IVF-PQ / OPQ / LSH 替换精确检索 | 报告 01 §4/§6；FAISS Guidelines/Home raw wiki（HTTP 200）；`docs/SPEC.md:555/558` | 近似检索不能保证 0 差异；FAISS 明文只有 `IndexFlatL2`/`IndexFlatIP` 保证精确；PQ 有损；当前精确球树已 47.277 ms 中位，无需牺牲精确性。 |
| 用 KD-Tree / VP-Tree 替换 `MetricBallTree` | 报告 01 S1/S3/S4；scikit-learn neighbors（200）；arXiv:1910.02478（200） | 256 维下高维退化，KD-tree D>15 自动退化为 brute；VP-tree 无证据优于当前双边下界 + 叶内反三角剪枝；替换破坏 SPEC §5.2 冻结结构、不变量与追踪字段。 |
| `-ffast-math` / `-Ofast` / `-fassociative-math` / `-funsafe-math-optimizations` / `-freciprocal-math` | 报告 01 S15；GCC Optimize Options（200） | 放宽 IEEE，可能改变距离/排序/破平，违反 0 差异门禁与 `double` 累加；`-fast-math` 官方明说可能导致不符合 ISO 数学规则的结果。 |
| 全局 `-mavx2` / `-march=native` | 报告 01 §4/§6；本次 `-O2` 汇编证据 | 无 intrinsics 时主循环仍标量，收益≈0；`-march=native` 绑定机器，无 AVX2 CPU 崩溃；违反固定 flags。 |
| 8 路 double 累加器、`restrict`、loop interchange、批量查询重写、单查询多线程/OpenMP、AABB 包围盒、`centers_pool` 改 float、float32 累加、默认 leaf_size 改 64 | 报告 01 §4/§6 各条 | 8 路实测 0.992× 无收益且改求和顺序；`restrict` 汇编 IDENTICAL；单层循环无 loop interchange；单查询多线程改动基准/确定性；AABB 未实测且改冻结结构；类型/精度改动破坏快照或 SPEC `double` 累加；默认 64 违反 `ROSE_DEFAULT_LEAF_SIZE=16u`。 |
| `-O2` → `-O3` | 报告 01 01-C3 实测（MinGW 46.433 vs 49.615 ms，Linear 431.503 vs 433.153 ms） | `docs/SPEC.md:260/727` 固定 `-O2`；收益小、需全量重验，不优先。 |
| `MetricBallTree` 新增 `centers_f32`（C2） | 报告 01 01-C2 实测（C2-only 45.328→40.307 ms；C1+C2 MinGW 18.918 ms） | 改动冻结结构 `docs/SPEC.md:337-351`，`sizeof` 80→88、S1 2400→2408、内存与文档/测试链联动；本轮收益不足以抵偿契约变更；默认 C1 本身已关闭。 |
| 重训 / 替换损失（CosFace、CurricularFace、ProxyAnchor、Multi-Similarity、InfoNCE、Triplet） | 报告 02 §4/§6；PML docs（200）；arXiv 各论文（200） | 都只在训练期生效；当前 VAL 245/246 已饱和；TEST +1 仅 0.2041 pp；需重训且可能破坏现有 489 正确样本；严禁 TEST 选参。 |
| 知识蒸馏（作为准确率提升） | 报告 02 §3.3/§6；arXiv:1904.03624（200）、arXiv:1904.05068（200）、arXiv:2301.12005（200） | 公开收益是“小模型接近教师”的压缩语境；当前无模型体积/延迟约束；需重训且无准确率证据。 |
| TTA（翻转平均/加权）与跨轨距离/特征融合上线 | 报告 02 §1.3/§6；`artifacts/optimization/tta_ensemble_probe.json` 实测 | 4 个 TTA 全 489/490；融合 w=0 481/490、w>0 全 489/490；无增益且增加 ×2–×3 编码或 768 维冻结库依赖；机器结论明确拒绝。 |
| 在 TEST 上调 K/β/阈值/TTA 权重/融合权重，或为 `R02422` 做单样本特例 | 报告 02 §6；`docs/SPEC.md:499-500` | 违反严格 VAL 选参、TEST 隔离；`R02422` Top-10 全为健康叶（0.0434638711 vs 真实虫孔 1.4896888128），特例会伤及大量更近正确样本；+1 样本仅 0.2041 pp。 |
| 重新开启 TF32、绕过永久去头、使用分类 logits、未重训改 SupCon 温度/权重 | 报告 02 §6；`docs/SPEC.md:35,219-223,737`；`rose_detect/encoder.py:203-211` | 违反去头/零分类头红线与单图/批量 3.725e-08 一致性；温度/权重是训练超参，改它必须重训且只能在 VAL 比较。 |
| ONNX Runtime / OpenVINO / TensorRT / 量化作为主推理后端 | 报告 03 §4.1/§7 | 新增运行时/转换/版本耦合；ORT 量化明文非无损、ORT CUDA EP 默认 TF32；TensorRT 默认 TF32、FP16/INT8 有损；当前在线瓶颈是 C11 检索，无实测收益。 |
| `channels_last` | 报告 03/04；`artifacts/optimization/channels_last_probe.json` 实测 | batch64 0.977×（更慢）、batch1 1.017×，无一致收益；官方教程的 >22% 是 FP16/AMP + Tensor Core 的 ResNet50 场景。 |
| PyInstaller 作为主交付 | 报告 03 §4.2/§7 | torch/torchvision 收集复杂、包巨大、onefile 每次解压；显式 dist + `-I` 更透明可审计。 |
| Gradio / Streamlit / FastAPI 作为报告主入口 | 报告 04 §4.1/§6；官方文档（200） | 需常驻本地服务/浏览器，非离线单文件；当前 `dashboard.html` 10 章节/33 图/0 外链已满足交付。 |
| Plotly 替换主图 | 报告 04 §2.2/§6；Plotly 官方文档（200） | 默认内联 plotly.js 约 5MB+，静态导出还需 Kaleido+Chrome，破坏 300 DPI PNG 与零外链；当前整页 11.37 MB 已含 33 图。 |
| pytest-benchmark / Google Benchmark 替换 C11 原生 bench | 报告 04 §2.3/§6；官方 README（200） | pytest-benchmark 只测函数；Google Benchmark 需 C++17/GoogleTest，违反纯 ISO C11；统计口径与 SPEC 3 次中位数不一致。 |
| Hypothesis 进必跑测试链 | 报告 04 §3.5/§6 | 当前未安装、`requirements.txt` 未锁；非确定性/运行时间；可作为固定 seed 的可选测试。 |
| 迁移 unittest→pytest 风格、新增第 11 个顶级 section、全量嵌入 `leaf_raw/*.json`/`microbench_distance.c`、`assert()`/CUnit/GoogleTest 替换 `TestCtx/t_record`、加慢测试、外链/CDN base64 图 | 报告 04 §5/§6 | 破坏现有 66 项测试/日志/README 口径、10 sections 契约、报告体积与离线单文件要求；`assert()` 在 NDEBUG 下消失且首个失败 abort；无收益。 |
| `build_report.py --check`（04-C6）、`torch.compile` 主线（03-7） | 报告 04 §5 C6；报告 03 §6 #7 | 04-C6 与 04-C5 重复；03-7 当前编码器非在线瓶颈、改变数值顺序且依赖新工具链，仅可在隔离探针中评估，不进主线。 |
| 将 AVX2 作为**默认**构建（不设宏） | 报告 01 01-C1；本文件 §3.1；`docs/SPEC.md:260/727` | 非 ISO C11 标准库；默认必须纯 C11；仅在 `ROSE_ENABLE_AVX2_KERNEL=1` 显式构建时允许，且需双构建门禁。 |

---

## 6. 本次只读实跑命令与原始输出摘要（证据附录）

- **仓库未改动检查**：`git status --short` → `fatal: not a git repository ...`（exit 128）；`build/rose_engine.exe` SHA-256 `41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f`；`artifacts/report/dashboard.html` SHA-256 `f7865a86563829d8a38d4d00d4c28bea92fb21fc70d035e704e50be472b84ed5`；`__pycache__` 目录数 `0`。
- **文件规模**：`artifacts` 157 个文件、`182,087,598` bytes；`artifacts/**/*.json` 58 个；`build/rose_engine.exe` `248,940` bytes；`dashboard.html` `11,371,469` bytes；`build_report.log` 与 dashboard 的 bytes/sha 一致。
- **`sizeof` 探针（临时目录，MinGW gcc 8.1.0）**：`sizeof(MetricBallTree)=80 sizeof(BallNode)=48 sizeof(HeapItem)=24`（exit 0，临时目录已清理）。这直接证明 C2 新增指针后 `MetricBallTree` 由 80→88 字节。
- **`objdump` 检查（当前默认二进制）**：`objdump -d build\rose_engine.exe` exit 0、38,195 行；`ymm` 匹配 `0`，`vzeroupper` 匹配 `0`。
- **仪表盘结构（Python 只读统计）**：`sections` = `['overview','data-governance','encoder-features','val-selection','exp1-features','exp2-bench','predict-batch','c11-evidence','acceptance-optimization','file-index']`；`data:image/png;base64,` 8 个、`data:image/jpeg;base64,` 25 个；`<table ` 67 个；`<details` 18 个；`http://` 0 次、`https://` 0 次；`channels_last` 12 次、`channels_last_probe` 5 次、`bench_before_distance_unroll` 5 次，且去掉 `<pre>...</pre>` 后三者均为 0 次；`99.06454999872949` 与 `591.1429999992251` 出现 0 次；`CRITIC_REPORT_OPTIMIZATION` 3 次（均为其它文档文字提及）。
- **`collect_report_data(artifacts)` 只读统计**：`file_index` 79 项；`optimization` 顶层键为 `['leaf_size_sweep','tta_ensemble_probe','optimization_report_md','critic_report_md','delivery_record_md','optimization_report_path','critic_report_path','delivery_record_path']`；不含 `channels_last`、`bench_before_distance_unroll`、`CRITIC_REPORT_OPTIMIZATION`。
- **嵌入文档核对**：用 `<summary>` + `re.escape(rel)` + `（[^）]*）` 匹配并用 `html.unescape` 后，`docs/OPTIMIZATION_REPORT.md`（29,704 chars）、`docs/CRITIC_REPORT.md`（8,542 chars）、`docs/DELIVERY_RECORD.md`（5,832 chars）与磁盘逐字相等；`docs/CRITIC_REPORT_OPTIMIZATION.md`（12,899 chars）当前未嵌入。用仅文件名 `stem` 匹配则 0 个，确认报告 04 的测试正则需修正。
- **`_render_generic_json(channels_last_probe)` 实测**：`11,669` chars、8 个 `<table`、1 个 `<details`；`None` 输入返回 `<p class="missing">（未提供）</p>`。
- **AVX2 探针**：见 §3.1.3（MinGW 8.1 与 WSL 15.2 均三变体编译 exit 0、零警告，默认/宏 0 纯 C11、宏 1 `avx2_supported=1`，共 36,864 对 0 不一致）。
- **当前引擎实跑**：`version` 输出 `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}`；`test-ds` 34/34；`verify-equiv` 490 样本 0 差异 `max_distance_diff=0`、`tolerance=1E-09`；`bench` Linear `435.86720000207424 ms`、BallTree `49.23240000009537 ms`、`equivalence_gate=PASS`，确定性计数与 `artifacts/exp2/bench.json` 一致。
- **环境实测**：Windows Python 3.12.14 / torch 2.11.0+cu128 / torchvision 0.26.0+cu128 / CUDA True / RTX 5070 Ti Laptop GPU / MinGW gcc 8.1.0；WSL Python 3.13.7 / torch 2.15.0+cpu / CUDA False / torchvision 未安装 / gcc 15.2.0 / CMake 4.2.3 / 24 核 / 7.6 GiB RAM；`scripts/build_dist.ps1`、`scripts/build_dist.sh`、`tests/test_artifacts_integrity.py` 当前不存在；两个 dist 目录当前不存在。
- **本次唯一写入**：`docs/research/05_COMPARISON_AND_DECISIONS.md`（本文件）。
