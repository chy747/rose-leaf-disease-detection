# 基于机器视觉的玫瑰花叶病虫害检测系统 · 双平台使用说明书（乙方版）

> 文档版本：v1.0（2026-12-29）  
> 适用交付：源码仓库 + Windows 独立成品系统 + WSL Linux 独立成品系统  
> 技术栈：ISO C11 核心引擎 `rose_engine` + Python 3 编排层 `rose_detect`  
> 数据参考：`C:\Users\13998\OneDrive\Desktop\选题3-数据集`（含 `ros\Original_Rose_leaf_Disease_Dataset`）

---

## 零、零命令上手：可视化操控台（乙方首选）

> **不需要敲任何命令、不需要看 JSON、不需要改配置文件**：启动后浏览器会自动打开中文操控台，所有功能都是按钮。

### 0.1 启动（任选其一）

**Windows 成品系统**（仓库外）：

```powershell
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-console.cmd"
```

也可以直接在资源管理器双击该目录下的 `rose-console.cmd`。

**WSL Linux 成品系统**（仓库外）：

```bash
/home/chy/rose-detect-dist-linux/rose-console.sh
```

**源码仓库**（Windows PowerShell / WSL bash）：

```powershell
cd "C:\Users\13998\OneDrive\Desktop\123"
.\rose-console.cmd
# 等价于：python -m rose_detect console
```

```bash
cd "/mnt/c/Users/13998/OneDrive/Desktop/123"
./rose-console.sh
# 等价于：python3 -m rose_detect console
```

> 提示：WSL 源码仓库的 `rose-console.sh` 使用系统 `python3`（需要已按 `requirements.txt` 安装 torch、torchvision 等）。本机交付的 **WSL 成品系统** `/home/chy/rose-detect-dist-linux/rose-console.sh` 自带完整独立 `.venv`，在 WSL 上做真实训练/单图识别/批量测试请优先使用成品入口。

启动后终端会打印本地访问地址（默认 `http://127.0.0.1:8765/`），浏览器会自动打开；如果没自动打开，复制终端里的网址粘贴到浏览器即可。服务只监听本机 `127.0.0.1`，不联网、不依赖任何外部 CDN 或字体。按 `Ctrl+C` 停止服务。

可用参数（一般不用加）：

| 参数 | 说明 |
| --- | --- |
| `--port 8765` | 换端口（端口被占用时改成其它数字，例如 `--port 8766`） |
| `--host 127.0.0.1` | 监听地址，默认仅本机 |
| `--dataset-root "路径"` | 启动时直接指定数据集目录（默认识别桌面上的 `选题3-数据集`，也可在页面中导入） |
| `--artifacts "目录"` | 指定结果目录；成品系统默认 `<成品目录>/run/artifacts`，源码仓库默认 `artifacts/` |
| `--no-browser` | 不自动打开浏览器（自动化测试/服务器环境用） |

### 0.2 页面上的 8 个功能区（全部是按钮）

| 页面标签 | 你可以做什么 | 对应原本的命令行 |
| --- | --- | --- |
| 🏠 **系统概览** | 看数据集、模型、准确率、C11 引擎是否就绪；一键自检；一键完整训练；一键生成报告；打开技术文档仪表盘 | `--version`、`engine version/test-ds` 等 |
| 📁 **1. 导入数据集** | 填本机文件夹路径导入，或上传 ZIP 压缩包导入；显示原始图片总数、五类数量；支持只运行数据预处理 | `prepare-data` |
| 🚀 **2. 训练与评测** | 选择 GPU/自动/CPU、完整微调或仅训练投影颈；点“一键完整训练并评测（并生成报告）”；也可以分步点每个按钮 | `prepare-data` → `train-encoder` → `extract-features` → `validate` → `exp1-features` → `exp2-structures` → `predict-one` → `predict-batch` → `export-evidence` |
| 📊 **3. 结果对比** | 看四种特征方案准确率（含条形图）、Linear vs BallTree 耗时/距离计算次数/剪枝率/等价门禁、模型信息、AVX2 可选核说明 | `exp1-features`、`exp2-structures` |
| 🔍 **4. 单图识别** | 选择一张玫瑰叶片图片 →“开始识别”；或下拉选择测试集样本 → 识别；显示预测病名、五类得分、Top-3 近邻、球树操作计数、等价核验 | `predict-one` |
| 🧪 **5. 批量测试** | 一键对 TEST 490 张做批量评测；显示准确率、每类召回率、5×5 混淆矩阵、误判图片、在线/离线一致性 | `predict-batch` |
| 📝 **6. 检测报告** | 一键生成《玫瑰花叶病虫害检测报告》并打开；列出历史报告；可打印为 PDF | 操控台自动汇总全部结果生成 |
| 🛠 **7. 系统自检与日志** | 运行自检（包版本 + 引擎版本 + `test-ds` 34 项）；查看最近一次任务完整日志 | 等价于手动运行自检命令 |

页面底部固定显示**当前任务进度条**：每一步的完成状态、实时日志和“取消任务”按钮。训练约 20–25 分钟，期间可以留在页面看日志。

### 0.3 第一次使用建议顺序

1. 打开 `rose-console.cmd` / `rose-console.sh`。
2. 若页面顶部“数据集”显示未导入：进入 **1. 导入数据集** → 输入 `C:\Users\13998\OneDrive\Desktop\选题3-数据集`（WSL 用 `/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集`）→ 点击 **“📁 导入此目录”**。应显示原始图片总数 **2458**，五类分别为黑斑病 335、霜霉病 316、干叶 712、健康叶 668、虫孔 427（`Test/Black Sport` 会自动归并到黑斑病）。
3. 成品系统已经带有训练好的模型，可直接：
   - **4. 单图识别**：选择图片 → 点击“🔍 开始识别”；
   - **5. 批量测试**：点击“🧪 开始批量测试（约 15–30 秒）”；
   - **6. 检测报告**：点击“📝 生成玫瑰花叶病虫害检测报告”→ 点击“📄 打开检测报告”。
4. 如果要换新数据集重新训练：**1. 导入数据集** → **2. 训练与评测** → 点击 **“🚀 一键完整训练并评测（并生成报告）”**。系统会按验证集（VAL）自动选参，再在独立测试集（TEST）上评测，最后自动生成报告。

### 0.4 生成的检测报告在哪里？

