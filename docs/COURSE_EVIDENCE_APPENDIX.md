# 课程设计报告证据附录（真实运行与参数变更汇总）

> 本附录汇总本轮在本机实际执行的命令与真实输出，供报告作者直接引用。所有相对路径均以仓库根目录 `C:\Users\13998\OneDrive\Desktop\123` 为基准。
>
> **运行环境**：Windows x64；Python 3.12.14；torch 2.11.0+cu128（CUDA 可用，设备 `NVIDIA GeForce RTX 5070 Ti Laptop GPU`）；原生引擎 `build/rose_engine.exe`，`version=1.0.0`，`protocol=ROSE_ENGINE_JSON_V1`。
>
> **数据集根目录**：`C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros`（图像路径为 `ros\Original_Rose_leaf_Disease_Dataset\...`）。
>
> **证据原则**：数字均为真实命令输出的原始值（保留完整浮点数）；每项结论均给出对应文件、命令或日志位置。个别失败命令/限制集中记录在第 8 节，未隐藏。

## 0. 关键证据文件清单（bytes / sha256）

| 文件 | bytes | sha256 |
| --- | --- | --- |
| `artifacts/analysis/param_change_summary.json` | 19,437 | 22e07c32ca33d631db1504094b0fd49ba41d62d7f05a4aecd7099fac6f1d92f4 |
| `artifacts/logs/analysis_param_change.log` | 5,883 | c2aa4a6dfff59c9c6d108bd868cc9297aa1d87371304d0246ce31a46e582aa52 |
| `artifacts/analysis/r02422_analysis.json` | 10,293 | 04d19ba7ad2f2a08bdec422d747dfa9bf2371bc124f8df8c0c4b3527bac4c6dc |
| `artifacts/analysis/r02422_predict.json` | 9,036 | 2e46dfe9b7e8671e5a96e45168665da87016cfc16660eac412a723dde83e9889 |
| `artifacts/analysis/r02422_trace.json` | 50,871 | 1b34da757b565daf380c0164efa6aebf80470b8822d7af40dd6a4dc7174b092d |
| `artifacts/analysis/r02422_trace_bank.json` | 50,926 | ae8d7f71c7b5fcf83aa5bf5e4879b82a7e8ac1d70eae915aa9ca9111f8f4240a |
| `artifacts/analysis/r02422_fullk_predict_one.json` | 1,099,416 | 085abbae9d0cd350ca35c65549724210bd89700a1cb22868ab77f1237467f588 |
| `artifacts/logs/analysis_r02422.log` | 6,155 | 6540f336be7489c0624b3a4a485974d41e19db27f396c6928172e7e8fd657b77 |
| `artifacts/analysis/feature_comparison.json` | 12,073 | cab212ce7a60c0d0ef702110bf934ff8b389912167b1f8135eb54599aef90fce |
| `artifacts/analysis/model_details.json` | 35,447 | 4dd5b34a591826eab2e7871106183d6bbd2def1190d8b2e52573b4ee25ed8cf1 |
| `artifacts/analysis/c11_summary.json` | 29,751 | a9947b7e10ccff83f277d6fe7ab2d951fdaf5d29cb1bbf9b171351b399e1107c |
| `artifacts/logs/analysis_c11.log` | 9,022 | 1ffcd7c120cc3680cc6fba18813e00409915612a4c9dc4c73cd9436674dd7a09 |
| `artifacts/analysis/figures_index.json` | 8,490 | c3f8b588dc45a1735fe610794afd12320f6236cca33adbca741865ea4de71df4 |

## 1. 参数变更实验（报告模板 §6.1）

**模板 §6.1 原文要求**：“现场修改的参数或检索方法为〔填写〕。记录修改前后的结果，并解释预测变化或保持一致的原因。”

**实验对象**：`sample_id=6`、`display_id=R00005`、真实类别 `0 黑斑病（Black Spot）`、`split=TEST`。图像：`C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg`（3468×3468 RGB JPEG，2,256,477 bytes，sha256=`06d53d94460d4d43995cafe455cb053c178be5244e6a4452aaaa7e237218acc0`，与 manifest 一致）。查询向量 L2 范数 `0.9999999905074499`。

**固定输入**：编码器 `artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt`；特征库 `artifacts/features/deep_trained/features_deep_trained256.bin`；scaler `artifacts/validate/scaler.bin`；include_aug=1（`predict-one` 默认值）；设备 `--device auto`。

### 1.1 完整命令与退出码

| 配置目录 | 完整命令 | exit code |
| --- | --- | --- |
| k1_beta0_balltree | `python -B -m rose_detect predict-one --image "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --device auto --out-json artifacts\analysis\param_change\k1_beta0_balltree\pred_one.json --trace-out artifacts\analysis\param_change\k1_beta0_balltree\trace_one.json --figure-out artifacts\analysis\param_change\k1_beta0_balltree\fig.png --compare-modes` | 0 |
| k1_beta0_linear | `python -B -m rose_detect predict-one --image "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --retrieval-mode linear --leaf-size 16 --device auto --out-json artifacts\analysis\param_change\k1_beta0_linear\pred_one.json --trace-out artifacts\analysis\param_change\k1_beta0_linear\trace_one.json --figure-out artifacts\analysis\param_change\k1_beta0_linear\fig.png --compare-modes` | 0 |
| k3_beta0_balltree | `python -B -m rose_detect predict-one --image "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 3 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --device auto --out-json artifacts\analysis\param_change\k3_beta0_balltree\pred_one.json --trace-out artifacts\analysis\param_change\k3_beta0_balltree\trace_one.json --figure-out artifacts\analysis\param_change\k3_beta0_balltree\fig.png` | 0 |
| k3_beta05_balltree | `python -B -m rose_detect predict-one --image "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Test\Black Sport\Black_Sport (14).jpg" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 3 --beta 0.5 --retrieval-mode balltree --leaf-size 16 --device auto --out-json artifacts\analysis\param_change\k3_beta05_balltree\pred_one.json --trace-out artifacts\analysis\param_change\k3_beta05_balltree\trace_one.json --figure-out artifacts\analysis\param_change\k3_beta05_balltree\fig.png` | 0 |

完整日志（含每条命令的 stdout/stderr 尾部）：`artifacts/logs/analysis_param_change.log`。四个配置均 `exit code = 0`，stderr 均为 0 字节。

### 1.2 四种配置结果对比

| 配置 | 参数 | k_used | 前 3 近邻（排名 / sample_id / 类别 / 距离） | votes | dist_sum | scores | tie_break_level | 预测 | --compare-modes | 关键操作计数 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| k1_beta0_balltree | K=1, β=0.0, mode=balltree, leaf_size=16 | 1 | #1 sample_id=22（0 黑斑病）dist=0.010224860657728131 | [1, 0, 0, 0, 0] | [0.010224860657728131, 0, 0, 0, 0] | [9474.38253006709, 0, 0, 0, 0] | 1 | 0 黑斑病（Black Spot） | equivalent=True, differences=0, max_distance_diff=0, "PASS (0 diffs)" | dist_calcs=420, comparisons=486, swaps_or_moves=3, nodes_visited=189, nodes_pruned=45, points_pruned_annular=246, extra_bytes=48 |
| k1_beta0_linear | K=1, β=0.0, mode=linear, leaf_size=16 | 1 | #1 sample_id=22（0 黑斑病）dist=0.010224860657728131 | [1, 0, 0, 0, 0] | [0.010224860657728131, 0, 0, 0, 0] | [9474.38253006709, 0, 0, 0, 0] | 1 | 0 黑斑病（Black Spot） | equivalent=True, differences=0, max_distance_diff=0, "PASS (0 diffs)" | dist_calcs=8585, comparisons=8840, swaps_or_moves=5, nodes_visited=0, nodes_pruned=0, points_pruned_annular=0, extra_bytes=48 |
| k3_beta0_balltree | K=3, β=0.0, mode=balltree, leaf_size=16 | 3 | #1 sample_id=22（0 黑斑病）dist=0.010224860657728131<br>#2 sample_id=2512（0 黑斑病）dist=0.013274892442220592<br>#3 sample_id=2511（0 黑斑病）dist=0.013799135049271554 | [3, 0, 0, 0, 0] | [0.03729888814922028, 0, 0, 0, 0] | [20341.218522683026, 0, 0, 0, 0] | 1 | 0 黑斑病（Black Spot） | （未传 --compare-modes） | dist_calcs=543, comparisons=612, swaps_or_moves=18, nodes_visited=199, nodes_pruned=36, points_pruned_annular=249, extra_bytes=144 |
| k3_beta05_balltree | K=3, β=0.5, mode=balltree, leaf_size=16 | 3 | #1 sample_id=22（0 黑斑病）dist=0.010224860657728131<br>#2 sample_id=2512（0 黑斑病）dist=0.013274892442220592<br>#3 sample_id=2511（0 黑斑病）dist=0.013799135049271554 | [3, 0, 0, 0, 0] | [0.03729888814922028, 0, 0, 0, 0] | [24641.615806605532, 0, 0, 0, 0] | 1 | 0 黑斑病（Black Spot） | （未传 --compare-modes） | dist_calcs=543, comparisons=612, swaps_or_moves=18, nodes_visited=199, nodes_pruned=36, points_pruned_annular=249, extra_bytes=144 |

### 1.3 逐项解释（可直接写入报告 §6.1）


- **A（基线）**：预测 `0 黑斑病（Black Spot）`；`k_used=1`，Top-1 为 `sample_id=22`（0 黑斑病），dist=`0.010224860657728131`；`votes=[1, 0, 0, 0, 0]`；`dist_sum=[0.010224860657728131, 0, 0, 0, 0]`；`scores=[9474.38253006709, 0, 0, 0, 0]`；`tie_break_level=1`；关键操作 `dist_calcs=420, comparisons=486, swaps_or_moves=3, nodes_visited=189, nodes_pruned=45, points_pruned_annular=246, extra_bytes=48`。`--compare-modes` 输出 `equivalent=true, differences=0, max_distance_diff=0, equivalence="PASS (0 diffs)"`。

- **B（仅切换检索结构）**：与 A 相同，仅 `--retrieval-mode` 由 `balltree` 改为 `linear`。预测仍为 `0 黑斑病`，Top-1 仍为 `sample_id=22`、dist=`0.010224860657728131`，`scores/votes/dist_sum/tie_break_level` 与 A 逐项相同；关键操作 `dist_calcs=8585, comparisons=8840, swaps_or_moves=5, nodes_visited=0, nodes_pruned=0, points_pruned_annular=0, extra_bytes=48`（linear 的 `dist_calcs=8585` 恰等于训练池样本数 8585；`--compare-modes` 中的 balltree 对照分支为 `dist_calcs=420, nodes_visited=189, nodes_pruned=45, points_pruned_annular=246`）。`--compare-modes` 同样给出 `equivalent=true, differences=0, max_distance_diff=0, equivalence="PASS (0 diffs)"`。

