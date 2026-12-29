# 01 · 精确近邻检索数据结构、索引与 C 语言性能优化调研

- 调研时间：2026-12-29（Asia/Shanghai）
- 工作目录：`C:\Users\13998\OneDrive\Desktop\123`
- 角色：Supervisor–Worker–Critic 编排中的研究 Worker，方向为“精确近邻检索数据结构、索引与 C 语言性能优化”
- 写入范围：**仅本文件** `docs/research/01_retrieval_indexing_c.md`；未修改任何源码、测试、artifacts 或其它文档
- 取证口径：网页结论全部来自本轮真实联网抓取；本地数值全部来自仓库现有 artifacts 或本轮在系统临时目录中复现的命令输出（仓库内未落盘临时文件）

## 0. 结论速览

| 排名 | 候选改进 | 落点 | 关键实测（临时副本，仓库未修改） | 结论 |
| ---: | --- | --- | --- | --- |
| 1 | **C1：AVX2 四路 `double` 距离核 + 运行时派发 + `_mm256_zeroupper()`** | `c/src/rose_scaler.c` → `rose_l2_distance` | MinGW 8.1：Linear 433.153 → **201.288 ms**（2.15×），BallTree 49.615 → **29.750 ms**（1.67×）；WSL GCC 15.2：Linear 442.892 → **163.699 ms**（2.71×），BallTree 45.328 → **21.878 ms**（2.07×）；`verify-equiv` 0 差异、`max_distance_diff=0`；`dist_calcs` 完全不变（8585 / 703.361） | **首选**。数值位级等价；唯一需裁决的是 `<immintrin.h>`/`target("avx2")` 与 SPEC “纯 ISO C11 标准库”字面的关系，可用编译宏默认降级为纯 C11 回退 |
| 2 | **C2：`MetricBallTree` 增加 `float *centers_f32` 镜像，消除 `dist_to_center` 每次查询的 `double→float` 拷贝** | `c/include/rose_balltree.h`、`c/src/rose_balltree.c` → `bt_reserve_nodes` / `bt_build_node` / `bt_compute_leaf_geometry` / `dist_to_center` 等 | 仅 C2（WSL GCC 15.2）：BallTree 45.328 → **40.307 ms**（−11.1%）；C1+C2：MinGW 8.1 BallTree 29.750 → **18.918 ms**（在 C1 之上再降 36.4%，相对基线 2.62×），WSL GCC 15.2 → **17.671 ms**（相对基线 2.57×）；额外内存 **+2,097,160 B**（`balltree_meta_bytes` 4,571,216 → 6,668,376） | **次选（需契约批准）**。位级等价，但新增 `MetricBallTree` 字段触碰 SPEC §5.2 冻结结构；不批准则不做 |
| 3 | **C3：构建开关从 `-O2` 试到 `-O3`（仅 A/B，不碰浮点语义）** | `scripts/build.ps1`、`scripts/build.sh`、`CMakeLists.txt` | MinGW 8.1 基线 `-O3`：Linear 431.503 vs `-O2` 433.153 ms（约 −0.4%），BallTree 46.433 vs 49.615 ms（约 −6.4%）；WSL GCC 15.2 汇编主循环仍为标量 | **可选低优先级**。SPEC §5（`docs/SPEC.md:260`）明确写死 `-O2`，需重新验证全部门禁；不是主收益来源 |
| 4 | **C4：移除查询热路径的逐查询 `malloc/free`（栈上 `scratch`、小 K 的 `q_scaled`/`sorted`）** | `c/src/rose_balltree.c` → `bt_knn_search_traced`（741–747 行）；`c/src/rose_engine.c` → `rose_engine_predict_vector_traced`（515–535 行） | 未单独实测；预期仅为微秒级常数收益，必须用 A/B 验证；不改变 `dist_calcs` | **微优化，工作量小、风险低**；若无稳定可测收益则不保留 |
| 5 | **C5：运行参数 `--leaf-size 64`（零代码改动，不改 SPEC 默认 16）** | CLI 参数；默认 `ROSE_DEFAULT_LEAF_SIZE=16u` | 既有 `leaf_size_sweep.json`：64 为 43.200 ms vs 16 为 47.652 ms（−9.3%），但平均距离 740.70 vs 703.36（+5.3%），6 档门禁全部 PASS | **可选运行配置**，不是源码优化；默认值 16 保持不变 |

**一句话决策**：保持 100% 精确检索与 0 差异门禁不动，优先做 **C1（距离核 AVX2）**；**C2（float 质心镜像）**在获得冻结头文件变更批准后紧随其后；`restrict`、8 路累加器、`-ffast-math`、ANN 近似索引均不建议用于本仓库当前交付路径（证据见 §4 与 §6）。

---

## 1. 当前实现与基线证据（只读盘点）

### 1.1 代码地图

| 文件与位置 | 函数 / 结构 | 当前实现要点 |
| --- | --- | --- |
| `c/src/rose_scaler.c:9-36` | `rose_l2_distance(const float *a, const float *b, uint16_t dim, OpsCounter *ops)` | 四个独立 `double` 累加器 `s0..s3`，循环步长 4，标量尾循环，`sum=(s0+s1)+(s2+s3)`，`ops->dist_calcs += 1` 后 `sqrt(sum)`。所有三种检索后端共用。 |
| `c/src/rose_balltree.c:130-137` | `dist_to_center(point, center, dim, scratch, ops)` | 每次调用把 `double` 质心逐维转成 `float` 写入 `scratch[dim]`，再调用 `rose_l2_distance(point, scratch, dim, ops)`。 |
| `c/src/rose_balltree.c:142-287` | `bt_build_node` | 两最远点划分；质心先算 `double` 再经 `(float)` 舍入存回 `double`：`float cf = (float)(sum / (double)count); center[j] = (double)cf;`（166–167 行）。 |
| `c/src/rose_balltree.c:354-386` | `bt_compute_leaf_geometry` | 动态插入/分裂后重算叶质心（同样经 `float` 舍入，368–371 行）、`radius_min/max` 与 `point_radii`。 |
| `c/src/rose_balltree.c:637-726` | `bt_search_node` | 双边环形下界 `lb = max(0, center_dist - radius_max, radius_min - center_dist)`（648–657 行）；堆满且 `lb > tau + ROSE_DIST_EPS` 整棵剪枝（659 行）；叶内 `\|center_dist - rp\| > tau + ROSE_DIST_EPS` 反三角剪枝（676–690 行）；内部结点**先同时计算左右子质心距离**再按近子优先递归（707–725 行）。 |
| `c/src/rose_balltree.c:728-749` | `bt_knn_search_traced` | 每次查询 `malloc((size_t)tree->dim * sizeof(float))` 分配 `scratch`，算根质心距离，搜索后 `free(scratch)`（741–747 行）。 |
| `c/src/rose_balltree.c:529-632` | `bt_insert` | 下行时比较左右子质心距离（571–572 行），沿路径更新半径与 `count`（580–592 行）；叶尾插入并平移连续数组（595–604 行）。 |
| `c/src/rose_balltree.c:852-861` | `bt_extra_bytes_meta` | 统计 `node_capacity*sizeof(BallNode) + node_capacity*dim*sizeof(double) + sample_capacity*(4+4+1+8) + sizeof(MetricBallTree)`。 |
| `c/include/rose_balltree.h:27-41` | `MetricBallTree` | 冻结字段：`nodes/node_count/node_capacity/centers_pool/perm/sample_ids/labels/reordered_feats/point_radii/n_samples/sample_capacity/dim/leaf_size`。 |
| `c/src/rose_heap.c:40-56,113-139` | `heap_item_worse` / `heap_offer` | 严格全序：先比 `dist`（容差 `ROSE_DIST_EPS`），再比 `sample_id`；定容大根堆维护 `tau = heap_top_dist(heap)`。 |
| `c/src/rose_engine.c:493-631` | `rose_engine_predict_vector_traced` | 每查询 `malloc` `q_scaled`、`heap_init`（`calloc` K 项）、`malloc` `sorted`；按模式分派 `RETRIEVAL_LINEAR_HEAP`（537–561）、`RETRIEVAL_BALLTREE_HEAP`（562–572）、`RETRIEVAL_LINEAR_FULLSORT`（573–599）。 |
| `c/include/rose_types.h:16-23` | 常量 | `ROSE_DIST_EPS=1e-12`、`ROSE_DEFAULT_LEAF_SIZE=16u`、`ROSE_TIE_TOL=1e-12`、`ROSE_MAX_DIM=4096u`。 |

### 1.2 SPEC 冻结契约（必须逐条对照）

- `docs/SPEC.md:260`：**“全部数据结构严格采用 ISO C11（`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`）纯标准库自主实现，禁用变长数组（VLA）、禁用 POSIX 专属头泄露、禁用第三方 C 数据结构库。”**
- `docs/SPEC.md:473-475`：**“唯一底层距离核 `rose_l2_distance(const float *a, const float *b, uint16_t dim, OpsCounter *ops)`：使用 `double` 累加平方差并返回真实欧氏距离 … 同时递增 `ops->dist_calcs`。严格单变量控制红线：所有等价检索后端必须调用完全相同的 `rose_l2_distance` 函数，严禁仅对比较组启用提前终止或独占指令优化。”**
- `docs/SPEC.md:312-366`：`MetricBallTree` 的 `BallNode` / `MetricBallTree` 字段布局、三大不变量、`bt_build` / `bt_insert` / `bt_knn_search` 的精确算法与复杂度口径。
- `docs/SPEC.md:555`：`verify-equiv` **“逐样本核对全量 `TEST` 的预测类别、Top-K 编号序列与距离（误差 ≤ 10⁻⁹），发现任何差异返回非零退出码 `ROSE_ERR_EQUIVALENCE`”**。
- `docs/SPEC.md:558`：`bench` **“先过 100% 等价门禁，再于纯 C11 内部执行 3 次重复计时取中位数”**。
- `docs/SPEC.md:716-717`：**“契约只读铁律：Wave 1/2 全部 Worker 严禁单方面修改 Supervisor 在 Phase 0 冻结的 C11 头文件、二进制文件头与 JSON 协议字段。变更升级仲裁：任何 Worker 发现契约缺陷须向 Supervisor 提交变更申请。”**

结论：任何修改 `MetricBallTree` 字段（C2）都必须走契约变更批准；修改 `rose_l2_distance` 内部实现（C1）不改变对外签名与调用关系，但 `<immintrin.h>` 是否违反“纯标准库”需要显式裁决。

### 1.3 仓库现有实测基线（artifacts 原值）

**`artifacts/exp2/bench.json`（k=1, beta=0, feat_dim=256, leaf_size=16, trials=3, n_train=8585, n_test_queries=490）**

| 指标 | Linear+Heap | BallTree+Heap |
| --- | ---: | ---: |
| 3 次 trial（ms） | 425.1392 / 425.2077 / 424.8910 | 48.6075 / 47.2775 / 47.2277 |
| **中位数（ms）** | **425.1392** | **47.2775** |
| 总距离次数 / 平均每查询 | 4,206,650 / 8585.00 | 344,647 / 703.3612 |
| comparisons | 4,331,600 | 346,751 |
| swaps_or_moves | 8,305 | 2,939 |
| nodes_visited / nodes_pruned | 0 / 0 | 122,846 / 28,533 |
| points_pruned_annular | 0 | 114,293 |
| prune_rate | 0.0 | 0.23226641486088273 |
| avg_ms_per_query | 0.86763102041215312 | 0.096484693869644284 |
| 加速比（Linear / BallTree） | — | **8.992×** |

- 等价门禁：`passed=true, samples_checked=490, differences=0, max_distance_diff=0.0, modes=["linear","balltree","fullsort"]`
- `index_build_ms=97.4553`、`preprocess_ms=0.1144`
- 内存：`shared_base_bytes=9,600,694`、`scaled_train_bytes=8,791,040`、`balltree_meta_bytes=4,571,216`、`balltree_reordered_feats_bytes=16,777,216`、`balltree_total_extra_bytes=21,348,432`、`hash_extra_bytes=411,280`、`seq_extra_bytes=196,664`、`index_meta_bytes=13,970,200`、`index_total_extra_bytes=30,747,416`、`query_stack_heap_bytes=1,072`
- 多规模：`n_train=500/1500/4000/8585` 时 BallTree 平均距离 122.886 / 192.292 / 332.841 / 703.361，prune_rate 0.2112 / 0.2065 / 0.2304 / 0.2323

**`artifacts/exp2/verify_equiv.json`**

- `samples_checked=490`，`modes=["linear","balltree","fullsort"]`
- `differences=0`、`prediction_mismatches=0`、`topk_mismatches=0`、`max_distance_diff=0`、`tolerance=1e-09`
- 三对 pairwise 均 `prediction_mismatches=0, topk_mismatches=0, max_distance_diff=0`
- lookup：`samples_checked=9321, seq_vs_hash_mismatches=0, hash_mismatches=0, seq_comparisons=43445181, hash_comparisons=10685, hits=9321`

**`artifacts/optimization/bench_before_distance_unroll.json`（四路累加优化前归档）**

