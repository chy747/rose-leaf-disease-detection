# 04 · 可视化 / 报告、测试、基准与工程化 研究调研

- 角色：Supervisor–Worker–Critic 编排中的研究 Worker（方向：可视化/报告、测试、基准与工程化）
- 工作仓库：`C:\Users\13998\OneDrive\Desktop\123`
- 调研日期：2026-12-29（Asia/Shanghai）
- 唯一写入文件：`docs/research/04_visualization_testing_engineering.md`（未修改任何源码、测试、artifacts 或其它文档；所有验证均为只读，或仅写入系统临时目录）
- 联网方式：本会话 `web_search` 不可用；全部检索均通过 `web_fetch` 对 `https://search.brave.com/search?q=...` 进行真实抓取，一手来源均用 `web_fetch` 真实抓取并记录完整 URL 与 HTTP 状态。

---

## 0. 结论摘要（先把答案放前面）

1. **仪表盘现状**：`artifacts/report/dashboard.html` 为 11,371,469 bytes、SHA-256 `f7865a86563829d8a38d4d00d4c28bea92fb21fc70d035e704e50be472b84ed5`，10 个 `<section>`、10 个导航项、33 张 `data:image/...;base64,` 图（8 张 PNG + 25 张 JPEG 缩略图）、67 张表、18 个 `<details>`、14 处 `（未提供）`，`http://`/`https://` 出现 0 次、`<link` 0 个、`<script src=` 0 个、内联 `<script>` 1 个，无 BOM/无 CRLF。与 `artifacts/logs/build_report.log` 完全一致。
2. **是否已展示 `channels_last_probe.json` 与“优化前后 bench 对照”**：**否（结构化展示层面）**。`rose_detect/report.py::collect_report_data` 第 618–620 行只读取 `optimization/leaf_size_sweep.json` 与 `optimization/tta_ensemble_probe.json`；`_render_acceptance` 第 3244–3259 行的 9.2 节只渲染这两个 JSON；`file_index`（79 项）的优化产物循环第 819–825 行也只加入这两个文件。`channels_last` 与 `bench_before_distance_unroll` 在整份 HTML 中分别出现 12 次/5 次（其中精确串 `channels_last_probe` 5 次），且**全部位于嵌入的 `docs/OPTIMIZATION_REPORT.md` 的 `<pre>` 纯文本块内**（`<pre>` 之外 0 次）；全精度数值 `99.06454999872949`、`591.1429999992251` 在 HTML 中出现 0 次。
3. **成品系统 / 隔离构建章节**：**当前没有**。dashboard.html 中 `成品`、`隔离构建`、`独立构建`、`打包`、`可执行` 均为 0 次，仅 `部署` 2 次（都在嵌入的 `docs/OPTIMIZATION_REPORT.md` 文字中）。建议在 §9 内新增 **9.4 成品系统与隔离构建** 小节（而不是新增第 11 个顶级 section，避免破坏“10 个章节”的测试与文档口径）。
4. **最重要候选改进（按优先级）**：
   - **C1**：在 §9.2 渲染 `channels_last_probe.json`（含 99.06454999872949 vs 101.39365000213729 ms、4.471500000363449 vs 4.398850000143284 ms、最大绝对差 2.9802322387695312e-08、结论 `channels_last_faster_on_both_batch_sizes=false`）并加入 `file_index` 与测试断言。
   - **C2**：新增“优化前后 bench 对照”结构化表（`bench_before_distance_unroll.json` → `exp2/bench.json`：Linear 591.1429999992251 → 425.13920000195503 ms，BallTree 92.35830000042915 → 47.2774999961257 ms，加速比 6.400540070534844× → 8.992421342854305×，确定性计数器逐项不变）并加入测试断言。
   - **C3**：把 `docs/CRITIC_REPORT_OPTIMIZATION.md` 纳入 §9.3 嵌入与 `file_index`（目前遗漏），并新增“内嵌文档反转义后与磁盘逐字相等”的测试。
   - **C4**：§9 新增“9.4 成品系统与隔离构建”，渲染 CLI 入口/9 子命令、`build/rose_engine.exe` 实时字节数+SHA-256、构建脚本与编译选项、Python 依赖、Python→C11 进程隔离契约。
   - **C5**：新增只读诊断测试文件 `tests/test_artifacts_integrity.py`：58 个归档 JSON 全部可解析（实测 0.0097 s）、dashboard 与 `build_report.log` 的 bytes/sha256 一致、内嵌文档与磁盘一致、CLI `--help`/`--version`/`predict-one --help`。
5. **不建议**：不引入 Gradio/Streamlit/FastAPI 作为交付主入口；不把主图换成 Plotly；不用 pytest-benchmark/Google Benchmark 替代现有 C11 原生计时；不把 Hypothesis 加入必跑测试链；不新增第 11 个顶级 section；不用 `assert()` 替代现有 C11 `TestCtx/t_record` 框架。详见第 6 节。

---

## 1. 检索记录（Brave Search，真实联网 `web_fetch`）

### 1.1 检索方式与总览

- 使用的命令：`web_fetch`（工具），URL 为 `https://search.brave.com/search?q=<URL 编码查询>`。
- 共 6 组查询，7 次抓取（第 1 组因确认结果稳定性重复抓取 1 次），**全部返回 HTTP 200**。
- 结果页中 Brave 将普通结果封装为 `/go/v1/<不透明 token>` 的相对跳转链接；下表如实记录页面给出的完整链接。另抽样回放其中一个 `/go/v1/...` 链接，返回 HTTP 200 但页面显示 “This link could not be opened - It may have expired.”，说明该跳转与搜索会话绑定，不能离线复用；真正的一手来源以第 2 节可直接访问的官方 URL 为准。
- Brave 页面里的 “AI-generated answer” 仅用于确认检索方向，**不作为事实依据**；所有结论均来自一手来源原文与本地实测。

### 1.2 查询 1：`Gradio vs Streamlit vs FastAPI ML demo comparison`

- 完整 Brave URL：`https://search.brave.com/search?q=Gradio%20vs%20Streamlit%20vs%20FastAPI%20ML%20demo%20comparison`
- HTTP 状态：**200**
- 前 3 条结果（按页面顺序）：
  1. **Gradio vs Streamlit vs FastAPI: Which to Use for Your ML App — Oryvo AI Blog**
     - 展示 URL：`https://blogs.oryvoai.com › gradio vs streamlit vs fastapi: which to use for your ml app`
     - 链接：`https://search.brave.com/go/v1/AUCGNQCcH5KKazLJXAG2qHEn3S2Kjt9v8xTsOvMXgOto1-CtN-xe5eylFwAEb8En8Dt4mRXzBV2w7PP3OVEHwFl90H0sqcaYHpflkmwm0cbLurMiiM9A6i18k37_DYFhVI64RJxm2BB_2Gkce6LWQSXtlMWngFPRJWlrJwZD_UugvV8f-Me4oGNR1rpBhNElrY6zjqj4DHS25DE0KRtUCQqGaFox8KzNgol-kBIIB8DAkfey_wU`
  2. **Streamlit vs Gradio in 2026: Ship a Data App in an Afternoon**
     - 展示 URL：`https://alijabbary.com › home › blog › streamlit vs gradio in 2026: ship a data app in an afternoon`
     - 链接：`https://search.brave.com/go/v1/AUCGNQCcH5KKazLJXAG2qHEn3S2Kjt9v8xTsOvMXgd9MAztYpUoJXh9YXi5HovXK1Qq-RzF46FIWTBHrMSHVLp4slS3SM5EiFQbjHeaGR02XPneYtwkLYQTmiYvi4MJ-V6W5abtXZfmVEvp3Su6-3dMzX8NlDrshSlFFL_KVQSRLV4UXoMG-MgdOJr6K3pxGt-POsBLCJ1uKqz_jUdMwTsfrm5lr_AE`
  3. **Gradio or streamlit for prototyping and why?**（Discussions 区块首条，r/LocalLLaMA）
     - 链接：`https://www.reddit.com/r/LocalLLaMA/comments/180kvsx/gradio_or_streamlit_for_prototyping_and_why/`

### 1.3 查询 2：`Plotly vs matplotlib static report performance`

- 完整 Brave URL：`https://search.brave.com/search?q=Plotly%20vs%20matplotlib%20static%20report%20performance`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **Plotly vs Matplotlib: Python Data Visualization Performance and Feature Analysis | Markaicode**
     - 展示 URL：`https://markaicode.com › home › vs comparisons › plotly vs matplotlib: python data visualization performance and feature analysis`
     - 链接：`https://search.brave.com/go/v1/Acdr1b5S0a2HazLJXAERiG8fB9QwHemtb0TYOPkBgHE4YoNGUbWrHBB-tuqdWy6lSHKwT03j77554CTyqtZ8KA--sdsW4BtnnUgrYiVjf1Pg95qImMzLUqMHMzi-f9ktvmDCJS-yXDh0QmZU2WQHBjOgmJmPN2U2kB_Uriw9epHk0hZMTay118A4YD0cKWfMysZsmR8Y9j3BJKi9NInHySkK`
  2. **kindatechnical() - Plotly vs Matplotlib vs Seaborn Comparison Guide**
     - 展示 URL：`https://kindatechnical.com › home › data visualization › plotly and interactive visualizations › plotly vs matplotlib vs seaborn comparison guide`
     - 链接：`https://search.brave.com/go/v1/Acdr1b5S0a2HazLJXAERiG8fB9QwHemtb0TYOPkBgR2xRcXnMTqV75dwfOzzXtoNpRogzwUQd1mGrxHVU48m_WP7jHceiR59CQTgZixp7zwd00xlDF5bUiq6NxF56fkKAfmFyp8uCzlyesRT9LE9ksdA8_sfW1lMa4C_a5aLGLv8l2rXxnZt7FWjRy5HszudhgEbo-QTuWZeF68PaMaoeb2scbBOuLHNRqUOlarInDic4vkDPZnDWi6wD7TIAwbr-tXciMpVZrWZfkX3FyTD749M-GFiAw`
  3. **Plotly vs Matplotlib (Python) for data science**（Discussions 区块首条，r/datascience）
     - 链接：`https://www.reddit.com/r/datascience/comments/v66j4r/plotly_vs_matplotlib_python_for_data_science/`

### 1.4 查询 3：`pytest-benchmark vs Google Benchmark python C benchmark`

- 完整 Brave URL：`https://search.brave.com/search?q=pytest-benchmark%20vs%20Google%20Benchmark%20python%20C%20benchmark`
- HTTP 状态：**200**
- 前 3 条结果（页面顺序：2 条 Web 结果 + Videos 区块首条；GitHub 仓出现在同页 “People also ask”）：
  1. **Usage - pytest-benchmark 5.3.1 documentation**
     - 展示 URL：`https://pytest-benchmark.readthedocs.io › en › latest › usage.html`
     - 链接：`https://search.brave.com/go/v1/AU_MBGwBR4NPazLJXAHbNIHi-2xGACGgi7uAla8KgFBXDYF1AujF1e3gpmJ-9Py4BS8fv3bWcZNtC3DxVSgc3oj6-DDL9IQ8xkfSrX1nI_kwI5uMgMUry0ypeb_FsXnmEuQl3LDojRtBwV6PbnFc_MPZEb05yCAh0jZtAuwjoXr6Iq5LyRRE7iy3CccviFre06CbudUrJ_2hsAVlebJbDXLwc4aAs1S6SbiduJ-RBQ`
  2. **pytest-benchmark · PyPI**
     - 展示 URL：`https://pypi.org › project › pytest-benchmark`
     - 链接：`https://search.brave.com/go/v1/AU_MBGwBR4NPazLJXAHbNIHi-2xGACGgi7uAla8KgZ3zoxU8J8-yI7v8YasKXscqiPpB0KKXD2CA9KXm43bOrSIQjkS1_i2RVtwYNpk0q1IqIb598b5aNBirDdLlzQWr2p7TWwNsto-tKBVDlD5FVtsuBc0ues0GaGNScyoDBoPjdu9X2sMH3EjjlMizCB-5Ul-_3ik7AVP_liYjBQ`
  3. **How to use Google Benchmark for C++ programs**（Videos 区块首条，YouTube）
     - 链接：`https://www.youtube.com/watch?v=9VKR8u9odrA`
  - 同页 “People also ask” 另有 GitHub 仓库：**GitHub - ionelmc/pytest-benchmark: pytest fixture for benchmarking code · GitHub**，展示 URL `https://github.com › ionelmc › pytest-benchmark`，链接 `https://search.brave.com/go/v1/AU_MBGwBR4NPazLJXAHbNIHi-2xGACGgi7uAla8Kgqec3psCxMFt6F88eUOInEWyVnm89W3Xe4jpsyBemXOXiij9cMOGKc4KtiJPK8FYxWXnBIBH9URrHkjhF999s9PLU2cJ04dxSzHsY4ycfQk1B6ZmUvy0GawWVRkqKqxX7wYWUJcelM3j9-56GLz3ubCiY5WY27M5hRuRJ5Rc7w4`

### 1.5 查询 4：`hypothesis property based testing file formats`

- 完整 Brave URL：`https://search.brave.com/search?q=hypothesis%20property%20based%20testing%20file%20formats`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **hypothesis · PyPI**
     - 展示 URL：`https://pypi.org › project › hypothesis`
     - 链接：`https://search.brave.com/go/v1/AeCnHxeBe8d6azLJXAFZHpj2lEnHu4Kma6cBF1TZgHDRfDH11jAUhE_-dV9e_bMqjZfaSn5FvxSagUOcmEg4ZpeNror6Sv_yeoyMmpD0jHYRVc-Zas8s4OM2XSkTFMF4-1U8wCuhraOj3Aiuf0RZfwCe_Tw1Fh4FanJ-G0HJzcVsQdOngaV_pcVuiCGFzdDev6jfSeQzDw`
  2. **Hypothesis: A new approach to property-based testing**（Journal of Open Source Software PDF）
     - 展示 URL：`https://joss.theoj.org › papers › 10.21105 › joss.01891.pdf`
     - 链接：`https://search.brave.com/go/v1/AeCnHxeBe8d6azLJXAFZHpj2lEnHu4Kma6cBF1TZgdrvZ7zrd4mfBgkaf-fta0jgmd6J_7W4Ilb9XaenwKV-OtlVm5tah4l6tqX2d9a_ZRZ7WM29lmDwFc-49uNC3Qtdfe7My-zlLVOHJRVgYHjX2xExTsvdRenHi0x4SvFO8tUBNdGKW3XJuykR8pv8P-UFIv5u0oh_cY_4Dxn0RJ5xV7eCFekPwZkA`
  3. **The sad state of property-based testing libraries**（Discussions 区块首条，r/programming）
     - 链接：`https://www.reddit.com/r/programming/comments/1duamq2/the_sad_state_of_propertybased_testing_libraries/`