- **A 与 B 为何必须一致**：A 与 B 仅改变检索结构（balltree vs linear），查询向量、scaler、K、beta、leaf_size 完全相同。两者 Top-1 邻居均为 sample_id=22（label=0 黑斑病），距离 0.010224860657728131，scores/votes/dist_sum/pred_label 完全一致；--compare-modes 在 A/B 两次运行中都给出 equivalent=true、differences=0、max_distance_diff=0、equivalence="PASS (0 diffs)"。原因：balltree 是精确分支定界检索，下界剪枝只在不可能优于当前第 K 近距离（tau）时发生，距离核与线性扫描同为 rose_l2_distance；沿同一标量核与相同 float32 缩放向量计算，结果必须一致。差异只体现在关键操作次数：balltree dist_calcs=420、nodes_visited=189、nodes_pruned=45、points_pruned_annular=246；linear dist_calcs=8585（等于训练样本数）。

- **C（修改 K 为 3）**：K 由 1 改为 3 后，k_used=3，邻居列表增加 sample_id=2512（dist=0.013274892442220592）与 sample_id=2511（dist=0.013799135049271554），三者全部为 label=0 黑斑病。votes 由 [1,0,0,0,0] 变为 [3,0,0,0,0]，dist_sum[0] 由 0.010224860657728131 变为 0.03729888814922028，score[0] 由 9474.38253006709 变为 20341.218522683026（= Σ 1/(d²+1e-6)）。最终 pred_label 仍为 0 黑斑病（tie_break_level=1），因为 Top-3 全属同一类。

- **D（修改 β 为 0.5）**：在 K=3 基础上把 beta 由 0.0 改为 0.5：邻居、距离、votes、dist_sum 与 pred_label 完全不变，只有 score 变为 24641.615806605532。原因是 beta 仅改变类别先验权重 pi_c=(n_train/(5*n_c))^beta；class 0 的 n_c=1170、n_train=8585，pi_0=(8585/(5*1170))^0.5=1.2114129632463768，故 score[0] 按该系数放大（24641.615806605532/20341.218522683026=1.2114129632463768）。由于只有 class 0 获得票数，argmax 不变。

**近邻身份补充核对**（`artifacts/work_data/split_manifest.csv`）：`sample_id=22` 为 `R00021`、`TRAIN_ORIG`、0 黑斑病；`sample_id=2512`（`A00021_3`）与 `sample_id=2511`（`A00021_2`）均为 `TRAIN_AUG`、`parent_orig_id=22`、0 黑斑病。即 K=3 时的第 2、3 近邻是 Top-1 原图的 5× 增强副本。

**结论**：
1. A 与 B 只改变等价检索结构（balltree vs linear），预测/邻居/得分/票数/距离和必须保持一致，实测完全一致（0 diffs）。
2. K 从 1 改到 3 会增加近邻数、票数、距离和与 score，但 Top-3 全为黑斑病，因此预测不变。
3. β 从 0.0 改到 0.5 只改变类别先验权重（class 0 的 π0=1.2114129632463768），在只有 class 0 得票时只放大 score，不改变预测。

### 1.4 产物文件

| 配置目录 | pred_one.json | trace_one.json | fig.png | stdout.txt | stderr.txt |
| --- | --- | --- | --- | --- | --- |
| k1_beta0_balltree | `artifacts/analysis/param_change/k1_beta0_balltree/pred_one.json`（10,376 B, sha256=1281ab113e0d0f56126ca73185dbf9a0bf74b3e63c54a3bcb80d1bcb1535a24e） | `artifacts/analysis/param_change/k1_beta0_balltree/trace_one.json`（67,774 B） | `artifacts/analysis/param_change/k1_beta0_balltree/fig.png`（3,156,883 B） | `artifacts/analysis/param_change/k1_beta0_balltree/stdout.txt` | `artifacts/analysis/param_change/k1_beta0_balltree/stderr.txt` |
| k1_beta0_linear | `artifacts/analysis/param_change/k1_beta0_linear/pred_one.json`（10,365 B, sha256=a504ddb64bfa4f9d50b5e75320af71c13d0455bc78948e7f1bde00b24cbe7416） | `artifacts/analysis/param_change/k1_beta0_linear/trace_one.json`（3,359 B） | `artifacts/analysis/param_change/k1_beta0_linear/fig.png`（3,155,133 B） | `artifacts/analysis/param_change/k1_beta0_linear/stdout.txt` | `artifacts/analysis/param_change/k1_beta0_linear/stderr.txt` |
| k3_beta0_balltree | `artifacts/analysis/param_change/k3_beta0_balltree/pred_one.json`（8,674 B, sha256=15ec9a22c7b1ca6bf1ab50ffd51fd6172a738f5f0de9e67173de1705136e0a97） | `artifacts/analysis/param_change/k3_beta0_balltree/trace_one.json`（71,508 B） | `artifacts/analysis/param_change/k3_beta0_balltree/fig.png`（3,196,145 B） | `artifacts/analysis/param_change/k3_beta0_balltree/stdout.txt` | `artifacts/analysis/param_change/k3_beta0_balltree/stderr.txt` |
| k3_beta05_balltree | `artifacts/analysis/param_change/k3_beta05_balltree/pred_one.json`（8,678 B, sha256=8cde0a66060da1ab7ec0764205a8bbcb7e6f721c26e3f4cf3a22c7841772cf99） | `artifacts/analysis/param_change/k3_beta05_balltree/trace_one.json`（71,510 B） | `artifacts/analysis/param_change/k3_beta05_balltree/fig.png`（3,200,174 B） | `artifacts/analysis/param_change/k3_beta05_balltree/stdout.txt` | `artifacts/analysis/param_change/k3_beta05_balltree/stderr.txt` |

## 2. R02422 唯一误分样本深挖

**样本来源**：`artifacts/predict_batch/misclassified_test.csv` 唯一一行（原始 CSV）：

```csv
sample_id,display_id,true_label,true_label_zh,pred_label,pred_label_zh,top1_neighbor_id,top1_dist
2423,R02422,4,虫孔,3,健康叶,7852,0.043463871116496085
```

**manifest 信息**：`sample_id=2423`、`display_id=R02422`、`split=TEST`、`label_id=4`、`label_zh=虫孔`、`rel_image_key=Original_Rose_leaf_Disease_Dataset/Train/Insect Hole/Insect_Hole (70).jpg`、`homology_group_id=2411`。图像 `C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Train\Insect Hole\Insect_Hole (70).jpg` 为 3056×3056 RGB JPEG，625,483 bytes，sha256=`20f2d996de4f0c51d2c763ea6bfad78464894dfdb08c93e0b203411f8aa3668b`（与 manifest sha256 一致：True）。

### 2.1 真实运行的命令与退出码

| 用途 | 完整命令 | exit code |
| --- | --- | --- |
| 在线单图预测（真实图片像素解码） | `python -B -m rose_detect predict-one --image "C:\Users\13998\OneDrive\Desktop\选题3-数据集\ros\Original_Rose_leaf_Disease_Dataset\Train\Insect Hole\Insect_Hole (70).jpg" --encoder-ckpt artifacts\train_encoder\models\metric_encoder_convnext_tiny.pt --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 5 --beta 0.0 --retrieval-mode balltree --leaf-size 16 --device auto --out-json artifacts\analysis\r02422_predict.json --trace-out artifacts\analysis\r02422_trace.json --figure-out artifacts\analysis\r02422_fig.png` | 0 |
| bank 行查询 trace（sample_id=2423） | `.\build\rose_engine.exe trace-one --bank artifacts\features\deep_trained\features_deep_trained256.bin --sample-id 2423 --k 5 --beta 0.0 --mode balltree --include-aug 1 --out artifacts\analysis\r02422_trace_bank.json` | 0 |
| bank 行查询 K=8585 线性全量距离 | `.\build\rose_engine.exe predict-one --train-bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --query-bin artifacts\analysis\r02422_query_from_bank.bin --k 8585 --beta 0.0 --mode linear --include-aug 1 --leaf-size 16` | 0 |
| 独立批量复核 predict-batch | `python -B -m rose_detect predict-batch --feature-bank artifacts\features\deep_trained\features_deep_trained256.bin --manifest artifacts\work_data\split_manifest.csv --k 1 --beta 0.0 --retrieval-mode balltree --out-dir artifacts\analysis\predict_batch_verify --scaler artifacts\validate\scaler.bin` | 0 |

说明：查询向量可由 `rose_detect.features_io.read_feature_bank` 读取 `sample_id=2423` 的原始 256 维特征（bank 行 2422，split=2 TEST），再用 `rose_detect.features_io.write_query_vec` 写成 `artifacts/analysis/r02422_query_from_bank.bin`（1,040 bytes），交由 C 引擎 `predict-one --k 8585 --mode linear` 得到全量 8585 个训练行距离；C 引擎仅把 TRAIN_ORIG（split=0）和 TRAIN_AUG（split=3）放入检索库（`c/src/rose_engine.c` `engine_build_train_arrays`），TEST 样本自身不在检索库中（全量输出中 `contains 2423 = False`）。

### 2.2 Top-5 近邻（C 引擎 bank 行查询；与 `trace-one --sample-id 2423` 逐位一致）

| rank | sample_id | display_id | 类别 | split | parent_orig_id | dist（C 引擎 / bank 行） | dist（predict-one 在线编码） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 7852 | A01929_3 | 3 健康叶 | TRAIN_AUG | 1930 | 0.043463871116496085 | 0.0434638465131437 |
| 2 | 1588 | R01587 | 3 健康叶 | TRAIN_ORIG | 0 | 0.0507508823754076 | 0.05075064564742503 |
| 3 | 6879 | A01587_2 | 3 健康叶 | TRAIN_AUG | 1588 | 0.05133996559503303 | 0.05133970700947453 |
| 4 | 6514 | A01448_1 | 3 健康叶 | TRAIN_AUG | 1449 | 0.051989594789006485 | 0.051989317684819424 |
| 5 | 6593 | A01480_4 | 3 健康叶 | TRAIN_AUG | 1481 | 0.05199218171763104 | 0.05199210304988569 |

**Top-10（C 引擎全量 K 输出）**：sample_id=7852(label=3, dist=0.043463871116496085), sample_id=1588(label=3, dist=0.0507508823754076), sample_id=6879(label=3, dist=0.05133996559503303), sample_id=6514(label=3, dist=0.051989594789006485), sample_id=6593(label=3, dist=0.05199218171763104), sample_id=7882(label=3, dist=0.05418323931336299), sample_id=7853(label=3, dist=0.05504948093078095), sample_id=6881(label=3, dist=0.055401187850559336), sample_id=8004(label=3, dist=0.05603145142524315), sample_id=6878(label=3, dist=0.056149780504602884) —— 全部为 3 健康叶。

**在线编码与 bank 行特征差异**：查询向量与 bank 行 `sample_id=2423` 原始特征最大绝对差 `4.470348358154297e-08`；在线预测 Top-1 距离 `0.0434638465131437` 与 bank 行查询 Top-1 距离 `0.043463871116496085` 仅相差约 2.46e-8，Top-5 的 sample_id 顺序完全相同。

