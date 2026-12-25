"""质量门：过滤非研究记录，并给保留记录打质量标记。

规则分为两类：命中即过滤的强规则，以及只标记不删除的弱规则。每条判断都会
返回原因码与证据，便于在界面和报告里回溯。
"""

from __future__ import annotations

import re
from typing import Iterable

from .models import FilterDecision, Record
from .normalize import title_compact, title_tokens

VENUE_TITLE_OVERLAP = 0.7

# 命中即过滤：整题名匹配
STRONG_EXACT = {
    "封面",
    "封二",
    "封三",
    "封底",
    "cover",
    "front cover",
    "back cover",
    "目录",
    "总目录",
    "目次",
    "contents",
    "table of contents",
    "toc",
    "索引",
    "author index",
    "subject index",
    "keyword index",
    "编委会",
    "编辑委员会",
    "editorial board",
    "board of editors",
    "版权页",
    "copyright page",
    "审稿人名单",
    "致谢审稿",
    "acknowledgement of reviewers",
    "acknowledgements of reviewers",
    "reviewer acknowledgements",
    "front matter",
    "masthead",
    "title page",
    "half title",
    "广告",
    "advertisement",
    "征稿启事",
    "投稿启事",
    "call for papers",
    "call for submissions",
    "isbn",
    "issn",
    "勘误",
    "更正",
    "erratum",
    "corrigendum",
    "retraction notice",
    "撤稿声明",
}

# 命中即过滤：题名前缀
STRONG_PREFIX = (
    re.compile(r"^(erratum|corrigendum|correction to|retraction of)\b", re.IGNORECASE),
    re.compile(r"^(勘误|更正|撤稿|更正说明)"),
    re.compile(r"^(isbn|issn)\b", re.IGNORECASE),
)

# 命中即过滤：题名包含
STRONG_CONTAINS = (
    re.compile(r"(editorial board|编委会|审稿人名单)", re.IGNORECASE),
    re.compile(r"(acknowledg(e)?ment of reviewers|reviewer acknowledg)", re.IGNORECASE),
)

# 只标记：题名含可疑词但不足以判定为前置页
WEAK_CONTAINS = (
    "editorial",
    "announcement",
    "index",
    "contents",
    "cover",
    "目录",
    "索引",
    "公告",
    "通知",
    "启事",
    "版权",
)

PLACEHOLDER_EXACT = {
    "untitled",
    "no title",
    "n/a",
    "na",
    "none",
    "null",
    "tbd",
    "title",
    "标题",
    "无标题",
    "佚名",
    "待补充",
}

NON_RESEARCH_TYPES = {
    "journal-issue",
    "journal-volume",
    "journal",
    "proceedings",
    "book",
    "monograph",
    "component",
    "reference-entry",
    "peer-review",
    "grant",
    "paratext",
    "typesetting",
    "retraction",
}

MIN_COMPACT_TITLE = 8


def _normalize_title_text(record: Record) -> str:
    return (record.title or "").strip().lower()


def evaluate_record(record: Record) -> FilterDecision:
    """对单条记录做质量门判断。"""

    reasons: list[str] = []
    evidence: dict[str, object] = {}
    title = record.title
    title_text = _normalize_title_text(record)
    compact = title_compact(title)

    if not title or not compact:
        reasons.append("missing_title")
        evidence["missing_title"] = {"title": title}
    else:
        if title_text in PLACEHOLDER_EXACT:
            reasons.append("placeholder_title")
            evidence["placeholder_title"] = {"matched": title_text}
        elif len(compact) < MIN_COMPACT_TITLE and not record.doi and not record.arxiv_id and not record.authors:
            reasons.append("placeholder_title")
            evidence["placeholder_title"] = {
                "compact_length": len(compact),
                "threshold": MIN_COMPACT_TITLE,
                "note": "题名过短且缺少 DOI、arXiv ID 与作者证据",
            }
        elif record.venue and title_text == record.venue.strip().lower():
            reasons.append("placeholder_title")
            evidence["placeholder_title"] = {"note": "题名与来源名称相同"}

        if title_text in STRONG_EXACT:
            reasons.append("front_matter")
            evidence["front_matter"] = {"matched": "exact", "title": title}
        else:
            for pattern in STRONG_PREFIX:
                if pattern.search(title_text):
                    reasons.append("front_matter")
                    evidence["front_matter"] = {"matched": "prefix", "pattern": pattern.pattern}
                    break
            else:
                for pattern in STRONG_CONTAINS:
                    if pattern.search(title_text):
                        reasons.append("front_matter")
                        evidence["front_matter"] = {"matched": "contains", "pattern": pattern.pattern}
                        break

    record_type = (record.record_type or "").strip().lower()
    if record_type and record_type in NON_RESEARCH_TYPES:
        reasons.append("non_research_type")
        evidence["non_research_type"] = {"type": record.record_type}

    if not record.authors and title and record.venue:
        title_set = set(title_tokens(title))
        venue_set = set(title_tokens(record.venue))
        if title_set and venue_set:
            overlap = len(title_set & venue_set) / len(title_set | venue_set)
            if overlap >= VENUE_TITLE_OVERLAP:
                reasons.append("front_matter")
                evidence["front_matter"] = {
                    "matched": "venue_title_overlap",
                    "jaccard": round(overlap, 4),
                    "threshold": VENUE_TITLE_OVERLAP,
                    "note": "题名与来源名称高度重合且无作者，判定为会议或期刊的整卷记录",
                }

    if not record.authors and not record.doi and not record.arxiv_id:
        reasons.append("insufficient_identity")
        evidence["insufficient_identity"] = {"note": "缺少作者、DOI 与 arXiv ID，无法可靠去重"}

    flags: list[str] = []
    if title and len(compact) < MIN_COMPACT_TITLE:
        flags.append("short_title")
    if record.year is None:
        flags.append("missing_year")
    if not record.venue:
        flags.append("missing_venue")
    if not record.doi and not record.arxiv_id:
        flags.append("missing_identifier")
    if not record.authors:
        flags.append("no_authors")
    if title and any(word in title_text for word in WEAK_CONTAINS) and "front_matter" not in reasons:
        flags.append("suspicious_title")
    if record.completeness < 0.5:
        flags.append("low_completeness")
    record.quality_flags = flags

    return FilterDecision(
        record_id=record.record_id,
        kept=not reasons,
        reasons=reasons,
        evidence=evidence,
    )


def apply_quality_gate(records: Iterable[Record]) -> tuple[list[Record], list[FilterDecision]]:
    """对全部记录执行质量门，返回保留记录与全部判断。"""

    kept: list[Record] = []
    decisions: list[FilterDecision] = []
    for record in records:
        decision = evaluate_record(record)
        decisions.append(decision)
        if decision.kept:
            kept.append(record)
    return kept, decisions