- 报告目录：`<artifacts>/console_reports/`
  - 仓库：`artifacts\console_reports\`
  - Windows 成品：`C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts\console_reports\`
  - WSL 成品：`/home/chy/rose-detect-dist-linux/run/artifacts/console_reports/`
- 每次生成：`rose_leaf_detection_report_YYYYMMDD_HHMMSS.html`，同时更新 `rose_leaf_detection_report_latest.html` 和 `latest_report.json`。
- 报告为单文件离线 HTML（图片以 base64 内嵌、无外链），可直接双击打开；用浏览器“打印 → 另存为 PDF”即可得到 PDF。
- 报告内容：封面信息、数据集与治理账目、模型与训练结果、**四种特征方案对比**、**Linear vs BallTree 检索对比**、**5×5 混淆矩阵**、唯一误判样本、**单图识别结果**、结论与建议、主要证据文件。
- 原技术仪表盘 `artifacts\report\dashboard.html` 继续保留为**技术文档**（点击页面里的“📚 打开技术文档仪表盘”即可查看），不会替换或删除。

### 0.5 操控台真实运行验证（本轮实测）

Windows 成品（仓库外）：

```text
GET /api/status 200 is_dist True engine True C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe
artifacts C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts dataset True 2458 model True dashboard True
GET / 200 44385 title True
POST /api/report/generate 200 rose_leaf_detection_report_20261229_165806.html 6322632 88a1564866ab487e
GET report 200 6322632 title count 2
POST /api/predict_sample 200 0 黑斑病 PASS (0 diffs) top1 22 0.010224860657728131 img Black_Sport (14).jpg fig /api/artifact_file?path=console_outputs/predict_one/fig3_single_prediction.png
selfcheck job success 0 [('检查 Python 包版本', 'success', 0), ('检查 C11 引擎版本', 'success', 0), ('运行 C11 引擎原生测试（test-ds）', 'success', 0)]
SELFCHECK_LOG_HAS_34 True
```

WSL Linux 成品（仓库外）：

```text
GET /api/status 200 is_dist True engine True /home/chy/rose-detect-dist-linux/engine/rose_engine
artifacts /home/chy/rose-detect-dist-linux/run/artifacts dataset True 2458 model True dashboard True
GET / 200 44385 title True
POST /api/report/generate 200 rose_leaf_detection_report_20261229_165844.html 6116621 00a0bcf228dabd03
GET report 200 6116621 title count 2
POST /api/predict_sample 200 0 黑斑病 PASS (0 diffs) top1 289 0.012523144805518454 img Black_Sport (14).jpg fig /api/artifact_file?path=console_outputs/predict_one/fig3_single_prediction.png
selfcheck job success 0 [('检查 Python 包版本', 'success', 0), ('检查 C11 引擎版本', 'success', 0), ('运行 C11 引擎原生测试（test-ds）', 'success', 0)]
SELFCHECK_LOG_HAS_34 True
```

> 说明：Windows 成品与 WSL 成品是分别独立训练的模型，所以同一张测试图的 Top-1 最近邻 ID 不同（Windows 22，WSL 289），但预测均为 `0 黑斑病` 且线性扫描与球树等价核验均为 `PASS (0 diffs)`；两套的 TEST 准确率均为 489/490 = 99.7959%。

### 0.5.1 真实浏览器点击实测与一键完整训练（2026-12-29 补充）

- **真实浏览器**：Microsoft Edge 160.0.4443.35（headless + CDP）真实打开 `http://127.0.0.1:8790/` 并点击操作，页面标题“玫瑰花叶病虫害检测 · 可视化操控台”，51 个按钮、8 个页签。
- **导入数据集按钮**：点击“导入此目录”后页面显示“数据集已导入：C:\Users\13998\OneDrive\Desktop\选题3-数据集 … 原始图片总数：2458 张（Train/Test 内：2458 张）”，五类为健康叶 668、干叶 712、虫孔 427、霜霉病 316、黑斑病 335。
- **结果对比**：点击“3. 结果对比”页签，页面渲染四种特征方案（91.84% / 98.16% / 99.80% / 99.80%）、Linear 425.139 ms vs BallTree 47.277 ms、8.99×、平均距离 8585 → 703.36、剪枝率 23.23%、等价门禁 `PASS (0 差异, max_distance_diff=0)`。
- **单图识别（样本）**：点击“识别下拉框选中的测试集样本”→ `0 · 黑斑病`、`K=1，β=0，叶容量=16`、`PASS (0 diffs)`、Top-1 样本 22、距离 0.010225。
- **单图识别（上传文件）**：在文件选择框选中 `R00006.jpg` 后点击“开始识别”→ `0 · 黑斑病`、`叶容量=16`、`PASS (0 diffs)`、Top-1 样本 29、距离 0.031474。
- **批量测试**：点击“开始批量测试”→ 任务 `success` exit 0，页面显示 490 张 / 489 正确 / 99.80%、每类召回率、5×5 混淆矩阵、误判 R02422、在线/离线一致性 20 张最大特征误差 3.725290298461914e-8。
- **系统自检**：点击“运行系统自检”→ 3 步全部 `success`、exit 0，日志含 `"passed":34`、`"failed":0`。
- **生成报告与打印 PDF**：点击“生成玫瑰花叶病虫害检测报告”后打开报告页；用 Edge `Page.printToPDF` 真实打印得到 `artifacts/console_reports/rose_leaf_detection_report_printed.pdf`（5,777,133 bytes，文件头 `%PDF-1.4`）。
- **一键完整训练（空 artifacts）**：在全新空 artifacts 上点击概览页“🚀 一键完整训练并评测（约 24 分钟）”，任务 `state=success`、`exit_code=0`，10/10 步全部 exit 0，总耗时 **1371.708 秒（约 22.86 分钟）**；其中训练 best epoch 8、VAL 0.995935、TEST 489/490、等价门禁 0 差异。完整任务快照：`artifacts/logs/full_pipeline_gui_verify.json`。
- **真实截图**：`docs/screenshots/console_overview.png`、`console_dataset_imported.png`、`console_results.png`、`console_predict.png`、`console_batch.png`、`console_report_page.png`；完整 GUI 测试日志：`artifacts/logs/gui_browser_test.log`。
- **修复的集成问题**：当已有 manifest 的 `rel_image_key` 相对内层 `ros` 目录记录、而操控台导入的是父目录时，`predict-batch --verify-online-subset` 会找不到图片；现已用 `RoseConsole.manifest_dataset_root()` 自动探测正确基准目录，重新点击后批量测试通过。
- **GitHub 仓库（main 分支已上传）**：<https://github.com/chy747/rose-leaf-disease-detection>。

### 0.6 常见问题