### 2.3 最近类别距离与类别规模（检索池 = TRAIN_ORIG + TRAIN_AUG，共 8585 行）

| 类别 | 训练池样本数 | 最近邻 sample_id | 最近距离 | 最近邻信息 |
| --- | --- | --- | --- | --- |
| 3 健康叶 | 2335 | 7852 | 0.043463871116496085 | sample_id 7852 = A01929_3, TRAIN_AUG, parent_orig_id=1930, Healthy_Leaf (489).jpg |
| 4 虫孔 | 1480 | 8403 | 1.48968881340398 | sample_id 8403 = A02120_2, TRAIN_AUG, parent_orig_id=2121, Insect_Hole (102).jpg |

- 类间隔（最近 class 4 − 最近 class 3）= `1.446224942287484`；最近 class 4 距离约为最近 class 3 距离的 `34.274186241054586` 倍。
- 与 `docs/research/02_metric_learning_inference.md` 记载值对照：文档记 Top-1 健康叶 `0.0434638711`（sample 7852）、最近 class 4 `1.4896888128`（sample 8403）；本机复算分别为 `0.043463871116496085` 与 `1.48968881340398`，Top-1 与 sample 编号一致，class 4 距离差异约 6.09e-10（以本机 C 引擎全量 K=8585 的输出为准）。

### 2.4 结论（可观察事实 + 可能原因）

可观察证据：sample_id=2423 / R02422 的真实标签为 4 虫孔（manifest: label_id=4, label_zh=虫孔, split=TEST, Original_Rose_leaf_Disease_Dataset/Train/Insect Hole/Insect_Hole (70).jpg）。用 predict-one 对真实图片做在线预测（K=5, beta=0.0, retrieval-mode=balltree, leaf-size=16）得到 pred_label=3 Healthy Leaf 健康叶，k_used=5，votes=[0,0,0,5,0]，scores=[0,0,0,2036.063220804347,0]，dist_sum=[0,0,0,0.24953561990474837,0]，tie_break_level=1。C 引擎从 bank 行取查询特征做 K=8585 线性全量检索（与 trace-one --sample-id 2423 --k 5 的 Top-5 逐位一致）：Top-5 邻居为 7852(健康叶, 0.043463871116496085)、1588(健康叶, 0.0507508823754076)、6879(健康叶, 0.05133996559503303)、6514(健康叶, 0.051989594789006485)、6593(健康叶, 0.05199218171763104)；Top-10 全部为健康叶。最近健康叶（label=3）为 sample_id=7852，距离 0.043463871116496085（训练池 class 3 共 2335 个样本）；最近虫孔（label=4）为 sample_id=8403，距离 1.48968881340398（训练池 class 4 共 1480 个样本），两者间隔 1.4462249422874839。可能原因：在微调后的 256 维 ConvNeXt-Tiny 度量特征空间里，这张虫孔图像的整图特征与训练集健康叶特征高度接近（Top-5/Top-10 近邻全是健康叶，最近健康叶距离仅为最近虫孔距离的约 1/34），模型对整图做全局平均池化，没有虫孔位置的定位或局部特征分支；同时训练集含 5× 增强，Top-10 中 1588、6879、6881、6878 为同一父原图(1588)的多个增强版本，7852、7853 为父原图(1930)的增强版本。以上为距离与索引中可直接观察的事实；至于虫孔本身是否太小/叶面整体更接近健康叶，属于对图像内容的可能解释，未做像素级定位验证，不能作为已证结论。

**在线 K=5 输出**：`pred_label=3`、`pred_zh=健康叶`、`votes=[0, 0, 0, 5, 0]`、`dist_sum=[0, 0, 0, 0.24953561990474837, 0]`、`scores=[0, 0, 0, 2036.063220804347, 0]`、`k_used=5`、`tie_break_level=1`、`ops={"dist_calcs": 287, "comparisons": 442, "swaps_or_moves": 39, "nodes_visited": 135, "nodes_pruned": 40, "points_pruned_annular": 112, "extra_bytes": 240}`。

**独立批量复核**（`artifacts/analysis/predict_batch_verify/`）：`total=490, correct=489, accuracy=0.9979591836734694`，唯一误分仍是 `2423,R02422,4,虫孔,3,健康叶,7852,0.043463871116496085`，与仓库既有 `artifacts/predict_batch/` 完全一致。证据文件：`artifacts/analysis/r02422_analysis.json`、`artifacts/analysis/r02422_predict.json`、`artifacts/analysis/r02422_trace.json`、`artifacts/analysis/r02422_trace_bank.json`、`artifacts/analysis/r02422_fullk_predict_one.json`、`artifacts/logs/analysis_r02422.log`。

## 3. 特征对照实验（实验一）与混淆矩阵

来源：`artifacts/exp1/exp1_summary.json`（`experiment=exp1-features`，`k=1`，`beta=0.0`）及四个轨道各自的 `confusion_matrix_test.csv`（解析结果见 `artifacts/analysis/feature_comparison.json`）。所有轨道共用同一 TEST 490 张（行合计 `[67, 63, 142, 134, 84]`）。

### 3.1 四特征轨道总表

| track | label | feat_dim | include_aug | correct/total | accuracy | macro_recall | per_class_recall [0..4] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| traditional | 传统特征（64 维） | 64 | 1 | 450/490 | 0.918367346939 | 0.910259400516 | [0.8656716417910447, 0.9682539682539683, 0.9929577464788732, 0.9029850746268657, 0.8214285714285714] |
| deep_frozen | 冻结预训练 ConvNeXt-Tiny（768 维，未微调基线） | 768 | 1 | 481/490 | 0.981632653061 | 0.978535891969 | [0.9552238805970149, 1.0, 1.0, 0.9850746268656716, 0.9523809523809523] |
| deep_trained | 数据集微调深度度量特征（256 维，仅训练集 5× 增强） | 256 | 1 | 489/490 | 0.997959183673 | 0.997619047619 | [1.0, 1.0, 1.0, 1.0, 0.9880952380952381] |
| deep_trained_orig_only | 深度度量特征（256 维，仅原图检索库，无 5× 增强） | 256 | 0 | 489/490 | 0.997959183673 | 0.997619047619 | [1.0, 1.0, 1.0, 1.0, 0.9880952380952381] |

### 3.2 每类 precision / recall / F1（由混淆矩阵原始值计算）

| track | 类别 | precision | recall | F1 |
| --- | --- | --- | --- | --- |
| traditional | 0 黑斑病 | 0.865671641791 | 0.865671641791 | 0.865671641791 |
| traditional | 1 霜霉病 | 0.938461538462 | 0.968253968254 | 0.953125000000 |
| traditional | 2 干叶 | 0.986013986014 | 0.992957746479 | 0.989473684211 |
| traditional | 3 健康叶 | 0.870503597122 | 0.902985074627 | 0.886446886447 |
| traditional | 4 虫孔 | 0.907894736842 | 0.821428571429 | 0.862500000000 |
| deep_frozen | 0 黑斑病 | 1.000000000000 | 0.955223880597 | 0.977099236641 |
| deep_frozen | 1 霜霉病 | 0.969230769231 | 1.000000000000 | 0.984375000000 |
| deep_frozen | 2 干叶 | 1.000000000000 | 1.000000000000 | 1.000000000000 |
| deep_frozen | 3 健康叶 | 0.963503649635 | 0.985074626866 | 0.974169741697 |
| deep_frozen | 4 虫孔 | 0.975609756098 | 0.952380952381 | 0.963855421687 |
| deep_trained | 0 黑斑病 | 1.000000000000 | 1.000000000000 | 1.000000000000 |
| deep_trained | 1 霜霉病 | 1.000000000000 | 1.000000000000 | 1.000000000000 |
| deep_trained | 2 干叶 | 1.000000000000 | 1.000000000000 | 1.000000000000 |
| deep_trained | 3 健康叶 | 0.992592592593 | 1.000000000000 | 0.996282527881 |
| deep_trained | 4 虫孔 | 1.000000000000 | 0.988095238095 | 0.994011976048 |
| deep_trained_orig_only | 0 黑斑病 | 1.000000000000 | 1.000000000000 | 1.000000000000 |
| deep_trained_orig_only | 1 霜霉病 | 1.000000000000 | 1.000000000000 | 1.000000000000 |
| deep_trained_orig_only | 2 干叶 | 1.000000000000 | 1.000000000000 | 1.000000000000 |
| deep_trained_orig_only | 3 健康叶 | 0.992592592593 | 1.000000000000 | 0.996282527881 |
| deep_trained_orig_only | 4 虫孔 | 1.000000000000 | 0.988095238095 | 0.994011976048 |

### 3.3 传统 64 维 5×5 混淆矩阵（CSV 原始值）

| 真实\预测 | 0 黑斑病 | 1 霜霉病 | 2 干叶 | 3 健康叶 | 4 虫孔 | 行合计 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 黑斑病 | 58 | 4 | 0 | 5 | 0 | 67 |
| 1 霜霉病 | 2 | 61 | 0 | 0 | 0 | 63 |
| 2 干叶 | 0 | 0 | 141 | 1 | 0 | 142 |
| 3 健康叶 | 6 | 0 | 0 | 121 | 7 | 134 |
| 4 虫孔 | 1 | 0 | 2 | 12 | 69 | 84 |
| 列合计 | 67 | 65 | 143 | 139 | 76 | 490 |

原始 CSV `artifacts/exp1/traditional/confusion_matrix_test.csv`：

```csv
true_label,true_en,true_zh,pred_0,pred_1,pred_2,pred_3,pred_4,row_total
0,Black Spot,黑斑病,58,4,0,5,0,67
1,Downy Mildew,霜霉病,2,61,0,0,0,63
2,Dry Leaf,干叶,0,0,141,1,0,142
3,Healthy Leaf,健康叶,6,0,0,121,7,134
4,Insect Hole,虫孔,1,0,2,12,69,84
```

### 3.4 深度 256 维（deep_trained）5×5 混淆矩阵（CSV 原始值）

| 真实\预测 | 0 黑斑病 | 1 霜霉病 | 2 干叶 | 3 健康叶 | 4 虫孔 | 行合计 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 黑斑病 | 67 | 0 | 0 | 0 | 0 | 67 |
| 1 霜霉病 | 0 | 63 | 0 | 0 | 0 | 63 |
| 2 干叶 | 0 | 0 | 142 | 0 | 0 | 142 |
| 3 健康叶 | 0 | 0 | 0 | 134 | 0 | 134 |
| 4 虫孔 | 0 | 0 | 0 | 1 | 83 | 84 |
| 列合计 | 67 | 63 | 142 | 135 | 83 | 490 |

原始 CSV `artifacts/exp1/deep_trained/confusion_matrix_test.csv`：

```csv
true_label,true_en,true_zh,pred_0,pred_1,pred_2,pred_3,pred_4,row_total
0,Black Spot,黑斑病,67,0,0,0,0,67
1,Downy Mildew,霜霉病,0,63,0,0,0,63
2,Dry Leaf,干叶,0,0,142,0,0,142
3,Healthy Leaf,健康叶,0,0,0,134,0,134
4,Insect Hole,虫孔,0,0,0,1,83,84
```

