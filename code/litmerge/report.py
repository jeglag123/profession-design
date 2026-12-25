"""结果导出：JSON、CSV 与 Markdown 报告。"""

from __future__ import annotations

import csv
import io
import json

from .models import AnalysisResult


def _csv(rows: list[list[object]], header: list[str]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    return buffer.getvalue()


def _safe_cell(value: object) -> object:
    """避免电子表格把以公式字符开头的单元格当公式执行。"""

    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def result_to_json(result: AnalysisResult, include_raw: bool = False) -> str:
    return json.dumps(result.to_dict(include_raw=include_raw), ensure_ascii=False, indent=2)


def groups_to_csv(result: AnalysisResult) -> str:
    index = {record.record_id: record for record in result.records}
    rows: list[list[object]] = []
    for group in result.groups:
        titles = [index[member].title for member in group.member_ids if member in index]
        rows.append(
            [
                group.group_id,
                group.kind,
                ";".join(group.rules),
                len(group.member_ids),
                ";".join(group.member_ids),
                ";".join(group.evidence.get("dois", [])),
                ";".join(group.evidence.get("sources", [])),
                _safe_cell(" | ".join(title for title in titles if title)),
                "；".join(group.notes),
            ]
        )
    return _csv(
        rows,
        ["group_id", "kind", "rules", "member_count", "member_ids", "dois", "sources", "titles", "notes"],
    )


def filtered_to_csv(result: AnalysisResult) -> str:
    index = {record.record_id: record for record in result.records}
    rows: list[list[object]] = []
    for decision in result.filter_decisions:
        record = index.get(decision.record_id)
        rows.append(
            [
                decision.record_id,
                record.source if record else "",
                _safe_cell(record.title if record else ""),
                record.year if record else "",
                record.doi if record else "",
                "kept" if decision.kept else "filtered",
                ";".join(decision.reasons),
                json.dumps(decision.evidence, ensure_ascii=False),
            ]
        )
    return _csv(
        rows,
        ["record_id", "source", "title", "year", "doi", "decision", "reasons", "evidence"],
    )


def merged_to_csv(result: AnalysisResult) -> str:
    rows: list[list[object]] = []
    for item in result.merged:
        rows.append(
            [
                item.record_id,
                _safe_cell(item.title or ""),
                "; ".join(author.display for author in item.authors),
                item.year or "",
                item.doi or "",
                item.arxiv_id or "",
                _safe_cell(item.venue or ""),
                item.record_type or "",
                item.citation_count if item.citation_count is not None else "",
                ";".join(item.sources),
                ";".join(item.merged_from),
                item.group_id or "",
                json.dumps(item.conflicts, ensure_ascii=False) if item.conflicts else "",
            ]
        )
    return _csv(
        rows,
        [
            "record_id",
            "title",
            "authors",
            "year",
            "doi",
            "arxiv_id",
            "venue",
            "record_type",
            "citation_count",
            "sources",
            "merged_from",
            "group_id",
            "conflicts",
        ],
    )


def result_to_markdown(result: AnalysisResult) -> str:
    stats = result.stats
    dedup = stats.get("dedup", {})
    lines: list[str] = [
        f"# 去重分析报告：{result.dataset}",
        "",
        "## 1. 概览",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 输入记录 | {stats.get('input_records', 0)} |",
        f"| 质量门保留 | {stats.get('kept_records', 0)} |",
        f"| 质量门过滤 | {stats.get('filtered_records', 0)} |",
        f"| 合并组 | {dedup.get('merged_groups', 0)} |",
        f"| 疑似重复组 | {dedup.get('suspected_groups', 0)} |",
        f"| 输出记录 | {stats.get('output_records', 0)} |",
        f"| 记录压缩比 | {stats.get('reduction_ratio', 0)} |",
        "",
        "## 2. 来源分布",
        "",
        "| 来源 | 记录数 |",
        "|---|---:|",
    ]
    for source, count in (stats.get("by_source") or {}).items():
        lines.append(f"| {source} | {count} |")

    lines.extend(["", "## 3. 质量门过滤原因", "", "| 原因 | 次数 |", "|---|---:|"])
    for reason, count in (stats.get("filter_reasons") or {}).items():
        lines.append(f"| {reason} | {count} |")

    lines.extend(["", "## 4. 去重规则命中", "", "| 规则 | 次数 |", "|---|---:|"])
    for rule, count in (stats.get("pair_rules") or {}).items():
        lines.append(f"| {rule} | {count} |")

    index = {record.record_id: record for record in result.records}
    lines.extend(["", "## 5. 合并组明细", "", "| 组号 | 规则 | 成员数 | 题名 |", "|---|---|---:|---|"])
    for group in result.groups:
        if group.kind != "merged":
            continue
        titles = [index[member].title for member in group.member_ids if member in index]
        title = (titles[0] or "") if titles else ""
        lines.append(
            f"| {group.group_id} | {';'.join(group.rules)} | {len(group.member_ids)} | {title.replace('|', '/')} |"
        )

    lines.extend(["", "## 6. 疑似重复组", "", "| 组号 | 规则 | 成员数 | 说明 |", "|---|---|---:|---|"])
    for group in result.groups:
        if group.kind != "suspected":
            continue
        lines.append(
            f"| {group.group_id} | {';'.join(group.rules)} | {len(group.member_ids)} | {'；'.join(group.notes)} |"
        )

    lines.extend(["", "## 7. 参数", "", "```json", json.dumps(result.parameters, ensure_ascii=False, indent=2), "```", ""])
    return "\n".join(lines)
