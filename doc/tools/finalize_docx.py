"""用本机 Word 打开生成的论文，更新目录域与页码域，导出 PDF 并回写校验信息。

用法：python doc/tools/finalize_docx.py
说明：需要在沙箱外运行（Word COM 自动化），只做域更新、样式微调、另存与导出，不改正文内容。
"""

from __future__ import annotations

import json
from pathlib import Path

import win32com.client as win32

DOC_ROOT = Path(__file__).resolve().parents[1]
DOCX_PATH = DOC_ROOT / "专项设计论文.docx"
PDF_PATH = DOC_ROOT / "专项设计论文.pdf"
REPORT_PATH = DOC_ROOT / "docx_finalize_report.json"

WD_EXPORT_PDF = 17
WD_STATISTIC_PAGES = 2
WD_STATISTIC_WORDS = 0
WD_STATISTIC_CHARACTERS = 3
WD_ACTIVE_END_ADJUSTED_PAGE_NUMBER = 1
WD_ACTIVE_END_PAGE_NUMBER = 3
WD_ALERTS_NONE = 0
WD_DO_NOT_SAVE = 0
WD_FORMAT_DOCUMENT_DEFAULT = 16

TOC_STYLE_CANDIDATES = {
    1: ("TOC 1", "toc 1", "目录 1"),
    2: ("TOC 2", "toc 2", "目录 2"),
    3: ("TOC 3", "toc 3", "目录 3"),
}


def apply_toc_styles(document) -> list[str]:
    applied: list[str] = []
    for level, names in TOC_STYLE_CANDIDATES.items():
        for name in names:
            try:
                style = document.Styles(name)
            except Exception:  # noqa: BLE001 - 样式名随语言版本变化
                continue
            font = style.Font
            font.Name = "Times New Roman"
            font.NameFarEast = "黑体" if level == 1 else "宋体"
            font.NameAscii = "Times New Roman"
            font.NameOther = "Times New Roman"
            font.Size = 12
            font.Bold = False
            font.Color = 0
            applied.append(name)
            break
    return applied


def collect_heading_pages(document) -> list[dict]:
    items: list[dict] = []
    for paragraph in document.Paragraphs:
        style_name = str(paragraph.Style.NameLocal)
        if not style_name.startswith("Heading") and "标题" not in style_name:
            continue
        text = paragraph.Range.Text.strip()
        if not text:
            continue
        items.append(
            {
                "text": text,
                "style": style_name,
                "page": paragraph.Range.Information(WD_ACTIVE_END_PAGE_NUMBER),
                "page_shown": paragraph.Range.Information(
                    WD_ACTIVE_END_ADJUSTED_PAGE_NUMBER
                ),
            }
        )
    return items


def main() -> int:
    if not DOCX_PATH.is_file():
        raise FileNotFoundError(DOCX_PATH)

    word = win32.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = WD_ALERTS_NONE
    document = None
    try:
        document = word.Documents.Open(str(DOCX_PATH))
        document.Fields.Update()
        if document.TablesOfContents.Count:
            document.TablesOfContents(1).Update()
        applied_styles = apply_toc_styles(document)
        document.Fields.Update()
        if document.TablesOfContents.Count:
            document.TablesOfContents(1).Update()

        document.SaveAs2(str(DOCX_PATH), FileFormat=WD_FORMAT_DOCUMENT_DEFAULT)
        document.ExportAsFixedFormat(str(PDF_PATH), WD_EXPORT_PDF)

        headings = collect_heading_pages(document)
        report = {
            "docx": str(DOCX_PATH),
            "pdf": str(PDF_PATH),
            "pages": document.ComputeStatistics(WD_STATISTIC_PAGES),
            "words": document.ComputeStatistics(WD_STATISTIC_WORDS),
            "characters": document.ComputeStatistics(WD_STATISTIC_CHARACTERS),
            "toc_count": document.TablesOfContents.Count,
            "toc_styles_applied": applied_styles,
            "headings": headings,
        }
        REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({k: v for k, v in report.items() if k != "headings"}, ensure_ascii=False, indent=2))
        print(f"headings={len(headings)}")
        return 0
    finally:
        if document is not None:
            document.Close(SaveChanges=WD_DO_NOT_SAVE)
        word.Quit()


if __name__ == "__main__":
    raise SystemExit(main())