### 3.5 其余两条对照轨道混淆矩阵（补充）


**deep_frozen**（冻结预训练 ConvNeXt-Tiny（768 维，未微调基线），CSV `artifacts/exp1/deep_frozen/confusion_matrix_test.csv`）：

| 真实\预测 | 0 黑斑病 | 1 霜霉病 | 2 干叶 | 3 健康叶 | 4 虫孔 | 行合计 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 黑斑病 | 64 | 1 | 0 | 2 | 0 | 67 |
| 1 霜霉病 | 0 | 63 | 0 | 0 | 0 | 63 |
| 2 干叶 | 0 | 0 | 142 | 0 | 0 | 142 |
| 3 健康叶 | 0 | 0 | 0 | 132 | 2 | 134 |
| 4 虫孔 | 0 | 1 | 0 | 3 | 80 | 84 |
| 列合计 | 64 | 65 | 142 | 137 | 82 | 490 |


**deep_trained_orig_only**（深度度量特征（256 维，仅原图检索库，无 5× 增强），CSV `artifacts/exp1/deep_trained_orig_only/confusion_matrix_test.csv`）：

| 真实\预测 | 0 黑斑病 | 1 霜霉病 | 2 干叶 | 3 健康叶 | 4 虫孔 | 行合计 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 黑斑病 | 67 | 0 | 0 | 0 | 0 | 67 |
| 1 霜霉病 | 0 | 63 | 0 | 0 | 0 | 63 |
| 2 干叶 | 0 | 0 | 142 | 0 | 0 | 142 |
| 3 健康叶 | 0 | 0 | 0 | 134 | 0 | 134 |
| 4 虫孔 | 0 | 0 | 0 | 1 | 83 | 84 |
| 列合计 | 67 | 63 | 142 | 135 | 83 | 490 |


- 逐样本翻转统计（traditional vs deep_trained，来自 `exp1_summary.json`）：`trad_wrong_deep_right=40`、`trad_right_deep_wrong=1`、`both_right=449`、`both_wrong=0`。
- 深度 256 维唯一误分为 `sample_id=2423 / R02422`（虫孔→健康叶），见第 2 节；`deep_frozen` 768 维为 481/490，`deep_trained_orig_only`（无 5× 增强检索库）为 489/490。

## 4. 实验二：固定深度特征的结构对比（3 次原始计时、中位数、预处理/建索引、操作次数、额外空间、多规模趋势）

来源：`artifacts/exp2/bench.json`、`artifacts/exp2/verify_equiv.json`、`artifacts/exp2/exp2_summary.json`。固定 `deep_trained` 256 维、`n_train=8585`、`k=1`、`beta=0.0`、`leaf_size=16`，统一距离核 `rose_l2_distance`。

### 4.1 等价门禁（先等价、后计时）

| 检查项 | 实测值 |
| --- | --- |
| bench.equivalence_gate.passed | True |
| bench.equivalence_gate.samples_checked | 490 |
| bench.equivalence_gate.differences | 0 |
| bench.equivalence_gate.max_distance_diff | 0.0 |
| bench.equivalence_gate.modes | ["linear", "balltree", "fullsort"] |
| verify_equiv.samples_checked / differences | 490 / 0 |
| verify_equiv.prediction_mismatches / topk_mismatches | 0 / 0 |
| verify_equiv.max_distance_diff / tolerance | 0 / 1e-09 |
| verify_equiv.lookup_check（SeqScan vs Hash，9321 行） | hits=9321, seq_vs_hash_mismatches=0, hash_mismatches=0, seq_comparisons=43445181, hash_comparisons=10685 |
| 本次独立复跑 verify-equiv（`artifacts/analysis/c11/verify_equiv_now.json`） | exit=0, samples_checked=490, differences=0, prediction_mismatches=0, topk_mismatches=0, max_distance_diff=0 |

### 4.2 主实验：Linear+Heap vs BallTree+Heap（纯 C11，490 查询，3 次重复）

| 指标 | Linear+Heap | BallTree+Heap |
| --- | --- | --- |
| 预处理 preprocess_ms | 0.1143999993801117 | 0.1143999993801117 |
| 建索引 index_build_ms | 0 | 97.4552999958396 |
| 3 次原始计时 (ms) | [425.13920000195503, 425.2076999992132, 424.890999995172] | [48.60750000178814, 47.2774999961257, 47.227700002491474] |
| 中位数 median_ms | 425.13920000195503 | 47.2774999961257 |
| 平均 mean_ms | 425.0792999987801 | 47.70423333346844 |
| 平均每查询 avg_ms_per_query | 0.8676310204121531 | 0.09648469386964428 |
| 总距离计算次数 total_dist_calcs | 4206650 | 344647 |
| 平均距离计算/查询 avg_dist_calcs | 8585 | 703.361224489796 |
| 总比较次数 comparisons | 4331600 | 346751 |
| swaps_or_moves | 8305 | 2939 |
| nodes_visited | 0 | 122846 |
| nodes_pruned | 0 | 28533 |
| points_pruned_annular | 0 | 114293 |
| prune_rate | 0.0 | 0.23226641486088273 |

### 4.3 额外空间（bytes，来自 `bench.json.memory_bytes`）

| 字段 | 值 |
| --- | --- |
| shared_base_bytes | 9,600,694 |
| scaled_train_bytes | 8,791,040 |
| balltree_meta_bytes | 4,571,216 |
| balltree_reordered_feats_bytes | 16,777,216 |
| balltree_total_extra_bytes | 21,348,432 |
| hash_extra_bytes | 411,280 |
| seq_extra_bytes | 196,664 |
| index_meta_bytes | 13,970,200 |
| index_total_extra_bytes | 30,747,416 |
| query_stack_heap_bytes | 1,072 |
| note | index_total_extra_bytes - index_meta_bytes == reordered_feats_bytes; shared_base_bytes = feature bank bytes (excl. scaled train copy) |

### 4.4 辅助实验 A：样本库索引（SeqScan vs Hash，全库 9321）

| 指标 | SeqScan | Hash |
| --- | --- | --- |
| 3 次原始计时 (ms) | [14.914200000464916, 14.403800003230572, 13.919300004839897] | [0.12399999797344208, 0.08900000154972076, 0.08570000529289246] |
| 中位数 median_ms | 14.403800003230572 | 0.08900000154972076 |
| 总比较次数 comparisons | 43445181 | 10685 |
| 平均比较次数/查找 avg_comparisons | 4661 | 1.1463362300182385 |
| hits / mismatches | 9321 / 0 | 9321 / 0 |
| 哈希表参数 | — | bucket_count=32768, load_factor=0.284454345703125, collision_count=1243, max_chain_len=4 |

### 4.5 辅助实验 B：Top-K 维护（FullSort vs MaxHeap）

| 指标 | FullSort | TopKMaxHeap |
| --- | --- | --- |
| 3 次原始计时 (ms) | [805.2537000030279, 793.0283000022173, 764.6371999979019] | [425.13920000195503, 425.2076999992132, 424.890999995172] |
| 中位数 median_ms | 793.0283000022173 | 425.13920000195503 |
| comparisons | 46900592 | 4331600 |
| swaps_or_moves | 114350810 | 8305 |

### 4.6 多规模趋势（N = 500 / 1500 / 4000 / 8585，其余参数固定）

| n_train | Linear 3 次 (ms) | Linear 中位数 | Linear 距离计算 | Linear 平均/查询 | BallTree 3 次 (ms) | BallTree 中位数 | BallTree 距离计算 | BallTree 平均/查询 | BallTree 剪枝率 | 建索引 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 500 | [23.10350000113249, 23.255399994552135, 23.830099999904633] | 23.255399994552135 | 245000 | 500 | [8.004900000989437, 8.076300002634525, 8.275200001895428] | 8.076300002634525 | 60214 | 122.88571428571429 | 0.2111917098445596 | 2.83669999986887 |
| 1500 | [70.46700000017881, 74.44620000571012, 72.39229999482632] | 72.39229999482632 | 735000 | 1500 | [12.50450000166893, 11.93190000206232, 12.343200005590916] | 12.343200005590916 | 94223 | 192.29183673469387 | 0.2065174063247409 | 9.85929999500513 |
| 4000 | [191.88120000064373, 194.9277999997139, 196.01159999519587] | 194.9277999997139 | 1960000 | 4000 | [20.926500000059605, 21.700899995863438, 21.704700000584126] | 21.700899995863438 | 163092 | 332.8408163265306 | 0.2304004214963119 | 39.646100006997585 |
| 8585 | [418.76280000060797, 422.12269999831915, 426.0131000056863] | 422.12269999831915 | 4206650 | 8585 | [47.52490000426769, 47.05360000580549, 48] | 47.52490000426769 | 344647 | 703.361224489796 | 0.23226641486088273 | 96.15280000120401 |


**本次复核补充**：`verify-equiv` 独立复跑 exit=0、490 样本、0 差异（`artifacts/analysis/c11/verify_equiv_now.json`）；`python -B -m rose_detect predict-batch` 独立复跑 exit=0、`total=490, correct=489, accuracy=0.9979591836734694`，唯一误分仍为 R02422（`artifacts/analysis/predict_batch_verify/`）。实验二的计时原始表出自仓库既有 `artifacts/exp2/bench.json`，未覆盖原产物。

图 2：`artifacts/exp2/figures/fig2_exp2_bench.png`（与 `artifacts/evidence/fig2_exp2_bench.png` 相同）。

## 5. 模型、特征库与预处理参数

来源：`artifacts/analysis/model_details.json`（由 `artifacts/train_encoder/models/metric_encoder_metadata.json`、checkpoint、三轨特征库 header、`artifacts/predict_one/trace_one.json`、`artifacts/evidence/trace_one.json` 汇总）。

### 5.1 `metric_encoder_metadata.json` 全部顶层字段

