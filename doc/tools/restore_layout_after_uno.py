"""把 LibreOffice 更新目录域后丢掉的“按行”间距补回 docx。

用法（在 build_docx.py 之后、UNO 刷新目录之后运行）：
    python doc/tools/restore_layout_after_uno.py <build 产出.docx> <UNO 产出.docx>

背景：build_docx.py 用 w:beforeLines / w:afterLines 表示“段前、段后 0.5 行”
（手册 p.18：节、条的段前、段后各设为 0.5 行），但 LibreOffice 在保存 docx 时
只写 w:before / w:after 的缇值并丢掉 *Lines 属性，导致 0.5 行退回 0。
这里按段落文本把 build 产出的按行间距、首行缩进字符数搬回 UNO 产出，
其余（目录、页码域）保持 UNO 写入的结果。
"""

from __future__ import annotations

import difflib
import sys

import docx
from docx.oxml.ns import qn


def _norm(text: str) -> str:
    return text.replace("\u00a0", " ").strip()


def restore(pre_path: str, post_path: str) -> tuple[int, int]:
    pre = docx.Document(pre_path)
    post = docx.Document(post_path)
    pre_ps = pre.paragraphs
    post_ps = post.paragraphs
    a = [_norm(p.text) for p in pre_ps]
    b = [_norm(p.text) for p in post_ps]
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    spacing_count = 0
    indent_count = 0
    for i, j, n in matcher.get_matching_blocks():
        for k in range(n):
            src_ppr = pre_ps[i + k]._p.pPr
            if src_ppr is None:
                continue
            dst_ppr = post_ps[j + k]._p.get_or_add_pPr()
            src_spacing = src_ppr.find(qn("w:spacing"))
            if src_spacing is not None:
                before_lines = src_spacing.get(qn("w:beforeLines"))
                after_lines = src_spacing.get(qn("w:afterLines"))
                if before_lines or after_lines:
                    dst_spacing = dst_ppr.find(qn("w:spacing"))
                    if dst_spacing is None:
                        dst_spacing = dst_ppr.makeelement(qn("w:spacing"), {})
                        dst_ppr.insert(0, dst_spacing)
                    if before_lines:
                        dst_spacing.set(qn("w:beforeLines"), before_lines)
                        dst_spacing.set(qn("w:before"), "0")
                        spacing_count += 1
                    if after_lines:
                        dst_spacing.set(qn("w:afterLines"), after_lines)
                        dst_spacing.set(qn("w:after"), "0")
            src_ind = src_ppr.find(qn("w:ind"))
            if src_ind is not None:
                chars = src_ind.get(qn("w:firstLineChars"))
                if chars and chars != "0":
                    dst_ind = dst_ppr.find(qn("w:ind"))
                    if dst_ind is None:
                        dst_ind = dst_ppr.makeelement(qn("w:ind"), {})
                        dst_ppr.append(dst_ind)
                    dst_ind.set(qn("w:firstLineChars"), chars)
                    indent_count += 1
    post.save(post_path)
    return spacing_count, indent_count


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    n_spacing, n_indent = restore(sys.argv[1], sys.argv[2])
    print(f"restored spacing paragraphs: {n_spacing}, first-line indent: {n_indent}")
