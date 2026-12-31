# 代码级对比报告：MSZ047/datastructure vs 本项目（v1.3.0）

> 对比对象：`https://github.com/MSZ047/datastructure`，`main` 提交 `6afe21c49994c917303d2ddad166f62272373559`（2026-12-31）。
> 对比方法：逐模块阅读双方 C / Python / CMake / CI 源码，结论均带 `文件:行号` 证据；本轮只采纳可验证的代码级改进，不复制对方代码。

## 1. 算法层对比

### 1.1 KNN 分类核心

| 维度 | 对方（`src_c/`） | 本项目（`c/`、`rose_detect/`） | 结论 |
| --- | --- | --- | --- |
| 距离函数 | `knn.c:39` `euclidean_distance`：逐维 float→double 累加、末尾单次 `sqrt`，两个后端共用 | `rose_scaler.c:40` `rose_l2_distance`：双精度四路累加 + 单次 sqrt（另有可选 AVX2 分支 `rose_scaler.c:19`，默认不启用） | 等价精度；我方多可选加速路径 |
| 检索后端 | 2 种：手写归并全排序 `knn.c:164` + 定容大根堆 `knn.c:218` | 3 种：Linear+Heap / BallTree+Heap（`rose_balltree.c:637` `bt_search_node` 环形边界剪枝）/ FullSort+Heap；`rose_engine.c:501` `rose_engine_predict_vector_traced` 统一入口 | **我方多球树后端**，且 490 样本三模式等价门禁 0 差异 |
| 投票/破平 | `knn.c:291` `vote_neighbors`：票数 → 距离和（`DIST_EPS`）→ 小类号 | `rose_engine.c:330` `rose_classify_from_neighbors`：score 容差 → 距离和容差 → 小类号，三级 `tie_break_level`；含类先验 β 与 equal-vote 变体 | 我方多类先验与可观测破平层级 |
| 选 K 规则 | `knn.c:428` `knn_select_k`：合格候选 `k<=n_train`，并列取**较大** K（`knn.c:515`） | `rose_engine_main.c:430` `cmd_select_k`：VAL 网格 14 组，按 SPEC 破平规则取**较小** K（`K*=1, β*=0.0`） | 规则差异属规格约定，保留我方 |
| 样本编号 | 字符串 `sample_id`（`SAMPLE_ID_MAX`） | `uint32_t sample_id` + 派生 display id（`rose_format_display_id`） | 我方哈希/比较常数更小，不迁移 |
| 操作计数 | `OpsCounter` 统一口径（dist_calcs/comparisons/swaps_or_moves/extra_bytes） | `OpsCounter` 同口径（`rose_types.h`），`heap_item_worse` 每次比较 +1 | 等价 |

### 1.2 数据结构实现

| 结构 | 对方 | 本项目 | 差异结论 |
| --- | --- | --- | --- |
| 大根堆 | `max_heap.c:157` `heap_init`、`:226` `heap_push_or_replace`、`:239` `heap_export_sorted`；固定容量、等距按较小 id 优先 | `rose_heap.c:40` `heap_item_worse`（`|Δdist|>1e-12` 才比 dist，否则比 sample_id）、`:113` `heap_offer`、`:148` `heap_extract_sorted`、`:277` `topk_full_sort`（手写归并） | 等价且我方多 fullsort 参考后端 |
| 哈希表 | `hash_table.c:6` FNV-1a 字符串哈希、`:18` `ht_init`、`:82` `ht_insert`、`:123` `ht_find`、`:143` `ht_delete`（删除后 `recompute_max_chain` 全表重扫）；**无扩容** | `rose_hash.c:6` SplitMix32（uint32 键）、`:17` `hash_init`（本轮补 `SIZE_MAX` 分配守卫）、`:81` `hash_rehash`、`:117` `hash_put`、`:162` `hash_get`、`:188` `hash_delete` | 我方支持可注入哈希/扩容/删除，测试覆盖冲突链与重哈希 |
| 顺序表 | `seq_list.c` 动态数组 | `rose_seqlist.c` `sl_push/sl_find_linear` | 等价 |
| 度量球树 | 无 | `rose_balltree.c` `bt_build`、`bt_split_leaf`、`bt_search_node:637`、`bt_verify_invariants`；`rose_tests.c` 含 2D/256D 等价、零散布退化、边界剪枝等 6 项测试 | **我方独有** |
| 混淆图 | `confusion_graph.c:31` `cg_build_from_cm`、`:115` `cg_verify_conservation`、`:193` `cg_bfs_reachability`、`:256` `cg_dfs_all_paths`（直接打印 FILE） | `rose_graph.c` 同名算法，另返回结构化数组（`cg_top_edges` / `cg_mutual_pairs` / `cg_dump_json`） | 我方接口可被 JSON 与测试直接断言 |