| 现象 | 原因 / 处理 |
| --- | --- |
| 浏览器没有自动弹出 | 复制终端里 `[rose-console] 可视化操控台已启动：` 后面的网址（默认 `http://127.0.0.1:8765/`）到浏览器打开 |
| 端口被占用 | 加 `--port 8766`（或其它空闲端口）重新启动 |
| 页面显示“数据集：未导入” | 进入“1. 导入数据集”填写数据集目录，或直接上传 ZIP |
| 训练中途想停止 | 点击页面底部“取消任务”，或终端按 `Ctrl+C` |
| 关闭终端后页面打不开 | 操控台是本地服务，终端窗口需要保持运行；重新启动即可 |
| 在 WSL 里启动但想在 Windows 浏览器看 | 直接访问 `http://127.0.0.1:8765/`（WSL2 默认转发 localhost）；若不通，复制终端显示的地址并在 Windows 浏览器访问 |
| 想恢复初始状态 | 删除对应 artifacts 目录下的 `console_reports/`、`console_uploads/`、`console_outputs/`、`console_state.json` 即可；不会影响已有模型和测试结果 |
| 启动被“运行环境预检”阻止（退出码 3） | 缺少必需项（Python 版本、numpy/pillow/torch/torchvision 或 C11 引擎）。终端与页面“7.1 运行环境预检”会逐项列出缺失项并给出安装命令，直接复制执行后重试 |
| 提示缺少 `cmake` | `cmake` 只在从源码编译 C11 引擎时需要（`preflight --profile build`）。成品系统自带已编译引擎，`runtime` 档只把它列为建议项；需要安装时执行 `winget install -e --id Kitware.CMake`（Windows）或 `sudo apt-get install -y cmake`（WSL） |
| 确认环境无误但仍想跳过预检 | 加 `--skip-preflight`（如 `python -m rose_detect console --skip-preflight`）或设置环境变量 `ROSE_SKIP_PREFLIGHT=1`；不建议在缺少必需依赖时使用 |
| 仓库目录内引擎运行异常（例如 `test-ds` exit 2） | 检查目录是否被设置了低完整性标签：`icacls "C:\Users\13998\OneDrive\Desktop\123"` 若出现 `Mandatory Label\Low Mandatory Level`，执行 `icacls "C:\Users\13998\OneDrive\Desktop\123" /setintegritylevel "(OI)(CI)Medium" /T /C /Q` 修复后重试 |

---

## 0. 交付物一览

| 交付物 | 位置 | 用途 |
| --- | --- | --- |
| 源码仓库 | `C:\Users\13998\OneDrive\Desktop\123`（WSL：`/mnt/c/Users/13998/OneDrive/Desktop/123`） | 全部 C11/Python 源码、测试、脚本、文档、仓库级 `artifacts/` 证据 |
| **Windows 成品系统** | `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win` | 独立编译的引擎 + 独立 Python 运行时与包副本，可直接训练/测试/预测 |
| **WSL Linux 成品系统** | `/home/chy/rose-detect-dist-linux`（Windows 资源管理器可访问 `\\wsl.localhost\Ubuntu\home\chy\rose-detect-dist-linux`） | 同一套源码在 WSL Ubuntu 下独立编译与运行的成品系统 |
| 原始规格书 | `docs\SPEC.md` | 754 行甲方工程设计规格书（未修改） |
| 可视化操控台（给乙方直接点击使用） | 仓库/成品：`rose-console.cmd`、`rose-console.sh` 或 `rose-detect console` | 本地网页，默认 `http://127.0.0.1:8765/`；导入数据集、训练、对比、单图/批量识别、生成《玫瑰花叶病虫害检测报告》全部用按钮完成（见本手册“零、零命令上手”） |
| 离线可视化技术仪表盘 | `artifacts\report\dashboard.html` | 保留为技术文档：单文件、零外链的交付报告（10 章节、33 张图内嵌） |
| 优化与增强报告 | `docs\OPTIMIZATION_REPORT.md` | 联网调研、优化前后实测、叶容量扫描、负结果、AVX2 opt-in 说明 |
| 双平台成品报告 | `docs\DIST_DELIVERY.md` | 两套 dist 的构建命令、完整训练/测试数字、隔离机制 |
| 独立终审报告 | `docs\CRITIC_REPORT_FINAL.md` | 最终 Critic 审查（APPROVE） |
| 多方向调研与裁决 | `docs\research\01…05_*.md` | 四方向联网检索报告 + 对比判断（U01–U47） |
| 仓库级结构化状态 | `artifacts\dist\dist_status.json` | 两套成品系统的路径、哈希、训练/测试/验收状态汇总 |

**隔离原则**：两套成品系统运行时只加载各自目录内的 `app\rose_detect` 与 `engine\rose_engine[.exe]`，不会从源码仓库导入代码。源码仓库与成品系统可以分别独立验收、独立运行。

---

## 1. 环境要求

| 项目 | Windows 成品 | WSL Linux 成品 |
| --- | --- | --- |
| 操作系统 | Windows 10/11 x64 | WSL2 Ubuntu（实测 Linux 6.18.64.1-microsoft-standard-WSL2+） |
| 运行时 Python | 成品内 `.venv\Scripts\python.exe`，Python **3.12.14** | 成品内 `.venv/bin/python`，Python **3.13.7** |
| 深度学习库 | torch 2.11.0+cu128、torchvision 0.26.0+cu128 | torch 2.16.0+cu132、torchvision 0.29.2+cu132 |
| GPU | NVIDIA GeForce RTX 5070 Ti Laptop GPU（CUDA 可用；无 GPU 时 `--device cpu` 亦可运行，但训练很慢） | 同一 GPU 经 WSL 直通：`torch.cuda.is_available() == True` |
| C 编译器（仅重建时需要） | MinGW-w64 gcc 8.1.0 | GCC 15.2.0 |
| CMake（仅从源码编译时需要） | 建议安装：`winget install -e --id Kitware.CMake`（或 `python -m pip install cmake`） | 系统自带 cmake 4.2.3 |
| 运行前环境预检 | 启动操控台/业务命令时自动检查；缺失必需项会阻止启动并打印安装命令 | 同左（`rose_detect/preflight.py`） |
| 数据集 | `C:\Users\13998\OneDrive\Desktop\选题3-数据集`（目录下为 `ros\Original_Rose_leaf_Disease_Dataset`） | `/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集`（同一份数据） |
| 离线可用 | 是：预训练权重已复制到成品的 `cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth` | 是：同上 |

> 说明：成品目录中的 `.venv` 已配置好，**不要用系统 `python` / `python3` 去导入成品包**；请始终通过 `rose-console.cmd` / `rose-console.sh`（可视化操控台）或 `rose-detect.cmd` / `rose-detect.sh`（命令行）启动。

---

## 2. 三分钟上手（首次验收）

### 2.1 Windows（PowerShell）

```powershell
# 1) 查看版本
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-detect.cmd" --version

# 2) 查看全部子命令
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-detect.cmd" --help

# 3) 直接运行 C11 引擎自检
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe" version
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe" test-ds
```

实测输出：

```text
rose-detect 1.0.0
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}
{'total': 34, 'passed': 34, 'failed': 0}
```

> 如果使用 `cmd.exe`，去掉行首的 `&` 即可：
> `"C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-detect.cmd" --version`

### 2.2 WSL Linux（bash）

```bash
# 1) 查看版本
/home/chy/rose-detect-dist-linux/rose-detect.sh --version

# 2) 查看全部子命令
/home/chy/rose-detect-dist-linux/rose-detect.sh --help

# 3) 直接运行 C11 引擎自检
/home/chy/rose-detect-dist-linux/engine/rose_engine version
/home/chy/rose-detect-dist-linux/engine/rose_engine test-ds
```

