"""保守去重规则测试。"""

from __future__ import annotations

from conftest import make_record

from litmerge.dedup import DedupParameters, classify_pair, deduplicate, pair_features


def _decide(left, right, params=None):
    params = params or DedupParameters()
    return classify_pair(pair_features(left, right, params), params)


def test_doi_exact_merges():
    left = make_record("a", doi="10.1000/xyz")
    right = make_record("b", source="openalex", doi="10.1000/xyz")
    assert _decide(left, right) == ("merge", "doi_exact")


def test_arxiv_exact_merges():
    left = make_record("a", source="arxiv", arxiv_id="2312.06677")
    right = make_record("b", source="openalex", arxiv_id="2312.06677")
    assert _decide(left, right) == ("merge", "arxiv_exact")


def test_arxiv_doi_merges():
    left = make_record("a", source="openalex", arxiv_id="2312.06677")
    right = make_record("b", source="crossref", doi="10.48550/arXiv.2312.06677")
    assert _decide(left, right) == ("merge", "arxiv_doi")


def test_identifier_mismatch_is_suspected():
    left = make_record("a", doi="10.1000/xyz", title="Intelligent Agents for Education")
    right = make_record(
        "b",
        source="openalex",
        doi="10.1000/xyz",
        title="Quantum Error Correction in Superconducting Qubits",
        authors="Ada Lovelace",
    )
    assert _decide(left, right) == ("suspect", "identifier_title_mismatch")


def test_identifier_merge_kept_when_authors_overlap():
    left = make_record("a", doi="10.1000/xyz", title="Intelligent Virtual Assistants")
    right = make_record(
        "b", source="openalex", doi="10.1000/xyz", title="Intelligent Agents with LLM Automation"
    )
    assert _decide(left, right) == ("merge", "doi_exact")


def test_title_year_author_merges_with_author_evidence():
    left = make_record("a", source="arxiv", title="Intelligent Agents: A Survey", doi=None)
    right = make_record("b", source="crossref", title="Intelligent Agents - A Survey", doi="10.1000/xyz")
    assert _decide(left, right) == ("merge", "title_year_author")


def test_title_without_author_evidence_is_suspected():
    left = make_record("a", title="Intelligent Agents: A Survey", authors="Ada Lovelace")
    right = make_record("b", source="openalex", title="Intelligent Agents: A Survey", authors="Alan Turing")
    assert _decide(left, right) == ("suspect", "title_no_author_evidence")


def test_conflicting_doi_is_suspected():
    left = make_record("a", title="Intelligent Agents", doi="10.1000/aaa")
    right = make_record("b", source="openalex", title="Intelligent Agents", doi="10.1000/bbb")
    assert _decide(left, right) == ("suspect", "conflicting_doi")


def test_numeric_conflict_is_suspected():
    left = make_record("a", title="Intelligent Agents Part 1")
    right = make_record("b", source="openalex", title="Intelligent Agents Part 2")
    assert _decide(left, right) == ("suspect", "numeric_conflict")


def test_year_gap_is_suspected():
    left = make_record("a", source="arxiv", title="Intelligent Agents: A Survey", year=2019, doi=None)
    right = make_record("b", source="crossref", title="Intelligent Agents: A Survey", year=2024, doi="10.1000/xyz")
    assert _decide(left, right) == ("suspect", "year_gap")


def test_similar_title_is_suspected():
    left = make_record("a", title="Intelligent Agents for Medical Imaging Analysis")
    right = make_record("b", source="openalex", title="Intelligent Agents for Medical Image Analysis")
    decision, rule = _decide(left, right)
    assert decision == "suspect"
    assert rule == "title_similar"


def test_unrelated_records_do_not_match():
    left = make_record("a", title="Intelligent Agents in Education")
    right = make_record("b", source="openalex", title="Quantum Error Correction")
    assert _decide(left, right) == ("none", "no_match")


def test_group_level_doi_conflict_downgrades_to_suspected():
    records = [
        make_record("a", title="Intelligent Agents", doi="10.1000/aaa"),
        make_record("b", source="openalex", title="Intelligent Agents", doi="10.1000/aaa"),
        make_record("c", source="arxiv", title="Intelligent Agents", doi="10.1000/bbb"),
    ]
    result = deduplicate(records)
    kinds = {group.kind for group in result.groups}
    assert "suspected" in kinds
    assert result.stats["merged_groups"] == 1


def test_transitive_merge_forms_one_group():
    records = [
        make_record("a", source="arxiv", title="Intelligent Agents", arxiv_id="2312.06677", doi=None),
        make_record(
            "b",
            source="openalex",
            title="Intelligent Agents",
            arxiv_id="2312.06677",
            doi="10.1000/xyz",
        ),
        make_record("c", source="crossref", title="Intelligent Agents", doi="10.1000/xyz"),
    ]
    result = deduplicate(records)
    merged = [group for group in result.groups if group.kind == "merged"]
    assert len(merged) == 1
    assert sorted(merged[0].member_ids) == ["a", "b", "c"]


def test_suspect_pair_inside_merged_group_is_noted():
    records = [
        make_record("a", source="arxiv", title="Intelligent Agents", arxiv_id="2312.06677", year=2023, doi=None),
        make_record(
            "b",
            source="openalex",
            title="Intelligent Agents",
            arxiv_id="2312.06677",
            doi="10.1000/xyz",
            year=2026,
        ),
        make_record("c", source="crossref", title="Intelligent Agents", doi="10.1000/xyz", year=2026),
    ]
    result = deduplicate(records)
    merged = [group for group in result.groups if group.kind == "merged"][0]
    assert any("边界证据" in note for note in merged.notes)


def test_dedup_stats_are_consistent():
    records = [
        make_record("a", doi="10.1000/xyz"),
        make_record("b", source="openalex", doi="10.1000/xyz"),
        make_record("c", source="arxiv", title="Another Study on Agents", doi=None),
    ]
    result = deduplicate(records)
    stats = result.stats
    assert stats["input_records"] == 3
    assert stats["merged_groups"] == 1
    assert stats["records_in_merged_groups"] == 2
    assert stats["singletons"] == 1
