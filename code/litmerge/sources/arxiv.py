"""arXiv Atom 响应适配器。"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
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

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"


def parse_arxiv_feed(
    text: str, *, origin: str, make_id: Callable[[str, str, int, object], str]
) -> list[Record]:
    root = ET.fromstring(text)
    records: list[Record] = []
    for index, entry in enumerate(root.findall(f"{ATOM}entry")):
        raw_id = basic_text(entry.findtext(f"{ATOM}id"))
        primary = entry.find(f"{ARXIV}primary_category")
        primary_term = basic_text(primary.get("term")) if primary is not None else None
        arxiv_id = normalize_arxiv_id(raw_id)
        title = re.sub(r"\s+", " ", basic_text(entry.findtext(f"{ATOM}title"))) or None
        authors = parse_authors(
            [basic_text(node.findtext(f"{ATOM}name")) for node in entry.findall(f"{ATOM}author")]
        )
        year = normalize_year(entry.findtext(f"{ATOM}published") or entry.findtext(f"{ATOM}updated"))
        doi = normalize_doi(entry.findtext(f"{ARXIV}doi"))
        venue = normalize_venue(entry.findtext(f"{ARXIV}journal_ref"))
        record_type = "preprint"
        url = raw_id or None
        records.append(
            Record(
                record_id=make_id("arxiv", origin, index, arxiv_id or title),
                source="arxiv",
                source_ref=arxiv_id or raw_id or None,
                raw={
                    "id": raw_id,
                    "title": title,
                    "published": basic_text(entry.findtext(f"{ATOM}published")),
                    "updated": basic_text(entry.findtext(f"{ATOM}updated")),
                    "doi": basic_text(entry.findtext(f"{ARXIV}doi")),
                    "journal_ref": basic_text(entry.findtext(f"{ARXIV}journal_ref")),
                    "primary_category": primary_term,
                },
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
                language=None,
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
