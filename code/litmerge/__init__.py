"""LitMerge：多源文献记录归一化与保守去重。"""

from .dedup import DedupParameters, deduplicate
from .merge import merge_group
from .models import AnalysisResult, MergedRecord, Record
from .pipeline import analyze
from .quality import apply_quality_gate, evaluate_record
from .report import (
    filtered_to_csv,
    groups_to_csv,
    merged_to_csv,
    result_to_json,
    result_to_markdown,
)
from .sources import load_path, parse_text

__version__ = "1.0.0"

__all__ = [
    "AnalysisResult",
    "DedupParameters",
    "MergedRecord",
    "Record",
    "analyze",
    "apply_quality_gate",
    "deduplicate",
    "evaluate_record",
    "filtered_to_csv",
    "groups_to_csv",
    "load_path",
    "merge_group",
    "merged_to_csv",
    "parse_text",
    "result_to_json",
    "result_to_markdown",
]