- Linear 中位数 **591.1430 ms**（trials 542.6247 / 591.1430 / 908.8506）
- BallTree 中位数 **92.3583 ms**（trials 92.3583 / 92.1492 / 94.4217）
- 平均距离与 pruned 计数与 `artifacts/exp2/bench.json` 完全一致（8585.00 / 703.3612；122,846 / 28,533 / 114,293）

**`artifacts/optimization/microbench_distance.txt`（WSL gcc 15.2.0, `-std=c11 -O2`）**

| run | old（单累加器）ms | unroll4（四累加器）ms |
| ---: | ---: | ---: |
| 1 | 51.650 | 38.559 |
| 2 | 52.245 | 38.835 |
| 3 | 50.821 | 42.676 |
| 中位数 | **51.650** | **38.835** |

两组 `acc=2.81174e+06` 一致；四累加器相对单累加器约 1.33×。

**`artifacts/optimization/leaf_size_sweep.json`（6 次真实 bench）**

| leaf_size | Linear 中位数 ms | BallTree 中位数 ms | 平均距离/查询 | prune_rate | 等价门禁 |
| ---: | ---: | ---: | ---: | ---: | :---: |
| 4 | 430.856 | 65.471 | 754.190 | 0.347881 | PASS |
| 8 | 422.294 | 54.943 | 719.237 | 0.276331 | PASS |
| **16（SPEC 默认）** | **427.892** | **47.652** | **703.361** | **0.232266** | **PASS** |
| 32 | 435.115 | 45.250 | 711.457 | 0.197892 | PASS |
| 64 | 431.585 | **43.200** | 740.702 | 0.166645 | PASS |
| 128 | 423.266 | 45.861 | 794.951 | 0.153103 | PASS |

**`artifacts/predict_one/trace_one.json`（单查询 balltree 轨迹，`sample_id=0`）**

- `ops`: `dist_calcs=420`, `nodes_visited=189`, `nodes_pruned=45`, `points_pruned_annular=246`, `comparisons=486`, `swaps_or_moves=3`
- 逐事件解析（本轮只读统计）：内部结点访问 94 次（`VISIT_RIGHT_FIRST=61`、`VISIT_LEFT_FIRST=33`），`LEAF_EVAL=50` 次，`PRUNED_SUBTREE=45` 次（其中叶 29、内部 16）
- 由 `bt_search_node` 源码可知：每次内部结点访问调用 2 次 `dist_to_center`，根结点 1 次 → **质心距离调用 = 1 + 2×94 = 189 次**，占总距离计算 **189/420 = 45.0%**；叶内点距离 = 231 次（55.0%），且 `189 + 231 = 420` 与 `ops.dist_calcs` 精确吻合
- 访问到的最大 `node_id=1286` → 树至少有 1287 个结点（`node_capacity=2048` 可由内存公式反推验证：48×2048 + 8×2048×256 + (4+4+1+8)×16384 + 80 = 4,571,216 字节，与 `bench.json.memory.balltree_meta_bytes` 完全一致）

### 1.4 本轮只读实跑复现（仓库未修改）

环境：

- Windows 11，Intel Core i9-13900HX（24 逻辑核，支持 AVX2；`lscpu` flags 含 `avx2`）
- 官方 `build/rose_engine.exe` 由 MinGW-w64 **gcc 8.1.0** 构建（`C:\mingw64\bin\gcc.exe`；`gcc --version` 输出 `gcc.exe (x86_64-win32-seh-rev0, Built by MinGW-W64 project) 8.1.0`）
- WSL Ubuntu 的 `gcc (Ubuntu 15.2.0-16ubuntu1) 15.2.0` 用于对照编译与汇编检查

命令与原始输出摘要：

```text
$ .\build\rose_engine.exe test-ds
{"command":"test-ds","ok":true,"summary":{"total":34,"passed":34,"failed":0}, ...}
EXIT=0
```

```text
$ .\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
{"command":"verify-equiv","ok":true,"status":0,"k":1,"beta":0,"split":"test","samples_checked":490,"modes":["linear","balltree","fullsort"],"differences":0,"prediction_mismatches":0,"topk_mismatches":0,"max_distance_diff":0,"tolerance":1e-09, ... "lookup_check":{"samples_checked":9321,"seq_vs_hash_mismatches":0,"hash_mismatches":0,"seq_comparisons":43445181,"hash_comparisons":10685,"hits":9321}}
EXIT=0
```

```text
$ .\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out NUL
{"command":"bench","ok":true,"status":0,"out":"NUL","linear_median_ms":445.26489999890327,"balltree_median_ms":50.674800001084805,"linear_avg_dist_calcs":8585,"balltree_avg_dist_calcs":703.36122448979597,"prune_rate":0.23226641486088273,"equivalence_gate":"PASS"}
EXIT=0
```

说明：`--out NUL` 使用 Windows 空设备，未在仓库生成文件；本轮实跑的绝对毫秒（445.265 / 50.675 ms）与归档 `artifacts/exp2/bench.json`（425.139 / 47.277 ms）差异属于机器负载波动，确定性计数完全一致。

### 1.5 本地编译器/汇编实证（`rose_l2_distance`）

均只把汇编输出到 stdout，未在仓库落盘：

| 命令（WSL GCC 15.2） | 观察 |
| --- | --- |
| `gcc -std=c11 -O2 -I c/include -S c/src/rose_scaler.c -o -` | 主循环（四累加器）为标量 `cvtss2sd / subsd / mulsd / addsd`；尾循环被向量化为 `mulpd` 等 |
| 同上但对 `a,b` 加 `restrict` | 与未加 `restrict` 的汇编 `diff` 为空（**IDENTICAL**） |
| `gcc -std=c11 -O3 ...` | 主循环仍是标量，仅尾循环 `mulpd`；共 2 条向量乘 |
| `gcc -std=c11 -O2 -mavx2 ...` | 主循环仍是标量，仅尾循环用到 `vmulpd` |

独立临时微基准（仅用于测量，临时文件已删除；方法同 `artifacts/optimization/microbench_distance.c`，参数 N=8585、D=256、R=64 查询、3 次重复取中位数）：

| 内核（同一临时程序、同一轮运行内成对比较） | 编译器 | 时间（ms/549,440 次距离，中位） | 相对 4 路标量 | 与当前核位级不一致数 |
| --- | --- | ---: | ---: | ---: |
| 4 路 `double` 标量（当前算法），run A | MinGW gcc 8.1.0 `-O2` | 55.406 | 1.00× | 0 |
| AVX2 4 路 `double`，`target("avx2")` 但**无** `_mm256_zeroupper()`，run A | MinGW gcc 8.1.0 `-O2` | 68.564 | **0.808×（更慢）** | 0 |
| 4 路 `double` 标量（当前算法），run B | MinGW gcc 8.1.0 `-O2` | 60.362 | 1.00× | 0 |
| AVX2 4 路 `double`，`target("avx2")` + `_mm256_zeroupper()`，run B | MinGW gcc 8.1.0 `-O2` | 17.935 | **3.366×** | 0 |
| 4 路 `double` 标量（当前算法），run C | WSL gcc 15.2.0 `-O2` | 50.594 | 1.00× | 0 |
| AVX2 4 路 `double`，`target("avx2")`，run C | WSL gcc 15.2.0 `-O2` | 17.911 | **2.825×** | 0 |
| 4 路 `double` 标量，run D（8 路对照程序） | WSL gcc 15.2.0 `-O2 -fno-tree-vectorize` | 59.918 | 1.00× | 0 |
| 8 路 `double` 标量，run D（8 路对照程序） | WSL gcc 15.2.0 `-O2 -fno-tree-vectorize` | 60.371 | **0.992×（无收益）** | 0（该随机数据上） |

注意：MinGW 8.1 下缺失 `_mm256_zeroupper()` 的 AVX2 函数比标量还慢（run A：0.808×），加入 `_mm256_zeroupper()` 后 run B 为 3.366×；这是本轮实测发现的关键实现细节。8 路累加器相对 4 路没有收益（run D：0.992×），且改变求和顺序，因此不建议。

---

## 2. 联网检索记录（Brave Search）

说明：当前会话 `web_search` 不可用（按任务要求未使用）。全部检索均通过 `web_fetch` 访问 `https://search.brave.com/search?q=...`；以下 7 组查询全部返回 **HTTP 200**。Brave 结果页使用 `/go/v1/...` cloaked 跳转链接，下面给出结果页显示的目标 URL/面包屑（无法从 cloaked link 解析完整路径时保留域名+面包屑原文）。

### Q1

- 查询：`exact nearest neighbor ball tree pruning lower bound`
- 完整 URL：`https://search.brave.com/search?q=exact+nearest+neighbor+ball+tree+pruning+lower+bound`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **Ball Tree With Exact k-NN Queries | PracHub Interview Question** — `https://prachub.com`（面包屑：`home › interview questions › machine learning › ball tree with exact k-nn queries`；Brave cloaked link）
  2. **Lightweight-Yet-Efficient: Revitalizing Ball-Tree for Point-to-Hyperplane** — `https://arxiv.org/pdf/2302.10626`
  3. **Lightweight-Yet-Efficient: Revitalizing Ball-Tree for Point-to-Hyperplane Nearest Neighbor Search** — `https://arxiv.org/html/2302.10626v1`

### Q2

- 查询：`FAISS HNSW IVF PQ approximate nearest neighbor tradeoffs`
- 完整 URL：`https://search.brave.com/search?q=FAISS+HNSW+IVF+PQ+approximate+nearest+neighbor+tradeoffs`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **Vector Search with FAISS: Approximate Nearest Neighbor (ANN) Explained - PyImageSearch** — `https://pyimagesearch.com`（面包屑：`home › blog › vector search with faiss: approximate nearest neighbor (ann) explained`）
  2. **HNSW vs IVF vs PQ: ANN Index Algorithms Compared** — `https://metricgate.com/blogs/hnsw-vs-ivf-vs-pq-ann-indexes/`
  3. **Curiosity - Approximate nearest neighbor search: how HNSW, IVF, product quantization and hashing trade recall for speed** — `https://blog.curiosity.ai/blog/2025-09-ann-hnsw-ivf-pq-lsh`

### Q3

- 查询：`C distance function loop unrolling double accumulator performance`
- 完整 URL：`https://search.brave.com/search?q=C+distance+function+loop+unrolling+double+accumulator+performance`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **GitHub - acolomitchi/UnrollingAndLocality: Experiments in C++ on the effects on performance of 'template loop unrolling' and 'CPU cache data locality'** — `https://github.com/acolomitchi/UnrollingAndLocality`
  2. **1 1 Program Optimization CSci 2021: Machine Architecture and Organization** — `https://www-users.cse.umn.edu/~smccaman/old-courses/2021/spring2015/smcc-lectures/16-optimization-v2-6up.pdf`
  3. **c++ - Measuring the tradeoff of loop unrolling - Stack Overflow** — `https://stackoverflow.com/questions/77139232/measuring-the-tradeoff-of-loop-unrolling`

### Q4

- 查询：`GCC -O2 vectorization restrict pointer performance`
- 完整 URL：`https://search.brave.com/search?q=GCC+-O2+vectorization+restrict+pointer+performance`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **Vectorization optimization in GCC | Red Hat Developer** — `https://developers.redhat.com/articles/2023/12/08/vectorization-optimization-gcc`
  2. **Optimize Options (Using the GNU Compiler Collection (GCC))** — `https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html`
  3. **Optimization: Restrict Keyword** — `https://ckrisgarrett.github.io/restrict.html`

### Q5

- 查询：`ball tree vs kd-tree vs vp-tree exact nearest neighbor high dimensions`
- 完整 URL：`https://search.brave.com/search?q=ball+tree+vs+kd-tree+vs+vp-tree+exact+nearest+neighbor+high+dimensions`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **1.6. Nearest Neighbors — scikit-learn 1.10.0 documentation** — `https://scikit-learn.org/stable/modules/neighbors.html`
  2. **Benchmarking Nearest Neighbor Searches in Python | Pythonic Perambulations** — `https://jakevdp.github.io/blog/2013/04/29/benchmarking-nearest-neighbor-searches-in-python`
  3. **Exact and/or Fast Nearest Neighbors** — `https://arxiv.org/pdf/1910.02478`

### Q6

- 查询：`VP-tree vantage point tree nearest neighbor exact search pruning`
- 完整 URL：`https://search.brave.com/search?q=VP-tree+vantage+point+tree+nearest+neighbor+exact+search+pruning`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **What is a VP-tree? – Hierarchical Navigable Small World** — `https://hierarchicalnavigablesmallworld.com/docs/alternative-ann-techniques/vp-tree`
  2. **VP-tree: Content-Based Image Indexing © Il'ya Markov TP♣ PT** — `https://ceur-ws.org/Vol-256/submission_12.pdf`
  3. **Vantage-point tree - Wikipedia** — `https://en.wikipedia.org/wiki/Vantage-point_tree`

### Q7