### 1.3 数据 IO、缩放与协议

| 维度 | 对方 | 本项目 | 结论 |
| --- | --- | --- | --- |
| 特征文件 | `RFEAT001`（24B 头 + float32 行），`data_io.c:50` 有 `SIZE_MAX` 溢出守卫 | `ROSEFEAT` 特征库（64B 头 + ids/features/labels/splits）与 `ROSEQRY1` 查询向量；`rose_bank.c` 校验 magic/version/track/dim/dtype/精确大小 | 等价；**本轮为我方 `rose_bank.c` 补 uint64 溢出守卫** |
| 标准化 | `src_py/normalize.py`（仅 train 拟合） | `rose_scaler.c` C11 实现：仅 TRAIN 拟合、零方差保护、Fisher 加权、L2 归一化；`fit-scaler` 子命令 + 4 项 C 测试 | 我方在引擎内完成，可被 C/Python 共用 |
| 标签映射 | `label_map.c` 兼容 `Black Sport` 拼写 | `rose_label_map.c` 同兼容 + 2 项测试 | 等价 |
| 混淆矩阵工具 | `cm_from_csv.c`：`sscanf("%23[^,],%d,%d")` 宽松解析，`atoi` 无范围校验，固定 3 列顺序 | **本轮新增** `rose_cm_csv.c` + `cm-from-csv` 子命令：严格表头列名解析（列顺序任意，支持 `true_id/pred_id` 别名）、严格数字解析、坏行计数、误分 CSV、筛对 JSON；`c/tests/test_rose_cm_csv.c` | 补齐能力且更严格 |

### 1.4 错误处理与输入校验（本轮发现并修复的真实差距）

| # | 差距（对方做法 → 我方旧实现） | 本轮修复 | 证据 |
| --- | --- | --- | --- |
| 1 | 对方 `data_io.c:82` `parse_u32_strict` 逐字符数字校验；我方 `strtoul/strtod` 接受前导空白、`+`、十六进制浮点（`0x1p0`） | `parse_u32`/`parse_int`/`parse_double_str` 改为严格解析（拒绝空白/`+`/`0x`，显式溢出检查） | `rose_engine_main.c:77/97/127` |
| 2 | 对方严格解析 CSV；我方 `strtok` 会吞掉空项并把 `1,,3` 当 `[1,3]`，超过 `max_n` 静默截断 | `split_csv_u32/double` 改为显式逗号扫描：空项、超长项、超额项一律报错；`verify-equiv --modes` 同 | `rose_engine_main.c:374` 起；测试 `test_rejects_empty_items_and_overflow_in_csv_lists` |
| 3 | 对方 `data_io.c:50` 与 `hash_table.c:18` 有 `SIZE_MAX` 溢出守卫；我方 `rose_bank.c` 直接相乘、`hash_init` 未守卫、`rose_engine.c` 桶数倍增可能溢出 | 特征库期望大小改用 uint64 计算并判 `> SIZE_MAX`；`hash_init` 加 `bucket_count > SIZE_MAX/sizeof(ptr)`；桶数倍增加 `UINT32_MAX/2` 守卫 | `rose_bank.c`、`rose_hash.c:17`、`rose_engine.c:80` |
| 4 | 我方 `cmd_verify_equiv` 的 `calloc` 未判空（OOM 时解引用 NULL） | 全部检查并清理返回 `ROSE_ERR_OUT_OF_MEMORY` | `rose_engine_main.c:668` 起 |
| 5 | 对方有 `cm-from-csv`（预测 CSV 重建混淆矩阵）；我方只有 predict-batch 直接写 CM | 新增 `cm-from-csv` 子命令与 C 模块（严格表头、坏行计数、误分 CSV、筛对 JSON；坏行存在时 exit 3） | `c/src/rose_cm_csv.c:46`、`:207`；`rose_engine_main.c:2496` |

## 2. 框架层对比