| 字段 | 值 |
| --- | --- |
| format | ROSE_METRIC_ENCODER_V1 |
| arch | convnext_tiny |
| version | 1.0.0 |
| embedding_dim | 256 |
| backbone_dim | 768 |
| train_mode | full |
| device | cuda |
| seed | 42 |
| epochs_warmup | 5 |
| epochs_finetune | 25 |
| best_epoch | 8 |
| best_stage | finetune |
| best_val_acc | 0.9959349632263184 |
| best_val_margin_ratio | 1154.974109020147 |
| train_rows | 8585 |
| val_rows | 246 |
| test_rows_excluded_from_training | 490 |
| preprocess | `{"image_size": 224, "resize": "bilinear", "center_crop": false, "color": "RGB", "normalize_mean": [0.485, 0.456, 0.406], "normalize_std": [0.229, 0.224, 0.225]}` |
| num_backbone_params | 27820128 |
| num_neck_params | 526080 |
| num_params_total | 28346208 |
| checkpoint_sha256 | 0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a |
| state_dict_sha256 | fd1d283e4d76299277bd9a9a4d4c001fbfa9acfefa3b504d32eb1a2cd00fd70a |
| created_at | 2026-12-28T18:03:05.393008+00:00 |
| train_class_counts | `[1170, 1105, 2495, 2335, 1480]` |
| class_weights_alpha | `[1.1598858833312988, 1.1935127973556519, 0.7942787408828735, 0.8210408687591553, 1.03128182888031]` |
| loss | `{"arcface_scale": 30.0, "arcface_margin": 0.3, "supcon_temperature": 0.1, "supcon_weight": 0.3}` |
| online_augmentation | `{"applied_to": "TRAIN_ORIG+TRAIN_AUG only (full mode)", "hflip_p": 0.5, "vflip_p": 0.5, "rotation_deg": 25.0, "rotation_fill": "reflect", "scale_min": 0.9, "scale_max": 1.05, "translate_max": 0.03, "brightness_delta": 0.12, "contrast_delta": 0.12, "hue_jitter_max": 0.02}` |
| early_stopping_patience | 6 |
| margin_ratio_definition | mean_inter_class_centroid_cosine_distance / max(mean_intra_class_cosine_distance_to_own_centroid, 1e-8) |
| val_acc_definition | VAL cosine nearest-neighbour accuracy against all TRAIN embeddings (TRAIN_ORIG+TRAIN_AUG), no augmentation |
| test_rows_used_for_training | False |
| test_rows_used_for_early_stopping | False |
| head_strip_audit | passed=True; violations=[]; violating_tensors=[]; forbidden_modules=[]; metadata_contains_tensor=False; checked_keys=186; forbidden_tokens=["classifier", "arcface", "fc", "logits", "logit", "class_head", "classification_head"]; forbidden_tensor_shapes=[[5, 256], [256, 5], [1000, 768], [768, 1000]]; checkpoint_sha256=0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a |

### 5.2 权重文件、预训练缓存与参数规模

| 项目 | 值 |
| --- | --- |
| checkpoint 路径 | `artifacts/train_encoder/models/metric_encoder_convnext_tiny.pt` |
| checkpoint bytes | 113,449,035 |
| checkpoint sha256 | 0e2ec8067f5be8767ea4d47b957d10bdacb1a63cc839afcc0a0917ff1d5e4a1a |
| metadata checkpoint_sha256 一致 | True |
| state_dict 张量数 | 186 |
| state_dict 参数总数 | 28,346,208 |
| 关键张量形状 | `{"backbone.0.0.weight": [96, 3, 4, 4], "neck.0.bias": [512], "neck.0.weight": [512, 768], "neck.1.bias": [512], "neck.1.weight": [512], "neck.4.bias": [256], "neck.4.weight": [256, 512], "top_norm.bias": [768], "top_norm.weight": [768]}` |
| 预训练缓存存在 | True |
| 预训练缓存路径 | `C:\Users\13998\.cache\torch\hub\checkpoints\convnext_tiny-983f1562.pth` |
| 预训练缓存 bytes | 114,419,221 |
| 预训练缓存 sha256 | 983f1562536e84ff750a1576fb08e54de751dbf2e17c0d8a4a13704341fdcd3d |
| 预训练权重文件名 / URL | convnext_tiny-983f1562.pth / https://download.pytorch.org/models/convnext_tiny-983f1562.pth |
| 离线加载代码 | rose_detect/encoder.py::_candidate_pretrained_paths (line 143) 优先使用 Path(torch.hub.get_dir())/checkpoints/<filename>，其次 TORCH_HOME/hub/checkpoints，最后 Path.home()/.cache/torch/hub/checkpoints/<filename>；_load_pretrained_convnext (line 162) 离线加载，不会下载。 |

### 5.3 模型结构与关键函数（`rose_detect/encoder.py`，grep 确认）

| 函数/类 | 行号 | 说明 |
| --- | --- | --- |
| MetricEncoder | 402 | ConvNeXt-Tiny backbone+neck，输出 256 维单位嵌入 |
| MetricEncoder.forward_backbone | 425 | x = backbone(x) -> avgpool(x) -> top_norm(x) -> flatten(x, 1)，输出 768 维 |
| MetricEncoder.forward | 431 | feats = forward_backbone(x); emb = neck(feats); return l2_normalize(emb, eps=L2_EPS, dim=1) |
| MetricEncoder.__init__ | 409 | self.backbone = base.features; self.avgpool = base.avgpool; self.top_norm = base.classifier[0]; self.neck = Sequential(Linear(768,512), LayerNorm(512), GELU(), Dropout(0.2), Linear(512,256)) |
| l2_normalize | 197 | 按行 L2 归一化，norm.clamp_min(eps=1e-12) |
| FrozenConvNeXtBackbone | 437 | 冻结 768 维基线，仅 backbone+avgpool+top_norm，无 neck |
| _load_pretrained_convnext | 162 | 从本地 torch hub 缓存加载 ConvNeXt-Tiny IMAGENET1K_V1，离线不下载 |
| _candidate_pretrained_paths | 143 | 候选缓存路径：torch.hub.get_dir()/checkpoints、TORCH_HOME/hub/checkpoints、~/.cache/torch/hub/checkpoints |
| _configure_inference_precision | 203 | 推理时关闭 cuDNN/matmul TF32 并设 float32_matmul_precision('highest') |
| _preprocess_metadata | 1156 | 返回预处理元数据（224/bilinear/center_crop=False/RGB/mean/std） |
| load_encoder | 1655 | torch.load(weights_only=True) -> head-strip 审计 -> MetricEncoder(pretrained=False).load_state_dict(strict=True).eval() -> 校验 checkpoint sha256 |
| encode_uint8_array | 1706 | uint8 RGB -> 归一化张量 -> model(x) -> float32[256] |
| encode_pil_image | 1728 | PIL.Image -> preprocessing.preprocess_rgb(size=224) -> encode_uint8_array；拒绝路径/字节输入 |
| build_metric_encoder | 458 | 构造 MetricEncoder |
| build_frozen_baseline | 463 | 构造 FrozenConvNeXtBackbone |

ConvNeXt-Tiny features (base.features) → 768 维空间特征 → base.avgpool (AdaptiveAvgPool2d(1)) → top_norm = base.classifier[0] (LayerNorm(768)) → flatten(1) 得 768 维 → neck: Linear(768,512) → LayerNorm(512) → GELU → Dropout(0.2) → Linear(512,256) → l2_normalize(eps=1e-12) 得 256 维单位向量。checkpoint state_dict 实测：top_norm.weight (768,), neck.0.weight (512, 768), neck.1.weight (512,), neck.4.weight (256, 512)，总参数 28,346,208，张量数 186（与 metadata 的 num_backbone_params=27820128, num_neck_params=526080, num_params_total=28346208 一致）。

结构常量和属性赋值行：`[{"line": 79, "text": "BACKBONE_DIM = 768"}, {"line": 80, "text": "EMBED_DIM = 256"}, {"line": 109, "text": "L2_EPS = 1e-12"}]`；`[{"line": 412, "text": "self.backbone = base.features"}, {"line": 413, "text": "self.avgpool = base.avgpool"}, {"line": 414, "text": "self.top_norm = base.classifier[0]"}, {"line": 418, "text": "nn.Linear(BACKBONE_DIM, 512),"}, {"line": 419, "text": "nn.LayerNorm(512),"}, {"line": 420, "text": "nn.GELU(),"}, {"line": 421, "text": "nn.Dropout(0.2),"}, {"line": 422, "text": "nn.Linear(512, EMBED_DIM),"}, {"line": 434, "text": "return l2_normalize(emb, eps=L2_EPS, dim=1)"}]`。MetricEncoder 的属性均通过直接属性赋值绑定（self.backbone/self.avgpool/self.top_norm/self.neck），未使用 getattr 动态取值；grep 已确认上述函数名与行号。

### 5.4 预处理参数

| 参数 | 值 |
| --- | --- |
| image_size | 224 |
| resize | bilinear |
| center_crop | False |
| color | RGB |
| normalize_mean | [0.485, 0.456, 0.406] |
| normalize_std | [0.229, 0.224, 0.225] |

### 5.5 三轨特征库（解析 64 字节 header 与文件长度）

| track | 路径 | bytes | sha256 | magic/version | track_id | rows | feat_dim | dtype | 长度校验 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| traditional | `artifacts/features/traditional/features_traditional64.bin` | 2,442,166 | 3ab1ff37fb4e30454c11e4f5386abd10d761c4843828609f24c75b7ea0d24f84 | ROSEFEAT v2 | 1 | 9321 | 64 | 1 | 2,442,166 == 2,442,166: True |
| deep_frozen | `artifacts/features/deep_frozen/features_deep_frozen768.bin` | 28,690,102 | 47fc9154f1e29364d446888ae0eeac8618a61f8fd0611589ef3d98d184f62cc6 | ROSEFEAT v2 | 2 | 9321 | 768 | 1 | 28,690,102 == 28,690,102: True |
| deep_trained | `artifacts/features/deep_trained/features_deep_trained256.bin` | 9,600,694 | 41f36a9f95523595a3460af19817837026b8c3c60e1afba8076a931e2c8679ce | ROSEFEAT v2 | 3 | 9321 | 256 | 1 | 9,600,694 == 9,600,694: True |

### 5.6 scaler（`artifacts/validate/scaler.bin`）

| 字段 | 值 |
| --- | --- |
| path / bytes | `artifacts/validate/scaler.bin` / 6,204 |
| sha256 | ca7b31e3ec576f1a4317615cce1ecd83516ce6464c1c47298d5301c35a8f49e2 |
| version / feat_dim | 2 / 256 |
| eps_std / fisher_gamma | 1e-08 / 0.25 |
| enable_fisher / l2_norm | 1 / 1 |
| train_class_counts | [1170, 1105, 2495, 2335, 1480] |

### 5.7 `trace_one.json` 摘要

| 来源 | 文件 | sample_id | split | k | beta | steps 总数 | Final 预测 | scores | votes | dist_sum | tie_break_level |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| predict_one trace | `artifacts/predict_one/trace_one.json` | 0 | ONLINE | 1 | 0 | 192 | 0 黑斑病 | [9474.38253006709, 0, 0, 0, 0] | [1, 0, 0, 0, 0] | [0.010224860657728131, 0, 0, 0, 0] | 1 |
| evidence trace | `artifacts/evidence/trace_one.json` | 6 | TEST | 5 | 0.5 | 202 | 0 黑斑病 | [36749.605448010596, 0, 0, 0, 0] | [5, 0, 0, 0, 0] | [0.06552373284004281, 0, 0, 0, 0] | 1 |
| evidence asan trace | `artifacts/evidence/asan/trace_one.json` | 6 | TEST | 5 | 0.5 | 302 | 0 黑斑病 | [36749.605448010596, 0, 0, 0, 0] | [5, 0, 0, 0, 0] | [0.06552373284004281, 0, 0, 0, 0] | 1 |

**predict_one trace 前 5 步**（`artifacts/predict_one/trace_one.json`，共 192 步）：

