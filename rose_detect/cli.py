"""Unified CLI entry point: ``rose-detect <subcommand> ...`` (9 business subcommands + ``console``)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except Exception:
            pass


def _print_json(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--engine", default=None, help="rose_engine executable (default: auto-discover)")


def build_parser() -> argparse.ArgumentParser:
    from . import __version__

    parser = argparse.ArgumentParser(
        prog="rose-detect",
        description="基于机器视觉的玫瑰花叶病虫害检测系统（Python 编排层 + ISO C11 rose_engine）",
    )
    parser.add_argument("--version", action="version", version=f"rose-detect {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. prepare-data
    p = sub.add_parser("prepare-data", help="多源隔离/归一/去重/同源聚类/7:1:2 分层/仅训练集 5× 增强")
    p.add_argument("--dataset-root", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--external-split", default=None)
    p.add_argument("--audit-variant-root", default=None)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--ratios", type=float, nargs=3, default=[0.7, 0.1, 0.2])
    p.add_argument("--aug-factor", type=int, default=5)
    _add_common(p)

    # 2. train-encoder
    p = sub.add_parser("train-encoder", help="ConvNeXt-Tiny + Projection Neck (768→256) ArcFace+SupCon 度量微调")
    p.add_argument("--dataset-root", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--train-mode", choices=["full", "neck-only"], default="full")
    p.add_argument("--epochs-warmup", type=int, default=5)
    p.add_argument("--epochs-finetune", type=int, default=25)
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--patience", type=int, default=6)
    p.add_argument("--no-progress", action="store_true")
    _add_common(p)

    # 3. extract-features
    p = sub.add_parser("extract-features", help="统一无路径预处理离线提取 256/768/64 维特征库")
    p.add_argument("--dataset-root", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--track", choices=["deep-trained", "deep-frozen", "traditional", "all"], required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--encoder-ckpt", default=None)
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--batch-size", type=int, default=32)
    _add_common(p)

    # 4. validate
    p = sub.add_parser("validate", help="在无增强 VAL 上网格搜索 (K*, beta*)")
    p.add_argument("--feature-bank", required=True)
    p.add_argument("--k-grid", nargs="+", type=int, default=[1, 3, 5, 7, 9, 11, 15])
    p.add_argument("--beta-grid", nargs="+", type=float, default=[0.0, 0.5])
    p.add_argument("--out-dir", required=True)
    p.add_argument("--include-aug", type=int, default=1)
    _add_common(p)

    # 5. exp1-features
    p = sub.add_parser("exp1-features", help="实验一：传统 64 vs 冻结 768 vs 微调 256 + 5×增强消融")
    p.add_argument("--trad-bank", required=True)
    p.add_argument("--deep-trained-bank", required=True)
    p.add_argument("--deep-frozen-bank", default=None)
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--beta", type=float, required=True)
    p.add_argument("--out-dir", required=True)
    _add_common(p)

    # 6. exp2-structures
    p = sub.add_parser("exp2-structures", help="实验二：等价校验 + 3 次计时 + 多规模趋势")
    p.add_argument("--deep-trained-bank", required=True)
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--beta", type=float, required=True)
    p.add_argument("--leaf-size", type=int, default=16)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--scaler", default=None)
    p.add_argument("--trials", type=int, default=3)
    _add_common(p)

    # 7. predict-one
    p = sub.add_parser("predict-one", help="纯在线单图预测（像素解码后剥离路径）")
    p.add_argument("--image", required=True)
    p.add_argument("--encoder-ckpt", required=True)
    p.add_argument("--train-bank", required=True)
    p.add_argument("--scaler", required=True)
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--beta", type=float, required=True)
    p.add_argument("--retrieval-mode", choices=["balltree", "linear", "fullsort"], default="balltree")
    p.add_argument("--leaf-size", type=int, default=16)
    p.add_argument("--trace-out", default=None)
    p.add_argument("--compare-modes", action="store_true")
    p.add_argument("--out-json", default=None)
    p.add_argument("--figure-out", default=None)
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    _add_common(p)

    # 8. predict-batch
    p = sub.add_parser("predict-batch", help="批量评测 TEST + 5×5 混淆矩阵 + 混淆图分析")
    p.add_argument("--feature-bank", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--beta", type=float, required=True)
    p.add_argument("--retrieval-mode", choices=["balltree", "linear"], default="balltree")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--filter-pair", default=None)
    p.add_argument("--scaler", default=None)
    p.add_argument("--verify-online-subset", type=int, default=0)
    p.add_argument("--dataset-root", default=None)
    p.add_argument("--encoder-ckpt", default=None)
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    _add_common(p)

    # 9. export-evidence
    p = sub.add_parser("export-evidence", help="导出 C11 测试/追踪/高清图/去头静态审计全套证据")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--deep-trained-bank", default=None)
    p.add_argument("--sample-id", type=int, default=None)
    p.add_argument("--e-dist", type=float, default=2.0)
    p.add_argument("--exp1-summary", default=None)
    p.add_argument("--bench-json", default=None)
    p.add_argument("--pred-one-json", default=None)
    p.add_argument("--image", default=None)
    p.add_argument("--encoder-ckpt", default=None)
    p.add_argument("--scaler", default=None)
    _add_common(p)

    # 10. console (offline visual console; not a JSON business subcommand)
    p = sub.add_parser("console", help="启动离线可视化操控台（浏览器点击按钮操作，默认 127.0.0.1:8765）")
    p.add_argument("--host", default="127.0.0.1", help="监听地址；默认仅本机 127.0.0.1。0.0.0.0 无鉴权，仅限受信网络并会显示警告")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--artifacts", default=None)
    p.add_argument("--dataset-root", default=None)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--skip-preflight", action="store_true", help="跳过运行环境预检（仅在已确认环境可用时使用）")
    _add_common(p)

    # 11. preflight (environment self-check before running anything else)
    p = sub.add_parser("preflight", help="运行环境预检：缺失依赖时给出安装命令并阻止继续使用")
    p.add_argument("--profile", choices=["browse", "runtime", "build"], default="runtime",
                   help="runtime=使用已编译引擎（默认）；build=从源码编译，gcc/cmake/make 变为必需")
    p.add_argument("--json", action="store_true", help="以 JSON 输出检查结果")
    p.add_argument("--allow-missing", action="store_true", help="即使缺失必需项也返回 0（仅用于排查）")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command

    try:
        if cmd == "preflight":
            from .preflight import preflight_main

            return preflight_main(
                profile=getattr(args, "profile", "runtime"),
                as_json=bool(getattr(args, "json", False)),
                allow_missing=bool(getattr(args, "allow_missing", False)),
            )

        # 环境预检门禁：缺必需项时阻止业务命令启动。操控台例外——它内部按
        # browse 档自行门禁（缺 torch 等重依赖时仍可浏览结果，仅识别/训练
        # 入口被禁用），不能在 CLI 层被 runtime 档一刀切拦死。
        from .preflight import enforce_preflight, format_report, skip_requested

        explicit_skip = bool(getattr(args, "skip_preflight", False))
        if cmd != "console" and not explicit_skip and not skip_requested():
            blocked = enforce_preflight("runtime")
            if blocked is not None:
                sys.stderr.write(format_report(blocked) + "\n")
                sys.stderr.write("已阻止继续使用系统：请先按上面的安装命令补齐缺失项，或确认环境后使用 --skip-preflight / ROSE_SKIP_PREFLIGHT=1。\n")
                _print_json(
                    {
                        "command": cmd,
                        "ok": False,
                        "blocked_by": "preflight",
                        "profile": blocked.get("profile"),
                        "missing_required": blocked.get("missing_required"),
                        "install_commands": blocked.get("install_commands"),
                    }
                )
                return 3

        if cmd == "prepare-data":
            from .data_governance import prepare_data

            res = prepare_data(
                args.dataset_root,
                args.out_dir,
                external_split=args.external_split,
                audit_variant_root=args.audit_variant_root,
                seed=args.seed,
                ratios=tuple(args.ratios),
                aug_factor=args.aug_factor,
                progress=True,
            )
            _print_json(
                {
                    "command": "prepare-data",
                    "ok": True,
                    "seed": res.get("seed"),
                    "ratios": res.get("ratios"),
                    "aug_factor": res.get("aug_factor"),
                    "totals": res.get("totals"),
                    "per_class": res.get("per_class"),
                    "exclusion_reasons": res.get("exclusion_reasons"),
                    "unmapped_excluded": res.get("unmapped_excluded"),
                    "homology_groups_total": res.get("homology_groups_total"),
                    "homology_groups_multi": res.get("homology_groups_multi"),
                    "homology_criteria": res.get("homology_criteria"),
                    "conservation_asserted": res.get("conservation_asserted"),
                    "val_aug_count": res.get("val_aug_count"),
                    "test_aug_count": res.get("test_aug_count"),
                    "aug_parents_all_train_orig": res.get("aug_parents_all_train_orig"),
                    "output_files": res.get("output_files"),
                    "output_paths": res.get("output_paths"),
                }
            )
            return 0

        if cmd == "train-encoder":
            from .encoder import train_encoder

            res = train_encoder(
                args.dataset_root,
                args.manifest,
                args.out_dir,
                seed=args.seed,
                device=args.device,
                train_mode=args.train_mode,
                epochs_warmup=args.epochs_warmup,
                epochs_finetune=args.epochs_finetune,
                batch_size=args.batch_size,
                patience=args.patience,
                progress=not args.no_progress,
            )
            _print_json(
                {
                    "command": "train-encoder",
                    "ok": True,
                    "checkpoint": res.get("checkpoint"),
                    "metadata_json": res.get("metadata_json"),
                    "audit_json": res.get("audit_json"),
                    "train_log_json": res.get("train_log_json"),
                    "best_epoch": res.get("best_epoch"),
                    "best_val_acc": res.get("best_val_acc"),
                    "best_val_margin_ratio": res.get("best_val_margin_ratio"),
                    "train_rows": res.get("train_rows"),
                    "val_rows": res.get("val_rows"),
                    "test_rows_excluded_from_training": res.get("test_rows_excluded_from_training"),
                    "head_strip_audit": res.get("head_strip_audit"),
                    "elapsed_sec": res.get("elapsed_sec"),
                }
            )
            return 0

        if cmd == "extract-features":
            out = Path(args.out_dir)
            out.mkdir(parents=True, exist_ok=True)
            results: Dict[str, Any] = {}
            if args.track in ("traditional", "all"):
                from .traditional import extract_traditional_bank

                results["traditional"] = extract_traditional_bank(
                    args.dataset_root, args.manifest, out / "traditional", batch_size=args.batch_size
                )
            if args.track in ("deep-trained", "all"):
                from .encoder import extract_deep_features

                if not args.encoder_ckpt:
                    raise ValueError("--track deep-trained/all requires --encoder-ckpt")
                results["deep-trained"] = extract_deep_features(
                    args.dataset_root,
                    args.manifest,
                    "deep-trained",
                    out / "deep_trained",
                    encoder_ckpt=args.encoder_ckpt,
                    device=args.device,
                    batch_size=args.batch_size,
                )
            if args.track in ("deep-frozen", "all"):
                from .encoder import extract_deep_features

                results["deep-frozen"] = extract_deep_features(
                    args.dataset_root,
                    args.manifest,
                    "deep-frozen",
                    out / "deep_frozen",
                    encoder_ckpt=args.encoder_ckpt,
                    device=args.device,
                    batch_size=args.batch_size,
                )
            _print_json({"command": "extract-features", "ok": True, "track": args.track, "results": results})
            return 0

        if cmd == "validate":
            from .experiments import validate

            res = validate(
                Path(args.feature_bank),
                Path(args.out_dir),
                k_grid=args.k_grid,
                beta_grid=args.beta_grid,
                include_aug=args.include_aug,
                engine=args.engine,
            )
            _print_json(
                {
                    "command": "validate",
                    "ok": True,
                    "summary": res["summary"],
                    "grid": res["select_k"].get("grid"),
                    "best": res["select_k"].get("best"),
                }
            )
            return 0

        if cmd == "exp1-features":
            from .experiments import exp1_features

            res = exp1_features(
                Path(args.trad_bank),
                Path(args.deep_trained_bank),
                deep_frozen_bank=Path(args.deep_frozen_bank) if args.deep_frozen_bank else None,
                k=args.k,
                beta=args.beta,
                out_dir=Path(args.out_dir),
                engine=args.engine,
            )
            _print_json({"command": "exp1-features", "ok": True, "summary": res})
            return 0

        if cmd == "exp2-structures":
            from .experiments import exp2_structures

            res = exp2_structures(
                Path(args.deep_trained_bank),
                args.k,
                args.beta,
                Path(args.out_dir),
                leaf_size=args.leaf_size,
                scaler=Path(args.scaler) if args.scaler else None,
                engine=args.engine,
                trials=args.trials,
            )
            bench = res["bench"]
            _print_json(
                {
                    "command": "exp2-structures",
                    "ok": True,
                    "summary": res["summary"],
                    "bench_key_metrics": {
                        "k": bench.get("k"),
                        "beta": bench.get("beta"),
                        "trials": bench.get("trials"),
                        "preprocess_ms": bench.get("preprocess_ms"),
                        "index_build_ms": bench.get("index_build_ms"),
                        "equivalence_gate": bench.get("equivalence_gate"),
                        "linear_median_ms": bench.get("main_experiment", {}).get("linear", {}).get("median_ms"),
                        "balltree_median_ms": bench.get("main_experiment", {}).get("balltree", {}).get("median_ms"),
                        "linear_avg_dist_calcs": bench.get("main_experiment", {}).get("linear", {}).get("avg_dist_calcs"),
                        "balltree_avg_dist_calcs": bench.get("main_experiment", {}).get("balltree", {}).get("avg_dist_calcs"),
                        "balltree_prune_rate": bench.get("main_experiment", {}).get("balltree", {}).get("prune_rate"),
                    },
                }
            )
            return 0

        if cmd == "predict-one":
            from .predict import predict_one

            res = predict_one(
                args.image,
                args.encoder_ckpt,
                args.train_bank,
                args.scaler,
                k=args.k,
                beta=args.beta,
                retrieval_mode=args.retrieval_mode,
                trace_out=args.trace_out,
                compare_modes=args.compare_modes,
                out_json=args.out_json,
                figure_out=args.figure_out,
                engine=args.engine,
                leaf_size=args.leaf_size,
                device=args.device,
            )
            _print_json({"command": "predict-one", "ok": True, "result": res})
            return 0

        if cmd == "predict-batch":
            from .predict import predict_batch

            res = predict_batch(
                args.feature_bank,
                args.manifest,
                args.k,
                args.beta,
                retrieval_mode=args.retrieval_mode,
                out_dir=args.out_dir,
                filter_pair=args.filter_pair,
                scaler=args.scaler,
                verify_online_subset=args.verify_online_subset,
                dataset_root=args.dataset_root,
                encoder_ckpt=args.encoder_ckpt,
                engine=args.engine,
                device=args.device,
            )
            _print_json(
                {
                    "command": "predict-batch",
                    "ok": True,
                    "out_dir": res["out_dir"],
                    "pred_csv": res["pred_csv"],
                    "cm_csv": res["cm_csv"],
                    "misclassified_csv": res["misclassified_csv"],
                    "graph_json": res["graph_json"],
                    "pair_csv": res["pair_csv"],
                    "total": res["predict_batch"].get("total"),
                    "correct": res["predict_batch"].get("correct"),
                    "accuracy": res["predict_batch"].get("accuracy"),
                    "confusion_matrix": res["predict_batch"].get("confusion_matrix"),
                    "row_totals": res["predict_batch"].get("row_totals"),
                    "per_class_recall": res["predict_batch"].get("per_class_recall"),
                    "graph_summary": {
                        "num_edges": res["graph_analyze"].get("num_edges"),
                        "total_misclassified": res["graph_analyze"].get("total_misclassified"),
                        "conservation_ok": res["graph_analyze"].get("conservation_ok"),
                        "top_edges": res["graph_analyze"].get("top_edges", [])[:3]
                        if isinstance(res["graph_analyze"].get("top_edges"), list)
                        else None,
                        "mutual_pairs": res["graph_analyze"].get("mutual_pairs"),
                    },
                    "cm_verification": res["cm_verification"],
                    "online_offline_json": res["online_offline_json"],
                    "online_offline_passed": res["online_offline_passed"],
                }
            )
            return 0

        if cmd == "export-evidence":
            from .evidence import export_evidence

            res = export_evidence(
                Path(args.out_dir),
                deep_trained_bank=Path(args.deep_trained_bank) if args.deep_trained_bank else None,
                sample_id=args.sample_id,
                e_dist=args.e_dist,
                engine=args.engine,
                exp1_summary=Path(args.exp1_summary) if args.exp1_summary else None,
                bench_json=Path(args.bench_json) if args.bench_json else None,
                pred_one_json=Path(args.pred_one_json) if args.pred_one_json else None,
                image_path=Path(args.image) if args.image else None,
                encoder_ckpt=Path(args.encoder_ckpt) if args.encoder_ckpt else None,
                scaler=Path(args.scaler) if args.scaler else None,
            )
            _print_json({"command": "export-evidence", "ok": True, "index": res})
            return 0

        if cmd == "console":
            import os

            from .console import console_main

            if getattr(args, "engine", None):
                os.environ["ROSE_ENGINE"] = str(args.engine)
            return console_main(
                host=args.host,
                port=args.port,
                artifacts=args.artifacts,
                dataset_root=args.dataset_root,
                open_browser=not args.no_browser,
                skip_preflight=explicit_skip,
            )

        parser.error(f"unknown command: {cmd}")
        return 2
    except Exception as exc:  # pragma: no cover - CLI boundary
        sys.stderr.write(f"[rose-detect {cmd}] ERROR: {type(exc).__name__}: {exc}\n")
        try:
            _print_json({"command": cmd, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