### 1.6 查询 5：`self contained HTML report base64 images best practices`

- 完整 Brave URL：`https://search.brave.com/search?q=self%20contained%20HTML%20report%20base64%20images%20best%20practices`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **How to display Base64 images in HTML**（Stack Overflow）
     - 链接：`https://stackoverflow.com/questions/8499633/how-to-display-base64-images-in-html`
  2. **How to Embed Screenshots in JSON or HTML Reports**（Sekin）
     - 展示 URL：`https://sekin.in › home › how to embed screenshots in json or html reports`
     - 链接：`https://search.brave.com/go/v1/ASYRFqYaSS9fazLJXAE8AXa2KZ_q1qyW1EspCEBogLlF0R7HLLX8CafF70ZW9mLDVs7c3J5UAdmCTX9_K_T6hpyEErUC6eGsXXKLoCkMl3CufGrC0ecqpIygdrqE0maoR4Y4y_ntYI3GClQIiQzHdgqQOvPXm3mN0L6yJBhB-5VRbFsi331QKCHGIJx0HX19iUBq3sC03_pr1RcTvQzxuR7J0bRhmMAUG4FeHOCWj8b43tZoBw`
  3. **Embed Screenshots in JSON or HTML: Base64 vs. URLs**（CloudsPress）
     - 展示 URL：`https://cloudspress.com › home › guides › featured articles › how to embed screenshots in json or html reports`
     - 链接：`https://search.brave.com/go/v1/ASYRFqYaSS9fazLJXAE8AXa2KZ_q1qyW1EspCEBogb80uBgRIuKVCMqfWra5WMeQl8mdXLEpsQdJSI921SDII2rD4fx0YofkJECavjNK4YdoS91nVVSw59U0WpV_PgcNwDp5YwzUP3CHooXQGi2XTp2c3UP-RZ1E6WpAoI56gnZ_ey_NyLs6YrLYhGQdnk8L47WBhuujLSh4msU9CLWf6BhNFFR1NHrdfNuK7YzaGbtkqpNWFEMd0qR_mM8ZWa4I`

### 1.7 查询 6：`pytest vs unittest comparison`

- 完整 Brave URL：`https://search.brave.com/search?q=pytest%20vs%20unittest%20comparison`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **pytest vs Unittest, Which is Better? - JetBrains Guide**
     - 展示 URL：`https://jetbrains.com › guide › pytest › links › pytest-v-unittest`
     - 链接：`https://search.brave.com/go/v1/AWdpO_r_UakpazLJXAErPNvKMP2LNVp0AtaCjSr4gCi_6k_EtZotEGimUCLyIc-1MHRoOO7KzSFlK_-n0jPXXv1dKwjd-VFHq_fVB6zvkeplZVsM8VPHP6bhKQDvzmlhJ5x1zpmueZDd8c18p4MyAQG40PmB9pJEIAdkhHQXVrk8GdhTD8nPo0RfjB6gDY71Sptw5gk5LxmCdPENDVi1B1xphkt5SZzAZI7notFAOLP2BQ`
  2. **Pytest Vs Unittest - GeeksforGeeks**
     - 展示 URL：`https://geeksforgeeks.org › software testing › difference-between-pytest-and-unittest`
     - 链接：`https://search.brave.com/go/v1/AWdpO_r_UakpazLJXAErPNvKMP2LNVp0AtaCjSr4gdazqLZLzNPMadoA_1DWCpCRzXIPmqr3EC83hfT5D2cIc-OnM-N-WeJ8T4isy0PFQA2wcfaI-FfyzqVl-9I3Q-Mf8D_KaKYicgDeEbIFssVU9Rqpv2wsy4r3EoIgzgCvNVSg7QL6j42qYNxCioQkt0NwG3EmKQKQYp3527p7ny1ZyXLZmgaVMU2-QpNiNBEkKKnRNy-OMwqxRmNuXXXzJnz50pOTQlUVCBkN`
  3. **pytest vs unittest?**（Discussions 区块首条，r/django）
     - 链接：`https://www.reddit.com/r/django/comments/1f7maoe/pytest_vs_unittest/`

---

## 2. 一手来源笔记（URL / HTTP 状态 / 原文关键事实）

> 以下引文均为 `web_fetch` 返回页面中的英文原文（不改写、不翻译引用内容）；中文仅作简短解读。

### 2.1 可视化与交互：Gradio / Streamlit / FastAPI + Jinja2

#### Gradio

- URL：`https://gradio.app/` — **HTTP 200**
  - 原文：“Create web interfaces for your ML models in minutes. Deploy anywhere, share with anyone.”
  - 原文：“One command to install. A few lines of Python to launch. No Javascript, CSS, or frontend experience required.”
  - 原文：“Permanent Hosting Deploy to Hugging Face Spaces for free. Always online, auto-scaling, and shareable with a simple URL.”
  - 原文：“Share Instantly Create a public link to your machine learning demo running on your local computer in seconds.”
  - 原文代码：`$ pip install gradio`、`$ python app.py`、`Running on http://127.0.0.1:7860`。
