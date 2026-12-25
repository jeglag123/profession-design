"""按《广东工业大学毕业设计（论文）手册》格式生成专项设计论文 docx。

用法：python doc/tools/build_docx.py
输入：doc/paper/*.md、doc/references.json、doc/assets/**
输出：doc/专项设计论文.docx 与 doc/paper_build_report.json

格式要点：A4；上 30 mm、下 25 mm、左 30 mm、右 20 mm；1.5 倍行距；
章标题三号黑体加粗并另起页，节标题小四黑体加粗，条标题小四黑体，正文小四宋体；
数字与字母 Times New Roman；引用为上标方括号数字；图题在图下五号宋体，
表序表题在表上五号黑体加粗，表格为三线表；正文页码位于页脚右侧、小五 Times New Roman，
封面、中英文设计说明与目录不编页码。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from PIL import Image

DOC_ROOT = Path(__file__).resolve().parents[1]
PAPER_DIR = DOC_ROOT / "paper"
ASSETS_DIR = DOC_ROOT / "assets"
REFS_PATH = DOC_ROOT / "references.json"
OUTPUT_PATH = DOC_ROOT / "专项设计论文.docx"
REPORT_PATH = DOC_ROOT / "paper_build_report.json"

CN = "宋体"
HEI = "黑体"
TNR = "Times New Roman"

SIZE_TITLE = 22.0      # 二号
SIZE_CHAPTER = 16.0    # 三号
SIZE_FOUR = 14.0       # 四号
SIZE_BODY = 12.0       # 小四
SIZE_FIVE = 10.5       # 五号
SIZE_SMALL_FIVE = 9.0  # 小五

TEXT_WIDTH_MM = 160.0
MAX_IMAGE_HEIGHT_MM = 190.0

CHAPTER_FILES = ["ch01.md", "ch02.md", "ch03.md", "ch04.md", "ch05.md", "ch06.md", "ch07.md"]
TAIL_FILES = ["ack.md", "appendix.md"]

CITATION_PATTERN = re.compile(r"\[@([A-Za-z0-9_]+)\]")
IMAGE_PATTERN = re.compile(r"^!\[(.*?)\]\((.*?)\)\s*$")
CAPTION_PATTERN = re.compile(r"^\*\*(.+?)\*\*\s*$")
TABLE_ROW_PATTERN = re.compile(r"^\|.+\|\s*$")
QUOTE_PAIR_PATTERN = re.compile(r'"([^"\n]*)"')
CJK_PATTERN = re.compile(r"[\u4e00-\u9fff]")


class CitationRegistry:
    """按正文首次出现顺序分配参考文献序号。"""

    def __init__(self, entries: list[dict]) -> None:
        self.entries = {item["key"]: item for item in entries}
        self.numbers: dict[str, int] = {}
        self.occurrences = 0
        self.missing: set[str] = set()

    def render(self, text: str) -> list[tuple[str, str]]:
        """把含 [@key] 的文本拆成 (类型, 内容) 片段。"""

        segments: list[tuple[str, str]] = []
        position = 0
        for match in CITATION_PATTERN.finditer(text):
            if match.start() > position:
                segments.append(("text", text[position : match.start()]))
            key = match.group(1)
            if key not in self.entries:
                self.missing.add(key)
                segments.append(("text", match.group(0)))
            else:
                if key not in self.numbers:
                    self.numbers[key] = len(self.numbers) + 1
                self.occurrences += 1
                segments.append(("cite", str(self.numbers[key])))
            position = match.end()
        if position < len(text):
            segments.append(("text", text[position:]))
        return segments

    def ordered_entries(self) -> list[tuple[int, dict]]:
        return [(self.numbers[key], self.entries[key]) for key in sorted(self.numbers, key=self.numbers.get)]

    def unused_keys(self) -> list[str]:
        return sorted(set(self.entries) - set(self.numbers))


def to_chinese_quotes(text: str) -> str:
    """把中文正文里的直引号成对替换为中文引号。"""

    if not CJK_PATTERN.search(text):
        return text
    return QUOTE_PAIR_PATTERN.sub(lambda match: f"\u201c{match.group(1)}\u201d", text)


def set_run(run, *, east_asia: str = CN, ascii_font: str = TNR, size: float = SIZE_BODY,
            bold: bool = False, italic: bool = False, superscript: bool = False) -> None:
    run.font.name = ascii_font
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.superscript = superscript
    run.font.color.rgb = RGBColor(0, 0, 0)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:eastAsia"), east_asia)
    rfonts.set(qn("w:cs"), ascii_font)


def set_style_fonts(style, *, east_asia: str, ascii_font: str = TNR, size: float = SIZE_BODY,
                    bold: bool = False) -> None:
    style.font.name = ascii_font
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    rfonts.set(qn("w:eastAsia"), east_asia)


def set_line_units(paragraph, *, before_lines: float = 0.0, after_lines: float = 0.0) -> None:
    """按“行”设置段前段后间距，0.5 行即 50。"""

    ppr = paragraph._p.get_or_add_pPr()
    spacing = ppr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        ppr.append(spacing)
    if before_lines:
        spacing.set(qn("w:beforeLines"), str(int(before_lines * 100)))
        spacing.set(qn("w:before"), "0")
    if after_lines:
        spacing.set(qn("w:afterLines"), str(int(after_lines * 100)))
        spacing.set(qn("w:after"), "0")


def set_first_line_chars(paragraph, chars: int) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    ind = ppr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        ppr.append(ind)
    ind.set(qn("w:firstLineChars"), str(int(chars * 100)))
    ind.set(qn("w:firstLine"), str(int(chars * SIZE_BODY * 20)))


def clear_indent(paragraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    ind = ppr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        ppr.append(ind)
    ind.set(qn("w:firstLineChars"), "0")
    ind.set(qn("w:firstLine"), "0")
    ind.set(qn("w:left"), "0")
    ind.set(qn("w:leftChars"), "0")


def set_hanging_indent(paragraph, twips: int) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    ind = ppr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        ppr.append(ind)
    ind.set(qn("w:left"), str(twips))
    ind.set(qn("w:hanging"), str(twips))
    ind.set(qn("w:firstLineChars"), "0")
    ind.set(qn("w:firstLine"), "0")


def add_field(paragraph, instruction: str, placeholder: str = "") -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for element in (begin, instr, separate, text, end):
        run._r.append(element)
    return run


def configure_page(section) -> None:
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(30)
    section.bottom_margin = Mm(25)
    section.left_margin = Mm(30)
    section.right_margin = Mm(20)
    section.header_distance = Mm(15)
    section.footer_distance = Mm(17.5)


def configure_styles(document: Document) -> None:
    normal = document.styles["Normal"]
    set_style_fonts(normal, east_asia=CN, size=SIZE_BODY)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)

    h1 = document.styles["Heading 1"]
    set_style_fonts(h1, east_asia=HEI, size=SIZE_CHAPTER, bold=True)
    h1.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    h1.paragraph_format.line_spacing = 1.5
    h1.paragraph_format.space_before = Pt(0)
    h1.paragraph_format.space_after = Pt(12)
    h1.paragraph_format.keep_with_next = True

    h2 = document.styles["Heading 2"]
    set_style_fonts(h2, east_asia=HEI, size=SIZE_BODY, bold=True)
    h2.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h2.paragraph_format.line_spacing = 1.5
    h2.paragraph_format.space_before = Pt(0)
    h2.paragraph_format.space_after = Pt(0)
    h2.paragraph_format.keep_with_next = True

    h3 = document.styles["Heading 3"]
    set_style_fonts(h3, east_asia=HEI, size=SIZE_BODY, bold=False)
    h3.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h3.paragraph_format.line_spacing = 1.5
    h3.paragraph_format.space_before = Pt(0)
    h3.paragraph_format.space_after = Pt(0)
    h3.paragraph_format.keep_with_next = True


def add_body_paragraph(container, text: str, registry: CitationRegistry,
                       *, indent: bool = True, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
                       chinese: bool = True) -> None:
    paragraph = container.add_paragraph()
    paragraph.alignment = align
    paragraph.paragraph_format.line_spacing = 1.5
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    if indent:
        set_first_line_chars(paragraph, 2)
    else:
        clear_indent(paragraph)
    for kind, value in registry.render(text):
        if kind == "text":
            if not value:
                continue
            if chinese:
                value = to_chinese_quotes(value)
            run = paragraph.add_run(value)
            set_run(run)
        else:
            run = paragraph.add_run(f"[{value}]")
            set_run(run, superscript=True)


def add_heading(container, text: str, level: int) -> None:
    paragraph = container.add_paragraph(style=f"Heading {level}")
    run = paragraph.add_run(text)
    if level == 1:
        set_run(run, east_asia=HEI, size=SIZE_CHAPTER, bold=True)
    elif level == 2:
        set_run(run, east_asia=HEI, size=SIZE_BODY, bold=True)
    else:
        set_run(run, east_asia=HEI, size=SIZE_BODY, bold=False)
    if level in (2, 3):
        set_line_units(paragraph, before_lines=0.5, after_lines=0.5)
    clear_indent(paragraph)


def add_page_break(container) -> None:
    paragraph = container.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run()
    br = OxmlElement("w:br")
    br.set(qn("w:type"), "page")
    run._r.append(br)


def fit_image_width(path: Path) -> float:
    with Image.open(path) as image:
        width, height = image.size
    if height == 0:
        return TEXT_WIDTH_MM
    ratio = width / height
    return min(TEXT_WIDTH_MM, MAX_IMAGE_HEIGHT_MM * ratio)


def add_figure(container, caption: str, relative_path: str) -> None:
    path = (DOC_ROOT / relative_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"图片不存在：{path}")
    paragraph = container.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.0
    clear_indent(paragraph)
    run = paragraph.add_run()
    run.add_picture(str(path), width=Mm(fit_image_width(path)))

    caption_paragraph = container.add_paragraph()
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_paragraph.paragraph_format.line_spacing = 1.5
    caption_paragraph.paragraph_format.space_before = Pt(0)
    caption_paragraph.paragraph_format.space_after = Pt(0)
    clear_indent(caption_paragraph)
    set_line_units(caption_paragraph, after_lines=0.5)
    run = caption_paragraph.add_run(caption)
    set_run(run, size=SIZE_FIVE)


def set_cell_borders(cell, *, top: str | None = None, bottom: str | None = None) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for name, value in (("top", top), ("bottom", bottom)):
        if value is None:
            continue
        element = borders.find(qn(f"w:{name}"))
        if element is None:
            element = OxmlElement(f"w:{name}")
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), value)
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "000000")


def set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.find(qn("w:tblBorders"))
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for name in ("left", "right", "insideH", "insideV"):
        element = borders.find(qn(f"w:{name}"))
        if element is None:
            element = OxmlElement(f"w:{name}")
            borders.append(element)
        element.set(qn("w:val"), "none")
        element.set(qn("w:sz"), "0")
    for name in ("top", "bottom"):
        element = borders.find(qn(f"w:{name}"))
        if element is None:
            element = OxmlElement(f"w:{name}")
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "8")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "000000")


def compute_column_widths_mm(rows: list[list[str]], total_mm: float = TEXT_WIDTH_MM,
                             min_mm: float = 19.0) -> list[float]:
    ncols = max(len(row) for row in rows)
    weights: list[float] = []
    minimums: list[float] = []
    for column in range(ncols):
        lengths = [len(row[column]) if column < len(row) else 0 for row in rows]
        longest = max(lengths)
        weights.append(max(3.0, longest) ** 0.7)
        if longest <= 2:
            minimums.append(13.0)
        elif longest <= 4:
            minimums.append(22.0)
        else:
            minimums.append(min_mm)
    total_weight = sum(weights)
    widths = [total_mm * weight / total_weight for weight in weights]

    deficit = 0.0
    for index, width in enumerate(widths):
        floor = minimums[index]
        if width < floor:
            deficit += floor - width
            widths[index] = floor
    if deficit > 0:
        adjustable = [index for index, width in enumerate(widths) if width > minimums[index]]
        pool = sum(widths[index] - minimums[index] for index in adjustable)
        if pool > 0:
            for index in adjustable:
                share = (widths[index] - minimums[index]) / pool
                widths[index] -= deficit * share
    return widths


def set_table_layout(table, widths_mm: list[float]) -> None:
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")

    total_twips = int(sum(widths_mm) / 25.4 * 1440)
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(total_twips))
    tbl_w.set(qn("w:type"), "dxa")

    margins = tbl_pr.find(qn("w:tblCellMar"))
    if margins is None:
        margins = OxmlElement("w:tblCellMar")
        tbl_pr.append(margins)
    for name, value in (("top", "20"), ("bottom", "20"), ("left", "60"), ("right", "60")):
        element = margins.find(qn(f"w:{name}"))
        if element is None:
            element = OxmlElement(f"w:{name}")
            margins.append(element)
        element.set(qn("w:w"), value)
        element.set(qn("w:type"), "dxa")

    for row in table.rows:
        for index, cell in enumerate(row.cells):
            if index < len(widths_mm):
                cell.width = Mm(widths_mm[index])


def add_table(container, caption: str, rows: list[list[str]]) -> None:
    caption_paragraph = container.add_paragraph()
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_paragraph.paragraph_format.line_spacing = 1.5
    caption_paragraph.paragraph_format.space_before = Pt(0)
    caption_paragraph.paragraph_format.space_after = Pt(0)
    clear_indent(caption_paragraph)
    set_line_units(caption_paragraph, before_lines=0.5, after_lines=0.5)
    run = caption_paragraph.add_run(caption)
    set_run(run, east_asia=HEI, size=SIZE_FIVE, bold=True)

    table = container.add_table(rows=len(rows), cols=len(rows[0]))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)
    set_table_layout(table, compute_column_widths_mm(rows))
    for row_index, row_values in enumerate(rows):
        if row_index == 0:
            tr_pr = table.rows[0]._tr.get_or_add_trPr()
            header = OxmlElement("w:tblHeader")
            header.set(qn("w:val"), "true")
            tr_pr.append(header)
        for col_index, value in enumerate(row_values):
            cell = table.cell(row_index, col_index)
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if row_index == 0 else WD_ALIGN_PARAGRAPH.LEFT
            paragraph.paragraph_format.line_spacing = 1.0
            paragraph.paragraph_format.space_before = Pt(2)
            paragraph.paragraph_format.space_after = Pt(2)
            clear_indent(paragraph)
            run = paragraph.add_run(to_chinese_quotes(value.strip()))
            set_run(run, size=SIZE_FIVE)
            if row_index == 0:
                set_cell_borders(cell, bottom="6")

    spacer = container.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(0)
    clear_indent(spacer)


def parse_table(lines: list[str], start: int) -> tuple[list[list[str]], int]:
    rows: list[list[str]] = []
    index = start
    while index < len(lines) and TABLE_ROW_PATTERN.match(lines[index]):
        raw = lines[index].strip().strip("|")
        cells = [item.strip() for item in raw.split("|")]
        if all(set(cell) <= {"-", ":", " "} and cell for cell in cells):
            index += 1
            continue
        rows.append(cells)
        index += 1
    return rows, index


def next_nonblank_index(lines: list[str], start: int) -> int:
    index = start
    while index < len(lines) and not lines[index].strip():
        index += 1
    return index


def is_table_caption(lines: list[str], index: int) -> bool:
    if not CAPTION_PATTERN.match(lines[index].strip()):
        return False
    following = next_nonblank_index(lines, index + 1)
    return following < len(lines) and bool(TABLE_ROW_PATTERN.match(lines[following].strip()))


def render_markdown(container, text: str, registry: CitationRegistry, *,
                    break_before_first_heading: bool = False) -> dict:
    lines = text.splitlines()
    index = 0
    heading_count = 0
    stats = {"headings": 0, "figures": 0, "tables": 0, "paragraphs": 0}
    pending_caption: str | None = None

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            index += 1
            continue

        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            title = stripped[level:].strip()
            if level == 1 and (heading_count > 0 or break_before_first_heading):
                add_page_break(container)
            add_heading(container, title, min(level, 3))
            heading_count += 1
            stats["headings"] += 1
            index += 1
            continue

        image_match = IMAGE_PATTERN.match(stripped)
        if image_match:
            add_figure(container, image_match.group(1).strip(), image_match.group(2).strip())
            stats["figures"] += 1
            index += 1
            continue

        if is_table_caption(lines, index):
            pending_caption = CAPTION_PATTERN.match(stripped).group(1).strip()
            index += 1
            continue

        if TABLE_ROW_PATTERN.match(stripped):
            rows, next_index = parse_table(lines, index)
            caption = pending_caption or "表"
            add_table(container, caption, rows)
            pending_caption = None
            stats["tables"] += 1
            index = next_index
            continue

        block: list[str] = []
        while index < len(lines):
            candidate = lines[index].strip()
            if not candidate:
                break
            if candidate.startswith("#") or IMAGE_PATTERN.match(candidate) or TABLE_ROW_PATTERN.match(candidate):
                break
            if is_table_caption(lines, index):
                break
            block.append(candidate)
            index += 1
        add_body_paragraph(container, "".join(block).replace("**", ""), registry)
        stats["paragraphs"] += 1

    return stats


def add_cover(document: Document, frontmatter: dict) -> None:
    cover = frontmatter["cover"]
    for _ in range(2):
        spacer = document.add_paragraph()
        clear_indent(spacer)

    school = document.add_paragraph()
    school.alignment = WD_ALIGN_PARAGRAPH.CENTER
    clear_indent(school)
    run = school.add_run(cover["school"])
    set_run(run, east_asia=HEI, size=18.0, bold=True)

    category = document.add_paragraph()
    category.alignment = WD_ALIGN_PARAGRAPH.CENTER
    clear_indent(category)
    category.paragraph_format.space_before = Pt(6)
    run = category.add_run(cover["category"])
    set_run(run, east_asia=HEI, size=SIZE_CHAPTER, bold=True)

    for _ in range(3):
        spacer = document.add_paragraph()
        clear_indent(spacer)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    clear_indent(title)
    title.paragraph_format.space_after = Pt(12)
    run = title.add_run(frontmatter["title_zh"])
    set_run(run, east_asia=HEI, size=SIZE_TITLE, bold=True)

    for _ in range(3):
        spacer = document.add_paragraph()
        clear_indent(spacer)

    fields = [
        ("学院", cover["college"]),
        ("专业", cover["major"]),
        ("年级班别", cover["grade_class"]),
        ("学号", cover["student_id"]),
        ("姓名", cover["student_name"]),
        ("指导教师", cover["advisor"]),
    ]
    table = document.add_table(rows=len(fields), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)
    for element in table._tbl.tblPr.find(qn("w:tblBorders")):
        element.set(qn("w:val"), "none")
        element.set(qn("w:sz"), "0")
    for row_index, (label, value) in enumerate(fields):
        label_cell = table.cell(row_index, 0)
        value_cell = table.cell(row_index, 1)
        for cell, text, bold in ((label_cell, label, True), (value_cell, value, False)):
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.line_spacing = 1.5
            paragraph.paragraph_format.space_before = Pt(4)
            paragraph.paragraph_format.space_after = Pt(4)
            clear_indent(paragraph)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if bold else WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(text)
            set_run(run, east_asia=HEI if bold else CN, size=SIZE_FOUR, bold=bold)
        set_cell_borders(value_cell, bottom="6")

    for _ in range(3):
        spacer = document.add_paragraph()
        clear_indent(spacer)

    date = document.add_paragraph()
    date.alignment = WD_ALIGN_PARAGRAPH.CENTER
    clear_indent(date)
    run = date.add_run(cover["date"])
    set_run(run, size=SIZE_BODY)


def add_abstract_page(document: Document, title: str, body_text: str, keywords: list[str],
                      registry: CitationRegistry, *, english: bool = False) -> None:
    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    clear_indent(heading)
    heading.paragraph_format.space_after = Pt(12)
    run = heading.add_run(title)
    if english:
        set_run(run, east_asia=TNR, ascii_font=TNR, size=SIZE_CHAPTER, bold=True)
    else:
        set_run(run, east_asia=HEI, size=SIZE_CHAPTER, bold=True)

    body = body_text.split("\n", 1)[1] if body_text.startswith("#") else body_text
    for block in [item.strip() for item in body.split("\n\n") if item.strip()]:
        add_body_paragraph(document, block.replace("\n", ""), registry, chinese=not english)

    spacer = document.add_paragraph()
    clear_indent(spacer)

    keyword_paragraph = document.add_paragraph()
    keyword_paragraph.paragraph_format.line_spacing = 1.5
    clear_indent(keyword_paragraph)
    if english:
        label = keyword_paragraph.add_run("Key words：")
        set_run(label, east_asia=TNR, ascii_font=TNR, size=SIZE_FOUR, bold=True)
        value = keyword_paragraph.add_run(", ".join(keywords))
        set_run(value, east_asia=TNR, ascii_font=TNR, size=SIZE_BODY)
    else:
        label = keyword_paragraph.add_run("关键词：")
        set_run(label, east_asia=HEI, size=SIZE_FOUR, bold=True)
        value = keyword_paragraph.add_run("，".join(keywords))
        set_run(value, size=SIZE_BODY)


def add_toc(document: Document) -> None:
    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    clear_indent(heading)
    heading.paragraph_format.space_after = Pt(12)
    run = heading.add_run("目录")
    set_run(run, east_asia=HEI, size=SIZE_CHAPTER, bold=True)

    paragraph = document.add_paragraph()
    clear_indent(paragraph)
    paragraph.paragraph_format.line_spacing = 1.5
    run = add_field(paragraph, 'TOC \\o "1-3" \\h \\z \\u', "目录在更新域后生成")
    set_run(run, size=SIZE_BODY)


def add_references(document: Document, registry: CitationRegistry) -> None:
    add_page_break(document)
    add_heading(document, "参考文献", 1)
    for number, entry in registry.ordered_entries():
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.line_spacing = 1.5
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        set_hanging_indent(paragraph, 420)
        citation = entry["gbt"].rstrip()
        if citation.endswith("."):
            # 手册 p.19：每一参考文献条目的最后均以全角“．”结束
            citation = citation[:-1] + "．"
        run = paragraph.add_run(f"[{number}] {citation}")
        set_run(run)


def enable_update_fields(document: Document) -> None:
    settings = document.settings.element
    update = settings.find(qn("w:updateFields"))
    if update is None:
        update = OxmlElement("w:updateFields")
        settings.append(update)
    update.set(qn("w:val"), "true")


def add_page_number_footer(section) -> None:
    section.footer.is_linked_to_previous = False
    paragraph = section.footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    clear_indent(paragraph)
    run = add_field(paragraph, "PAGE", "1")
    set_run(run, east_asia=TNR, ascii_font=TNR, size=SIZE_SMALL_FIVE)


def set_page_number_start(section, start: int) -> None:
    sect_pr = section._sectPr
    pg_num_type = sect_pr.find(qn("w:pgNumType"))
    if pg_num_type is None:
        pg_num_type = OxmlElement("w:pgNumType")
        sect_pr.append(pg_num_type)
    pg_num_type.set(qn("w:start"), str(start))


def clear_footer(section) -> None:
    section.footer.is_linked_to_previous = False
    paragraph = section.footer.paragraphs[0]
    clear_indent(paragraph)
    for run in list(paragraph.runs):
        run._element.getparent().remove(run._element)


def main() -> int:
    frontmatter = json.loads((PAPER_DIR / "frontmatter.json").read_text(encoding="utf-8"))
    references = json.loads(REFS_PATH.read_text(encoding="utf-8"))
    registry = CitationRegistry(references["entries"])

    document = Document()
    configure_styles(document)
    core = document.core_properties
    core.title = frontmatter["title_zh"]
    core.subject = "专项设计"
    core.comments = "由 doc/tools/build_docx.py 生成"

    cover_section = document.sections[0]
    configure_page(cover_section)
    clear_footer(cover_section)
    add_cover(document, frontmatter)

    front_section = document.add_section(WD_SECTION.NEW_PAGE)
    configure_page(front_section)
    clear_footer(front_section)

    abstract_zh = (PAPER_DIR / "abstract_zh.md").read_text(encoding="utf-8")
    add_abstract_page(document, "设计总说明", abstract_zh, frontmatter["keywords_zh"], registry)
    add_page_break(document)
    abstract_en = (PAPER_DIR / "abstract_en.md").read_text(encoding="utf-8")
    add_abstract_page(document, "Abstract", abstract_en, frontmatter["keywords_en"], registry, english=True)
    add_page_break(document)
    add_toc(document)

    body_section = document.add_section(WD_SECTION.NEW_PAGE)
    configure_page(body_section)
    add_page_number_footer(body_section)
    set_page_number_start(body_section, 1)

    stats = {"chapters": {}, "tail": {}}
    for position, name in enumerate(CHAPTER_FILES):
        text = (PAPER_DIR / name).read_text(encoding="utf-8")
        stats["chapters"][name] = render_markdown(
            document, text, registry, break_before_first_heading=position > 0
        )

    add_references(document, registry)

    for name in TAIL_FILES:
        text = (PAPER_DIR / name).read_text(encoding="utf-8")
        stats["tail"][name] = render_markdown(
            document, text, registry, break_before_first_heading=True
        )

    enable_update_fields(document)

    document.save(OUTPUT_PATH)

    report = {
        "output": str(OUTPUT_PATH),
        "citations_total": registry.occurrences,
        "references_used": len(registry.numbers),
        "references_total": len(registry.entries),
        "unused_reference_keys": registry.unused_keys(),
        "missing_reference_keys": sorted(registry.missing),
        "blocks": stats,
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if registry.missing:
        print("引用了未登记的文献 key", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
