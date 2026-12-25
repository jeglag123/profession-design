"""评估脚本的不变量测试：正例召回、零误合并与标注覆盖。"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

CODE_ROOT = Path(__file__).resolve().parents[1]


def _load_evaluate_module():
    spec = importlib.util.spec_from_file_location(
        "litmerge_evaluate", CODE_ROOT / "scripts" / "evaluate.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def evaluate():
    return _load_evaluate_module()


@pytest.fixture(scope="module")
def dataset(evaluate):
    from litmerge.dedup import DedupParameters
    from litmerge.pipeline import analyze
    from litmerge.sources import load_path

    records = load_path(evaluate.DATA_RAW)
    result = analyze(records, dataset="builtin-real-dataset", params=DedupParameters())
    labels = json.loads(evaluate.LABELS_PATH.read_text(encoding="utf-8"))
    positives = evaluate.build_positive_pairs(records)
    negatives = evaluate.expand_negative_pairs(labels, records)
    metrics = evaluate.evaluate_result(result, positives, negatives)
    return result, labels, metrics


def test_positive_pairs_are_all_merged(dataset):
    _result, _labels, metrics = dataset
    assert metrics["positive_pairs_total"] > 0
    assert metrics["positive_pairs_missed"] == []
    assert metrics["positive_recall_eligible"] == 1.0


def test_blocked_positive_pairs_are_quality_gate_records(dataset):
    _result, _labels, metrics = dataset
    for item in metrics["positive_pairs_blocked"]:
        assert item["kind"] in {"doi", "arxiv"}


def test_no_false_merges_on_known_negatives(dataset):
    _result, _labels, metrics = dataset
    assert metrics["negative_pairs_total"] == 4
    assert metrics["false_merges"] == []


def test_merged_groups_never_hold_two_publisher_dois(dataset):
    _result, _labels, metrics = dataset
    assert metrics["multi_publisher_doi_groups"] == []


def test_labels_cover_every_group(evaluate, dataset):
    result, labels, _metrics = dataset
    review = evaluate.manual_review(result, labels)
    assert review["merged_groups_unlabeled"] == []
    assert review["suspected_groups_unlabeled"] == []
    assert review["merged_groups_wrong"] == []


def test_ablation_shows_false_merges_without_doi_downgrade(evaluate, dataset):
    result, _labels, metrics = dataset
    assert metrics["false_merges"] == []
    labels = json.loads(evaluate.LABELS_PATH.read_text(encoding="utf-8"))
    from litmerge.sources import load_path

    records = load_path(evaluate.DATA_RAW)
    negatives = evaluate.expand_negative_pairs(labels, records)
    ablation = evaluate.ablation_without_doi_conflict_downgrade(result, negatives)
    assert len(ablation["false_merges"]) == 4


def test_boundary_demo_threshold_changes_decision(evaluate):
    rows = evaluate.boundary_demo()
    near_title = rows[1]
    assert near_title["features"]["title_equal"] is False
    assert near_title["outcomes"][0]["rule"] == "title_similar"
    assert near_title["outcomes"][1]["decision"] == "none"
    assert near_title["outcomes"][2]["decision"] == "none"


def test_boundary_demo_year_gap_changes_decision(evaluate):
    rows = evaluate.boundary_demo()
    same_title = rows[0]
    assert same_title["outcomes"][0]["rule"] == "year_gap"
    assert same_title["outcomes"][1]["rule"] == "title_year_author"
