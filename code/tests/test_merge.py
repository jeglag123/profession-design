"""字段合并测试。"""

from __future__ import annotations

from conftest import make_record

from litmerge.merge import merge_group


def test_representative_prefers_more_complete_record():
    sparse = make_record("a", source="openalex", venue=None, citation_count=None)
    rich = make_record("b", source="crossref", venue="Journal of Testing", citation_count=12)
    merged = merge_group([sparse, rich], "G-1")
    assert merged.venue == "Journal of Testing"
    assert merged.citation_count == 12
    assert merged.merged_from[0] == "b"


def test_publisher_doi_is_preferred_over_arxiv_doi():
    arxiv = make_record("a", source="arxiv", doi="10.48550/arXiv.2312.06677", arxiv_id="2312.06677")
    published = make_record("b", source="crossref", doi="10.1000/xyz", arxiv_id="2312.06677")
    merged = merge_group([arxiv, published], "G-1")
    assert merged.doi == "10.1000/xyz"
    assert "doi" in merged.conflicts
    assert merged.arxiv_id == "2312.06677"


def test_authors_are_unioned_without_duplicates():
    left = make_record("a", authors="Xiaoli Tang; Han Yu")
    right = make_record("b", source="openalex", authors="Xiaoli Tang; Sarit Kraus")
    merged = merge_group([left, right], "G-1")
    keys = [author.key for author in merged.authors]
    assert keys == ["tang|X", "yu|H", "kraus|S"]


def test_field_sources_record_provenance():
    left = make_record("a", source="crossref", venue=None)
    right = make_record("b", source="openalex", venue="Journal of Testing")
    merged = merge_group([left, right], "G-1")
    assert merged.field_sources["venue"] == ["b"]
    assert "a" in merged.field_sources["title"]


def test_conflicts_are_recorded_for_year_and_venue():
    left = make_record("a", year=2023, venue="Journal A")
    right = make_record("b", source="openalex", year=2024, venue="Journal B")
    merged = merge_group([left, right], "G-1")
    assert merged.conflicts["year"] == ["2023", "2024"]
    assert merged.conflicts["venue"] == ["Journal A", "Journal B"]


def test_merged_id_is_deterministic():
    left = make_record("a")
    right = make_record("b", source="openalex")
    first = merge_group([left, right], "G-1").record_id
    second = merge_group([right, left], "G-1").record_id
    assert first == second