实测输出：

```text
rose-detect 1.0.0
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}
{'total': 34, 'passed': 34, 'failed': 0}
```

---

## 3. 成品目录说明

### 3.1 Windows 成品：`C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win`

| 路径 | 说明 |
| --- | --- |
| `rose-console.cmd` | **给乙方推荐的图形界面入口**。等价于 `rose-detect.cmd console %*`，启动离线可视化操控台（默认 `http://127.0.0.1:8765/`） |
| `rose-detect.cmd` | 命令行入口。等价于 `.venv\Scripts\python.exe -I bootstrap.py %*` |
| `bootstrap.py` | 隔离引导：把 `app` 放到 `sys.path[0]`，删除 manifest 中的源仓库路径，强制 `ROSE_ENGINE` 指向本目录引擎，断言所有 `rose_detect*` 模块来自本成品 |
| `app\rose_detect\` | Python 编排层完整副本（17 个 `.py`，含 `console.py`、`console_ui.py`） |
| `engine\rose_engine.exe` | 独立编译的 C11 引擎，251,258 bytes，SHA-256 `4460ed49f1a1e6a3237e24affae531d37c9ecdd7d8ecb0b4221fc10a1269c07d` |
| `dist_manifest.json` | 构建清单：版本 1.0.0、构建时间、源仓库、引擎/包文件 SHA-256、自检结果 |
| `cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth` | 离线 ConvNeXt-Tiny 预训练权重 |
| `.venv\` | 独立虚拟环境（Python 3.12.14，继承本机已安装的 torch 2.11.0+cu128 等） |
| `run\pipeline_summary.json` | 最近一次全流程训练/测试的机器可读摘要（9 步 exit code、耗时、结果） |
| `run\artifacts\` | 全部训练与测试产物：`work_data/`、`train_encoder/`、`features/`、`validate/`、`exp1/`、`exp2/`、`predict_one/`、`predict_batch/`、`evidence/`、`acceptance/` |
| `run\logs\` | 每一步的 stdout/stderr 原始日志（`01_prepare_data.out` … `09_export_evidence.out`） |
| `run\artifacts\acceptance\acceptance_report.json` | 该成品系统的 11 项自动验收报告（11/11 PASS） |

### 3.2 WSL Linux 成品：`/home/chy/rose-detect-dist-linux`

目录结构与 Windows 相同，区别：

| 路径 | 说明 |
| --- | --- |
| `rose-console.sh` | **给乙方推荐的图形界面入口**。等价于 `rose-detect.sh console "$@"`，启动离线可视化操控台（默认 `http://127.0.0.1:8765/`） |
| `rose-detect.sh` | 命令行入口。等价于 `.venv/bin/python -I bootstrap.py "$@"` |
| `engine/rose_engine` | 独立编译的 Linux ELF C11 引擎，169,024 bytes，SHA-256 `64526be3263d4ed66c40f3593ebebd8856bc42c6380f59d539dfe2ebc46a7bb1` |
| `.venv/` | 独立虚拟环境（Python 3.13.7 + torch 2.16.0+cu132 + torchvision 0.29.2+cu132 等，约 6.0 GB） |
| `run\pipeline_summary.json` | 最近一次全流程训练/测试摘要 |
| `run/artifacts/acceptance/acceptance_report.json` | 11/11 PASS |
| `app/rose_detect/`、`bootstrap.py`、`dist_manifest.json`、`cache/` | 同 Windows |

> 从 Windows 访问 WSL 成品目录：资源管理器地址栏输入  
> `\\wsl.localhost\Ubuntu\home\chy\rose-detect-dist-linux`

---

## 4. 离线可视化技术仪表盘（保留为技术文档）

> 给乙方日常使用请走前面的“零、零命令上手：可视化操控台”。本节是原有的静态技术仪表盘，保留作为技术文档。

直接双击打开：

```text
C:\Users\13998\OneDrive\Desktop\123\artifacts\report\dashboard.html
```

报告特性：

- 单文件、纯内联 CSS/JS，33 张图片全部以 base64 内嵌（8 张 300 DPI 图 + 25 张演示缩略图），**零外链**（无 `http://` / `https://` 字面量、无 `<script src=`、无 `<link rel="stylesheet"`），断网可看；
- 10 个章节：总览与核心指标、数据治理、编码器与特征、VAL 选参、实验一、实验二基准、单图预测与批量评测、C11 引擎与证据、验收与优化、文件索引；
- “验收与优化”章节已包含：11 项验收、叶容量扫描 6 档、TTA/跨轨融合探针、`channels_last` 探针、优化前后 bench 对照、优化轮 Critic 报告、9.4 成品系统与隔离构建状态；
- 当前最终构建（2027-01-01 04:30 左右，已包含 v1.1.0 评审修复、v1.2.0 对比改进、v1.3.0 代码级改进、双端 Release 打包、免编译演示包与运行环境预检）：**11,528,599 bytes**，SHA-256 `bc7380a91558b53b4a127254513b71b1fa8152323973c1f83cf206a62f4f7aaa`，与 `artifacts\logs\build_report.log` 一致。
- 如需重新生成报告：

```powershell
cd "C:\Users\13998\OneDrive\Desktop\123"
python scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html
```

---

## 5. 单图预测（推荐用成品自带的已训练模型）

成品内已经完成了训练与全部产物落盘（`run\artifacts\`）。下面的命令任选一张图片即可直接得到预测结果。

### 5.1 Windows（PowerShell）

```powershell
$dist = "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win"
$img  = "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg"

& "$dist\rose-detect.cmd" predict-one `
  --image $img `
  --encoder-ckpt "$dist\run\artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt" `
  --train-bank "$dist\run\artifacts\features\deep_trained\features_deep_trained256.bin" `
  --scaler "$dist\run\artifacts\validate\scaler.bin" `
  --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16 `
  --compare-modes `
  --trace-out "$dist\run\artifacts\predict_one\manual_trace.json" `
  --figure-out "$dist\run\artifacts\predict_one\manual_prediction.png" `
  --out-json "$dist\run\artifacts\predict_one\manual_pred_one.json"
```

实测核心结果（2026-12-29 复核）：

```text
pred 0 黑斑病 leaf_size 16 top1 22 0.010224860657728131 compare PASS (0 diffs)
```

### 5.2 WSL Linux（bash）

```bash
DIST=/home/chy/rose-detect-dist-linux
IMG="/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集/ros/Original_Rose_leaf_Disease_Dataset/Test/Black Sport/Black_Sport (14).jpg"

"$DIST/rose-detect.sh" predict-one \
  --image "$IMG" \
  --encoder-ckpt "$DIST/run/artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt" \
  --train-bank "$DIST/run/artifacts/features/deep_trained/features_deep_trained256.bin" \
  --scaler "$DIST/run/artifacts/validate/scaler.bin" \
  --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16 \
  --compare-modes \
  --trace-out "$DIST/run/artifacts/predict_one/manual_trace.json" \
  --figure-out "$DIST/run/artifacts/predict_one/manual_prediction.png" \
  --out-json "$DIST/run/artifacts/predict_one/manual_pred_one.json"
```

