"""把目录（TOC1/TOC2/TOC3）样式改成手册要求的字号与字体。

用法（在 LibreOffice 更新目录域之后运行）：
    python doc/tools/patch_toc_styles.py <docx 路径>

手册要求（p.19）：目录中一级标题小四号黑体，其余小四号宋体，题序数字 Times New Roman。
Word 在重排目录时会沿用 toc 1/toc 2/toc 3 三个样式，因此直接改样式即可，
不要逐条改段落，否则下次更新目录会被覆盖。
"""

from __future__ import annotations

import sys

import docx
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

CN = "宋体"
HEI = "黑体"
TNR = "Times New Roman"
SIZE_HALF_POINTS = "24"  # 小四 = 12 pt = 24 半磅


def patch(path: str) -> None:
    document = docx.Document(path)
    styles = document.styles.element
    targets = {"TOC1": HEI, "TOC2": CN, "TOC3": CN}
    for style in styles.findall(qn("w:style")):
        style_id = style.get(qn("w:styleId"))
        if style_id not in targets:
            continue
        east_asia = targets[style_id]
        rpr = style.find(qn("w:rPr"))
        if rpr is None:
            rpr = OxmlElement("w:rPr")
            style.append(rpr)
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.insert(0, rfonts)
        rfonts.set(qn("w:ascii"), TNR)
        rfonts.set(qn("w:hAnsi"), TNR)
        rfonts.set(qn("w:eastAsia"), east_asia)
        rfonts.set(qn("w:cs"), TNR)
        for tag in ("w:sz", "w:szCs"):
            element = rpr.find(qn(tag))
            if element is None:
                element = OxmlElement(tag)
                rpr.append(element)
            element.set(qn("w:val"), SIZE_HALF_POINTS)
        bold = rpr.find(qn("w:b"))
        if bold is None:
            bold = OxmlElement("w:b")
            rpr.append(bold)
        bold.set(qn("w:val"), "0")
        color = rpr.find(qn("w:color"))
        if color is None:
            color = OxmlElement("w:color")
            rpr.append(color)
        color.set(qn("w:val"), "000000")
    document.save(path)
    print("patched toc styles in", path)


if __name__ == "__main__":
    patch(sys.argv[1] if len(sys.argv) > 1 else "/mnt/work/lo_out/paper.docx")
