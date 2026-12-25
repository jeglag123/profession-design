"""OpenAlex ``works`` 响应适配器。"""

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


def _works(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    if isinstance(payload.get("results"), list):
        return [item for item in payload["results"] if isinstance(item, dict)]
    return [payload]


def _authors(work: dict[str, Any]) -> list[dict[str, Any]]:
    names: list[dict[str, Any]] = []
    for authorship in work.get("authorships") or []:
        if not isinstance(authorship, dict):
            continue
        author = authorship.get("author") or {}
        display = basic_text(author.get("display_name"))
        raw_name = basic_text(authorship.get("raw_author_name"))
        chosen = display or raw_name
        if chosen:
            names.append({"display": chosen, "name": chosen})
    return names


def parse_openalex_payload(
    payload: Any, *, origin: str, make_id: Callable[[str, str, int, object], str]
) -> list[Record]:
    records: list[Record] = []
    for index, work in enumerate(_works(payload)):
        title = basic_text(work.get("title") or work.get("display_name")) or None
        doi = normalize_doi(work.get("doi"))
        authors = parse_authors(_authors(work))
        year = normalize_year(work.get("publication_year") or work.get("publication_date"))
        venue = None
        location = work.get("primary_location") or {}
        if isinstance(location, dict):
            source = location.get("source") or {}
            if isinstance(source, dict):
                venue = normalize_venue(source.get("display_name"))
        record_type = basic_text(work.get("type")) or None
        citation_count = work.get("cited_by_count")
        if not isinstance(citation_count, int) or citation_count < 0:
            citation_count = None
        url = basic_text(location.get("landing_page_url") if isinstance(location, dict) else None) or None
        language = basic_text(work.get("language")) or None

        arxiv_id = None
        ids = work.get("ids") or {}
        if isinstance(ids, dict):
            arxiv_id = normalize_arxiv_id(ids.get("arxiv"))
        if arxiv_id is None:
            for candidate in work.get("locations") or []:
                if not isinstance(candidate, dict):
                    continue
                arxiv_id = normalize_arxiv_id(candidate.get("landing_page_url")) or normalize_arxiv_id(
                    candidate.get("pdf_url")
                )
                if arxiv_id:
                    break
        if arxiv_id is None and doi:
            arxiv_id = normalize_arxiv_id(doi)

        source_ref = basic_text(work.get("id")) or doi or title
        records.append(
            Record(
                record_id=make_id("openalex", origin, index, source_ref),
                source="openalex",
                source_ref=source_ref or None,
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
