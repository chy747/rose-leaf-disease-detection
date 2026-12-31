# 正式交付主线说明（MAINLINE）

> 本文件是仓库交付口径的权威说明；与其他目录或历史产物冲突时，以本文件为准。

## 1. 正式交付主线

| 组成 | 路径 | 说明 |
| --- | --- | --- |
| C11 引擎 | `c/src/*.c` + `c/cli/rose_engine_main.c` → `rose_engine(.exe)` | 15 个子命令全部真实实现 |
| Python 编排 | `rose_detect/` | 数据治理、特征提取、训练、评测、报告、控制台 |
| 离线控制台 | `rose_detect/console.py` + `console_ui.py` | 纯标准库 HTTP 服务 + 离线中文单页 |
| 数据与特征资产 | `artifacts/` | 清单、特征库、scaler、模型权重、验收与报告产物 |
| 双端成品 | Windows dist / WSL dist（仓库外） | 自带 `.venv`、引擎、模型与预训练权重缓存 |
| 演示包 | `artifacts/release/packages/rose-demo-win64-<ver>.zip` | 零依赖 Windows 演示（引擎 + 特征库 + bat） |
| 构建与发布 | `scripts/build.ps1` / `build.sh` / `build_dist.py` / `build_release.py` / `build_demo_package.py` | 编译、打包、验收与发布 |

## 2. 引擎子命令（全部真实实现）

`test-ds`、`test-ae`、`fit-scaler`、`select-k`、`verify-equiv`、`predict-one`、`predict-batch`、`bench`、`trace-one`、`dump-vec`、`graph-analyze`、`cm-from-csv`、`version`、`help`。

## 3. 权威目录与辅助目录

- **权威**：`c/`（引擎源码）、`rose_detect/`（编排源码）、`tests/`（回归测试）、`scripts/`（构建/验收）、`docs/`（报告与指南）、`artifacts/`（证据）。
- **辅助**：`docs/research/`、`docs/screenshots/`、`artifacts/analysis/`、`artifacts/console_outputs/`（运行时生成，已 gitignore）。
- 修改以 `git` 提交历史为准；文档与代码不一致时，以代码 + 测试输出为准并更新文档。

## 4. 交付校验（发布前必跑）

```powershell
python -m pytest tests -q -p no:cacheprovider        # 全量回归（140 项）
cmake -S . -B build && cmake --build build && ctest --test-dir build --output-on-failure   # C11 CTest（4 项）
python -B scripts\build_release.py                  # 引擎 + 11 项验收
python -B scripts\build_dist.py --dist-dir <DIST> --runtime-python <DIST>\.venv\Scripts\python.exe --pretrained-cache <CACHE>
python -B scripts\build_demo_package.py             # 免编译演示包
python -B scripts\build_report.py --artifacts artifacts --out artifacts\report\dashboard.html
python -B scripts\build_course_report_docx.py       # 课程设计报告 docx
```

## 5. 版本与发布约定

- 版本号：`rose_detect/__init__.py` 的 `__version__`（当前 1.3.0）。
- Release tag：`vX.Y.Z-course`；资产为 `rose-release-X.Y.Z-win-x64.zip`、`rose-release-X.Y.Z-linux-x64.tar.gz` 与 `rose-demo-win64-X.Y.Z.zip`。
- 每个 Release 的 `RELEASE_MANIFEST.json`、`acceptance/` 与 `SHA256SUMS.txt` 随包提供，下载后可离线核对。