实测核心结果（2026-12-29 复核）：

```text
pred 0 黑斑病 leaf_size 16 top1 289 0.012523144805518454 compare PASS (0 diffs)
```

> 说明：Windows 与 WSL 两套成品分别在各自环境完成训练，因 torch 版本不同（2.11.0+cu128 vs 2.16.0+cu132），权重数值略有差异，因此单图 Top-1 近邻编号可能不同（Windows 为 22，WSL 为 289），但两者预测均为 `0 黑斑病`，`--compare-modes` 的 Linear 与 BallTree 结果完全一致（`PASS (0 diffs)`），且 TEST 490 张准确率均为 **489/490 = 99.7959%**。

常用可选参数：

| 参数 | 说明 |
| --- | --- |
| `--k 1`、`--beta 0.0` | VAL 选出的最优参数 `K*=1, β*=0.0` |
| `--retrieval-mode balltree` | 检索方式：`balltree`（默认推荐）/ `linear` / `fullsort` |
| `--leaf-size 16` | 球树叶容量，SPEC 默认 16；若追求更低延迟可显式传 `64`（实测更快约 9%，但平均距离计算增加） |
| `--compare-modes` | 同时跑 Linear 与 BallTree 并核对是否完全一致 |
| `--trace-out <JSON>` | 输出编号化步骤追踪日志（实测 Windows 192 步、WSL 166 步；步数取决于训练所得树结构与默认叶容量） |
| `--figure-out <PNG>` | 输出 300 DPI 中文复合演示图 |

完整帮助：

```powershell
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\rose-detect.cmd" predict-one --help
```

```bash
/home/chy/rose-detect-dist-linux/rose-detect.sh predict-one --help
```

---

## 6. 批量评测与混淆矩阵

两套成品已经各自完成 TEST 490 张批量评测，结果文件：

| 平台 | 结果 JSON | 逐图 CSV | 混淆矩阵 CSV | 混淆图 |
| --- | --- | --- | --- | --- |
| Windows | `<WIN_DIST>\run\artifacts\predict_batch\predict_batch.json` | 同目录 `pred_test.csv` | 同目录 `confusion_matrix_test.csv` | 同目录 `confusion_graph.json` |
| WSL | `<WSL_DIST>/run/artifacts/predict_batch/predict_batch.json` | 同目录 `pred_test.csv` | 同目录 `confusion_matrix_test.csv` | 同目录 `confusion_graph.json` |

两套成品的 TEST 结果均为：

```text
total = 490
correct = 489
accuracy = 0.9979591836734694
row_totals = [67, 63, 142, 134, 84]
confusion_matrix = [
  [67, 0, 0, 0, 0],
  [0, 63, 0, 0, 0],
  [0, 0, 142, 0, 0],
  [0, 0, 0, 134, 0],
  [0, 0, 0, 1, 83]
]
```

唯一误分：`sample_id=2423, display_id=R02422`，真实 4 虫孔 → 预测 3 健康叶（`misclassified_test.csv`）。混淆图仅 1 条边 `4→3`，权重 1，边权守恒通过。

如需重新运行批量评测（约 13–20 秒），请把 `--out-dir` 指向新的空目录，以免覆盖原基线产物：

```powershell
# Windows
$dist = "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win"
& "$dist\rose-detect.cmd" predict-batch `
  --feature-bank "$dist\run\artifacts\features\deep_trained\features_deep_trained256.bin" `
  --manifest "$dist\run\artifacts\work_data\split_manifest.csv" `
  --k 1 --beta 0.0 --retrieval-mode balltree `
  --out-dir "$dist\run\artifacts\predict_batch_rerun" `
  --filter-pair 4,3 --verify-online-subset 20 `
  --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" `
  --encoder-ckpt "$dist\run\artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt"
```

```bash
# WSL
DIST=/home/chy/rose-detect-dist-linux
"$DIST/rose-detect.sh" predict-batch \
  --feature-bank "$DIST/run/artifacts/features/deep_trained/features_deep_trained256.bin" \
  --manifest "$DIST/run/artifacts/work_data/split_manifest.csv" \
  --k 1 --beta 0.0 --retrieval-mode balltree \
  --out-dir "$DIST/run/artifacts/predict_batch_rerun" \
  --filter-pair 4,3 --verify-online-subset 20 \
  --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集" \
  --encoder-ckpt "$DIST/run/artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt"
```

---

## 7. 用指定数据集重新训练与测试（全流程）

`C:\Users\13998\OneDrive\Desktop\选题3-数据集` 目录下是 `ros\Original_Rose_leaf_Disease_Dataset`。系统会从传入的根目录自动找到 `Original_Rose_leaf_Disease_Dataset`，生成的清单中相对路径会带 `ros/` 前缀，后续所有步骤都必须使用同一个 `--dataset-root`。

### 7.1 Windows 一键全流程

```powershell
cd "C:\Users\13998\OneDrive\Desktop\123"

python -u scripts\run_dist_pipeline.py `
  --dist-dir "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win" `
  --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" `
  --device cuda --train-mode full `
  --epochs-warmup 5 --epochs-finetune 25 --batch-size 32 --seed 42
```

- 输出全部写入 `C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts\`，摘要写入 `run\pipeline_summary.json`。
- 实测总耗时约 **23.96 分钟**（9 步合计 1437.4 s）：prepare-data 282.7 s、train-encoder 794.2 s、extract-features 313.3 s、其余步骤合计 47.2 s。
- 若不想覆盖现有基线，增加 `--run-dir-name run_verify`，产物将写到 `<dist>\run_verify\artifacts\`。
- 实测结果：9/9 步 exit 0；best epoch 8，VAL acc 0.9959349632263184；TEST **489/490 = 0.9979591836734694**；`pipeline_summary.json` 中 `passed=true`。

### 7.2 WSL Linux 一键全流程

```bash
cd "/mnt/c/Users/13998/OneDrive/Desktop/123"

python3 -u scripts/run_dist_pipeline.py \
  --dist-dir /home/chy/rose-detect-dist-linux \
  --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集" \
  --device cuda --train-mode full \
  --epochs-warmup 5 --epochs-finetune 25 --batch-size 32 --seed 42