| step | phase | action/event | message |
| --- | --- | --- | --- |
| 01 | lookup | QUERY_VEC_READ | Step 01: 读取 QUERY_VEC_BIN 纯向量，feat_dim=256 校验通过 |
| 02 | scaler | ROSE_SCALER_TRANSFORM_ONE | Step 02: FeatureScaler Z-Score + Fisher 加权 + L2 归一化，norm=1.000000 |
| 03 | balltree | VISIT_LEFT_FIRST | Step 03: node_id=0 d(q,c)=1.001734417 lb=0.000000000 tau=-1.000000000 action=VISIT_LEFT_FIRST annular_pruned=0 |
| 04 | balltree | VISIT_LEFT_FIRST | Step 04: node_id=1 d(q,c)=0.948752211 lb=0.000000000 tau=-1.000000000 action=VISIT_LEFT_FIRST annular_pruned=0 |
| 05 | balltree | VISIT_RIGHT_FIRST | Step 05: node_id=3 d(q,c)=0.607274108 lb=0.000000000 tau=-1.000000000 action=VISIT_RIGHT_FIRST annular_pruned=0 |

**predict_one Final 步**（原始 JSON）：

```json
{"step": "Final", "phase": "decision", "event": "fwkknn", "k_used": 1, "pred_label": 0, "pred_en": "Black Spot", "pred_zh": "黑斑病", "scores": [9474.38253006709, 0, 0, 0, 0], "votes": [1, 0, 0, 0, 0], "dist_sum": [0.010224860657728131, 0, 0, 0, 0], "tie_break_level": 1, "message": "Step Final: FW-KkNN votes/scores/tie_break_level=1", "n_events": 192}
```

**evidence trace Final 步**（原始 JSON）：

```json
{"step": "Final", "phase": "decision", "event": "fwkknn", "k_used": 5, "pred_label": 0, "pred_en": "Black Spot", "pred_zh": "黑斑病", "scores": [36749.605448010596, 0, 0, 0, 0], "votes": [5, 0, 0, 0, 0], "dist_sum": [0.06552373284004281, 0, 0, 0, 0], "tie_break_level": 1, "message": "Step Final: FW-KkNN votes/scores/tie_break_level=1", "n_events": 202}
```

### 5.8 VAL 选参（`artifacts/validate/validate_summary.json`）

| 项目 | 值 |
| --- | --- |
| grid_size | 14 |
| best.k / best.beta | 1 / 0 |
| best.accuracy | 0.9959349593495935 |
| best.macro_recall | 0.9941176470588236 |
| selection_rule | VAL accuracy max -> macro recall max -> smaller K -> smaller beta |
| fit_scaler.num_samples_in_bank / n_train | 9321 / 8585 |
| fit_scaler.train_class_counts | [1170, 1105, 2495, 2335, 1480] |
| fit_scaler.fisher_weight_min/max/mean | 0.4093947777659364 / 1.8053382159946032 / 0.9635780090468146 |

### 5.9 数据治理账目（`artifacts/work_data/accounting.json`）

| id | 类别 | 实收 | 排除 | TRAIN_ORIG | VAL | TEST | TRAIN_AUG | 含增强合计 | 守恒 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | Black Spot / 黑斑病 | 335 | 0 | 234 | 34 | 67 | 936 | 1271 | True |
| 1 | Downy Mildew / 霜霉病 | 316 | 0 | 221 | 32 | 63 | 884 | 1200 | True |
| 2 | Dry Leaf / 干叶 | 712 | 0 | 499 | 71 | 142 | 1996 | 2708 | True |
| 3 | Healthy Leaf / 健康叶 | 668 | 0 | 467 | 67 | 134 | 1868 | 2536 | True |
| 4 | Insect Hole / 虫孔 | 427 | 5 | 296 | 42 | 84 | 1184 | 1606 | True |
| 合计 | 5 类 | 2458 | 5 | 1717 | 246 | 490 | 6868 | 9321 | True |

- 排除原因：`{"P1_UNMAPPED_LABEL": 0, "P2_CORRUPT_IMAGE": 0, "P3_SHA256_LABEL_CONFLICT": 0, "P4_SHA256_EXACT_DUP": 0, "P5_HOMOLOGY_LABEL_CONFLICT": 5}`；同源簇总数 2441，多成员簇 12；`aug_parents_all_train_orig=True`，`val_aug_count=0`，`test_aug_count=0`。

## 6. C11 引擎结构测试与 A–E 验收（`test-ds` / `test-ae`）

全部命令均直接运行 `build/rose_engine.exe`，原始 stdout JSON 保存在 `artifacts/analysis/c11/`，完整日志 `artifacts/logs/analysis_c11.log`。

### 6.1 命令与退出码

| 测试 | 完整命令 | exit code | 原始 JSON |
| --- | --- | --- | --- |
| version | `.\build\rose_engine.exe version` | 0 | `artifacts/analysis/c11/version.json` |
| test-ds | `.\build\rose_engine.exe test-ds` | 0 | `artifacts/analysis/c11/test_ds.json` |
| test-ae --e-dist 2.0 --trace | `.\build\rose_engine.exe test-ae --e-dist 2.0 --trace` | 0 | `artifacts/analysis/c11/test_ae_2_0_trace.json` |
| test-ae --e-dist 1.5 | `.\build\rose_engine.exe test-ae --e-dist 1.5` | 0 | `artifacts/analysis/c11/test_ae_1_5.json` |
| verify-equiv（独立复跑） | `.\build\rose_engine.exe verify-equiv --bank artifacts\features\deep_trained\features_deep_trained256.bin --scaler artifacts\validate\scaler.bin --k 1 --beta 0.0 --modes linear,balltree,fullsort --split test` | 0 | `artifacts/analysis/c11/verify_equiv_now.json` |

- `version` 输出：`{"command": "version", "ok": true, "version": "1.0.0", "protocol": "ROSE_ENGINE_JSON_V1"}`

### 6.2 test-ds 汇总

`summary`: `{"total": 34, "passed": 34, "failed": 0}`（total=34, passed=34, failed=0），exit code 0。

**按 group 统计**：

| group | total | passed | failed |
| --- | --- | --- | --- |
| label_map | 2 | 2 | 0 |
| confusion_matrix | 2 | 2 | 0 |
| SampleSeqList | 1 | 1 | 0 |
| distance | 1 | 1 | 0 |
| FeatureScaler | 4 | 4 | 0 |
| SampleHashIndex | 4 | 4 | 0 |
| TopKMaxHeap | 4 | 4 | 0 |
| MetricBallTree | 6 | 6 | 0 |
| ConfusionGraph | 4 | 4 | 0 |
| FeatureBank | 1 | 1 | 0 |
| FW-KkNN | 4 | 4 | 0 |
| RoseEngine | 1 | 1 | 0 |

**34 项测试逐项结果（测试名与 passed 状态）**：

| group | test name | passed | detail |
| --- | --- | --- | --- |
| label_map | label_map_normal_and_out_of_range | True | 0..4 EN/CN correct; -1/5/99 -> UNKNOWN/未知 |
| label_map | label_from_en_alias | True | Black Sport/black spot/dry_leaf/Healthy-Leaf etc mapped; unknown -> -1 |
| confusion_matrix | cm_zero_add_bounds_accuracy | True | total=4 correct=3 accuracy=0.750000 invalid_add_rejected=1 |
| confusion_matrix | cm_csv_export_and_filter_pair | True | exported 6 CSV lines; filter pair (0,1) matched sample ids 101, 104 only |
| SampleSeqList | seqlist_growth_linear_find_counts | True | size=100 capacity=128 orig0=10 aug0=10 find50_cmp=50 |
| distance | rose_l2_distance_exact_sqrt | True | d((0,0),(3,4)) = 5.0, ops.dist_calcs = 1 |
| FeatureScaler | scaler_fit_uses_only_train_rows | True | counts orig [2,2,0]; changing VAL/TEST leaves mean/inv_std/fisher_weight bit-identical |
| FeatureScaler | scaler_zero_variance_guard | True | constant dim2: inv_std=0.0, z=0.0 for inputs 1234.0 and -9999.0 |
| FeatureScaler | scaler_fisher_positive_mean1_and_l2_norm | True | weights=[1.532774,0.783875,0.190118] mean=1.0 out_norm=1.000000 |
| FeatureScaler | scaler_save_load_roundtrip | True | ROSESCAL v2 header + arrays roundtrip; transform byte-identical |
| SampleHashIndex | hash_put_get_duplicate_missing | True | put 10/11, get hits, duplicate 10 -> ROSE_ERR_DUPLICATE_KEY, missing -> ROSE_ERR_NOT_FOUND |
| SampleHashIndex | hash_injected_const_collision_chain | True | const_hash: bucket_count=8 collision_count=2 max_chain_len=3 |
| SampleHashIndex | hash_delete_head_middle_tail_missing | True | deleted head 3, middle 2, tail 1 from injected chain; remaining lookups correct; missing -> NOT_FOUND |
| SampleHashIndex | hash_rehash_growth_all_hits | True | 20 keys from 4 buckets: bucket_count=32 load=0.6250 max_chain=4 |
| TopKMaxHeap | heap_tie_order_and_extract_sorted | True | K=0 rejected; equal-dist keeps smaller ids [3,4,5]; sorted export asc; invariant ok |
| TopKMaxHeap | heap_ae_standard_edist2_k3_and_k1 | True | K=3 heap round arrays match hand table; sorted C(1003,1),D(1004,1),B(1002,2) -> 1 霜霉病; K=1 -> 3 健康叶 |
| TopKMaxHeap | heap_ae_variant_edist1_5_tie_break | True | E(1.5) replaces B; votes 0/1/3 each 1; dist_sum 1.5/1.0/1.0 -> label 1 (smaller id), level=3 |
| TopKMaxHeap | heap_vs_merge_sort_equivalence_with_ties | True | 200 items with many equal distances; K in {1,5,50,200}: identical order (dist, sample_id) |
| MetricBallTree | bt_empty_and_invalid_args | True | n=0 -> ROSE_ERR_EMPTY_INDEX; dim=0 -> ROSE_ERR_INVALID_ARG |
| MetricBallTree | bt_2d_clustered_topk_equivalence | True | n=160 dim=2 leaf=4 nodes=111; 20 queries x K{1,3,5,10,100} exact match; invariants=1 |
| MetricBallTree | bt_256d_clustered_topk_equivalence | True | n=300 dim=256 leaf=8 nodes=115; 10 queries K=5 exact match; invariants=1 |
| MetricBallTree | bt_degenerate_zero_spread_and_k_gt_n | True | 20 coincident points -> single leaf (count=20 > leaf_size allowed for r_max=0); K=5 all d=0; K=100 truncates to 20 |
| MetricBallTree | bt_insert_and_leaf_split | True | leaf_size=2; inserted 3 points; nodes 7 -> 9; invariants=1; KNN matches linear for 5 queries |
| MetricBallTree | bt_boundary_within_dist_eps_not_mispruned | True | query=(0,0), K=1; candidates d=1.0 (id2) vs d=1.0-5e-13 (id1); balltree pred id=1 d=1.000000000000000 equals linear |
| ConfusionGraph | cg_build_conservation_top_edges | True | 0->2(3), 2->4(1), diag={0:5,2:2}: conservation(11)=1, conservation(12)=0, top=[0->2(3), 2->4(1)] |
| ConfusionGraph | cg_bfs_hops_parents_and_dfs_paths | True | BFS from 0: hop[2]=1 hop[4]=2 hop[1]=hop[3]=-1; DFS simple paths [0,2],[0,2,4] weight 4 |
| ConfusionGraph | cg_bidirectional_cycle_terminates_and_mutual_pair | True | 0<->2: DFS terminates in 1 path per source; mutual pair {0,2} weights 2/3; BFS hop[2]=1 |
| ConfusionGraph | cg_zero_error_matrix_and_json | True | diagonal-only cm: num_edges=0, conservation_ok=true, JSON dumped |
| FeatureBank | feature_bank_and_query_vec_roundtrip | True | FEATURE_BANK_BIN header/fields roundtrip; QUERY_VEC_BIN roundtrip; bad magic rejected |
| FW-KkNN | fwkknn_score_priority_and_true_euclidean_dist_sum | True | 2 far votes class0 vs 1 close class1: class1 wins by score; dist_sum uses true sqrt distances (0.5, 10.0) |
| FW-KkNN | fwkknn_equal_score_equal_dsum_smaller_label | True | label 1 vs label 3 equal score & equal dist_sum -> label 1, tie_break_level=3 |
| FW-KkNN | fwkknn_score_tie_resolved_by_dist_sum | True | class1 d={1,3} score == class3 d=~0.9487 -> class3 wins by smaller dist_sum, level=2 |
| FW-KkNN | fwkknn_class_balance_prior_beta | True | beta=0.5 counts {5,20,...}: pi0=sqrt(2), pi1=sqrt(0.5), class0 wins |
| RoseEngine | engine_synthetic_5class_e2e_all_modes | True | 5-class 64d synthetic bank: 30 train / 10 val / 10 test; all 10 test predictions correct and linear==balltree==fullsort; K=100 truncates to 30; invalid k/dim rejected |

