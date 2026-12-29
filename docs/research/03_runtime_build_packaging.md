# 03 · 运行时推理优化、跨平台构建与成品打包隔离研究

> 研究范围：运行时推理优化、跨平台构建、成品打包隔离、Windows/WSL 运行差异。
>
> 证据时间：2026-12-29（Asia/Shanghai）。本文外部事实全部来自实际 `web_fetch` 抓取的 Brave Search 结果页与一手官方文档；仓库事实来自实际读取的源码、产物与只读探针。未执行的耗时一律标注“未实测/预计”，不写成实测值。
>
> 交付约束：本次只创建本文档，不修改源码、测试、`artifacts/` 或其他文档。

## 0. 结论速览

| 方向 | 结论 | 关键证据 |
| --- | --- | --- |
| 推理后端 | **主线保持 PyTorch eager + `torch.inference_mode()` + FP32 且关闭 TF32**；不引入 ONNX Runtime / OpenVINO / TensorRT / 量化。`torch.compile` 仅作为隔离环境中的 CPU 可选探针。 | 仓库已在 4 处推理入口使用 `torch.inference_mode()`，并在 `_configure_inference_precision()` 关闭 TF32、设置 `highest`（`rose_detect/encoder.py:203-211,920,946,1722,1845`）；RTX 5070 Ti Laptop 实测 batch=1 3.709 ms、batch=64 106.853 ms；C11 球树检索仅约 47.3 ms/查询，单图/批量最大特征差 3.725e-08，已远低于 1e-5 门限（`artifacts/acceptance/acceptance_report.json`）。 |
| `channels_last` | **不采纳**。 | 已有完整实测：batch=64 contiguous 99.065 ms vs channels_last 101.394 ms（0.977×）；batch=1 4.472 ms vs 4.399 ms（1.017×）；最大绝对差 2.98e-08（`artifacts/optimization/channels_last_probe.json`）。PyTorch 一手教程也明确指出最大收益在支持 Tensor Core 的 NVIDIA 硬件 + FP16/AMP 场景。 |
| 跨平台构建 | Windows 用 MinGW gcc 8.1.0 产 `rose_engine.exe`；WSL Linux 用 gcc 15.2.0 产 `rose_engine`。**两个二进制不可互换**。CMake 与两份脚本的严格 flags 对齐，但 Windows 当前没有 `cmake` 命令，脚本构建仍是主路径。 | `scripts/build.ps1:12-24`、`scripts/build.sh:7-11`、`CMakeLists.txt:1-61`；本次 `gcc --version`、`cmake --version`、`objdump -p build/rose_engine.exe` 输出。 |
| 成品隔离 | **采纳**：dist 根目录完全在仓库外；用 `pip wheel` + `pip install --no-deps --target <dist>` 落地 `rose_detect`；用 `python -I` 启动 `bootstrap.py`，启动器显式设置 `ROSE_ENGINE` 指向 dist 内引擎并校验所有 `rose_detect*` 模块来自 dist。 | `rose_detect/engine.py:20-52` 的优先级为 `--engine` → `ROSE_ENGINE` → 包根目录 `build/...` → `PATH`；dist 包根下没有 `build/`，因此默认必须设置 `ROSE_ENGINE`。 |
| WSL CPU 训练 | 当前 WSL **缺 `torchvision`**、**缺 ConvNeXt 预训练权重缓存**，所以 WSL 现在还不能跑 `train-encoder`/`predict-*`。先补齐依赖与缓存，再优先跑 `--train-mode neck-only --device cpu`；`full` 只用于完整性补跑并如实标注。 | 本次 WSL 实测：`pip show torchvision` 报 `WARNING: Package(s) not found: torchvision`；`torch 2.15.0+cpu`，`torch.cuda.is_available() == False`；`~/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth` 不存在。 |

## 1. 环境事实与仓库基线

### 1.1 实测环境

| 项目 | Windows 11 x64 | WSL2 Ubuntu |
| --- | --- | --- |
| Python | 3.12.14 | 3.13.7（`/home/chy/pwnenv/bin/python3`；基础版本 `/home/chy/.pyenv/versions/3.13.7`） |
| torch | 2.11.0+cu128 | 2.15.0+cpu |
| torchvision | 0.26.0+cu128 | **未安装**（`pip show torchvision` 未找到） |
| CUDA | CUDA 12.8，`torch.cuda.is_available() == True`，NVIDIA GeForce RTX 5070 Ti Laptop GPU | `torch.cuda.is_available() == False`、`device_count == 0`；`/usr/lib/wsl/lib/libcuda.so` 存在，但当前 torch 是 CPU 轮子 |
| C 编译器 | MinGW-w64 gcc 8.1.0 | gcc 15.2.0（Ubuntu 15.2.0-16ubuntu1） |
| CMake | `cmake` 不在 PATH（实测未找到） | CMake 4.2.3 |
| CPU / 内存 | 24 逻辑核 / 16 GB RAM（README 记录） | 24 核 / 7.6 GiB 总内存、6.6 GiB 可用、2.0 GiB Swap；根分区约 890 GiB 可用 |
| 数据集 | `C:\Users\13998\OneDrive\Desktop\选题3-数据集`（实际原图在 `ros\Original_Rose_leaf_Disease_Dataset`） | `/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集`（同一份文件） |
| 现有产物 | `artifacts/`：157 个文件，182,087,598 字节（约 173.7 MiB） | 通过 `/mnt/c/...` 读取同一份仓库产物 |

只读实测命令与原始结果：

```text
python --version
Python 3.12.14

python -c "import torch,torchvision; print(torch.__version__, torchvision.__version__, torch.version.cuda)"
2.11.0+cu128 0.26.0+cu128 12.8

gcc --version
gcc.exe (x86_64-win32-seh-rev0, Built by MinGW-W64 project) 8.1.0

.\build\rose_engine.exe version
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}

python -m rose_detect --version
rose-detect 1.0.0
```

WSL：

```text
$ /home/chy/pwnenv/bin/python3 --version
Python 3.13.7
$ /home/chy/pwnenv/bin/python3 -c "import torch,sys; print(sys.executable); print(torch.__version__); print(torch.cuda.is_available()); print(torch.cuda.device_count())"
/home/chy/pwnenv/bin/python3
2.15.0+cpu
False
0
$ gcc --version | head -1
gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0
$ cmake --version | head -1
cmake version 4.2.3
$ nproc
24
$ free -h
               total        used        free      shared  buff/cache   available
Mem:           7.6Gi       1.0Gi       4.2Gi       150Mi       2.8Gi       6.6Gi
Swap:          2.0Gi          0B       2.0Gi       2.0Gi
$ /home/chy/pwnenv/bin/python3 -m pip show torchvision
WARNING: Package(s) not found: torchvision
```

Windows 侧只读推理探针（`torch 2.11.0+cu128`，3 次 warmup、10 次计时，中位数）得到：batch=1 **3.709 ms**、batch=64 **106.853 ms**。该数值只用于说明量级；已有正式归档值为 batch=1 4.472 ms、batch=64 99.065 ms（`artifacts/optimization/channels_last_probe.json`）。

### 1.2 仓库中已存在的关键事实

| 事实 | 文件与行号 | 说明 |
| --- | --- | --- |
| 版本与入口 | `pyproject.toml:5-20`、`rose_detect/__init__.py:5`、`rose_detect/cli.py:30-35` | 包名 `rose-detect`，版本 `1.0.0`；控制台入口 `rose-detect = rose_detect.cli:main`；`--version` 输出 `rose-detect 1.0.0`。 |
| 9 个业务子命令 | `rose_detect/cli.py:37-149` | `prepare-data`、`train-encoder`、`extract-features`、`validate`、`exp1-features`、`exp2-structures`、`predict-one`、`predict-batch`、`export-evidence`。 |
| `--engine` 的位置 | `rose_detect/cli.py:23-25,46,61,72,81,92,102,119,135,149` | `--engine` 通过 `_add_common` 挂在**每个子命令**上，因此必须写在子命令之后，不能写成 `rose-detect --engine ... predict-one`。实际调用引擎的为 `validate`、`exp1-features`、`exp2-structures`、`predict-one`、`predict-batch`、`export-evidence`。 |
| 引擎发现顺序 | `rose_detect/engine.py:20-52` | `explicit`（`--engine`）→ `$ROSE_ENGINE` → `repo_root()/build/...`（含 `build/bin`、`build/Debug`、`build/Release`）→ `repo_root()/c/rose_engine*` → `shutil.which("rose_engine")`。`repo_root()` 是 `Path(__file__).resolve().parent.parent`。 |
| 引擎不在 PATH 时的报错 | `rose_detect/engine.py:48-52` | `FileNotFoundError: rose_engine executable not found. Build it first ... or set the ROSE_ENGINE environment variable.` |
| 设备解析 | `rose_detect/encoder.py:550-581` | `auto`：仅当 `torch.cuda.is_available()` 为真时尝试 `cuda`，并做真实 16×16 矩阵乘法冒烟测试，失败回退 CPU；显式 `cuda` 不可用时直接 `RuntimeError`；`cpu` 直接返回 CPU。 |
| 推理精度保护 | `rose_detect/encoder.py:203-211` | 关闭 cuDNN TF32 和 CUDA matmul TF32，并 `torch.set_float32_matmul_precision("highest")`。 |
| 已使用 `inference_mode` | `rose_detect/encoder.py:920,946,1722,1845` | 离线批量前向、缓存颈部前向、单图编码、深度特征提取均已禁用梯度/视图追踪。 |
| 训练模式 | `rose_detect/encoder.py:1170-1649` | `full`：Stage A 冻结骨干预热 neck + ArcFace；Stage B 仅解冻 `backbone[4:]`（features[4:]）+ `top_norm`，分层学习率、cosine、早停。`neck-only`：先缓存冻结骨干的 768 维特征，再只训练投影颈（768→512→256）与临时 ArcFace 头。 |
| 预训练权重离线约束 | `rose_detect/encoder.py:139-187` | 只查本地缓存：`torch.hub.get_dir()/checkpoints/convnext_tiny-983f1562.pth`、`$TORCH_HOME/hub/checkpoints/...`、`~/.cache/torch/hub/checkpoints/...`；找不到直接 `FileNotFoundError`，不会下载。 |
| 原图根目录解析 | `rose_detect/data_governance.py:88-134` | 1）`<dataset_root>/Original_Rose_leaf_Disease_Dataset`；2）`dataset_root` 直接含 `Train` 与 `Test`；3）在 `dataset_root` 下递归找唯一的 `Original_Rose_leaf_Disease_Dataset`。不会回退到 `Precessed` 或 `Augmented`。 |
| `rel_image_key` 生成 | `rose_detect/data_governance.py:800-830` | `path.relative_to(root_abs).as_posix()`，即**相对传入的 `dataset_root`**。读取时用 `Path(dataset_root) / row["rel_image_key"]`（`rose_detect/data_governance.py:285-302`）。 |
| 控制台脚本 | `pyproject.toml:19-20`、仓库根 `rose-detect.cmd`、`rose-detect.sh` | 仓库根启动脚本直接 `python -m rose_detect %*` / `exec python3 -m rose_detect "$@"`；**dist 不能复用它们**，必须使用 dist 内自带路径隔离的启动器。 |

### 1.3 数据集根路径的实测差异（必须注意）

本次只读查看目录得到：

```text
C:\Users\13998\OneDrive\Desktop\选题3-数据集
└─ ros
   ├─ Augmented_Train_Rose_Leaf_Dataset
   ├─ Original_Rose_leaf_Disease_Dataset
   └─ Precessed_Rose_Leaf_Dataset
```

- 传入 `--dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集"` 时，`resolve_original_root()` 的递归分支会找到唯一候选 `...\ros\Original_Rose_leaf_Disease_Dataset`，因此可正常读取原图。
- 但生成的 manifest 中 `rel_image_key` 会相对于**传入的父目录**，以 `ros/Original_Rose_leaf_Disease_Dataset/...` 开头。
- 仓库现有 `artifacts/work_data/split_manifest.csv` 是在 `--dataset-root "...\选题3-数据集\ros"` 下生成的，其前两行 `rel_image_key` 为 `Original_Rose_leaf_Disease_Dataset/Test/Black Sport/...`，没有 `ros/` 前缀；`artifacts/acceptance/acceptance_report.json` 记录的 `dataset_root` 也是 `C:\Users\13998\Desktop\选题3-数据集\ros`。
- 因此：**用父目录新建的 manifest，必须全程用同一父目录做训练、提取、预测与验收；复制现有 artifacts 做只读自检时，必须继续用 `...\选题3-数据集\ros`，不能与父目录混用**，否则 `Path(dataset_root) / rel_image_key` 会找不到文件。

### 1.4 当前性能与验收基线（来自已有产物）