- 查询：`SIMD AVX2 Euclidean distance float C benchmark`
- 完整 URL：`https://search.brave.com/search?q=SIMD+AVX2+Euclidean+distance+float+C+benchmark`
- HTTP 状态：**200**
- 前 3 条结果：
  1. **SimSIMD/README.md at main · nairihar/SimSIMD · GitHub** — `https://github.com/nairihar/SimSIMD/blob/main/README.md`
  2. **GitHub - Cimorexave/simd-bind-sb: Using SIMD instructions, multithreading, and combination of other practices inlcuding benchmarks for High Performance Computing (HPC) Optimizations.** — `https://github.com/Cimorexave/simd-bind-sb`
  3. **c++ - OpenMP SIMD Euclidean Distance - Code Review Stack Exchange** — `https://codereview.stackexchange.com/questions/167501/openmp-simd-euclidean-distance`

---

## 3. 一手来源笔记

### 3.1 精确近邻与度量树

#### S1 · scikit-learn《1.6. Nearest Neighbors》

- URL：`https://scikit-learn.org/stable/modules/neighbors.html`
- 抓取状态：**HTTP 200**
- 原文关键句：
  - “To address the inefficiencies of KD Trees in higher dimensions, the ball tree data structure was developed. Where KD trees partition data along Cartesian axes, ball trees partition data in a series of nesting hyper-spheres.”
  - “A ball tree recursively divides the data into nodes defined by a centroid C and radius r, such that each point in the node lies within the hyper-sphere defined by r and C. The number of candidate points for a neighbor search is reduced through use of the triangle inequality: |x+y| ≤ |x| + |y|”
  - “With this setup, a single distance calculation between a test point and the centroid is sufficient to determine a lower and upper bound on the distance to all points within the node. Because of the spherical geometry of the ball tree nodes, it can out-perform a KD-tree in high dimensions, though the actual performance is highly dependent on the structure of the training data.”
  - “Brute force query time grows as O[D N]”
  - “Ball tree query time grows as approximately O[D log(N)]”
  - “KD tree query time changes with D in a way that is difficult to precisely characterise. For small D (less than 20 or so) the cost is approximately O[Dlog(N)], and the KD tree query can be very efficient. For larger D, the cost increases to nearly O[DN], and the overhead due to the tree structure can lead to queries which are slower than brute force.”
  - “Currently, algorithm = 'auto' selects 'brute' if any of the following conditions are verified: … D > 15 …”
  - “For leaf_size approaching 1, the overhead involved in traversing nodes can significantly slow query times. For leaf_size approaching the size of the training set, queries become essentially brute force. A good compromise between these is leaf_size = 30, the default value of the parameter.”
  - “As leaf_size increases, the memory required to store a tree structure decreases. This is especially important in the case of ball tree, which stores a D-dimensional centroid for each node. The required storage space for BallTree is approximately 1 / leaf_size times the size of the training set.”
- 对本仓库意义：直接印证 `MetricBallTree` 的双边下界（外球半径 + 内空心半径）和叶内暴力扫描设计；同时说明高维球树性能高度依赖训练数据结构（本仓库 `prune_rate=0.2323`、平均距离 703.36/8585 即此）。
- 注：API 页 `https://scikit-learn.org/stable/modules/generated/sklearn.neighbors.BallTree.html` 本轮同样抓取返回 **HTTP 200**，但页面主体被站点导航截断，以上具体机制均取自上引用户指南正文。

#### S2 · arXiv:2302.10626《Lightweight-Yet-Efficient: Revitalizing Ball-Tree for Point-to-Hyperplane Nearest Neighbor Search》

- URL：`https://arxiv.org/abs/2302.10626`（**HTTP 200**）、`https://arxiv.org/html/2302.10626v1`（**HTTP 200**）
- 原文关键句：
  - Abstract：“A simple branch-and-bound algorithm with a novel lower bound is first developed on Ball-Tree for performing P2HNNS. Then, a new tree structure named BC-Tree, which maintains the Ball and Cone structures in the leaf nodes of Ball-Tree, is described together with two effective strategies, i.e., point-level pruning and collaborative inner product computing.”
  - Abstract：“Experimental results over 16 real-world data sets show that Ball-Tree and BC-Tree are around 1.1∼10× faster than NH and FH, and they can reduce the index size and indexing time by about 1∼3 orders of magnitudes on average.”
  - Intro：“Even though tree-based methods suffer from the curse of dimensionality for exact queries [68, 10], their approximate versions have great potential to deal with high-dimensional similarity search”
  - Section III-A：“The data structure of Ball-Tree itself is simple yet lightweight, i.e., it only requires a center and a radius to maintain a ball. As such, Ball-Tree is extremely fast to construct, which takes roughly linear time only.”
- 对本仓库意义：证明球树 + 分支定界下界在高维是可以工作的，但论文也明确承认精确查询受维度灾难影响；本仓库的 9× 加速来自 256 维微调深度度量特征的强聚团结构 + 叶内反三角剪枝。BC-Tree 的“叶内点级下界/协作内积”是未来可借鉴方向，但会改变冻结结构和计数，不作为本轮候选。

#### S3 · arXiv:1910.02478《Exact and/or Fast Nearest Neighbors》

- URL：`https://arxiv.org/abs/1910.02478`（**HTTP 200**）、`https://arxiv.org/html/1910.02478v2`（**HTTP 200**）
- 原文关键句：
  - Abstract：“Prior methods for retrieval of nearest neighbors in high dimensions are fast and approximate--providing probabilistic guarantees of returning the correct answer--or slow and exact performing an exhaustive search.”
  - Section 1.1：“Exact methods, such as KD-trees [1975], VP-tree [1993] and cover-trees [2006], only work well in low dimensional settings (such as graphics with 3-dimensions).”
  - Section 1.1：“The difficulty with these exact methods in high dimensional settings—such as used with machine learning methods—is that clustering of vectors into different branches is incapable of eliminating regions of the search space. Essentially, the distance between the nearest neighbor and the furthest neighbor vanishes making it impossible to prune branches of the search tree.”
- 对本仓库意义：说明精确度量树在高维的劣化机理（最近/最远距离差消失），支持“保留球树 + 优化常数因子”，而不把 KD-Tree/VP-Tree 当作替代方案；也说明 0 差异门禁下不能转向概率性 ANN。

#### S4 · Wikipedia《Vantage-point tree》

- URL：`https://en.wikipedia.org/wiki/Vantage-point_tree`
- 抓取状态：**HTTP 200**
- 原文关键句：
  - “A vantage-point tree (or VP tree) is a metric tree that segregates data in a metric space by choosing a position in the space (the “vantage point”) and partitioning the data points into two parts: those points that are nearer to the vantage point than a threshold, and those points that are not.”
  - “If the recursive use of the algorithm finds a neighboring point n with distance to x that is less than |t − d| then it cannot help to search the other subtree of this node”
  - “The time cost to build a vantage-point tree is approximately O(n log n).”
  - “The time cost to search a vantage-point tree to find a single nearest neighbor is O(log n).”
- 对本仓库意义：VP-Tree 的剪枝机制是单阈值 `|t-d|`；当前 MetricBallTree 已经同时使用外球半径和内空心半径（双边下界）+ 叶内点级反三角剪枝，机制更强；且其理想 `O(log n)` 在高维的假设被 S3 直接否定。

#### S5 · arXiv:1105.0540《Pruning nearest neighbor cluster trees》

- URL：`https://arxiv.org/abs/1105.0540`
- 抓取状态：**HTTP 200**
- 原文关键句：“Our second and perhaps most important contribution is the following finite sample guarantee. We carefully work out the tradeoff between aggressive and conservative pruning and are able to guarantee the removal of all spurious cluster structures at all levels of the tree while at the same time guaranteeing the recovery of salient clusters.”
- 说明：该文讨论的是 k-NN 聚类树剪枝的统计权衡，不是度量球树检索实现；**不作为实现依据**，仅记录检索命中情况。它的“激进/保守剪枝权衡”与本仓库 `leaf_size` 扫描的权衡（剪枝率 vs 结点访问/距离数）方向一致。

### 3.2 近似索引（HNSW / IVF / PQ）

#### S6 · Faiss Wiki《Guidelines to choose an index》

- URL：`https://raw.githubusercontent.com/wiki/facebookresearch/faiss/Guidelines-to-choose-an-index.md`
- 抓取状态：**HTTP 200**（另抓取 `https://github.com/facebookresearch/faiss/wiki/Guidelines-to-choose-an-index` 也返回 HTTP 200，但正文被 GitHub 导航截断，故引用 raw wiki 原文）
- 原文关键句：
  - “If you plan to perform only a few searches (say 1000-10000), the index building time will not be amortized by the search time. Then direct computation is the most efficient option. This is done via a `"Flat"` index.”
  - “Do you need exact results? ## Then: `"Flat"` The only index that can guarantee exact results is the IndexFlatL2 or IndexFlatIP. It provides the baseline for results for the other indexes.”
  - “If you have a lots of RAM or the dataset is small, HNSW is the best option, it is a very fast and accurate index. The 4 <= M <= 64 is the number of links per vector, higher is more accurate but uses more RAM. The speed-accuracy tradeoff is set via the `efSearch` parameter. The memory usage is (d * 4 + M * 2 * 4) bytes per vector.”
  - “If somewhat, then `"...,Flat"` … The tradeoff between speed and accuracy is set via the `nprobe` parameter.”
  - “If quite important, then `OPQ_M_D,...,PQ_Mx4fsr` … Therefore the total storage is M/2 bytes per vector.”
  - “If below 1M vectors: `...,IVF_K,...` Where K is 4*sqrt(N) to 16*sqrt(N), with N the size of the dataset. This just clusters the vectors with k-means. You will need between 30*K and 256*K vectors for training (the more the better).”
- 对本仓库意义：明确“只有 Flat 能保证精确结果”，HNSW/IVF/PQ 全部是速度-精度权衡；n=8585 时按 FAISS 自身建议 IVF 的 K 应为 4√N≈371 到 16√N≈1483，训练需要 30K≈11k 到 256K≈380k 向量，已超过本仓库 9321/8585 的样本规模，进一步说明 IVF-PQ 不适合本场景。

#### S7 · Faiss Wiki《Home》

- URL：`https://raw.githubusercontent.com/wiki/facebookresearch/faiss/Home.md`
- 抓取状态：**HTTP 200**
- 原文关键句：
  - “trade precision for speed, ie. give an incorrect result 10% of the time with a method that's 10x faster or uses 10x less memory”
  - “The product quantization (PQ) method … can be seen as a lossy compression technique for high-dimensional vectors, that allows relatively accurate reconstructions and distance computations in the compressed domain.”
- 对本仓库意义：PQ 是有损压缩，无法参与 0 差异门禁。

#### S8 · Faiss Wiki《Brute force search without an index》

- URL：`https://raw.githubusercontent.com/wiki/facebookresearch/faiss/Brute-force-search-without-an-index.md`
- 抓取状态：**HTTP 200**
- 原文关键句：
  - “In the case of `IndexFlat`, the added data is just copied to the index without further encoding or organization.”
  - “When the number of query vectors is limited, the best indexing method is to not index at all and use brute force search.”
- 对本仓库意义：本仓库 `n=8585` 的这次基准是 490 条查询（属于“有限查询”），当索引建造成本（`index_build_ms=97.455`）按查询摊销时才值得建树；但 490 条查询下 BallTree 仍从 425 ms 降到 47 ms，说明建树 97 ms 在 490 条上已被摊销（约每查询 0.2 ms 的建树成本）。这与 FAISS 的经验规则一致，但不改变精确检索的选择。

#### S9 · arXiv:1603.09320《Efficient and robust approximate nearest neighbor search using Hierarchical Navigable Small World graphs》（HNSW）

- URL：`https://arxiv.org/abs/1603.09320`
- 抓取状态：**HTTP 200**
- 原文关键句：
  - “We present a new approach for the approximate K-nearest neighbor search based on navigable small world graphs with controllable hierarchy (Hierarchical NSW, HNSW). The proposed solution is fully graph-based, without any need for additional search structures, which are typically used at the coarse search stage of the most proximity graph techniques.”
  - “Starting search from the upper layer together with utilizing the scale separation boosts the performance compared to NSW and allows a logarithmic complexity scaling. Additional employment of a heuristic for selecting proximity graph neighbors significantly increases performance at high recall and in case of highly clustered data.”
- 对本仓库意义：HNSW 的定位是**近似** KNN（标题与摘要均如此）；即使高召回率也非 100% 精确，无法满足 `verify-equiv` 的 0 差异门禁。

### 3.3 C 距离核、循环展开与多累加器

#### S10 · Stack Overflow 71274300《loop unrolling not giving expected speedup for floating-point dot product》

- URL：`https://stackoverflow.com/questions/71274300/loop-unrolling-not-giving-expected-speedup-for-floating-point-dot-product`（直接抓取 **HTTP 403**）
- 实际取证 URL：`https://api.stackexchange.com/2.3/questions/71274300/answers?site=stackoverflow&filter=withbody`（**HTTP 200**，accepted answer，Peter Cordes，score 2）
- 原文关键句：
  - “Your unroll doesn't help with the FP latency bottleneck: `sum + x + y + z` without `-ffast-math` is the same order of operations as `sum += x;` `sum += y;` ... so you haven't done anything about the single dependency chain running through all the `+` operations. Loop overhead (or front-end throughput) is *not* the bottleneck, it's the 3 cycle latency of `addss` on Haswell, so this unroll makes basically no difference.”
  - “What would work is `sum += u[i]*v[i] + u[i+1]*v[i+1] + ...` as a way to unroll without multiple accumulators, because **then the sum of each group of elements is independent**.”
  - “The other way to solve the problem is with multiple accumulators, allowing all the operations to be FMAs.”
  - “Each element takes 2 loads, and with only 2 load ports, that's a hard throughput bottleneck.”