```

- 输出写入 `/home/chy/rose-detect-dist-linux/run/artifacts/`，摘要写入 `run/pipeline_summary.json`。
- 实测总耗时约 **21.79 分钟**（9 步合计 1307.3 s）：prepare-data 260.7 s、train-encoder 691.2 s、extract-features 304.4 s、其余步骤合计 51.0 s。
- 实测结果：9/9 步 exit 0；best epoch 7，VAL acc 0.9959349593495935；TEST **489/490 = 0.9979591836734694**；`passed=true`。

### 7.3 这 9 步分别是什么

| 序号 | 子命令 | 做什么 | 关键产物 |
| ---: | --- | --- | --- |
| 1 | `prepare-data` | 多源隔离、P1–P5 排除、pHash64+像素复核同源聚类、7:1:2 分层划分、仅训练集 5× 增强 | `run\artifacts\work_data\{split_manifest.csv, excluded_audit.csv, accounting.json, variant_diff.csv, demo_samples\}` |
| 2 | `train-encoder` | ConvNeXt-Tiny + Projection Neck（768→512→256），ArcFace + SupCon 两阶段微调，VAL 早停，永久去头 | `run\artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt`、`metric_encoder_metadata.json`、`head_strip_audit.json`、`train_log.json` |
| 3 | `extract-features` | 三轨特征提取：deep-trained 256 维、deep-frozen 768 维、traditional 64 维 | `run\artifacts\features\{deep_trained, deep_frozen, traditional}\` |
| 4 | `validate` | 仅在无增强 VAL 246 张上网格搜索 `(K, β)`，规则：VAL acc 最大 → macro recall 最大 → K 小 → β 小 | `run\artifacts\validate\{scaler.bin, selection_table.csv/json, validate_summary.json}` |
| 5 | `exp1-features` | 实验一：传统 64 维 vs 冻结 768 维 vs 微调 256 维 + 仅原图检索库消融 | `run\artifacts\exp1\exp1_summary.json`、`figures\` |
| 6 | `exp2-structures` | 实验二：三模式等价门禁 + Linear/BallTree/辅助实验/多规模/内存基准 | `run\artifacts\exp2\{verify_equiv.json, bench.json, exp2_summary.json, figures\}` |
| 7 | `predict-one` | 取 TEST 首张图做在线单图预测 + 双模式等价核验 + 编号追踪 + 图 3 | `run\artifacts\predict_one\{pred_one.json, trace_one.json, fig3_single_prediction.png}` |
| 8 | `predict-batch` | TEST 490 张批量评测、5×5 混淆矩阵、ConfusionGraph、20 张在线离线一致性 | `run\artifacts\predict_batch\{pred_test.csv, confusion_matrix_test.csv, predict_batch.json, confusion_graph.json, online_offline_consistency.json}` |
| 9 | `export-evidence` | 导出 C11 测试、A–E、追踪、8 张 300 DPI 图、去头静态审计、源码合规审计 | `run\artifacts\evidence\{evidence_index.json, c11_test_ds.json, c11_test_ae.json, trace_one.json, *.png}` |

数据治理实测（两平台一致）：`received=2458, excluded=5, train_orig=1717, val=246, test=490, train_aug=6868, manifest_rows=9321`；排除原因 `P5_HOMOLOGY_LABEL_CONFLICT=5`，其余 P1–P4 为 0；VAL/TEST 增强数 0。

### 7.4 训练/测试结果对照（两套成品）

| 指标 | Windows 成品 | WSL Linux 成品 | 仓库官方产物 |
| --- | ---: | ---: | ---: |
| 全流程步骤 | 9/9 exit 0 | 9/9 exit 0 | — |
| best epoch | 8 | 7 | 8 |
| VAL acc | 0.9959349632263184 | 0.9959349632263184 | 0.9959349632263184 |
| VAL macro-recall | 0.9941176470588236 | 0.99375 | 0.9941176470588236 |
| 最优 (K, β) | (1, 0.0) | (1, 0.0) | (1, 0.0) |
| 传统 64 维 TEST | 450/490 = 0.918367 | 450/490 = 0.918367 | 450/490 = 0.918367 |
| 冻结 768 维 TEST | 481/490 = 0.981633 | 481/490 = 0.981633 | 481/490 = 0.981633 |
| 微调 256 维 TEST | **489/490 = 0.997959** | **489/490 = 0.997959** | **489/490 = 0.997959** |
| 仅原图库消融 | 489/490 = 0.997959 | 489/490 = 0.997959 | 489/490 = 0.997959 |
| 实验二 Linear 中位数 | 470.705 ms | 479.142 ms | 425.139 ms |
| 实验二 BallTree 中位数 | 52.492 ms | 36.793 ms | 47.277 ms |
| 等价门禁（490 TEST） | 0 差异 | 0 差异 | 0 差异 |
| 自动验收 | 11/11 PASS | 11/11 PASS | 11/11 PASS |

> 计时结果受机器负载与训练所得权重微小差异影响，绝对毫秒会波动；等价门禁、距离计算次数（Linear 平均 8585 次/查询）与预测准确率为稳定结果。

---

## 8. 常用子命令清单

完整帮助：`<成品入口> <子命令> --help`。

| 子命令 | 中文说明 | 主要用途 |
| --- | --- | --- |
| `prepare-data` | 多源隔离/归一/去重/同源聚类/7:1:2 分层/仅训练集 5× 增强 | 生成 `split_manifest.csv`、账目与审计 |
| `train-encoder` | ConvNeXt-Tiny + Projection Neck（768→256）ArcFace+SupCon 度量微调 | 训练并导出永久去头的 `.pt` |
| `extract-features` | 统一无路径预处理离线提取 256/768/64 维特征库 | 生成三轨 `FEATURE_BANK_BIN` |
| `validate` | 在无增强 VAL 上网格搜索 `(K*, beta*)` | 输出 `scaler.bin` 与选参表 |
| `exp1-features` | 实验一：传统 64 vs 冻结 768 vs 微调 256 + 5× 增强消融 | 输出 4 轨准确率、混淆矩阵、翻转表 |
| `exp2-structures` | 实验二：等价校验 + 3 次计时 + 多规模趋势 | 输出 `bench.json`、`verify_equiv.json`、图 2 |
| `predict-one` | 纯在线单图预测（像素解码后剥离路径） | 支持 `--compare-modes`、`--leaf-size`、`--trace-out`、`--figure-out` |
| `predict-batch` | 批量评测 TEST + 5×5 混淆矩阵 + 混淆图分析 | 支持 `--filter-pair 4,3`、`--verify-online-subset 20` |
| `export-evidence` | 导出 C11 测试/追踪/高清图/去头静态审计全套证据 | 输出 `evidence_index.json` 与 8 张图 |

其他入口：

```text
rose-detect --version     # 输出 rose-detect 1.0.0
rose-detect --help        # 列出 9 个业务子命令 + console
rose-detect console --help  # 可视化操控台参数（--host/--port/--artifacts/--dataset-root/--no-browser）
```

---

## 9. 自动验收与测试

### 9.1 自动验收矩阵（11 项）

```powershell
# 对仓库 artifacts 验收
cd "C:\Users\13998\OneDrive\Desktop\123"
python scripts\acceptance_check.py --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" --artifacts artifacts
```

```powershell
# 对 Windows 成品 artifacts 验收（使用成品引擎）
$env:ROSE_ENGINE = "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe"
python scripts\acceptance_check.py --dataset-root "C:\Users\13998\OneDrive\Desktop\选题3-数据集" --artifacts "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\artifacts"
Remove-Item Env:\ROSE_ENGINE
```

```bash
# 对 WSL 成品 artifacts 验收（在 WSL 中）
cd "/mnt/c/Users/13998/OneDrive/Desktop/123"
ROSE_ENGINE=/home/chy/rose-detect-dist-linux/engine/rose_engine \
  /home/chy/rose-detect-dist-linux/.venv/bin/python scripts/acceptance_check.py \
  --dataset-root "/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集" \
  --artifacts "/home/chy/rose-detect-dist-linux/run/artifacts"