| 指标 | 已有实测 |
| --- | --- |
| ConvNeXt-Tiny 编码器参数 | 28,346,208（骨干 27,820,128 + 投影颈 526,080），checkpoint SHA-256 `0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a`（`artifacts/train_encoder/models/metric_encoder_metadata.json`） |
| 现有训练配置 | `train_mode=full`、`device=cuda`、seed 42、5 warmup + 25 finetune 配置，实际 14 epoch（best_epoch=8），`train_log.json` 14 个 epoch 的 `elapsed_sec` 合计 727.88 s；README 记录 GPU 全微调约 15.3 分钟（`README.md:601`） |
| 在线单图 C11 检索 | `predict-batch`/`bench` 旧产物 Linear+Heap 425.139 ms，BallTree+Heap 47.277 ms（490 查询，n_train=8585，K=1，β=0.0，leaf=16；`docs/OPTIMIZATION_REPORT.md:134-140`） |
| 离线深度特征提取 | README/优化报告记录 9,321 行约 13 秒（GPU，已关闭 TF32） |
| 单图/批量一致性 | 20 张 TEST，最大特征差 **3.725290298461914e-08**，Top-K 与预测 100% 一致（`artifacts/acceptance/acceptance_report.json:258-265`） |
| TEST 批量结果 | 490 张，489 正确，准确率 0.9979591836734694（`artifacts/logs/predict_batch_cli.json`） |
| 自动验收矩阵 | 11/11 PASS（`artifacts/acceptance/acceptance_report.json:6-9`） |
| C11 原生测试 | `test-ds` 34/34；`test-ae --e-dist 2.0 --trace`：K=3→霜霉病、K=1→健康叶；`--e-dist 1.5`：K=3→霜霉病、`tie_break_level=3`（本次重新执行核对） |

## 2. 检索记录

### 2.1 检索方法说明

- 本会话**未使用 `web_search`**。
- 所有检索均用 `web_fetch` 抓取 Brave 搜索页：`https://search.brave.com/search?q=<URL编码查询>`。
- 下列 11 组查询全部返回 **HTTP 200**。
- Brave 对多数搜索结果使用 `/go/v1/...` 跳转链接；下表中的链接优先取页面明示的目标 URL，个别未在正文暴露直接目标链接的条目已明确标注。

### 2.2 主检索（5 组）

#### Q1 · `ONNX Runtime vs PyTorch inference performance ConvNeXt`

