"""统一记录模型与决策数据结构。

所有来源的记录在进入分析前都会被映射成 :class:`Record`；去重、质量门和合并的
每个判断都会落成可序列化的决策对象，便于在界面与报告中回溯。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AuthorName:
    """归一化后的作者名。"""

    display: str
    family: str
    given: str
    initials: str
    key: str
    is_cjk: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "display": self.display,
            "family": self.family,
            "given": self.given,
            "initials": self.initials,
            "key": self.key,
            "is_cjk": self.is_cjk,
        }


@dataclass
class Record:
    """统一文献记录。``raw`` 只用于内部追踪，不进入公开结果。"""

    record_id: str
    source: str
    source_ref: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    title: str | None = None
    title_norm: str | None = None
    title_tokens: list[str] = field(default_factory=list)
    authors: list[AuthorName] = field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    venue: str | None = None
    record_type: str | None = None
    citation_count: int | None = None
    url: str | None = None
    language: str | None = None
    quality_flags: list[str] = field(default_factory=list)
    completeness: float = 0.0

    def author_keys(self) -> set[str]:
        return {author.key for author in self.authors if author.key}

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "source": self.source,
            "source_ref": self.source_ref,
            "title": self.title,
            "title_norm": self.title_norm,
            "authors": [author.to_dict() for author in self.authors],
            "year": self.year,
            "doi": self.doi,
            "arxiv_id": self.arxiv_id,
            "venue": self.venue,
            "record_type": self.record_type,
            "citation_count": self.citation_count,
            "url": self.url,
            "language": self.language,
            "quality_flags": list(self.quality_flags),
            "completeness": round(self.completeness, 4),
        }


@dataclass
class FilterDecision:
    """质量门对单条记录的判断。"""

    record_id: str
    kept: bool
    reasons: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "kept": self.kept,
            "reasons": list(self.reasons),
            "evidence": self.evidence,
        }


@dataclass
class PairDecision:
    """两条记录之间的比较结论。"""

    left: str
    right: str
    decision: str  # merge / suspect / none
    rule: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "left": self.left,
            "right": self.right,
            "decision": self.decision,
            "rule": self.rule,
            "evidence": self.evidence,
        }


@dataclass
class Group:
    """合并组或疑似重复组。"""

    group_id: str
    kind: str  # merged / suspected
    member_ids: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "group_id": self.group_id,
            "kind": self.kind,
            "member_ids": list(self.member_ids),
            "rules": list(self.rules),
            "evidence": self.evidence,
            "notes": list(self.notes),
        }


@dataclass
class MergedRecord:
    """合并后的统一记录，保留字段来源与冲突值。"""

    record_id: str
    title: str | None
    authors: list[AuthorName] = field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    venue: str | None = None
    record_type: str | None = None
    citation_count: int | None = None
    url: str | None = None
    language: str | None = None
    merged_from: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    field_sources: dict[str, list[str]] = field(default_factory=dict)
    conflicts: dict[str, list[str]] = field(default_factory=dict)
    group_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "title": self.title,
            "authors": [author.to_dict() for author in self.authors],
            "year": self.year,
            "doi": self.doi,
            "arxiv_id": self.arxiv_id,
            "venue": self.venue,
            "record_type": self.record_type,
            "citation_count": self.citation_count,
            "url": self.url,
            "language": self.language,
            "merged_from": list(self.merged_from),
            "sources": list(self.sources),
            "field_sources": self.field_sources,
            "conflicts": self.conflicts,
            "group_id": self.group_id,
        }


@dataclass
class AnalysisResult:
    """一次分析的完整结果。"""

    dataset: str
    records: list[Record] = field(default_factory=list)
    filter_decisions: list[FilterDecision] = field(default_factory=list)
    pair_decisions: list[PairDecision] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)
    merged: list[MergedRecord] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
    parameters: dict[str, Any] = field(default_factory=dict)

    def to_dict(self, include_raw: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "dataset": self.dataset,
            "parameters": self.parameters,
            "stats": self.stats,
            "records": [
                record.to_public_dict() | ({"raw": record.raw} if include_raw else {})
                for record in self.records
            ],
            "filter_decisions": [item.to_dict() for item in self.filter_decisions],
            "pair_decisions": [item.to_dict() for item in self.pair_decisions],
            "groups": [item.to_dict() for item in self.groups],
            "merged": [item.to_dict() for item in self.merged],
        }
        return payload
