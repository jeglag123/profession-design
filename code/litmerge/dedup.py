"""保守去重：先按标识符，再按题名与作者证据，冲突一律降级为疑似。

设计原则是"宁可留疑似，不做错合并"：只有证据充分时才自动合并，其余情况
进入疑似组并写明原因与缺失证据。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Iterable

from .models import Group, PairDecision, Record
from .normalize import numeric_signature, normalize_arxiv_id, title_compact


@dataclass
class DedupParameters:
    """去重参数，全部可解释、可复现。"""

    title_similarity_threshold: float = 0.85
    sequence_ratio_threshold: float = 0.92
    max_year_gap: int = 1
    short_title_tokens: int = 3
    short_title_chars: int = 20
    distinctive_tokens: int = 6
    distinctive_chars: int = 40
    identifier_title_floor: float = 0.3
    max_candidate_pairs: int = 200000

    def to_dict(self) -> dict[str, object]:
        return {
            "title_similarity_threshold": self.title_similarity_threshold,
            "sequence_ratio_threshold": self.sequence_ratio_threshold,
            "max_year_gap": self.max_year_gap,
            "short_title_tokens": self.short_title_tokens,
            "short_title_chars": self.short_title_chars,
            "distinctive_tokens": self.distinctive_tokens,
            "distinctive_chars": self.distinctive_chars,
            "identifier_title_floor": self.identifier_title_floor,
            "max_candidate_pairs": self.max_candidate_pairs,
        }


@dataclass
class DedupResult:
    groups: list[Group] = field(default_factory=list)
    pair_decisions: list[PairDecision] = field(default_factory=list)
    stats: dict[str, object] = field(default_factory=dict)


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def _is_short_title(record: Record, params: DedupParameters) -> bool:
    tokens = record.title_tokens
    compact = title_compact(record.title)
    return len(tokens) <= params.short_title_tokens or len(compact) <= params.short_title_chars


def _is_distinctive(record: Record, params: DedupParameters) -> bool:
    tokens = record.title_tokens
    compact = title_compact(record.title)
    return len(tokens) >= params.distinctive_tokens or len(compact) >= params.distinctive_chars


def _arxiv_from_doi(record: Record) -> str | None:
    if record.doi:
        return normalize_arxiv_id(record.doi)
    return None


def pair_features(left: Record, right: Record, params: DedupParameters) -> dict[str, object]:
    left_doi_arxiv = _arxiv_from_doi(left)
    right_doi_arxiv = _arxiv_from_doi(right)
    doi_equal = bool(left.doi and right.doi and left.doi == right.doi)
    doi_conflict = bool(left.doi and right.doi and left.doi != right.doi)
    arxiv_equal = bool(left.arxiv_id and right.arxiv_id and left.arxiv_id == right.arxiv_id)
    arxiv_doi_match = bool(
        (left.arxiv_id and right_doi_arxiv and left.arxiv_id == right_doi_arxiv)
        or (right.arxiv_id and left_doi_arxiv and right.arxiv_id == left_doi_arxiv)
    )
    title_equal = bool(left.title_norm and right.title_norm and left.title_norm == right.title_norm)
    left_tokens = set(left.title_tokens)
    right_tokens = set(right.title_tokens)
    jaccard = round(_jaccard(left_tokens, right_tokens), 4)
    sequence = 0.0
    if left.title and right.title:
        sequence = round(
            SequenceMatcher(None, title_compact(left.title), title_compact(right.title)).ratio(), 4
        )
    year_gap = None
    if left.year and right.year:
        year_gap = abs(left.year - right.year)
    author_overlap = sorted(left.author_keys() & right.author_keys())
    left_numbers = numeric_signature(left.title_tokens)
    right_numbers = numeric_signature(right.title_tokens)
    numeric_conflict = bool(left_numbers and right_numbers and left_numbers != right_numbers)
    return {
        "doi_equal": doi_equal,
        "doi_conflict": doi_conflict,
        "arxiv_equal": arxiv_equal,
        "arxiv_doi_match": arxiv_doi_match,
        "title_equal": title_equal,
        "title_jaccard": jaccard,
        "title_sequence_ratio": sequence,
        "year_gap": year_gap,
        "author_overlap": author_overlap,
        "numeric_conflict": numeric_conflict,
        "left_short_title": _is_short_title(left, params),
        "right_short_title": _is_short_title(right, params),
        "left_distinctive": _is_distinctive(left, params),
        "right_distinctive": _is_distinctive(right, params),
        "left_title_present": bool(left.title),
        "right_title_present": bool(right.title),
    }


def classify_pair(features: dict[str, object], params: DedupParameters) -> tuple[str, str]:
    """根据特征给出 ``(decision, rule)``。

    自动合并只发生在两类情况：标识符一致且题名与作者没有明显矛盾；或题名一致
    且存在作者证据。其余情况降级为疑似重复，交由人工确认。
    """

    author_overlap = bool(features["author_overlap"])
    year_gap = features["year_gap"]
    year_ok = year_gap is None or year_gap <= params.max_year_gap

    if features["doi_equal"] or features["arxiv_equal"] or features["arxiv_doi_match"]:
        rule = (
            "doi_exact"
            if features["doi_equal"]
            else "arxiv_exact"
            if features["arxiv_equal"]
            else "arxiv_doi"
        )
        if features["numeric_conflict"]:
            return "suspect", "numeric_conflict"
        # 上游标识符可能出错：题名几乎不同且没有共同作者时不自动合并
        if (
            features["left_title_present"]
            and features["right_title_present"]
            and features["title_jaccard"] < params.identifier_title_floor
            and not author_overlap
        ):
            return "suspect", "identifier_title_mismatch"
        return "merge", rule

    if features["title_equal"]:
        if features["numeric_conflict"]:
            return "suspect", "numeric_conflict"
        if features["doi_conflict"]:
            return "suspect", "conflicting_doi"
        if not year_ok:
            return "suspect", "year_gap"
        if author_overlap:
            return "merge", "title_year_author"
        return "suspect", "title_no_author_evidence"

    near = (
        features["title_jaccard"] >= params.title_similarity_threshold
        or features["title_sequence_ratio"] >= params.sequence_ratio_threshold
    )
    if near:
        if features["numeric_conflict"]:
            return "suspect", "numeric_conflict"
        if features["doi_conflict"]:
            return "suspect", "conflicting_doi"
        if not year_ok:
            return "suspect", "year_gap"
        return "suspect", "title_similar"
    return "none", "no_match"


class _UnionFind:
    def __init__(self, items: Iterable[str]) -> None:
        self.parent = {item: item for item in items}

    def find(self, item: str) -> str:
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, left: str, right: str) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root != right_root:
            self.parent[right_root] = left_root


def _candidate_pairs(records: list[Record], params: DedupParameters) -> tuple[set[tuple[str, str]], dict[str, int]]:
    """用标识符与题名词项倒排索引生成候选对，避免全量两两比较。"""

    by_id: dict[str, list[str]] = {}
    for record in records:
        keys = set()
        if record.doi:
            keys.add(f"doi:{record.doi}")
        if record.arxiv_id:
            keys.add(f"arxiv:{record.arxiv_id}")
        doi_arxiv = _arxiv_from_doi(record)
        if doi_arxiv:
            keys.add(f"arxiv:{doi_arxiv}")
        if record.title_norm:
            keys.add(f"title:{record.title_norm}")
        for key in keys:
            by_id.setdefault(key, []).append(record.record_id)

    pairs: set[tuple[str, str]] = set()
    for ids in by_id.values():
        if len(ids) < 2:
            continue
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                left, right = sorted((ids[i], ids[j]))
                pairs.add((left, right))

    token_index: dict[str, list[str]] = {}
    for record in records:
        for token in set(record.title_tokens):
            token_index.setdefault(token, []).append(record.record_id)

    shared: dict[tuple[str, str], int] = {}
    for token, ids in token_index.items():
        if len(ids) < 2 or len(ids) > 200:
            continue
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                key = tuple(sorted((ids[i], ids[j])))
                shared[key] = shared.get(key, 0) + 1

    for key, count in shared.items():
        if count >= 2:
            pairs.add(key)

    stats = {
        "identifier_blocks": len(by_id),
        "token_blocks": len(token_index),
        "shared_token_pairs": len(shared),
    }
    if len(pairs) > params.max_candidate_pairs:
        pairs = set(sorted(pairs)[: params.max_candidate_pairs])
        stats["candidate_pairs_truncated"] = True
    stats["candidate_pairs"] = len(pairs)
    return pairs, stats


def deduplicate(records: list[Record], params: DedupParameters | None = None) -> DedupResult:
    """对已通过质量门的记录做保守去重。"""

    params = params or DedupParameters()
    index = {record.record_id: record for record in records}
    candidate_pairs, block_stats = _candidate_pairs(records, params)

    pair_decisions: list[PairDecision] = []
    merge_edges: list[PairDecision] = []
    suspect_edges: list[PairDecision] = []
    for left_id, right_id in sorted(candidate_pairs):
        left, right = index[left_id], index[right_id]
        features = pair_features(left, right, params)
        decision, rule = classify_pair(features, params)
        if decision == "none":
            continue
        item = PairDecision(
            left=left_id,
            right=right_id,
            decision=decision,
            rule=rule,
            evidence=features,
        )
        pair_decisions.append(item)
        if decision == "merge":
            merge_edges.append(item)
        else:
            suspect_edges.append(item)

    union = _UnionFind(index.keys())
    for edge in merge_edges:
        union.union(edge.left, edge.right)

    components: dict[str, list[str]] = {}
    for record_id in index:
        components.setdefault(union.find(record_id), []).append(record_id)

    groups: list[Group] = []
    merged_roots: set[str] = set()
    suspect_pairs_by_root: dict[str, list[PairDecision]] = {}
    for edge in suspect_edges:
        root = union.find(edge.left)
        if root == union.find(edge.right):
            suspect_pairs_by_root.setdefault(root, []).append(edge)

    for root, member_ids in components.items():
        if len(member_ids) < 2:
            continue
        members = [index[item] for item in sorted(member_ids)]
        dois = sorted({item.doi for item in members if item.doi})
        publisher_dois = [item for item in dois if not item.startswith("10.48550/")]
        rules = sorted(
            {
                edge.rule
                for edge in merge_edges
                if union.find(edge.left) == root and union.find(edge.right) == root
            }
        )
        evidence = {
            "dois": dois,
            "arxiv_ids": sorted({item.arxiv_id for item in members if item.arxiv_id}),
            "sources": sorted({item.source for item in members}),
            "years": sorted({item.year for item in members if item.year}),
        }
        if len(publisher_dois) > 1:
            groups.append(
                Group(
                    group_id=f"G-{root[-10:]}",
                    kind="suspected",
                    member_ids=sorted(member_ids),
                    rules=["group_doi_conflict"],
                    evidence=evidence,
                    notes=["组内出现多个不同的出版方 DOI，按保守策略降级为疑似重复"],
                )
            )
            continue
        merged_roots.add(root)
        notes: list[str] = []
        inner_suspects = suspect_pairs_by_root.get(root, [])
        if inner_suspects:
            rules_inner = sorted({edge.rule for edge in inner_suspects})
            notes.append(
                "组内存在边界证据（" + "、".join(rules_inner) + "），已由标识符或题名作者证据合并"
            )
        groups.append(
            Group(
                group_id=f"G-{root[-10:]}",
                kind="merged",
                member_ids=sorted(member_ids),
                rules=rules,
                evidence=evidence,
                notes=notes,
            )
        )

    suspect_union = _UnionFind(index.keys())
    for edge in suspect_edges:
        if union.find(edge.left) == union.find(edge.right):
            continue
        suspect_union.union(edge.left, edge.right)

    suspect_components: dict[str, list[str]] = {}
    for record_id in index:
        root = suspect_union.find(record_id)
        suspect_components.setdefault(root, []).append(record_id)

    for root, member_ids in suspect_components.items():
        if len(member_ids) < 2:
            continue
        members = [index[item] for item in sorted(member_ids)]
        rules = sorted(
            {
                edge.rule
                for edge in suspect_edges
                if suspect_union.find(edge.left) == root and suspect_union.find(edge.right) == root
            }
        )
        notes: list[str] = []
        if "conflicting_doi" in rules:
            notes.append("存在不同 DOI，需要人工确认是否为同一文献的不同版本")
        if "identifier_title_mismatch" in rules:
            notes.append("标识符一致但题名差异过大且无共同作者，疑似上游标识符错误")
        if "title_similar" in rules:
            notes.append("题名高度相似但不完全一致，需要人工确认")
        if "numeric_conflict" in rules:
            notes.append("题名中的数字标记不一致，可能属于不同分卷或分部")
        if "year_gap" in rules:
            notes.append("年份差距超过阈值，可能是不同版本或不同会议")
        if "title_no_author_evidence" in rules:
            notes.append("题名一致但缺少作者证据，无法自动确认")
        groups.append(
            Group(
                group_id=f"S-{root[-10:]}",
                kind="suspected",
                member_ids=sorted(member_ids),
                rules=rules,
                evidence={
                    "dois": sorted({item.doi for item in members if item.doi}),
                    "sources": sorted({item.source for item in members}),
                    "years": sorted({item.year for item in members if item.year}),
                    "titles": sorted({item.title for item in members if item.title})[:6],
                },
                notes=notes,
            )
        )

    merged_member_ids = {
        member for group in groups if group.kind == "merged" for member in group.member_ids
    }
    suspected_member_ids = {
        member for group in groups if group.kind == "suspected" for member in group.member_ids
    }
    stats = {
        **block_stats,
        "input_records": len(records),
        "compared_pairs": len(candidate_pairs),
        "merge_pairs": len(merge_edges),
        "suspect_pairs": len(suspect_edges),
        "merged_groups": sum(1 for group in groups if group.kind == "merged"),
        "suspected_groups": sum(1 for group in groups if group.kind == "suspected"),
        "records_in_merged_groups": len(merged_member_ids),
        "records_in_suspected_groups": len(suspected_member_ids),
        "singletons": len(records) - len(merged_member_ids | suspected_member_ids),
    }
    return DedupResult(groups=groups, pair_decisions=pair_decisions, stats=stats)