- 对本仓库意义：解释了当前四路累加器为何有效（打破单条 FP 加法依赖链）；也解释了为什么**仅展开而不拆分累加器**没有用。8 路继续拆分收益为 0（本轮实测 0.992×），因为 4 路已覆盖加法延迟。

#### S11 · Stack Overflow 47989900《Why does "#pragma omp simd" only take big performance improvement in "-O2" under gcc compiler?》

- URL：`https://stackoverflow.com/questions/47989900/why-does-pragma-omp-simd-only-take-big-performance-improvement-in-o2-under`（直接抓取未作为来源）
- 实际取证 URL：`https://api.stackexchange.com/2.3/questions/47989900/answers?site=stackoverflow&filter=withbody`（**HTTP 200**，accepted answer，Peter Cordes，score 10）
- 原文关键句：
  - “`gcc -O3` attempts to auto-vectorize all loops, so using OpenMP pragmas only helps you for loops that otherwise would only auto-vectorize with `-ffast-math`, `restrict` qualifiers, or other obstacles to correctness under all possible circumstances which the compiler has to satisfy for auto-vectorization of pure C.”
  - “`gcc -O2` does not enable `-ftree-vectorize`, so you only get auto-vectorization if you use OpenMP pragmas to ask for it on specific loops.”（历史版本行为）
- 对本仓库意义：说明 GCC 对 `-O2/-O3` 的向量化行为随版本变化；且纯 C 浮点归约在没有 `-ffast-math`/`-fassociative-math` 时难以被自动向量化。本轮实测 GCC 15.2 `-O2` 已启用向量化（见 S12/S13），但 `rose_l2_distance` 主循环仍为标量。

#### S12 · Stack Overflow 77139232《Measuring the tradeoff of loop unrolling》

- URL：`https://stackoverflow.com/questions/77139232/measuring-the-tradeoff-of-loop-unrolling`（直接抓取未成功，使用 API）
- 实际取证 URL：`https://api.stackexchange.com/2.3/questions/77139232/answers?site=stackoverflow&filter=withbody`（**HTTP 200**，accepted answer，Peter Cordes，score 3）
- 原文关键句：
  - “But at `-O2` / `-O3` when auto-vectorization is enabled for clang, **manual unrolling usually makes compilers do worse when auto-vectorizing**.”
  - “In the actual compiler-generated asm (*not* the C++ source), one of the tradeoffs of loop unrolling is larger I-cache footprint. You can't measure the cost of that with a microbenchmark where only the unrolled loop runs; microbenchmarks in repeat loops make complicated implementations of loops like this or `memcpy` look good.”
  - “Another cost is that you might have more cleanup work to do for odd `count`, if your function needs to be correct for all possible `count` values (unlike your test case).”
- 对本仓库意义：当前 `rose_l2_distance` 已有 4 路展开 + 尾循环，继续加 8 路展开会增加代码体积与尾部分支，且实测无收益。

#### S13 · NumKong（原 SimSIMD）README

- URL：`https://raw.githubusercontent.com/ashvardanian/SimSIMD/main/README.md`（**HTTP 200**；仓库现名 NumKong）
- 原文关键句：
  - “Avoid loop unrolling and scalar tails.”
  - “Modern CPUs already "unroll" in hardware. Out-of-order engines with reorder buffers of 320–630 entries (Zen 4: 320, Golden Cove: 512, Apple Firestorm: ~630) can keep a dozen of loop iterations in-flight simultaneously.”
  - “Renaming cannot shorten a single accumulator's dependency chain, but beyond the first few hundred bytes the loads set the pace, not that chain.”
  - “Agner Fog also recommends: "avoid loop unrolling where possible in order to economize the use of the micro-op cache".”
  - “Serial tails are a correctness hazard. The leftover elements after the last full SIMD chunk run through a scalar loop that silently drops FMA fusion, compensated accumulation, and saturating arithmetic — producing results with different numerical properties than the SIMD body.”
  - “For `f32`, widening to Float64 gives 5–10× lower error.”
  - “Float32 — SIMD implementations load Float32 values, upcast to Float64 for full-precision multiplication and accumulation, then downcast only during finalization.”
- 对本仓库意义：支持“保持 `double` 累加、用 SIMD 加速 float→double 转换与 4 路 double 乘加”的路线；也提醒不要盲目展开/不要破坏尾部正确性（当前尾循环必须保留）。

#### S14 · Cloudflare Blog《Computing Euclidean distance on 144 dimensions》

- URL：`https://blog.cloudflare.com/computing-euclidean-distance-on-144-dimensions/`
- 抓取状态：**HTTP 200**
- 原文关键句：
  - “We settled on using AVX2, with 256 bit vectors. We did this for a simple reason — newer AVX versions are not supported by our AMD CPUs. Additionally, in the past, we were not thrilled by the AVX-512 frequency scaling.”
  - “This AVX2 code improves the performance around 3x”
  - “The problem is that this code is limited by memory bandwidth.”
- 对本仓库意义：SIMD 在距离计算上可获得倍数级提升，但当距离核足够快后，瓶颈会转向内存带宽/树遍历/质心转换；这正是本轮 C1 + C2 组合后 BallTree 进一步提升的原因（C2 去掉 45% 距离调用上的质心转换与额外读写）。

### 3.4 编译器向量化、`restrict` 与浮点语义

#### S15 · GCC《Optimize Options》

- URL：`https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html`
- 抓取状态：**HTTP 200**
- 原文关键句：
  - `-O2` 列表包含 `-ftree-loop-vectorize`、`-ftree-slp-vectorize`、`-fvect-cost-model=very-cheap`
  - `-O3` 额外包含 `-floop-interchange`、`-floop-unroll-and-jam`、`-fpeel-loops`、`-fvect-cost-model=dynamic` 等
  - `-ffast-math`：“This option causes the preprocessor macro `__FAST_MATH__` to be defined. This option is not turned on by any `-O` option besides `-Ofast` since it can result in incorrect output for programs that depend on an exact implementation of IEEE or ISO rules/specifications for math functions. It may, however, yield faster code for programs that do not require the guarantees of these specifications.”
  - `-ffast-math` 切换的集合包括 `-fno-math-errno`, `-funsafe-math-optimizations`, `-ffinite-math-only`, `-fno-rounding-math`, `-fno-signaling-nans`, `-fcx-limited-range`, `-fexcess-precision=fast`
  - `-fno-math-errno`：“Do not set errno after calling math functions that are executed with a single instruction, e.g. `sqrt`. … This option is not turned on by any `-O` option besides `-Ofast` since it can result in incorrect output for programs that depend on an exact implementation of IEEE or ISO rules/specifications for math functions.”
  - `-fassociative-math`：“Allow re-association of operands in series of floating-point operations. This violates the ISO C and C++ language standard by possibly changing computation result. … The default is `-fno-associative-math`.”
  - `-freciprocal-math`：“Allow the reciprocal of a value to be used instead of dividing by the value if this enables optimizations. For example `x / y` can be replaced with `x * (1/y)` … Note that this loses precision …”
  - `-ffp-contract=style`：“The default is `-ffp-contract=off` for C in a standards compliant mode (`-std=c11` or similar), `-ffp-contract=fast` otherwise.”
- 对本仓库意义：`-ffast-math`/`-Ofast` 会放宽 IEEE 语义，与 0 差异门禁和 SPEC 要求冲突；`-O2` 在当前 GCC 中已启用 very-cheap 代价模型的向量化，但不会对 FP 归约重新结合，因此 `rose_l2_distance` 主循环仍标量。

#### S16 · GCC《Auto-vectorization in GCC》

- URL：`https://gcc.gnu.org/projects/tree-ssa/vectorization.html`
- 抓取状态：**HTTP 200**
- 原文关键句：
  - “Vectorization is enabled by the flag `-ftree-vectorize` and by default at `-O3`. To allow vectorization on powerpc* platforms also use `-maltivec`. On i?86 and x86_64 platforms use `-msse/-msse2`. To enable vectorization of floating point reductions use `-ffast-math` or `-fassociative-math`.”
  - Example 9 注释：“/* feature: support summation reduction. note: in case of floats use -funsafe-math-optimizations */”
- 对本仓库意义：直接解释了为什么 `-O2/-O3` 不会把 `rose_l2_distance` 的 `double` 归约自动向量化，以及为什么若要自动向量化归约必须牺牲 IEEE 语义（不可接受）。

#### S17 · Red Hat Developer《Vectorization optimization in GCC》

- URL：`https://developers.redhat.com/articles/2023/12/08/vectorization-optimization-gcc`
- 抓取状态：**HTTP 200**
- 原文关键句：
  - “The `restrict` keyword (or in C++, `__restrict`) can be used to mark pointers so that compiler can assume a lack of data dependencies in a loop that it can't determine that otherwise. `void f4 (int *restrict p, int *restrict q) { for (int i = 0; i < 1024; ++i) p[i] += q[i]; }`”
  - “In other cases, `#pragma GCC ivdep` can be used to assert the loop doesn't contain loop carried lexical backward dependencies which would require a runtime dependency check. However, lexical forward dependencies are ok.”
  - “In the `f1` function, the number of loop iterations is known and divisible by the vectorization factors and there are no data dependencies that would prevent vectorization, so the loop is successfully vectorized even at `-O2` with the very cheap cost model, e.g., on x86-64 with `-msse2` (default) by performing 4 iterations of the loop concurrently, with `-mavx2` 8 iterations or with `-mavx512f` 16 iterations.”
  - “However, vectorization can trigger crashes in broken code. For example, accessing data through unaligned pointers is undefined behavior in C/C++ (unless using, for example, packed structures) in scalar code. However programs often get away with it on many common CPUs which don't trap on unaligned accesses. Vector instructions are often not quite as forgiving and they will trap on misaligned accesses causing the code to crash.”
- 对本仓库意义：`restrict` 解决的是“数组写/读可能重叠”的依赖；`rose_l2_distance` 只有对 `a/b` 的只读访问，没有写回 `a/b`，因此加 `restrict` 不改变依赖分析结果（本地汇编验证完全一致）。Red Hat 关于未对齐访问的警告提醒我们：`_mm_loadu_ps` 必须使用未对齐加载（当前候选使用 `_mm_loadu_ps`，不存在对齐 UB）。

### 3.5 抓取失败 / 受限记录（保持透明）

| URL | 结果 | 处理方式 |
| --- | --- | --- |
| `https://stackoverflow.com/questions/71274300/loop-unrolling-not-giving-expected-speedup-for-floating-point-dot-product` | **HTTP 403** | 改用 Stack Exchange 官方 API（HTTP 200）取证 |
| `https://en.cppreference.com/w/c/language/restrict` | **HTTP 403** | 改用 Red Hat Developer 与 GCC 官方文档 |
| `https://steveomohundro.com/wp-content/uploads/2009/03/omohundro89_five_balltree_construction_algorithms.pdf` | 工具不支持 `application/pdf` | 不引用 PDF 原文；scikit-learn 文档引用该报告 |
| `https://hal.inria.fr/inria-00514462v2/document` → `https://inria.hal.science/inria-00514462v2/document` | 重定向后仍为 `application/pdf`，工具不支持 | 不引用原文；PQ 说明使用 FAISS wiki 的引用 |
| `https://gcc.gnu.org/onlinedocs/gcc/Restrict-Pointer-Types.html` | **HTTP 404** | 改用 GCC Optimize Options + Red Hat |
| `https://raw.githubusercontent.com/wiki/facebookresearch/faiss/Product-quantization.md` | **HTTP 404** | 改用 FAISS Home 的 PQ 说明 |
| `https://search.brave.com/robots.txt`（`mcp__fetch__fetch` 自动探测） | 因 `search.brave.com` 解析到 `198.18.1.94` 被拒绝 | 改用 `web_fetch`，全部 Brave 查询 HTTP 200 |
| `https://prachub.com/home/interview-questions/machine-learning/ball-tree-with-exact-k-nn-queries`（猜测路径） | **HTTP 403** | 不引用该站正文，仅在检索记录中保留 Brave 显示结果 |
| `https://pyimagesearch.com/blog/vector-search-with-faiss-approximate-nearest-neighbor-ann-explained/`（猜测路径） | 连接被重置（ECONNRESET） | 不引用该站正文，仅在检索记录中保留 Brave 显示结果 |

---

## 4. 横向对比表

