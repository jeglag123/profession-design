"""校验论文目录条目与正文标题页码是否一致。

用法：python doc/tools/verify_toc.py
输入：doc/专项设计论文.docx、doc/docx_finalize_report.json
输出：逐条比对结果与不一致清单；存在不一致或域错误时退出码为 1。

说明：目录由 Word 更新域后生成，条目页码来自域结果；正文标题页码由
finalize_docx.py 通过 Word 的 Range.Information 读取。本脚本只读，不修改文档。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from docx import Document

DOC_ROOT = Path(__file__).resolve().parents[1]
DOCX_PATH = DOC_ROOT / "专项设计论文.docx"
REPORT_PATH = DOC_ROOT / "docx_finalize_report.json"

TOC_STYLE_PREFIXES = ("TOC", "toc", "目录")
PAGE_TAIL = re.compile(r"(\d+)\s*$")
FIELD_ERROR_MARKERS = ("错误!", "Error!", "错误：", "未找到目录项")


def is_toc_style(name: str) -> bool:
    return any(name.startswith(prefix) for prefix in TOC_STYLE_PREFIXES)


def collect_toc_entries(document: Document) -> list[dict]:
    entries: list[dict] = []
    for paragraph in document.paragraphs:
        style_name = str(paragraph.style.name)
        if not is_toc_style(style_name):
            continue
        raw = paragraph.text.replace("\u0007", "").strip()
        if not raw:
            continue
        match = PAGE_TAIL.search(raw)
        if not match:
            entries.append({"text": raw, "page": None, "style": style_name})
            continue
        title = raw[: match.start()].strip().rstrip(".").strip()
        entries.append({"text": title, "page": int(match.group(1)), "style": style_name})
    return entries


def normalize(text: str) -> str:
    return re.sub(r"\s+", "", text)


def main() -> int:
    if not DOCX_PATH.is_file():
        print(f"缺少文档：{DOCX_PATH}")
        return 1
    if not REPORT_PATH.is_file():
        print(f"缺少校验报告：{REPORT_PATH}")
        return 1

    document = Document(str(DOCX_PATH))
    toc_entries = collect_toc_entries(document)
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    headings = report.get("headings", [])

    field_errors = [
        entry["text"]
        for entry in toc_entries
        if any(marker in entry["text"] for marker in FIELD_ERROR_MARKERS)
    ]

    toc_by_title = {normalize(entry["text"]): entry for entry in toc_entries}
    missing: list[str] = []
    mismatched: list[dict] = []
    offsets: set[int] = set()
    has_shown = all("page_shown" in heading for heading in headings)
    for heading in headings:
        key = normalize(heading["text"])
        entry = toc_by_title.get(key)
        if entry is None:
            missing.append(heading["text"])
            continue
        if has_shown:
            expected = heading["page_shown"]
            if entry["page"] != expected:
                mismatched.append(
                    {
                        "text": heading["text"],
                        "toc_page": entry["page"],
                        "heading_page": expected,
                    }
                )
            continue
        # 旧报告只有绝对页码：目录使用正文重新起算的页码，两者应相差固定偏移。
        offsets.add(heading["page"] - entry["page"])

    extra = [
        entry["text"]
        for entry in toc_entries
        if normalize(entry["text"]) not in {normalize(h["text"]) for h in headings}
    ]

    print(f"目录条目数：{len(toc_entries)}")
    print(f"正文标题数：{len(headings)}")
    print(f"目录缺失标题：{len(missing)}")
    print(f"页码不一致：{len(mismatched)}")
    print(f"目录多余条目：{len(extra)}")
    print(f"域错误标记：{len(field_errors)}")
    if not has_shown:
        if len(offsets) == 1:
            print(f"页码口径：报告仅含绝对页码，目录与正文相差固定 {offsets.pop()} 页（前置部分不编页码）")
        elif offsets:
            print(f"页码口径：报告仅含绝对页码，且偏移不固定：{sorted(offsets)}")
    for item in missing:
        print(f"  缺失：{item}")
    for item in mismatched:
        print(
            f"  不一致：{item['text']} 目录={item['toc_page']} 正文={item['heading_page']}"
        )
    for item in extra:
        print(f"  多余：{item}")
    for item in field_errors:
        print(f"  域错误：{item}")

    ok = not missing and not mismatched and not field_errors
    if not has_shown and len(offsets) > 1:
        ok = False
    print("结论：目录与正文页码一致" if ok else "结论：目录校验未通过")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
