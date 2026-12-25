#!/usr/bin/env python3
"""抓取真实三源数据并固化为离线数据集。

本脚本只在构建数据集时运行一次，需要联网；系统运行、测试与论文复现都不需要它。
产物写入 ``code/data/raw/``，并生成 ``provenance.json`` 与 ``ground_truth.json``。

设计目标：让同一批文献真实地出现在多个来源中，从而得到可核查的重复样本。
做法是先按主题检索 OpenAlex，再按 DOI 逐条取 Crossref 记录，按 arXiv ID 取 arXiv 记录，
最后额外保留各来源自己的检索结果作为非重复样本。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

USER_AGENT = "litmerge-dataset/1.0 (offline dataset builder)"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _get(url: str, *, mailto: str | None, timeout: float = 40.0, retries: int = 3, backoff: float = 2.0) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if mailto:
        headers["User-Agent"] = f"{USER_AGENT} (mailto:{mailto})"
    last: Exception | None = None
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001 - 记录真实失败原因
            last = exc
            wait = backoff * (attempt + 1)
            if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
                wait = max(wait, 20.0 * (attempt + 1))
            time.sleep(wait)
    raise RuntimeError(f"请求失败：{url} -> {type(last).__name__}: {last}")


def _write(path: Path, payload: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def _normalize_doi(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip().lower()
    text = re.sub(r"^https?://(dx\.)?doi\.org/", "", text)
    text = re.sub(r"^doi:\s*", "", text)
    return text or None


def _arxiv_id(value: str | None) -> str | None:
    if not value:
        return None
    match = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5})(?:v\d+)?", value, re.I)
    if match:
        return match.group(1)
    match = re.search(r"^arxiv:([0-9]{4}\.[0-9]{4,5})(?:v\d+)?$", value.strip(), re.I)
    if match:
        return match.group(1)
    return None


def fetch_openalex(
    topic: str, start_year: int, end_year: int, pages: int, per_page: int, mailto: str | None
) -> tuple[list[dict], list[dict]]:
    records: list[dict] = []
    failures: list[dict] = []
    for page in range(1, pages + 1):
        params = {
            "search": topic,
            "per-page": str(per_page),
            "page": str(page),
            "filter": f"from_publication_date:{start_year}-01-01,to_publication_date:{end_year}-12-31",
        }
        if mailto:
            params["mailto"] = mailto
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        try:
            payload = _get(url, mailto=mailto, retries=2, backoff=5.0)
        except Exception as exc:  # noqa: BLE001
            failures.append({"source": "openalex", "kind": "search", "page": page, "error": str(exc)})
            print(f"[openalex] page={page} 失败：{exc}")
            continue
        path = RAW / "openalex" / f"search_p{page}.json"
        _write(path, payload)
        data = json.loads(payload)
        records.extend(data.get("results", []))
        print(f"[openalex] page={page} results={len(data.get('results', []))} -> {path.name}")
        time.sleep(0.5)
    return records, failures


def fetch_crossref_by_doi(dois: list[str], mailto: str | None) -> tuple[list[dict], list[dict]]:
    ok: list[dict] = []
    failed: list[dict] = []
    for doi in dois:
        url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/")
        if mailto:
            url += "?mailto=" + urllib.parse.quote(mailto)
        try:
            payload = _get(url, mailto=mailto, retries=2)
        except Exception as exc:  # noqa: BLE001
            failed.append({"doi": doi, "error": f"{type(exc).__name__}: {exc}"})
            print(f"[crossref] 失败 {doi}: {exc}")
            continue
        path = RAW / "crossref" / (hashlib.sha1(doi.encode("utf-8")).hexdigest()[:16] + ".json")
        _write(path, payload)
        message = json.loads(payload).get("message", {})
        ok.append({"doi": doi, "file": str(path.relative_to(ROOT)).replace("\\", "/")})
        time.sleep(0.35)
    print(f"[crossref] 成功 {len(ok)} 条，失败 {len(failed)} 条")
    return ok, failed


def fetch_crossref_search(topic: str, start_year: int, end_year: int, rows: int, mailto: str | None) -> dict:
    params = {
        "query": topic,
        "rows": str(rows),
        "filter": f"from-pub-date:{start_year}-01-01,until-pub-date:{end_year}-12-31",
    }
    if mailto:
        params["mailto"] = mailto
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
    try:
        payload = _get(url, mailto=mailto, retries=2)
    except Exception as exc:  # noqa: BLE001
        print(f"[crossref-search] 失败：{exc}")
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    path = RAW / "crossref" / "search.json"
    _write(path, payload)
    items = json.loads(payload).get("message", {}).get("items", [])
    print(f"[crossref-search] items={len(items)}")
    return {"ok": True, "items": len(items), "file": str(path.relative_to(ROOT)).replace("\\", "/")}


def fetch_arxiv_idlist(arxiv_ids: list[str], mailto: str | None) -> dict:
    if not arxiv_ids:
        return {"ok": False, "error": "没有可用 arXiv ID"}
    url = (
        "http://export.arxiv.org/api/query?id_list="
        + urllib.parse.quote(",".join(arxiv_ids))
        + "&max_results="
        + str(len(arxiv_ids))
    )
    try:
        payload = _get(url, mailto=mailto, retries=3)
    except Exception as exc:  # noqa: BLE001
        print(f"[arxiv-idlist] 失败：{exc}")
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    path = RAW / "arxiv" / "id_list.xml"
    _write(path, payload)
    entries = payload.decode("utf-8", "replace").count("<entry>")
    print(f"[arxiv-idlist] entries={entries}")
    return {"ok": True, "entries": entries, "file": str(path.relative_to(ROOT)).replace("\\", "/")}


def fetch_arxiv_search(topic: str, start_year: int, end_year: int, max_results: int, mailto: str | None) -> dict:
    query = f'all:"{topic}" AND submittedDate:"{start_year}01010000 TO {end_year}12312359"'
    url = (
        "http://export.arxiv.org/api/query?search_query="
        + urllib.parse.quote(query)
        + f"&start=0&max_results={max_results}"
    )
    try:
        payload = _get(url, mailto=mailto, retries=3)
    except Exception as exc:  # noqa: BLE001
        print(f"[arxiv-search] 失败：{exc}")
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    path = RAW / "arxiv" / "search.xml"
    _write(path, payload)
    entries = payload.decode("utf-8", "replace").count("<entry>")
    print(f"[arxiv-search] entries={entries}")
    return {"ok": True, "entries": entries, "file": str(path.relative_to(ROOT)).replace("\\", "/")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="构建 LitMerge 离线真实数据集")
    parser.add_argument("--topic", default="intelligent agent")
    parser.add_argument("--start-year", type=int, default=2021)
    parser.add_argument("--end-year", type=int, default=2026)
    parser.add_argument("--openalex-pages", type=int, default=2)
    parser.add_argument("--openalex-per-page", type=int, default=50)
    parser.add_argument("--crossref-doi-limit", type=int, default=45)
    parser.add_argument("--crossref-search-rows", type=int, default=20)
    parser.add_argument("--arxiv-max", type=int, default=20)
    parser.add_argument("--mailto", default=None, help="礼貌池联系邮箱，建议设置为真实邮箱")
    parser.add_argument(
        "--arxiv-fallback",
        default=None,
        help="arXiv 不可用时使用的真实响应文件（需说明来源与抓取时间）",
    )
    args = parser.parse_args(argv)

    if RAW.exists():
        shutil.rmtree(RAW)
    RAW.mkdir(parents=True, exist_ok=True)

    started = _now()
    provenance: dict = {
        "built_at": started,
        "topic": args.topic,
        "start_year": args.start_year,
        "end_year": args.end_year,
        "mailto_used": bool(args.mailto),
        "requests": [],
        "failures": [],
    }

    openalex, openalex_failures = fetch_openalex(
        args.topic, args.start_year, args.end_year, args.openalex_pages, args.openalex_per_page, args.mailto
    )
    provenance["failures"].extend(openalex_failures)
    provenance["requests"].append(
        {
            "source": "openalex",
            "kind": "search",
            "pages": args.openalex_pages,
            "per_page": args.openalex_per_page,
            "records": len(openalex),
            "fetched_at": _now(),
        }
    )

    dois: list[str] = []
    arxiv_ids: list[str] = []
    seen_doi: set[str] = set()
    seen_arxiv: set[str] = set()
    for work in openalex:
        doi = _normalize_doi(work.get("doi"))
        if doi and doi not in seen_doi and doi.startswith("10."):
            seen_doi.add(doi)
            dois.append(doi)
        ids = work.get("ids") or {}
        candidate = _arxiv_id(ids.get("arxiv")) or _arxiv_id(work.get("id"))
        if not candidate:
            for location in work.get("locations") or []:
                candidate = _arxiv_id(location.get("landing_page_url")) or _arxiv_id(location.get("pdf_url"))
                if candidate:
                    break
        if candidate and candidate not in seen_arxiv:
            seen_arxiv.add(candidate)
            arxiv_ids.append(candidate)

    selected_dois = dois[: args.crossref_doi_limit]
    crossref_ok, crossref_failed = fetch_crossref_by_doi(selected_dois, args.mailto)
    provenance["requests"].append(
        {
            "source": "crossref",
            "kind": "works-by-doi",
            "requested": len(selected_dois),
            "succeeded": len(crossref_ok),
            "fetched_at": _now(),
        }
    )
    provenance["failures"].extend({"source": "crossref", **item} for item in crossref_failed)

    search_result = fetch_crossref_search(
        args.topic, args.start_year, args.end_year, args.crossref_search_rows, args.mailto
    )
    provenance["requests"].append({"source": "crossref", "kind": "search", **search_result})
    if not search_result.get("ok"):
        provenance["failures"].append({"source": "crossref", "kind": "search", "error": search_result.get("error")})

    arxiv_id_result = fetch_arxiv_idlist(arxiv_ids[:50], args.mailto)
    provenance["requests"].append({"source": "arxiv", "kind": "id_list", "requested": len(arxiv_ids[:50]), **arxiv_id_result})
    if not arxiv_id_result.get("ok"):
        provenance["failures"].append({"source": "arxiv", "kind": "id_list", "error": arxiv_id_result.get("error")})

    arxiv_search_result = fetch_arxiv_search(
        args.topic, args.start_year, args.end_year, args.arxiv_max, args.mailto
    )
    provenance["requests"].append({"source": "arxiv", "kind": "search", **arxiv_search_result})
    if not arxiv_search_result.get("ok"):
        provenance["failures"].append({"source": "arxiv", "kind": "search", "error": arxiv_search_result.get("error")})
        if args.arxiv_fallback:
            fallback = Path(args.arxiv_fallback)
            if fallback.is_file():
                target = RAW / "arxiv" / "search.xml"
                target.parent.mkdir(parents=True, exist_ok=True)
                raw_bytes = fallback.read_bytes()
                origin_note = "直接复制真实响应文件"
                try:
                    wrapper = json.loads(raw_bytes)
                    if isinstance(wrapper, dict) and isinstance(wrapper.get("payload"), str):
                        raw_bytes = wrapper["payload"].encode("utf-8")
                        origin_note = (
                            "从缓存包装中取出真实响应正文，"
                            f"原抓取时间 {wrapper.get('fetched_at')}"
                        )
                except Exception:  # noqa: BLE001 - 不是 JSON 包装时按原文件处理
                    pass
                target.write_bytes(raw_bytes)
                provenance["requests"].append(
                    {
                        "source": "arxiv",
                        "kind": "search-fallback",
                        "file": str(target.relative_to(ROOT)).replace("\\", "/"),
                        "origin": str(fallback),
                        "note": "arXiv 实时接口不可用，改用已有的真实响应文件；" + origin_note,
                    }
                )
                print(f"[arxiv] 使用回退文件 {fallback}")

    files = []
    for path in sorted(RAW.rglob("*")):
        if path.is_file():
            files.append(
                {
                    "file": str(path.relative_to(ROOT)).replace("\\", "/"),
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            )
    provenance["files"] = files
    provenance["finished_at"] = _now()
    (RAW / "provenance.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    ground_truth = {
        "note": "由构建方式保证的同文献多源对应关系：Crossref 记录按 OpenAlex 记录的 DOI 逐条抓取，arXiv 记录按 OpenAlex 记录的 arXiv ID 抓取。",
        "topic": args.topic,
        "crossref_by_doi": crossref_ok,
        "openalex_dois": selected_dois,
        "arxiv_ids": arxiv_ids[:50],
    }
    (ROOT / "data" / "ground_truth.json").write_text(
        json.dumps(ground_truth, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"完成：raw 文件 {len(files)} 个，provenance 已写入 {RAW / 'provenance.json'}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