| 候选结构 / 算法 / 优化 | 机制 | 确定性 / 复杂度保证 | 成熟实现 | 对当前 n=8585、dim=256、0 差异门禁的适用性 | 预期收益（含本轮实测） | 风险 | 是否破坏 SPEC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Exact brute force（Linear+Heap，当前基线）** | 顺序扫描全部 N 个训练向量，调用 `rose_l2_distance`，`heap_offer` 维护前 K | 精确；每查询 O(N·D + N log K)，K=1 时 O(N·D)；本仓库 N=8585、D=256 | FAISS `IndexFlatL2`、scikit-learn `brute` | **适用（基准/回退）**；0 差异基准；当前 425.139 ms（归档）/ 445.265 ms（本轮实跑）/ 433.153 ms（临时 MinGW 8.1 基线） | 无算法收益；作为精确性基线必须保留；`avg_dist_calcs=8585` | 线性增长；N 增大时退化 | 否（SPEC 定义的基准模式） |
| **MetricBallTree + TopKMaxHeap（当前主干）** | 两点最远对划分；双边下界 `max(0,d-r_max,r_min-d)`；叶内 O(1) 反三角剪枝；近子优先；按叶连续重排 | 精确；聚团态约 O(D·log(N/L)+L·D+K log K)，最坏 O((M+N)·D+N log K)；本仓库 `prune_rate=0.232266`、平均距离 703.361/8585 | scikit-learn BallTree；Omohundro TR-89-063；arXiv:2302.10626 | **适用（核心）**；0 差异门禁当前 PASS；47.277 ms（归档）/ 50.675 ms（本轮实跑） | 相对线性 8.99×（归档）；继续优化常数因子（C1/C2）预期可观 | 高维剪枝率仍有限（23.2%）；树结构/叶容量敏感 | 否（SPEC 核心结构；改动须保持不变量与计数） |
| **KD-Tree** | 按单坐标轴超平面递归切分 | 精确；低维约 O(D·log N)，高维趋近 O(D·N)；本仓库 dim=256 ≫ log2(8585)≈13.1 | scikit-learn KDTree | **不适用**；scikit-learn 文档明确 D>15 时 auto 直接选 brute；256 维几乎所有超平面都会被查询球相交 | 预期接近全扫描，低于现有 BallTree | 高维退化；需新结构；改写 SPEC 主结构 | **是**（替换核心结构且无收益） |
| **VP-Tree** | 选 vantage point，按到该点距离阈值二分；查询用 `\|t-d\|` 判断是否搜索另一子树 | 精确；理想 O(log n) 查询、O(n log n) 建树；高维同样受距离集中/树退化影响 | Wikipedia/Yianilos 1993；CEUR-WS 实现；sklearn 无原生 VP-Tree | **不适用**；arXiv:1910.02478 直接指出 KD-tree/VP-tree/cover-tree 只在低维表现好；当前球树已有双边+叶内点级剪枝 | 无证据优于当前 MetricBallTree；实现风险高 | 高维退化；重写核心结构；改变追踪/不变量/计数语义 | **是**（替换核心结构） |
| **HNSW** | 多层可导航小世界近邻图；上层粗搜索、下层贪心扩展 | **近似**（非精确）；摘要声称对数级 scaling；参数 M、efSearch 控制召回/延迟 | FAISS HNSW、HNSWlib、arXiv:1603.09320 | **不适用**；0 差异门禁必失败（近似 KNN 可能漏 true neighbor） | 单查询可极快，但无精确保证；探索成本高 | 破坏 100% 等价；需图内存（FAISS：`(d*4 + M*2*4)` 字节/向量） | **是**（违反等价检索契约） |
| **IVF / IVF-PQ / OPQ** | k-means 粗量化分桶；查询只扫 `nprobe` 个桶；PQ 对向量做有损压缩 | **近似**（nprobe < nlist 时非穷尽；PQ 有损）；FAISS 建议 N<1M 时 K=4√N–16√N、训练需 30K–256K 向量 | FAISS IVF/PQ/OPQ | **不适用**；0 差异门禁必失败；且 n=8585 时 IVF 训练需求（约 11k–380k 向量）超过现有 9321 样本 | 无（精确性不满足）；仅在百万级才体现压缩/延迟收益 | 破坏等价；额外训练参数；PQ 量化误差 | **是**（违反等价检索契约） |
| **AVX2 4-lane double 距离核（C1）** | `_mm256_cvtps_pd` 一次转 4 个 float→double；`vsubpd/vmulpd/vaddpd` 4 个 double 累加器；每 lane 累加顺序与当前 `s0..s3` 完全一致；`_mm256_zeroupper()` 收尾；运行时 `__builtin_cpu_supports("avx2")` 派发，否则回退当前标量核 | **位级精确**（本轮 549,440 个随机距离对 0 个位级不一致；等价门禁 0 差异、`max_distance_diff=0`）；距离次数、结点访问/剪枝计数完全不变 | AVX2 intrinsics；NumKong/SimSIMD 采用 Float32→Float64 累加思路；Cloudflare 经验 | **高度适用**（函数内部实现，签名、调用者、计数均不变）；MinGW 8.1：Linear 433.153→201.288 ms（2.15×）、BallTree 49.615→29.750 ms（1.67×）；WSL GCC 15.2：442.892→163.699 ms（2.71×）、45.328→21.878 ms（2.07×） | **大**：Linear 2.15–2.71×；BallTree 1.67–2.07×；与 C2 组合 MinGW BallTree 49.615→18.918 ms（2.62×） | `<immintrin.h>`/`target("avx2")` 非 ISO C11 标准库；缺少 `_mm256_zeroupper()` 时 MinGW 8.1 反而 0.808×；无 AVX2 CPU 需回退路径；需用 `-DROSE_DISABLE_AVX2_KERNEL` 验证回退；SPEC “纯标准库”字面可能需要裁决 | **不改变对外契约与 SPEC 语义**；仅在 `<immintrin.h>` 是否属于“标准库”上有解释风险（建议默认编译宏可关闭） |
| **float32 质心镜像 `centers_f32`（C2）** | 构建/分裂时把已舍入的 `(float)cf` 同步存入 float 数组；`dist_to_center` 直接调用 `rose_l2_distance(point, centers_f32 + node_id*dim, dim, ops)`，不再逐维转换 | **位级精确**（原 `center[j]` 就是 `(double)(float)`，存入 float 不改变值）；距离次数、剪枝计数不变 | 常规缓存局部性做法；sklearn 文档亦强调每结点存 D 维质心的内存成本 | **适用但触碰冻结头**；单独 WSL GCC 15.2：BallTree 45.328→40.307 ms（−11.1%）；C1+C2：MinGW 49.615→18.918 ms（2.62×）、WSL 45.328→17.671 ms（2.57×） | **中-大**：消除 45.0% 距离调用（trace 实测 189/420）上的 256 次 double→float 拷贝；Linear 不变（无质心距离） | 修改 `MetricBallTree` 结构体（新增 8 字节指针）；`bt_extra_bytes_meta` 需 +`node_capacity*dim*4`；`balltree_meta_bytes` 4,571,216→6,668,376；所有写质心的位置（`bt_build_node`、`bt_compute_leaf_geometry`）必须同步；README 内存表与测试夹具数字会变化 | **是（需批准）**：触碰 SPEC §5.2 冻结结构体；按 §10.4 须 Supervisor 变更申请 |
| **8 路 `double` 累加器** | `s0..s7`，循环步长 8，最后按树形合并 | 数学上精确，但浮点加法顺序改变，不能保证位级一致（本轮 549,440 随机距离上碰巧 0 不一致） | 常见手动展开 | **不推荐**；WSL GCC 15.2 实测 0.992×（无收益）；当前 4 路已覆盖加法延迟 | **无**（实测 60.371 vs 59.918 ms） | 改变求和顺序 → 可能影响末位、`max_distance_diff`；尾部处理更复杂；代码体积增大 | 不改变签名，但改变 `rose_l2_distance` 数值路径，需重新做等价门禁；收益为 0 |
| **`restrict` 指针** | 告诉编译器 `a`/`b` 不重叠 | 精确；不改变运算 | GCC/Clang 标准关键字（C99 起） | **无收益**；`rose_l2_distance` 只读 `a/b`，无写回；GCC 15.2 汇编对比 `IDENTICAL` | **0%**（汇编完全相同） | 若调用者传入重叠指针（当前 API 可能允许）则是 UB；当前所有调用点都是不同数组/查询与数据 | 否（C11 关键字），但不要为此改动 |
| **编译器 `-O3`** | 在 `-O2` 基础上增加 `-floop-interchange`、`-floop-unroll-and-jam`、`-fpeel-loops`、`-fvect-cost-model=dynamic` 等 | 不启用 `-ffast-math` 时仍保持 IEEE 语义；不重新结合 FP 归约（GCC 文档 §S16） | GCC / MinGW GCC 8.1 / Clang | **可选**；MinGW 8.1 临时基线实测：BallTree 46.433 vs 49.615 ms（−6.4%）、Linear 431.503 vs 433.153 ms（约 −0.4%）；WSL GCC 15.2 主循环汇编不变 | 小（可能噪声级）；球树约 6% | SPEC §260 固定 `-O2`；全局代码生成变化，需要完整 `test-ds`/`verify-equiv`/`bench`/ASan 重跑；可能与 C1 交互 | **是（构建契约层面）**：改动冻结的编译选项，需批准 |
| **`-mavx2` / `-march=native`（不加 intrinsics）** | 允许编译器生成 AVX2 指令 | 不改变算法；但自动向量化仍受 FP 归约限制（GCC 文档 §S16） | GCC | **不推荐单独使用**；本地 `-O2 -mavx2` 主循环仍为标量（仅尾循环 `vmulpd`）；二进制可能在无 AVX2 CPU 上非法指令崩溃 | **≈0**（无 intrinsics 时主循环不变） | 可移植性破坏；`-march=native` 绑定构建机；无收益 | **是**（若改冻结构建选项） |
| **`-ffast-math` / `-Ofast` / `-fassociative-math`** | 放宽 IEEE：允许重新结合、无 NaN/Inf 假设、近似倒数等 | **非精确**；可能改变距离、判决、破平；GCC 官方明说可能产生不正确输出 | GCC/Clang | **禁止**；与 0 差异门禁和 SPEC“IEEE/确定性”冲突 | 可能加速 FP 归约向量化，但以正确性为代价 | 可能破坏 `test-ds`、`verify-equiv`、`max_distance_diff`、NaN/错误样本；不可接受 | **是**（违反浮点语义与等价性契约） |
| **`-fno-math-errno` / `-freciprocal-math`** | 不设置 `sqrt` 的 `errno`；用乘倒数替代除法 | `-fno-math-errno` 对 `sqrt` 语义影响小；`-freciprocal-math` 明确损失精度 | GCC | **不推荐**；当前 `sqrt` 已是 `sqrtsd`，无可见收益；`-freciprocal-math` 可能破坏 1e-9 容差 | 预期≈0 | 精度/可移植性风险；GCC 文档说明不代表 IEEE 精确 | 否/是（取决于是否改构建选项；不建议） |
| **`--leaf-size 64`（运行参数，不是代码改动）** | 增大叶容量 → 减少结点数、提高叶内点级剪枝比例；但增加叶内扫描点数 | 精确；6 档门禁全部 PASS；`avg_dist_calcs` 740.70 vs 703.36（+5.3%） | `rose_engine bench/predict-one --leaf-size` 已有参数 | **可选运行配置**；`artifacts/optimization/leaf_size_sweep.json` 实测 43.200 vs 47.652 ms（−9.3%），但平均距离上升 | 约 9%（当前机器实测；不同负载有波动） | SPEC 默认 `ROSE_DEFAULT_LEAF_SIZE=16u`，不能改默认值；高平均距离在更大 N 上可能抵消延迟收益 | 否（仅显式 CLI 参数；不改默认值） |
| **循环交换 / loop interchange / 批量查询分块** | 对嵌套循环重排访存顺序，提升缓存复用 | 不改变算法；单个查询的 `rose_l2_distance` 只有一维 `dim` 循环，没有可交换的嵌套循环；批量查询可把多查询打包复用训练向量 | GCC `-O3` 的 `-floop-interchange`（仅嵌套循环） | **不适用于当前单查询热路径**；`predict-one` 一次只有 1 个查询；bench 是 490 次独立 `rose_engine_predict_vector` 调用，非批量 API | 单查询≈0；批量 API 需重构接口与计数，不在本轮范围 | 复杂化、改变基准口径；收益未测 | 若改 API/bench 则可能破坏 SPEC |
| **多线程 / OpenMP（单查询）** | 多线程拆分 8585 个样本或距离计算 | 不改变精确性（若归并确定），但违背单线程纯 C11 计时口径；单查询并行开销大 | OpenMP / pthread | **不推荐**；bench 逐查询调用，单查询 N=8585 只有 703 次距离，线程开销大于收益；且 SPEC 要求确定性计数器与纯 C11 | 单查询延迟可能变差；bench 总时间可能下降但非产品收益 | 改变基准语义、线程调度不确定性、破坏可复现性 | **是**（若进入主路径/基准） |
| **`bt_knn_search_traced` 栈上 scratch / 查询去 malloc（C4）** | 用 `float scratch[ROSE_MAX_DIM]` 或固定 256/4096 栈缓冲替代每次查询 `malloc/free`；小 K 时 `q_scaled`/`sorted` 同理 | 精确；不改算法与计数 | 常规 C 实现 | **适用（低优先级）**；每查询减少 1–3 次堆分配（490 次查询仅约 1470 次分配） | 预期 <1%，微秒级；必须 A/B 验证 | 栈占用（ROSE_MAX_DIM=4096 → 16 KiB）需确认栈限制；大 K 仍需堆分配回退 | 否（不改签名/结构） |
| **AABB 包围盒额外下界** | 每结点存每维 min/max，用 `max_j gap_j` 作下界，可与球下界取 max | 精确（有效下界）；但每结点额外 O(D) 计算与 O(M·D) 内存 | KD-tree 常用 | **未实测，不推荐优先**；当前球下界已剪 23.2% 结点；高维 box gap 往往稀疏（多数维 gap=0），收益不确定且每次结点评估增加 256 维运算 | 未知，可能更慢 | 内存约 2×D×M×4 字节；构建成本；无证据前不应做 | 若加字段则触碰冻结结构 |
| **float32 累加替代 double** | 用 `float` 累加平方差（SIMD 可 8 路/AVX2） | **非位级精确**；NumKong 文档称 f32 用 f64 累加可降低 5–10× 误差 | FAISS、SimSIMD 等 | **不适用**；会改变距离末位，可能影响 1e-9 门禁与等距破平（`ROSE_TIE_TOL=1e-12`） | 可能更快（8 路 float），但风险不成比例 | 精度损失、门禁可能失败；违反“double 累加”SPEC | **是**（SPEC §6.1 规定 double 累加） |

