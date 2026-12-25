"""LitMerge Web 服务：单端口提供 API 与前端页面。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

CODE_ROOT = Path(__file__).resolve().parents[1]
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from litmerge import __version__  # noqa: E402
from litmerge.dedup import DedupParameters  # noqa: E402
from litmerge.pipeline import analyze  # noqa: E402
from litmerge.report import (  # noqa: E402
    filtered_to_csv,
    groups_to_csv,
    merged_to_csv,
    result_to_json,
    result_to_markdown,
)
from litmerge.sources import load_path, parse_text  # noqa: E402

DATA_RAW = CODE_ROOT / "data" / "raw"
STATIC_DIR = Path(__file__).resolve().parent / "static"

MAX_CACHED_RESULTS = 20
RESULTS: dict[str, object] = {}

app = FastAPI(title="LitMerge", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json")


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["builtin", "text"] = "builtin"
    text: str | None = None
    filename: str | None = None
    dataset: str | None = None
    parameters: dict[str, float | int | bool] | None = Field(default=None)


def _build_parameters(payload: dict[str, float | int | bool] | None) -> DedupParameters:
    params = DedupParameters()
    if not payload:
        return params
    allowed = {
        "title_similarity_threshold": (0.5, 1.0),
        "sequence_ratio_threshold": (0.5, 1.0),
        "max_year_gap": (0, 5),
        "identifier_title_floor": (0.0, 1.0),
    }
    for key, value in payload.items():
        if key not in allowed:
            raise HTTPException(status_code=422, detail=f"未知参数：{key}")
        if isinstance(value, bool):
            raise HTTPException(status_code=422, detail=f"参数 {key} 需要数值，不能是布尔值")
        low, high = allowed[key]
        number = float(value)
        if not low <= number <= high:
            raise HTTPException(status_code=422, detail=f"参数 {key} 超出范围 [{low}, {high}]")
        if key == "max_year_gap":
            if number != int(number):
                raise HTTPException(status_code=422, detail=f"参数 {key} 必须是整数，收到 {value}")
            params.max_year_gap = int(number)
        else:
            setattr(params, key, number)
    return params


def _store(result) -> str:
    result_id = uuid4().hex[:12]
    RESULTS[result_id] = result
    while len(RESULTS) > MAX_CACHED_RESULTS:
        RESULTS.pop(next(iter(RESULTS)))
    return result_id


@app.get("/api/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "version": __version__,
        "builtin_dataset": DATA_RAW.exists(),
        "cached_results": len(RESULTS),
    }


@app.get("/api/datasets")
def datasets() -> dict[str, object]:
    items: list[dict[str, object]] = []
    provenance_path = DATA_RAW / "provenance.json"
    if provenance_path.is_file():
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
        items.append(
            {
                "id": "builtin-real-dataset",
                "label": "内置真实数据集",
                "topic": provenance.get("topic"),
                "start_year": provenance.get("start_year"),
                "end_year": provenance.get("end_year"),
                "built_at": provenance.get("built_at"),
                "files": len(provenance.get("files", [])),
                "failures": len(provenance.get("failures", [])),
            }
        )
    return {"datasets": items}


@app.post("/api/analyze")
def run_analyze(request: AnalyzeRequest) -> JSONResponse:
    params = _build_parameters(request.parameters)
    if request.source == "builtin":
        if not DATA_RAW.exists():
            raise HTTPException(status_code=404, detail="内置数据集不存在")
        records = load_path(DATA_RAW)
        dataset = request.dataset or "builtin-real-dataset"
    else:
        if not request.text or not request.text.strip():
            raise HTTPException(status_code=422, detail="text 不能为空")
        try:
            records = parse_text(
                request.text,
                filename=request.filename or "inline.txt",
                origin=request.filename or "inline",
            )
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=422, detail=f"解析失败：{type(exc).__name__}: {exc}") from exc
        dataset = request.dataset or (request.filename or "inline")
    if not records:
        raise HTTPException(status_code=422, detail="没有可分析的记录")

    result = analyze(records, dataset=dataset, params=params)
    result_id = _store(result)
    payload = result.to_dict()
    payload["result_id"] = result_id
    return JSONResponse(payload)


@app.get("/api/export/{result_id}/{fmt}")
def export(result_id: str, fmt: str) -> PlainTextResponse:
    result = RESULTS.get(result_id)
    if result is None:
        raise HTTPException(status_code=404, detail="结果不存在或已过期")
    mapping = {
        "json": ("result.json", result_to_json(result), "application/json; charset=utf-8"),
        "groups": ("groups.csv", groups_to_csv(result), "text/csv; charset=utf-8"),
        "filtered": ("filtered.csv", filtered_to_csv(result), "text/csv; charset=utf-8"),
        "merged": ("merged.csv", merged_to_csv(result), "text/csv; charset=utf-8"),
        "markdown": ("report.md", result_to_markdown(result), "text/markdown; charset=utf-8"),
    }
    if fmt not in mapping:
        raise HTTPException(status_code=422, detail=f"不支持的导出格式：{fmt}")
    filename, content, media_type = mapping[fmt]
    return PlainTextResponse(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