```

预期最后一行：

```text
{"passed": true, "total": 11, "passed_count": 11, "failed_count": 0}
```

11 项：账目守恒/拼写兼容/仅训练集增强、三轨特征库审计、编码器去头与源码合规、VAL 选参、防泄露改名攻击、C11 原生测试与 A–E、实验二等价与原生计时、混淆矩阵与混淆图守恒、单图/批量一致性 ≥20 张、实验一特征对比与训练增益、300 DPI 图非空。

### 9.2 测试清单（仓库源码）

```powershell
cd "C:\Users\13998\OneDrive\Desktop\123"
python tests\test_data_governance.py       # 12 项
python tests\test_traditional.py           # 16 项
python tests\test_encoder.py               # 7 项
python tests\test_plots.py                 # 15 项
python tests\test_cli_smoke.py             # 9 项（9 子命令真实子进程端到端）
python tests\test_report.py                # 8 项（离线报告）
python tests\test_artifacts_integrity.py   # 7 项（只读完整性）
python tests\test_console.py               # 12 项（可视化操控台：UI 静态检查、数据集统计、ZIP 安全导入、真实 HTTP API、单图预测、报告生成、任务取消）
python tests\test_preflight.py             # 10 项（运行环境预检：报告结构、缺失必需项阻塞、build 档工具链检查、缓存、CLI 退出码 3）
```

合计 **96 项 Python 测试**，最近一次运行全部通过（exit 0）。完整日志：`artifacts\logs\python_tests.log`（分项日志另有 `test_cli_smoke.log`、`test_report.log`、`test_artifacts_integrity.log`、`test_console.log`）。

C11 引擎原生测试：

```powershell
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe" test-ds
& "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\engine\rose_engine.exe" test-ae --e-dist 2.0 --trace
```

预期：`test-ds` 34/34；`test-ae` K=3 → `1 霜霉病`、K=1 → `3 健康叶`、e-dist=1.5 → `1 霜霉病`（tie_break_level=3）。ASan+UBSan+LSan 5 条命令全部 exit 0（见 `artifacts\evidence\asan_ubsan_run.txt`）。

---

## 10. 从源码重新编译 / 重新打包

### 10.1 只重新编译 C11 引擎

```powershell
# Windows（MinGW gcc）
cd "C:\Users\13998\OneDrive\Desktop\123"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
# 输出：build\rose_engine.exe
```

```bash
# WSL Linux（GCC）
cd "/mnt/c/Users/13998/OneDrive/Desktop/123"
bash scripts/build.sh
# 输出：build/rose_engine
```

CMake 方式（WSL 已安装 cmake）：

```bash
cmake -S . -B build_cmake -DROSE_SANITIZE=OFF
cmake --build build_cmake
```

### 10.2 新建一个隔离成品目录

Windows：

```powershell
cd "C:\Users\13998\OneDrive\Desktop\123"
$newDist = "C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win-new"
python -m venv --system-site-packages "$newDist\.venv"
python scripts\build_dist.py --dist-dir $newDist `
  --runtime-python "$newDist\.venv\Scripts\python.exe" `
  --pretrained-cache "C:\Users\13998\.cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth"
```

WSL Linux：

```bash
cd "/mnt/c/Users/13998/OneDrive/Desktop/123"
NEW=/home/chy/rose-detect-dist-linux-new
python3 -m venv "$NEW/.venv"
"$NEW/.venv/bin/pip" install -q torch torchvision matplotlib scipy pandas scikit-image
python3 scripts/build_dist.py --dist-dir "$NEW" \
  --runtime-python "$NEW/.venv/bin/python" \
  --pretrained-cache "/mnt/c/Users/13998/.cache/torch/hub/checkpoints/convnext_tiny-983f1562.pth"
```

### 10.3 可选：启用 AVX2 距离核编译

默认构建是纯 ISO C11 标量核（符合 `docs\SPEC.md` 第 260 行）。如确需尝试 AVX2，可在构建时显式加宏：

```powershell
# 单独 A/B 评估（同时编译 default 与 AVX2 两个二进制并跑门禁）
python scripts\eval_avx2_opt_in.py --repo-root . --artifacts artifacts --out-dir artifacts\optimization\avx2_opt_in