| 维度 | 对方 | 本项目（v1.3.0） | 结论 |
| --- | --- | --- | --- |
| 构建 | `CMakeLists.txt` + `ENABLE_SANITIZERS`（:8）+ 5 个 ctest 目标（:88/:105/:120/:134/:148） | `CMakeLists.txt` + `ROSE_SANITIZE` + **本轮新增** `include(CTest)` 与 4 个 ctest 目标（`rose_engine_version`、`rose_engine_test_ds`、`rose_engine_test_ae`、`rose_cm_csv`），以及 `c/tests/test_rose_cm_csv.c` 独立单测可执行文件 | 补齐 CTest 框架，粒度对齐 |
| CI | `.github/workflows/ci.yml`：Ubuntu（Release + ASan）与 Windows 双 job | **本轮新增** `.github/workflows/ci.yml`：Ubuntu Release 构建 + ctest、ASan 构建 + ctest（与本地 WSL 实跑命令一致）；未加 Windows job（我方 CMake 无 MSVC 分支，Windows 本地用 MinGW `build.ps1` 验证） | 补齐 CI；Windows 路径如实说明 |
| C 测试 | `ds_selftest.c` 约 48 项 + 5 个模块级 ctest | `rose_tests.c` 34 项（`test-ds`）+ 1 个模块级 ctest（cm_csv） | 覆盖等价；数量不硬凑 |
| Python 测试 | `tests/test_integration.py` 22 项 | 140 项（本轮新增 `test_code_level_fixes.py` 6 项：严格参数、cm-from-csv 合成/真实回环） | 我方覆盖更广 |
| Python 编排 | `src_py/` 17 模块（demo_cli、plots、assemble_report 等） | `rose_detect/` 18 模块（console、preflight、encoder、predict、report 等） | 我方独有离线控制台、环境预检、拒识 |

## 3. 本轮代码改动清单

| 文件 | 改动 | 验证 |
| --- | --- | --- |
| `c/cli/rose_engine_main.c` | 严格 `parse_u32/parse_int/parse_double_str`；严格 CSV 列表与 `--modes` 解析；`verify-equiv` 分配判空；新增 `cm-from-csv` 子命令 | `tests/test_code_level_fixes.py`；WSL CMake ctest |
| `c/src/rose_bank.c` | 特征库期望大小 uint64 溢出守卫 | 同上 |
| `c/src/rose_hash.c` | `hash_init` 桶数组分配守卫 | 同上 |
| `c/src/rose_engine.c` | 桶数倍增溢出守卫 | 同上 |
| `c/include/rose_cm_csv.h`、`c/src/rose_cm_csv.c` | 预测 CSV → 混淆矩阵/误分 CSV/筛对（严格表头与字段校验） | `test_rose_cm_csv` ctest + `test_code_level_fixes.py` |
| `c/tests/test_rose_cm_csv.c` | 独立 C 单测可执行文件（4 项检查） | ctest `rose_cm_csv` |
| `CMakeLists.txt` | 加入 `rose_cm_csv.c`、CTest 4 目标 | WSL Release/ASan ctest 4/4 |
| `.github/workflows/ci.yml` | Ubuntu Release + ASan 两套 CMake/CTest | 本地 WSL 实跑同等命令 |
| `tests/test_code_level_fixes.py` | 6 项 Python 回归测试 | pytest |

## 4. 未采纳项与保留差异

- 选 K 平局规则：对方取较大 K，我方按 SPEC 取较小 K —— 规格约定，不改。
- 字符串 sample_id vs uint32：我方 uint32 + 派生 display id，哈希/比较更快，不迁移。
- 对方 Windows CI（MSVC）：我方 CMakeLists 未配置 MSVC 分支，不添加未验证的工作流。
- 对方 `Line A/Line B` 双线说明与 PPTX 自动生成：与本轮代码级对比无关，维持原状。

## 5. 验证证据

- WSL：`cmake -S . -B build` + `ctest` → **4/4 passed**；`-DROSE_SANITIZE=ON` 构建 + `ctest` → **4/4 passed**
- Windows：`scripts/build.ps1` 编译成功（含新 `rose_cm_csv.c`），`test-ds` **34/34**
- `cm-from-csv` 在真实 predict-batch 输出上：valid_rows=490、bad_rows=0、total=490、correct=489、accuracy=0.997959、filter_pair (4,3) → `[2423]`（与已知唯一误分样本一致）
- 全量 pytest：**140 passed, 68 subtests passed**（新增 6 项）
- 严格参数拒绝：`--k ' 1'`、`--ks '1,,3'`、`--modes 'linear,,balltree'`、`--beta 0x1p0` 均返回非零退出码且 `ok=false`
