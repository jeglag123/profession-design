"""生成论文插图（PNG）与对应源数据（JSON）。

用法（在 code 目录下）：
    python ../doc/tools/make_figures.py

依赖 matplotlib 与系统中文字体（Microsoft YaHei 或 SimHei）。
插图数据全部来自 out/result.json 与 out/evaluation.json，不含手工填写数值。
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

CODE_ROOT = Path(__file__).resolve().parents[2] / "code"
FIG_DIR = CODE_ROOT.parent / "doc" / "assets" / "figs"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 160
plt.rcParams["savefig.dpi"] = 160
plt.rcParams["font.size"] = 10

INK = "#1f2937"
BLUE = "#2563eb"
BLUE_LIGHT = "#dbeafe"
GREEN = "#059669"
AMBER = "#d97706"
GREY = "#e5e7eb"


def load(name: str) -> dict:
    return json.loads((CODE_ROOT / "out" / name).read_text(encoding="utf-8"))


def box(ax, x, y, w, h, text, face=BLUE_LIGHT, edge=BLUE, size=9, weight="normal"):
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.012,rounding_size=0.02",
            linewidth=1.1,
            facecolor=face,
            edgecolor=edge,
        )
    )
    ax.text(
        x + w / 2,
        y + h / 2,
        text,
        ha="center",
        va="center",
        fontsize=size,
        color=INK,
        fontweight=weight,
        linespacing=1.5,
    )


def arrow(ax, start, end, style="-|>", color=INK, rad=0.0):
    ax.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle=style,
            mutation_scale=11,
            linewidth=1.0,
            color=color,
            connectionstyle=f"arc3,rad={rad}",
        )
    )


def new_canvas(width=8.6, height=4.6):
    fig, ax = plt.subplots(figsize=(width, height))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    return fig, ax


def figure_architecture():
    fig, ax = new_canvas(8.6, 5.0)
    layers = [
        (0.06, "数据源层", ["Crossref JSON", "OpenAlex JSON", "arXiv Atom", "CSV / BibTeX"]),
        (0.30, "接入与归一化层", ["格式识别", "字段映射", "标识符归一", "题名分词", "作者名解析", "完整度评分"]),
        (0.54, "判定层", ["质量门", "候选对阻塞", "记录对判定", "并查集分组"]),
        (0.78, "输出层", ["字段级合并", "JSON / CSV / Markdown", "Web 界面与导出"]),
    ]
    for y, title, items in layers:
        ax.add_patch(
            FancyBboxPatch(
                (0.03, y - 0.02),
                0.94,
                0.19,
                boxstyle="round,pad=0.01,rounding_size=0.02",
                linewidth=0.9,
                facecolor="#f8fafc",
                edgecolor="#cbd5f5",
            )
        )
        ax.text(0.05, y + 0.145, title, fontsize=9.5, color=BLUE, fontweight="bold", va="center")
        count = len(items)
        width = 0.86 / count
        for index, item in enumerate(items):
            box(
                ax,
                0.05 + index * width,
                y,
                width - 0.02,
                0.09,
                item,
                face="#ffffff",
                edge="#94a3b8",
                size=8.5,
            )
    for y in (0.26, 0.50, 0.74):
        arrow(ax, (0.5, y - 0.02), (0.5, y + 0.02), color="#64748b")
    ax.text(0.5, 0.975, "LitMerge 分层结构", ha="center", fontsize=11, fontweight="bold", color=INK)
    fig.savefig(FIG_DIR / "fig_architecture.png", bbox_inches="tight")
    plt.close(fig)


def figure_pipeline():
    fig, ax = new_canvas(8.6, 3.4)
    labels = ["读取来源文件", "格式识别与解析", "字段归一化", "质量门", "保守去重", "字段合并"]
    width, gap, start = 0.13, 0.03, 0.035
    centers = [start + index * (width + gap) + width / 2 for index in range(len(labels))]
    for index, label in enumerate(labels):
        x = start + index * (width + gap)
        box(ax, x, 0.60, width, 0.15, label, size=9)
        if index < len(labels) - 1:
            arrow(
                ax,
                (x + width, 0.675),
                (x + width + gap, 0.675),
                color="#64748b",
            )
    outcomes = [
        (3, "过滤记录\n（原因与证据）", "#fef3c7", AMBER),
        (4, "疑似重复组\n（人工确认）", "#fef3c7", AMBER),
        (5, "统一记录\n与报告", "#dcfce7", GREEN),
    ]
    for index, text, face, edge in outcomes:
        center = centers[index]
        box(ax, center - 0.062, 0.24, 0.124, 0.14, text, face=face, edge=edge, size=8.5)
        arrow(ax, (center, 0.60), (center, 0.38), color=edge)
    ax.text(0.5, 0.90, "处理流水线", ha="center", fontsize=11, fontweight="bold", color=INK)
    ax.text(
        0.5,
        0.10,
        "每个环节都产出可回溯的判定对象：过滤决定、记录对决定、分组与合并记录",
        ha="center",
        fontsize=8.5,
        color="#475569",
    )
    fig.savefig(FIG_DIR / "fig_pipeline.png", bbox_inches="tight")
    plt.close(fig)


def figure_decision():
    fig, ax = new_canvas(8.6, 5.4)
    ax.text(0.5, 0.965, "记录对判定流程", ha="center", fontsize=11, fontweight="bold", color=INK)
    box(ax, 0.36, 0.86, 0.28, 0.08, "候选记录对", size=9)
    box(ax, 0.30, 0.72, 0.40, 0.09, "标识符一致？\nDOI 相同 / arXiv ID 相同 / arXiv–DOI 互指", size=8.5)
    arrow(ax, (0.5, 0.86), (0.5, 0.81))
    box(ax, 0.05, 0.56, 0.26, 0.10, "数字标记冲突或题名差异过大\n且无共同作者 → 疑似", face="#fef3c7", edge=AMBER, size=8)
    box(ax, 0.69, 0.56, 0.26, 0.10, "证据充分 → 自动合并\n（doi_exact / arxiv_exact）", face="#dcfce7", edge=GREEN, size=8)
    arrow(ax, (0.42, 0.72), (0.18, 0.66), color=AMBER)
    arrow(ax, (0.58, 0.72), (0.82, 0.66), color=GREEN)
    box(ax, 0.30, 0.42, 0.40, 0.09, "题名归一化后完全一致？", size=8.5)
    arrow(ax, (0.5, 0.72), (0.5, 0.51), color="#64748b")
    box(ax, 0.05, 0.26, 0.26, 0.10, "数字冲突 / DOI 冲突 /\n年份差超限 / 无作者证据 → 疑似", face="#fef3c7", edge=AMBER, size=8)
    box(ax, 0.69, 0.26, 0.26, 0.10, "存在共同作者且年份差在阈值内\n→ 自动合并（title_year_author）", face="#dcfce7", edge=GREEN, size=8)
    arrow(ax, (0.42, 0.42), (0.18, 0.36), color=AMBER)
    arrow(ax, (0.58, 0.42), (0.82, 0.36), color=GREEN)
    box(ax, 0.30, 0.14, 0.40, 0.08, "题名高度相似（阈值内）？", size=8.5)
    arrow(ax, (0.5, 0.42), (0.5, 0.22), color="#64748b")
    box(ax, 0.05, 0.02, 0.26, 0.08, "疑似（title_similar）", face="#fef3c7", edge=AMBER, size=8)
    box(ax, 0.69, 0.02, 0.26, 0.08, "不相关（no_match）", face=GREY, edge="#94a3b8", size=8)
    arrow(ax, (0.42, 0.14), (0.18, 0.10), color=AMBER)
    arrow(ax, (0.58, 0.14), (0.82, 0.10), color="#64748b")
    fig.savefig(FIG_DIR / "fig_decision.png", bbox_inches="tight")
    plt.close(fig)


def figure_sources(result: dict):
    stats = result["stats"]
    sources = stats["by_source"]
    reasons = stats["filter_reasons"]
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.2))
    names = list(sources)
    values = [sources[name] for name in names]
    axes[0].barh(names, values, color=BLUE, height=0.55)
    axes[0].set_title("来源记录分布", fontsize=10)
    axes[0].set_xlabel("记录数")
    for index, value in enumerate(values):
        axes[0].text(value + 0.6, index, str(value), va="center", fontsize=9)
    axes[0].set_xlim(0, max(values) * 1.18)
    axes[0].spines[["top", "right"]].set_visible(False)

    reason_names = list(reasons)
    reason_values = [reasons[name] for name in reason_names]
    axes[1].barh(reason_names, reason_values, color=AMBER, height=0.5)
    axes[1].set_title("质量门过滤原因", fontsize=10)
    axes[1].set_xlabel("记录数")
    for index, value in enumerate(reason_values):
        axes[1].text(value + 0.05, index, str(value), va="center", fontsize=9)
    axes[1].set_xlim(0, max(reason_values) * 1.3)
    axes[1].set_xticks(range(0, int(max(reason_values)) + 2))
    axes[1].spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_sources.png", bbox_inches="tight")
    plt.close(fig)


def figure_rules(result: dict):
    rules = result["stats"]["pair_rules"]
    names = list(rules)
    values = [rules[name] for name in names]
    colors = [GREEN if name in {"doi_exact", "arxiv_exact", "title_year_author"} else AMBER for name in names]
    fig, ax = plt.subplots(figsize=(8.6, 3.0))
    bars = ax.bar(names, values, color=colors, width=0.55)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.8, str(value), ha="center", fontsize=9)
    ax.set_ylabel("记录对数量")
    ax.set_title("记录对判定规则命中（绿色为自动合并，橙色为疑似）", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_ylim(0, max(values) * 1.2)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_rules.png", bbox_inches="tight")
    plt.close(fig)


def figure_reduction(result: dict):
    stats = result["stats"]
    stages = ["输入记录", "质量门保留", "输出统一记录"]
    values = [stats["input_records"], stats["kept_records"], stats["output_records"]]
    fig, ax = plt.subplots(figsize=(8.6, 3.0))
    bars = ax.bar(stages, values, color=[BLUE, "#60a5fa", GREEN], width=0.5)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 2, str(value), ha="center", fontsize=9)
    ax.set_ylabel("记录数")
    ax.set_title("记录数变化", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_ylim(0, max(values) * 1.18)
    ax.annotate(
        f"压缩比 {stats['reduction_ratio'] * 100:.2f}%",
        xy=(2, values[2]),
        xytext=(1.35, values[0] * 0.72),
        fontsize=9,
        color="#475569",
        arrowprops={"arrowstyle": "->", "color": "#94a3b8", "lw": 0.9},
    )
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_reduction.png", bbox_inches="tight")
    plt.close(fig)


def figure_sensitivity(evaluation: dict):
    rows = evaluation["sensitivity"]
    gaps = sorted({row["max_year_gap"] for row in rows})
    merge_pairs = [next(row["merge_pairs"] for row in rows if row["max_year_gap"] == gap) for gap in gaps]
    suspect_pairs = [next(row["suspect_pairs"] for row in rows if row["max_year_gap"] == gap) for gap in gaps]
    fig, ax = plt.subplots(figsize=(8.6, 3.0))
    width = 0.32
    positions = range(len(gaps))
    ax.bar([p - width / 2 for p in positions], merge_pairs, width=width, color=GREEN, label="合并记录对")
    ax.bar([p + width / 2 for p in positions], suspect_pairs, width=width, color=AMBER, label="疑似记录对")
    for index, value in enumerate(merge_pairs):
        ax.text(index - width / 2, value + 0.6, str(value), ha="center", fontsize=9)
    for index, value in enumerate(suspect_pairs):
        ax.text(index + width / 2, value + 0.6, str(value), ha="center", fontsize=9)
    ax.set_xticks(list(positions))
    ax.set_xticklabels([f"年份差 ≤ {gap}" for gap in gaps])
    ax.set_ylabel("记录对数量")
    ax.set_title("允许年份差对记录对判定的影响（题名相似度阈值不改变结果）", fontsize=10)
    ax.legend(frameon=False, fontsize=9)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_ylim(0, max(merge_pairs) * 1.2)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_sensitivity.png", bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    result = load("result.json")
    evaluation = load("evaluation.json")
    figure_architecture()
    figure_pipeline()
    figure_decision()
    figure_sources(result)
    figure_rules(result)
    figure_reduction(result)
    figure_sensitivity(evaluation)

    data = {
        "by_source": result["stats"]["by_source"],
        "filter_reasons": result["stats"]["filter_reasons"],
        "pair_rules": result["stats"]["pair_rules"],
        "reduction": {
            "input_records": result["stats"]["input_records"],
            "kept_records": result["stats"]["kept_records"],
            "output_records": result["stats"]["output_records"],
            "reduction_ratio": result["stats"]["reduction_ratio"],
        },
        "sensitivity": evaluation["sensitivity"],
    }
    (FIG_DIR / "figure_data.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("figures written to", FIG_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
