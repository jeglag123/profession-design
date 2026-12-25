"""通用 CSV 适配器，支持中英文列名别名。"""

from __future__ import annotations

import csv
import io
from typing import Callable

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

ALIASES = {
    "title": {"title", "题名", "标题", "article_title", "name"},
    "authors": {"authors", "author", "作者", "author_names"},
    "year": {"year", "年份", "publication_year", "date", "published"},
    "doi": {"doi", "DOI"},
    "arxiv_id": {"arxiv", "arxiv_id", "eprint"},
    "venue": {"venue", "journal", "会议", "期刊", "container-title", "booktitle"},
    "record_type": {"type", "类型", "record_type"},
    "url": {"url", "link", "链接"},
    "language": {"language", "语言"},
}


def _pick(row: dict[str, str], field: str) -> str | None:
    names = ALIASES[field]
    for key, value in row.items():
        if key is None:
            continue
        if key.strip().lower() in names or key.strip() in names:
            text = basic_text(value)
            if text:
                return text
    return None


def parse_csv(text: str, *, origin: str, make_id: Callable[[str, str, int, object], str]) -> list[Record]:
    reader = csv.DictReader(io.StringIO(text))
    records: list[Record] = []
    for index, row in enumerate(reader):
        title = _pick(row, "title")
        if not title:
            continue
        authors = parse_authors(_pick(row, "authors"))
        doi = normalize_doi(_pick(row, "doi"))
        arxiv_id = normalize_arxiv_id(_pick(row, "arxiv_id")) or (normalize_arxiv_id(doi) if doi else None)
        year = normalize_year(_pick(row, "year"))
        venue = normalize_venue(_pick(row, "venue"))
        record_type = _pick(row, "record_type")
        url = _pick(row, "url")
        language = _pick(row, "language")
        records.append(
            Record(
                record_id=make_id("csv", origin, index, doi or title),
                source="csv",
                source_ref=doi or url,
                raw={key: value for key, value in row.items() if key},
                title=title,
                title_norm=title_key(title),
                title_tokens=title_tokens(title),
                authors=authors,
                year=year,
                doi=doi,
                arxiv_id=arxiv_id,
                venue=venue,
                record_type=record_type,
                citation_count=None,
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
