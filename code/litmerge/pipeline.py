"""分析流水线：质量门 → 保守去重 → 字段合并 → 统计。"""

from __future__ import annotations

from collections import Counter
from typing import Iterable

from .dedup import DedupParameters, deduplicate
from .merge import merge_group
from .models import AnalysisResult, MergedRecord, Record
from .quality import apply_quality_gate


def analyze(
    records: Iterable[Record],
    *,
    dataset: str = "dataset",
    params: DedupParameters | None = None,
) -> AnalysisResult:
    """对一批统一记录执行完整分析。"""

    params = params or DedupParameters()
    all_records = list(records)
    kept, filter_decisions = apply_quality_gate(all_records)
    dedup_result = deduplicate(kept, params)

    index = {record.record_id: record for record in kept}
    merged: list[MergedRecord] = []
    in_merged_group: set[str] = set()
    for group in dedup_result.groups:
        if group.kind != "merged":
            continue
        members = [index[member_id] for member_id in group.member_ids if member_id in index]
        if len(members) < 2:
            continue
        merged.append(merge_group(members, group.group_id))
        in_merged_group.update(group.member_ids)

    for record in kept:
        if record.record_id in in_merged_group:
            continue
        merged.append(merge_group([record], None))

    merged.sort(key=lambda item: (item.year or 0, item.title or ""), reverse=True)

    by_source = Counter(record.source for record in all_records)
    reason_counts: Counter[str] = Counter()
    for decision in filter_decisions:
        for reason in decision.reasons:
            reason_counts[reason] += 1
    flag_counts: Counter[str] = Counter()
    for record in kept:
        for flag in record.quality_flags:
            flag_counts[flag] += 1
    pair_rules = Counter(item.rule for item in dedup_result.pair_decisions)
    group_rules: Counter[str] = Counter()
    for group in dedup_result.groups:
        for rule in group.rules:
            group_rules[rule] += 1

    stats = {
        "input_records": len(all_records),
        "by_source": dict(sorted(by_source.items())),
        "kept_records": len(kept),
        "filtered_records": len(all_records) - len(kept),
        "filter_reasons": dict(sorted(reason_counts.items())),
        "quality_flags": dict(sorted(flag_counts.items())),
        "dedup": dedup_result.stats,
        "output_records": len(merged),
        "reduction_ratio": round(1 - len(merged) / len(kept), 4) if kept else 0.0,
        "pair_rules": dict(sorted(pair_rules.items())),
        "group_rules": dict(sorted(group_rules.items())),
    }

    return AnalysisResult(
        dataset=dataset,
        records=all_records,
        filter_decisions=filter_decisions,
        pair_decisions=dedup_result.pair_decisions,
        groups=dedup_result.groups,
        merged=merged,
        stats=stats,
        parameters=params.to_dict(),
    )
