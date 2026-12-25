"""命令行入口：``python -m litmerge run --input data/raw --out out``。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .dedup import DedupParameters
from .pipeline import analyze
from .report import filtered_to_csv, groups_to_csv, merged_to_csv, result_to_json, result_to_markdown
from .sources import load_path


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="litmerge", description="多源文献记录归一化与保守去重")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="分析本地来源文件")
    run.add_argument("--input", required=True, help="来源文件或目录")
    run.add_argument("--out", default="out", help="输出目录")
    run.add_argument("--dataset", default="dataset", help="数据集名称")
    run.add_argument("--similarity", type=float, default=0.85, help="题名词项相似度阈值")
    run.add_argument("--year-gap", type=int, default=1, help="允许的最大年份差")
    run.add_argument("--include-raw", action="store_true", help="JSON 中包含原始记录")

    demo = sub.add_parser("demo", help="分析内置真实数据集")
    demo.add_argument("--out", default="out", help="输出目录")
    return parser


def _write_outputs(result, out_dir: Path, include_raw: bool = False) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    files = {
        "result.json": result_to_json(result, include_raw=include_raw),
        "groups.csv": groups_to_csv(result),
        "filtered.csv": filtered_to_csv(result),
        "merged.csv": merged_to_csv(result),
        "report.md": result_to_markdown(result),
    }
    for name, content in files.items():
        path = out_dir / name
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = _build_parser().parse_args(argv)
    root = Path(__file__).resolve().parents[1]

    if args.command == "demo":
        input_path = root / "data" / "raw"
        dataset = "builtin-real-dataset"
        params = DedupParameters()
        out_dir = Path(args.out)
        include_raw = False
    else:
        input_path = Path(args.input)
        dataset = args.dataset
        params = DedupParameters(
            title_similarity_threshold=args.similarity,
            max_year_gap=args.year_gap,
        )
        out_dir = Path(args.out)
        include_raw = args.include_raw

    records = load_path(input_path)
    result = analyze(records, dataset=dataset, params=params)
    written = _write_outputs(result, out_dir, include_raw=include_raw)

    summary = {
        "dataset": result.dataset,
        "input_records": result.stats["input_records"],
        "kept_records": result.stats["kept_records"],
        "filtered_records": result.stats["filtered_records"],
        "merged_groups": result.stats["dedup"]["merged_groups"],
        "suspected_groups": result.stats["dedup"]["suspected_groups"],
        "output_records": result.stats["output_records"],
        "outputs": [str(path) for path in written],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
