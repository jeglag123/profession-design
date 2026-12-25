"""字段级合并：挑选代表记录、补全缺失字段并记录冲突。"""

from __future__ import annotations

import hashlib

from .models import MergedRecord, Record

SOURCE_PRIORITY = {"crossref": 3, "openalex": 2, "arxiv": 1, "csv": 1, "bibtex": 1}


def _priority(record: Record) -> tuple[float, int, str]:
    return (record.completeness, SOURCE_PRIORITY.get(record.source, 0), record.record_id)


def _distinct(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


def merge_group(members: list[Record], group_id: str | None) -> MergedRecord:
    """把一组记录合并成一条统一记录。"""

    ordered = sorted(members, key=_priority, reverse=True)
    representative = ordered[0]
    member_ids = [record.record_id for record in ordered]
    digest = hashlib.sha1("|".join(sorted(member_ids)).encode("utf-8")).hexdigest()[:10]
    merged_id = f"M-{digest}"

    field_sources: dict[str, list[str]] = {}
    conflicts: dict[str, list[str]] = {}

    def pick(field: str, getter) -> object:
        values = [(record.record_id, getter(record)) for record in ordered]
        present = [(record_id, value) for record_id, value in values if value not in (None, "", [])]
        if not present:
            return None
        chosen_id, chosen_value = present[0]
        field_sources[field] = [record_id for record_id, _ in present]
        distinct = _distinct([str(value) for _, value in present])
        if len(distinct) > 1:
            conflicts[field] = distinct
        return chosen_value

    title = pick("title", lambda record: record.title)
    year = pick("year", lambda record: record.year)
    venue = pick("venue", lambda record: record.venue)
    record_type = pick("record_type", lambda record: record.record_type)
    url = pick("url", lambda record: record.url)
    language = pick("language", lambda record: record.language)
    arxiv_id = pick("arxiv_id", lambda record: record.arxiv_id)

    doi_candidates = [(record.record_id, record.doi) for record in ordered if record.doi]
    doi = None
    if doi_candidates:
        publisher = [item for item in doi_candidates if not item[1].startswith("10.48550/")]
        chosen = publisher[0] if publisher else doi_candidates[0]
        doi = chosen[1]
        field_sources["doi"] = [record_id for record_id, _ in doi_candidates]
        distinct_dois = _distinct([value for _, value in doi_candidates])
        if len(distinct_dois) > 1:
            conflicts["doi"] = distinct_dois

    authors: list = []
    seen_keys: set[str] = set()
    author_sources: list[str] = []
    for record in ordered:
        if record.authors:
            author_sources.append(record.record_id)
        for author in record.authors:
            if author.key in seen_keys:
                continue
            seen_keys.add(author.key)
            authors.append(author)
    if author_sources:
        field_sources["authors"] = author_sources

    citation_counts = [record.citation_count for record in ordered if record.citation_count is not None]
    citation_count = max(citation_counts) if citation_counts else None
    if citation_counts:
        field_sources["citation_count"] = [
            record.record_id for record in ordered if record.citation_count is not None
        ]

    sources = _distinct([record.source for record in ordered])
    return MergedRecord(
        record_id=merged_id,
        title=title,
        authors=authors,
        year=year,
        doi=doi,
        arxiv_id=arxiv_id,
        venue=venue,
        record_type=record_type,
        citation_count=citation_count,
        url=url,
        language=language,
        merged_from=member_ids,
        sources=sources,
        field_sources=field_sources,
        conflicts=conflicts,
        group_id=group_id,
    )