---

## 5. 可执行候选改进（4–8 项，按建议顺序）

> 以下所有“实测”均来自本轮在**系统临时目录**中对仓库源码副本的编译与运行；仓库源码、测试、artifacts 未做任何修改。临时构建后已清理。
> 复现基线环境：MinGW gcc 8.1.0（与现有 `build/rose_engine.exe` 一致）/ WSL gcc 15.2.0；数据：`artifacts/features/deep_trained/features_deep_trained256.bin`；scaler：`artifacts/exp2/scaler.bin`；参数 `k=1, beta=0.0, leaf_size=16, trials=3`。

### 候选 1（P0，首选）：AVX2 4-lane `double` 距离核 + 运行时派发 + 回退

**文件与函数**

- `c/src/rose_scaler.c:9-36` → `rose_l2_distance`

**修改设想**

在 `rose_l2_distance` 内部增加一个文件内静态 AVX2 内核（用 GCC/Clang 的 `__attribute__((target("avx2")))` 编译，避免全工程启用 AVX2 指令集），运行时用 `__builtin_cpu_supports("avx2")` 派发；无 AVX2 的 CPU 自动走当前 4 路标量核。内核 4 个 double lane 与当前 `s0..s3` 一一对应，末尾 `_mm256_zeroupper()`：

```c
#if (defined(__x86_64__) || defined(_M_X64)) && (defined(__GNUC__) || defined(__clang__)) && !defined(ROSE_DISABLE_AVX2_KERNEL)
#include <immintrin.h>
#define ROSE_HAVE_AVX2_KERNEL 1

__attribute__((target("avx2")))
static double rose_l2_distance_avx2(const float *a, const float *b, uint16_t dim) {
    __m256d acc = _mm256_setzero_pd();          /* lanes = (s0, s1, s2, s3) */
    uint16_t j = 0;
    for (; (uint32_t)j + 3u < (uint32_t)dim; j = (uint16_t)(j + 4u)) {
        __m256d va = _mm256_cvtps_pd(_mm_loadu_ps(a + j));
        __m256d vb = _mm256_cvtps_pd(_mm_loadu_ps(b + j));
        __m256d d = _mm256_sub_pd(va, vb);
        acc = _mm256_add_pd(acc, _mm256_mul_pd(d, d));
    }
    double lanes[4];
    _mm256_storeu_pd(lanes, acc);
    double sum = (lanes[0] + lanes[1]) + (lanes[2] + lanes[3]); /* 与 (s0+s1)+(s2+s3) 相同 */
    for (; j < dim; ++j) {
        double d = (double)a[j] - (double)b[j];
        sum += d * d;
    }
    _mm256_zeroupper();
    return sqrt(sum);
}
#endif

double rose_l2_distance(const float *a, const float *b, uint16_t dim, OpsCounter *ops) {
#if defined(ROSE_HAVE_AVX2_KERNEL)
    if (__builtin_cpu_supports("avx2")) {
        double r = rose_l2_distance_avx2(a, b, dim);
        if (ops != NULL) {
            ops->dist_calcs += 1u;
        }
        return r;
    }
#endif
    /* 现有 4 路 double 标量实现保持不变（含尾部标量循环） */
    ...
}
```

**数值等价论证**

- 当前标量顺序：`s0 += d(j)^2`（j=0,4,8,…），`s1`（j=1,5,9,…），`s2`（j=2,6,10,…），`s3`（j=3,7,11,…），最终 `(s0+s1)+(s2+s3)`。
- AVX2 的 4 个 lane 分别只做上述 4 条累加链，且 `_mm256_mul_pd` 与 `_mm256_add_pd` 分开执行（GCC 默认 `-ffp-contract=off` 对 `-std=c11`，见 S15），所以每条链的舍入顺序与标量完全相同。`_mm256_cvtps_pd` 对 float→double 是精确转换。
- `dim=256` 时主循环恰好 64 次，无尾循环；非 4 倍数时尾循环仍由标量处理。
- 本地随机测试 549,440 对向量，0 个位级不一致；完整 490 样本 TEST 的 `verify-equiv` 0 差异、`max_distance_diff=0`；`test-ds` 34/34。
- 每次调用仍只增加一次 `ops->dist_calcs`；返回前 `_mm256_zeroupper()`，避免 AVX→SSE 转换惩罚（MinGW 8.1 实测无此句会从 3.366× 变成 0.808×）。

**验证命令（真实可执行）**

```powershell
# 1) 编译（与 scripts\build.ps1 相同的选项）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1

# 2) 原生单元/边界测试
.\build\rose_engine.exe test-ds

# 3) 全量 TEST 三模式等价门禁（490 样本）
.\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort

# 4) 官方基准（先备份 artifacts\exp2\bench.json；不要直接用 --out 覆盖正式产物）
.\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out <TEMP_BENCH_JSON>

# 5) 关闭 AVX2 的纯 C11 回退路径也必须过门禁
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Out build\rose_engine_noavx2.exe
```

（最后一条需要构建脚本支持向编译器传 `-DROSE_DISABLE_AVX2_KERNEL`；若不想改 `build.ps1`，可手工在命令行加该宏到 `gcc` 参数，输出到临时目录。）

**预期指标（均为真实可测字段）**

| 指标 | 当前基线（归档 / 本轮实测） | C1 实测（临时副本） | 验收要求 |
| --- | ---: | ---: | --- |
| Linear 中位数 ms | 425.139（`artifacts/exp2/bench.json`）/ 445.265（本轮实跑） | MinGW 8.1：**201.288**；WSL GCC 15.2：**163.699** | < 当前同机构 A/B 基线；`avg_dist_calcs` 必须仍为 8585 |
| BallTree 中位数 ms | 47.277（归档）/ 50.675（本轮实跑） | MinGW 8.1：**29.750**；WSL GCC 15.2：**21.878** | < 当前同机构 A/B 基线；`avg_dist_calcs` 必须仍为 703.36122448979597 |
| `verify-equiv` | 0 差异，max_diff=0 | **0 差异，max_diff=0** | `ok=true, status=0, differences=0, prediction_mismatches=0, topk_mismatches=0, max_distance_diff<=1e-9` |
| `test-ds` | 34/34 | **34/34** | `summary.total=34, passed=34, failed=0` |
| `prune_rate` / `nodes_visited` / `nodes_pruned` / `points_pruned_annular` | 0.232266 / 122,846 / 28,533 / 114,293 | 与基线逐项相同 | 全部不变（证明只改常数因子） |
| 二进制/运行环境 | `build/rose_engine.exe` MinGW 8.1 | MinGW 8.1 与 WSL GCC 15.2 均编译通过 | `-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror` 零警告零错误 |

**风险**

1. **SPEC 字面风险**：`<immintrin.h>` 与 `__attribute__((target("avx2")))` 不是 ISO C11 标准库。保守做法是加编译宏默认关闭（`ROSE_ENABLE_AVX2_KERNEL` 默认 0），或由 Supervisor 确认“平台加速分支 + 纯 C11 回退”符合 SPEC。
2. **CPU 可移植性**：无 AVX2 的 CPU 必须走标量回退；需在编译期（非 x86）与运行期（`__builtin_cpu_supports("avx2")==0`）都验证。二进制仍保持 x86-64 基准指令集。
3. **缺少 `_mm256_zeroupper()` 时 MinGW 8.1 实测变慢 0.808×**，必须保留该调用。
4. **`__builtin_cpu_supports` 初始化**：GCC 要求在使用前完成 CPU 特性初始化；在普通函数中调用由运行时自动完成（不要放在全局构造函数中）。

**回滚方式**

- 删除 `rose_l2_distance_avx2` 与该宏分支，恢复当前 4 路标量 `rose_l2_distance`（文件内其余代码不变），重新编译并跑 `test-ds`、`verify-equiv`、`bench`。由于内核仅在函数内部，回滚不影响任何结构体、二进制格式或 JSON 字段。

**是否破坏 SPEC**：不改变函数签名、所有后端仍调用同一个 `rose_l2_distance`、不改结构体和计数；但“纯标准库”字面需批准。

---

### 候选 2（P1，需契约批准）：`MetricBallTree` 增加 float32 质心镜像

**文件与函数**

- `c/include/rose_balltree.h:27-41` → `MetricBallTree` 末尾新增 `float *centers_f32;`
- `c/src/rose_balltree.c` → `bt_free`（释放）、`bt_reserve_nodes`（分配/扩容拷贝）、`bt_build_node`（写入）、`bt_compute_leaf_geometry`（写入）、`dist_to_center`（直接使用 float 质心调用 `rose_l2_distance`）、所有调用 `dist_to_center` 的位置（`bt_build_node`、`bt_split_leaf`、`bt_insert`、`bt_search_node`、`bt_knn_search_traced`、`bt_verify_node`）、`bt_extra_bytes_meta`（统计增加 `node_capacity * dim * sizeof(float)`）。

**修改设想**

```c
/* rose_balltree.h: MetricBallTree 末尾新增 */
float *centers_f32;  /* float32 mirror of centers_pool; centers_pool 的值本来就是 (double)(float) */

/* bt_build_node / bt_compute_leaf_geometry 写入中心处 */
float cf = (float)(sum / (double)count);
center[j] = (double)cf;
tree->centers_f32[(size_t)node_id * dim + j] = cf;

/* dist_to_center 直接调用统一距离核，不再分配/填充 scratch */
static double dist_to_center(const float *point, const float *center_f32, uint16_t dim,
                              float *scratch, OpsCounter *ops) {
    (void)scratch;
    return rose_l2_distance(point, center_f32, dim, ops);
}
/* 调用点：tree->centers_f32 + (size_t)node_id * dim */
```

**数值等价论证**

- `bt_build_node` 第 166–167 行与 `bt_compute_leaf_geometry` 第 369–370 行已经把质心 `double` 值设为 `(double)(float)`；`dist_to_center` 原来每次再把 `double` 转成 `float`，结果与原值完全相同。存入 `centers_f32` 后直接读取同一 float，距离位级不变。
- `bt_dump_state_json` 仍读 `centers_pool`（double），快照输出不变；`bt_verify_invariants` 通过 `centers_f32` 计算的结果与原 `(float)center` 相同。
- 动态插入 `bt_insert` 不更新质心（SPEC 规定保持祖先质心不变），`bt_split_leaf` 通过 `bt_compute_leaf_geometry` 写入两个新叶的 float 质心；**必须确保所有写 `centers_pool` 的位置都同步写 `centers_f32`**，否则不变量校验会失败。