- URL：`https://raw.githubusercontent.com/gradio-app/gradio/main/README.md` — **HTTP 200**
  - 原文：“Gradio is an open-source Python package that allows you to quickly **build** a demo or web application for your machine learning model, API, or any arbitrary Python function.”
  - 原文：“**Prerequisite**: Gradio requires [Python 3.10 or higher](https://www.python.org/downloads/).”
  - 原文：“The demo below will open in a browser on [http://localhost:7860](http://localhost:7860) if running from a file.”
  - 原文：“Gradio is licensed under the Apache License 2.0 found in the LICENSE file in the root directory of this repository.”
  - 解读：Gradio 是“Python 函数 → 本地 Web 服务”的快速 demo 框架，默认需要常驻进程与浏览器访问 `localhost:7860`；它是交互演示工具，不是可归档的单文件报告。
- 抓取备注：`https://www.gradio.app/guides/quickstart` 返回工具错误 “cross-origin redirect to https://gradio.app is not followed automatically; retry against that URL directly”；改抓 `https://gradio.app/quickstart/` 返回 **HTTP 200** 但正文为空（客户端渲染页面），故以 `https://gradio.app/` 与 raw README 为据。

#### Streamlit

- URL：`https://docs.streamlit.io/get-started/fundamentals/main-concepts` — **HTTP 200**
  - 原文：“Working with Streamlit is simple. First you sprinkle a few Streamlit commands into a normal Python script, then you run it with `streamlit run`:”
  - 原文命令：`streamlit run your_script.py [-- script args]`
  - 原文：“As soon as you run the script as shown above, a local Streamlit server will spin up and your app will open in a new tab in your default web browser. The app is your canvas, where you'll draw charts, text, widgets, tables, and more.”
  - 原文：“By default, a full-script rerun happens in two situations: - Whenever you modify your app's source code. - Whenever a user interacts with widgets in the app.”
  - 原文：“As of Streamlit version 1.10.0 and higher, Streamlit apps cannot be run from the root directory of Linux distributions.”
  - 解读：Streamlit 依赖本地 server 与浏览器；交互触发“整脚本重跑”，需要 `@st.cache_data`/fragment 控制成本。
- URL：`https://raw.githubusercontent.com/streamlit/streamlit/develop/README.md` — **HTTP 200**
  - 原文：“Streamlit is the agent-native data app framework.”
  - 原文：“Each app is plain Python, written by you or your coding agent, with no separate frontend or API layer.”
  - 原文：“Fast dashboards. Wrap a section in `@st.fragment`, and only that section reruns when people use it.”
  - 原文：“pip install streamlit”；示例 `streamlit run streamlit_app.py`。

#### FastAPI + Jinja2 / 静态 HTML

- URL：`https://fastapi.tiangolo.com/advanced/templates/` — **HTTP 200**
  - 原文：“You can use any template engine you want with FastAPI. A common choice is Jinja2, the same one used by Flask and other tools. There are utilities to configure it easily that you can use directly in your FastAPI application (provided by Starlette).”
  - 原文：“Add `jinja2` to your project:” `$ uv add jinja2`
  - 原文代码：`templates = Jinja2Templates(directory="templates")`；`return templates.TemplateResponse(request=request, name="item.html", context={"id": id})`；`app.mount("/static", StaticFiles(directory="static"), name="static")`。
  - 原文：“Before FastAPI 0.108.0, Starlette 0.29.0, the `name` was the first parameter.”
  - 解读：FastAPI 渲染 HTML 需要 Jinja2 模板 + 模板上下文；若只要静态 HTML，直接返回字符串即可（当前 `render_dashboard_html` 正是这样做的）。
- URL：`https://raw.githubusercontent.com/fastapi/fastapi/master/README.md` — **HTTP 200**
  - 原文：“FastAPI is a modern, fast (high-performance), web framework for building APIs with Python based on standard Python type hints.”
  - 原文：“FastAPI depends on Pydantic and Starlette.”
  - 原文：“`jinja2` - Required if you want to use the default template configuration.”
  - 原文：“This project is licensed under the terms of the MIT license.”
- 抓取备注：`https://fastapi.tiangolo.com/tutorial/templates/` 返回 **HTTP 404**（正确路径为 `/advanced/templates/`）。

### 2.2 图表与离线单文件 HTML：Plotly / Matplotlib / data URLs

#### Plotly

- URL：`https://plotly.com/python/static-image-export/` — **HTTP 200**
  - 原文：“Static image generation requires Kaleido version 1.0.0 or greater.”
  - 原文：“Kaleido uses Chrome for static image generation. Starting with Kaleido version 1.0.0, Chrome is not included in the package itself; instead, Kaleido looks for a compatible version of Chrome (or Chromium) already installed on the machine on which it's running.”
  - 原文：“Plotly figures have a `write_image` method to write a figure to a file. `write_image` supports PNG, JPEG, WebP, SVG, and PDF formats.”
  - 原文：“Plotly Express automatically uses WebGL for scatter-type figures with more than 1,000 data points: the default `render_mode="auto"` switches from `scatter` to `scattergl` above this threshold.”
- URL：`https://plotly.com/python/interactive-html-export/` — **HTTP 200**
  - 原文：“Any figure can be saved as an HTML file using the `write_html` method. These HTML files can be opened in any web browser to access the fully interactive figure.”
  - 原文：“By default, the resulting HTML file is a fully self-contained HTML file which can be uploaded to a web server or shared via email or other file-sharing mechanisms. The downside to this approach is that the file is very large (5Mb+) because it contains an inlined copy of the Plotly.js library required to make the figure interactive. This can be controlled via the `include_plotlyjs` argument.”
- URL：`https://raw.githubusercontent.com/plotly/plotly.py/master/README.md` — **HTTP 200**
  - 原文：“plotly.py is an interactive, open-source, and browser-based graphing library for Python”
  - 原文：“Built on top of plotly.js, plotly.py is a high-level, declarative charting library.”
  - 原文：“Static Image Export ... using the kaleido package (version 1.0 or greater). Kaleido requires Chrome or Chromium to generate images.”
- URL：`https://raw.githubusercontent.com/plotly/Kaleido/master/README.md` — **HTTP 200**（正文仅一句指针 `src/py/README.md`，无更多内容）。

#### Matplotlib

- URL：`https://matplotlib.org/stable/users/explain/figure/backends.html` — **HTTP 200**
  - 原文：“The canonical renderer for user interfaces is `Agg` which uses the Anti-Grain Geometry C++ library to make a raster (pixel) image of the figure; it is used by the `QtAgg`, `GTK4Agg`, `GTK3Agg`, `wxAgg`, `TkAgg`, and `macosx` backends.”
  - 原文：“The last, Agg, is a non-interactive backend that can only write to files. It is used on Linux, if Matplotlib cannot connect to either an X display or a Wayland display.”
  - 原文：“Raster backends generate a pixel representation of the line whose accuracy depends on a DPI setting.”
  - 原文表格：“AGG | png | raster graphics -- high quality images using the Anti-Grain Geometry engine.”
  - 原文：“To save plots using the non-interactive backends, use the `matplotlib.pyplot.savefig('filename')` method.”
- URL：`https://matplotlib.org/stable/api/backend_agg_api.html` — **HTTP 200**
  - 页面标题原文：“matplotlib.backends.backend_agg — Matplotlib 3.11.2 documentation”。
  - 备注：该页导航很长，`web_fetch` 正文在类说明前被截断，但标题与 HTTP 200 已确认。
- URL：`https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.savefig.html` — **HTTP 200**（同上，页面为 API 文档，正文被导航截断）。
- URL：`https://raw.githubusercontent.com/matplotlib/matplotlib/main/README.md` — **HTTP 200**
  - 原文：“Matplotlib is a comprehensive library for creating static, animated, and interactive visualizations in Python.”
  - 原文：“Matplotlib produces publication-quality figures in a variety of hardcopy formats and interactive environments across platforms.”
- 抓取备注：`https://raw.githubusercontent.com/matplotlib/matplotlib/main/README.rst` 返回 **HTTP 404**（该仓库现使用 `README.md`）。

#### 自包含 HTML / Base64 data URLs

- URL：`https://developer.mozilla.org/en-US/docs/Web/URI/Reference/Schemes/data` — **HTTP 200**
  - 原文：“**Data URLs**, URLs prefixed with the `data:` scheme, allow content creators to embed small files inline in documents. They were formerly known as "data URIs" until that name was retired by the WHATWG.”
  - 原文语法：`data:[<media-type>][;base64],<data>`
  - 原文：“Browsers are not required to support any particular maximum length of data. Chromium and Firefox limit `data` URLs to 512MB, and Safari (WebKit) limits them to 2048MB.”
  - 原文（Common problems → Lack of error handling）：“Invalid parameters in media, or typos when specifying `'base64'`, are ignored, but no error is provided.”
  - 原文（Common problems → Security issues）：“To mitigate such issues, top-level navigation to `data:` URLs is blocked in all modern browsers.”
  - 原文：“Data URLs are treated as unique opaque origins by modern browsers, rather than inheriting the origin of the settings object responsible for the navigation.”
- URL：`https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/uri/reference/schemes/data/index.md` — **HTTP 200**（与上述页面内容一致的 MDN 源文件；同上原文）。
- 解读：`data:` URL 是“把图像字节内嵌进单个 HTML”的标准机制；现代浏览器支持上限（512MB/2048MB）远高于当前 11.37MB 报告；base64 会带来体积膨胀，且错误不会显式报错（当前 `tests/test_report.py` 对整个 HTML 做无外链/无 `http://` 断言可部分兜底）。
- 抓取备注：`https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Data_URLs` 返回 **HTTP 404**（新路径为 `/Web/URI/Reference/Schemes/data`）。

### 2.3 测试与基准：unittest / pytest / Hypothesis / pytest-benchmark / Google Benchmark / C assert

#### unittest

- URL：`https://docs.python.org/3/library/unittest.html` — **HTTP 200**
  - 原文：“The `unittest` unit testing framework was originally inspired by JUnit and has a similar flavor as major unit testing frameworks in other languages. It supports test automation, sharing of setup and shutdown code for tests, aggregation of tests into collections, and independence of the tests from the reporting framework.”
  - 原文：“The `setUp()` and `tearDown()` methods allow you to define instructions that will be executed before and after each test method.”
  - 原文：“The final block shows a simple way to run the tests. `unittest.main()` provides a command-line interface to the test script.”
  - 原文命令行：`python -m unittest test_module.TestClass.test_method`；`python -m unittest discover`。
- URL：`https://raw.githubusercontent.com/python/cpython/main/README.rst` — **HTTP 200**
  - 原文：“This is Python version 3.16.0 alpha 3+dev”；“Copyright © 2001 Python Software Foundation. All rights reserved.”
  - 解读：unittest 属于 CPython 标准库，零额外依赖。

#### pytest

- URL：`https://docs.pytest.org/en/stable/` — **HTTP 200**
  - 原文：“The `pytest` framework makes it easy to write small, readable tests, and can scale to support complex functional testing for applications and libraries.”
  - 原文 Features 列表：“Detailed info on failing assert statements (no need to remember `self.assert*` names)”；“Auto-discovery”；“Modular fixtures”；“Can run unittest (including trial) test suites out of the box”；“Python 3.10+ or PyPy 3”；“Rich plugin architecture, with over 1300+ external plugins”。
- URL：`https://docs.pytest.org/en/stable/how-to/unittest.html` — **HTTP 200**
  - 原文：“`pytest` supports running Python `unittest`-based tests out of the box. It's meant for leveraging existing `unittest`-based test suites to use pytest as a test runner and also allow to incrementally adapt the test suite to take full advantage of pytest's features.”
  - 原文：“pytest will automatically collect `unittest.TestCase` subclasses and their `test` methods in `test_*.py` or `*_test.py` files.”
  - 原文：“Up to this point pytest does not have support for the following features: load_tests protocol”。
  - 原文 Benefits：“Obtain more informative tracebacks”；“stdout and stderr capturing”；“Test selection options using `-k` and `-m` flags”；“Stopping after the first (or N) failures”；“–pdb command-line option for debugging on test failures”；“Distribute tests to multiple CPUs using the pytest-xdist plugin”；“Use plain assert-statements instead of `self.assert*` functions”。
- URL：`https://raw.githubusercontent.com/pytest-dev/pytest/main/README.rst` — **HTTP 200**
  - 原文：“The ``pytest`` framework makes it easy to write small tests, yet scales to support complex functional testing for applications and libraries.”
  - 原文：“Copyright Holger Krekel and others, 2004. Distributed under the terms of the MIT license”。

#### Hypothesis

- URL：`https://hypothesis.readthedocs.io/en/latest/` — **HTTP 200**
  - 原文：“Hypothesis is the property-based testing library for Python. With Hypothesis, you write tests which should pass for all inputs in whatever range you describe, and let Hypothesis randomly choose which of those inputs to check - including edge cases you might not have thought about.”
  - 原文示例：`@given(st.lists(st.integers() | st.floats()))`。
- URL：`https://raw.githubusercontent.com/HypothesisWorks/hypothesis/master/README.md` — **HTTP 200**
  - 原文：“This randomized testing can catch bugs and edge cases that you didn't think of and wouldn't have found. In addition, when Hypothesis does find a bug, it doesn't just report any failing test case — it reports the simplest possible one.”
  - 原文：“Failing test case: test_matches_builtin(ls=[0, 0])”。
  - 原文：“pip install hypothesis”。

#### pytest-benchmark

- URL：`https://pytest-benchmark.readthedocs.io/en/latest/usage.html` — **HTTP 200**
  - 原文：“This plugin provides a benchmark fixture. This fixture is a callable object that will benchmark any function passed to it.”
  - 原文示例：`def test_my_stuff(benchmark): result = benchmark(something); assert result == 123`
  - 原文默认参数：“--benchmark-min-time SECONDS ... Default: ‘0.000005’”；“--benchmark-max-time SECONDS ... Default: ‘1.0’”；“--benchmark-min-rounds NUM ... Default: 5”；“--benchmark-timer FUNC ... Default: ‘time.perf_counter’”。
  - 原文：“--benchmark-json PATH Dump a JSON report into PATH. Note that this will include the complete data (all the timings, not just the stats).”
  - 原文：“--benchmark-compare-fail EXPR Fail test if performance regresses according to given EXPR (eg: min:5% or mean:0.001 for number of seconds). Can be used multiple times.”
- URL：`https://raw.githubusercontent.com/ionelmc/pytest-benchmark/master/README.rst` — **HTTP 200**
  - 原文：“This plugin benchmarks functions and only that. If you want to measure block of code or whole programs you will need to write a wrapper function.”
  - 原文：“In a test you can only benchmark one function. If you want to benchmark many functions write more tests or use parametrization.”
  - 原文：“A pytest fixture for benchmarking code. It will group the tests into rounds that are calibrated to the chosen timer.”

#### Google Benchmark

- URL：`https://github.com/google/benchmark` — **HTTP 200**
  - 页面标题原文：“GitHub - google/benchmark: A microbenchmark support library”；页面导航之后内容被截断，README 内容以下方 raw README 为准。
- URL：`https://raw.githubusercontent.com/google/benchmark/main/README.md` — **HTTP 200**
  - 原文：“A library to benchmark code snippets, similar to unit tests.”
  - 原文：“The library can be used with C++11. However, it requires C++17 to build, including compiler and standard library support.”
  - 原文示例：`BENCHMARK(BM_SomeFunction);`、`BENCHMARK_MAIN();`。
  - 原文：“Note that Google Benchmark requires Google Test to build and run the tests.”
- URL：`https://raw.githubusercontent.com/google/benchmark/main/docs/user_guide.md` — **HTTP 200**
  - 原文：“--benchmark_filter=<regex> ... If this flag is empty, or if this flag is the string "all", all benchmarks linked into the binary are run.”
  - 原文：“--benchmark_repetitions=<count> ... The number of runs of each benchmark. If greater than 1, the mean and standard deviation of the runs will be reported. Default: 1”。
  - 原文：“--benchmark_format=<console|json|csv> ... Default: console”。
  - 原文：“The JSON format outputs human readable JSON split into two top level attributes: `context` and `benchmarks`.”
  - 原文：“The number of iterations to run is determined dynamically by running the benchmark a few times and measuring the time taken and ensuring that the ultimate result will be statistically stable.”
  - 原文：“Note that the 'csv' reporter is deprecated and the saved `.csv` file is not parsable by csv parsers.”
  - 解读：Google Benchmark 是 C++ 库（构建需 C++17），与本仓库“纯 ISO C11、MinGW gcc `-std=c11`、无 C++ 依赖”的约束不匹配。

#### C 原生断言 `assert()` 与 CMake/CTest

- URL：`https://pubs.opengroup.org/onlinepubs/9799919799/functions/assert.html`（POSIX.1-2024 / IEEE Std 1003.1-2024）— **HTTP 200**
  - 原文：“The assert() macro shall insert diagnostics into programs; it shall expand to a void expression. When it is executed, if expression (which shall have a scalar type) is false (that is, compares equal to 0), assert() shall write information about the particular call that failed on stderr and shall call abort().”
  - 原文：“Forcing a definition of the name NDEBUG, either from the compiler command line or with the preprocessor control statement #define NDEBUG ahead of the #include <assert.h> statement, shall stop assertions from being compiled into the program.”
- URL：`https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/assert-macro-assert-wassert?view=msvc-170` — **HTTP 200**
  - 原文：“Evaluates an expression and, when the result is `false`, prints a diagnostic message and aborts the program.”
  - 原文：“Assertion checks can be turned off at compile time by defining the macro `NDEBUG`. You can turn off the `assert` macro without modifying your source files by using a `/DNDEBUG` command-line option.”
  - 原文：“The `assert` macro prints a diagnostic message when `expression` evaluates to `false` (0) and calls `abort` to stop program execution.”
  - 原文：“In a Windows-based application, `assert` calls the Windows `MessageBox` function to create a message box to display the message with three buttons: **Abort**, **Retry**, and **Ignore**.”
- URL：`https://cmake.org/cmake/help/latest/command/enable_testing.html` — **HTTP 200**
  - 原文：“Enables testing for the current directory and below: `enable_testing()`”
  - 原文：“This command should be invoked in the top-level source directory because `ctest(1)` expects to find a test file in the top-level build directory.”
  - 原文：“This command is also automatically invoked when the `CTest` module is included, except if the `BUILD_TESTING` option is turned off.”
- 抓取备注：`https://en.cppreference.com/w/c/error/assert` 返回 **HTTP 403**（页面为 “Just a moment...”，Cloudflare 质询），故改用 POSIX 与 Microsoft Learn 两份一手文档。

### 2.4 抓取失败 / 非内容页面记录汇总

| URL | 结果 | 说明 |
| --- | --- | --- |
| `https://www.gradio.app/guides/quickstart` | 工具错误（未返回 HTTP 状态） | `cross-origin redirect to https://gradio.app is not followed automatically` |
| `https://gradio.app/quickstart/` | HTTP 200，正文为空 | 客户端渲染页面；改用 `https://gradio.app/` 与 raw README |
| `https://fastapi.tiangolo.com/tutorial/templates/` | HTTP 404 | 正确路径为 `https://fastapi.tiangolo.com/advanced/templates/`（HTTP 200） |
| `https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Data_URLs` | HTTP 404 | 正确路径为 `https://developer.mozilla.org/en-US/docs/Web/URI/Reference/Schemes/data`（HTTP 200） |
| `https://en.cppreference.com/w/c/error/assert` | HTTP 403 | Cloudflare 质询；改用 POSIX + Microsoft Learn |
| `https://raw.githubusercontent.com/matplotlib/matplotlib/main/README.rst` | HTTP 404 | 仓库现为 `README.md`（HTTP 200） |
| `https://search.brave.com/go/v1/<不透明 token>`（抽样回放） | HTTP 200 | 页面显示 “This link could not be opened - It may have expired.”，链接与会话绑定 |
| `https://search.brave.com/`（PowerShell `Invoke-WebRequest` 直接请求，非 `web_fetch`） | HTTP 429 | `Too Many Requests`；因此坚持使用 `web_fetch` 访问 |

---

## 3. 当前仓库实现与产物核查（只读实测）

### 3.1 仪表盘产物 `artifacts/report/dashboard.html`

实测（Python 读取原始字节 + 正则统计）：

| 指标 | 实测值 | 证据/来源 |
| --- | --- | --- |
| 文件大小 | 11,371,469 bytes（11,349,692 chars） | `os.stat` / `len(text)` |
| SHA-256 | `f7865a86563829d8a38d4d00d4c28bea92fb21fc70d035e704e50be472b84ed5` | `hashlib.sha256(path.read_bytes())`，与 `artifacts/logs/build_report.log` 完全一致 |
| 修改时间 | 2026-12-29 04:12:24 | `Get-Item` |
| `<section id=...>` 数 | 10 | `re.findall(r'<section id="([^"]+)"', text)` |
| 导航链接数 | 10 | `<a href="#..." data-section="...">` |
| 嵌入图片数 | 33（`data:image/png;base64,` 8 + `data:image/jpeg;base64,` 25） | `scripts/build_report.py::_IMAGE_RE` 统计；`build_report.log` 的 `images_embedded: 33` |
| `<img>` 标签数 | 33 | 与嵌入图一一对应 |
| `<script>` / `<script src=` / `<link` | 1 / 0 / 0 | 仅 1 个内联 `<script>`；无外部 JS/CSS |
| `http://` / `https://` 出现次数 | 0 / 0 | 与 `tests/test_report.py::EXTERNAL_ATTR_RE` 断言一致 |
| `<table ` / `<details` | 67 / 18 | 实测计数 |
| `（未提供）` 占位次数 | 14 | 实测计数；与 `docs/CRITIC_REPORT_OPTIMIZATION.md` 记录的 14 处一致 |
| BOM / CR / CRLF | False / 0 / 0 | 原始字节检查；UTF-8、LF |
| 图 8 张原始 PNG 字节数 | 7,215,034 bytes | `artifacts/evidence/fig_*.png` 求和 |
| 25 张 demo JPEG 字节数 | 1,002,417 bytes | `artifacts/work_data/demo_samples/**/*.jpg` 求和 |
| 全部 data URI 字符数 | 10,957,395 chars | 比 8,217,451 bytes 原始数据多 2,739,944 chars（含 MIME 前缀与 base64 的 4/3 膨胀） |
| file_index 条目数 | 79 | `collect_report_data()["file_index"]` 长度；表格 `<tr>` 80 行（含表头） |
| `build_report.log` 摘要 | `bytes=11371469`, `sha256=f7865a...`, `images_embedded=33`, 10 sections | `artifacts/logs/build_report.log` |

8 张图（`rose_detect/report.py::FIGURE_SPECS` 第 71–120 行，HTML 中为 `id="fig-<key>"`）：
`fig_exp1_accuracy`、`fig_confusion_pair`、`fig2_exp2_bench`、`fig3_single_prediction`、`fig1_system_flow`、`figS1_balltree_state`、`figS2_heap_state`、`figA1_ae_flow`。

`build_report.py --artifacts artifacts --out artifacts/report/dashboard.html` 的构建耗时（临时目录实测）：`collect_report_data` 0.2374 s、`render_dashboard_html` 0.0815 s、`build_dashboard`（含重新 collect + render + 写文件）0.3289 s。用相对路径 `Path("artifacts")` 重新构建到临时目录，与现有 `dashboard.html` 逐行对比仅 2 行不同（均为 `generated_at` 时间戳：`2026-12-29T04:12:23+08:00` → 新时间；diff 行数 8 行含上下文），说明产物除时间戳外确定性可复现。

### 3.2 代码映射（文件 → 函数 → 行号）

| 文件 | 关键位置 | 作用 / 与本次调研的关系 |
| --- | --- | --- |
| `rose_detect/report.py` | `SECTION_SPECS` 第 55–66 行 | 固定 10 个顶级 section；`_section_html` 按 `SECTION_ORDER` 编号 01–10 |
| `rose_detect/report.py` | `FIGURE_SPECS` 第 71–120 行 | 8 张证据图候选路径与标题/说明 |
| `rose_detect/report.py` | `_KEY_FILES` 第 187–226 行 | 关键文件索引清单（不含 optimization 探针文件） |
| `rose_detect/report.py` | `collect_report_data` 第 484–920 行 | 收集全部 artifact；**第 618–620 行只读 `optimization/leaf_size_sweep.json` 与 `optimization/tta_ensemble_probe.json`** |
| `rose_detect/report.py` | `collect_report_data` 第 811–825 行 | file_index 加入 docs（OPTIMIZATION_REPORT / CRITIC_REPORT / DELIVERY_RECORD）与两个 optimization JSON |
| `rose_detect/report.py` | `collect_report_data` 第 898–913 行 | `data["optimization"]` 共 8 个键：`leaf_size_sweep`、`tta_ensemble_probe`、`optimization_report_md`、`critic_report_md`、`delivery_record_md`、`optimization_report_path`、`critic_report_path`、`delivery_record_path` |
| `rose_detect/report.py` | `_render_generic_json` 第 1075–1119 行 | 将任意 JSON 渲染为“标量表格 + 嵌套列表表格 + `<details>` 原始 JSON” |
| `rose_detect/report.py` | `_render_acceptance` 第 3186–3272 行 | 9.1 验收矩阵；**9.2 第 3244–3259 行仅渲染 leaf_size_sweep / tta_ensemble_probe + OPTIMIZATION_REPORT.md**；9.3 第 3261–3272 行渲染 CRITIC_REPORT.md / DELIVERY_RECORD.md |
| `rose_detect/report.py` | `render_dashboard_html` 第 3852–3962 行 | 拼接 10 个 section + 可选 extra-images；内联 `_CSS` / `_JS` |
| `rose_detect/report.py` | `build_dashboard` 第 3965–3977 行 | collect → render → UTF-8 LF 写文件 |
| `scripts/build_report.py` | 第 28–29、47–79 行 | `_SECTION_RE`、`_IMAGE_RE`、`--artifacts`（默认 `artifacts`）、`--out`（默认 `<artifacts>/report/dashboard.html`）、JSON 摘要 `ok/out/bytes/sha256/sections/images_embedded` |
| `tests/test_report.py` | `EXPECTED_SECTIONS` 第 39–50 行、`EXPECTED_FIGURE_IDS` 第 51–60 行 | 锁定 10 个 section 与 8 个图 id |
| `tests/test_report.py` | `ReportSyntheticTests.test_synthetic_dashboard_structure_and_missing_tolerance` 第 550–589 行 | 断言无 `<script src=`、无外链、无 `http://`/`https://`、缺失显示 `（未提供）`、`leaf_size_sweep.json` 出现（仅此一个优化探针名） |
| `tests/test_report.py` | `ReportSyntheticTests.test_cli_json_summary` 第 639–670 行 | 第 669–670 行断言 `images_embedded == 1`、`len(sections) == 10` |
| `tests/test_report.py` | `ReportRealArtifactsTests.test_real_artifacts_dashboard` 第 706–775 行 | 用真实 `artifacts/` 重建到临时目录；断言 ≥8 张 PNG、25 张 JPEG、关键数值、`c11_test_ds.summary == {"total": 34, "passed": 34, "failed": 0}`、验收 `passed_count == 11` |
| `tests/test_report.py` | `test_no_hardcoded_absolute_paths_in_sources` 第 690–703 行 | 禁止 `report.py` / `build_report.py` 出现 `C:\Users\`、`/home/...` 等硬编码路径 |
| `rose_detect/plots.py` | 第 22 行 `matplotlib.use("Agg")`；`setup_chinese_font` 第 71–107 行；`save_figure` 第 110–116 行 | 300 DPI、白底、中文字体候选（Microsoft YaHei 等）、PNG 保存 |
| `tests/test_plots.py` | `PlotTests.assert_png` 第 593–610 行；测试 04–12 第 690–763 行 | 校验 PNG >10KB、DPI≈300、无缺字警告；对坏形状/空 tracks 抛 ValueError |

### 3.3 `artifacts/optimization/` 产物清单与仪表盘覆盖缺口

`artifacts/optimization/` 下有 4 个顶层 JSON + 6 个 `leaf_raw/bench_leaf*.json` + `microbench_distance.c/.txt`：

| 产物 | 字节数 | 顶层 keys（实测） | 是否结构化渲染进 dashboard | 是否在 `file_index` |
| --- | ---: | --- | --- | --- |
| `artifacts/optimization/leaf_size_sweep.json` | 16,983 | `experiment, engine, bank, scaler, k, beta, trials, sizes_arg, leaf_sizes, rows, fastest_leaf_size_observed, fastest_balltree_median_ms, default_leaf_size_row, all_equivalence_gates_passed, note` | **是**（9.2，`_render_generic_json`，4 表 + 1 details） | **是** |
| `artifacts/optimization/tta_ensemble_probe.json` | 10,153 | `experiment, dataset_root, manifest, trained_bank, frozen_bank, encoder_ckpt, trained_scaler, frozen_scaler, n_test, n_train, device, torch_version, timing_seconds, bank_reproduction, tta_variants, distance_fusion, feature_concat_fusion, conclusions` | **是**（9.2，10 表 + 1 details） | **是** |
| `artifacts/optimization/channels_last_probe.json` | 4,970 | `experiment, encoder_ckpt, device, torch_version, cuda_device_name, input_shape, output_shape, output_max_abs_diff_channels_last_vs_contiguous, batch_64, batch_1, conclusions` | **否**（仅作为嵌入文档里的文字出现；整份 HTML 中 `channels_last` 12 次全部在 `<pre>` 内，`<pre>` 外 0 次） | **否** |
| `artifacts/optimization/bench_before_distance_unroll.json` | 4,942 | `command, ok, status, k, beta, feat_dim, leaf_size, trials, n_train, n_test_queries, preprocess_ms, index_build_ms, index_build_ms_balltree, index_build_ms_linear, equivalence_gate, main_experiment, aux_a_lookup, aux_b_topk, scaling, memory_bytes` | **否**（整份 HTML 中 `bench_before_distance_unroll` 5 次全部在 `<pre>` 内） | **否** |
| `artifacts/optimization/leaf_raw/bench_leaf{4,8,16,32,64,128}.json` | 3,721–3,727 × 6（共 22,352 bytes） | 与 `exp2/bench.json` 同 schema | 否（仅通过 `leaf_size_sweep.json` 的 `rows` 摘要呈现） | **否** |
| `artifacts/optimization/microbench_distance.c` / `.txt` | 1,694 / 503 | 文本 | 否（仅 OPTIMIZATION_REPORT 文字引用） | **否** |
| `docs/CRITIC_REPORT_OPTIMIZATION.md` | 16,798 bytes（12,899 chars） | Markdown | **否**（仅在其他嵌入文档里被提及 3 次；不在 9.3 的嵌入列表，也不在 file_index） | **否** |

关键数值（从 JSON 原文逐字读取）：

- `channels_last_probe.json`：
  - `encoder_ckpt`: `artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt`；`device`: `cuda`；`torch_version`: `2.11.0+cu128`；`cuda_device_name`: `NVIDIA GeForce RTX 5070 Ti Laptop GPU`
  - `input_shape`: `[64, 3, 224, 224]`；`output_shape`: `[64, 256]`
  - `output_max_abs_diff_channels_last_vs_contiguous`: `2.9802322387695312e-08`
  - `batch_64.contiguous.median_ms`: `99.06454999872949`；`batch_64.channels_last.median_ms`: `101.39365000213729`；`batch_64.speedup_contiguous_over_channels_last`: `0.9770291334481133`
  - `batch_1.contiguous.median_ms`: `4.471500000363449`；`batch_1.channels_last.median_ms`: `4.398850000143284`；`batch_1.speedup_contiguous_over_channels_last`: `1.0165156802841193`
  - `conclusions.channels_last_faster_on_both_batch_sizes`: `false`；`conclusions.decision`: `keep default contiguous format (channels_last shows no consistent gain)`
- `bench_before_distance_unroll.json` vs `artifacts/exp2/bench.json`（两者参数一致：`k=1, beta=0, feat_dim=256, leaf_size=16, trials=3, n_train=8585, n_test_queries=490`，`equivalence_gate`: `{"passed": true, "samples_checked": 490, "differences": 0, "max_distance_diff": 0.0, "modes": ["linear", "balltree", "fullsort"]}`）：
  - `main_experiment.linear.median_ms`: `591.1429999992251` → `425.13920000195503`（比值 `1.3904692862867192`）
  - `main_experiment.balltree.median_ms`: `92.35830000042915` → `47.2774999961257`（比值 `1.9535360373961768`）
  - `linear.median_ms / balltree.median_ms`（加速比）: `6.400540070534844` → `8.992421342854305`
  - `main_experiment.linear.avg_ms_per_query`: `1.2064142857127043` → `0.8676310204121531`
  - `main_experiment.balltree.avg_ms_per_query`: `0.18848632653148806` → `0.09648469386964428`
  - `index_build_ms`: `111.31350000202656` → `97.4552999958396`（比值 `1.1422005781807514`）
  - 前后完全不变的确定性计数：`avg_dist_calcs` Linear `8585` / BallTree `703.361224489796`；`total_dist_calcs` `4206650` / `344647`；`comparisons` `4331600` / `346751`；`swaps_or_moves` `8305` / `2939`；`nodes_visited` `122846`；`nodes_pruned` `28533`；`prune_rate` `0.23226641486088273`；`points_pruned_annular` `114293`
  - `docs/OPTIMIZATION_REPORT.md` 第 11 行原文亦给出：“官方 bench Linear+Heap 中位数 591.143 → **425.139 ms**，BallTree+Heap 92.358 → **47.277 ms**，加速比 6.40× → **8.99×**”。
- `leaf_size_sweep.json`：`fastest_leaf_size_observed=64`、`fastest_balltree_median_ms=43.19950000196695`、`all_equivalence_gates_passed=true`、`default_leaf_size_row.leaf_size=16`（Linear `427.89249999821186` ms / BallTree `47.652000002563` ms）；6 个 `leaf_size` 为 `[4, 8, 16, 32, 64, 128]`。

### 3.4 “成品系统 / 隔离构建”现状

- **仪表盘没有该章节**：`dashboard.html` 中 `成品` 0 次、`隔离构建` 0 次、`独立构建` 0 次、`打包` 0 次、`可执行` 0 次；`部署` 仅 2 次（均在嵌入的 `docs/OPTIMIZATION_REPORT.md` 第 359–360 行“部署机器/部署环境”文字中）。
- 仪表盘现有的 10 个 section 为：`overview`、`data-governance`、`encoder-features`、`val-selection`、`exp1-features`、`exp2-bench`、`predict-batch`、`c11-evidence`、`acceptance-optimization`、`file-index`（`rose_detect/report.py::SECTION_SPECS` 第 55–66 行）。其中图 1 展示了 Python 数据治理 / 编码器 / 三轨特征库 → 独立 C11 进程 `rose_engine` → 输出的总体流程，但没有“成品系统如何运行、如何从源码隔离构建、可执行文件指纹是什么”的说明。
- 仓库中可直接作为该章节事实来源的一手材料：
  - CLI 入口：`pyproject.toml` 的 `[project.scripts]` 为 `rose-detect = "rose_detect.cli:main"`；`rose-detect.cmd` 内容为 `python -m rose_detect %*`；`rose-detect.sh` 为 `exec python3 -m rose_detect "$@"`。
  - 9 个业务子命令（`rose_detect/cli.py::build_parser` 实测 13.4 ms 内省得到）：`prepare-data`、`train-encoder`、`extract-features`、`validate`、`exp1-features`、`exp2-structures`、`predict-one`、`predict-batch`、`export-evidence`；`--version` 输出 `rose-detect 1.0.0`。
  - 原生引擎：`build/rose_engine.exe`，实测 248,940 bytes，SHA-256 `41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f`；`.\build\rose_engine.exe version` exit 0，输出 `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}`；`--help` 列出 12 个条目（`test-ds`, `test-ae`, `fit-scaler`, `select-k`, `verify-equiv`, `predict-one`, `predict-batch`, `bench`, `trace-one`, `dump-vec`, `graph-analyze`, `version | help`）。
  - 构建入口：`scripts/build.ps1`（MinGW gcc，`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror -D__USE_MINGW_ANSI_STDIO=1 -finput-charset=UTF-8 -fexec-charset=UTF-8`，可选 `-Sanitize`）、`scripts/build.sh`（gcc + `-lm`）、`CMakeLists.txt`（`cmake_minimum_required(VERSION 3.16)`、`set(CMAKE_C_STANDARD 11)`、`option(ROSE_SANITIZE ...)`，**无 `enable_testing()`/`add_test()`**）、`scripts/reproduce_all.ps1`（12 步）。
  - 隔离边界：`rose_detect/predict.py::predict_one` 第 62–70 行 `img = decode_rgb_image(read_image_bytes(image_path))  # path/name dropped here`，随后只写 `QUERY_VEC_BIN.bin` 并调用 `rose_engine predict-one --query-bin ...`；`c/include/rose_engine.h` 第 70 行注释原文：“`/* Core prediction contract.  No path, filename or true label is ever accepted here. */`”，函数 `rose_engine_predict_vector(RoseEngine *engine, const float *raw_vec, uint16_t dim, uint32_t k, ...)`；`c/include/rose_types.h` 第 58 行注释原文：“`/* Telemetry and logical sample record (never contains a path) */`”。
  - Python 依赖：`requirements.txt` 锁定 `numpy==2.3.5`、`pillow==12.3.0`、`matplotlib==3.11.2`、`scipy==1.18.1`、`pandas==3.0.1`、`scikit-image==0.26.0`、`torch==2.11.0+cu128`、`torchvision==0.26.0+cu128`、`pytest`。
- **建议的位置**：在 §9 的 `_render_acceptance` 末尾新增 `9.4 成品系统与隔离构建`（`<h3>9.4 ...</h3>`），而不是修改 `SECTION_SPECS` 新增第 11 个 section。原因：`tests/test_report.py` 第 39–50 行 `EXPECTED_SECTIONS`、第 670 行 `len(summary["sections"]) == 10`、`README.md` 第 20/554 行与 `docs/OPTIMIZATION_REPORT.md` 第 12 行都写死了“10 个章节/10 个 section”。

### 3.5 测试现状与本次实测命令

当前 Python 测试文件共 6 个（`tests/test_data_governance.py`、`test_traditional.py`、`test_encoder.py`、`test_plots.py`、`test_cli_smoke.py`、`test_report.py`），README 第 523 行记录合计 66 项（12 + 16 + 7 + 15 + 9 + 7）。本次实际运行（均带 `-B` 或 `PYTHONDONTWRITEBYTECODE=1`，未产生 `__pycache__`，dashboard 哈希未变）：

| 命令 | exit code | 真实输出摘要 | 耗时 |
| --- | ---: | --- | --- |
| `python -B tests\test_report.py` | 0 | `Ran 7 tests in 1.737s` / `OK` | wall 1.866 s |
| `python -B tests\test_plots.py` | 0 | `Ran 15 tests in 7.214s` / `OK` | wall 7.713 s |
| `python -B tests\test_cli_smoke.py` | 0 | 9 个 `[CLI-SMOKE]` 步骤全部 `exit=0`；`Ran 9 tests in 44.263s` / `OK` | wall 44.412 s |
| `python -B -m rose_detect --help` | 0 | 列出 9 个业务子命令 + `--version`/`-h` | ~57 ms |
| `python -B -m rose_detect --version` | 0 | `rose-detect 1.0.0` | ~62 ms |
| `python -B -m rose_detect predict-one --help` | 0 | usage 含 `--leaf-size`（Critic OPT-1 已关闭） | ~57 ms |
| `.\build\rose_engine.exe test-ds` | 0 | `command=test-ds ok=True summary={"total":34,"passed":34,"failed":0}` | 0.033 s |
| `.\build\rose_engine.exe version` | 0 | `{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}` | 瞬时 |
| `.\build\rose_engine.exe --help` | 0 | 列出 12 个原生命令条目 | 瞬时 |
| Python 只读统计脚本 | 0 | `collect 0.2374s len=11349764 render 0.0815s`；`build 0.3289s bytes=11371541 sha=ad7c364d...`（临时目录、绝对路径 artifacts）；58 个 `artifacts/**/*.json` 全部解析成功，总 562,412 bytes，0.0097 s | 见 §3.1 |

环境实测：
- `python --version` → `Python 3.12.14`
- 已安装：`numpy 2.3.5`、`pillow 12.3.0`、`matplotlib 3.11.2`、`scipy 1.18.1`、`pytest 9.2.0`
- **未安装**：`hypothesis`（`ModuleNotFoundError: No module named 'hypothesis'`）、`pytest_benchmark`（`ModuleNotFoundError: No module named 'pytest_benchmark'`）
- 仓库无 `pytest.ini` / `tox.ini` / `setup.cfg`，`pyproject.toml` 无 `[tool.pytest]` 配置；测试通过 `python tests\test_*.py` 直接执行。

---

## 4. 横向对比表

### 4.1 可视化 / 报告方案

| 方案 | 机制 / 依赖 | 离线可用性 | 部署成本 | 对当前项目的适用性 | 预期收益 | 风险 |
| --- | --- | --- | --- | --- | --- | --- |
| **Gradio** | Python 包（≥3.10）；`gr.Interface(fn, inputs, outputs).launch()`；自带前端组件；默认本地服务 `http://127.0.0.1:7860`（官方首页/README 原文） | 可在本机离线运行，但必须常驻 Python 服务 + 浏览器访问 localhost；`share=True` 需外网生成公网链接 | 中：`pip install gradio` + 服务进程 + 加载 checkpoint/torch | **低**：适合现场上传图片交互演示，不适合“双击即看、可归档、可哈希”的静态证据报告；交付要求是离线单文件 HTML | 交互式上传图片即时预测（需再封装 `predict_one`） | 新增依赖与端口；版本漂移；离线机器需本地服务；与 SPEC 的 300 DPI 图/证据索引无直接对应 |
| **Streamlit** | `streamlit run your_script.py` 起本地 server；交互触发整脚本 rerun；`@st.cache_data` 缓存；`@st.fragment` 局部重跑（官方文档原文） | 本机可离线跑；依赖本地 server，非单文件 | 中高：`pip install streamlit` + 常驻服务；官方文档注明 Linux 下不能从根目录运行 | **低**：面向数据 app/仪表盘原型，不是静态交付物 | 快速做数据探索/演示 | 状态与重跑模型复杂；额外依赖；不能替代 `artifacts/report/dashboard.html` |
| **FastAPI + Jinja2 / 静态 HTML** | FastAPI（Pydantic + Starlette）+ `Jinja2Templates(directory="templates")` + `TemplateResponse` + `StaticFiles`；`jinja2` 为可选 standard 依赖（官方文档原文） | 本机可离线跑；需要 uvicorn 服务；纯静态 HTML 则不需要 | 中：多 `jinja2` 依赖、模板目录、服务进程；但若只是生成静态 HTML，可直接复用 `render_dashboard_html` 字符串 | **中低**：将来要做上传推理 API 时是合理入口；当前报告生成无需服务端 | 动态模板/API 扩展性；可作为未来 `predict-one` 的 Web 包装 | 新增依赖与测试面；需要端口；SPEC 未要求 Web 服务；现有静态报告已覆盖交付 |
| **Plotly** | 交互式浏览器图表，构建于 plotly.js；静态导出需 Kaleido ≥1.0 + 已安装 Chrome/Chromium；`write_html` 默认内联 plotly.js（官方文档称文件 5MB+） | `write_html` 默认自包含可离线；静态图片导出依赖 Chrome | 高：新增 plotly + kaleido + Chrome；单图 HTML 5MB+ | **低**：当前 33 张图（8 张 300 DPI PNG 共 7,215,034 bytes + 25 张 JPEG）已使整页 11,371,469 bytes；换 Plotly 单图即可膨胀 5MB+ | hover/缩放交互 | 体积暴涨；Chrome/Kaleido 依赖；破坏“零外链 + 300 DPI PNG”验收口径 |
| **Matplotlib** | `matplotlib.use("Agg")` 非交互后端；Anti-Grain Geometry 光栅渲染；`fig.savefig(out, dpi=300, bbox_inches="tight", facecolor="white")`；中文字体候选 Microsoft YaHei 等（官方文档 + `rose_detect/plots.py` 原文） | **完全离线**，无浏览器、无服务 | 低：已在 `requirements.txt`（`matplotlib==3.11.2`），已在用 | **高**：SPEC 要求 300 DPI 中文插图；8 张图已生成；`tests/test_plots.py` 15/15 通过 | 可重复、像素级、可审图的静态证据 | 字体缺失时 `setup_chinese_font()` 抛 `RuntimeError`（已有测试覆盖）；静态不可交互（预期） |
| **离线单文件 HTML（现状）** | `rose_detect/report.py` 生成内联 CSS/JS + `data:image/...;base64,`；`scripts/build_report.py` 写 UTF-8 LF；MDN 原文说明 `data:` URL 用于内嵌小文件、Chromium/Firefox 限 512MB、Safari 限 2048MB | **最高**：断网双击打开，无 CDN/无外链（实测 `http://`/`https://` 各 0 次） | 最低：1 个 11,371,469 bytes 的 HTML 文件；构建 0.33 s | **最高**：当前交付主方案；含 10 章、33 图、67 表、18 个折叠块、证据索引与嵌入文档 | 可归档、可哈希（SHA-256 可核对）、无服务进程、评审成本最低 | 体积较大（base64 膨胀实测 2,739,944 chars）；内容更新必须重建；内嵌文档需测试防过期 |

### 4.2 测试 / 基准 / 断言方案

| 方案 | 机制 / 依赖 | 离线可用性 | 部署成本 | 对当前项目的适用性 | 预期收益 | 风险 |
| --- | --- | --- | --- | --- | --- | --- |
| **unittest** | Python 标准库；`unittest.TestCase`、`setUp/tearDown`、`unittest.main()`、`python -m unittest discover`（官方文档原文） | **是**（stdlib） | **0** | **高**：当前 `tests/test_report.py`、`tests/test_cli_smoke.py`、`tests/test_plots.py` 等直接使用，`python tests\test_report.py` 7/7、`test_plots.py` 15/15、`test_cli_smoke.py` 9/9 全部通过 | 零依赖、稳定、runner 简单、测试可当脚本直接跑 | 断言冗长；无内置参数化/基准/property-based（需手工写类） |
| **pytest** | 第三方框架；assert 自省、fixtures、参数化、1300+ 插件（官方 docs 原文）；本机已装 `9.2.0` | **是**（已安装） | 已在 `requirements.txt`（`pytest`） | **中**：官方文档明确可自动收集 `unittest.TestCase`（`pytest tests`）；可作为额外 runner，但当前 README/日志记录的是 `python tests\test_*.py`，不必迁移 | 更友好的失败输出、`-k`/`--durations`、xdist 并行、插件生态 | 若新测试只用 pytest 风格，`unittest` runner 无法收集；需要团队约定；无配置文件 |
| **Hypothesis** | property-based testing；`@given(st.lists(st.integers() | st.floats()))` 随机生成并自动最小化反例（官方文档/README 原文） | 是（本地库），但**当前未安装** | 需新增依赖 `pip install hypothesis` | **低-中**：可用于 JSON/CSV 解析容错、`report.py::_render_generic_json` 的任意嵌套输入等边界；核心算法在 C11，主要测试面已由 66 项 + 34 项 C 测试覆盖 | 自动发现未想到的边界输入并给出最小反例 | 非确定性（需固定 seed）；新增依赖与运行时间；可能引入 flaky；当前 `requirements.txt` 未锁 |
| **pytest-benchmark** | pytest fixture `benchmark(func)`；自动校准 rounds；`--benchmark-json` 导出完整数据；`--benchmark-compare-fail` 可做性能回归门禁（官方文档原文） | 是，但**当前未安装** | 需新增依赖 | **低**：官方 README 原文明确 “benchmarks functions and only that”；本项目的关键性能数字是 C11 `rose_engine` 子进程的 3 次 trial 中位数（425.139 / 47.277 ms），不适合用它替代 | 若将来增加 Python 侧（报告渲染/编码）基准可用 | 与现有原生计时口径冲突；额外依赖；毫秒级噪声大；官方说明仅测函数 |
| **Google Benchmark** | C++ 微基准库；`BENCHMARK(...)` / `BENCHMARK_MAIN()`；CMake/Bazel；`--benchmark_filter`、`--benchmark_repetitions`、`--benchmark_format=json`、`--benchmark_out`（官方 README/user guide 原文） | 是（需 C++17 工具链构建） | **高**：项目是纯 ISO C11，Windows 用 MinGW gcc `-std=c11`；引入需 C++17 编译器/标准库和 Google Test | **低**：已有 `rose_engine bench`（原生单调时钟 + 3 次 trial + 确定性 OpsCounter）与 `artifacts/optimization/microbench_distance.c`；SPEC 要求 C11 纯净实现 | 重复统计、JSON 输出、`DoNotOptimize`/`ClobberMemory` 抑制优化 | 破坏“ISO C11 无 C++ 依赖”约束；构建复杂度高；结果口径与 SPEC 冻结的 3 次中位数不一致 |
| **C 原生断言 `assert()` + 项目自定义 `TestCtx/t_record`** | `<assert.h>`：失败时打印到 stderr 并 `abort()`；定义 `NDEBUG` 后断言不编译（POSIX.1-2024 与 Microsoft Learn 原文）。项目实际：`c/src/rose_tests.c` 定义 `typedef struct { FILE *out; int total; int passed; int failed; int first; } TestCtx;` 与 `t_record(...)`，输出逐项 JSON；`test-ds` 34/34；`rose_tests.c` 中 `assert(` 0 次、`t_record(` 35 处（含 1 处定义，对应 34 项测试） | **是**（零外部依赖） | **0**（已实现） | **高**：保持现有框架；可选加 CMake `enable_testing()` + `add_test()` 让 `ctest` 发现 `rose_engine test-ds`（当前 `CMakeLists.txt` 无 `enable_testing`/`add_test`） | 结构化 JSON 可进报告、失败不中断其余测试计数、无 NDEBUG 静默失效 | 若改用 `assert()`：首个失败 abort、`NDEBUG` 下全部消失、Windows GUI 下弹 MessageBox（Microsoft Learn 原文）；不推荐替换 |

---

## 5. 可执行候选改进（C1–C7）

> 通用验证约定：所有改动仅涉及 `rose_detect/report.py`、`scripts/build_report.py`、`tests/`、`CMakeLists.txt` 等工程文件；重新生成 `artifacts/report/dashboard.html` 会改变其字节数与 SHA-256，`artifacts/logs/build_report.log`、以及 `docs/CRITIC_REPORT_OPTIMIZATION.md` 中记录的旧哈希 `f7865a...` 需同步更新或在文档中标注为历史快照。

### C1（P0）· 在仪表盘 §9.2 结构化渲染 `channels_last_probe.json` 并纳入 `file_index`

**现状证据**
- `rose_detect/report.py::collect_report_data` 第 618–620 行只读取 `optimization/leaf_size_sweep.json` 与 `optimization/tta_ensemble_probe.json`。
- `rose_detect/report.py::_render_acceptance` 第 3244–3259 行只输出 `leaf_size_sweep.json` 与 `tta_ensemble_probe.json`。
- `rose_detect/report.py::collect_report_data` 第 819–825 行 `file_index` 的 `opt_rel` 元组只有上述两个文件。
- 实测 `artifacts/optimization/channels_last_probe.json` 存在（4,970 bytes），整份 dashboard 中 `channels_last` 12 次全部在 `<pre>` 内，`<pre>` 外 0 次；`99.06454999872949`、`101.39365000213729`、`4.471500000363449`、`4.398850000143284` 在 HTML 中均 0 次。

**修改文件与函数**

1. `rose_detect/report.py::collect_report_data`（第 618–620 行附近）：

```python
    # --- optional optimization outputs ---
    leaf_size_sweep = read_json("optimization/leaf_size_sweep.json")
    tta_ensemble_probe = read_json("optimization/tta_ensemble_probe.json")
    channels_last_probe = read_json("optimization/channels_last_probe.json")
```

2. `rose_detect/report.py::collect_report_data` 的 `data["optimization"]`（第 898–913 行）：增加
   `"channels_last_probe": channels_last_probe,`。

3. `rose_detect/report.py::collect_report_data` 第 819–825 行：

```python
    for opt_rel in (
        "optimization/leaf_size_sweep.json",
        "optimization/tta_ensemble_probe.json",
        "optimization/channels_last_probe.json",
    ):
        opt_path = root / opt_rel
        if opt_path.is_file():
            add_index_file(opt_path, "computed")
```

4. `rose_detect/report.py::_render_acceptance` 第 3250–3253 行 `tta` 块之后：

```python
    channels_last = optimization.get("channels_last_probe")
    parts.append("<h4>channels_last_probe.json</h4>")
    parts.append('<p class="source-note">路径：<code>artifacts/optimization/channels_last_probe.json</code></p>')
    parts.append(_render_generic_json(channels_last))
```

5. `tests/test_report.py::ReportRealArtifactsTests.test_real_artifacts_dashboard`（第 734–749 行 `needles` 之后）增加断言：

```python
            for needle in (
                "channels_last_probe.json",
                "99.06454999872949",
                "101.39365000213729",
                "4.471500000363449",
                "4.398850000143284",
                "2.9802322387695312e-08",
            ):
                self.assertIn(needle, text)
            cl = data["optimization"]["channels_last_probe"]
            self.assertEqual(cl["batch_64"]["contiguous"]["median_ms"], 99.06454999872949)
            self.assertEqual(cl["batch_64"]["channels_last"]["median_ms"], 101.39365000213729)
            self.assertEqual(cl["batch_1"]["contiguous"]["median_ms"], 4.471500000363449)
            self.assertEqual(cl["batch_1"]["channels_last"]["median_ms"], 4.398850000143284)
            self.assertIs(cl["conclusions"]["channels_last_faster_on_both_batch_sizes"], False)
            self.assertIn(
                "artifacts/optimization/channels_last_probe.json",
                {item["path"] for item in data["file_index"]},
            )
```

6. `tests/test_report.py::build_synthetic_artifacts`（第 520–546 行）加入一个最小合成 `optimization/channels_last_probe.json`（例如 `{"experiment": "channels_last_probe", "batch_64": {"contiguous": {"median_ms": 99.0}, "channels_last": {"median_ms": 101.0}, "speedup_contiguous_over_channels_last": 0.98}, "batch_1": {"contiguous": {"median_ms": 4.5}, "channels_last": {"median_ms": 4.4}, "speedup_contiguous_over_channels_last": 1.02}, "output_max_abs_diff_channels_last_vs_contiguous": 2.98e-08, "conclusions": {"channels_last_faster_on_both_batch_sizes": False}}`），并在第 576 行附近断言 `self.assertIn("channels_last_probe.json", text)` 与 `self.assertIn("99.0", text)`。

7. 若要更易读，可在 9.2 额外输出 2 行紧凑对照表（batch_64 / batch_1 的 contiguous、channels_last、speedup、结论），再保留 `_render_generic_json` 的完整原始 JSON：

```python
def _render_channels_last_summary(probe: Any) -> str:
    p = _dict(probe)
    rows = []
    for key in ("batch_64", "batch_1"):
        block = _dict(p.get(key))
        rows.append([
            key,
            _dict(block.get("contiguous")).get("median_ms"),
            _dict(block.get("channels_last")).get("median_ms"),
            block.get("speedup_contiguous_over_channels_last"),
        ])
    return _table(
        ["batch", "contiguous.median_ms", "channels_last.median_ms", "speedup_contiguous_over_channels_last"],
        rows,
        table_id="channels-last-table",
    )
```

**验证命令与预期**
- `python -B tests\test_report.py`：当前 `Ran 7 tests in 1.737s`；加断言后仍为 7 项（若新增独立测试则为 8 项），exit 0。
- `python -B scripts\build_report.py --artifacts artifacts --out <TMP>\dashboard.html`：exit 0，JSON 中 `images_embedded` 仍为 33、`sections` 仍为 10 项；HTML 增大 `_render_generic_json(channels_last_probe)` 实测 11,669 chars（8 个 `<table>` + 1 个 `<details>`），相对 11.37 MB 约 +0.10%。
- 重新生成正式产物：`python scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html`，然后核对新 `bytes`/`sha256` 与 `artifacts/logs/build_report.log` 一致。

**风险**
- 低。需同步更新 `artifacts/logs/build_report.log` 与任何引用旧 dashboard 哈希的文档（`docs/CRITIC_REPORT_OPTIMIZATION.md` 第 30、59、90–93 行）。
- 测试新增的全精度浮点数字符串来自当前 JSON；若上游脚本重跑导致通道布局计时数字变化，断言会失败（这正是期望的“产物变化被察觉”）。若不想锁定绝对耗时，可只断言 `data["optimization"]["channels_last_probe"]` 结构与非空，但会失去防回归能力。

---

### C2（P0）· 增加“优化前后 bench 对照”结构化表（`bench_before_distance_unroll.json` → `exp2/bench.json`）

**现状证据**
- `artifacts/optimization/bench_before_distance_unroll.json`（4,942 bytes）记录了优化前官方 bench：Linear `591.1429999992251` ms、BallTree `92.35830000042915` ms、加速比 `6.400540070534844`。
- `artifacts/exp2/bench.json`（4,929 bytes）为优化后：Linear `425.13920000195503` ms、BallTree `47.2774999961257` ms、加速比 `8.992421342854305`；`collect_report_data` 已通过 `read_json("exp2/bench.json")` 读入 `data["exp2"]["bench"]`。
- 但 dashboard 中 `591.1429999992251` 出现 0 次、`bench_before_distance_unroll` 5 次全部在嵌入文档 `<pre>` 中；9.2 没有前后对照表。

**修改文件与函数**

1. `rose_detect/report.py::collect_report_data`（第 618–620 行附近）增加：

```python
    bench_before_distance_unroll = read_json(
        "optimization/bench_before_distance_unroll.json"
    )
```

   并在 `data["optimization"]` 中增加 `"bench_before_distance_unroll": bench_before_distance_unroll`；在 `file_index` 的 `opt_rel` 元组中加入该路径。

2. 在 `rose_detect/report.py` 中新增私有函数（放在 `_render_acceptance` 前，约第 3185 行）：

```python
_OPT_BENCH_FIELDS = (
    "median_ms",
    "mean_ms",
    "avg_ms_per_query",
    "avg_dist_calcs",
    "total_dist_calcs",
    "comparisons",
    "swaps_or_moves",
    "nodes_visited",
    "nodes_pruned",
    "points_pruned_annular",
    "prune_rate",
)


def _render_bench_before_after(before: Any, after: Any) -> str:
    b = _dict(before)
    a = _dict(after)
    if not b or not a:
        return f'<p class="missing">{MISSING_TEXT}</p>'
    params = ("k", "beta", "feat_dim", "leaf_size", "trials", "n_train", "n_test_queries")
    params_match = all(b.get(k) == a.get(k) for k in params)
    rows: List[List[Any]] = []
    for mode in ("linear", "balltree"):
        bm = _dict(_dig(b, "main_experiment", mode))
        am = _dict(_dig(a, "main_experiment", mode))
        for field in _OPT_BENCH_FIELDS:
            bv, av = bm.get(field), am.get(field)
            rows.append([mode, f"main_experiment.{mode}.{field}", bv, av, _ratio(bv, av)])
    b_sp = _ratio(_dig(b, "main_experiment", "linear", "median_ms"), _dig(b, "main_experiment", "balltree", "median_ms"))
    a_sp = _ratio(_dig(a, "main_experiment", "linear", "median_ms"), _dig(a, "main_experiment", "balltree", "median_ms"))
    rows.append(["summary", "linear.median_ms / balltree.median_ms", b_sp, a_sp, _ratio(b_sp, a_sp)])
    rows.append(["summary", "index_build_ms", b.get("index_build_ms"), a.get("index_build_ms"), _ratio(b.get("index_build_ms"), a.get("index_build_ms"))])
    head = (
        f'<p class="source-note">参数一致：{params_match}（k={_fmt(b.get("k"))}, beta={_fmt(b.get("beta"))}, '
        f'feat_dim={_fmt(b.get("feat_dim"))}, leaf_size={_fmt(b.get("leaf_size"))}, trials={_fmt(b.get("trials"))}, '
        f'n_train={_fmt(b.get("n_train"))}, n_test_queries={_fmt(b.get("n_test_queries"))}）；'
        f'等价门禁：before={_fmt(_dig(b, "equivalence_gate", "passed"))} / after={_fmt(_dig(a, "equivalence_gate", "passed"))}</p>'
    )
    return head + _table(
        ["分组", "字段", "优化前（bench_before_distance_unroll.json）", "优化后（exp2/bench.json）", "优化前/优化后"],
        rows,
        table_id="bench-before-after-table",
    )
```

3. `rose_detect/report.py::_render_acceptance` 的 9.2 开头（第 3246 行 `leaf = optimization.get("leaf_size_sweep")` 之前）插入：

```python
    before = optimization.get("bench_before_distance_unroll")
    after = _dict(_dict(data.get("exp2")).get("bench"))
    parts.append("<h4>优化前后 bench 对照（bench_before_distance_unroll.json → exp2/bench.json）</h4>")
    parts.append(_render_bench_before_after(before, after))
```

4. `tests/test_report.py::ReportRealArtifactsTests.test_real_artifacts_dashboard` 增加：

```python
            for needle in (
                "bench_before_distance_unroll.json",
                "591.1429999992251",
                "425.13920000195503",
                "92.35830000042915",
                "47.2774999961257",
                "6.400540070534844",
                "8.992421342854305",
            ):
                self.assertIn(needle, text)
            before = data["optimization"]["bench_before_distance_unroll"]
            after = data["exp2"]["bench"]
            self.assertEqual(before["main_experiment"]["linear"]["median_ms"], 591.1429999992251)
            self.assertEqual(after["main_experiment"]["linear"]["median_ms"], 425.13920000195503)
            self.assertEqual(before["main_experiment"]["balltree"]["median_ms"], 92.35830000042915)
            self.assertEqual(after["main_experiment"]["balltree"]["median_ms"], 47.2774999961257)
            for mode in ("linear", "balltree"):
                for field in (
                    "avg_dist_calcs", "total_dist_calcs", "comparisons", "swaps_or_moves",
                    "nodes_visited", "nodes_pruned", "points_pruned_annular", "prune_rate",
                ):
                    self.assertEqual(
                        before["main_experiment"][mode][field],
                        after["main_experiment"][mode][field],
                    )
```

5. 合成数据测试：在 `build_synthetic_artifacts` 里加入被截断的 before bench（或最小 dict），断言缺少 before/after 时显示 `（未提供）` 不崩溃；`_render_bench_before_after(None, ...)` 已返回 `MISSING_TEXT`。

**验证命令与预期**
- `python -B tests\test_report.py` → exit 0，现有 7 项 + 新断言全过（约 1.8 s）。
- 临时重建：`python -B scripts\build_report.py --artifacts artifacts --out <TMP>\dashboard.html` → exit 0；新表数值应逐字包含 `591.1429999992251`、`425.13920000195503`、`92.35830000042915`、`47.2774999961257`、`6.400540070534844`、`8.992421342854305`、`1.3904692862867192`、`1.9535360373961768`。
- 体积：自定义对照表约 2–4 KB（若直接用 `_render_generic_json(bench_before)` 为 16,803 chars、11 表 + 1 details）。

**风险**
- 低。注意 `tests/test_report.py::_synthetic_bench` 的数值恰好等于优化前 `bench_before_distance_unroll.json`（Linear `591.1429999992251`、BallTree `92.35830000042915`），因此真实产物测试中必须同时断言优化后数值 `425.13920000195503` / `47.2774999961257`，避免合成夹具掩盖前后对照缺失。
- 时间数值随机器负载波动，但本表只是对归档 JSON 的忠实展示，不重新计时。

---

### C3（P1）· 把 `docs/CRITIC_REPORT_OPTIMIZATION.md` 纳入 §9.3 嵌入与 `file_index`

**现状证据**
- `rose_detect/report.py::collect_report_data` 第 621–623 行只读取 `docs/OPTIMIZATION_REPORT.md`、`docs/CRITIC_REPORT.md`、`docs/DELIVERY_RECORD.md`；`_render_acceptance` 第 3263–3272 行只渲染后两者；第 811–815 行 file_index 只加入这 3 个 docs。
- 实测 dashboard 中 `docs/CRITIC_REPORT_OPTIMIZATION.md` 只作为其他文档里引用的文字出现（`CRITIC_REPORT_OPTIMIZATION` 3 次），没有独立嵌入块，也不在 file_index（79 项）。
- `docs/CRITIC_REPORT_OPTIMIZATION.md` 当前 16,798 bytes / 12,899 chars，文件存在。

**修改文件与函数**

1. `rose_detect/report.py::collect_report_data`（第 621–623 行）：

```python
    optimization_report_md = read_repo_text("docs/OPTIMIZATION_REPORT.md")
    critic_report_md = read_repo_text("docs/CRITIC_REPORT.md")
    critic_report_optimization_md = read_repo_text("docs/CRITIC_REPORT_OPTIMIZATION.md")
    delivery_record_md = read_repo_text("docs/DELIVERY_RECORD.md")
```

   在 `data["optimization"]` 增加 `"critic_report_optimization_md": critic_report_optimization_md` 与 `"critic_report_optimization_path": _display_path(repo_path("docs/CRITIC_REPORT_OPTIMIZATION.md"), root)`。

2. `rose_detect/report.py::_render_acceptance` 第 3263–3266 行 `for label, key in (...)` 中加入：
   `("docs/CRITIC_REPORT_OPTIMIZATION.md", "critic_report_optimization_md"),`。

3. `rose_detect/report.py::collect_report_data` 第 811–815 行的 docs 元组加入 `"docs/CRITIC_REPORT_OPTIMIZATION.md"`。

4. 新增测试（可放 `tests/test_report.py::ReportRealArtifactsTests` 或 C5 的新测试文件）：

```python
    def test_embedded_docs_match_disk(self) -> None:
        text = (ROOT / "artifacts" / "report" / "dashboard.html").read_text(encoding="utf-8")
        for rel in (
            "docs/OPTIMIZATION_REPORT.md",
            "docs/CRITIC_REPORT.md",
            "docs/CRITIC_REPORT_OPTIMIZATION.md",
            "docs/DELIVERY_RECORD.md",
        ):
            disk = (ROOT / rel).read_text(encoding="utf-8")
            stem = rel.split("/")[-1]
            pattern = re.compile(
                r'<details class="raw"[^>]*><summary>' + re.escape(stem) + r'（[^）]*）</summary>'
                r'<pre class="code-block">(.*?)</pre></details>',
                re.S,
            )
            m = pattern.search(text)
            self.assertIsNotNone(m, msg=f"embedded block not found: {rel}")
            self.assertEqual(html.unescape(m.group(1)), disk)
```

**验证命令与预期**
- `python -B tests\test_report.py` → exit 0；`docs/CRITIC_REPORT_OPTIMIZATION.md` 嵌入后反转义等于磁盘（12,899 chars），HTML 约增加 13.4 KB。
- 重建后 dashboard 中 4 个 docs 都有各自的 `<details>` 块；file_index 79 → 80 项（再加 C1/C2 的 2 项则 79 → 82，视最终加入数量而定）。

**风险**
- 低。`_esc` 会把 `http://`/`https://` 替换成 `http&#58;//`/`https&#58;//`，`html.unescape` 能还原（`CRITIC_REPORT_OPTIMIZATION.md` 含 4 处 `http` 链接）；测试已验证现有 3 个文档 `OPTIMIZATION_REPORT.md`（29,704 chars）、`CRITIC_REPORT.md`（8,542 chars）、`DELIVERY_RECORD.md`（5,832 chars）均与磁盘逐字相等。

---

### C4（P1）· 增加“9.4 成品系统与隔离构建”说明（建议放在 §9 内，不新增顶级 section）

**现状证据**
- 见 §3.4：`成品`、`隔离构建`、`独立构建`、`打包`、`可执行` 在 dashboard.html 中均为 0 次；现有 10 个 section 没有成品系统/构建/运行说明。
- `rose_detect/cli.py::build_parser()` 可只读内省 9 个子命令，实测耗时 13.4 ms，且不导入 torch。

**修改文件与函数**

1. `rose_detect/report.py::collect_report_data` 增加 `system_build` 数据块（不新增外部依赖）：

```python
    # --- finished system / isolated build (read-only metadata) ---
    engine_exe_info = _file_info(repo_path("build/rose_engine.exe"), root)
    try:
        from .cli import build_parser
        _cli_action = next(a for a in build_parser()._actions if a.dest == "command")
        _cli_subcommands = list(_cli_action.choices.keys())
    except Exception as exc:  # noqa: BLE001
        _cli_subcommands = []
        errors.append({"path": "rose_detect.cli.build_parser", "error": f"{type(exc).__name__}: {exc}"})
    system_build = {
        "engine_exe": engine_exe_info,
        "cli_subcommands": _cli_subcommands,
        "pyproject": read_repo_text("pyproject.toml"),
        "requirements": read_repo_text("requirements.txt"),
        "build_ps1": read_repo_text("scripts/build.ps1"),
        "build_sh": read_repo_text("scripts/build.sh"),
        "cmake": read_repo_text("CMakeLists.txt"),
        "reproduce_ps1": read_repo_text("scripts/reproduce_all.ps1"),
        "rose_detect_cmd": read_repo_text("rose-detect.cmd"),
        "rose_detect_sh": read_repo_text("rose-detect.sh"),
    }
```

   `data["system_build"] = system_build`。

2. 新增 `_render_system_build(data, artifacts_dir) -> str`，在 `_render_acceptance` 末尾（第 3271 行之后）调用：

   - `<h3>9.4 成品系统与隔离构建</h3>`
   - 表格 1（成品入口）：`python -m rose_detect`、`rose-detect.cmd`（`python -m rose_detect %*`）、`rose-detect.sh`（`exec python3 -m rose_detect "$@"`）、`pyproject.toml` console script `rose-detect = "rose_detect.cli:main"`、9 个子命令列表（`cli_subcommands`）。
   - 表格 2（原生引擎与构建）：`build/rose_engine.exe` 的 path/bytes/sha256（来自 `_file_info`，**实时计算，不硬编码**）、`scripts/build.ps1` 的 gcc 参数文本（`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`）、`scripts/build.sh`、`CMakeLists.txt`（`CMAKE_C_STANDARD 11`、`ROSE_SANITIZE`）、`scripts/reproduce_all.ps1` 的 12 步说明。
   - 表格 3（隔离边界）：`rose_detect/predict.py::predict_one` 第 62–70 行只经 `QUERY_VEC_BIN.bin` 调用 `rose_engine predict-one --query-bin`；`c/include/rose_engine.h` 第 70–72 行 `rose_engine_predict_vector` 注释 “No path, filename or true label is ever accepted here.”；`c/include/rose_types.h` 第 58 行 `SampleRecord` 注释 “never contains a path”。
   - 可选：`<details>` 折叠显示 `requirements.txt` 全文与 `build.ps1`/`build.sh` 全文。

3. 测试：`tests/test_report.py::ReportRealArtifactsTests.test_real_artifacts_dashboard` 增加断言：

```python
            self.assertIn("9.4 成品系统与隔离构建", text)
            self.assertIn("build/rose_engine.exe", text)
            self.assertIn("rose_engine_predict_vector", text)
            sb = data["system_build"]
            self.assertEqual(len(sb["cli_subcommands"]), 9)
            self.assertIn("prepare-data", sb["cli_subcommands"])
            self.assertIn("export-evidence", sb["cli_subcommands"])
            exe_path = ROOT / "build" / "rose_engine.exe"
            self.assertEqual(sb["engine_exe"]["bytes"], exe_path.stat().st_size)
            self.assertEqual(sb["engine_exe"]["sha256"], hashlib.sha256(exe_path.read_bytes()).hexdigest())
```

**验证命令与预期**
- `python -B tests\test_report.py` → exit 0；`build/rose_engine.exe` 实测 248,940 bytes / SHA-256 `41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f`（若重建 exe，测试仍按磁盘实时值通过）。
- `python -B scripts\build_report.py --artifacts artifacts --out <TMP>\dashboard.html` → exit 0；`images_embedded` 仍 33、`sections` 仍 10；HTML 增加约 10–20 KB（取决于是否折叠源码）。

**风险**
- 低-中：`build/rose_engine.exe` 若不在（例如干净 checkout 未编译），`_file_info` 返回 `exists=False`，页面显示 `（未提供）`，不崩溃（与现有缺失容错一致）；需要让测试容忍可执行文件缺失或 `skipUnless(exists)`。
- 若直接新增顶级 section 而不改 `SECTION_ORDER` 的测试与 README，会破坏 `tests/test_report.py` 第 39–50、670 行及文档中“10 个章节”的表述；因此推荐 9.4 小节。

---

### C5（P1）· 新增只读完整性诊断测试 `tests/test_artifacts_integrity.py`

**目标**：用一个快速（实测 < 1 s）的 unittest 文件覆盖三类“当前没人守门”的失真风险：归档 JSON 损坏、dashboard 与 `build_report.log`/内嵌文档不一致、CLI 帮助/版本回归。

**建议新增文件与断言（完整骨架）**

```python
"""Read-only integrity diagnostics for archived artifacts and the dashboard."""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import hashlib
import html
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rose_detect.report import SECTION_ORDER


class ArtifactIntegrityTests(unittest.TestCase):
    def test_all_artifacts_json_parse(self) -> None:
        files = sorted((ROOT / "artifacts").rglob("*.json"))
        self.assertGreaterEqual(len(files), 58)
        for path in files:
            with self.subTest(path=str(path.relative_to(ROOT))):
                json.loads(path.read_text(encoding="utf-8-sig"))
        # optimization 探针的关键布尔结论必须仍为 False/True（防止产物被替换后无人察觉）
        opt = ROOT / "artifacts" / "optimization"
        cl = json.loads((opt / "channels_last_probe.json").read_text(encoding="utf-8-sig"))
        self.assertIs(cl["conclusions"]["channels_last_faster_on_both_batch_sizes"], False)
        before = json.loads((opt / "bench_before_distance_unroll.json").read_text(encoding="utf-8-sig"))
        after = json.loads((ROOT / "artifacts" / "exp2" / "bench.json").read_text(encoding="utf-8-sig"))
        self.assertIs(before["equivalence_gate"]["passed"], True)
        self.assertIs(after["equivalence_gate"]["passed"], True)
        self.assertEqual(before["main_experiment"]["balltree"]["nodes_pruned"],
                         after["main_experiment"]["balltree"]["nodes_pruned"])

    def test_leaf_size_sweep_raw_files_exist_and_match(self) -> None:
        sweep = json.loads((ROOT / "artifacts/optimization/leaf_size_sweep.json").read_text(encoding="utf-8-sig"))
        self.assertIs(sweep["all_equivalence_gates_passed"], True)
        self.assertEqual(sweep["fastest_leaf_size_observed"], 64)
        self.assertEqual(len(sweep["rows"]), 6)
        for row in sweep["rows"]:
            raw = ROOT / row["raw_bench_json"].replace("\\", "/")
            self.assertTrue(raw.is_file(), msg=str(raw))
            doc = json.loads(raw.read_text(encoding="utf-8-sig"))
            self.assertEqual(doc["leaf_size"], row["leaf_size"])
            self.assertIs(doc["equivalence_gate"]["passed"], True)

    def test_dashboard_matches_build_log(self) -> None:
        log = json.loads((ROOT / "artifacts/logs/build_report.log").read_text(encoding="utf-8"))
        dash = (ROOT / "artifacts/report/dashboard.html").read_bytes()
        self.assertEqual(len(dash), log["bytes"])
        self.assertEqual(hashlib.sha256(dash).hexdigest(), log["sha256"])
        self.assertEqual(log["sections"], SECTION_ORDER)
        self.assertEqual(log["images_embedded"], 33)
        self.assertNotIn(b"\r\n", dash)
        self.assertTrue(dash.startswith(b"<!DOCTYPE html>"))

    def test_embedded_docs_match_disk(self) -> None:
        text = (ROOT / "artifacts/report/dashboard.html").read_text(encoding="utf-8")
        for rel in (
            "docs/OPTIMIZATION_REPORT.md",
            "docs/CRITIC_REPORT.md",
            "docs/DELIVERY_RECORD.md",
            # C3 完成后再加上 docs/CRITIC_REPORT_OPTIMIZATION.md
        ):
            disk = (ROOT / rel).read_text(encoding="utf-8")
            stem = rel.split("/")[-1]
            m = re.search(
                r'<details class="raw"[^>]*><summary>' + re.escape(stem)
                + r'（[^）]*）</summary><pre class="code-block">(.*?)</pre></details>',
                text,
                re.S,
            )
            self.assertIsNotNone(m, msg=f"embedded block not found: {rel}")
            self.assertEqual(html.unescape(m.group(1)), disk)

    def test_cli_help_and_version(self) -> None:
        cases = {
            ("--help",): [
                "prepare-data", "train-encoder", "extract-features", "validate",
                "exp1-features", "exp2-structures", "predict-one", "predict-batch",
                "export-evidence",
            ],
            ("--version",): ["rose-detect 1.0.0"],
            ("predict-one", "--help"): ["--leaf-size"],
        }
        for args, needles in cases.items():
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "rose_detect", *args],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, msg=f"{args}: {proc.stderr}")
            combined = proc.stdout + proc.stderr
            for needle in needles:
                self.assertIn(needle, combined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
```

**验证命令与预期**
- `python -B tests\test_artifacts_integrity.py` → 5 项全过，预计 < 1 s（实测基础：58 个 JSON 0.0097 s、读/哈希 11.37 MB 约 0.02 s、`--help`/`--version`/`predict-one --help` 各约 57–62 ms）。
- 负面验证：把 `artifacts/report/dashboard.html` 复制到临时路径并篡改 1 字节后，对临时副本跑断言应失败（实际测试应使用临时副本，避免改真实 artifacts）。
- 当前状态验证（不改任何文件）：我已用只读脚本确认 58 个 JSON 全部可解析、dashboard 与 build_report.log 的 bytes/sha256 一致、现有 3 个内嵌文档等于磁盘、3 个 CLI 命令 exit 0。

**风险**
- 低。若希望测试更宽松，可把 58 改为 `assertGreaterEqual(len(files), 58)`（已在骨架中）；`fastest_leaf_size_observed == 64` 是当前扫描结果，若重跑叶容量扫描结果变化需要同步（可改为 `in (32, 64)` 或只断言字段存在）。

---

### C6（P2，可选）· `scripts/build_report.py` 增加只读 `--check` 模式与摘要诊断字段

**现状证据**
- `scripts/build_report.py::main` 第 69–80 行无条件调用 `build_dashboard(artifacts_dir, out_path)` 并写出 `--out`；没有只读校验模式。`collect_report_data` 返回的 `missing` / `errors` 也未进入 CLI 摘要（摘要只有 `ok/out/bytes/sha256/sections/images_embedded`）。

**建议修改**
- 在 `argparse` 增加 `parser.add_argument("--check", action="store_true", help="只读校验现有 HTML，不写入")`。
- `--check` 时：
  - 不调用 `build_dashboard`，只调用 `collect_report_data(artifacts_dir)` 读取数据；
  - 若 `out_path` 不存在 → 输出 `{"ok": false, "check": true, "error": "missing out path"}`，exit 1；
  - 读取 `out_path` 字节计算 `bytes`/`sha256`，与 `artifacts/logs/build_report.log`（若存在）比较；统计 section / `data:image` 数量；对 3–4 个内嵌文档做 `html.unescape` 与磁盘对比；
  - 输出 JSON：`{"ok": bool, "check": true, "out": ..., "bytes": ..., "sha256": ..., "build_log_match": bool, "docs_match": bool, "sections": [...], "images_embedded": N}`，exit 0/1。
- 普通构建模式摘要增加 `"missing": len(data.get("missing", []))`、`"errors": data.get("errors", [])`（需要把 `build_dashboard` 内的 `collect_report_data` 结果暴露给 `build_report.py`，或在脚本里先 collect 再 render，或给 `build_dashboard` 增加可选返回）。

**验证命令与预期**
- `python -B scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html --check` → exit 0，JSON 中 `ok=true`、`build_log_match=true`、`docs_match=true`、`images_embedded=33`，耗时约 0.4 s（collect 0.24 s + 读取/哈希 11.37 MB）。
- 篡改临时副本（`Copy-Item artifacts\report\dashboard.html $env:TEMP\dash_tampered.html` 后追加一个字节）再 `--check --out $env:TEMP\dash_tampered.html` → exit 1、`build_log_match=false`。

**风险**
- 低，只读模式不改任何产物；但新增脚本参数不属于 SPEC 的 9 个业务子命令，需在 README 说明它是工程脚本而非模型 CLI。若不希望扩大 CLI 面，C5 已覆盖同等检查。

---

### C7（P2，可选）· CMake/CTest 注册 C11 原生测试

**现状证据**
- `CMakeLists.txt` 共 61 行，没有 `enable_testing()` 或 `add_test()`（`Select-String` 无匹配）；当前 C11 测试只能手动运行 `rose_engine test-ds` / `test-ae`。
- `.\build\rose_engine.exe test-ds` 实测 0.033 s、34/34 通过；`test-ae --e-dist 2.0 --trace` 也是轻量命令。

**建议修改**（`CMakeLists.txt` 末尾）：

```cmake
include(CTest)
if(BUILD_TESTING)
    add_test(NAME rose_engine_test_ds COMMAND rose_engine test-ds)
    add_test(NAME rose_engine_test_ae COMMAND rose_engine test-ae --e-dist 2.0 --trace)
endif()
```

**验证命令与预期**
- `cmake -S . -B build_ctest -DROSE_SANITIZE=ON && cmake --build build_ctest && ctest --test-dir build_ctest --output-on-failure`（Windows MinGW 如需要加 `-G "MinGW Makefiles"`）→ 2/2 tests passed；不修改现有 `build/rose_engine.exe`。
- 注意 CMake 4.x 对旧 `cmake_minimum_required(VERSION 3.16)` 可能发出兼容性警告；`CMakeLists.txt` 当前已固定 3.16，实测环境是 CMake 4.5.2 文档。

**风险**
- 低-中：新增 `build_ctest/` 构建目录（需 `.gitignore` 或清理）；不影响现有 `scripts/build.ps1` / `scripts/build.sh`；CTest 不是项目当前主构建路径。

---

## 6. 明确不建议做的方向及理由

1. **不把 Gradio / Streamlit / FastAPI 作为交付报告的主入口**。三者都需要常驻本地服务与浏览器访问（Gradio 默认 `http://127.0.0.1:7860`；Streamlit 需 `streamlit run` 启动本地 server；FastAPI + Jinja2 需要 uvicorn/模板目录）；而当前交付契约是“断网可双击打开的单文件 HTML”，实测 10 章节、33 图内嵌、0 外链、无 `<script src=`/`<link>`。`docs/OPTIMIZATION_REPORT.md` 第 7 节第 2 条也已写明“Web 交互服务（Gradio/FastAPI）……非本次规格必需”。只有未来明确要做“上传图片实时推理”时，才值得在现有 `predict-one` 子命令外薄包一层 FastAPI。

2. **不把主图改用 Plotly 交互图**。Plotly 官方文档原文：“the file is very large (5Mb+) because it contains an inlined copy of the Plotly.js library required to make the figure interactive”；静态导出还需 Kaleido ≥1.0 + 已安装 Chrome/Chromium。当前整页 11,371,469 bytes 已含 8 张 300 DPI PNG（7,215,034 bytes）+ 25 张 JPEG（1,002,417 bytes），换成 Plotly 后单图就可能翻倍增长，还会破坏 SPEC 的 300 DPI PNG 口径与 `tests/test_report.py` 的“零外链 + 33 张 data:image”验证。如需交互，应另做一个独立页面，而不是替换交付报告。

3. **不用 pytest-benchmark / Google Benchmark 替代现有 C11 原生 bench**。pytest-benchmark 官方 README 明确 “This plugin benchmarks functions and only that. If you want to measure block of code or whole programs you will need to write a wrapper function.”；Google Benchmark 是 C++ 库（README 原文 “requires C++17 to build”），会破坏本仓库“纯 ISO C11、MinGW gcc `-std=c11`、无 C++ 依赖”的技术约束，且其时钟/统计口径与 SPEC 冻结的 `rose_engine bench` 3 次 trial 中位数不一致。保留 `rose_engine bench` + `artifacts/optimization/bench_before_distance_unroll.json` 的前后对照即可。

4. **不在必跑测试链引入 Hypothesis**。本机实测 `ModuleNotFoundError: No module named 'hypothesis'`，`requirements.txt` 也未锁定它；现有 66 项 Python 测试 + 34 项 C 测试已覆盖核心路径。若未来想用 property-based testing，应作为可选的 `tests/test_properties.py`（固定 seed、不进主链）。

5. **不强制把 66 项 unittest 测试迁移为 pytest 纯函数风格**。虽然 pytest 9.2.0 已安装且官方文档说明可自动收集 `unittest.TestCase`，但 README §11.1、`artifacts/logs/python_tests.log`、`test_cli_smoke.log` 与 `test_report.log` 记录的命令都是 `python tests\test_*.py`；迁移不会提升覆盖率，反而会让既有日志/文档/命令失效。可保留 pytest 作为额外 runner，但不作为契约。

6. **不新增第 11 个顶级 section（除非同步修改全部契约）**。`tests/test_report.py` 第 39–50 行 `EXPECTED_SECTIONS`、第 670 行 `len(summary["sections"]) == 10`，`README.md` 第 20/554 行、`docs/OPTIMIZATION_REPORT.md` 第 12 行都写死了 10 个章节。增加“成品系统/隔离构建”内容请放在 §9 的 9.4 小节（C4）。

7. **不把 `leaf_raw/*.json`（6 个，共 22,352 bytes）与 `microbench_distance.c` 全量嵌入 HTML**。`leaf_size_sweep.json` 的 `rows` 已经逐项汇总了 6 档数据（含 `raw_bench_json` 路径），全量嵌入只是重复信息并增大报告；如需要可在 `file_index` 中增加路径索引，或在 `<details>` 中折叠文本。

8. **不用 `assert()` / CUnit / GoogleTest 替换 `c/src/rose_tests.c` 的 `TestCtx/t_record` 框架**。POSIX 与 Microsoft 文档均说明 `assert()` 失败会 `abort()`（首个失败即终止），且定义 `NDEBUG` 后断言被编译掉；而现有框架会逐项记录 `{"group":..., "name":..., "passed":..., "detail":...}`，输出结构化 JSON（`test-ds` 34/34），并支持 S1/S2 状态快照。若需要 CTest 集成，用 C7 的 `add_test()` 即可，不必换断言框架。

9. **不增加重跑训练/全量推理/全量预测的慢测试**。现有 `tests/test_cli_smoke.py` 已用真实子进程 + 真实 `rose_engine.exe` 跑完 9 个子命令（本次实测 44.263 s），`tests/test_encoder.py` 本身也需数十秒；新增断言应坚持只读、< 2 s（如 C5 的 58 个 JSON 解析仅 0.0097 s、report 测试约 1.8 s）。也不建议对 `dashboard.html` 做整文件字节哈希断言（`generated_at` 每次重建都会变化，实测仅时间戳不同），应断言结构性内容与内嵌文档相等。

10. **不把 base64 图拆成外部文件或改用 CDN**。`tests/test_report.py` 明确断言 `assertNotIn("http://", text.lower())`、`assertNotIn("https://", text.lower())`、`assertNotIn("<script src=", text)`（第 569–573、728–732 行）；MDN 文档确认 `data:` URL 适用于内嵌二进制数据，且当前 11.37 MB 远低于浏览器限制（Chromium/Firefox 512 MB、Safari 2048 MB）。

---

## 7. 附：本次只读验证记录（命令与真实输出）

```text
> python -B tests\test_report.py
test_real_artifacts_dashboard (__main__.ReportRealArtifactsTests.test_real_artifacts_dashboard) ... ok
test_cli_default_out_path (__main__.ReportSyntheticTests.test_cli_default_out_path) ... ok
test_cli_json_summary (__main__.ReportSyntheticTests.test_cli_json_summary) ... ok
test_collect_preserves_raw_values (__main__.ReportSyntheticTests.test_collect_preserves_raw_values) ... ok
test_no_hardcoded_absolute_paths_in_sources (__main__.ReportSyntheticTests.test_no_hardcoded_absolute_paths_in_sources) ... ok
test_nonexistent_artifacts_dir_does_not_crash (__main__.ReportSyntheticTests.test_nonexistent_artifacts_dir_does_not_crash) ... ok
test_synthetic_dashboard_structure_and_missing_tolerance (__main__.ReportSyntheticTests.test_synthetic_dashboard_structure_and_missing_tolerance) ... ok
----------------------------------------------------------------------
Ran 7 tests in 1.737s

OK
EXIT=0

> python -B tests\test_plots.py
...
----------------------------------------------------------------------
Ran 15 tests in 7.214s

OK
EXIT=0

> python -B tests\test_cli_smoke.py
[CLI-SMOKE] prepare-data: exit=0 elapsed=0.22s ok=True conservation_asserted=True val_aug_count=0 test_aug_count=0 manifest_rows=140 first_test=(5, 0, Original_Rose_leaf_Disease_Dataset/Train/Black Spot/class_0_01.jpg)
[CLI-SMOKE] train-encoder: exit=0 elapsed=7.25s ok=True ckpt_exists=True head_strip_passed=True best_epoch=1 train_rows=125 val_rows=5 test_rows_excluded=10
[CLI-SMOKE] extract-features: exit=0 elapsed=11.79s ok=True results=['deep-frozen', 'deep-trained', 'traditional'] trad_bytes=36744 deep_trained_bytes=144264 deep_frozen_bytes=430984
[CLI-SMOKE] validate: exit=0 elapsed=0.17s ok=True best_k=1 best_beta=0 scaler_exists=True scaler_bytes=6204
[CLI-SMOKE] exp1-features: exit=0 elapsed=1.36s ok=True tracks=['traditional', 'deep_frozen', 'deep_trained', 'deep_trained_orig_only'] fig_acc_exists=True fig_cm_exists=True
[CLI-SMOKE] exp2-structures: exit=0 elapsed=1.75s ok=True verify_differences=0 verify_samples=10 bench_gate_passed=True bench_gate_differences=0
[CLI-SMOKE] predict-one: exit=0 elapsed=6.89s ok=True compare_equivalent=True compare_differences=0 leaf_size=2 neighbors=1 pred_label=0 trace_exists=True fig_exists=True pred_json_exists=True
[CLI-SMOKE] predict-batch: exit=0 elapsed=5.72s ok=True cm_verification_passed=True online_offline_passed=True total=10 correct=10 accuracy=1 pred_csv_exists=True cm_csv_exists=True graph_json_exists=True
[CLI-SMOKE] export-evidence: exit=0 elapsed=9.01s ok=True head_strip_static_audit_passed=True figures_present=['fig1_system_flow', 'figS1_balltree_state', 'figS2_heap_state', 'figA1_ae_flow'] source_compliance_passed=True total_elapsed=44.15s
----------------------------------------------------------------------
Ran 9 tests in 44.263s

OK
EXIT=0

> python -B -m rose_detect --version
rose-detect 1.0.0
EXIT=0

> .\build\rose_engine.exe test-ds
command=test-ds ok=True summary={"total":34,"passed":34,"failed":0}
EXIT=0 (elapsed=0.033s)

> .\build\rose_engine.exe version
{"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}
EXIT=0
```

只读统计（Python 直接读取，不写仓库）：
- `artifacts/report/dashboard.html`：11,371,469 bytes；SHA-256 `f7865a86563829d8a38d4d00d4c28bea92fb21fc70d035e704e50be472b84ed5`；10 sections、33 `data:image`（8 PNG + 25 JPEG）、67 tables、18 details、`（未提供）` 14 次、`http://` 0 次、`https://` 0 次、`<link` 0 次、`<script src=` 0 次。
- `artifacts/**/*.json`：58 个文件，总计 562,412 bytes，全部 `json.loads` 成功，耗时 0.0097 s。
- `collect_report_data` 0.2374 s；`render_dashboard_html` 0.0815 s；`build_dashboard`（临时目录）0.3289 s。
- `rose_detect.cli.build_parser()` 内省 9 个子命令，耗时 13.4 ms。
- `build/rose_engine.exe`：248,940 bytes，SHA-256 `41d379312faaa2dfb6abcc26bcf7ffef94397b9f9c28e84b6175169687a5c92f`。
- 本次未修改任何文件（`__pycache__` 目录数实测为 0；`artifacts/report/dashboard.html` 哈希保持 `f7865a...` 未变）。
