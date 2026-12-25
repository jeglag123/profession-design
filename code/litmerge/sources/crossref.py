"""Crossref ``works`` 响应适配器。"""

from __future__ import annotations

from typing import Any, Callable

from ..models import Record
from ..normalize import (
    basic_text,
    completeness_score,
    normalize_arxiv_id,
    normalize_doi,
    normalize_venue,
    normalize_year,
    parse_authors,
    title_key,
    title_tokens,
)


def _first(value: Any) -> Any:
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _works(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    message = payload.get("message")
    if isinstance(message, dict):
        if isinstance(message.get("items"), list):
            return [item for item in message["items"] if isinstance(item, dict)]
        return [message]
    if isinstance(payload.get("items"), list):
        return [item for item in payload["items"] if isinstance(item, dict)]
    return [payload]


def parse_crossref_payload(
    payload: Any, *, origin: str, make_id: Callable[[str, str, int, object], str]
) -> list[Record]:
    records: list[Record] = []
    for index, work in enumerate(_works(payload)):
        title = basic_text(_first(work.get("title"))) or None
        subtitle = basic_text(_first(work.get("subtitle")))
        if title and subtitle and subtitle.lower() not in title.lower():
            title = f"{title}: {subtitle}"
        doi = normalize_doi(work.get("DOI"))
        authors = parse_authors(work.get("author"))
        year = None
        for key in ("issued", "published-print", "published-online", "created", "deposited"):
            year = normalize_year(work.get(key))
            if year:
                break
        venue = normalize_venue(_first(work.get("container-title")) or work.get("publisher"))
        record_type = basic_text(work.get("type")) or None
        citation_count = work.get("is-referenced-by-count")
        if not isinstance(citation_count, int) or citation_count < 0:
            citation_count = None
        url = basic_text(work.get("URL")) or None
        language = basic_text(work.get("language")) or None
        arxiv_id = normalize_arxiv_id(doi) if doi else None
        if arxiv_id is None:
            arxiv_id = normalize_arxiv_id(work.get("alternative-id"))
        source_ref = doi or url or title
        records.append(
            Record(
                record_id=make_id("crossref", origin, index, source_ref),
                source="crossref",
                source_ref=doi or url,
                raw=work,
                title=title,
                title_norm=title_key(title),
                title_tokens=title_tokens(title),
                authors=authors,
                year=year,
                doi=doi,
                arxiv_id=arxiv_id,
                venue=venue,
                record_type=record_type,
                citation_count=citation_count,
                url=url,
                language=language,
                completeness=completeness_score(
                    title=title,
                    authors=authors,
                    year=year,
                    doi=doi,
                    arxiv_id=arxiv_id,
                    venue=venue,
                    record_type=record_type,
                ),
            )
        )
    return records
