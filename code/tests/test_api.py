"""Web 接口测试。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from web.app import app  # noqa: E402

client = TestClient(app)


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["builtin_dataset"] is True


def test_datasets_lists_builtin():
    response = client.get("/api/datasets")
    assert response.status_code == 200
    datasets = response.json()["datasets"]
    assert datasets and datasets[0]["id"] == "builtin-real-dataset"
    assert datasets[0]["topic"] == "intelligent agent"


def test_index_page_is_served():
    response = client.get("/")
    assert response.status_code == 200
    assert "LitMerge" in response.text


def test_analyze_builtin_dataset():
    response = client.post("/api/analyze", json={"source": "builtin"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["stats"]["input_records"] == 138
    assert payload["stats"]["dedup"]["merged_groups"] == 43
    assert payload["result_id"]
    assert "raw" not in payload["records"][0]


def test_analyze_text_input():
    text = "title,authors,year,doi\nIntelligent Agents,Xiaoli Tang,2024,10.1000/xyz\n"
    response = client.post(
        "/api/analyze", json={"source": "text", "text": text, "filename": "sample.csv"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["stats"]["input_records"] == 1
    assert payload["stats"]["output_records"] == 1


def test_analyze_rejects_empty_text():
    response = client.post("/api/analyze", json={"source": "text", "text": "   "})
    assert response.status_code == 422


def test_analyze_rejects_unknown_field():
    response = client.post("/api/analyze", json={"source": "builtin", "unknown": 1})
    assert response.status_code == 422


def test_analyze_rejects_out_of_range_parameter():
    response = client.post(
        "/api/analyze",
        json={"source": "builtin", "parameters": {"title_similarity_threshold": 2}},
    )
    assert response.status_code == 422


def test_analyze_rejects_unknown_parameter():
    response = client.post(
        "/api/analyze", json={"source": "builtin", "parameters": {"unknown_param": 1}}
    )
    assert response.status_code == 422


def test_export_endpoints():
    analysis = client.post("/api/analyze", json={"source": "builtin"}).json()
    result_id = analysis["result_id"]
    for fmt in ("json", "groups", "filtered", "merged", "markdown"):
        response = client.get(f"/api/export/{result_id}/{fmt}")
        assert response.status_code == 200
        assert response.text
        assert "attachment" in response.headers["content-disposition"]


def test_export_unknown_result():
    response = client.get("/api/export/does-not-exist/json")
    assert response.status_code == 404


def test_export_unsupported_format():
    analysis = client.post("/api/analyze", json={"source": "builtin"}).json()
    response = client.get(f"/api/export/{analysis['result_id']}/pdf")
    assert response.status_code == 422


def test_analyze_rejects_non_integer_year_gap():
    response = client.post(
        "/api/analyze", json={"source": "builtin", "parameters": {"max_year_gap": 1.5}}
    )
    assert response.status_code == 422


def test_analyze_rejects_boolean_parameter():
    response = client.post(
        "/api/analyze", json={"source": "builtin", "parameters": {"max_year_gap": True}}
    )
    assert response.status_code == 422
