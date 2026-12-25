"""最小 BibTeX 适配器，覆盖常见条目字段。"""

from __future__ import annotations

import re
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

ENTRY_PATTERN = re.compile(r"@(\w+)\s*\{\s*([^,]*),(.*?)\n\}", re.DOTALL)
FIELD_PATTERN = re.compile(r"(\w+)\s*=\s*[{\"](.*?)[}\"]\s*,?\s*$", re.DOTALL | re.MULTILINE)


def _clean(value: str) -> str:
    text = value.replace("\\&", "&").replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", basic_text(text)).strip()


def parse_bibtex(text: str, *, origin: str, make_id: Callable[[str, str, int, object], str]) -> list[Record]:
    records: list[Record] = []
    for index, match in enumerate(ENTRY_PATTERN.finditer(text)):
        entry_type = match.group(1).lower()
        cite_key = match.group(2).strip()
        body = match.group(3)
        fields: dict[str, str] = {}
        for field_match in FIELD_PATTERN.finditer(body + "\n"):
            fields[field_match.group(1).lower()] = _clean(field_match.group(2))
        title = fields.get("title")
        if not title:
            continue
        authors = parse_authors(fields.get("author", ""))
        doi = normalize_doi(fields.get("doi"))
        arxiv_id = normalize_arxiv_id(fields.get("eprint")) or (normalize_arxiv_id(doi) if doi else None)
        venue = normalize_venue(fields.get("journal") or fields.get("booktitle") or fields.get("publisher"))
        year = normalize_year(fields.get("year") or fields.get("date"))
        url = fields.get("url") or fields.get("howpublished")
        records.append(
            Record(
                record_id=make_id("bibtex", origin, index, doi or cite_key or title),
                source="bibtex",
                source_ref=doi or cite_key or None,
                raw={"entry_type": entry_type, "cite_key": cite_key, **fields},
                title=title,
                title_norm=title_key(title),
                title_tokens=title_tokens(title),
                authors=authors,
                year=year,
                doi=doi,
                arxiv_id=arxiv_id,
                venue=venue,
                record_type=entry_type,
                citation_count=None,
                url=url,
                language=fields.get("language"),
                completeness=completeness_score(
                    title=title,
                    authors=authors,
                    year=year,
                    doi=doi,
                    arxiv_id=arxiv_id,
                    venue=venue,
                    record_type=entry_type,
                ),
            )
        )
    return records
