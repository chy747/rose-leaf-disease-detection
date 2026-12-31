"""Offline single-page HTML/JS/CSS for the visual console (no external resources)."""
from __future__ import annotations

CONSOLE_HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>玫瑰花叶病虫害检测 · 可视化操控台</title>
<style>
:root{
  --green:#15803d; --green-dark:#14532d; --green-light:#dcfce7; --teal:#0f766e;
  --bg:#f3f6f4; --card:#ffffff; --line:#dbe4de; --text:#14241b; --muted:#5d6f63;
  --amber:#b45309; --amber-light:#fef3c7; --red:#b91c1c; --red-light:#fee2e2;
  --blue:#1d4ed8; --blue-light:#dbeafe; --shadow:0 4px 18px rgba(15,60,35,.08);
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font-family:"Microsoft YaHei","PingFang SC","Noto Sans CJK SC","WenQuanYi Micro Hei",system-ui,sans-serif;font-size:15px;line-height:1.55}
header{background:linear-gradient(135deg,#14532d,#166534 55%,#0f766e);color:#fff;padding:18px 26px 16px;display:flex;flex-wrap:wrap;gap:14px;align-items:center;justify-content:space-between}
.brand{display:flex;align-items:center;gap:14px}
.logo{font-size:38px;line-height:1}
header h1{margin:0;font-size:24px;letter-spacing:.5px}
header p{margin:2px 0 0;font-size:13px;opacity:.88}
.pills{display:flex;flex-wrap:wrap;gap:8px}
.pill{background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.28);border-radius:999px;padding:5px 12px;font-size:12.5px;white-space:nowrap}
.pill.ok{background:#dcfce7;color:#14532d;border-color:#86efac}
.pill.warn{background:#fef3c7;color:#78350f;border-color:#fcd34d}
.pill.err{background:#fee2e2;color:#7f1d1d;border-color:#fca5a5}
nav{display:flex;flex-wrap:wrap;gap:6px;padding:12px 22px;background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:50}
.tabbtn{border:1px solid var(--line);background:#f8faf9;color:var(--text);padding:9px 14px;border-radius:10px;cursor:pointer;font-size:14px;font-weight:600}
.tabbtn:hover{border-color:var(--green);color:var(--green-dark)}
.tabbtn.active{background:var(--green);color:#fff;border-color:var(--green)}
main{max-width:1280px;margin:0 auto;padding:20px 22px 300px}
.tab{display:none}
.tab.active{display:block}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:14px 0;box-shadow:var(--shadow)}
.card h2{margin:0 0 8px;font-size:19px;color:var(--green-dark)}
.card h3{margin:18px 0 8px;font-size:16px;color:var(--green-dark)}
.lead{color:var(--muted);margin:4px 0 12px;font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}
.stat{background:#f8fbf9;border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.stat .k{font-size:12.5px;color:var(--muted)}
.stat .v{font-size:22px;font-weight:800;color:var(--green-dark);margin-top:4px;word-break:break-word}
.stat .s{font-size:12px;color:var(--muted);margin-top:4px}
.btn{border:1px solid var(--green);background:var(--green);color:#fff;padding:10px 16px;border-radius:10px;cursor:pointer;font-size:14px;font-weight:700;margin:4px 6px 4px 0}
.btn:hover{background:var(--green-dark)}
.btn.secondary{background:#fff;color:var(--green-dark)}
.btn.secondary:hover{background:var(--green-light)}
.btn.warn{background:var(--amber);border-color:var(--amber)}
.btn.danger{background:var(--red);border-color:var(--red)}
.btn:disabled{opacity:.45;cursor:not-allowed}
.btn.big{font-size:16px;padding:13px 22px}
input[type=text],input[type=number],select{border:1px solid #b9c8be;border-radius:9px;padding:9px 11px;font-size:14px;background:#fff;color:var(--text)}
input[type=text]{width:min(680px,100%)}
textarea{width:100%;border:1px solid #b9c8be;border-radius:9px;padding:10px;font-size:14px}
label{font-size:13.5px;color:var(--muted);margin-right:6px}
.row{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:8px 0}
table{border-collapse:collapse;width:100%;margin:8px 0 14px;font-size:13.5px}
th,td{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}
th{background:#f0f7f2;color:var(--green-dark);font-weight:700}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.ok{color:#166534;font-weight:700}
.warn{color:#92400e;font-weight:700}
.bad{color:#991b1b;font-weight:700}
.muted{color:var(--muted)}
.tag{display:inline-block;border-radius:6px;padding:1px 7px;font-size:12px;font-weight:700}
.tag.ok{background:var(--green-light);color:var(--green-dark)}
.tag.warn{background:var(--amber-light);color:#78350f}
.tag.bad{background:var(--red-light);color:#7f1d1d}
.tag.blue{background:var(--blue-light);color:#1e3a8a}
.bar{height:16px;border-radius:8px;background:#e2ece5;overflow:hidden;min-width:80px}
.bar>span{display:block;height:100%;background:linear-gradient(90deg,#16a34a,#0d9488)}
.cm td{text-align:center;font-weight:600;min-width:58px}
.cm td.diag{background:#dcfce7;color:#14532d}
.cm td.err{background:#fee2e2;color:#991b1b}
pre.log{background:#0b1220;color:#d1fae5;border-radius:10px;padding:12px 14px;font-family:Consolas,"Courier New",monospace;font-size:12.5px;line-height:1.45;max-height:300px;overflow:auto;white-space:pre-wrap;word-break:break-all}
pre.code{background:#f6f8f7;border:1px solid var(--line);border-radius:9px;padding:10px 12px;overflow:auto;font-size:12.5px;max-height:320px}
#jobDock{position:fixed;left:0;right:0;bottom:0;background:#0f1f16;color:#e6f4ea;border-top:3px solid #16a34a;padding:10px 18px 12px;z-index:100;box-shadow:0 -6px 20px rgba(0,0,0,.18)}
#jobDock .dock-head{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}
#jobDock .dock-title{font-weight:800;font-size:14px}
#jobDock .steps{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
.stepchip{font-size:12px;padding:2px 9px;border-radius:999px;background:#243d2f;border:1px solid #3c5a49;color:#d1fae5}
.stepchip.running{background:#fde68a;color:#78350f;border-color:#f59e0b;font-weight:800}
.stepchip.success{background:#166534;color:#dcfce7;border-color:#22c55e}
.stepchip.failed{background:#991b1b;color:#fee2e2;border-color:#f87171}
.stepchip.cancelled{background:#78350f;color:#fef3c7}
#jobLog{max-height:150px;margin:0}
.hidden{display:none !important}
.pill-inline{display:inline-block;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700;background:var(--green-light);color:var(--green-dark)}
.big-result{font-size:30px;font-weight:900;color:var(--green-dark);margin:6px 0}
.preview{max-width:280px;max-height:280px;border-radius:12px;border:1px solid var(--line);object-fit:contain;background:#fff}
.figure{max-width:100%;border:1px solid var(--line);border-radius:10px;background:#fff}
.split{display:flex;flex-wrap:wrap;gap:20px;align-items:flex-start}
.split>.left{flex:0 0 300px}
.split>.right{flex:1 1 420px;min-width:320px}
@media (max-width:720px){header{padding:14px}main{padding:12px 10px 340px}nav{padding:8px 10px}.tabbtn{padding:7px 9px;font-size:13px}}
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="logo">🌹</div>
    <div>
      <h1>玫瑰花叶病虫害检测 · 可视化操控台</h1>
      <p>无需输入任何命令：导入数据集 → 训练 → 对比结果 → 单图识别 → 批量测试 → 生成检测报告</p>
    </div>
  </div>
  <div class="pills">
    <span class="pill" id="pillEnv">环境：检查中…</span>
    <span class="pill" id="pillEngine">引擎：检查中…</span>
    <span class="pill" id="pillDataset">数据集：检查中…</span>
    <span class="pill" id="pillModel">模型：检查中…</span>
    <span class="pill" id="pillJob">任务：空闲</span>
  </div>
</header>

<nav id="nav">
  <button class="tabbtn active" data-tab="overview">🏠 系统概览</button>
  <button class="tabbtn" data-tab="dataset">📁 1. 导入数据集</button>
  <button class="tabbtn" data-tab="train">🚀 2. 训练与评测</button>
  <button class="tabbtn" data-tab="results">📊 3. 结果对比</button>
  <button class="tabbtn" data-tab="predict">🔍 4. 单图识别</button>
  <button class="tabbtn" data-tab="batch">🧪 5. 批量测试</button>
  <button class="tabbtn" data-tab="report">📝 6. 检测报告</button>
  <button class="tabbtn" data-tab="system">🛠 7. 系统自检与日志</button>
</nav>

<main>
  <!-- ============ 0. Overview ============ -->
  <section class="tab active" id="tab-overview">
    <div class="card">
      <h2>欢迎使用玫瑰花叶病虫害检测系统</h2>
      <p class="lead">本操控台把全部命令行参数变成了按钮。请按顺序操作：<b>1 导入数据集 → 2 训练与评测 → 3 查看对比结果 → 4 单图识别 / 5 批量测试 → 6 生成检测报告</b>。所有计算都在本机完成，不需要联网。</p>
      <div class="grid">
        <div class="stat"><div class="k">数据集状态</div><div class="v" id="ovDataset">检查中…</div><div class="s" id="ovDatasetSub"></div></div>
        <div class="stat"><div class="k">模型状态</div><div class="v" id="ovModel">检查中…</div><div class="s" id="ovModelSub"></div></div>
        <div class="stat"><div class="k">测试集准确率</div><div class="v" id="ovAccuracy">—</div><div class="s" id="ovAccuracySub"></div></div>
        <div class="stat"><div class="k">C11 引擎</div><div class="v" id="ovEngine">检查中…</div><div class="s" id="ovEngineSub"></div></div>
      </div>
      <h3>下一步怎么做？</h3>
      <p class="lead" id="nextHint">正在读取系统状态…</p>
      <div class="row">
        <button class="btn big" onclick="startJob('full_pipeline', readTrainOptions())">🚀 一键完整训练并评测（约 24 分钟）</button>
        <button class="btn big secondary" onclick="startJob('selfcheck')">🩺 立即系统自检（约 1 秒）</button>
        <button class="btn big secondary" onclick="quickGenerateReport()">📝 生成检测报告</button>
      </div>
      <div class="row">
        <button class="btn secondary" onclick="refreshAll()">🔄 刷新状态</button>
        <button class="btn secondary" onclick="openTechnicalDoc()">📚 打开技术文档仪表盘</button>
        <button class="btn secondary" onclick="showTab('dataset')">📁 去导入数据集</button>
        <button class="btn secondary" onclick="showTab('predict')">🔍 去单图识别</button>
      </div>
    </div>
    <div class="card">
      <h2>使用说明（给第一次使用的同事）</h2>
      <table>
        <tr><th style="width:70px">步骤</th><th>你要做什么</th><th>点哪里</th></tr>
        <tr><td>1</td><td>告诉系统数据集在哪里（也可以上传 ZIP）</td><td><button class="btn secondary" onclick="showTab('dataset')">📁 导入数据集</button></td></tr>
        <tr><td>2</td><td>要么直接用已训练好的模型，要么重新训练</td><td><button class="btn secondary" onclick="showTab('train')">🚀 训练与评测</button></td></tr>
        <tr><td>3</td><td>查看不同特征/检索方式的对比结果</td><td><button class="btn secondary" onclick="showTab('results')">📊 结果对比</button></td></tr>
        <tr><td>4</td><td>上传一张玫瑰花叶图片，得到病害诊断</td><td><button class="btn secondary" onclick="showTab('predict')">🔍 单图识别</button></td></tr>
        <tr><td>5</td><td>对测试集全部 490 张图片做批量评测</td><td><button class="btn secondary" onclick="showTab('batch')">🧪 批量测试</button></td></tr>
        <tr><td>6</td><td>生成一份可打印、可交给领导/甲方看的检测报告</td><td><button class="btn secondary" onclick="showTab('report')">📝 检测报告</button></td></tr>
      </table>
      <p class="lead">技术文档（原有离线仪表盘）仍然保留：<b id="techDocState">检查中…</b></p>
    </div>
  </section>

  <!-- ============ 1. Dataset ============ -->
  <section class="tab" id="tab-dataset">
    <div class="card">
      <h2>1. 导入数据集</h2>
      <p class="lead">数据集目录应包含 <code>Original_Rose_leaf_Disease_Dataset</code>（系统会自动在其子目录中查找，例如 <code>ros\Original_Rose_leaf_Disease_Dataset</code>），其中包含 <code>Train</code> 与 <code>Test</code> 两个子目录和五类病害图片：黑斑病、霜霉病、干叶、健康叶、虫孔。目录名中的 <code>Black Sport</code> 拼写会被自动识别为黑斑病。</p>
      <h3>方式 A：直接使用本机目录（推荐，不复制大文件）</h3>
      <div class="row">
        <input type="text" id="datasetPath" placeholder="请填写或粘贴数据集文件夹的完整路径（例如桌面上的 选题3-数据集）">
        <button class="btn" id="btnImportPath" onclick="importDatasetPath()">📁 导入此目录</button>
      </div>
      <h3>方式 B：上传数据集 ZIP 压缩包（系统自动解压并导入）</h3>
      <div class="row">
        <input type="file" id="datasetZip" accept=".zip,application/zip">
        <button class="btn secondary" id="btnUploadZip" onclick="uploadDatasetZip()">📤 上传并导入 ZIP</button>
      </div>
      <div id="datasetImportResult"></div>
      <div id="datasetResult"></div>
      <h3>导入之后</h3>
      <div class="row">
        <button class="btn" onclick="startJob('prepare')">🧹 仅运行数据预处理（去重 / 同源聚类 / 7:1:2 划分 / 仅训练集 5× 增强）</button>
        <button class="btn secondary" onclick="startJob('full_pipeline', readTrainOptions())">🚀 直接一键完整训练并评测</button>
      </div>
      <p class="lead">提示：仅导入数据集只是校验目录结构，不会修改原图；真正划分与增强在第 2 步 / 数据预处理中完成。完整预处理约 4–5 分钟。</p>
    </div>
  </section>

  <!-- ============ 2. Train ============ -->
  <section class="tab" id="tab-train">
    <div class="card">
      <h2>2. 训练与评测</h2>
      <p class="lead">推荐直接点击“一键完整训练并评测”：系统会自动依次完成 数据预处理 → 模型训练 → 特征提取 → VAL 选参 → 实验一 → 实验二 → 单图预测 → 批量测试 → 导出证据 → 生成检测报告。也可以单独点击每一步。</p>
      <div class="row">
        <label for="optDevice">运行设备：</label>
        <select id="optDevice"><option value="auto">自动选择（推荐：有 GPU 时自动用 GPU）</option><option value="cuda">强制使用 GPU</option><option value="cpu">仅 CPU（很慢，仅应急）</option></select>
        <label for="optMode">训练模式：</label>
        <select id="optMode"><option value="full">完整微调（推荐）</option><option value="neck-only">仅训练投影颈（快速）</option></select>
        <label for="optWarmup">预热轮数：</label><input type="number" id="optWarmup" value="5" min="0" max="20" style="width:78px">
        <label for="optFinetune">微调轮数：</label><input type="number" id="optFinetune" value="25" min="1" max="100" style="width:78px">
      </div>
      <div class="row">
        <button class="btn big" onclick="startJob('full_pipeline', readTrainOptions())">🚀 一键完整训练并评测（并生成报告）</button>
        <button class="btn secondary" onclick="startJob('quick_evaluate', readTrainOptions())">⚡ 不重训，直接用现有模型重新评测并生成报告（约 20–60 秒）</button>
      </div>
      <h3>分步按钮（某一步失败时便于单独重试）</h3>
      <div class="row">
        <button class="btn secondary" onclick="startJob('prepare')">1. 数据预处理</button>
        <button class="btn secondary" onclick="startJob('train', readTrainOptions())">2. 训练编码器</button>
        <button class="btn secondary" onclick="startJob('extract', readTrainOptions())">3. 提取三轨特征</button>
        <button class="btn secondary" onclick="startJob('validate')">4. VAL 选参</button>
        <button class="btn secondary" onclick="startJob('exp1')">5. 实验一（特征对比）</button>
        <button class="btn secondary" onclick="startJob('exp2')">6. 实验二（检索对比）</button>
        <button class="btn secondary" onclick="startJob('predict_one', readTrainOptions())">7. 单图预测（测试集首张）</button>
        <button class="btn secondary" onclick="startJob('predict_batch', readTrainOptions())">8. 批量测试（490 张）</button>
        <button class="btn secondary" onclick="startJob('export_evidence')">9. 导出证据</button>
        <button class="btn secondary" onclick="startJob('generate_report')">10. 生成检测报告</button>
      </div>
      <p class="lead">说明：完整训练的最佳参数由验证集（VAL，246 张）自动选出，测试集（TEST，490 张）只在最后评测时使用，不会参与训练或调参。</p>
    </div>
  </section>

  <!-- ============ 3. Results ============ -->
  <section class="tab" id="tab-results">
    <div class="card">
      <h2>3. 结果对比</h2>
      <div class="row">
        <button class="btn" onclick="loadResults()">🔄 刷新对比结果</button>
        <button class="btn secondary" onclick="startJob('exp1')">运行实验一</button>
        <button class="btn secondary" onclick="startJob('exp2')">运行实验二</button>
      </div>
      <div id="resultsArea"><p class="lead">正在读取结果…</p></div>
    </div>
  </section>

  <!-- ============ 4. Predict ============ -->
  <section class="tab" id="tab-predict">
    <div class="card">
      <h2>4. 单图识别（上传一张玫瑰花叶图片）</h2>
      <p class="lead">支持 JPG / PNG / BMP / TIFF。系统会先做统一的 224×224 像素预处理，再提取深度特征并用 C11 引擎检索最相似样本，给出五种病害的得分、投票和最近邻。</p>
      <div class="row">
        <input type="file" id="predictFile" accept="image/*">
        <button class="btn" id="btnPredictFile" onclick="predictUploadedFile()">🔍 开始识别</button>
        <button class="btn secondary" id="btnPredictSample" onclick="predictSample()">🔍 识别下拉框选中的测试集样本</button>
        <select id="sampleSelect"><option value="">（正在加载测试集样本…）</option></select>
      </div>
      <div id="predictResult"><p class="lead">尚未识别。请选择图片后点击“开始识别”。单张识别约需 5–10 秒。</p></div>
    </div>
  </section>

  <!-- ============ 5. Batch ============ -->
  <section class="tab" id="tab-batch">
    <div class="card">
      <h2>5. 批量测试（TEST 490 张）</h2>
      <div class="row">
        <button class="btn" onclick="startJob('predict_batch', readTrainOptions())">🧪 开始批量测试（约 15–30 秒）</button>
        <button class="btn secondary" onclick="loadResults()">🔄 刷新批量结果</button>
        <button class="btn secondary" onclick="quickGenerateReport()">📝 根据结果生成检测报告</button>
      </div>
      <div id="batchResult"><p class="lead">正在读取批量测试结果…</p></div>
    </div>
  </section>

  <!-- ============ 6. Report ============ -->
  <section class="tab" id="tab-report">
    <div class="card">
      <h2>6. 玫瑰花叶病虫害检测报告</h2>
      <p class="lead">报告为中文、可打印（A4 横向/纵向均可）、单文件 HTML，包含数据概况、模型训练结果、四种特征方案对比、C11 球树与线性检索性能对比、混淆矩阵、误判样本、单图诊断和结论。你可以用浏览器“打印 → 另存为 PDF”。</p>
      <div class="row">
        <button class="btn big" id="btnGenerateReport" onclick="quickGenerateReport()">📝 生成玫瑰花叶病虫害检测报告</button>
        <button class="btn secondary" onclick="loadResults()">🔄 刷新报告列表</button>
        <button class="btn secondary" onclick="openTechnicalDoc()">📚 打开技术文档仪表盘</button>
      </div>
      <div id="reportStatus"></div>
      <div id="reportList"></div>
    </div>
  </section>

  <!-- ============ 7. System ============ -->
  <section class="tab" id="tab-system">
    <div class="card">
      <h2>7. 系统自检与日志</h2>
      <div class="row">
        <button class="btn" onclick="startJob('selfcheck')">🩺 运行系统自检</button>
        <button class="btn secondary" onclick="refreshAll()">🔄 刷新系统信息</button>
      </div>
      <div id="systemInfo"><p class="lead">正在读取系统信息…</p></div>
      <h3>最近一次任务日志</h3>
      <pre class="log" id="systemLog">（暂无）</pre>
    </div>
    <div class="card">
      <h2>7.1 运行环境预检（启动前门禁）</h2>
      <p class="lead">系统在启动与执行业务命令前会自动检查 Python 依赖、C11 引擎与构建工具（gcc / cmake / make）。<b>缺失必需项时系统会阻止启动</b>；下面的安装命令可直接复制执行。</p>
      <div class="row">
        <button class="btn" onclick="runPreflight(true)">🧪 重新运行环境预检</button>
      </div>
      <div id="preflightArea"><p class="lead">正在读取预检结果…</p></div>
    </div>
    <div class="card">
      <h2>7.2 上传目录占用与清理</h2>
      <p class="lead">ZIP 导入的数据集解压副本会占用磁盘；系统默认只保留最近的 2 份，并在导入时删除 Augmented/Precessed 变体子树。可在此查看占用并一键清理（不影响当前正在使用的数据集）。</p>
      <div class="row">
        <button class="btn secondary" onclick="loadUploads()">🔄 刷新占用</button>
        <button class="btn warn" onclick="cleanUploads()">🧹 一键清理上传目录</button>
      </div>
      <div id="uploadsArea"><p class="lead">正在读取上传目录占用…</p></div>
    </div>
  </section>
</main>

<div id="jobDock">
  <div class="dock-head">
    <div class="dock-title" id="dockTitle">当前任务：空闲</div>
    <div>
      <button class="btn danger" id="btnCancel" onclick="cancelJob()" style="padding:4px 12px;font-size:12px">取消任务</button>
    </div>
  </div>
  <div class="steps" id="dockSteps"></div>
  <pre class="log" id="jobLog">（等待任务…）</pre>
</div>

<script>
const TASKS = {
  full_pipeline: "一键完整训练并评测",
  quick_evaluate: "快速重新评测",
  prepare: "数据预处理",
  train: "训练编码器",
  extract: "提取三轨特征",
  validate: "VAL 选参",
  exp1: "实验一（特征对比）",
  exp2: "实验二（检索对比）",
  predict_one: "单图预测",
  predict_batch: "批量测试",
  export_evidence: "导出证据",
  generate_report: "生成检测报告",
  selfcheck: "系统自检"
};
const CLASS_ZH = ["黑斑病", "霜霉病", "干叶", "健康叶", "虫孔"];
let currentStatus = null;
let currentJob = null;
let pollTimer = null;
let lastLogSig = "";

function $(id){ return document.getElementById(id); }
function esc(v){
  if (v === null || v === undefined) return "";
  return String(v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;");
}
function pct(v){
  if (v === null || v === undefined || isNaN(Number(v))) return "—";
  return (Number(v) * 100).toFixed(2) + "%";
}
function num(v, digits){
  if (v === null || v === undefined || isNaN(Number(v))) return "—";
  return Number(v).toFixed(digits === undefined ? 3 : digits);
}
function showTab(name){
  document.querySelectorAll(".tab").forEach(function(el){ el.classList.toggle("active", el.id === "tab-" + name); });
  document.querySelectorAll(".tabbtn").forEach(function(el){ el.classList.toggle("active", el.getAttribute("data-tab") === name); });
  if (name === "results" || name === "batch" || name === "report") loadResults();
}
document.querySelectorAll(".tabbtn").forEach(function(btn){
  btn.addEventListener("click", function(){ showTab(btn.getAttribute("data-tab")); });
});

async function apiGet(url){
  const r = await fetch(url, {cache:"no-store"});
  const data = await r.json().catch(function(){ return {ok:false, error:"返回内容不是 JSON（HTTP " + r.status + "）"}; });
  if (!r.ok || data.ok === false) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}
async function apiPost(url, body){
  const r = await fetch(url, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body || {})});
  const data = await r.json().catch(function(){ return {ok:false, error:"返回内容不是 JSON（HTTP " + r.status + "）"}; });
  if (!r.ok || data.ok === false) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}

async function refreshStatus(){
  try{
    const st = await apiGet("/api/status");
    currentStatus = st;
    const eng = st.engine || {};
    const pre = st.preflight || {};
    const envPill = $("pillEnv");
    const runtimeReady = st.runtime_ready !== false;
    if (runtimeReady){ envPill.textContent = "环境：完整功能可用"; envPill.className = "pill ok"; }
    else {
      const miss = (st.runtime_missing || []).length;
      envPill.textContent = "环境：缺 " + miss + " 项依赖（识别/训练禁用，可浏览）"; envPill.className = "pill warn";
    }
    const engPill = $("pillEngine");
    engPill.textContent = "引擎：" + (eng.ok ? "正常 v" + eng.version : "未就绪");
    engPill.className = "pill " + (eng.ok ? "ok" : "err");
    const ds = st.dataset || null;
    const dsPill = $("pillDataset");
    if (ds && ds.valid){ dsPill.textContent = "数据集：已导入（" + ds.total_images + " 张）"; dsPill.className = "pill ok"; }
    else { dsPill.textContent = "数据集：" + (st.dataset_root ? "未找到图片" : "未导入"); dsPill.className = "pill warn"; }
    const model = st.model || {};
    const mPill = $("pillModel");
    if (model.ready){ mPill.textContent = "模型：已就绪（VAL " + pct(model.best_val_acc) + "）"; mPill.className = "pill ok"; }
    else if (model.is_lfs_pointer){ mPill.textContent = "模型：权重为 LFS 指针（未就绪）"; mPill.className = "pill err"; }
    else { mPill.textContent = "模型：未就绪"; mPill.className = "pill warn"; }
    $("ovDataset").textContent = (ds && ds.valid) ? (ds.total_images + " 张图片") : "未导入";
    $("ovDatasetSub").textContent = st.dataset_root || "请到“1. 导入数据集”";
    $("ovModel").textContent = model.ready ? ("已就绪 · best epoch " + model.best_epoch) : (model.is_lfs_pointer ? "权重为 LFS 指针" : "未就绪");
    $("ovModelSub").textContent = model.ready ? ("VAL 准确率 " + pct(model.best_val_acc) + " · " + model.num_params_total + " 参数")
      : (model.error ? (model.error + (model.fix_hint ? "　→ " + model.fix_hint : "")) : "可使用成品自带模型或一键训练");
    const acc = st.test_accuracy;
    $("ovAccuracy").textContent = (acc === null || acc === undefined) ? "—" : pct(acc);
    const src = st.test_accuracy_source || {};
    let accSub = (st.test_correct !== undefined && st.test_total !== undefined) ? (st.test_correct + " / " + st.test_total + " 张正确") : "尚无测试结果";
    if (src.available){
      accSub += "　·　" + (src.is_current ? "本机现场评测" : "历史产物（非本机最新）");
      if (src.generated_at) accSub += "　·　" + src.generated_at;
    }
    $("ovAccuracySub").textContent = accSub;
    $("ovEngine").textContent = eng.ok ? ("正常 · " + eng.version) : "未就绪";
    $("ovEngineSub").textContent = eng.path || "未找到 rose_engine";
    $("techDocState").textContent = st.technical_dashboard && st.technical_dashboard.exists ? "可用（点击“打开技术文档仪表盘”）" : "未找到（仅源码仓库 artifacts 中提供）";
    $("datasetPath").value = st.dataset_root || $("datasetPath").value || "";
    let hint = "";
    if (!ds || !ds.valid) hint = "下一步：请先打开“1. 导入数据集”，导入包含 Original_Rose_leaf_Disease_Dataset 的目录或 ZIP。";
    else if (!model.ready) hint = "下一步：模型未就绪（" + (model.error || "尚未训练") + "），请到“2. 训练与评测”点击“一键完整训练并评测”或按提示恢复权重。";
    else hint = "系统已就绪：可直接做“4. 单图识别”“5. 批量测试”或“6. 生成检测报告”。如需用新数据重新训练，到“2. 训练与评测”。";
    $("nextHint").textContent = hint;
    const modelReady = !!(model && model.ready);
    ["btnPredictFile", "btnPredictSample"].forEach(function(id){
      const el = $(id);
      if (el) { el.disabled = !modelReady; el.title = modelReady ? "" : (model.error || "模型未就绪"); }
    });
    applyJob(st.job || st.current_job);
    await loadSamples();
  } catch (e){
    $("pillEngine").textContent = "连接失败：" + e.message;
    $("pillEngine").className = "pill err";
  }
}

async function loadResults(){
  try{
    const data = await apiGet("/api/results");
    const r = data.results || {};
    renderResults(r);
    renderBatch(r.predict_batch);
    renderReports(r.reports || []);
    if (r.dataset) { $("datasetResult").innerHTML = renderDataset(r.dataset); }
  } catch (e){
    $("resultsArea").innerHTML = '<p class="bad">读取结果失败：' + esc(e.message) + '</p>';
  }
}

function renderDataset(ds){
  if (!ds) return "";
  if (!ds.valid) return '<div class="card" style="background:#fff7ed"><b>⚠ 数据集无效：</b>' + esc(ds.error || "未找到 Original_Rose_leaf_Disease_Dataset") + '</div>';
  let rows = "";
  Object.keys(ds.class_counts || {}).sort().forEach(function(k){
    rows += "<tr><td>" + esc(k) + "</td><td class='num'>" + esc(ds.class_counts[k]) + "</td></tr>";
  });
  return '<div class="card" style="background:#f0fdf4"><b>✅ 数据集已导入：</b>' + esc(ds.path) +
    '<p>找到原始数据集目录：<code>' + esc(ds.original_root) + '</code></p>' +
    '<p>原始图片总数：<b>' + esc(ds.total_images_all) + '</b> 张（Train/Test 内：' + esc(ds.total_images) + ' 张）</p>' +
    '<table><tr><th>目录（Train/Test 子目录）</th><th class="num">图片数</th></tr>' + rows + '</table>' +
    '<p class="muted">注：只使用 Original_Rose_leaf_Disease_Dataset；Precessed/Augmented 不参与训练。</p></div>';
}

function renderResults(r){
  let h = "";
  const exp1 = r.exp1;
  if (exp1 && exp1.tracks && exp1.tracks.length){
    h += "<h3>① 不同特征方案识别效果对比（测试集 TEST 共 " + esc(exp1.tracks[0].total) + " 张）</h3>";
    h += "<table><tr><th>特征方案</th><th>维度</th><th class='num'>正确/总数</th><th class='num'>准确率</th><th class='num'>宏平均召回率</th><th>相对传统特征</th></tr>";
    const base = exp1.tracks[0].correct / exp1.tracks[0].total;
    exp1.tracks.forEach(function(t){
      const delta = (t.accuracy - base) * 100;
      const deltaText = t.track === exp1.tracks[0].track ? "基线" : (delta >= 0 ? "+" : "") + delta.toFixed(2) + " 个百分点";
      const w = Math.max(2, Math.min(100, t.accuracy * 100));
      h += "<tr><td><b>" + esc(t.label || t.track) + "</b><br><span class='muted'>" + esc(t.track) + "</span></td><td class='num'>" + esc(t.feat_dim) + "</td><td class='num'>" + esc(t.correct) + "/" + esc(t.total) + "</td><td class='num'><b>" + pct(t.accuracy) + "</b><div class='bar'><span style='width:" + w + "%'></span></div></td><td class='num'>" + num(t.macro_recall, 4) + "</td><td>" + esc(deltaText) + "</td></tr>";
    });
    h += "</table>";
    if (exp1.flip_counts){
      const fc = exp1.flip_counts;
      h += "<p class='muted'>相对传统特征：原来错、深度对 " + esc(fc.trad_wrong_deep_right) + " 张；原来对、深度错 " + esc(fc.trad_right_deep_wrong) + " 张；两者都对 " + esc(fc.both_right) + " 张；两者都错 " + esc(fc.both_wrong) + " 张。</p>";
    }
  } else {
    h += "<p class='warn'>尚未找到实验一结果。请到“2. 训练与评测”运行实验一（或一键完整训练）。</p>";
  }
  const exp2 = r.exp2;
  if (exp2 && exp2.bench){
    const b = exp2.bench; const lin = b.main_experiment.linear; const bt = b.main_experiment.balltree;
    h += "<h3>② 检索方式性能对比（C11 引擎，K=" + esc(b.k) + "，β=" + esc(b.beta) + "，叶容量 " + esc(b.leaf_size) + "）</h3>";
    h += "<table><tr><th>指标</th><th class='num'>线性扫描 + 大根堆</th><th class='num'>度量球树 + 大根堆</th><th>说明</th></tr>";
    h += "<tr><td>中位数耗时</td><td class='num'>" + num(lin.median_ms, 3) + " ms</td><td class='num'><b>" + num(bt.median_ms, 3) + " ms</b></td><td>球树快 <b>" + num(lin.median_ms / bt.median_ms, 2) + "×</b></td></tr>";
    h += "<tr><td>平均距离计算次数 / 查询</td><td class='num'>" + num(lin.avg_dist_calcs, 0) + "</td><td class='num'>" + num(bt.avg_dist_calcs, 2) + "</td><td>减少 <b>" + num(lin.avg_dist_calcs / bt.avg_dist_calcs, 2) + "×</b></td></tr>";
    h += "<tr><td>整棵剪枝率</td><td class='num'>0%</td><td class='num'>" + pct(bt.prune_rate) + "</td><td>访问结点 " + esc(bt.nodes_visited) + "，整棵剪枝 " + esc(bt.nodes_pruned) + "</td></tr>";
    h += "<tr><td>等价门禁（490 张 TEST，三种模式）</td><td colspan='2' class='num'>" + (b.equivalence_gate && b.equivalence_gate.passed ? "<span class='ok'>PASS（0 差异，max_distance_diff=" + esc(b.equivalence_gate.max_distance_diff) + "）</span>" : "<span class='bad'>未通过</span>") + "</td><td>预测类别、Top-K、距离完全一致</td></tr>";
    h += "</table>";
  }
  if (r.model && r.model.ready){
    h += "<h3>③ 当前模型</h3><table>";
    h += "<tr><th>项目</th><th>实测值</th></tr>";
    h += "<tr><td>最优轮次</td><td>" + esc(r.model.best_epoch) + "</td></tr>";
    h += "<tr><td>验证集（VAL）准确率</td><td>" + pct(r.model.best_val_acc) + "</td></tr>";
    h += "<tr><td>参数量</td><td>" + esc(r.model.num_params_total) + "</td></tr>";
    h += "<tr><td>训练/验证/测试排除</td><td>" + esc(r.model.train_rows) + " / " + esc(r.model.val_rows) + " / " + esc(r.model.test_rows_excluded_from_training) + "</td></tr>";
    h += "</table>";
  }
  if (r.avx2_opt_in){
    const a = r.avx2_opt_in;
    h += "<h3>④ 可选 AVX2 加速核（仅显式编译开启，默认不启用）</h3><p class='muted'>" + esc(a.conclusion || "") + "</p>";
  }
  $("resultsArea").innerHTML = h || "<p class='lead'>暂无对比结果。</p>";
}

function renderBatch(b){
  if (!b || !b.summary){ $("batchResult").innerHTML = "<p class='warn'>尚未找到批量测试结果。请点击上方“开始批量测试”。</p>"; return; }
  const s = b.summary;
  let h = "<div class='grid'>";
  h += "<div class='stat'><div class='k'>测试集总数</div><div class='v'>" + esc(s.total) + "</div></div>";
  h += "<div class='stat'><div class='k'>识别正确</div><div class='v'>" + esc(s.correct) + "</div></div>";
  h += "<div class='stat'><div class='k'>准确率</div><div class='v'>" + pct(s.accuracy) + "</div></div>";
  h += "<div class='stat'><div class='k'>K / β / 检索方式</div><div class='v'>" + esc(s.k) + " / " + esc(s.beta) + " / " + esc(s.mode) + "</div></div>";
  h += "</div>";
  h += "<h3>分类明细（每一类的正确率）</h3><table><tr><th>类别</th><th class='num'>测试张数</th><th class='num'>正确张数</th><th class='num'>召回率</th></tr>";
  (s.row_totals || []).forEach(function(n, i){
    const rec = (s.per_class_recall || [])[i];
    h += "<tr><td>" + esc(CLASS_ZH[i] || ("类别 " + i)) + "</td><td class='num'>" + esc(n) + "</td><td class='num'>" + esc(Math.round((rec || 0) * n)) + "</td><td class='num'>" + pct(rec) + "</td></tr>";
  });
  h += "</table>";
  h += "<h3>5×5 混淆矩阵（行=真实类别，列=预测类别）</h3><table class='cm'><tr><th>真实 ↓ / 预测 →</th>";
  CLASS_ZH.forEach(function(c){ h += "<th>" + esc(c) + "</th>"; });
  h += "</tr>";
  (s.confusion_matrix || []).forEach(function(row, ri){
    h += "<tr><th>" + esc(CLASS_ZH[ri] || ri) + "</th>";
    row.forEach(function(v, ci){
      const cls = ri === ci ? "diag" : (v > 0 ? "err" : "");
      h += "<td class='" + cls + "'>" + esc(v) + "</td>";
    });
    h += "</tr>";
  });
  h += "</table>";
  if (b.misclassified && b.misclassified.length){
    h += "<h3>被误判的图片（共 " + b.misclassified.length + " 张，建议人工复核）</h3><table><tr><th>编号</th><th>真实类别</th><th>预测类别</th><th>Top-1 距离</th></tr>";
    b.misclassified.forEach(function(m){
      h += "<tr><td>" + esc(m.display_id || m.sample_id) + "</td><td>" + esc(m.true_label_zh || CLASS_ZH[m.true_label]) + "</td><td class='bad'>" + esc(m.pred_label_zh || CLASS_ZH[m.pred_label]) + "</td><td class='num'>" + num(m.top1_dist, 6) + "</td></tr>";
    });
    h += "</table>";
  } else {
    h += "<p class='ok'>没有被误判的图片。</p>";
  }
  if (b.online_offline){
    const oo = b.online_offline;
    h += "<p class='muted'>在线/离线一致性抽检：" + esc(oo.samples_checked) + " 张，最大特征误差 " + esc(oo.max_feature_max_abs_diff) + "，Top-K 全部一致=" + esc(oo.all_topk_match) + "，预测全部一致=" + esc(oo.all_pred_match) + "</p>";
  }
  $("batchResult").innerHTML = h;
}

function renderReports(list){
  if (!list || !list.length){ $("reportList").innerHTML = "<p class='lead'>还没有生成过检测报告。点击上方按钮即可生成。</p>"; return; }
  let h = "<h3>已生成的检测报告</h3><table><tr><th>文件名</th><th class='num'>大小</th><th>生成时间</th><th>操作</th></tr>";
  list.forEach(function(rep){
    h += "<tr><td>" + esc(rep.name) + "</td><td class='num'>" + esc(rep.bytes) + " 字节</td><td>" + esc(rep.modified) + "</td><td><a class='btn secondary' target='_blank' href='/api/report/download?name=" + encodeURIComponent(rep.name) + "'>📄 打开报告</a></td></tr>";
  });
  h += "</table>";
  $("reportList").innerHTML = h;
}

function applyJob(job){
  if (!job) return;
  currentJob = job;
  const state = job.state || "idle";
  const pill = $("pillJob");
  pill.textContent = "任务：" + ({idle:"空闲", running:"运行中", success:"已完成", failed:"失败", cancelled:"已取消"}[state] || state);
  pill.className = "pill " + (state === "running" ? "warn" : (state === "success" ? "ok" : (state === "failed" ? "err" : "")));
  $("dockTitle").textContent = state === "idle" ? "当前任务：空闲" : ("当前任务：" + (job.label || job.task || "") + "（" + ({running:"运行中", success:"已完成", failed:"失败", cancelled:"已取消"}[state] || state) + "）");
  $("btnCancel").disabled = state !== "running";
  const steps = job.steps || [];
  $("dockSteps").innerHTML = steps.map(function(s){
    return "<span class='stepchip " + esc(s.status || "pending") + "'>" + esc(s.name) + (s.status === "success" ? " ✔" : s.status === "failed" ? " ✘" : s.status === "running" ? " …" : "") + "</span>";
  }).join("");
  const logs = job.logs || [];
  const text = logs.length ? logs.join("\n") : "（等待任务…）";
  if (state === "running" || text !== lastLogSig){
    $("jobLog").textContent = text;
    $("systemLog").textContent = text;
    lastLogSig = text;
    $("jobLog").scrollTop = $("jobLog").scrollHeight;
  }
  const rtBlocked = currentStatus && currentStatus.runtime_ready === false;
  document.querySelectorAll("button.btn").forEach(function(b){
    const oc = b.getAttribute("onclick") || "";
    const mutating = oc.indexOf("startJob(") === 0 || ["btnImportPath","btnUploadZip","btnPredictFile","btnPredictSample","btnGenerateReport"].indexOf(b.id) >= 0;
    const modelBlocked = (b.id === "btnPredictFile" || b.id === "btnPredictSample") && currentStatus && currentStatus.model && !currentStatus.model.ready;
    // 完整功能（识别/训练/评测）依赖 torch 等重依赖；缺失时这些任务按钮禁用。
    const needsRuntime = oc.indexOf("startJob('") === 0 && !/startJob\('(selfcheck|generate_report)'/.test(oc);
    const rtDisable = rtBlocked && needsRuntime;
    b.disabled = (state === "running" && mutating) || !!modelBlocked || !!rtDisable;
    if (rtDisable) { b.title = "缺少运行依赖：" + ((currentStatus.runtime_missing || []).join("、")) + "（见 7.1 运行环境预检）"; }
  });
  if (job.result && job.result.report && state === "success"){
    $("reportStatus").innerHTML = "<div class='card' style='background:#f0fdf4'><b>✅ 检测报告已生成：</b> <a target='_blank' class='btn secondary' href='" + esc(job.result.report.url) + "'>📄 打开检测报告</a></div>";
  }
}

async function pollJob(){
  try{
    const data = await apiGet("/api/job");
    applyJob(data.job);
    const st = data.job && data.job.state;
    if (st === "running"){ pollTimer = setTimeout(pollJob, 800); }
    else {
      pollTimer = null;
      await refreshStatus();
      await loadResults();
    }
  } catch (e){
    pollTimer = setTimeout(pollJob, 2000);
  }
}

async function startJob(task, params){
  try{
    const data = await apiPost("/api/job/start", {task:task, params:params || {}});
    applyJob(data.job);
    if (pollTimer) clearTimeout(pollTimer);
    pollTimer = setTimeout(pollJob, 500);
  } catch (e){
    alert("无法开始任务：" + e.message);
  }
}
async function cancelJob(){ try{ await apiPost("/api/job/cancel", {}); }catch(e){ alert(e.message); } }

function readTrainOptions(){
  return {
    device: $("optDevice").value,
    train_mode: $("optMode").value,
    epochs_warmup: parseInt($("optWarmup").value || "5", 10),
    epochs_finetune: parseInt($("optFinetune").value || "25", 10)
  };
}

async function importDatasetPath(){
  try{
    $("datasetImportResult").innerHTML = "<p>正在检查并导入数据集…</p>";
    const data = await apiPost("/api/dataset/import", {path: $("datasetPath").value});
    $("datasetImportResult").innerHTML = "<p class='ok'>✅ 数据集导入成功。</p>";
    $("datasetResult").innerHTML = renderDataset(data.dataset);
    await refreshStatus();
  } catch(e){
    $("datasetImportResult").innerHTML = "<p class='bad'>❌ 导入失败：" + esc(e.message) + "</p>";
  }
}

async function uploadDatasetZip(){
  const f = $("datasetZip").files[0];
  if (!f){ alert("请先选择 ZIP 文件"); return; }
  try{
    $("datasetImportResult").innerHTML = "<p>正在上传并解压 " + esc(f.name) + "（" + esc(f.size) + " 字节），请稍候…</p>";
    const r = await fetch("/api/dataset/upload?filename=" + encodeURIComponent(f.name), {method:"POST", headers:{"Content-Type":"application/zip"}, body:f});
    const data = await r.json();
    if (!r.ok || data.ok === false) throw new Error(data.error || ("HTTP " + r.status));
    $("datasetImportResult").innerHTML = "<p class='ok'>✅ ZIP 上传并导入成功。</p>";
    $("datasetResult").innerHTML = renderDataset(data.dataset);
    await refreshStatus();
  } catch(e){
    $("datasetImportResult").innerHTML = "<p class='bad'>❌ 上传/导入失败：" + esc(e.message) + "</p>";
  }
}

async function loadSamples(){
  try{
    const data = await apiGet("/api/samples");
    const sel = $("sampleSelect");
    if (!data.samples || !data.samples.length){ sel.innerHTML = "<option value=''>（没有可用测试样本）</option>"; return; }
    const cur = sel.value;
    sel.innerHTML = data.samples.map(function(s){
      return "<option value='" + esc(s.sample_id) + "'>" + esc(s.display_id) + " · " + esc(s.label_zh) + " · " + esc(s.file_name) + "</option>";
    }).join("");
    if (cur) sel.value = cur;
  } catch(e){ /* ignore */ }
}

function renderPrediction(res){
  if (!res) return;
  let h = "<div class='card' style='background:#f0fdf4'>";
  h += "<div class='split'>";
  if (res.image_data_url){ h += "<div class='left'><img class='preview' src='" + res.image_data_url + "' alt='输入图片'></div>"; }
  h += "<div class='right'>";
  h += "<div class='k muted'>识别结果</div><div class='big-result'>" + esc(res.pred_label) + " · " + esc(res.pred_zh) + "</div>";
  if (res.rejected){
    h += "<p class='bad'>⚠ 无法判定（疑似非玫瑰叶或超出已知病害范围）：" + esc(res.reject_reason || "") + "</p>";
  }
  if (res.confidence_pct !== null && res.confidence_pct !== undefined){
    h += "<p>置信度：<b>" + esc(res.confidence_pct) + "%</b>（基于近邻距离的相对置信度，非概率）</p>";
  }
  h += "<p>英文类别：<b>" + esc(res.pred_en) + "</b>　|　K=" + esc(res.k_used) + "，β=" + esc(res.beta) + "，叶容量=" + esc(res.leaf_size) + "</p>";
  if (res.closed_set_note){ h += "<p class='muted'>" + esc(res.closed_set_note) + "</p>"; }
  if (res.compare_equivalence){ h += "<p>线性扫描 vs 球树等价核验：<span class='ok'>" + esc(res.compare_equivalence) + "</span></p>"; }
  h += "<h3>五类得分与票数</h3><table><tr><th>类别</th><th class='num'>得分</th><th class='num'>票数</th></tr>";
  (res.scores || []).forEach(function(sc, i){
    h += "<tr"+ (i === res.pred_label ? " style='background:#dcfce7'" : "") + "><td>" + esc(CLASS_ZH[i]) + "</td><td class='num'>" + num(sc, 4) + "</td><td class='num'>" + esc((res.votes || [])[i]) + "</td></tr>";
  });
  h += "</table>";
  h += "<h3>最相似的训练样本（Top-3）</h3><table><tr><th>排名</th><th>样本编号</th><th>类别</th><th class='num'>距离</th></tr>";
  (res.neighbors || []).slice(0, 3).forEach(function(n){
    h += "<tr><td>" + esc(n.rank) + "</td><td>" + esc(n.sample_id) + "</td><td>" + esc(n.label_zh) + "</td><td class='num'>" + num(n.dist, 6) + "</td></tr>";
  });
  h += "</table>";
  if (res.ops){ h += "<p class='muted'>球树访问结点 " + esc(res.ops.nodes_visited) + "，整棵剪枝 " + esc(res.ops.nodes_pruned) + "，距离计算 " + esc(res.ops.dist_calcs) + " 次。</p>"; }
  if (res.figure_url){ h += "<p><a class='btn secondary' target='_blank' href='" + esc(res.figure_url) + "'>🖼 打开预测说明图</a></p>"; }
  h += "</div></div></div>";
  $("predictResult").innerHTML = h;
}

async function predictUploadedFile(){
  const f = $("predictFile").files[0];
  if (!f){ alert("请先选择一张玫瑰花叶图片"); return; }
  const t0 = Date.now();
  const tick = setInterval(function(){
    $("predictResult").innerHTML = "<p>正在识别，请稍候（约 5–10 秒，已用 " + Math.round((Date.now()-t0)/1000) + " 秒）…</p>";
  }, 500);
  $("predictResult").innerHTML = "<p>正在识别，请稍候（约 5–10 秒）…</p>";
  try{
    const dev = (readTrainOptions().device || "auto");
    const r = await fetch("/api/predict_image?filename=" + encodeURIComponent(f.name) + "&device=" + encodeURIComponent(dev), {method:"POST", headers:{"Content-Type":"application/octet-stream"}, body:f});
    const data = await r.json();
    if (!r.ok || data.ok === false) throw new Error(data.error || ("HTTP " + r.status));
    clearInterval(tick);
    renderPrediction(data.prediction);
  } catch(e){
    clearInterval(tick);
    $("predictResult").innerHTML = "<p class='bad'>❌ 识别失败：" + esc(e.message) + "</p>";
  }
}

async function predictSample(){
  const sid = $("sampleSelect").value;
  if (!sid){ alert("请先在下拉框中选择一张测试集样本"); return; }
  const t0 = Date.now();
  const tick = setInterval(function(){
    $("predictResult").innerHTML = "<p>正在识别选中的测试集样本 sample_id=" + esc(sid) + "，已用 " + Math.round((Date.now()-t0)/1000) + " 秒…</p>";
  }, 500);
  $("predictResult").innerHTML = "<p>正在识别选中的测试集样本 sample_id=" + esc(sid) + "，请稍候…</p>";
  try{
    const data = await apiPost("/api/predict_sample", {sample_id: parseInt(sid, 10), device: readTrainOptions().device});
    clearInterval(tick);
    renderPrediction(data.prediction);
  } catch(e){
    clearInterval(tick);
    $("predictResult").innerHTML = "<p class='bad'>❌ 识别失败：" + esc(e.message) + "</p>";
  }
}

async function quickGenerateReport(){
  $("reportStatus").innerHTML = "<p>正在生成检测报告…</p>";
  try{
    const data = await apiPost("/api/report/generate", {});
    $("reportStatus").innerHTML = "<div class='card' style='background:#f0fdf4'><b>✅ 检测报告已生成：</b> " + esc(data.report.name) + "（" + esc(data.report.bytes) + " 字节） <a target='_blank' class='btn secondary' href='" + esc(data.report.url) + "'>📄 打开检测报告</a></div>";
    await loadResults();
    showTab("report");
  } catch(e){
    $("reportStatus").innerHTML = "<p class='bad'>❌ 生成失败：" + esc(e.message) + "</p>";
  }
}

function openTechnicalDoc(){
  if (currentStatus && currentStatus.technical_dashboard && !currentStatus.technical_dashboard.exists){ alert("未找到技术文档仪表盘（仅源码仓库 artifacts 中提供）。"); return; }
  window.open("/api/technical_doc", "_blank");
}

function copyCmd(id){
  const el = $(id);
  if (!el) return;
  const t = el.textContent || "";
  if (navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(t).then(function(){ alert("已复制命令，可直接粘贴执行：\n" + t); }, function(){ alert("复制失败，请手动选择文本复制：\n" + t); });
  } else { alert("请手动选择文本复制：\n" + t); }
}
function renderPreflight(p){
  if (!p){ $("preflightArea").innerHTML = "<p class='lead'>暂无预检结果。</p>"; return; }
  let h = "<p>档位 <b>" + esc(p.profile) + "</b>　平台 <b>" + esc(p.platform) + "</b>　生成时间 " + esc(p.generated_at) + "</p>";
  if (p.ok){ h += "<p class='ok'>✅ 必需项全部就绪，可以正常使用系统。</p>"; }
  else {
    const miss = p.missing_required || [];
    h += "<p class='bad'>❌ 缺失必需项：" + esc(miss.join("、")) + "。系统已阻止启动/继续使用，请先按下面的命令补齐。</p>";
  }
  h += "<table><tr><th>检查项</th><th>级别</th><th>状态</th><th>说明</th></tr>";
  (p.checks || []).forEach(function(c){
    const cls = c.status === "ok" ? "ok" : (c.status === "warn" ? "warn" : "bad");
    h += "<tr><td>" + esc(c.name) + "</td><td>" + (c.required ? "必需" : "建议") + "</td><td class='" + cls + "'>" + esc(c.status) + "</td><td>" + esc(c.detail) + "</td></tr>";
  });
  h += "</table>";
  const cmds = [];
  (p.checks || []).forEach(function(c){ (c.commands || []).forEach(function(x){ if (cmds.indexOf(x) < 0) cmds.push(x); }); });
  if (cmds.length){
    h += "<h3>缺失项的安装命令（点击“复制”后粘贴执行）</h3>";
    cmds.forEach(function(x, i){
      h += "<pre class='code' id='pfcmd" + i + "'>" + esc(x) + "</pre><button class='btn secondary' onclick=\"copyCmd('pfcmd" + i + "')\">📋 复制命令</button>";
    });
  } else {
    h += "<p class='muted'>所有检查项均已通过，无需安装。</p>";
  }
  $("preflightArea").innerHTML = h;
}
async function runPreflight(refresh){
  try{
    const d = await apiGet("/api/preflight" + (refresh ? "?refresh=1" : ""));
    renderPreflight(d.preflight);
  } catch(e){
    $("preflightArea").innerHTML = "<p class='bad'>读取预检结果失败：" + esc(e.message) + "</p>";
  }
}
async function loadUploads(){
  try{
    const d = await apiGet("/api/uploads");
    const u = d.uploads || {};
    $("uploadsArea").innerHTML = "<p>上传目录：<code>" + esc(u.path) + "</code></p>" +
      "<p>占用 <b>" + esc(u.mb) + " MB</b>（" + esc(u.files) + " 个文件，" + esc(u.dirs) + " 个子目录）</p>";
  } catch(e){
    $("uploadsArea").innerHTML = "<p class='bad'>读取失败：" + esc(e.message) + "</p>";
  }
}
async function cleanUploads(){
  if (!confirm("确认清理上传目录？当前正在使用的数据集会保留，其它上传副本会被删除。")) return;
  try{
    const d = await apiPost("/api/uploads/clean", {});
    $("uploadsArea").innerHTML = "<p class='ok'>✅ 已清理 " + esc(d.cleanup.removed) + " 项，剩余占用 <b>" + esc(d.uploads.mb) + " MB</b></p>";
  } catch(e){
    $("uploadsArea").innerHTML = "<p class='bad'>清理失败：" + esc(e.message) + "</p>";
  }
}
async function refreshAll(){ await refreshStatus(); await loadResults(); await runPreflight(false); await loadUploads(); }

window.addEventListener("DOMContentLoaded", function(){
  refreshAll();
  setInterval(function(){ if (!pollTimer) refreshStatus(); }, 5000);
});
</script>
</body>
</html>
'''


def build_html() -> str:
    return CONSOLE_HTML
