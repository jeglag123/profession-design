"""来源适配器：把上游原始响应映射成统一记录。

每个适配器只做字段映射，不做判断；判断集中在 :mod:`litmerge.quality` 与
:mod:`litmerge.dedup`。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable

from ..models import Record
from .arxiv import parse_arxiv_feed
from .bibtex import parse_bibtex
from .crossref import parse_crossref_payload
from .csv_reader import parse_csv
from .openalex import parse_openalex_payload

SKIP_NAMES = {"provenance.json", "ground_truth.json", ".gitkeep"}


def _record_id(source: str, origin: str, index: int, seed: object) -> str:
    digest = hashlib.sha1(f"{origin}|{index}|{seed}".encode("utf-8")).hexdigest()[:10]
    return f"{source}-{digest}"


def strip_bom(text: str) -> str:
    """去掉文本开头的字节序标记；Excel 导出的 CSV 常带有它。"""

    return text.lstrip("\ufeff")


def detect_format(text: str, filename: str = "") -> str:
    lowered = filename.lower()
    stripped = strip_bom(text).lstrip()
    if lowered.endswith(".xml") or stripped.startswith("<?xml") or "<feed" in stripped[:400]:
        return "arxiv"
    if stripped.startswith("@"):
        return "bibtex"
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict):
            if "message" in payload:
                return "crossref"
            if "results" in payload or ("id" in payload and "display_name" in payload):
                return "openalex"
            if "DOI" in payload or "title" in payload:
                return "crossref"
        if isinstance(payload, list) and payload and isinstance(payload[0], dict):
            if "DOI" in payload[0] or "container-title" in payload[0]:
                return "crossref"
            return "openalex"
    if not stripped:
        return "csv"
    if lowered.endswith(".csv") or "," in stripped.splitlines()[0]:
        return "csv"
    return "csv"


def parse_text(text: str, *, filename: str = "", origin: str = "") -> list[Record]:
    """按内容识别格式并解析成统一记录。"""

    text = strip_bom(text)
    fmt = detect_format(text, filename)
    origin = origin or filename or "inline"
    if fmt == "arxiv":
        return parse_arxiv_feed(text, origin=origin, make_id=_record_id)
    if fmt == "bibtex":
        return parse_bibtex(text, origin=origin, make_id=_record_id)
    if fmt == "crossref":
        return parse_crossref_payload(json.loads(text), origin=origin, make_id=_record_id)
    if fmt == "openalex":
        return parse_openalex_payload(json.loads(text), origin=origin, make_id=_record_id)
    return parse_csv(text, origin=origin, make_id=_record_id)


def load_file(path: Path) -> list[Record]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    return parse_text(text, filename=path.name, origin=path.name)


def iter_source_files(root: Path) -> Iterable[Path]:
    if root.is_file():
        yield root
        return
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.name in SKIP_NAMES or path.name.startswith("."):
            continue
        if path.suffix.lower() not in {".json", ".xml", ".csv", ".bib", ".txt"}:
            continue
        yield path


def load_path(root: Path) -> list[Record]:
    """加载目录或单个文件中的全部来源记录。"""

    records: list[Record] = []
    for path in iter_source_files(root):
        try:
            records.extend(load_file(path))
        except Exception as exc:  # noqa: BLE001 - 单个文件失败不影响整体
            print(f"[litmerge] 跳过无法解析的文件 {path}: {type(exc).__name__}: {exc}")
    return records


__all__ = [
    "detect_format",
    "iter_source_files",
    "load_file",
    "load_path",
    "parse_text",
    "parse_arxiv_feed",
    "parse_bibtex",
    "parse_crossref_payload",
    "parse_csv",
    "parse_openalex_payload",
    "strip_bom",
]
