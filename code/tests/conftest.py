"""测试公共工具：构造记录与临时数据集。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from litmerge.models import Record  # noqa: E402
from litmerge.normalize import (  # noqa: E402
    completeness_score,
    normalize_arxiv_id,
    normalize_doi,
    parse_authors,
    title_key,
    title_tokens,
)


def make_record(
    record_id: str,
    *,
    source: str = "crossref",
    title: str | None = "A Study of Intelligent Agents in Practice",
    authors: object = "Xiaoli Tang; Han Yu",
    year: object = 2024,
    doi: str | None = None,
    arxiv_id: str | None = None,
    venue: str | None = "Journal of Testing",
    record_type: str | None = "journal-article",
    citation_count: int | None = None,
) -> Record:
    parsed_authors = parse_authors(authors)
    normalized_doi = normalize_doi(doi) if doi else None
    normalized_arxiv = normalize_arxiv_id(arxiv_id) if arxiv_id else None
    return Record(
        record_id=record_id,
        source=source,
        source_ref=normalized_doi or normalized_arxiv,
        raw={"id": record_id},
        title=title,
        title_norm=title_key(title),
        title_tokens=title_tokens(title),
        authors=parsed_authors,
        year=year if isinstance(year, int) else None,
        doi=normalized_doi,
        arxiv_id=normalized_arxiv,
        venue=venue,
        record_type=record_type,
        citation_count=citation_count,
        completeness=completeness_score(
            title=title,
            authors=parsed_authors,
            year=year if isinstance(year, int) else None,
            doi=normalized_doi,
            arxiv_id=normalized_arxiv,
            venue=venue,
            record_type=record_type,
        ),
    )


@pytest.fixture
def record_factory():
    return make_record