**验证命令**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
.\build\rose_engine.exe test-ds
.\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
.\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out <TEMP_BENCH_JSON>
# 检查 TEMP_BENCH_JSON 中：
#   memory_bytes.balltree_meta_bytes 应为 6668376（原 4571216 + 2097152 + 8）
#   main_experiment.balltree.avg_dist_calcs 仍为 703.36122448979597
#   equivalence_gate.passed 为 true
```

**预期指标（真实可测）**

| 指标 | 当前 | C2 单独（WSL GCC 15.2） | C1+C2（MinGW 8.1） | 验收要求 |
| --- | ---: | ---: | ---: | --- |
| BallTree 中位数 ms | 47.277（归档）/ 45.328（WSL 基线）/ 49.615（MinGW 基线） | **40.307**（−11.1%） | **18.918**（相对 MinGW 基线 2.62×） | 低于同机基线；距离次数/剪枝计数不变 |
| Linear 中位数 ms | 425.139（归档） | 440.436（无变化，符合预期） | **200.304**（相对 MinGW 基线 2.16×） | Linear 不因 C2 改变（无质心距离） |
| `balltree_meta_bytes` | 4,571,216 | +2,097,160 → **6,668,376** | **6,668,376** | 与 `bt_extra_bytes_meta` 新公式一致；需同步 README 内存表 |
| `verify-equiv` | 0 差异 | **0 差异，max_diff=0** | **0 差异，max_diff=0** | 同上 |
| `test-ds` | 34/34 | **34/34** | **34/34** | 同上 |

**风险**

1. **冻结结构体变更**：`MetricBallTree` 是 SPEC §5.2 冻结头 `c/include/rose_balltree.h` 的公共结构；按 SPEC §10.4 必须走 Supervisor 变更申请。不批准就不要改。
2. **内存字段与文档漂移**：`bench.json` 的 `memory_bytes.balltree_meta_bytes/total_extra/index_meta/index_total` 都会变化；README 第 380/385/386 行、测试夹具 `tests/test_report.py:304` 等数字需同步更新（本轮按约束不修改这些文件）。
3. **写点遗漏**：`bt_build_node`、`bt_compute_leaf_geometry`（以及未来任何写 `centers_pool` 的函数）必须同步写 `centers_f32`；`bt_verify_invariants` 会用新数组检查，漏写会被测试捕获。
4. **分配失败处理**：`bt_reserve_nodes` 需要同时检查两个新数组，并正确释放已分配内存，保持 `ROSE_ERR_OUT_OF_MEMORY` 语义与 ASan/LSan 零泄漏。

**回滚方式**

- 删除 `MetricBallTree.centers_f32` 字段与 `bt_reserve_nodes`/`bt_free` 的分配释放；`dist_to_center` 恢复为原来的 `scratch[j] = (float)center[j]` 循环；`bt_extra_bytes_meta` 恢复原公式。重新编译并运行 `test-ds`、`verify-equiv`、`bench`。

**是否破坏 SPEC**：**是（结构体字段）**，需 §10.4 契约变更批准。功能上不改变任何检索结果或计数。

---

### 候选 3（P2，可选）：构建选项 `-O2` → `-O3` 的 A/B 实验

**文件与函数**

- `scripts/build.ps1`、`scripts/build.sh`、`CMakeLists.txt`（编译选项 `-O2` 出现处）

**修改设想**

- 不改任何源码；仅把编译选项改为 `-O3` 做 A/B，并与 C1 分开测量，避免混淆变量。
- 不附带 `-ffast-math`、`-Ofast`、`-funsafe-math-optimizations`、`-fassociative-math`、`-freciprocal-math`。

**验证命令**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
.\build\rose_engine.exe test-ds
.\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
.\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out <TEMP_BENCH_O3_JSON>
```

**预期指标**

- MinGW 8.1 临时基线（未改代码，仅 `-O3`）：
  - Linear 中位数 431.503 ms（trials 431.503 / 437.140 / 425.071）vs `-O2` 433.153 ms（−0.4%，基本持平）
  - BallTree 中位数 46.433 ms（trials 45.748 / 47.849 / 46.433）vs `-O2` 49.615 ms（约 −6.4%）
  - `avg_dist_calcs`、prune、nodes 计数与 `-O2` 完全一致；等价门禁 PASS
- 验收：必须同时满足 `test-ds` 34/34、`verify-equiv` 0 差异/`max_distance_diff<=1e-9`、bench 高于当前同机基线且确定性计数不变；否则回退 `-O2`。

**风险**

- SPEC §260 固定要求 `-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror`；改 `-O3` 是构建契约变更，需审批/更新文档。
- GCC 版本差异：当前发布二进制用 MinGW gcc 8.1.0；WSL 用 GCC 15.2.0，不同版本 `-O3` 的向量化/展开策略不同，必须在目标构建环境复测。
- 可能增大代码体积（`-floop-unroll-and-jam`、`-fpeel-loops` 等）；需检查 ASan/UBSan 与关键路径稳定性。

**回滚方式**：把三处 `-O3` 改回 `-O2`，重新编译并跑门禁。

**是否破坏 SPEC**：**是（构建选项）**，需批准；收益小，不建议优先于 C1/C2。

---

### 候选 4（P3，微优化）：查询热路径去 `malloc`（栈上 scratch / 小 K 栈缓冲）

**文件与函数**

- `c/src/rose_balltree.c:728-749` → `bt_knn_search_traced`：`scratch = malloc(tree->dim * sizeof(float))`（741 行）
- `c/src/rose_engine.c:493-631` → `rose_engine_predict_vector_traced`：`q_scaled = malloc(feat_dim * sizeof(float))`（515 行）、`heap_init` 的 `calloc(k, sizeof(HeapItem))`（525 行）、`sorted = malloc(k_eff * sizeof(HeapItem))`（530 行）

**修改设想**

- `bt_knn_search_traced` 用固定栈数组 `float scratch[ROSE_MAX_DIM];`（`ROSE_MAX_DIM=4096`，16 KiB；`dim <= ROSE_MAX_DIM` 由 API 保证），或对 `dim <= 256` 用 1 KiB 栈数组并在超限时回退 malloc。
- `rose_engine_predict_vector_traced` 对 `q_scaled` 同理；对 `k_eff <= 64` 使用栈上 `HeapItem` 数组（bench 本身限制 `k <= 64`，但核心 API 允许更大 K，必须保留堆回退）。
- 不改任何计数、排序、比较逻辑。

**验证命令**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
.\build\rose_engine.exe test-ds
.\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
.\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out <TEMP_BENCH_JSON>
# 并做 ASan/UBSan 构建：
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Sanitize -Out build\rose_engine_asan.exe
```

**预期指标**

- `dist_calcs`、`avg_dist_calcs`、`nodes_visited`、`nodes_pruned`、`points_pruned_annular`、`comparisons`、`swaps_or_moves` 必须与基线逐项一致。
- `median_ms` 变化预期极小（每 490 次查询仅约 1470 次小内存分配；本轮未单独测出显著收益）；若 bench 中位数改善 <1% 或落在噪声内，不建议保留。

**风险**

- 栈占用：`ROSE_MAX_DIM=4096` 时 `float scratch[4096]` 为 16 KiB，需确认线程栈/嵌入式环境；可改为固定 256 并超限回退。
- 栈数组不能传给需要持久存储的结构（当前 `scratch` 仅在查询函数内使用，安全）。
- 必须保持错误路径（`ROSE_ERR_OUT_OF_MEMORY`）与大 K 行为。

**回滚方式**：恢复 `malloc/free`（741–747 行、515–535 行），重新编译并跑门禁。

**是否破坏 SPEC**：否（不改签名、结构、计数；只是内存来源）。

---

### 候选 5（P3，零代码）：`--leaf-size 64` 作为显式运行参数

**文件与函数**

- 无需改代码；`rose_engine bench/predict-one/trace-one --leaf-size` 已支持（`c/cli/rose_engine_main.c` 的 `cmd_bench`、`cmd_predict_one`、`cmd_trace_one` 解析 `--leaf-size`，默认 16）
- 默认常量：`c/include/rose_types.h:17` `ROSE_DEFAULT_LEAF_SIZE 16u`

**修改设想**

- 保持 SPEC 默认 `16` 不变；仅在部署/演示命令显式传 `--leaf-size 64`，并在报告中注明该参数值的平均距离上升。

**验证命令**

```powershell
.\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 64 --trials 3 --out <TEMP_BENCH_LEAF64_JSON>
```

**预期指标（既有 `leaf_size_sweep.json` 实测）**

- BallTree 中位数：43.200 ms（leaf=64）vs 47.652 ms（leaf=16），约 −9.3%
- 平均距离/查询：740.702（leaf=64）vs 703.361（leaf=16），+5.3%
- `equivalence_gate`：全部 6 档 PASS（490 样本 0 差异）
- 注意：该结果与 C1/C2 的收益会叠加但可能有交互（叶内点距离占比更高时距离核优化收益更大）；实施 C1/C2 后应重新扫描。

**风险**

- 若把默认值改成 64，会违反 SPEC 默认 16；**严禁改默认值**。
- 平均距离增加，在更大 N 或其他数据集上可能抵消收益；`leaf_size` 最优值依赖数据。
- `predict-one --leaf-size 64` 已有真实运行记录（`docs/CRITIC_REPORT_OPTIMIZATION.md` OPT-1，exit 0，返回 `leaf_size=64`、`pred=0 黑斑病`）。

**回滚方式**：不传 `--leaf-size 64` 即回到默认 16；无需回滚代码。

**是否破坏 SPEC**：否（显式参数；默认值保持 16）。

---

## 6. 不建议做的方向及理由

1. **HNSW / IVF / IVF-PQ / OPQ / LSH 等近似索引替换精确检索**：违反 0 差异门禁。证据：FAISS Guidelines 原文“The only index that can guarantee exact results is the IndexFlatL2 or IndexFlatIP”；FAISS Home 明说“trade precision for speed”；HNSW 论文标题与摘要为 approximate KNN；本仓库 `verify-equiv` 要求 `differences=0, prediction_mismatches=0, topk_mismatches=0, max_distance_diff<=1e-9`（`c/cli/rose_engine_main.c:791-795`、SPEC §555）。且当前精确球树已 47.277 ms，无需牺牲精确性。
2. **KD-Tree 替换 `MetricBallTree`**：256 维 ≫ log2(8585)≈13.1；scikit-learn 官方文档明确指出 KD tree 在 D>20 左右成本趋近 O[D·N]，`auto` 在 D>15 时直接选 brute；arXiv:1910.02478 也说 KD-tree/VP-tree/cover-tree 只在低维表现好。改主结构还会违反 SPEC §5.2 冻结结构与全部不变量/追踪字段。
3. **VP-Tree 替换 `MetricBallTree`**：VP-Tree 的单阈值 `|t-d|` 剪枝并不比当前双边环形下界（外半径 `radius_max` + 内空心半径 `radius_min`）+ 叶内点级反三角剪枝更强；高维劣化同样受 arXiv:1910.02478 限制。替换会破坏 `MetricBallTree` 不变量、S1 快照和 `OpsCounter` 语义。
4. **`-ffast-math` / `-Ofast` / `-fassociative-math` / `-funsafe-math-optimizations` / `-freciprocal-math`**：GCC 官方文档明文警告 `-ffast-math` “can result in incorrect output for programs that depend on an exact implementation of IEEE or ISO rules/specifications for math functions”，并启用 `-ffinite-math-only`、`-fno-signaling-nans` 等；`-fassociative-math` 明说违反 ISO C/C++ 并可能改变结果。会破坏 0 差异门禁、等距破平（`ROSE_TIE_TOL=1e-12`）与确定性，禁止。
5. **`-fno-math-errno`**：GCC 文档说明它只影响 `sqrt` 等单指令数学函数的 `errno` 设置；当前 `sqrt` 在 `-O2` 已经编译为 `sqrtsd`，收益近似 0；且不属于现有构建契约，不建议为 0 收益引入差异。
6. **8 路（或更多）`double` 累加器**：本地实测相对 4 路为 0.992×（无收益），且改变浮点求和顺序，不能保证位级等价，尾循环/代码体积也更复杂。Stack Overflow S10/S12 与 NumKong S13 均说明多累加器用于打破依赖链，但已打破后再展开收益递减；NumKong 还建议“avoid loop unrolling where possible in order to economize the use of the micro-op cache”。
7. **给 `rose_l2_distance` 加 `restrict`**：本地 GCC 15.2 `-O2` 汇编与未加版本完全一致（IDENTICAL）；该循环只读 `a/b`、没有写回 `a/b`，不存在需要消除的别名依赖。Red Hat 文档解释 `restrict` 只对编译器无法判断的数组写/读重叠有意义。加它不产生性能收益，还会给未来传入重叠缓冲的调用者增加 UB 风险。
8. **循环交换 / loop interchange / 嵌套循环展开**：`rose_l2_distance` 是单层 `dim` 循环，没有可交换的内外层；`-O3` 的 `-floop-interchange` 只作用于 loop nests，对当前热路径无对象。批量查询上的循环分块会改变 API/基准口径，且单图预测（`predict-one`）只有一个查询，不应为批量吞吐重写主路径。
9. **改变 SPEC 默认叶容量 16 → 64**：`docs/SPEC.md` 与 `c/include/rose_types.h:17` 明确默认 16；64 虽在当前扫描中最快（43.200 ms vs 47.652 ms），但平均距离上升 5.3%，只能作为 CLI 参数使用。
10. **把 `centers_pool` 的类型从 `double *` 改为 `float *`**：虽然内存减半，但直接修改冻结结构体字段类型，破坏 `bt_dump_state_json` 与所有读取 double 质心的代码/快照；如 C2 获批，应采用**新增** `centers_f32` 镜像，保留 `centers_pool` double 与现有快照完全不变。
11. **用 float32 累加代替 double**：SPEC §6.1 明确 `double` 累加；NumKong README 说 Float32 输入用 Float64 累加可达 5–10× 更低误差；float32 可能改变距离末位并触发等价门禁失败。
12. **多线程 / OpenMP 加速单个查询**：`predict-one` 是单查询单线程路径，并行开销大于 703 次距离计算；bench 的 490 次查询是顺序调用，改成并行会改变计时口径、`OpsCounter` 聚合与确定性。
13. **AABB 包围盒下界（目前证据不足）**：需要每结点 2×D 的 min/max 存储（2048×256×2×4 ≈ 4 MiB）并在每次结点访问做 256 维 gap 计算；高维下多数维度 gap 为 0，收益不确定。无实测证据前不应引入冻结结构变更。

---

## 7. 复现命令与临时实验记录

### 7.1 本轮仓库内只读命令

```powershell
# 当前官方二进制版本
.\build\rose_engine.exe version
# -> {"command":"version","ok":true,"version":"1.0.0","protocol":"ROSE_ENGINE_JSON_V1"}