# 或构建一个 AVX2 版 dist
python scripts\build_dist.py --dist-dir "<NEW_DIST>" --runtime-python "<NEW_DIST>\.venv\Scripts\python.exe" --pretrained-cache "<CONVNEXT_PTH>" --extra-cflags "-DROSE_ENABLE_AVX2_KERNEL=1"
```

实测（仅作为 opt-in 参考）：Windows MinGW default `431.756/49.968 ms` → AVX2 `201.425/29.253 ms`（2.14×/1.71×）；WSL GCC 15.2 default `453.020/47.436 ms` → AVX2 `164.445/23.291 ms`（2.75×/2.04×）。两种构建在 490 张 TEST 上均 0 差异、确定性计数完全一致。

---

## 11. 常见问题与排查

| 现象 | 原因 | 处理方法 |
| --- | --- | --- |
| 双击 `.cmd` 一闪而过 | 参数错误或从资源管理器直接双击运行 CLI | 打开 PowerShell/cmd，按 §2.1 运行 `rose-detect.cmd --help` 查看用法 |
| `rose_engine executable not found` | 没有通过成品启动器运行，或显式覆盖了 `--engine` | 使用 `rose-detect.cmd` / `rose-detect.sh`；它们会强制设置 `ROSE_ENGINE` 为成品内引擎；也可手动 `set ROSE_ENGINE=<dist>\engine\rose_engine.exe` |
| 在 WSL 中 `ModuleNotFoundError: No module named 'torch'` / `torchvision` | 误用系统 `python3` 而不是成品 `.venv` | 始终使用 `rose-detect.sh`；或显式使用 `/home/chy/rose-detect-dist-linux/.venv/bin/python` |
| `dataset_root does not exist` 或找不到 `Original_Rose_leaf_Disease_Dataset` | 传入了错误路径，或只传了数据集内部某目录 | 传 `C:\Users\13998\OneDrive\Desktop\选题3-数据集`（WSL：`/mnt/c/.../选题3-数据集`）；系统会自动发现其中的 `ros\Original_Rose_leaf_Disease_Dataset` |
| 后续步骤找不到图片 | prepare-data 与其他步骤使用了不同的 `--dataset-root` | 全流程始终使用同一个 `--dataset-root`（因为清单中的 `rel_image_key` 相对它生成，带 `ros/` 前缀） |
| WSL 无法访问 Windows 路径 | 路径大小写/中文编码问题 | 在 WSL 中使用 `/mnt/c/Users/13998/OneDrive/Desktop/选题3-数据集`，并保留引号 |
| 训练很慢 | 使用了 `--device cpu` 或显卡被占用 | GPU 训练使用 `--device cuda`；实测 full 训练 Windows 约 13.2 分钟、WSL 约 11.5 分钟 |
| 预测失败并提示 186 个权重键/分类头审计失败 | 权重文件不是本系统导出的去头模型 | 使用成品内 `run\artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt` 或仓库 `artifacts\...` |
| 报告打开空白/缺图 | 文件被截断或浏览器拦截本地文件 | 核对 `dashboard.html` 大小约 11.4 MB，重新运行 `python scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html` |
| 命令输出中文乱码 | 终端编码不是 UTF-8 | Windows 使用 PowerShell 7 / `chcp 65001`；C11 引擎已调用 `SetConsoleOutputCP(CP_UTF8)` |
| 想核验运行中的模块是否来自成品 | — | 运行 `rose-detect.cmd --version` 后查看 `dist_manifest.json`；`bootstrap.py` 内部已两次断言所有 `rose_detect*` 模块 `__file__` 位于 dist |
| 想看未处理的详细日志 | — | Windows：`C:\Users\13998\OneDrive\Desktop\rose-detect-dist-win\run\logs\`；WSL：`/home/chy/rose-detect-dist-linux/run/logs/` |

---

## 12. 验收核对清单（乙方可直接勾选）

- [ ] Windows：`rose-detect.cmd --version` 输出 `rose-detect 1.0.0`，exit 0
- [ ] Windows：`engine\rose_engine.exe test-ds` 输出 `{"total":34,"passed":34,"failed":0}`
- [ ] WSL：`rose-detect.sh --version` 输出 `rose-detect 1.0.0`，exit 0
- [ ] WSL：`engine/rose_engine test-ds` 输出 `{"total":34,"passed":34,"failed":0}`
- [ ] 两平台 `rose-detect ... predict-one ... --compare-modes` 均 exit 0，预测 `0 黑斑病`，`compare` 为 `PASS (0 diffs)`
- [ ] 两平台 `run\pipeline_summary.json` 的 `passed` 为 `true`，9 步均 exit 0
- [ ] 两平台 `run/artifacts/acceptance/acceptance_report.json` 为 `passed=true, passed_count=11, total=11, failed_count=0`
- [ ] 两平台 TEST 结果 `correct=489, total=490, accuracy=0.9979591836734694`，混淆矩阵行合计 `[67,63,142,134,84]`
- [ ] 仓库 `artifacts\report\dashboard.html` 可离线打开，10 个章节、33 张图内嵌、无外链
- [ ] 仓库 96 项 Python 测试与 `test-ds` 34 项全部通过
- [ ] 仓库/Windows 成品/WSL 成品均可启动可视化操控台（`rose-console.cmd` / `rose-console.sh`），页面 `http://127.0.0.1:8765/` 可打开，系统概览显示引擎/模型/数据集就绪
- [ ] 操控台“1. 导入数据集”识别 `选题3-数据集`：2458 张，黑斑病 335 / 霜霉病 316 / 干叶 712 / 健康叶 668 / 虫孔 427
- [ ] 操控台“4. 单图识别”上传/选择测试图返回 `0 黑斑病`，等价核验 `PASS (0 diffs)`
- [ ] 操控台“5. 批量测试”显示 489/490、99.80% 与 5×5 混淆矩阵
- [ ] 操控台“6. 检测报告”生成 `<artifacts>/console_reports/rose_leaf_detection_report_latest.html`，中文完整、无外链、可打印为 PDF
- [ ] `docs\SPEC.md` 未被修改（754 行，82,077 bytes）

---

## 13. 已知限制与约定

1. **唯一 TEST 误分**：`R02422`（真实虫孔 → 预测健康叶），TEST 准确率 489/490 = 99.7959%。未使用 TEST 调参，也未为单个样本特例处理。
2. **两套成品模型数值差异**：Windows 使用 torch 2.11.0+cu128（best epoch 8），WSL 使用 torch 2.16.0+cu132（best epoch 7），权重 state_dict 不同；两者 VAL 245/246、TEST 489/490、混淆矩阵完全一致，仅单图 Top-1 近邻 ID 不同。
3. **计时波动**：C11 引擎计时为单线程纯 C11，绝对毫秒随机器负载波动；所有基准均取 3 次 trial 中位数，距离计算次数/剪枝计数等确定性指标前后一致。
4. **叶容量默认 16**：SPEC 默认值；实测 `--leaf-size 64` 可再快约 9%，但平均距离计算从 703.36 增至 740.70，故默认不变。
5. **AVX2 为 opt-in**：默认构建不启用，以遵守 SPEC “纯 ISO C11 标准库自主实现”；显式 `-DROSE_ENABLE_AVX2_KERNEL=1` 才编译 AVX2 分支。
6. **数据集不包含在源码仓库内**：仓库仅保留 25 张 512×512 演示图和离线特征/模型产物；训练/测试时请使用外部数据集路径 `C:\Users\13998\OneDrive\Desktop\选题3-数据集` 或 WSL 对应路径。

---

## 14. 文档索引

- 项目总说明：[README.md](../README.md)
- 规格书：[SPEC.md](SPEC.md)
- 优化与增强报告：[OPTIMIZATION_REPORT.md](OPTIMIZATION_REPORT.md)
- 双平台成品系统交付报告：[DIST_DELIVERY.md](DIST_DELIVERY.md)
- 最终 Critic 终审：[CRITIC_REPORT_FINAL.md](CRITIC_REPORT_FINAL.md)
- 可视化操控台 Critic 终审：[CRITIC_REPORT_CONSOLE.md](CRITIC_REPORT_CONSOLE.md)
- 操控台实现与测试：[rose_detect/console.py](../rose_detect/console.py)、[rose_detect/console_ui.py](../rose_detect/console_ui.py)、[tests/test_console.py](../tests/test_console.py)
- 多方向调研与对比裁决：[research/05_COMPARISON_AND_DECISIONS.md](research/05_COMPARISON_AND_DECISIONS.md)
- 交付记录（可见 PUA 输出，不含评分）：[DELIVERY_RECORD.md](DELIVERY_RECORD.md)
- 离线可视化技术仪表盘（技术文档）：[../artifacts/report/dashboard.html](../artifacts/report/dashboard.html)
- 双平台状态 JSON：[../artifacts/dist/dist_status.json](../artifacts/dist/dist_status.json)
- 运行环境预检说明与实测证据：[ENV_PREFLIGHT.md](ENV_PREFLIGHT.md)