**快照摘要**：

| snapshot | 类型 | 关键字段 |
| --- | --- | --- |
| s1_balltree_before | MetricBallTree | n_samples=6, node_count=7, leaf_size=2, invariants_ok=True, extra_meta_bytes=2400, extra_total_bytes=2528 |
| s1_balltree_after_insert | MetricBallTree | n_samples=7, node_count=9, leaf_size=2, invariants_ok=True, extra_meta_bytes=2400, extra_total_bytes=2528 |
| s2_heap_before | TopKMaxHeap | k=3, size=3, capacity=3, invariant_ok=True, extra_bytes=72；items=[1001(类0,d=4), 1002(类1,d=2), 1003(类3,d=1)] |
| s2_heap_after_replace | TopKMaxHeap | k=3, size=3, capacity=3, invariant_ok=True, extra_bytes=72；items=[1002(类1,d=2), 1004(类1,d=1), 1003(类3,d=1)] |

### 6.3 test-ae A–E（手算验收）

**e_dist=2.0 输入点**（查询点 (0,0)）：

| 点 | sample_id | vec | label | dist |
| --- | --- | --- | --- | --- |
| A | 1001 | [4, 0] | 0 黑斑病 | 4 |
| B | 1002 | [0, 2] | 1 霜霉病 | 2 |
| C | 1003 | [1, 0] | 3 健康叶 | 1 |
| D | 1004 | [0, -1] | 1 霜霉病 | 1 |
| E | 1005 | [2, 0] | 0 黑斑病 | 2 |

**e_dist=2.0，K=3 的逐轮堆变化**：

| round | sample | dist | action | reason | heap_size_after |
| --- | --- | --- | --- | --- | --- |
| 1 | A | 4 | insert | 堆未满，尾插并 sift_up | 1 |
| 2 | B | 2 | insert | 堆未满，尾插并 sift_up | 2 |
| 3 | C | 1 | insert | 堆未满，尾插并 sift_up | 3 |
| 4 | D | 1 | replace | 新元素距离更小，替换堆顶并 sift_down | 3 |
| 5 | E | 2 | reject | 等距且 sample_id 更大，拒绝保留 | 3 |

**K=3 / K=1 结果对比**：

| 变体 | K | 排序近邻（点, 类, 距离） | votes | dist_sum | score | 预测 | tie_break_level |
| --- | --- | --- | --- | --- | --- | --- | --- |
| e_dist=2.0（--trace） | K=3 | [('C', 3, 1), ('D', 1, 1), ('B', 1, 2)] | [0, 2, 0, 1, 0] | [0, 3, 0, 1, 0] | [0, 2, 0, 1, 0] | 1 霜霉病 | 1 |
| e_dist=2.0（--trace） | K=1 | [('C', 3, 1)] | [0, 0, 0, 1, 0] | [0, 0, 0, 1, 0] | [0, 0, 0, 1, 0] | 3 健康叶 | 1 |
| e_dist=1.5 | K=3 | [('C', 3, 1), ('D', 1, 1), ('E', 0, 1.5)] | [1, 1, 0, 1, 0] | [1.5, 1, 0, 1, 0] | [1, 1, 0, 1, 0] | 1 霜霉病 | 3 |
| e_dist=1.5 | K=1 | [('C', 3, 1)] | [0, 0, 0, 1, 0] | [0, 0, 0, 1, 0] | [0, 0, 0, 1, 0] | 3 健康叶 | 1 |

**e_dist=2.0 的 --trace 事件序列**：

| step | event | sample | dist | action | reason |
| --- | --- | --- | --- | --- | --- |
| 01 | heap_init | None | None | None | None |
| 02 | heap_offer | A | 4 | insert | 堆未满，尾插并 sift_up |
| 03 | heap_offer | B | 2 | insert | 堆未满，尾插并 sift_up |
| 04 | heap_offer | C | 1 | insert | 堆未满，尾插并 sift_up |
| 05 | heap_offer | D | 1 | replace | 新元素距离更小，替换堆顶并 sift_down |
| 06 | heap_offer | E | 2 | reject | 等距且 sample_id 更大，拒绝保留 |
| Final | equal_vote_decision | None | None | None | None |

**`--e-dist 1.5` 关键变化**：点 E 从 (2,0) 变为 (1.5,0)，dist 从 2 变为 1.5；K=3 时 E 在第 5 轮 `replace` 替换堆顶 B，排序近邻变为 C(1.0)、D(1.0)、E(1.5)，三类各 1 票，距离和为 class 0=1.5、class 1=1、class 3=1，class 1 与 class 3 最近距离和平局，按较小类别号取 `1 霜霉病`，`tie_break_level=3`（见 `test_ae_1_5.json` -> `k3`）。两个 e_dist 的 `variants` 字段都同时包含 `e_dist_2.0` 与 `e_dist_1.5` 的 K=3/K=1 结果：`{"e_dist_2.0": {"k3_pred": 1, "k3_votes": [0, 2, 0, 1, 0], "k3_dist_sum": [0, 3, 0, 1, 0], "k1_pred": 3}, "e_dist_1.5": {"k3_pred": 1, "k3_votes": [1, 1, 0, 1, 0], "k3_dist_sum": [1.5, 1, 0, 1, 0], "k1_pred": 3}}`。

### 6.4 `artifacts/evidence/trace_one.json` 与 predict_one trace 对比

| trace | 文件 | sample_id | split | k | beta | steps 数 | Final 预测 | scores | votes | dist_sum | tie_break_level |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| predict_one trace | `artifacts/predict_one/trace_one.json` | 0 | ONLINE | 1 | 0 | 192 | 0 黑斑病 | [9474.38253006709, 0, 0, 0, 0] | [1, 0, 0, 0, 0] | [0.010224860657728131, 0, 0, 0, 0] | 1 |
| evidence trace | `artifacts/evidence/trace_one.json` | 6 | TEST | 5 | 0.5 | 202 | 0 黑斑病 | [36749.605448010596, 0, 0, 0, 0] | [5, 0, 0, 0, 0] | [0.06552373284004281, 0, 0, 0, 0] | 1 |
| evidence asan trace | `artifacts/evidence/asan/trace_one.json` | 6 | TEST | 5 | 0.5 | 302 | 0 黑斑病 | [36749.605448010596, 0, 0, 0, 0] | [5, 0, 0, 0, 0] | [0.06552373284004281, 0, 0, 0, 0] | 1 |

artifacts/predict_one/trace_one.json 为在线单图查询（sample_id=0, split=ONLINE, k=1, beta=0.0, steps=192, Final pred_label=0 黑斑病, scores=[9474.38253006709,0,0,0,0], votes=[1,0,0,0,0], dist_sum=[0.010224860657728131,0,0,0,0], tie_break_level=1）。artifacts/evidence/trace_one.json 为 sample_id=6（TEST, 查询特征取 bank 行）k=5, beta=0.5 的追踪（steps=202, Final pred_label=0 黑斑病, scores=[36749.605448010596,0,0,0,0], votes=[5,0,0,0,0], dist_sum=[0.06552373284004281,0,0,0,0], tie_break_level=1），asan 版本 steps=302 但 Final 完全相同。两者都预测 0 黑斑病，Top-1 均为 sample_id=22（距离 0.010224860657728131 vs 0.010224863014185685，差异来自在线编码向量与 bank 存取向量的微小差异）；steps 数不同是因为 k 与 beta 不同（k=5 需要更多堆操作/遍历）以及查询来源不同。

## 7. 图与表索引

### 7.1 图片索引（`artifacts/analysis/figures_index.json`，含 SHA-256 与 PIL 尺寸）