# 单元/边界测试
.\build\rose_engine.exe test-ds
# -> summary: total=34 passed=34 failed=0, exit 0

# 三模式等价门禁
.\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort
# -> ok=true status=0 samples_checked=490 differences=0 prediction_mismatches=0 topk_mismatches=0 max_distance_diff=0 tolerance=1e-09

# 基准（输出到 Windows NUL 设备，不写仓库）
.\build\rose_engine.exe bench --bank artifacts\features\deep_trained\features_deep_trained256.bin `
  --scaler artifacts\exp2\scaler.bin --k 1 --beta 0.0 --leaf-size 16 --trials 3 --out NUL
# -> linear_median_ms=445.26489999890327 balltree_median_ms=50.674800001084805
#    linear_avg_dist_calcs=8585 balltree_avg_dist_calcs=703.36122448979597
#    prune_rate=0.23226641486088273 equivalence_gate=PASS
```

### 7.2 临时副本编译与 A/B 实验记录

所有 A/B 实验均通过以下方式完成，**未修改仓库文件**：

1. 将 `c/` 复制到 `%TEMP%\rose_*`（Windows）或 `/tmp/rose_*`（WSL）。
2. 仅在临时副本上应用 C1（AVX2 核）或 C2（`centers_f32`）补丁。
3. 使用与 `scripts/build.ps1` 相同的选项编译：`-std=c11 -O2 -Wall -Wextra -Wpedantic -Wvla -Werror -D__USE_MINGW_ANSI_STDIO=1 -finput-charset=UTF-8 -fexec-charset=UTF-8 -I<include>`。
4. 对临时可执行文件运行 `test-ds`、`verify-equiv`、`bench --out NUL`（或 `--out /tmp/both_bench.json` 仅用于读取 `memory_bytes`，随后删除）。
5. 运行结束后删除临时目录；仓库内 `docs/research/01_retrieval_indexing_c.md` 之外无新增/修改文件。

**临时副本的完整实测矩阵（每次 `bench` 内 3 次 trial 取中位数；同一机器）**

| 编译器 | 变体 | Linear 中位数 ms（3 次 bench 中位数） | BallTree 中位数 ms（3 次 bench 中位数） | 平均距离 Linear/BallTree | prune_rate | `verify-equiv` |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| MinGW gcc 8.1.0 | 基线 `-O2` | 433.153（436.446 / 429.492 / 433.153） | 49.615（50.183 / 49.615 / 49.526） | 8585 / 703.361 | 0.232266 | 0 差异 |
| MinGW gcc 8.1.0 | C1 AVX2 | **201.288**（201.403 / 196.019 / 201.288） | **29.750**（29.750 / 29.874 / 29.514） | 8585 / 703.361 | 0.232266 | 0 差异 |
| MinGW gcc 8.1.0 | C1+C2 | **200.304**（200.398 / 200.303 / 198.654） | **18.918**（18.914 / 19.611 / 18.917） | 8585 / 703.361 | 0.232266 | 0 差异 |
| WSL gcc 15.2.0 | 基线 `-O2` | 442.892（442.892 / 453.099 / 432.864） | 45.328（45.745 / 45.328 / 44.183） | 8585 / 703.361 | 0.232266 | 0 差异 |
| WSL gcc 15.2.0 | C1 AVX2 | **163.699**（163.699 / 167.931 / 162.443） | **21.878**（21.878 / 21.089 / 22.504） | 8585 / 703.361 | 0.232266 | 0 差异 |
| WSL gcc 15.2.0 | C2 仅质心镜像 | 440.436（445.266 / 436.962 / 440.436） | **40.307**（40.818 / 39.576 / 40.307） | 8585 / 703.361 | 0.232266 | 0 差异 |
| WSL gcc 15.2.0 | C1+C2 | **158.581**（159.575 / 158.581 / 157.871） | **17.671**（17.751 / 16.779 / 17.672） | 8585 / 703.361 | 0.232266 | 0 差异 |
| MinGW gcc 8.1.0 | 基线 `-O3`（仅编译选项） | 431.503（431.503 / 437.140 / 425.071） | 46.433（45.748 / 47.849 / 46.433） | 8585 / 703.361 | 0.232266 | 门槛 PASS |

**补充：C1+C2 临时 bench 的 `memory_bytes`（WSL GCC 15.2，读取临时 JSON 后删除）**

- `balltree_meta_bytes=6,668,376`（原 4,571,216；+2,097,160）
- `balltree_total_extra_bytes=23,445,592`（原 21,348,432；+2,097,160）
- `index_meta_bytes=16,067,360`（原 13,970,200；+2,097,160）
- `index_total_extra_bytes=32,844,576`（原 30,747,416；+2,097,160）
- `equivalence_gate.passed=true`，`differences=0`，`max_distance_diff=0.0`

### 7.3 临时核微基准的编译/运行（已删除临时文件）

```bash
# WSL GCC 15.2（示例；实际测试脚本含 scalar4 / SSE2 / AVX2 三路并在 549,440 对上做位级比较）
gcc -std=c11 -O2 -Wall -Wextra -pedantic /tmp/rose_kernel_probe.c -o /tmp/rose_kernel_probe -lm
/tmp/rose_kernel_probe
# -> bit_exact_mismatches: sse2=0 avx2=0 over 274720 distances（第一轮 32 查询）
# -> bit_exact_mismatches=0 over 549440 distances（第二轮 64 查询）

# MinGW 8.1（Windows，target attribute + _mm256_zeroupper）：
# -> noinline min/median scalar4=56.644/60.362 ms avx2=17.447/17.935 ms speedup=3.366x
```

---

## 8. 一手来源 URL 与 HTTP 状态总表

| # | URL | HTTP 状态 | 用途 | 关键引用 / 备注 |
| ---: | --- | ---: | --- | --- |
| 1 | `https://search.brave.com/search?q=exact+nearest+neighbor+ball+tree+pruning+lower+bound` | 200 | 检索 Q1 | 见 §2 Q1 |
| 2 | `https://search.brave.com/search?q=FAISS+HNSW+IVF+PQ+approximate+nearest+neighbor+tradeoffs` | 200 | 检索 Q2 | 见 §2 Q2 |
| 3 | `https://search.brave.com/search?q=C+distance+function+loop+unrolling+double+accumulator+performance` | 200 | 检索 Q3 | 见 §2 Q3 |
| 4 | `https://search.brave.com/search?q=GCC+-O2+vectorization+restrict+pointer+performance` | 200 | 检索 Q4 | 见 §2 Q4 |
| 5 | `https://search.brave.com/search?q=ball+tree+vs+kd-tree+vs+vp-tree+exact+nearest+neighbor+high+dimensions` | 200 | 检索 Q5 | 见 §2 Q5 |
| 6 | `https://search.brave.com/search?q=VP-tree+vantage+point+tree+nearest+neighbor+exact+search+pruning` | 200 | 检索 Q6 | 见 §2 Q6 |
| 7 | `https://search.brave.com/search?q=SIMD+AVX2+Euclidean+distance+float+C+benchmark` | 200 | 检索 Q7 | 见 §2 Q7 |
| 8 | `https://scikit-learn.org/stable/modules/neighbors.html` | 200 | 一手来源 S1 | Ball Tree 定义、三角不等式、O[D log N]、KD 高维退化、`leaf_size` |
| 9 | `https://scikit-learn.org/stable/modules/generated/sklearn.neighbors.BallTree.html` | 200 | API 参考 | 页面主体被导航截断，具体机制引用 S1 |
| 10 | `https://arxiv.org/abs/2302.10626` | 200 | 一手来源 S2 | Ball-Tree + 新下界、BC-Tree、16 数据集 |
| 11 | `https://arxiv.org/html/2302.10626v1` | 200 | 一手来源 S2 全文 | “Even though tree-based methods suffer from the curse of dimensionality for exact queries…” |
| 12 | `https://arxiv.org/abs/1910.02478` | 200 | 一手来源 S3 | 高维精确 KD-tree/VP-tree/cover-tree 退化 |
| 13 | `https://arxiv.org/html/1910.02478v2` | 200 | 一手来源 S3 全文 | “only work well in low dimensional settings” |
| 14 | `https://arxiv.org/abs/1105.0540` | 200 | 补充来源 S5 | k-NN 聚类树剪枝统计权衡（非实现依据） |
| 15 | `https://en.wikipedia.org/wiki/Vantage-point_tree` | 200 | 一手来源 S4 | VP-tree 定义、`\|t-d\|` 剪枝、O(n log n)/O(log n) |
| 16 | `https://raw.githubusercontent.com/wiki/facebookresearch/faiss/Guidelines-to-choose-an-index.md` | 200 | 一手来源 S6 | 唯一精确 IndexFlatL2/IndexFlatIP、HNSW/IVF/PQ 权衡、IVF K 范围 |
| 17 | `https://github.com/facebookresearch/faiss/wiki/Guidelines-to-choose-an-index` | 200 | API 页面 | 正文被 GitHub 导航截断；内容用 raw wiki |
| 18 | `https://raw.githubusercontent.com/wiki/facebookresearch/faiss/Home.md` | 200 | 一手来源 S7 | “trade precision for speed”、PQ 有损压缩 |
| 19 | `https://raw.githubusercontent.com/wiki/facebookresearch/faiss/Brute-force-search-without-an-index.md` | 200 | 一手来源 S8 | IndexFlat 原样拷贝、有限查询用暴力搜索 |
| 20 | `https://arxiv.org/abs/1603.09320` | 200 | 一手来源 S9 | HNSW 是 approximate KNN、对数 scaling |
| 21 | `https://api.stackexchange.com/2.3/questions/71274300/answers?site=stackoverflow&filter=withbody` | 200 | 一手来源 S10 | Peter Cordes 回答：FP latency bottleneck、multiple accumulators |
| 22 | `https://api.stackexchange.com/2.3/questions/47989900/answers?site=stackoverflow&filter=withbody` | 200 | 一手来源 S11 | GCC -O2/-O3 向量化与 FP 归约限制 |
| 23 | `https://api.stackexchange.com/2.3/questions/77139232/answers?site=stackoverflow&filter=withbody` | 200 | 一手来源 S12 | 手动展开对自动向量化/I-cache/尾部的代价 |
| 24 | `https://raw.githubusercontent.com/ashvardanian/SimSIMD/main/README.md` | 200 | 一手来源 S13 | “Avoid loop unrolling and scalar tails.”、硬件乱序、Float32→Float64、Agner Fog uop cache |
| 25 | `https://blog.cloudflare.com/computing-euclidean-distance-on-144-dimensions/` | 200 | 一手来源 S14 | AVX2 约 3×、受内存带宽限制 |
| 26 | `https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html` | 200 | 一手来源 S15 | -O2/-O3 flags、-ffast-math、-fassociative-math、-freciprocal-math、-ffp-contract |
| 27 | `https://gcc.gnu.org/projects/tree-ssa/vectorization.html` | 200 | 一手来源 S16 | FP reduction 需 -ffast-math/-fassociative-math |
| 28 | `https://developers.redhat.com/articles/2023/12/08/vectorization-optimization-gcc` | 200 | 一手来源 S17 | restrict、#pragma GCC ivdep、-O2 向量化、未对齐访问警告 |
| 29 | `https://stackoverflow.com/questions/71274300/loop-unrolling-not-giving-expected-speedup-for-floating-point-dot-product` | 403 | 直接抓取失败 | 改用 #21 Stack Exchange API |
| 30 | `https://en.cppreference.com/w/c/language/restrict` | 403 | 直接抓取失败 | 改用 #28 Red Hat + #26 GCC 文档 |
| 31 | `https://steveomohundro.com/wp-content/uploads/2009/03/omohundro89_five_balltree_construction_algorithms.pdf` | 不支持 `application/pdf` | 未取得原文 | 不在正文引用其具体原文 |
| 32 | `https://hal.inria.fr/inria-00514462v2/document` → `https://inria.hal.science/inria-00514462v2/document` | 重定向后不支持 `application/pdf` | 未取得原文 | PQ 说明引用 FAISS #18 |
| 33 | `https://gcc.gnu.org/onlinedocs/gcc/Restrict-Pointer-Types.html` | 404 | 不存在的页面 | 改用 #26/#28 |
| 34 | `https://raw.githubusercontent.com/wiki/facebookresearch/faiss/Product-quantization.md` | 404 | 不存在的页面 | 改用 #18 |

**本轮临时实验产物**：无入库产物；系统临时目录中的副本与可执行文件在每轮结束后删除。仓库内唯一新增文件为本文件 `docs/research/01_retrieval_indexing_c.md`。
