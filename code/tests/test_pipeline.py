"""流水线与报告测试。"""

from __future__ import annotations

import json

from conftest import make_record

from litmerge.pipeline import analyze
from litmerge.report import (
    filtered_to_csv,
    groups_to_csv,
    merged_to_csv,
    result_to_json,
    result_to_markdown,
)


def _sample_records():
    return [
        make_record("a", source="crossref", doi="10.1000/xyz", citation_count=5),
        make_record("b", source="openalex", doi="10.1000/xyz", venue=None),
        make_record("c", source="arxiv", title="Intelligent Agents: A Survey", doi=None, venue=None),
        make_record("d", source="crossref", title="目录", doi="10.1000/toc"),
        make_record("e", source="crossref", title="Quantum Error Correction", doi="10.1000/qec"),
    ]


def test_analyze_produces_expected_structure():
    result = analyze(_sample_records(), dataset="unit")
    assert result.stats["input_records"] == 5
    assert result.stats["filtered_records"] == 1
    assert result.stats["dedup"]["merged_groups"] == 1
    assert result.stats["output_records"] == 3
    assert len(result.merged) == 3
    assert len(result.filter_decisions) == 5


def test_analyze_is_deterministic():
    first = analyze(_sample_records(), dataset="unit")
    second = analyze(_sample_records(), dataset="unit")
    assert [item.record_id for item in first.merged] == [item.record_id for item in second.merged]
    assert first.stats == second.stats


def test_reports_are_generated():
    result = analyze(_sample_records(), dataset="unit")
    payload = json.loads(result_to_json(result))
    assert payload["dataset"] == "unit"
    assert "records" in payload and "groups" in payload
    assert "raw" not in payload["records"][0]

    groups_csv = groups_to_csv(result)
    assert groups_csv.splitlines()[0].startswith("group_id,")
    filtered_csv = filtered_to_csv(result)
    assert "filtered" in filtered_csv
    merged_csv = merged_to_csv(result)
    assert "record_id,title,authors" in merged_csv
    markdown = result_to_markdown(result)
    assert "## 1. 概览" in markdown


def test_csv_escapes_formula_like_cells():
    result = analyze(
        [make_record("a", title="=SUM(1,2) Intelligent Agents")], dataset="unit"
    )
    csv_text = merged_to_csv(result)
    assert "'=SUM(1,2) Intelligent Agents" in csv_text


def test_parameters_are_reported():
    result = analyze(_sample_records(), dataset="unit")
    assert result.parameters["title_similarity_threshold"] == 0.85
    assert "identifier_title_floor" in result.parameters