- 完整 Brave URL：<https://search.brave.com/search?q=ONNX%20Runtime%20vs%20PyTorch%20inference%20performance%20ConvNeXt>
- HTTP 状态：**200**
- 前 3 条结果：
  1. [onnxruntime inference is way slower than pytorch on GPU](https://stackoverflow.com/questions/70740287/onnxruntime-inference-is-way-slower-than-pytorch-on-gpu) — stackoverflow.com
  2. [Performance Discrepancy Between PyTorch and ONNX Model Conversion: Unexpected Increase in Latency](https://www.reddit.com/r/computervision/comments/1en829d/performance_discrepancy_between_pytorch_and_onnx/) — reddit.com/r/computervision
  3. [YOLO v5 inference speed slower on exported ONNX model compared to PyTorch model?](https://www.reddit.com/r/learnmachinelearning/comments/rpg57g/yolo_v5_inference_speed_slower_on_exported_onnx/) — reddit.com/r/learnmachinelearning

#### Q2 · `PyTorch CPU inference torch.compile inference_mode benchmark`

- 完整 Brave URL：<https://search.brave.com/search?q=PyTorch%20CPU%20inference%20torch.compile%20inference_mode%20benchmark>
- HTTP 状态：**200**
- 前 3 条结果：
  1. [Accelerated CPU Inference with PyTorch Inductor using torch.compile - PyTorch](https://pytorch.org/blog/accelerated-cpu-inference/)
  2. Speed Up PyTorch Inference: Compile, AMP, Quantize | Markaicode — Brave 页面显示路径为 `markaicode.com › home › pytorch › speed up pytorch inference: compile, amp, quantize`；该结果在页面中以 `/go/v1/...` 跳转封装，未暴露可复制的完整目标 URL，故不编造链接
  3. [Performance of `torch.compile` is significantly slowed down under `torch.inference_mode`](https://discuss.pytorch.org/t/performance-of-torch-compile-is-significantly-slowed-down-under-torch-inference-mode/191939) — discuss.pytorch.org

#### Q3 · `install python package wheel isolated environment pip --target`

- 完整 Brave URL：<https://search.brave.com/search?q=install%20python%20package%20wheel%20isolated%20environment%20pip%20--target>
- HTTP 状态：**200**
- 前 3 条结果：
  1. [pyproject.toml in an isolated environment](https://stackoverflow.com/questions/75628646/pyproject-toml-in-an-isolated-environment) — stackoverflow.com
  2. [Install packages in a virtual environment using pip and venv - Python Packaging User Guide](https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/) — packaging.python.org
  3. [pip install - pip documentation v26.3.1](https://pip.pypa.io/en/stable/cli/pip_install/) — pip.pypa.io

#### Q4 · `CMake cross platform C11 Windows MinGW Linux gcc static build`

- 完整 Brave URL：<https://search.brave.com/search?q=CMake%20cross%20platform%20C11%20Windows%20MinGW%20Linux%20gcc%20static%20build>
- HTTP 状态：**200**
- 前 3 条结果：
  1. [CMake - Compile in Linux, Execute in Windows](https://stackoverflow.com/questions/63178407/cmake-compile-in-linux-execute-in-windows) — stackoverflow.com
  2. [Cross Compiling With CMake — Mastering CMake](https://cmake.org/cmake/help/book/mastering-cmake/chapter/Cross%20Compiling%20With%20CMake.html) — cmake.org
  3. Cross-Compilation with CMake: A Guide to Toolchain Files — Brave 页面显示路径为 `studyplan.dev › cmake › cross-compilation-and-toolchain-files`；结果链接为 `/go/v1/...`，未暴露可直接复制的完整目标 URL，故不编造链接

#### Q5 · `WSL CUDA PyTorch Windows GPU difference`

- 完整 Brave URL：<https://search.brave.com/search?q=WSL%20CUDA%20PyTorch%20Windows%20GPU%20difference>
- HTTP 状态：**200**
- 前 3 条结果：
  1. [How to Set Up CUDA and WSL2 for Windows 11 (including PyTorch and TensorFlow GPU)](https://www.freecodecamp.org/news/how-to-set-up-cuda-and-wsl2-for-windows-11-including-pytorch-and-tensorflow-gpu/) — freecodecamp.org
  2. [GPU in Windows Subsystem for Linux (WSL) | NVIDIA Developer](https://developer.nvidia.com/cuda/wsl) — developer.nvidia.com
  3. [Can't install PyTorch with CUDA enabled on WSL](https://stackoverflow.com/questions/76238354/cant-install-pytorch-with-cuda-enabled-on-wsl) — stackoverflow.com（Brave Discussions 区首条）

### 2.3 补充定向检索（6 组，均 HTTP 200）

#### Q6 · `site:docs.pytorch.org torch.inference_mode`

- Brave URL：<https://search.brave.com/search?q=site%3Adocs.pytorch.org%20torch.inference_mode>
- HTTP：**200**
- 前 3 条：1）[inference_mode — PyTorch 2.15 documentation](https://docs.pytorch.org/docs/2.15/generated/torch.autograd.grad_mode.inference_mode.html)；2）[torch.nn](https://docs.pytorch.org/docs/2.15/nn.html)；3）[torch.Tensor](https://docs.pytorch.org/docs/2.15/tensors.html)

#### Q7 · `site:pytorch.org/blog accelerated CPU inference Inductor torch.compile`

- Brave URL：<https://search.brave.com/search?q=site%3Apytorch.org%2Fblog%20accelerated%20CPU%20inference%20Inductor%20torch.compile>
- HTTP：**200**
- 前 3 条：1）[Accelerated CPU Inference with PyTorch Inductor using torch.compile - PyTorch](https://pytorch.org/blog/accelerated-cpu-inference/)；2）[Accelerated PyTorch inference with torch.compile on AWS Graviton processors - PyTorch](https://pytorch.org/blog/accelerated-pytorch-inference/)；3）[High-performance quantized LLM inference on Intel CPUs with native PyTorch](https://pytorch.org/blog/high-performance-quantized-llm-inference-on-intel-cpus-with-native-pytorch/)

#### Q8 · `site:docs.pytorch.org channels_last memory_format`

- Brave URL：<https://search.brave.com/search?q=site%3Adocs.pytorch.org%20channels_last%20memory_format>
- HTTP：**200**
- 前 3 条：1）[Channels Last Memory Format in PyTorch](https://docs.pytorch.org/tutorials/intermediate/memory_format_tutorial.html)；2）torch.nn.utils.memory_format.convert_conv2d_weight_memory_format — Brave 页面显示为 docs.pytorch.org 下的 API 页；3）NXP eIQ Dim Order Support — ExecuTorch 1.3 documentation — Brave 页面显示为 docs.pytorch.org 下的页面。第 2、3 条结果链接为 `/go/v1/...`，未在正文暴露可直接复制的完整目标 URL，不编造链接

#### Q9 · `site:docs.pytorch.org torch.compile get-started`

- Brave URL：<https://search.brave.com/search?q=site%3Adocs.pytorch.org%20torch.compile%20get-started>
- HTTP：**200**
- 前 3 条：1）[Introduction to torch.compile](https://docs.pytorch.org/tutorials/intermediate/torch_compile_tutorial.html)；2）Getting Started — PyTorch main documentation（页面显示路径 `docs.pytorch.org › user guide › torch.compiler › getting started`）；3）[PyTorch 2.x | PyTorch](https://pytorch.org/get-started/pytorch-2.0/)

#### Q10 · `site:onnxruntime.ai CUDA ExecutionProvider performance tuning`

- Brave URL：<https://search.brave.com/search?q=site%3Aonnxruntime.ai%20CUDA%20ExecutionProvider%20performance%20tuning>
- HTTP：**200**
- 前 3 条：1）[NVIDIA - CUDA | onnxruntime](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html)；2）[Execution Providers | onnxruntime](https://onnxruntime.ai/docs/execution-providers/)；3）[Profiling tools | onnxruntime](https://onnxruntime.ai/docs/performance/tune-performance/profiling-tools.html)

#### Q11 · `site:docs.openvino.ai PyTorch inference speedup CPU`

- Brave URL：<https://search.brave.com/search?q=site%3Adocs.openvino.ai%20PyTorch%20inference%20speedup%20CPU>
- HTTP：**200**（Brave 自动把查询显示为 `pytorch inference speed up cpu`，页面仍返回结果）
- 前 3 条：1）[PyTorch Deployment via “torch.compile” — OpenVINO™ documentation](https://docs.openvino.ai/2024/openvino-workflow/torch-compile.html)；2）Performance tricks in OpenVINO for latency mode — Brave 页面显示路径为 `docs.openvino.ai › 2023.3 › notebooks › 109-latency-tricks-with-output.html`；3）OpenVINO Quick Start Guide PDF — Brave 页面显示路径为 `docs.openvino.ai › 2025 › _static › download › OpenVINO_Quick_Start_Guide.pdf`（第 2、3 条结果链接为 `/go/v1/...`，不编造直接链接）

## 3. 一手来源笔记

### 3.1 推理运行时与数值语义

| 来源与完整 URL | HTTP | 原文关键事实 | 对本任务的判断 |
| --- | ---: | --- | --- |
| PyTorch · `inference_mode`：<https://docs.pytorch.org/docs/2.16/generated/torch.autograd.grad_mode.inference_mode.html> | 200 | “InferenceMode is analogous to no_grad and should be used when you are certain your operations will not interact with autograd (e.g., during data loading or model evaluation).” “Compared to no_grad, it removes additional overhead by disabling view tracking and version counter bumps.” 并说明该模式线程局部、比 `no_grad` 更严格。 | 仓库已在全部关键前向路径使用，方向正确，无需改动；收益是减少 autograd 元数据开销，不是改变模型数学公式。 |
| PyTorch · `torch.compile` API：<https://docs.pytorch.org/docs/2.16/generated/torch.compile.html> | 200 | “Optimizes given model/function using TorchDynamo and specified backend.” 默认 `backend="inductor"`；`mode` 支持 `default`、`reduce-overhead`、`max-autotune`、`max-autotune-no-cudagraphs`；`reduce-overhead` 通过 CUDA graphs 降低小 batch 的 Python 开销，但会增加内存；每帧最多可关联多个编译结果直到 `recompile_limit`（默认 8），之后回退 eager；`fullgraph=False` 会尝试自动切分可编译区域。 | 有冷启动与重编译成本；会改变内核融合/浮点归约顺序，必须重跑 1e-5 一致性门限。仅适合作为隔离探针，不应未验证就进主线。 |
| PyTorch 官方博客 · Accelerated CPU Inference with PyTorch Inductor using torch.compile：<https://pytorch.org/blog/accelerated-cpu-inference/> | 200 | 文章先指出优化前 “with 45% of TorchBench, 100% of Hugging Face, and 75% of TIMM models performing worse than eager mode”。经 Intel/oneDNN 优化后，几何平均加速（单路多线程）为 TorchBench **1.39×**、Hugging Face **1.20×**、TIMM **1.73×**；单核单线程为 **1.29× / 1.15× / 1.37×**。 | 说明 `torch.compile` 的 CPU 收益取决于模型与硬件，不能直接外推到本 ConvNeXt-Tiny；且这些数字是 Intel CPU 上的测量，不是 RTX 5070 或 WSL 通用保证。 |
| PyTorch · Quantization：<https://docs.pytorch.org/docs/2.16/quantization.html> | 200 | 页面（Updated On: Oct 28, 2026）说明：“We are centralizing all quantization related development to torchao”，旧 eager/FX 量化接口计划迁移，并提到计划删除 `torch.ao.quantization`。 | PyTorch 量化 API 正处于迁移期；当前任务也没有把量化收益作为硬目标，不应为此引入新依赖与数值风险。 |
| ONNX Runtime · Model optimizations：<https://onnxruntime.ai/docs/performance/model-optimizations/> | 200 | 页面说明这些技术用于 “reduce model size and/or complexity to improve performance”，列出的类别包括量化、Float16/混合精度、图优化、ORT 模型格式和 ORT 格式运行时优化。 | ORT 的收益需要先导出/转换和调优；它不是无缝替换。 |
| ONNX Runtime · Quantize ONNX Models：<https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html> | 200 | “Quantization in ONNX Runtime refers to 8 bit linear quantization”；明确写着 “Quantization is not a loss-less transformation. It may negatively affect a model’s accuracy.” 静态量化需校准数据，动态量化在每次前向计算量化参数。 | 量化确定不是无损，不能继续用当前“单图/批量最大差 3.725e-08”的验收口径；必须当作新模型重新验收。 |
| ONNX Runtime · Graph optimizations：<https://onnxruntime.ai/docs/performance/model-optimizations/graph-optimizations.html> | 200 | Basic 级是 “semantics-preserving graph rewrites”，Extended 级包含算子融合，Layout 级会改为 `NCHWc`；文档同时写明 “All optimizations are enabled by default.”，离线优化模型必须与目标硬件/选项匹配。 | 即使不量化，图和布局优化也会改变执行路径；默认打开并不等于与 PyTorch FP32 输出逐位一致。 |
| ONNX Runtime · Float16 and mixed precision：<https://onnxruntime.ai/docs/performance/model-optimizations/float16.html> | 200 | 转 FP16 “can decrease the model size (up to half) and improve performance on some GPUs”，但 “There may be some accuracy loss”；CPU 版 ONNX Runtime 不支持 FP16 算子，混合精度工具必须在 GPU 上运行。 | WSL CPU-only 环境既没有 GPU，也不会有 FP16 CPU 收益；完全不适合本任务。 |
| ONNX Runtime · CUDA Execution Provider：<https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html> | 200 | 文档给出 CUDA 12.8 对应 cuDNN 9.x 的包矩阵；`use_tf32` “Default value: 1”，即默认开启 TF32，可设为 0 关闭；还列出 CUDA Graphs 首次运行捕获开销、I/O Binding、`prefer_nhwc` 等选项。 | 当前 PyTorch 路径已显式关闭 TF32；若引入 ORT CUDA，必须同样手动关闭 TF32 并重新验证，否则数值基准会变。还新增 DLL/CUDA/cuDNN 对齐工作。 |
| OpenVINO · Converting a PyTorch Model：<https://docs.openvino.ai/2025/openvino-workflow/model-preparation/convert-model-pytorch.html> | 200 | `openvino.convert_model` 支持 `torch.nn.Module`、`torch.jit.ScriptModule`、`ScriptFunction`、`torch.export.ExportedProgram`；对 `nn.Module` 常需 `example_input`，内部会用 `torch.jit.trace`，并说明提供 `example_input` 往往更利于正确性与性能。 | 多一个转换步骤和形状约束；当前目标硬件是 NVIDIA GPU，OpenVINO 主要面向 Intel CPU/GPU/NPU，不是本机首选。 |
| OpenVINO · PyTorch Deployment via “torch.compile”：<https://docs.openvino.ai/2025/openvino-workflow/torch-compile.html> | 200 | “The torch.compile feature enables you to use OpenVINO for PyTorch-native applications. It speeds up PyTorch code by JIT-compiling it into optimized kernels.” | 可做 CPU 侧对照，但不是零成本；需要 OpenVINO 包和转换/编译验证。 |
| NVIDIA TensorRT · Best Practices：<https://docs.nvidia.com/deeplearning/tensorrt/latest/performance/best-practices.html> | 200 | 文档强调 “measure first, optimize, then measure again” 的闭环；优化包括 batching、CUDA graphs、layer/pointwise fusion、precision control，并明确提示 engine 反序列化会执行本机代码，线上只接受可信/签名 engine。 | 对当前 100 ms 量级的离线编码与 47 ms C11 在线检索来说，引入 TensorRT 的构建、版本绑定和安全边界成本过高。 |
| NVIDIA TensorRT · Accuracy Considerations：<https://docs.nvidia.com/deeplearning/tensorrt/latest/inference-library/accuracy-considerations.html> | 200 | “TF32, enabled by default in TensorRT, uses an 8-bit exponent and a 10-bit mantissa”；FP16 “can exhibit reduced precision due to its limited precision and range”；量化会引入 rounding errors 与 clamping errors。 | TensorRT 默认精度/量化都会改变数值稳定性；当前任务要求严格可复现证据，不适合作为主线后端。 |
| PyTorch 教程 · Channels Last Memory Format：<https://docs.pytorch.org/tutorials/intermediate/memory_format_tutorial.html> | 200 | “Channels last memory format is implemented for 4D NCHW Tensors only.”；在 GPU 上最大收益出现在支持 Tensor Core 的 NVIDIA 硬件、使用 FP16/AMP 时，“over 22% performance gains” 是 ResNet50 场景；遇到不支持 channels_last 的算子会插入 permutation，带来开销。 | 与现有负结果一致：当前是 FP32 ConvNeXt-Tiny，batch=64 反而慢约 2.3%；保持 contiguous。 |

### 3.2 构建工具链

| 来源与完整 URL | HTTP | 原文关键事实 | 对本任务的判断 |
| --- | ---: | --- | --- |
| CMake · `cmake-generators(7)`：<https://cmake.org/cmake/help/latest/manual/cmake-generators.7.html> | 200 | “CMake Generators are platform-specific so each may be available only on certain platforms.” 每个 build tree 必须恰好选一个 generator；Makefile Generators 列表包含 `MinGW Makefiles` 与 `Unix Makefiles`。 | CMake 可覆盖 Windows/MinGW 与 WSL/Unix，但 generator 和本机工具链必须分别选择；不能在 Linux 生成后直接拿到 Windows 执行。 |
| CMake · `project`：<https://cmake.org/cmake/help/latest/command/project.html> | 200 | `project(<PROJECT-NAME> [<language-name>...])` 会设置 `PROJECT_SOURCE_DIR` / `PROJECT_BINARY_DIR` 等变量，并可选 `LANGUAGES C`。 | 仓库 `CMakeLists.txt:1-6` 已正确设置 `cmake_minimum_required(VERSION 3.16)`、`project(rose_engine C)`、`CMAKE_C_STANDARD 11`、`CMAKE_C_STANDARD_REQUIRED ON`、`CMAKE_C_EXTENSIONS OFF`。 |
| mingw-w64 官方站：<https://www.mingw-w64.org/> | 200 | “Mingw-w64 is a collection of header files, import libraries, libraries and tools that, when combined with a compiler toolchain, such as GCC or LLVM, provides a complete development environment for building native Windows applications and libraries.” | 当前 Windows 的 gcc 8.1.0 是 MinGW-w64 工具链；生成的是原生 PE x86_64 可执行文件。 |
| mingw-w64 · CMake：<https://www.mingw-w64.org/build-systems/cmake/> | 200 | CMake 对 mingw-w64 支持良好，并给出 `if(MINGW)` 检测和工具链示例。 | 仓库 `CMakeLists.txt:33-35,54-56` 已对 `MINGW` 加 `-D__USE_MINGW_ANSI_STDIO=1`，与脚本一致。 |
| GCC · Optimize Options：<https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html> | 200 | `-O2` 执行 “nearly all supported optimizations that do not involve a space-speed tradeoff”；`-O3` 再启用更多循环优化；`-Ofast` “Disregard strict standards compliance” 并打开 `-ffast-math` 等。 | 当前 `-O2` 不是低优化；不要为了提速改成 `-Ofast`/`-ffast-math`，否则会破坏 IEEE/NaN/确定性验收。 |

### 3.3 Python 打包与隔离

| 来源与完整 URL | HTTP | 原文关键事实 | 对本任务的判断 |
| --- | ---: | --- | --- |
| pip · `pip install`：<https://pip.pypa.io/en/stable/cli/pip_install/> | 200 | `-t, --target <dir>`：“Install packages into <dir>. By default this will not replace existing files/folders in <dir>. Use --upgrade to replace existing packages in <dir> with new versions.” 另提供 `--no-deps`、`--no-index`、`--find-links`、`--prefix` 等。 | `--target` 只是把包解到指定目录并把路径加入 `sys.path`，**不是虚拟环境**；dist 必须自己用 `-I` + bootstrap 保证 dist 优先，且 `--no-deps` 避免把 torch 重新装进 dist。 |
| pip · `pip wheel`：<https://pip.pypa.io/en/stable/cli/pip_wheel/> | 200 | Wheel 是 “built-package format”，优势是 “not recompiling your software during every install”；`pip wheel --no-deps .` 覆盖 `build` 的 wheel 范围。 | 成品构建应先产出 `rose_detect-1.0.0-*.whl` 并将 wheel 的 SHA-256 写进 manifest；C 引擎和 artifacts 不属于 wheel，必须另行拷贝和记录哈希。 |
| pip · `pip download`：<https://pip.pypa.io/en/stable/cli/pip_download/> | 200 | `pip download` 与 `pip install` 做同样的解析和下载但不安装，下载目录可传给 `pip install --find-links`，用于离线或受限环境。 | 可作为 WSL/离线机器的 wheelhouse 方案；注意仓库 `requirements.txt` 固定的是 Windows CUDA 版 `torch==2.11.0+cu128`，**不能直接在 WSL CPU 环境原样安装**。 |
| Python Packaging User Guide · pip + venv：<https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/> | 200 | `venv` 创建隔离的 Python 环境，使不同项目的包互不干扰；激活后 `pip install` 只装进该环境。 | 最强的依赖隔离方式，但 Windows 直接创建含 torch/CUDA 的 venv 需要数 GB 下载和磁盘；推荐源隔离用 `--target` + bootstrap，WSL 可用 dist 内 `.venv` 承载 CPU 依赖。 |
| Python 3.12 文档 · 命令行 `-I`：<https://docs.python.org/3.12/using/cmdline.html#cmdoption-I> | 200 | “Run Python in isolated mode. This also implies -E, -P and -s options.” 隔离模式下不会把不安全路径加入 `sys.path`，并忽略所有 `PYTHON*` 环境变量（如 `PYTHONPATH`、`PYTHONHOME`）。3.15 文档同义描述为不把 `sys._path0` 前置到 `sys.path`。 | 这是 dist 启动器防 `PYTHONPATH` 注入、防从仓库 cwd 误导入的关键；`bootstrap.py` 还会显式过滤 manifest 中的 `source_repo` 路径并断言 `rose_detect.__file__` 位于 dist 内。 |
| PyInstaller · Using PyInstaller：<https://pyinstaller.org/en/stable/usage.html> | 200 | 提供 `--onedir`（默认）、`--onefile`、`--add-data`、`--add-binary`、`--hidden-import`、`--collect-all`、`--copy-metadata` 等选项；`--noupx` 可禁用 UPX。 | 对 torch + torchvision 这种大型依赖，需要收集隐藏导入/二进制和数据文件，包体大且容易漏文件；不如显式 dist + wheel/venv 透明可审计。 |
| PyInstaller · Operating Mode：<https://pyinstaller.org/en/stable/operating-mode.html> | 200 | 输出 “specific to the active operating system and the active version of Python”；onedir 默认、便于调试；onefile 每次启动解压到临时 `_MEIxxxx`，启动更慢，崩溃时可能遗留临时目录；Linux 不打包 glibc，构建机器越老越兼容。 | 不采纳 PyInstaller 作为主交付方式；如果未来需要单文件分发，只作为可选二次封装，不替代可审计的 dist 目录与 manifest。 |

### 3.4 Windows / WSL GPU 与运行时差异

| 来源与完整 URL | HTTP | 原文关键事实 | 对本任务的判断 |
| --- | ---: | --- | --- |
| NVIDIA · CUDA on WSL User Guide：<https://docs.nvidia.com/cuda/wsl-user-guide/index.html> | 200 | CUDA on WSL 需要 WSL 2；只需安装最新 NVIDIA Windows 显示驱动，“Do not install any Linux display driver in WSL”；宿主驱动在 WSL 中映射为 `libcuda.so`。文档还列出统一内存、pinned system memory、NVML 查询等限制。 | 当前 WSL 有 `/usr/lib/wsl/lib/libcuda.so` 只说明宿主驱动映射存在；本次 `torch 2.15.0+cpu` 仍是 CPU 轮子，`torch.cuda.is_available()` 为 False。要改走 CUDA 必须重装 CUDA 版 PyTorch（巨量下载），本报告不假设它存在。 |

### 3.5 关键失败/纠错记录（原始探测）

以下 URL 实际抓取为 **HTTP 404**，已换用正确版本 URL；不会把失败页面作为证据：

| 原始 URL | HTTP | 处理 |
| --- | ---: | --- |
| <https://docs.pytorch.org/docs/stable/generated/torch.inference_mode.html> | 404 | 实际正确路径是 `generated/torch.autograd.grad_mode.inference_mode.html`，已改为抓取 2.16 页面（200）。 |
| <https://docs.pytorch.org/docs/2.16/generated/torch.inference_mode.html> | 404 | 同上。 |
| <https://docs.pytorch.org/docs/stable/generated/torch.channels_last.html> | 404 | 无此 API 页；改抓 `torch/tutorials/intermediate/memory_format_tutorial.html`（200）。 |
| <https://docs.openvino.ai/2025/torch-compile.html> | 404 | 正确路径为 `2025/openvino-workflow/torch-compile.html`（200）。 |

（说明：本节上表保留实际发生的 4 个 404 探测记录；后续结论均基于对应的 HTTP 200 页面。）

## 4. 横向对比表

### 4.1 推理后端对比

| 方案 | 机制 | 是否改变数值稳定性 | 部署复杂度 | 当前任务适用性 | 预期收益 | 风险 |
| --- | --- | --- | --- | --- | --- | --- |
| **PyTorch eager（当前主线）** | 直接执行 ATen 算子；`model.eval()` + `torch.inference_mode()`；FP32、关闭 TF32（`encoder.py:203-211,920,946,1722,1845`） | **不改变**（相对自身基线；固定 CPU/CUDA kernel） | **低**（已安装、已验收） | **最适合**：已有 3.725e-08 一致性和 11/11 验收基线，在线瓶颈是 C11 检索而非 PyTorch | 0（无需新增风险）；已有 GPU 批量 99–107 ms、C11 检索 47 ms/查询 | 依赖解释器与 torch/torchvision；WSL 当前缺 torchvision |
| **`torch.inference_mode()`（已采用）** | 关闭 view tracking 和 version counter bumps，禁止被 autograd 记录；线程局部 | **不改变数学公式**；比 `no_grad` 更严格 | 低（已采用） | **保留**，无需进一步改造 | 小到中等前向开销下降；仓库 4 个前向入口已覆盖 | 推理模式下创建的张量不能参与 autograd；本项目推理路径不需要 |
| **`torch.compile`** | TorchDynamo 捕图 + 指定 backend（默认 Inductor）；可编译区域、动态 shape、CUDA graphs、inductor C++/OpenMP 内核 | **可能改变**浮点归约顺序/内核融合；需重新测最大特征差与预测一致性 | 中—高（冷启动编译、缓存、可能重编译；Windows 还需可用编译工具链） | **可选探针**，不作为主线：当前推理不是在线瓶颈，且必须维持 1e-5 门限 | PyTorch 官方 CPU 博客给出 1.20×–1.73× 的多线程几何平均，但不是本模型/本机保证；CPU `neck-only` 训练可能受益有限 | `recompile_limit` 默认 8 后回退 eager；`reduce-overhead` 增加内存；动态 batch/shape 会重编译；不同模式精度/性能需实测 |
| **ONNX Runtime** | 导出 ONNX；ORT graph basic/extended/layout 优化；可选 CUDA EP / FP16 / INT8 | **可能改变**：图优化、布局、CUDA EP 默认 `use_tf32=1`、FP16/INT8 都会改变数值路径 | 高（新增导出、ONNX/ORT 包、CUDA/cuDNN/DLL 对齐、provider 参数） | **不适用当前主线**：本机已有 PyTorch CUDA；在线增量在 C11，不在编码器 | 在无 PyTorch 的部署环境或大批量 CPU 服务上可能有收益；当前无实测收益 | 新增依赖和版本耦合；默认 TF32 会破坏现有基线；量化不是无损；转换容易丢动态 shape 行为 |
| **OpenVINO** | `ov.convert_model`（支持 nn.Module / ScriptModule / ExportedProgram）→ 编译为 OpenVINO IR；`torch.compile(backend="openvino")` 可走 JIT | **可能改变**；转换、精度和布局优化需重新过门限 | 高（新增 OpenVINO、形状/示例输入、CPU 亲和的 Intel 生态） | **不适用当前 NVIDIA GPU Windows**；仅未来部署到 Intel CPU 时值得试 | Intel CPU 上可能显著加速，但没有本环境实测 | 多一个运行时和转换链；本机 WSL 内存仅 7.6 GiB；无明确部署需求 |
| **TensorRT** | NVIDIA 解析网络/ONNX，构建 per-GPU engine；层融合、Tensor Core、CUDA graphs、FP16/TF32/INT8 | **会改变**：TensorRT 文档明确 TF32 默认开启，FP16 有精度/范围损失，INT8 有 rounding/clamping 误差 | 很高（engine 与 GPU/驱动/TensorRT 版本绑定，构建耗时，需信任边界） | **不适用**：batch 只有 1/64，推理是离线建库和单图，收益抵不过复杂度 | 高吞吐 NVIDIA 服务场景可能高；当前 490/9321 规模无必要 | engine 反序列化执行本机代码；版本/硬件漂移；精度与验收风险；增加供应商锁定 |
| **量化（PyTorch/torchao 或 ORT INT8）** | 用低比特权重/激活表示和 scale/zero_point 近似浮点；动态/静态校准/QAT 等 | **会改变**（ORT 明文 “not a loss-less transformation”；PyTorch 量化迁移到 torchao） | 高（校准、算子覆盖、端到端回归） | **不适用当前主线**：当前验收是 100% 精确等价与极小误差，不接受精度换速度 | CPU 上（尤其 VNNI）可能提速并缩小模型；当前在线编码占比很低 | 精度/召回下降、需重新训练/校准/验收；PyTorch 旧 API 迁移中；不能沿用当前 checkpoint/证据 |
| **`channels_last`** | 4D NCHW 张量改用 NHWC stride，提升卷积 Tensor Core 局部性；仅支持 4D NCHW | **可能改变**（内存布局带来的浮点归约顺序差异）；实测最大差 2.98e-08 | 低—中（改模型与输入内存格式；不支持算子会插入 permutation） | **不采纳**：已有实测无一致收益 | 实测 batch=64 0.977×（更慢）、batch=1 1.017×；官方教程的 >22% 是 FP16/AMP + Tensor Core 的 ResNet50 数据 | 增加布局转换/不兼容算子开销；改变与现有特征库的一致性，必须重提特征库 |

**推理结论**：当前任务的“在线热路径”是 C11 精确球树（约 47 ms/查询），深度编码只发生在离线建库或单张图入口；在严格 0 差异 / 1e-5 一致性的验收下，保留当前 eager 是最优工程解。`torch.compile` 可以在 dist 内做一次只读 A/B 探针，但只有同时满足“输出最大差 ≤ 1e-5、全部预测与 Top-K 相同、冷启动与稳态都更快”才考虑。

### 4.2 构建与打包对比

| 方案 | 机制 | 是否改变数值稳定性 | 部署复杂度 | 当前任务适用性 | 预期收益 | 风险 |
| --- | --- | --- | --- | --- | --- | --- |
| **CMake 3.16+** | `CMakeLists.txt` 生成原生 build 文件；当前构建静态库 `rosecore`（13 个 C 源文件）+ `rose_engine`，C11 严格 flags；可选 ASan/UBSan | **不变**（使用同一编译器、同一 `-O2` flags 时）；`ROSE_SANITIZE=ON` 只影响调试性能 | 中（需 CMake 和对应 generator；Windows 当前无 cmake） | **可选的规范化构建路径**；现有 `build.ps1`/`build.sh` 更轻、已实测 | 统一 build 描述、支持 `ROSE_SANITIZE`、易接入 CI | 当前 `CMakeLists.txt` 没有 `install()`/打包目标；Windows 未安装 CMake；两端仍须各自生成二进制；重复维护 flags 容易漂移 |
| **MinGW gcc 8.1.0（Windows `scripts/build.ps1`）** | 直接 `gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror -D__USE_MINGW_ANSI_STDIO=1 ... -o build\rose_engine.exe` | **不变**（同一 C11 语义；未用 fast-math） | 低（本机已可编译） | **Windows 主路径**；产出原生 PE x86_64 | 无需 WSL；编译秒级；本次 `objdump -p` 仅显示 `KERNEL32.dll`、`msvcrt.dll` 导入，没有额外的 MinGW runtime DLL | gcc 8.1 较旧；ASan/UBSan 支持不等于 WSL gcc 15.2；只能在 Windows 运行生成的 exe |
| **WSL gcc 15.2.0（`scripts/build.sh`）** | `gcc -std=c11 -O2 ... -o build/rose_engine -lm` | **不变**；ASan/UBSan 在 WSL 15.2 已验证 | 低—中（需 WSL，ELF 只在 Linux 运行） | **WSL/Linux dist 与 sanitizer 主路径**；不能把 WSL 生成的 ELF 当 Windows 引擎 | 新版 GCC、CMake 4.2.3、可做内存/UB 体检 | ELF 与 PE 不通用；glibc 版本绑定；WSL 缺 torchvision 与预训练缓存 |
| **`pip wheel`** | PEP 517 构建 wheel；`pip wheel . --no-deps -w <dir>`；安装时不重新编译 | **不变**（纯 Python 包；依赖仍由运行环境提供） | 低 | **推荐作为 dist 的 Python 包来源**；当前 `pyproject.toml` 为 setuptools backend，version 1.0.0 | 标准化产物、可记录 SHA-256、支持 `--target`/venv/离线安装 | wheel 不包含引擎、artifacts、启动器；必须由 dist 脚本组装并写 manifest；从仓库直接 wheel 可能产生 egg-info，建议复制源到临时目录再 build |
| **`pip install --target <dir>`** | 把包和 `.dist-info` 解到指定目录；默认不覆盖已有文件，`--upgrade` 才替换；需自己将该目录放入 `sys.path` | **不变**（`--no-deps` 时不改依赖版本） | 低—中 | **推荐作为 dist 内 `rose_detect` 的来源**（`--no-deps --upgrade --target dist`） | 不复制整个虚环境、体积小、物理上独立于仓库；dist 根目录直接有 `rose_detect/` | 不是虚拟环境；若目标环境缺 torch/torchvision 仍会失败（WSL 当前就缺 torchvision）；必须用 `-I`/bootstrap 防仓库 clone 抢占 |
| **`venv`** | 独立 Python 环境与 site-packages；`python -m venv` | **不变**（取决于安装包版本） | 中—高（需安装依赖，torch/CUDA 体积大） | **可选**：WSL dist 内 `.venv` 承载 CPU 版 torch/torchvision；Windows 非必须 | 完整依赖隔离，不受系统 site-packages 影响 | Windows 装 CUDA torch 成本高；WSL 7.6 GiB 内存与下载时间；`--system-site-packages` 会削弱隔离，不建议默认开启 |
| **PyInstaller** | 分析 import，打包 Python 解释器、模块和二进制到 onedir/onefile；OS 与 Python 版本特定 | 通常**不变**，但冻结路径、动态导入、torch 扩展可能引入运行时差异 | 高（torch/torchvision 收集复杂、包巨大、冷启动慢） | **不推荐作为主交付**；当前显式 dist + 启动器已满足隔离且更可审计 | 单文件夹/单文件分发方便，用户无需装 Python | onefile 每次解压到临时目录；隐藏导入遗漏；体积巨大；Linux 不打包 glibc；对新机器仍可能缺 GPU 驱动等系统依赖 |

## 5. 成品系统与仓库源码隔离方案

### 5.1 目标与设计原则

**目标目录（与仓库完全分离，仓库源码不可被运行时 import）**：

- Windows：`C:\Users\13998\Desktop\rose-detect-dist-win`
- WSL Linux：`/home/chy/rose-detect-dist-linux`

**必须同时满足的 6 条约束**：

1. `rose_detect` 包从 dist 根目录的独立副本导入，绝不从 `C:\Users\13998\OneDrive\Desktop\123\rose_detect` 或 `/mnt/c/.../123/rose_detect` 导入。
2. 启动时使用 `python -I`：依据 Python 官方文档，隔离模式隐含 `-E`、`-P`、`-s`，忽略 `PYTHONPATH` 等 `PYTHON*` 变量，并把 `sys.path` 中的不安全路径去掉；`bootstrap.py` 再显式删除 manifest 记录的 `source_repo` 路径，当前位置第一项插入 dist 根。
3. `bootstrap.py` 在 import 后断言 `rose_detect.__file__` 位于 dist 内，并扫描 `sys.modules` 中所有 `rose_detect*` 模块的 `__file__` 也位于 dist 内；否则以非零退出码拒绝运行。
4. `rose_engine` 默认解析到 dist 内：启动器设置 `ROSE_ENGINE`；`bootstrap.py` 再做一次强制设置。依据 `rose_detect/engine.py:24-52`，显式 `--engine` 仍可覆盖，但默认不会回落到仓库 `build/` 或 `PATH`。
5. 训练/测试的输出写入 dist 内 `work/`，不写入仓库、不覆盖 dist 内只读的 `artifacts/` 快照。
6. `dist_manifest.json` 记录版本、构建时间、源仓库路径、引擎/包/文件 SHA-256、构建平台、Python 环境和全部自检命令。

### 5.2 目录布局

Windows：

```text
C:\Users\13998\Desktop\rose-detect-dist-win\
├─ rose-detect.cmd              # 启动器（python -I bootstrap.py）
├─ bootstrap.py                 # 路径隔离 + import 来源断言 + 调用 rose_detect.cli:main
├─ dist_manifest.json           # 版本/时间/源路径/SHA-256/自检命令
├─ engine\
│  └─ rose_engine.exe           # MinGW gcc 编译的 PE x86_64
├─ rose_detect\                 # pip install --no-deps --target 生成的独立包副本
├─ rose_detect-1.0.0.dist-info\
├─ scripts\
│  └─ acceptance_check.py       # 验收矩阵脚本（从仓库复制，不修改逻辑）
├─ artifacts\                   # 只读快照（供 predict/acceptance；约 182 MB）
├─ torch_cache\hub\checkpoints\
│  └─ convnext_tiny-983f1562.pth
└─ work\                        # 运行输出（训练/测试/自检），可随时删除重建
```

WSL Linux：

```text
/home/chy/rose-detect-dist-linux/
├─ rose-detect.sh               # 启动器（ROSE_ENGINE + python -I bootstrap.py）
├─ bootstrap.py
├─ dist_manifest.json
├─ engine/
│  └─ rose_engine               # WSL gcc 15.2 编译的 ELF x86_64
├─ rose_detect/                 # 独立包副本
├─ rose_detect-1.0.0.dist-info/
├─ scripts/
│  └─ acceptance_check.py
├─ artifacts/                   # 只读快照
├─ torch_cache/hub/checkpoints/
│  └─ convnext_tiny-983f1562.pth
├─ .venv/                       # 可选但推荐：WSL CPU 版 torch/torchvision 等依赖
└─ work/
```

> 说明：dist 内 `.venv` 只是为了让 WSL 拥有独立的 CPU PyTorch 依赖；即使使用它，`rose_detect` 仍从 dist 根目录优先导入，`.venv` 不提供 `rose_detect`。Windows 默认复用现有 Python 3.12 环境的 torch/torchvision，实现“源码隔离”；若要求“连第三方依赖也隔离”，可再为 Windows 建 dist 内 `.venv` 并从 `requirements.txt` 安装（磁盘与下载代价大）。

### 5.3 `dist_manifest.json` 结构与示例

构建脚本会自动生成以下结构（下例展示字段；`<...>` 为构建时计算值，`engine_sha256` 用本次只读核对的现有 `build\rose_engine.exe` 举例）：

```json
{
  "schema": "rose-detect-dist-manifest/v1",
  "name": "rose-detect",
  "version": "1.0.0",
  "built_at_utc": "<YYYY-MM-DDTHH:MM:SSZ>",
  "platform": "windows-x86_64",
  "python_executable": "C:\\...\\python.exe",
  "python_version": "Python 3.12.14",
  "source_repo": "C:\\Users\\13998\\OneDrive\\Desktop\\123",
  "dataset_root_hint": "C:\\Users\\13998\\OneDrive\\Desktop\\选题3-数据集",
  "engine": {
    "path": "engine/rose_engine.exe",
    "sha256": "41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f",
    "version": "1.0.0",
    "protocol": "ROSE_ENGINE_JSON_V1"
  },
  "package_wheel": {
    "file": "rose_detect-1.0.0-py3-none-any.whl",
    "sha256": "<wheel-sha256>"
  },
  "artifacts_snapshot": {
    "source": "C:\\Users\\13998\\OneDrive\\Desktop\\123\\artifacts",
    "files": 157,
    "bytes": 182087598
  },
  "self_check": [
    "rose-detect.cmd --version",
    "engine\\rose_engine.exe version",
    "engine\\rose_engine.exe test-ds",
    "engine\\rose_engine.exe test-ae --e-dist 2.0 --trace",
    "engine\\rose_engine.exe test-ae --e-dist 1.5",
    "rose-detect.cmd predict-one ...",
    "rose-detect.cmd predict-batch ...",
    "python -I scripts\\acceptance_check.py --dataset-root \"C:\\Users\\13998\\OneDrive\\Desktop\\选题3-数据集\\ros\" --artifacts artifacts --out-dir work\\selfcheck\\acceptance_existing"
  ],
  "files": [
    {
      "path": "engine/rose_engine.exe",
      "bytes": 248940,
      "sha256": "41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f"
    }
  ]
}
```

- 版本取自 `pyproject.toml:5-8` / `rose_detect/__init__.py:5`，并用 `rose_engine version` 取得原生协议版本。
- `files[]` 覆盖 dist 内除 `dist_manifest.json` 本身和 `__pycache__` 之外的所有普通文件；路径使用 `/` 相对路径，字节数与 SHA-256 逐文件记录。
- `source_repo` 只作为审计元数据与启动时路径过滤依据，不会把该路径写进 `rose_detect` 源码；`bootstrap.py` 扫描时只读取 manifest JSON。

### 5.4 `bootstrap.py`（dist 内固定文件）

```python
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DIST_ROOT = Path(__file__).resolve().parent
MANIFEST = DIST_ROOT / "dist_manifest.json"

# 1) 删除 manifest 声明的源仓库路径，防止 editable install / .pth 把仓库带进 sys.path
if MANIFEST.is_file():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    source = data.get("source_repo")
    if source:
        src = Path(source).resolve()

        def outside_repo(item: str) -> bool:
            try:
                p = Path(item or ".").resolve()
            except OSError:
                return True
            return p != src and src not in p.parents

        sys.path[:] = [p for p in sys.path if outside_repo(p)]

# 2) dist 根目录置顶
if str(DIST_ROOT) not in sys.path:
    sys.path.insert(0, str(DIST_ROOT))

# 3) 默认引擎与离线预训练缓存全部锁定到 dist
os.environ["ROSE_ENGINE"] = str(
    DIST_ROOT / "engine" / ("rose_engine.exe" if os.name == "nt" else "rose_engine")
)
os.environ.setdefault("TORCH_HOME", str(DIST_ROOT / "torch_cache"))

# 4) 导入并验证来源，绝不静默回退到仓库
import rose_detect

pkg_file = Path(rose_detect.__file__).resolve()
if DIST_ROOT not in pkg_file.parents:
    raise SystemExit(f"[dist-isolation] rose_detect imported outside dist: {pkg_file}")

bad = []
for name, mod in list(sys.modules.items()):
    if name == "rose_detect" or name.startswith("rose_detect."):
        f = getattr(mod, "__file__", None)
        if f and DIST_ROOT not in Path(f).resolve().parents:
            bad.append(f"{name}:{f}")
if bad:
    raise SystemExit("[dist-isolation] foreign modules: " + "; ".join(bad))

engine = Path(os.environ["ROSE_ENGINE"]).resolve()
if not engine.is_file() or DIST_ROOT not in engine.parents:
    raise SystemExit(f"[dist-isolation] invalid engine: {engine}")

from rose_detect.cli import main

raise SystemExit(main())
```

### 5.5 启动器

Windows `rose-detect.cmd`：

```bat
@echo off
setlocal
set "DIST_DIR=%~dp0"
set "ROSE_ENGINE=%DIST_DIR%engine\rose_engine.exe"
set "TORCH_HOME=%DIST_DIR%torch_cache"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONPATH="
if defined ROSE_PYTHON (
  "%ROSE_PYTHON%" -I "%DIST_DIR%bootstrap.py" %*
) else (
  python -I "%DIST_DIR%bootstrap.py" %*
)
exit /b %ERRORLEVEL%
```

WSL `rose-detect.sh`：

```bash
#!/usr/bin/env bash
set -euo pipefail
DIST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export ROSE_ENGINE="$DIST_DIR/engine/rose_engine"
export TORCH_HOME="$DIST_DIR/torch_cache"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONNOUSERSITE=1
unset PYTHONPATH || true
if [ -n "${ROSE_PYTHON:-}" ]; then
  PY="$ROSE_PYTHON"
elif [ -x "$DIST_DIR/.venv/bin/python" ]; then
  PY="$DIST_DIR/.venv/bin/python"
else
  PY="/home/chy/pwnenv/bin/python3"
fi
exec "$PY" -I "$DIST_DIR/bootstrap.py" "$@"
```

**为什么设置 `ROSE_ENGINE` 还不够？** `rose_detect/engine.py:24-52` 的优先级是 explicit → env → `repo_root()/build/...` → PATH。dist 内包路径是 `dist/rose_detect/engine.py`，`repo_root()` 等于 `dist`，所以它只会自动找 `dist\build\...` 和 `dist\c\...`，**不会**自动找到 `dist\engine\rose_engine.exe`。因此启动器必须设置 `ROSE_ENGINE`（或调用时在子命令后显式传 `--engine`）；`bootstrap.py` 也兜底设置一次。

### 5.6 Windows 构建脚本（候选文件：`scripts/build_dist.ps1`）

> 本脚本只读仓库源码与 artifacts，所有构建/安装/写入均发生在 dist staging；不会改动仓库源码。请用 PowerShell 7（`pwsh`）执行，避免中文路径在 Windows PowerShell 5 下的编码问题。

```powershell
param(
    [string]$Repo = "C:\Users\13998\OneDrive\Desktop\123",
    [string]$Dist = "C:\Users\13998\Desktop\rose-detect-dist-win",
    [string]$Python = "python",
    [string]$DatasetRoot = "C:\Users\13998\OneDrive\Desktop\选题3-数据集"
)
$ErrorActionPreference = "Stop"
$stage = "$Dist.staging"
if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path "$stage\engine", "$stage\scripts", "$stage\torch_cache\hub\checkpoints", "$stage\work" | Out-Null

# 1) 直接编译引擎到 staging（不写仓库 build/）
$srcs = Get-ChildItem (Join-Path $Repo "c\src\*.c") | ForEach-Object { $_.FullName }
$main = Join-Path $Repo "c\cli\rose_engine_main.c"
$inc  = Join-Path $Repo "c\include"
$engine = Join-Path $stage "engine\rose_engine.exe"
& gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror `
    -D__USE_MINGW_ANSI_STDIO=1 -finput-charset=UTF-8 -fexec-charset=UTF-8 `
    "-I$inc" -o $engine @srcs $main
if ($LASTEXITCODE -ne 0) { throw "gcc failed: $LASTEXITCODE" }

# 2) 临时源副本 -> wheel，再 --no-deps --target 到 staging 根
$tmpSrc = Join-Path $env:TEMP ("rose_build_src_" + [guid]::NewGuid().ToString("N"))
$wheelDir = Join-Path $env:TEMP ("rose_build_wheel_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $tmpSrc, $wheelDir | Out-Null
Copy-Item -LiteralPath (Join-Path $Repo "pyproject.toml") -Destination $tmpSrc
Copy-Item -LiteralPath (Join-Path $Repo "rose_detect") -Destination $tmpSrc -Recurse
& $Python -m pip wheel $tmpSrc --no-deps --wheel-dir $wheelDir
if ($LASTEXITCODE -ne 0) { throw "pip wheel failed: $LASTEXITCODE" }
$wheel = Get-ChildItem -LiteralPath $wheelDir -Filter "rose_detect-*.whl" | Select-Object -First 1
& $Python -m pip install --no-deps --upgrade --target $stage $wheel.FullName
if ($LASTEXITCODE -ne 0) { throw "pip install --target failed: $LASTEXITCODE" }

# 3) 验收脚本、artifacts 只读快照、离线预训练权重缓存
Copy-Item -LiteralPath (Join-Path $Repo "scripts\acceptance_check.py") -Destination "$stage\scripts\acceptance_check.py"
Copy-Item -LiteralPath (Join-Path $Repo "artifacts") -Destination "$stage\artifacts" -Recurse
$cache = Join-Path $env:USERPROFILE ".cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth"
if (Test-Path -LiteralPath $cache) {
    Copy-Item -LiteralPath $cache -Destination "$stage\torch_cache\hub\checkpoints\convnext_tiny-983f1562.pth"
} else {
    Write-Warning "missing $cache; train-encoder will need TORCH_HOME cache"
}

# 4) bootstrap.py
$bootstrap = @'
from __future__ import annotations
import json, os, sys
from pathlib import Path
DIST_ROOT = Path(__file__).resolve().parent
manifest = DIST_ROOT / "dist_manifest.json"
if manifest.is_file():
    data = json.loads(manifest.read_text(encoding="utf-8"))
    source = data.get("source_repo")
    if source:
        src = Path(source).resolve()
        def outside_repo(item):
            try:
                p = Path(item or ".").resolve()
            except OSError:
                return True
            return p != src and src not in p.parents
        sys.path[:] = [p for p in sys.path if outside_repo(p)]
if str(DIST_ROOT) not in sys.path:
    sys.path.insert(0, str(DIST_ROOT))
os.environ["ROSE_ENGINE"] = str(DIST_ROOT / "engine" / ("rose_engine.exe" if os.name == "nt" else "rose_engine"))
os.environ.setdefault("TORCH_HOME", str(DIST_ROOT / "torch_cache"))
import rose_detect
pkg = Path(rose_detect.__file__).resolve()
if DIST_ROOT not in pkg.parents:
    raise SystemExit(f"[dist-isolation] rose_detect imported outside dist: {pkg}")
bad = []
for name, mod in list(sys.modules.items()):
    if name == "rose_detect" or name.startswith("rose_detect."):
        f = getattr(mod, "__file__", None)
        if f and DIST_ROOT not in Path(f).resolve().parents:
            bad.append(f"{name}:{f}")
if bad:
    raise SystemExit("[dist-isolation] foreign modules: " + "; ".join(bad))
engine = Path(os.environ["ROSE_ENGINE"]).resolve()
if not engine.is_file() or DIST_ROOT not in engine.parents:
    raise SystemExit(f"[dist-isolation] invalid engine: {engine}")
from rose_detect.cli import main
raise SystemExit(main())
'@
[IO.File]::WriteAllText("$stage\bootstrap.py", $bootstrap.Replace("`r`n", "`n") + "`n", [Text.UTF8Encoding]::new($false))

# 5) 启动器
$launcher = @'
@echo off
setlocal
set "DIST_DIR=%~dp0"
set "ROSE_ENGINE=%DIST_DIR%engine\rose_engine.exe"
set "TORCH_HOME=%DIST_DIR%torch_cache"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONPATH="
if defined ROSE_PYTHON (
  "%ROSE_PYTHON%" -I "%DIST_DIR%bootstrap.py" %*
) else (
  python -I "%DIST_DIR%bootstrap.py" %*
)
exit /b %ERRORLEVEL%
'@
[IO.File]::WriteAllText("$stage\rose-detect.cmd", ($launcher -replace "`n", "`r`n") + "`r`n", [Text.ASCIIEncoding]::new())

# 6) dist_manifest.json
$files = Get-ChildItem -LiteralPath $stage -Recurse -File |
    Where-Object { $_.Name -ne "dist_manifest.json" -and $_.FullName -notmatch '\\__pycache__\\' } |
    Sort-Object FullName
$entries = @()
foreach ($f in $files) {
    $entries += [ordered]@{
        path = $f.FullName.Substring($stage.Length + 1).Replace('\', '/')
        bytes = $f.Length
        sha256 = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLower()
    }
}
$engineVersion = (& $engine version | ConvertFrom-Json)
$artifactsFiles = Get-ChildItem -LiteralPath (Join-Path $Repo "artifacts") -Recurse -File
$manifest = [ordered]@{
    schema = "rose-detect-dist-manifest/v1"
    name = "rose-detect"
    version = "1.0.0"
    built_at_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    platform = "windows-x86_64"
    python_executable = (Get-Command $Python).Source
    python_version = ((& $Python --version 2>&1) | Out-String).Trim()
    source_repo = $Repo
    dataset_root_hint = $DatasetRoot
    engine = [ordered]@{
        path = "engine/rose_engine.exe"
        sha256 = (Get-FileHash -LiteralPath $engine -Algorithm SHA256).Hash.ToLower()
        version = $engineVersion.version
        protocol = $engineVersion.protocol
    }
    package_wheel = [ordered]@{
        file = $wheel.Name
        sha256 = (Get-FileHash -LiteralPath $wheel.FullName -Algorithm SHA256).Hash.ToLower()
    }
    artifacts_snapshot = [ordered]@{
        source = (Join-Path $Repo "artifacts")
        files = $artifactsFiles.Count
        bytes = (($artifactsFiles | Measure-Object -Property Length -Sum).Sum)
    }
    self_check = @(
        "rose-detect.cmd --version",
        "engine\rose_engine.exe version",
        "engine\rose_engine.exe test-ds",
        "engine\rose_engine.exe test-ae --e-dist 2.0 --trace",
        "engine\rose_engine.exe test-ae --e-dist 1.5",
        "rose-detect.cmd predict-one --image artifacts\work_data\demo_samples\Black_Spot\R00005.jpg --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --out-json work\selfcheck\pred_one.json",
        "rose-detect.cmd predict-batch --feature-bank artifacts\features\deep_trained\features_deep_trained256.bin --manifest artifacts\work_data\split_manifest.csv --k 1 --beta 0.0 --retrieval-mode balltree --out-dir work\selfcheck\predict_batch",
        'python -I scripts\acceptance_check.py --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros" --artifacts artifacts --out-dir work\selfcheck\acceptance_existing'
    )
    files = $entries
}
$json = ($manifest | ConvertTo-Json -Depth 8) -replace "`r`n", "`n"
[IO.File]::WriteAllText("$stage\dist_manifest.json", $json + "`n", [Text.UTF8Encoding]::new($false))

# 7) 切换并保留可回滚备份
$backup = "$Dist.bak-" + (Get-Date -Format "yyyyMMdd-HHmmss")
if (Test-Path -LiteralPath $Dist) { Move-Item -LiteralPath $Dist -Destination $backup }
try {
    Move-Item -LiteralPath $stage -Destination $Dist
} catch {
    if (Test-Path -LiteralPath $backup) { Move-Item -LiteralPath $backup -Destination $Dist }
    throw
}
Remove-Item -LiteralPath $tmpSrc, $wheelDir -Recurse -Force
Write-Output "OK dist=$Dist backup=$backup"
```

运行命令：

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_dist.ps1
```

Windows 回滚：脚本切换失败会自动把 `.bak-*` 移回；成功后若要回滚，删除/改名新 dist，再把 `rose-detect-dist-win.bak-<timestamp>` 改名为 `rose-detect-dist-win`。

### 5.7 WSL 构建脚本（候选文件：`scripts/build_dist.sh`）

```bash
#!/usr/bin/env bash
set -euo pipefail

REPO="${1:-/mnt/c/Users/13998/OneDrive/Desktop/123}"
DIST="${2:-$HOME/rose-detect-dist-linux}"
PY="${ROSE_PYTHON:-/home/chy/pwnenv/bin/python3}"
STAGE="$DIST.staging"
TMP_SRC="$(mktemp -d)"
WHEEL_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_SRC" "$WHEEL_DIR"' EXIT

rm -rf "$STAGE"
mkdir -p "$STAGE/engine" "$STAGE/scripts" "$STAGE/torch_cache/hub/checkpoints" "$STAGE/work"

# 1) 编译 Linux 引擎到 staging（不在仓库里产生文件）
gcc -std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror \
    -finput-charset=UTF-8 -fexec-charset=UTF-8 \
    -I"$REPO/c/include" "$REPO"/c/src/*.c "$REPO/c/cli/rose_engine_main.c" \
    -o "$STAGE/engine/rose_engine" -lm
chmod +x "$STAGE/engine/rose_engine"

# 2) 临时源副本 -> wheel -> --target 到 dist 根
cp "$REPO/pyproject.toml" "$TMP_SRC/"
cp -a "$REPO/rose_detect" "$TMP_SRC/rose_detect"
"$PY" -m pip wheel "$TMP_SRC" --no-deps --wheel-dir "$WHEEL_DIR"
WHEEL="$(find "$WHEEL_DIR" -maxdepth 1 -name 'rose_detect-*.whl' -print -quit)"
"$PY" -m pip install --no-deps --upgrade --target "$STAGE" "$WHEEL"

# 3) 验收脚本、artifacts、离线权重缓存
cp "$REPO/scripts/acceptance_check.py" "$STAGE/scripts/acceptance_check.py"
cp -a "$REPO/artifacts" "$STAGE/artifacts"
CACHE="/mnt/c/Users/13998/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth"
if [ -f "$CACHE" ]; then
  cp "$CACHE" "$STAGE/torch_cache/hub/checkpoints/convnext_tiny-983f1562.pth"
else
  echo "WARN: missing $CACHE; train-encoder will need TORCH_HOME cache" >&2
fi

# 4) bootstrap.py
cat > "$STAGE/bootstrap.py" <<'PY'
from __future__ import annotations
import json, os, sys
from pathlib import Path
DIST_ROOT = Path(__file__).resolve().parent
manifest = DIST_ROOT / "dist_manifest.json"
if manifest.is_file():
    data = json.loads(manifest.read_text(encoding="utf-8"))
    source = data.get("source_repo")
    if source:
        src = Path(source).resolve()
        def outside_repo(item):
            try:
                p = Path(item or ".").resolve()
            except OSError:
                return True
            return p != src and src not in p.parents
        sys.path[:] = [p for p in sys.path if outside_repo(p)]
if str(DIST_ROOT) not in sys.path:
    sys.path.insert(0, str(DIST_ROOT))
os.environ["ROSE_ENGINE"] = str(DIST_ROOT / "engine" / ("rose_engine.exe" if os.name == "nt" else "rose_engine"))
os.environ.setdefault("TORCH_HOME", str(DIST_ROOT / "torch_cache"))
import rose_detect
pkg = Path(rose_detect.__file__).resolve()
if DIST_ROOT not in pkg.parents:
    raise SystemExit(f"[dist-isolation] rose_detect imported outside dist: {pkg}")
bad = []
for name, mod in list(sys.modules.items()):
    if name == "rose_detect" or name.startswith("rose_detect."):
        f = getattr(mod, "__file__", None)
        if f and DIST_ROOT not in Path(f).resolve().parents:
            bad.append(f"{name}:{f}")
if bad:
    raise SystemExit("[dist-isolation] foreign modules: " + "; ".join(bad))
engine = Path(os.environ["ROSE_ENGINE"]).resolve()
if not engine.is_file() or DIST_ROOT not in engine.parents:
    raise SystemExit(f"[dist-isolation] invalid engine: {engine}")
from rose_detect.cli import main
raise SystemExit(main())
PY

# 5) 启动器
cat > "$STAGE/rose-detect.sh" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
DIST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export ROSE_ENGINE="$DIST_DIR/engine/rose_engine"
export TORCH_HOME="$DIST_DIR/torch_cache"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONNOUSERSITE=1
unset PYTHONPATH || true
if [ -n "${ROSE_PYTHON:-}" ]; then
  PY="$ROSE_PYTHON"
elif [ -x "$DIST_DIR/.venv/bin/python" ]; then
  PY="$DIST_DIR/.venv/bin/python"
else
  PY="/home/chy/pwnenv/bin/python3"
fi
exec "$PY" -I "$DIST_DIR/bootstrap.py" "$@"
SH
chmod +x "$STAGE/rose-detect.sh"

# 6) dist_manifest.json
"$PY" - "$STAGE" "$REPO" "$DIST" "$WHEEL" "$PY" <<'PY'
import hashlib, json, os, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

stage = Path(sys.argv[1]).resolve()
repo = Path(sys.argv[2]).resolve()
wheel = Path(sys.argv[4]).resolve()
py = sys.argv[5]
engine = stage / "engine" / "rose_engine"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
files = []
for p in sorted(stage.rglob("*")):
    if not p.is_file() or p.name == "dist_manifest.json" or "__pycache__" in p.parts:
        continue
    files.append({"path": p.relative_to(stage).as_posix(), "bytes": p.stat().st_size, "sha256": sha(p)})
version_obj = json.loads(subprocess.check_output([str(engine), "version"], text=True))
art_root = repo / "artifacts"
art_files = [p for p in art_root.rglob("*") if p.is_file()]
manifest = {
    "schema": "rose-detect-dist-manifest/v1",
    "name": "rose-detect",
    "version": "1.0.0",
    "built_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "platform": "linux-x86_64",
    "python_executable": py,
    "python_version": subprocess.check_output([py, "--version"], text=True).strip(),
    "source_repo": str(repo),
    "dataset_root_hint": "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集",
    "engine": {
        "path": "engine/rose_engine",
        "sha256": sha(engine),
        "version": version_obj["version"],
        "protocol": version_obj["protocol"],
    },
    "package_wheel": {"file": wheel.name, "sha256": sha(wheel)},
    "artifacts_snapshot": {
        "source": str(art_root),
        "files": len(art_files),
        "bytes": sum(p.stat().st_size for p in art_files),
    },
    "self_check": [
        "rose-detect.sh --version",
        "engine/rose_engine version",
        "engine/rose_engine test-ds",
        "engine/rose_engine test-ae --e-dist 2.0 --trace",
        "engine/rose_engine test-ae --e-dist 1.5",
        "rose-detect.sh predict-one --image artifacts/work_data/demo_samples/Black_Spot/R00005.jpg --encoder-ckpt artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt --train-bank artifacts/features/deep_trained/features_deep_trained256.bin --scaler artifacts/validate/scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --device cpu --out-json work/selfcheck/pred_one.json",
        "rose-detect.sh predict-batch --feature-bank artifacts/features/deep_trained/features_deep_trained256.bin --manifest artifacts/work_data/split_manifest.csv --k 1 --beta 0.0 --retrieval-mode balltree --device cpu --out-dir work/selfcheck/predict_batch",
        'python -I scripts/acceptance_check.py --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集/ros" --artifacts artifacts --out-dir work/selfcheck/acceptance_existing',
    ],
    "files": files,
}
out = stage / "dist_manifest.json"
out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY

# 7) 切换并保留备份
STAMP="$(date -u +%Y%m%d-%H%M%S)"
if [ -d "$DIST" ]; then mv "$DIST" "$DIST.bak-$STAMP"; fi
mv "$STAGE" "$DIST"
echo "OK dist=$DIST backup=${DIST}.bak-$STAMP"
```

运行命令：

```bash
bash /mnt/c/Users/13998/OneDrive/Desktop/123/scripts/build_dist.sh
```

> 注意：WSL 脚本默认用 `/home/chy/pwnenv/bin/python3` 只负责构建纯 Python wheel；它**不负责安装 torchvision**。运行 dist 前仍需按 §5.10 准备 WSL CPU 依赖与预训练权重缓存。

### 5.8 如何在 dist 中运行训练 + 测试

#### A. Windows（GPU，使用父目录 `--dataset-root`）

下面的模板把全部新产物写到 `dist\work\fresh_gpu`；`prepare-data` 传入父目录时，`resolve_original_root()` 会定位 `ros\Original_Rose_leaf_Disease_Dataset`，manifest 的 `rel_image_key` 会以 `ros/Original_Rose_leaf_Disease_Dataset/...` 开头。**后续每条命令都必须继续传同一个父目录**。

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
  --track deep-trained --out-dir "$OUT\features" `
  --encoder-ckpt "$OUT\train_encoder\models\metric_encoder_convnext_tiny.pt" `
  --device cuda --batch-size 64

& "$DIST\rose-detect.cmd" validate `
  --feature-bank "$OUT\features\deep_trained\features_deep_trained256.bin" `
  --k-grid 1 3 5 7 9 11 15 --beta-grid 0.0 0.5 --out-dir "$OUT\validate"

$best = Get-Content "$OUT\validate\validate_summary.json" -Raw | ConvertFrom-Json
$k = [int]$best.best.k
$beta = [double]$best.best.beta

& "$DIST\rose-detect.cmd" predict-batch `
  --feature-bank "$OUT\features\deep_trained\features_deep_trained256.bin" `
  --manifest "$OUT\work_data\split_manifest.csv" `
  --k $k --beta $beta --retrieval-mode balltree `
  --out-dir "$OUT\predict_batch" --verify-online-subset 20 `
  --dataset-root "$DATA" `
  --encoder-ckpt "$OUT\train_encoder\models\metric_encoder_convnext_tiny.pt"
```

#### B. WSL（CPU 现实选项一：`--train-mode neck-only --device cpu`，推荐）

```bash
DIST="$HOME/rose-detect-dist-linux"
DATA="/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集"
OUT="$DIST/work/fresh_cpu_neck"
mkdir -p "$OUT"

"$DIST/rose-detect.sh" prepare-data \
  --dataset-root "$DATA" --out-dir "$OUT/work_data" \
  --seed 42 --ratios 0.7 0.1 0.2 --aug-factor 5

"$DIST/rose-detect.sh" train-encoder \
  --dataset-root "$DATA" --manifest "$OUT/work_data/split_manifest.csv" \
  --out-dir "$OUT/train_encoder" --seed 42 --device cpu --train-mode neck-only \
  --epochs-warmup 5 --epochs-finetune 25 --batch-size 32 --no-progress

"$DIST/rose-detect.sh" extract-features \
  --dataset-root "$DATA" --manifest "$OUT/work_data/split_manifest.csv" \
  --track deep-trained --out-dir "$OUT/features" \
  --encoder-ckpt "$OUT/train_encoder/models/metric_encoder_convnext_tiny.pt" \
  --device cpu --batch-size 64

"$DIST/rose-detect.sh" validate \
  --feature-bank "$OUT/features/deep_trained/features_deep_trained256.bin" \
  --k-grid 1 3 5 7 9 11 15 --beta-grid 0.0 0.5 --out-dir "$OUT/validate"

K="$("$DIST/.venv/bin/python" -c "import json; print(int(json.load(open('$OUT/validate/validate_summary.json'))['best']['k']))")"
BETA="$("$DIST/.venv/bin/python" -c "import json; print(float(json.load(open('$OUT/validate/validate_summary.json'))['best']['beta']))")"

"$DIST/rose-detect.sh" predict-batch \
  --feature-bank "$OUT/features/deep_trained/features_deep_trained256.bin" \
  --manifest "$OUT/work_data/split_manifest.csv" \
  --k "$K" --beta "$BETA" --retrieval-mode balltree \
  --out-dir "$OUT/predict_batch" --verify-online-subset 20 \
  --dataset-root "$DATA" \
  --encoder-ckpt "$OUT/train_encoder/models/metric_encoder_convnext_tiny.pt" \
  --device cpu
```

#### C. WSL（CPU 完整性选项二：`--train-mode full --device cpu`，极慢）

只需把 `train-encoder` 命令改为：

```bash
"$DIST/rose-detect.sh" train-encoder \
  --dataset-root "$DATA" --manifest "$OUT/work_data/split_manifest.csv" \
  --out-dir "$DIST/work/fresh_cpu_full/train_encoder" --seed 42 --device cpu --train-mode full \
  --epochs-warmup 5 --epochs-finetune 25 --batch-size 32 --no-progress
```

并建议把后续 `OUT="$DIST/work/fresh_cpu_full"` 与上节保持一致，单独保存结果，不覆盖 `fresh_cpu_neck` 或 packaged `artifacts/`。

### 5.9 WSL CPU 下两种训练模式的语义与如实记录

| 模式 | 实际执行语义（源码为证） | 预计耗时（未实测） | 正确汇报口径 |
| --- | --- | --- | --- |
| `--train-mode full --device cpu` | 每个 epoch 对 8,585 行训练图做 ConvNeXt 前向 + 反向，Stage A 仅训练 neck/ArcFace，Stage B 解冻 `features[4:]` + `top_norm` 并做在线增强、反向传播、梯度裁剪 2.0、VAL 早停（`encoder.py:1408-1518`）。不是全骨干所有层，但已包含每轮 ConvNeXt 反向。 | **极慢**：比 `neck-only` 多出每轮 8,585 张图的骨干前向+反向；预计数小时到十余小时以上，7.6 GiB 内存也有 OOM 风险；不写未实测的精确分钟数。 | 必须写 “WSL CPU / full（Stage A+B）/ device=cpu / 实际 epoch / elapsed_sec”；若未跑完，写“未完成”，不能把部分日志当结果。 |
| `--train-mode neck-only --device cpu` | 先把 8,585 训练图 + 246 验证图各过一遍冻结的 ImageNet ConvNeXt-Tiny 骨干，缓存 768 维特征到 `cache/neck_only_train_feats.pt` / `neck_only_val_feats.pt`，随后只训练投影颈（768→512→256，526,080 参数）与临时 ArcFace 头（`encoder.py:1276-1407`）。训练行仍包含 manifest 中的 TRAIN_AUG（预加载阶段应用确定性增强），只是不再每轮重算骨干。 | **较现实**：一次骨干特征缓存（数千到上万张 224×224 前向）+ 快速颈部 epoch；预计分钟到数十分钟，取决于 CPU 负载；本次未实测完整耗时。 | 必须写 “WSL CPU / neck-only / 冻结 ImageNet 骨干 + 仅训练投影颈”，**不能**称为 “CPU ConvNeXt 全量微调”。保留 `metadata.train_mode="neck-only"`、`device="cpu"`、checkpoint SHA-256、`train_log.json`。 |

共同记录要求：

- `train_encoder` 已把 `train_mode`、`device`、`seed`、`epochs_warmup`、`epochs_finetune`、`best_epoch`、`best_val_acc`、`train_rows`、`val_rows`、`test_rows_excluded_from_training`、`checkpoint_sha256` 写入 `metric_encoder_metadata.json`（`rose_detect/encoder.py:1539-1594`）。
- 两种模式都固定 `test_rows_used_for_training=False`、`test_rows_used_for_early_stopping=False`（`encoder.py:1592-1593`）。
- 每次运行使用独立 `OUT` 目录，保留 stdout/stderr 到 `work/.../logs/`；不得覆盖 `artifacts/` 里的 GPU 基线。
- 若用 `--dataset-root` 父目录，则 manifest 键以 `ros/` 开头；后续验收也必须传父目录，否则会触发“文件不存在”，不能误报为代码缺陷。

### 5.10 WSL 前置依赖与预训练权重（当前缺失）

实测 WSL `pwnenv` 中 `torchvision` 缺失、预训练缓存缺失。要用 WSL 跑训练/预测，任选其一：

**方案 1（推荐，dist 内 `.venv`，不改 pwnenv）**：

```bash
DIST="$HOME/rose-detect-dist-linux"
/home/chy/.pyenv/versions/3.13.7/bin/python3 -m venv "$DIST/.venv"
"$DIST/.venv/bin/python" -m pip install --upgrade pip
# 注意：不要直接 pip install -r 仓库 requirements.txt（它固定了 torch==2.11.0+cu128）
"$DIST/.venv/bin/python" -m pip install \
  --index-url https://download.pytorch.org/whl/cpu "torch==2.15.0+cpu" torchvision
"$DIST/.venv/bin/python" -m pip install \
  "numpy>=1.24" "pillow>=9.0" "matplotlib>=3.7" "scipy>=1.10" "pandas" "scikit-image" pytest

# 离线预训练权重：从 Windows 缓存复制到 dist 的 TORCH_HOME 结构
mkdir -p "$DIST/torch_cache/hub/checkpoints"
cp "/mnt/c/Users/13998/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth" \
   "$DIST/torch_cache/hub/checkpoints/convnext_tiny-983f1562.pth"
```

> 如果 CPU 索引没有精确的 `torch==2.15.0+cpu`，pip 会报无法找到；此时去掉精确 pin，让 pip 解析，并把实际版本写回 `dist_manifest.json`。无论哪种方式，都要保证 `torchvision` 与 `torch` 来自同一 CPU 索引且可以匹配。

**方案 2（复用 pwnenv，改动环境）**：

```bash
/home/chy/pwnenv/bin/python3 -m pip install --index-url https://download.pytorch.org/whl/cpu torchvision
mkdir -p "$HOME/rose-detect-dist-linux/torch_cache/hub/checkpoints"
cp "/mnt/c/Users/13998/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth" \
   "$HOME/rose-detect-dist-linux/torch_cache/hub/checkpoints/convnext_tiny-983f1562.pth"
```

> 为什么 WSL 有 `libcuda.so` 仍不能用 GPU：本次 `torch` 是 `2.15.0+cpu`；NVIDIA WSL 指南说明宿主 Windows 驱动会映射成 WSL 内的 `libcuda.so`，但还需要 CUDA 版 PyTorch 才能调用 CUDA。当前 `resolve_device("cuda")` 会抛 `RuntimeError: device 'cuda' requested but CUDA is not available`，`auto` 会回退 CPU（`encoder.py:550-581`）。

### 5.11 自检清单（两个环境）

#### Windows（dist 根目录外启动，验证不依赖仓库 cwd）

```powershell
$DIST = "C:\Users\13998\Desktop\rose-detect-dist-win"
Set-Location C:\                     # 故意不在仓库目录
& "$DIST\rose-detect.cmd" --version
& "$DIST\engine\rose_engine.exe" version
& "$DIST\engine\rose_engine.exe" test-ds
$ae = & "$DIST\engine\rose_engine.exe" test-ae --e-dist 2.0 --trace | ConvertFrom-Json
Write-Output ("K=3 -> {0}; K=1 -> {1}" -f $ae.variants.'e_dist_2.0'.k3.pred_zh, $ae.variants.'e_dist_2.0'.k1.pred_zh)
$ae15 = & "$DIST\engine\rose_engine.exe" test-ae --e-dist 1.5 | ConvertFrom-Json
Write-Output ("e=1.5 -> {0}; tie_break_level={1}" -f $ae15.variants.'e_dist_1.5'.k3.pred_zh, $ae15.variants.'e_dist_1.5'.k3.tie_break_level)
```

| 检查项 | 命令模板 | 期望 |
| --- | --- | --- |
| Python 版本 | `rose-detect.cmd --version` | `rose-detect 1.0.0` |
| 原生协议 | `engine\rose_engine.exe version` | `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}` |
| C11 测试 | `engine\rose_engine.exe test-ds` | `total=34 passed=34 failed=0` |
| A–E 测试 | `test-ae --e-dist 2.0 --trace` / `test-ae --e-dist 1.5` | K=3→霜霉病、K=1→健康叶；1.5→霜霉病、`tie_break_level=3` |
| 单图预测 | 见下方 `predict-one` 命令 | 退出码 0；stdout JSON `"command":"predict-one","ok":true`；`work\selfcheck\pred_one.json` 生成 |
| 批量预测 | 见下方 `predict-batch` 命令 | `total=490, correct=489, accuracy=0.9979591836734694`；`online_offline_passed=true`（带 `--verify-online-subset 20` 且使用匹配的 dataset root 时） |
| 验收矩阵 | 见下方 `acceptance_check.py` 命令 | `{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}` |

Windows `predict-one`：

```powershell
New-Item -ItemType Directory -Force "$DIST\work\selfcheck" | Out-Null
& "$DIST\rose-detect.cmd" predict-one `
  --image "$DIST\artifacts\work_data\demo_samples\Black_Spot\R00005.jpg" `
  --encoder-ckpt "$DIST\artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt" `
  --train-bank "$DIST\artifacts\features\deep_trained\features_deep_trained256.bin" `
  --scaler "$DIST\artifacts\validate\scaler.bin" `
  --k 1 --beta 0.0 --retrieval-mode balltree --device auto `
  --out-json "$DIST\work\selfcheck\pred_one.json"
```

Windows `predict-batch`（快速版，不读原图；若加 `--verify-online-subset 20`，必须传与 manifest 匹配的 dataset root）：

```powershell
& "$DIST\rose-detect.cmd" predict-batch `
  --feature-bank "$DIST\artifacts\features\deep_trained\features_deep_trained256.bin" `
  --manifest "$DIST\artifacts\work_data\split_manifest.csv" `
  --k 1 --beta 0.0 --retrieval-mode balltree `
  --out-dir "$DIST\work\selfcheck\predict_batch" --device auto
```

Windows 验收矩阵（复制快照的 manifest 是相对 `...\ros` 生成的，所以这里传 `...\ros`）：

```powershell
python -I "$DIST\scripts\acceptance_check.py" `
  --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros" `
  --artifacts "$DIST\artifacts" `
  --out-dir "$DIST\work\selfcheck\acceptance_existing"
```

如果已经按 §5.8A 用父目录生成了完整的 `fresh_gpu/artifacts` 全套产物，则对 `--artifacts "$OUT"` 和 `--dataset-root "...\选题3-数据集"` 运行 `acceptance_check.py`；两者的 manifest 与图片根必须一致。

#### WSL Linux

```bash
DIST="$HOME/rose-detect-dist-linux"
cd "$DIST"
"$DIST/rose-detect.sh" --version
"$DIST/engine/rose_engine" version
"$DIST/engine/rose_engine" test-ds
"$DIST/engine/rose_engine" test-ae --e-dist 2.0 --trace >/tmp/rose_ae2.json
"$DIST/engine/rose_engine" test-ae --e-dist 1.5 >/tmp/rose_ae15.json
```

| 检查项 | WSL 命令模板 | 期望/备注 |
| --- | --- | --- |
| 版本 | `./rose-detect.sh --version` | `rose-detect 1.0.0`（不加载 torch，不依赖 torchvision） |
| 原生协议 | `./engine/rose_engine version` | 同 Windows JSON |
| C11 测试 | `./engine/rose_engine test-ds` | 34/34 |
| A–E 测试 | `./engine/rose_engine test-ae --e-dist 2.0 --trace`、`--e-dist 1.5` | 同 Windows |
| 单图预测 | `./rose-detect.sh predict-one --image "$DIST/artifacts/work_data/demo_samples/Black_Spot/R00005.jpg" --encoder-ckpt "$DIST/artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt" --train-bank "$DIST/artifacts/features/deep_trained/features_deep_trained256.bin" --scaler "$DIST/artifacts/validate/scaler.bin" --k 1 --beta 0.0 --retrieval-mode balltree --device cpu --out-json "$DIST/work/selfcheck/pred_one.json"` | 需先按 §5.10 安装 torchvision；输出 `ok:true` |
| 批量预测 | `./rose-detect.sh predict-batch --feature-bank "$DIST/artifacts/features/deep_trained/features_deep_trained256.bin" --manifest "$DIST/artifacts/work_data/split_manifest.csv" --k 1 --beta 0.0 --retrieval-mode balltree --device cpu --out-dir "$DIST/work/selfcheck/predict_batch"` | 需 torchvision；`total=490, correct=489` |
| 验收矩阵 | `"$DIST/.venv/bin/python" -I "$DIST/scripts/acceptance_check.py" --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集/ros" --artifacts "$DIST/artifacts" --out-dir "$DIST/work/selfcheck/acceptance_existing"` | 需 torchvision + 对应 CPU torch；11/11 PASS；复制快照用 `.../ros`，新建父目录 manifest 则用父目录 |

#### 隔离与清单完整性验证

```powershell
# Windows：即使故意设置 PYTHONPATH 指向仓库，-I 也应忽略，bootstrap 仍从 dist 导入
$DIST = "C:\Users\13998\Desktop\rose-detect-dist-win"
$env:PYTHONPATH = "C:\Users\13998\OneDrive\Desktop\123"
& "$DIST\rose-detect.cmd" --version

# 直接查看实际 import 来源（必须输出 dist 内路径）
python -I -c "import sys; sys.path.insert(0, r'C:\Users\13998\Desktop\rose-detect-dist-win'); import rose_detect; print(rose_detect.__file__)"

# 校验 manifest 中每个文件的 SHA-256 与字节数
python -I -c "import hashlib,json,pathlib; r=pathlib.Path(r'C:\Users\13998\Desktop\rose-detect-dist-win'); m=json.loads((r/'dist_manifest.json').read_text(encoding='utf-8')); bad=[x['path'] for x in m['files'] if not (r/x['path']).is_file() or hashlib.sha256((r/x['path']).read_bytes()).hexdigest()!=x['sha256'] or (r/x['path']).stat().st_size!=x['bytes']]; print({'ok':not bad,'checked':len(m['files']),'bad':bad}); raise SystemExit(bool(bad))"
```

WSL 同样可执行：

```bash
DIST="$HOME/rose-detect-dist-linux"
PYTHONPATH="/mnt/c/Users/13998/OneDrive/Desktop/123" "$DIST/rose-detect.sh" --version
"$DIST/.venv/bin/python" -I -c "import sys; sys.path.insert(0, '$DIST'); import rose_detect; print(rose_detect.__file__)"
```

## 6. 可执行候选（8 个）

| # | 候选与具体文件 | 执行命令 | 预计耗时（未特别说明均为未实测估计） | 风险 | 回滚 |
| ---: | --- | --- | --- | --- | --- |
| 1 | **CMake 临时目录构建校验**（不改仓库，不替代脚本）：`CMakeLists.txt` | `wsl bash -lc 'cmake -S "/mnt/c/Users/13998/OneDrive/Desktop/123" -B /tmp/rose-cmake -DROSE_SANITIZE=OFF && cmake --build /tmp/rose-cmake -j2'` | 5–20 秒（13 个 C 文件） | Windows 无 cmake；CMake 与脚本 flags 可能漂移；生成目录必须不在仓库内 | `rm -rf /tmp/rose-cmake`；不动任何仓库文件 |
| 2 | **Windows 成品隔离构建**：拟新增 `scripts/build_dist.ps1`，生成 `C:\Users\13998\Desktop\rose-detect-dist-win` | `pwsh -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_dist.ps1` | 1–3 分钟（gcc 数秒 + wheel 数秒 + 182 MB artifacts 拷贝/哈希） | gcc 8.1 环境差异；`artifacts` 快照必须与父/子 dataset root 匹配；覆盖前有备份 | 构建脚本自动保留 `.bak-<timestamp>`；手动回滚：移走新目录并把 `.bak-*` 改回原名 |
| 3 | **WSL 成品隔离构建**：拟新增 `scripts/build_dist.sh`，生成 `/home/chy/rose-detect-dist-linux`；随后按 §5.10 建 `.venv`（CPU torchvision + 预训练缓存） | `bash /mnt/c/Users/13998/OneDrive/Desktop/123/scripts/build_dist.sh`；再执行 §5.10 的 venv/缓存命令 | 构建 1–3 分钟；venv 安装 5–15 分钟（下载依赖，未实测） | WSL 当前缺 torchvision、缺 `convnext_tiny-983f1562.pth`；若直接 `pip install -r requirements.txt` 会装 cu128 轮子，不适合 WSL CPU | 删除 `.staging`/新 dist，恢复 `.bak-*`；`.venv` 独立可删；不修改仓库 |
| 4 | **Windows GPU 完整训练 + 测试**：在 dist 内执行 §5.8A，输出到 `work\fresh_gpu` | 见 §5.8A 的 `prepare-data` → `train-encoder --device cuda --train-mode full` → `extract-features` → `validate` → `predict-batch` | 约 20–25 分钟（现有 GPU 全微调约 15.3 分钟；提取约 13 秒；其余为数据治理/验证/预测） | 占用 GPU、数据集只读但输出大；不得覆盖 packaged artifacts；父目录 manifest 的 `ros/` 前缀必须全程一致 | 删除或改名 `work\fresh_gpu` 即可；dist 内 `artifacts/` 未改动 |
| 5 | **WSL CPU `neck-only` 训练 + 测试**：在 dist 内按 §5.8B 输出到 `work/fresh_cpu_neck` | 见 §5.8B（`--device cpu --train-mode neck-only`） | 预计分钟到数十分钟（一次 ConvNeXt 骨干缓存 + 颈部训练；未实测） | 7.6 GiB 内存、无 GPU；必须先安装 torchvision 并拷贝预训练缓存；结果不能冒充 GPU full 模型 | 删除 `work/fresh_cpu_neck`；不触碰 packaged artifacts |
| 6 | **WSL CPU `full` 训练 + 测试**：在 dist 内按 §5.8C 输出到 `work/fresh_cpu_full` | 见 §5.8C（`--device cpu --train-mode full`） | 数小时到十余小时以上（未实测） | 7.6 GiB 内存可能 OOM；耗时不可控；可能被中断而无完整 checkpoint | 停止进程，保留日志和已写目录；删除 `work/fresh_cpu_full` 重来；不影响 dist 只读产物 |
| 7 | **`torch.compile` A/B 探针**：拟新增 `scripts/probe_torch_compile.py`（不修改 `rose_detect`，单独加载 `MetricEncoder` 对比 eager / `torch.compile(mode="default")` / `mode="reduce-overhead"`；输出 `work/optimization_probe/*.json`，同时记录最大绝对差与预测/一致性） | `python -I scripts\probe_torch_compile.py --dist "$DIST" --device auto --batch 1 64 --warmup 3 --iters 10`（Windows）；WSL 用 `.venv/bin/python -I ... --device cpu` | 2–5 分钟/平台（含编译冷启动；未实测） | 冷启动/重编译；Windows Inductor 依赖本地编译器；融合会改变末位浮点；`reduce-overhead` 增内存 | 纯只读探针、不修改源码或默认权重；删除 `work/optimization_probe`；不通过门禁则不采纳 |
| 8 | **Manifest / 导入隔离自检**：`bootstrap.py` + §5.11 的 SHA-256 校验命令 | `rose-detect.cmd --version`；`python -I -c ...`（见 §5.11）；WSL 同理 | 1–5 秒 | 如果运行后 dist 内新增 `__pycache__` 或 `work/` 文件，manifest 的 `files[]` 不包含它们（正常）；不要手动改动 dist 内已列文件 | 只读检查；失败则重新运行构建脚本并保留旧 `.bak` |
| 9（补充，不计入上限） | **现有 `channels_last` 负结果复现**：`scripts/eval_channels_last.py`（仓库已有，不在 dist 修改） | 在仓库 Python 环境运行：`python -u scripts\eval_channels_last.py --artifacts artifacts --out artifacts\optimization\channels_last_probe.json` | 约 10–30 秒 | 会覆盖指定 `--out` 文件；如需保留旧证据请指定新输出路径 | 使用 `--out` 指向新文件即可；不改模型/默认布局 |

> 候选 1–8 中，**建议立即采纳的是 2、3、4、5、8**；候选 6 仅用于论文/评审要求的“完整 CPU 补跑”；候选 1、7 是验证型候选，需同时满足数值门限才可改变主线。

## 7. 一起迁移时的注意清单（P8 自检）

1. **不要把 `requirements.txt` 原样搬到 WSL CPU**：它固定 `torch==2.11.0+cu128`（`requirements.txt:10-13`），而 WSL 当前是 `torch==2.15.0+cpu`，且没有 torchvision；WSL 必须使用 CPU 索引或 dist `.venv`。
2. **不要把现有 `artifacts` 的 manifest 与父目录 dataset root 混用**：现有 manifest 键以 `Original_Rose_leaf_Disease_Dataset/` 开头（相对 `...\ros`）；用父目录 `选题3-数据集` 新生成的 manifest 键以 `ros/Original...` 开头。
3. **不要只设置 `PYTHONPATH` 就以为隔离完成**：`bootstrap.py` 使用 `-I`，会忽略 `PYTHONPATH`；同时显式过滤 manifest 的 `source_repo`，防止 editable `.pth` 把仓库路径重新注入。
4. **不要只把 `rose_engine.exe` 放在 dist 根目录却不设置 `ROSE_ENGINE`**：`resolve_engine()` 不检查 dist 根目录，也不自动检查 `engine/` 子目录；本方案明确放在 `engine/` 并通过启动器和 bootstrap 设置 `ROSE_ENGINE`。
5. **不要使用 WSL 编译的 ELF 在 Windows 运行，也不要用 Windows 的 PE 在 WSL 运行**：两个平台必须分别编译、分别写 manifest。
6. **不要在 dist 中写死用户路径到 `.py` 源码**：`rose_detect/evidence.py:110-121` 的 `audit_source_compliance` 会扫描 `*.py`，硬编码 `C:\Users\`、`/home/...`、`/mnt/...` 会被记为合规问题；本方案的 `bootstrap.py` 不包含这些路径，路径只放在 manifest JSON 和启动器/命令模板中。
7. **不要把 `neck-only` 结果写成 `full`**：`neck-only` 冻结 ConvNeXt-Tiny 骨干，只训练 526,080 参数投影颈；`full` 也只解冻 `features[4:]` + `top_norm`，不是所有骨干层。