| 分组 | 路径 | bytes | 尺寸 | 格式/模式 | sha256 |
| --- | --- | --- | --- | --- | --- |
| evidence | `artifacts/evidence/fig1_system_flow.png` | 773,799 | 4245×2647 | PNG/RGBA | 373eae04f1ed8a0bf39c82856b33d8931768b589445dd156988d2c92e91fade7 |
| evidence | `artifacts/evidence/fig2_exp2_bench.png` | 981,209 | 5277×5534 | PNG/RGBA | 37e053caad691dbb024238724b5ce654fd343bd61ae313cf4dd4e9613d5f6c36 |
| evidence | `artifacts/evidence/fig3_single_prediction.png` | 3,156,883 | 4788×2812 | PNG/RGBA | 696036854f8d5d7225c71251df8f1f9271181a261092b1095baf57d6fceaaa4e |
| evidence | `artifacts/evidence/fig_confusion_pair.png` | 325,033 | 4008×1923 | PNG/RGBA | 4b31deec9758bef003481056c3d01e60b21769e62adb878398d22f2c272f02fa |
| evidence | `artifacts/evidence/fig_exp1_accuracy.png` | 250,511 | 3984×1997 | PNG/RGBA | 1fc7a91a5330b525840aac3727583467a10b627a7be598abc59ee5b5cc6ab92f |
| evidence | `artifacts/evidence/figA1_ae_flow.png` | 523,749 | 4128×2416 | PNG/RGBA | b0407a174f15c8a7e24dfd3cc6c61a307499e93b503f7c2ec5e72ff07bb10bf9 |
| evidence | `artifacts/evidence/figS1_balltree_state.png` | 766,343 | 7001×2612 | PNG/RGBA | 8bdd48df684670ffe039fab5f942f7e466aab995248ff885a04e2668cbe3d542 |
| evidence | `artifacts/evidence/figS2_heap_state.png` | 437,507 | 4189×2607 | PNG/RGBA | dd73b74ab7dd91989f27281e38566ad7e6e97c94fbffc215452b5da45b3e46bf |
| exp1_figures | `artifacts/exp1/figures/fig_confusion_pair.png` | 325,033 | 4008×1923 | PNG/RGBA | 4b31deec9758bef003481056c3d01e60b21769e62adb878398d22f2c272f02fa |
| exp1_figures | `artifacts/exp1/figures/fig_exp1_accuracy.png` | 250,511 | 3984×1997 | PNG/RGBA | 1fc7a91a5330b525840aac3727583467a10b627a7be598abc59ee5b5cc6ab92f |
| exp2_figures | `artifacts/exp2/figures/fig2_exp2_bench.png` | 981,209 | 5277×5534 | PNG/RGBA | 37e053caad691dbb024238724b5ce654fd343bd61ae313cf4dd4e9613d5f6c36 |
| predict_one | `artifacts/predict_one/fig3_single_prediction.png` | 3,156,883 | 4788×2812 | PNG/RGBA | 696036854f8d5d7225c71251df8f1f9271181a261092b1095baf57d6fceaaa4e |
| docs_screenshots | `docs/screenshots/console_batch.png` | 180,103 | 1440×1100 | PNG/RGB | f3a6effdf2137399535cbaaf4389c8000598bc406f0756d07d1244274452916a |
| docs_screenshots | `docs/screenshots/console_dataset_imported.png` | 166,210 | 1440×1100 | PNG/RGB | d51a2e2561b3bd6ba72fcc454174aaa9441d88e8ba6d012427c987f1f709e358 |
| docs_screenshots | `docs/screenshots/console_overview.png` | 208,436 | 1440×1100 | PNG/RGB | 62a50d0280de405776d286c339c6537c95f1589e477b92516739879b28fba0a1 |
| docs_screenshots | `docs/screenshots/console_predict.png` | 256,973 | 1440×1100 | PNG/RGB | 68652bb33367fe40ddb01366f1e5b2e5f0d036fb1fb481ba0c3f00635e5e5de0 |
| docs_screenshots | `docs/screenshots/console_report_page.png` | 122,154 | 1440×1100 | PNG/RGB | 3a2d3e1fc24352137fb14faceac4435887e0cacb19d01564eeb9f666d6d3dd56 |
| docs_screenshots | `docs/screenshots/console_results.png` | 187,720 | 1440×1100 | PNG/RGB | 81a30fb6c95fcbec0f82d1fbc67548e60f99a5d48eb250930cee48055447d4f6 |
| analysis_generated | `artifacts/analysis/param_change/k1_beta0_balltree/fig.png` | 3,156,883 | 4788×2812 | PNG/RGBA | 696036854f8d5d7225c71251df8f1f9271181a261092b1095baf57d6fceaaa4e |
| analysis_generated | `artifacts/analysis/param_change/k1_beta0_linear/fig.png` | 3,155,133 | 4788×2812 | PNG/RGBA | 1a3bcd4c72f2796273ff8637a63a73065ba1e9b5345797cce2a9cbbdd7c46493 |
| analysis_generated | `artifacts/analysis/param_change/k3_beta05_balltree/fig.png` | 3,200,174 | 4788×2812 | PNG/RGBA | 7aa4d938db61e2530278b1d50eb9b38ca90e5bd7cd018cdd1d0f8415ac5cbd9c |
| analysis_generated | `artifacts/analysis/param_change/k3_beta0_balltree/fig.png` | 3,196,145 | 4788×2812 | PNG/RGBA | 7178bc9b8e5161d04c5a7c2c08d7cab22129f2e266b6f965c2c5d76f24c5b740 |
| analysis_generated | `artifacts/analysis/r02422_fig.png` | 3,043,886 | 4757×2812 | PNG/RGBA | 2b9326afd2ea71eb5920fb03f75c103bf4b7237d8cd23b5fdeb7cb9cbea98ef0 |

### 7.2 表格 / 证据文件索引

| 证据项 | 主文件 | 产出方式 | exit code |
| --- | --- | --- | --- |
| 参数变更 A/B/C/D | `artifacts/analysis/param_change_summary.json`；`artifacts/analysis/param_change/*/pred_one.json`、`trace_one.json`、`fig.png`；`artifacts/logs/analysis_param_change.log` | 4 次 `python -B -m rose_detect predict-one ...`（见 §1.1） | 0 |
| R02422 深挖 | `artifacts/analysis/r02422_analysis.json`；`r02422_predict.json`；`r02422_trace.json`；`r02422_trace_bank.json`；`r02422_fullk_predict_one.json`；`artifacts/logs/analysis_r02422.log` | `predict-one`、`trace-one`、K=8585 `predict-one`、`predict-batch`（见 §2.1） | 0 |
| 特征对照 / 混淆矩阵 | `artifacts/analysis/feature_comparison.json`；源 `artifacts/exp1/exp1_summary.json` 与 4 份 `confusion_matrix_test.csv` | 解析仓库既有实验一产物 | — |
| 模型与特征库细节 | `artifacts/analysis/model_details.json`；源 `artifacts/train_encoder/models/metric_encoder_metadata.json`、checkpoint、三轨 bank header、`artifacts/predict_one/trace_one.json`、`artifacts/evidence/trace_one.json` | 解析 + file hash + torch state_dict shape | — |
| C11 结构测试 | `artifacts/analysis/c11_summary.json`；`artifacts/analysis/c11/{version,test_ds,test_ae_2_0_trace,test_ae_1_5,verify_equiv_now}.json`；`artifacts/logs/analysis_c11.log` | `build/rose_engine.exe version/test-ds/test-ae/verify-equiv` | 0 |
| 图片索引 | `artifacts/analysis/figures_index.json` | PIL 读取尺寸 + SHA-256 | — |
| 本附录 | `docs/COURSE_EVIDENCE_APPENDIX.md` | 汇总上述真实输出 | — |

## 8. 失败、限制与未验证项记录（不隐藏）

1. **PowerShell 包装脚本空值错误（非引擎失败）**：第一次运行 `.\build\rose_engine.exe trace-one ...` 时，引擎命令本身 `EXIT=0` 且生成 `artifacts/analysis/r02422_trace_bank.json`（50,926 bytes），但外层 PowerShell 在拼接空 stderr 时对 null 调用 `.Trim()` 报错“不能对值为 Null 的表达式调用方法。”，导致该次日志块未按预期写入；随后手工补写了日志块（因此 `artifacts/logs/analysis_r02422.log` 中 `r02422_trace_one_bank_sample` 出现两次，均指向同一次成功的引擎运行）。
2. **探索性 JSON 解析错误（已修复）**：第一次探查 `test_ae_*.json` 时脚本假设 `variants` 是平铺结构，出现 `KeyError: 'e_dist'`；另一次假设 `--e-dist 1.5` 输出含 `trace` 字段，出现 `KeyError: 'trace'`（`--trace` 只在 2.0 命令中传入）。修正为读取真实 schema（`variants.<e_dist>.k3/k1`；`trace` 仅 2.0 存在）。这两次是辅助解析脚本错误，不是数据或引擎错误。
3. **`test-ae --e-dist 1.5` 未传 `--trace`**：按任务要求只运行了 `test-ae --e-dist 1.5`，所以 `artifacts/analysis/c11/test_ae_1_5.json` 无 `trace` 键；其 `variants` 仍包含 e_dist=2.0 与 1.5 的 K=3/K=1 结果。`test-ae --e-dist 2.0 --trace` 的 trace 共 7 项事件。
4. **浮点微小差异**：`docs/research/02_metric_learning_inference.md` 记载最近 class 4 距离为 `1.4896888128`（sample 8403）、Top-1 为 `0.0434638711`（sample 7852）；本机复算（C 引擎 K=8585 全量输出）Top-1 为 `0.043463871116496085`，最近 class 4 为 `1.48968881340398`，class 4 数值与文档约差 6.09e-10。本附录统一采用本机复算值；Top-1 完全一致。
5. **R02422 的“图像内容原因”未做像素级验证**：可观察到的硬证据是 Top-5/Top-10 全部为健康叶、最近健康叶距离 0.043463871116496085、最近虫孔距离 1.48968881340398；关于“虫孔局部较小/全局平均池化丢失局部信息”的说明属于可能原因，未做病斑定位或遮挡实验验证。
6. **实验一/实验二未重新训练或重跑计时**：第 3、4 节数值来自仓库既有 `artifacts/exp1/` 与 `artifacts/exp2/` 产物；为确认当前二进制，已独立复跑 `verify-equiv`（exit 0，0 差异）与 `predict-batch`（exit 0，489/490，唯一误分 R02422）。实验二的计时绝对值受机器负载影响，原始 3 次值均已列出。
7. **文件写入范围**：本轮只新增/写入 `artifacts/analysis/**`、`artifacts/logs/analysis_*.log`、`docs/COURSE_EVIDENCE_APPENDIX.md`；未修改源码、测试、README、其它 docs、已存在的 artifacts 或 dist。
8. **DOCX 渲染核验范围**：`docs/COURSE_DESIGN_REPORT.docx` 由 python-docx 生成并重新打开做结构校验（196 段、38 个表格、9 张内嵌图片）；`docProps/app.xml` 的模板默认 `Microsoft Macintosh Word` 与 `<Pages>1</Pages>` 已由构建脚本改写/移除，不声称实际页数。另用 LibreOffice 26.2.7.3 headless 转为 PDF（exit 0、39 页）并用 pdftoppm 抽查封面与表格页渲染（`docs/screenshots/course_report_page_*.png`）；本机未安装 Microsoft Word，未在 Microsoft Word 中核对分页。
9. **Windows 非管理员 `tmpfile()` 修复**：用户实测 Windows 成品在普通用户下 `test-ds` exit 2、`trace-one` 误报 `ROSE_ERR_OUT_OF_MEMORY`（exit 8）。根因是 MinGW `tmpfile()` 在 `C:\` 根目录建文件，普通用户无写权限。已新增 `rose_tmpfile()`（`c/src/rose_platform.c`：Windows 在 `%TEMP%` 用 `_O_TEMPORARY` 创建关闭即删；POSIX 用 `mkstemp`+`unlink`），替换全部 `tmpfile()` 并重新编译所有引擎与打包文件。受限令牌复测由 `TEST_DS_EXIT=2` / `TRACE_ONE_EXIT=8` 变为 `TEST_DS_EXIT=0` / `TRACE_ONE_EXIT=0`；详见 `docs/ISSUE_WIN_TMPFILE_FIX.md` 与 `artifacts/logs/tmpfile_fix_*.log`。
