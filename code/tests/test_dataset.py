"""内置真实数据集的回归测试：保证离线可复现。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from litmerge.pipeline import analyze
from litmerge.sources import load_path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


@pytest.mark.skipif(not RAW.exists(), reason="内置数据集不存在")
def test_provenance_matches_files():
    provenance = json.loads((RAW / "provenance.json").read_text(encoding="utf-8"))
    assert provenance["topic"] == "intelligent agent"
    for item in provenance["files"]:
        path = ROOT / item["file"]
        assert path.is_file(), item["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]


@pytest.mark.skipif(not RAW.exists(), reason="内置数据集不存在")
def test_builtin_dataset_results_are_stable():
    records = load_path(RAW)
    result = analyze(records, dataset="builtin-real-dataset")
    stats = result.stats
    assert stats["input_records"] == 138
    assert stats["by_source"] == {"arxiv": 27, "crossref": 61, "openalex": 50}
    assert stats["filtered_records"] == 4
    assert stats["dedup"]["merged_groups"] == 43
    assert stats["dedup"]["suspected_groups"] == 1
    assert stats["output_records"] == 81
    assert stats["filter_reasons"] == {"front_matter": 2, "non_research_type": 2}


@pytest.mark.skipif(not RAW.exists(), reason="内置数据集不存在")
def test_every_merged_group_has_single_publisher_doi():
    records = load_path(RAW)
    result = analyze(records, dataset="builtin-real-dataset")
    index = {record.record_id: record for record in result.records}
    for group in result.groups:
        if group.kind != "merged":
            continue
        dois = {
            index[member].doi
            for member in group.member_ids
            if index[member].doi and not index[member].doi.startswith("10.48550/")
        }
        assert len(dois) <= 1, group.group_id
