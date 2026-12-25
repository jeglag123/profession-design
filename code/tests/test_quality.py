"""质量门规则测试。"""

from __future__ import annotations

from conftest import make_record

from litmerge.quality import apply_quality_gate, evaluate_record


def test_keeps_regular_article():
    decision = evaluate_record(make_record("r1"))
    assert decision.kept is True
    assert decision.reasons == []


def test_filters_missing_title():
    decision = evaluate_record(make_record("r1", title=None))
    assert "missing_title" in decision.reasons


def test_filters_placeholder_title():
    decision = evaluate_record(make_record("r1", title="Untitled", authors=[], doi=None))
    assert "placeholder_title" in decision.reasons


def test_filters_short_title_without_evidence():
    decision = evaluate_record(make_record("r1", title="AI", authors=[], doi=None, venue=None))
    assert "placeholder_title" in decision.reasons


def test_filters_front_matter_exact_and_prefix():
    assert "front_matter" in evaluate_record(make_record("r1", title="目录")).reasons
    assert "front_matter" in evaluate_record(make_record("r2", title="Editorial Board")).reasons
    assert "front_matter" in evaluate_record(make_record("r3", title="Erratum: A Study")).reasons


def test_filters_non_research_type():
    decision = evaluate_record(make_record("r1", record_type="proceedings"))
    assert "non_research_type" in decision.reasons


def test_filters_container_record_without_authors():
    record = make_record(
        "r1",
        title="2023 22nd IEEE/WIC International Conference on Web Intelligence and Intelligent Agent Technology WI-IAT 2023",
        authors=[],
        venue="2023 IEEE International Conference on Web Intelligence and Intelligent Agent Technology (WI-IAT)",
        doi="10.1109/wi-iat59888.2023.00001",
        record_type="proceedings-article",
    )
    decision = evaluate_record(record)
    assert "front_matter" in decision.reasons
    assert decision.evidence["front_matter"]["matched"] == "venue_title_overlap"


def test_container_rule_requires_high_overlap():
    record = make_record(
        "r1",
        title="A Survey of Intelligent Agent Applications in Web Intelligence",
        authors=[],
        venue="2023 IEEE International Conference on Web Intelligence and Intelligent Agent Technology (WI-IAT)",
        doi="10.1109/wi-iat59888.2023.00099",
        record_type="proceedings-article",
    )
    decision = evaluate_record(record)
    assert "front_matter" not in decision.reasons


def test_filters_insufficient_identity():
    decision = evaluate_record(make_record("r1", authors=[], doi=None, arxiv_id=None))
    assert "insufficient_identity" in decision.reasons


def test_flags_are_recorded_for_kept_records():
    record = make_record("r1", venue=None, year=None, doi=None)
    decision = evaluate_record(record)
    assert decision.kept is True
    assert "missing_venue" in record.quality_flags
    assert "missing_year" in record.quality_flags
    assert "missing_identifier" in record.quality_flags


def test_apply_quality_gate_returns_kept_and_all_decisions():
    records = [make_record("r1"), make_record("r2", title="目录")]
    kept, decisions = apply_quality_gate(records)
    assert len(kept) == 1
    assert len(decisions) == 2
