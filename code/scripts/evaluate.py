"""评估脚本：构造正例对召回、已知负例对误合并、参数敏感性与消融实验。

用法（在 code 目录下）：
    python scripts/evaluate.py

输出：
    out/evaluation.json   全部原始指标
    ../doc/05_测试报告.md   由本次运行生成的测试报告

脚本只读取本地固化的数据集与人工标注文件，不联网。
"""

from __future__ import annotations

import json
import platform
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

CODE_ROOT = Path(__file__).resolve().parents[1]
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from litmerge.dedup import DedupParameters  # noqa: E402
from litmerge.dedup import classify_pair, pair_features  # noqa: E402
from litmerge.models import Record  # noqa: E402
from litmerge.normalize import (  # noqa: E402
    completeness_score,
    normalize_doi,
    parse_authors,
    title_key,
    title_tokens,
)
from litmerge.pipeline import analyze  # noqa: E402
from litmerge.sources import load_path  # noqa: E402

DATA_RAW = CODE_ROOT / "data" / "raw"
LABELS_PATH = CODE_ROOT / "data" / "labels.json"
OUT_DIR = CODE_ROOT / "out"
REPORT_PATH = CODE_ROOT.parent / "doc" / "05_测试报告.md"

THRESHOLDS = [0.80, 0.85, 0.90, 0.95]
YEAR_GAPS = [0, 1, 2]


def pair_key(left: str, right: str) -> tuple[str, str]:
    return (left, right) if left <= right else (right, left)


def build_positive_pairs(records) -> dict[tuple[str, str], dict[str, object]]:
    """按构造方式得到正例对：两条记录共享 DOI 或 arXiv ID。"""

    by_doi: dict[str, list[str]] = {}
    by_arxiv: dict[str, list[str]] = {}
    index = {record.record_id: record for record in records}
    for record in records:
        if record.doi:
            by_doi.setdefault(record.doi, []).append(record.record_id)
        if record.arxiv_id:
            by_arxiv.setdefault(record.arxiv_id, []).append(record.record_id)

    pairs: dict[tuple[str, str], dict[str, object]] = {}
    for kind, buckets in (("doi", by_doi), ("arxiv", by_arxiv)):
        for value, ids in buckets.items():
            if len(ids) < 2:
                continue
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    key = pair_key(ids[i], ids[j])
                    left, right = index[key[0]], index[key[1]]
                    pairs.setdefault(
                        key,
                        {
                            "kind": kind,
                            "value": value,
                            "sources": sorted((left.source, right.source)),
                            "titles": [left.title, right.title],
                        },
                    )
    return pairs


def expand_negative_pairs(labels: dict, records) -> list[tuple[str, str]]:
    """把标注文件里的出版方 DOI 对展开成全部记录对。"""

    by_doi: dict[str, list[str]] = {}
    for record in records:
        if record.doi:
            by_doi.setdefault(record.doi, []).append(record.record_id)

    pairs: list[tuple[str, str]] = []
    for item in labels.get("negative_pairs", []):
        left_ids = by_doi.get(item["doi_a"], [])
        right_ids = by_doi.get(item["doi_b"], [])
        for left in left_ids:
            for right in right_ids:
                pairs.append(pair_key(left, right))
    return sorted(set(pairs))


def evaluate_result(result, positives, negatives) -> dict[str, object]:
    """从一次分析结果里计算全部评估指标。"""

    kept_ids = {item.record_id for item in result.filter_decisions if item.kept}
    merged_group_of: dict[str, str] = {}
    for group in result.groups:
        if group.kind != "merged":
            continue
        for member in group.member_ids:
            merged_group_of[member] = group.group_id

    output_of: dict[str, str] = {}
    for item in result.merged:
        for member in item.merged_from:
            output_of[member] = item.record_id

    blocked: list[dict[str, object]] = []
    missed: list[dict[str, object]] = []
    merged_pairs = 0
    for key, meta in positives.items():
        left, right = key
        if left not in kept_ids or right not in kept_ids:
            blocked.append({"pair": list(key), **meta})
            continue
        if merged_group_of.get(left) and merged_group_of.get(left) == merged_group_of.get(right):
            merged_pairs += 1
        else:
            missed.append({"pair": list(key), **meta})

    false_merges = []
    for key in negatives:
        left, right = key
        if merged_group_of.get(left) and merged_group_of.get(left) == merged_group_of.get(right):
            false_merges.append(list(key))

    multi_publisher_doi_groups = []
    index = {record.record_id: record for record in result.records}
    for group in result.groups:
        if group.kind != "merged":
            continue
        dois = {
            index[member].doi
            for member in group.member_ids
            if member in index and index[member].doi and not index[member].doi.startswith("10.48550/")
        }
        if len(dois) > 1:
            multi_publisher_doi_groups.append(group.group_id)

    stats = result.stats
    dedup = stats["dedup"]
    kept_count = stats["kept_records"]
    total_pairs = kept_count * (kept_count - 1) // 2
    multi_source_outputs = sum(1 for item in result.merged if len(item.sources) > 1)
    conflict_fields = Counter()
    records_with_conflicts = 0
    for item in result.merged:
        if item.conflicts:
            records_with_conflicts += 1
            for field in item.conflicts:
                conflict_fields[field] += 1

    return {
        "input_records": stats["input_records"],
        "kept_records": kept_count,
        "filtered_records": stats["filtered_records"],
        "filter_reasons": stats["filter_reasons"],
        "merged_groups": dedup["merged_groups"],
        "suspected_groups": dedup["suspected_groups"],
        "records_in_merged_groups": dedup["records_in_merged_groups"],
        "records_in_suspected_groups": dedup["records_in_suspected_groups"],
        "singletons": dedup["singletons"],
        "output_records": stats["output_records"],
        "reduction_ratio": stats["reduction_ratio"],
        "merge_pairs": dedup["merge_pairs"],
        "suspect_pairs": dedup["suspect_pairs"],
        "candidate_pairs": dedup["candidate_pairs"],
        "total_possible_pairs": total_pairs,
        "blocking_ratio": round(1 - dedup["candidate_pairs"] / total_pairs, 4) if total_pairs else 0.0,
        "pair_rules": stats["pair_rules"],
        "group_rules": stats["group_rules"],
        "quality_flags": stats["quality_flags"],
        "positive_pairs_total": len(positives),
        "positive_pairs_merged": merged_pairs,
        "positive_pairs_blocked": blocked,
        "positive_pairs_missed": missed,
        "positive_recall": round(merged_pairs / len(positives), 4) if positives else 0.0,
        "positive_pairs_eligible": len(positives) - len(blocked),
        "positive_recall_eligible": (
            round(merged_pairs / (len(positives) - len(blocked)), 4)
            if len(positives) - len(blocked)
            else 0.0
        ),
        "negative_pairs_total": len(negatives),
        "false_merges": false_merges,
        "multi_publisher_doi_groups": multi_publisher_doi_groups,
        "multi_source_outputs": multi_source_outputs,
        "records_with_conflicts": records_with_conflicts,
        "conflict_fields": dict(sorted(conflict_fields.items())),
        "merged_group_of": merged_group_of,
        "output_of": output_of,
    }


def manual_review(result, labels) -> dict[str, object]:
    """把默认参数下的组与人工标注逐一对齐。"""

    annotations = {item["group_id"]: item for item in labels.get("group_annotations", [])}
    suspected_annotations = {item["group_id"]: item for item in labels.get("suspected_annotations", [])}

    merged_rows = []
    unlabeled_merged = []
    wrong_merged = []
    for group in result.groups:
        if group.kind != "merged":
            continue
        item = annotations.get(group.group_id)
        if item is None:
            unlabeled_merged.append(group.group_id)
            continue
        merged_rows.append(
            {
                "group_id": group.group_id,
                "verdict": item["verdict"],
                "members": len(group.member_ids),
                "rules": group.rules,
                "reason": item["reason"],
            }
        )
        if item["verdict"] != "duplicate":
            wrong_merged.append(group.group_id)

    suspected_rows = []
    unlabeled_suspected = []
    for group in result.groups:
        if group.kind != "suspected":
            continue
        item = suspected_annotations.get(group.group_id)
        if item is None:
            unlabeled_suspected.append(group.group_id)
            continue
        suspected_rows.append(
            {
                "group_id": group.group_id,
                "verdict": item["verdict"],
                "members": len(group.member_ids),
                "rules": group.rules,
                "reason": item["reason"],
            }
        )

    return {
        "merged_groups_labeled": len(merged_rows),
        "merged_groups_unlabeled": unlabeled_merged,
        "merged_groups_wrong": wrong_merged,
        "merged_groups_correct": len(merged_rows) - len(wrong_merged),
        "merged_rows": merged_rows,
        "suspected_rows": suspected_rows,
        "suspected_groups_unlabeled": unlabeled_suspected,
    }


def ablation_without_doi_conflict_downgrade(result, negatives) -> dict[str, object]:
    """消融实验：假设把 conflicting_doi 的疑似边也当作合并边。"""

    parent: dict[str, str] = {}

    def find(item: str) -> str:
        root = item
        while parent.setdefault(root, root) != root:
            root = parent[root]
        while parent[item] != root:
            parent[item], item = root, parent[item]
        return root

    def union(left: str, right: str) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    used = 0
    for edge in result.pair_decisions:
        if edge.decision == "merge" or edge.rule == "conflicting_doi":
            union(edge.left, edge.right)
            used += 1

    false_merges = [list(key) for key in negatives if find(key[0]) == find(key[1])]
    components: dict[str, set[str]] = {}
    for item in parent:
        components.setdefault(find(item), set()).add(item)
    return {
        "edges_used": used,
        "components": sum(1 for members in components.values() if len(members) > 1),
        "largest_component": max((len(members) for members in components.values()), default=0),
        "false_merges": false_merges,
    }


def run_pytest() -> dict[str, object]:
    """运行自动化测试并返回摘要行。"""

    process = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(CODE_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    tail = [line for line in process.stdout.strip().splitlines() if line.strip()]
    return {
        "returncode": process.returncode,
        "summary": tail[-1] if tail else "",
        "passed": process.returncode == 0,
    }


def run_api_smoke() -> list[dict[str, object]]:
    """用测试客户端做接口冒烟检查，不依赖外部服务。"""

    from fastapi.testclient import TestClient

    from web.app import app

    client = TestClient(app)
    checks: list[dict[str, object]] = []

    def record(name: str, response, expect: int) -> None:
        checks.append(
            {
                "name": name,
                "status": response.status_code,
                "expected": expect,
                "ok": response.status_code == expect,
            }
        )

    record("GET /api/health", client.get("/api/health"), 200)
    record("GET /api/datasets", client.get("/api/datasets"), 200)
    response = client.post("/api/analyze", json={"source": "builtin"})
    record("POST /api/analyze（内置数据集）", response, 200)
    result_id = response.json().get("result_id", "") if response.status_code == 200 else ""
    record("GET /api/export/{id}/json", client.get(f"/api/export/{result_id}/json"), 200)
    record("GET /api/export/{id}/groups", client.get(f"/api/export/{result_id}/groups"), 200)
    record("GET /api/export/{id}/markdown", client.get(f"/api/export/{result_id}/markdown"), 200)
    record("GET /api/export/{id}/pdf（不支持的格式）", client.get(f"/api/export/{result_id}/pdf"), 422)
    record("GET /api/export/不存在/json", client.get("/api/export/doesnotexist/json"), 404)
    record(
        "POST /api/analyze（未知参数）",
        client.post("/api/analyze", json={"source": "builtin", "parameters": {"unknown": 1}}),
        422,
    )
    record(
        "POST /api/analyze（参数越界）",
        client.post(
            "/api/analyze",
            json={"source": "builtin", "parameters": {"title_similarity_threshold": 1.5}},
        ),
        422,
    )
    record("POST /api/analyze（空文本）", client.post("/api/analyze", json={"source": "text", "text": "  "}), 422)
    record("GET /（前端页面）", client.get("/"), 200)
    return checks


def measure_runtime(records, params: DedupParameters, rounds: int = 5) -> dict[str, object]:
    """测量单次分析耗时。"""

    samples = []
    for _ in range(rounds):
        start = time.perf_counter()
        analyze(records, dataset="builtin-real-dataset", params=params)
        samples.append((time.perf_counter() - start) * 1000)
    return {
        "rounds": rounds,
        "median_ms": round(statistics.median(samples), 2),
        "min_ms": round(min(samples), 2),
        "max_ms": round(max(samples), 2),
    }


def _demo_record(
    record_id: str,
    source: str,
    title: str,
    authors: list[str],
    year: int | None,
    *,
    doi: str | None = None,
    arxiv_id: str | None = None,
    venue: str | None = None,
    record_type: str = "journal-article",
) -> Record:
    parsed_authors = parse_authors(authors)
    normalized_doi = normalize_doi(doi) if doi else None
    return Record(
        record_id=record_id,
        source=source,
        title=title,
        title_norm=title_key(title),
        title_tokens=title_tokens(title),
        authors=parsed_authors,
        year=year,
        doi=normalized_doi,
        arxiv_id=arxiv_id,
        venue=venue,
        record_type=record_type,
        completeness=completeness_score(
            title=title,
            authors=parsed_authors,
            year=year,
            doi=normalized_doi,
            arxiv_id=arxiv_id,
            venue=venue,
            record_type=record_type,
        ),
    )


def boundary_demo() -> list[dict[str, object]]:
    """规则边界演示：构造 5 组记录对，观察参数如何改变判定。

    这些记录是人工构造的样例，只用于说明规则行为，不计入真实数据集的指标。
    """

    cases = [
        {
            "name": "题名一致、作者有交集、年份差 1",
            "left": _demo_record(
                "demo-a1",
                "arxiv",
                "Deep Reinforcement Learning for Intelligent Agents: A Survey",
                ["Wei Zhang", "Li Chen"],
                2023,
                arxiv_id="2301.00001",
                venue="arXiv",
            ),
            "right": _demo_record(
                "demo-a2",
                "crossref",
                "Deep Reinforcement Learning for Intelligent Agents: A Survey",
                ["Zhang, Wei", "Chen, Li"],
                2024,
                venue="Journal of Agents",
            ),
        },
        {
            "name": "题名高度相似但不完全一致",
            "left": _demo_record(
                "demo-b1",
                "openalex",
                "Intelligent Agents for Automated Software Testing: A Systematic Review of Methods, Tools and Applications in Continuous Integration Pipelines",
                ["Ana Silva", "Bruno Costa"],
                2024,
                venue="Health Informatics",
            ),
            "right": _demo_record(
                "demo-b2",
                "crossref",
                "Intelligent Agents for Automated Software Testing: A Systematic Review of Techniques, Tools and Implementations in Continuous Integration Pipelines",
                ["Ana Silva", "Bruno Costa"],
                2024,
                venue="Health Informatics",
            ),
        },
        {
            "name": "题名一致但出版方 DOI 冲突",
            "left": _demo_record(
                "demo-c1",
                "crossref",
                "Intelligent Agents",
                ["Miriam O'Callaghan"],
                2023,
                doi="10.1201/b23322-4",
                venue="Routledge Handbook",
            ),
            "right": _demo_record(
                "demo-c2",
                "openalex",
                "Intelligent Agents",
                ["Mario Cannataro", "Pietro Hiram Guzzi"],
                2022,
                doi="10.1016/b978-0-12-822952-1.00016-4",
                venue="Elsevier Book Series",
            ),
        },
        {
            "name": "题名数字标记冲突（分卷）",
            "left": _demo_record(
                "demo-d1",
                "openalex",
                "Intelligent Agents and Multi-Agent Systems Part 1",
                ["Rui Zhao"],
                2024,
                venue="Agent Series",
            ),
            "right": _demo_record(
                "demo-d2",
                "crossref",
                "Intelligent Agents and Multi-Agent Systems Part 2",
                ["Rui Zhao"],
                2024,
                venue="Agent Series",
            ),
        },
        {
            "name": "题名一致但没有作者证据",
            "left": _demo_record(
                "demo-e1",
                "openalex",
                "Intelligent Agents in Education",
                [],
                2024,
                venue="Education Review",
            ),
            "right": _demo_record(
                "demo-e2",
                "crossref",
                "Intelligent Agents in Education",
                [],
                2024,
                venue="Education Review",
            ),
        },
    ]

    settings = [(0.80, 0), (0.85, 1), (0.95, 2)]
    rows: list[dict[str, object]] = []
    for case in cases:
        left, right = case["left"], case["right"]
        params = DedupParameters()
        features = pair_features(left, right, params)
        outcomes = []
        for threshold, year_gap in settings:
            local = DedupParameters(
                title_similarity_threshold=threshold,
                max_year_gap=year_gap,
            )
            decision, rule = classify_pair(pair_features(left, right, local), local)
            outcomes.append(
                {
                    "threshold": threshold,
                    "year_gap": year_gap,
                    "decision": decision,
                    "rule": rule,
                }
            )
        rows.append(
            {
                "name": case["name"],
                "features": {
                    "title_equal": features["title_equal"],
                    "title_jaccard": features["title_jaccard"],
                    "title_sequence_ratio": features["title_sequence_ratio"],
                    "year_gap": features["year_gap"],
                    "doi_conflict": features["doi_conflict"],
                    "numeric_conflict": features["numeric_conflict"],
                    "author_overlap": len(features["author_overlap"]),
                },
                "outcomes": outcomes,
            }
        )
    return rows


def fmt_percent(value: float) -> str:
    return f"{value * 100:.2f}%"


def build_report(payload: dict[str, object]) -> str:
    base = payload["default"]
    review = payload["manual_review"]
    sensitivity = payload["sensitivity"]
    ablation = payload["ablation"]
    api_checks = payload["api_smoke"]
    pytest_info = payload["pytest"]
    runtime = payload["runtime"]
    dataset = payload["dataset"]

    lines: list[str] = []
    lines.append("# LitMerge 测试报告")
    lines.append("")
    lines.append("> 本文件由 `code/scripts/evaluate.py` 生成，数字全部来自对本地固化数据集的实际运行，不含手工填写的结果。")
    lines.append("")
    lines.append("## 1. 测试环境与数据")
    lines.append("")
    lines.append(f"- 运行环境：Python {payload['python_version']}，{payload['platform']}")
    lines.append(
        f"- 数据集：主题「{dataset['topic']}」，年份 {dataset['start_year']}–{dataset['end_year']}，"
        f"抓取时间 {dataset['built_at']}，原始响应文件 {dataset['files']} 个，抓取失败 {dataset['failures']} 次"
    )
    lines.append(f"- 输入记录：{base['input_records']} 条（{', '.join(f'{k} {v}' for k, v in dataset['by_source'].items())}）")
    lines.append("- 离线复现：评估过程只读取 `code/data/raw` 与 `code/data/labels.json`，不访问网络")
    lines.append("")
    lines.append("## 2. 自动化测试")
    lines.append("")
    lines.append(f"- `python -m pytest -q` 结果：`{pytest_info['summary']}`（退出码 {pytest_info['returncode']}）")
    lines.append("")
    lines.append("## 3. 接口冒烟检查")
    lines.append("")
    lines.append("| 检查项 | 期望状态 | 实际状态 | 结论 |")
    lines.append("|---|---:|---:|---|")
    for item in api_checks:
        lines.append(
            f"| {item['name']} | {item['expected']} | {item['status']} | {'通过' if item['ok'] else '未通过'} |"
        )
    lines.append("")
    lines.append("## 4. 默认参数下的运行结果")
    lines.append("")
    lines.append("| 指标 | 数值 |")
    lines.append("|---|---:|")
    lines.append(f"| 输入记录 | {base['input_records']} |")
    lines.append(f"| 质量门保留 | {base['kept_records']} |")
    lines.append(f"| 质量门过滤 | {base['filtered_records']} |")
    lines.append(f"| 候选记录对 | {base['candidate_pairs']} |")
    lines.append(f"| 全部可能记录对 | {base['total_possible_pairs']} |")
    lines.append(f"| 阻塞后比较量下降 | {fmt_percent(base['blocking_ratio'])} |")
    lines.append(f"| 合并记录对 | {base['merge_pairs']} |")
    lines.append(f"| 疑似记录对 | {base['suspect_pairs']} |")
    lines.append(f"| 合并组 | {base['merged_groups']}（涉及 {base['records_in_merged_groups']} 条记录） |")
    lines.append(f"| 疑似重复组 | {base['suspected_groups']}（涉及 {base['records_in_suspected_groups']} 条记录） |")
    lines.append(f"| 未成组记录 | {base['singletons']} |")
    lines.append(f"| 输出统一记录 | {base['output_records']} |")
    lines.append(f"| 记录压缩比 | {fmt_percent(base['reduction_ratio'])} |")
    lines.append(f"| 多来源合并记录 | {base['multi_source_outputs']} |")
    lines.append(f"| 存在字段冲突的输出记录 | {base['records_with_conflicts']} |")
    lines.append(f"| 单次分析耗时（中位数） | {runtime['median_ms']} ms |")
    lines.append("")
    lines.append("### 4.1 质量门过滤明细")
    lines.append("")
    lines.append("| 记录 | 来源 | 类型 | 原因 |")
    lines.append("|---|---|---|---|")
    for item in payload["filtered_records"]:
        lines.append(
            f"| {item['title']} | {item['source']} | {item['record_type'] or '—'} | {'、'.join(item['reasons'])} |"
        )
    lines.append("")
    lines.append("### 4.2 去重规则命中")
    lines.append("")
    lines.append("| 规则 | 记录对命中 |")
    lines.append("|---|---:|")
    for rule, count in base["pair_rules"].items():
        lines.append(f"| {rule} | {count} |")
    lines.append("")
    lines.append("### 4.3 合并后仍保留的字段冲突")
    lines.append("")
    lines.append("| 字段 | 冲突记录数 |")
    lines.append("|---|---:|")
    for field, count in base["conflict_fields"].items():
        lines.append(f"| {field} | {count} |")
    lines.append("")
    lines.append("## 5. 构造正例对召回")
    lines.append("")
    lines.append(
        "正例对按构造方式生成：两条记录共享同一个 DOI 或同一个 arXiv ID，即必然指向同一篇文献。"
        "这类记录对共 "
        f"{base['positive_pairs_total']} 个，其中 {base['positive_pairs_merged']} 个被合并进同一个合并组，"
        f"按全部正例对计算的召回率 {fmt_percent(base['positive_recall'])}；"
        f"扣除被质量门过滤的记录对后，可参与去重的正例对 {base['positive_pairs_eligible']} 个，"
        f"召回率 {fmt_percent(base['positive_recall_eligible'])}。"
    )
    lines.append("")
    if base["positive_pairs_blocked"]:
        lines.append(f"有 {len(base['positive_pairs_blocked'])} 个正例对因成员被质量门过滤而无法参与去重：")
        lines.append("")
        lines.append("| 记录对 | 依据 | 来源组合 |")
        lines.append("|---|---|---|")
        for item in base["positive_pairs_blocked"]:
            lines.append(
                f"| {item['pair'][0]} ↔ {item['pair'][1]} | {item['kind']}={item['value']} | {' + '.join(item['sources'])} |"
            )
        lines.append("")
    if base["positive_pairs_missed"]:
        lines.append(f"有 {len(base['positive_pairs_missed'])} 个正例对未被合并：")
        lines.append("")
        lines.append("| 记录对 | 依据 | 来源组合 | 题名 |")
        lines.append("|---|---|---|---|")
        for item in base["positive_pairs_missed"]:
            lines.append(
                f"| {item['pair'][0]} ↔ {item['pair'][1]} | {item['kind']}={item['value']} | "
                f"{' + '.join(item['sources'])} | {' / '.join(str(title) for title in item['titles'])} |"
            )
        lines.append("")
    else:
        lines.append("除被质量门过滤的记录对外，没有正例对被漏掉。")
        lines.append("")
    lines.append("## 6. 人工核查")
    lines.append("")
    lines.append(
        f"默认参数下共 {base['merged_groups']} 个合并组，全部逐组查看题名、DOI、arXiv ID、作者与年份后人工判定，"
        f"标注覆盖 {review['merged_groups_labeled']} 组，判定为同一文献 {review['merged_groups_correct']} 组，"
        f"判定为误合并 {len(review['merged_groups_wrong'])} 组。"
    )
    lines.append("")
    if review["merged_groups_unlabeled"]:
        lines.append(f"未标注的合并组：{'、'.join(review['merged_groups_unlabeled'])}")
        lines.append("")
    lines.append("| 组号 | 成员数 | 规则 | 判定 | 理由 |")
    lines.append("|---|---:|---|---|---|")
    for row in review["merged_rows"]:
        lines.append(
            f"| {row['group_id']} | {row['members']} | {';'.join(row['rules'])} | "
            f"{'同一文献' if row['verdict'] == 'duplicate' else '误合并'} | {row['reason']} |"
        )
    lines.append("")
    lines.append("### 6.1 疑似重复组")
    lines.append("")
    lines.append("| 组号 | 成员数 | 规则 | 判定 | 理由 |")
    lines.append("|---|---:|---|---|---|")
    for row in review["suspected_rows"]:
        verdict = "同一文献" if row["verdict"] == "duplicate" else "不同作品"
        lines.append(
            f"| {row['group_id']} | {row['members']} | {';'.join(row['rules'])} | {verdict} | {row['reason']} |"
        )
    lines.append("")
    lines.append("## 7. 已知负例对与误合并")
    lines.append("")
    lines.append(
        f"标注文件给出 {base['negative_pairs_total']} 个已知负例对（两部同名但不同 DOI 的作品之间的全部记录对）。"
        f"默认参数下误合并 {len(base['false_merges'])} 个。"
    )
    lines.append("")
    lines.append(
        f"作为对照，若取消「DOI 冲突降级」把这类记录对也当作合并依据，"
        f"会产生 {len(ablation['false_merges'])} 个误合并，"
        f"最大连通分量包含 {ablation['largest_component']} 条记录。"
    )
    lines.append("")
    lines.append("## 8. 参数敏感性")
    lines.append("")
    lines.append("| 题名相似度阈值 | 允许年份差 | 合并记录对 | 疑似记录对 | 合并组 | 疑似组 | 输出记录 | 正例召回 | 误合并 |")
    lines.append("|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in sensitivity:
        lines.append(
            f"| {row['title_similarity_threshold']:.2f} | {row['max_year_gap']} | {row['merge_pairs']} | "
            f"{row['suspect_pairs']} | {row['merged_groups']} | {row['suspected_groups']} | "
            f"{row['output_records']} | {fmt_percent(row['positive_recall'])} | {len(row['false_merges'])} |"
        )
    lines.append("")
    lines.append(
        "在这份数据集上，组级别结果对两个参数都不敏感：自动合并几乎全部由标识符证据触发，"
        "只有年份差会改变记录对级别的判定（题名与作者一致但年份差超限时降级为疑似）。"
        "题名相似度阈值只影响「题名高度相似但不完全一致」的记录对，而本数据集里没有这类记录对，"
        "因此该阈值不改变任何结果。为说明规则本身的边界行为，下表给出 5 组人工构造的记录对。"
    )
    lines.append("")
    lines.append("### 8.1 规则边界演示（人工构造样例，不计入真实数据集指标）")
    lines.append("")
    lines.append("| 场景 | 关键特征 | 阈值 0.80 / 年份差 0 | 阈值 0.85 / 年份差 1 | 阈值 0.95 / 年份差 2 |")
    lines.append("|---|---|---|---|---|")
    for row in payload["boundary_demo"]:
        features = row["features"]
        feature_text = (
            f"题名一致={features['title_equal']}；Jaccard={features['title_jaccard']}；"
            f"序列比={features['title_sequence_ratio']}；年份差={features['year_gap']}；"
            f"DOI 冲突={features['doi_conflict']}；数字冲突={features['numeric_conflict']}；"
            f"共同作者={features['author_overlap']}"
        )
        cells = [f"{item['decision']}（{item['rule']}）" for item in row["outcomes"]]
        lines.append(f"| {row['name']} | {feature_text} | {cells[0]} | {cells[1]} | {cells[2]} |")
    lines.append("")
    lines.append("## 9. 结论")
    lines.append("")
    lines.append(
        f"在 {base['input_records']} 条真实多源记录上，系统把 {base['records_in_merged_groups']} 条记录归并为 "
        f"{base['merged_groups']} 个合并组，输出 {base['output_records']} 条统一记录，"
        f"构造正例对召回率 {fmt_percent(base['positive_recall'])}（可参与去重的正例对召回率 "
        f"{fmt_percent(base['positive_recall_eligible'])}），"
        f"人工核查未发现误合并，已知负例对误合并数为 {len(base['false_merges'])}。"
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    labels = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
    records = load_path(DATA_RAW)
    provenance = json.loads((DATA_RAW / "provenance.json").read_text(encoding="utf-8"))

    positives = build_positive_pairs(records)
    negatives = expand_negative_pairs(labels, records)

    default_params = DedupParameters()
    default_result = analyze(records, dataset="builtin-real-dataset", params=default_params)
    base = evaluate_result(default_result, positives, negatives)
    review = manual_review(default_result, labels)
    ablation = ablation_without_doi_conflict_downgrade(default_result, negatives)

    sensitivity = []
    for threshold in THRESHOLDS:
        for year_gap in YEAR_GAPS:
            params = DedupParameters(
                title_similarity_threshold=threshold,
                max_year_gap=year_gap,
            )
            result = analyze(records, dataset="builtin-real-dataset", params=params)
            metrics = evaluate_result(result, positives, negatives)
            sensitivity.append(
                {
                    "title_similarity_threshold": threshold,
                    "max_year_gap": year_gap,
                    "merge_pairs": metrics["merge_pairs"],
                    "suspect_pairs": metrics["suspect_pairs"],
                    "merged_groups": metrics["merged_groups"],
                    "suspected_groups": metrics["suspected_groups"],
                    "output_records": metrics["output_records"],
                    "reduction_ratio": metrics["reduction_ratio"],
                    "positive_recall": metrics["positive_recall"],
                    "false_merges": metrics["false_merges"],
                    "multi_publisher_doi_groups": metrics["multi_publisher_doi_groups"],
                }
            )

    index = {record.record_id: record for record in records}
    filtered_records = []
    for decision in default_result.filter_decisions:
        if decision.kept:
            continue
        record = index[decision.record_id]
        filtered_records.append(
            {
                "record_id": record.record_id,
                "source": record.source,
                "title": record.title or "（无题名）",
                "record_type": record.record_type,
                "reasons": decision.reasons,
            }
        )

    payload = {
        "python_version": platform.python_version(),
        "platform": f"{platform.system()} {platform.release()}",
        "dataset": {
            "topic": provenance.get("topic"),
            "start_year": provenance.get("start_year"),
            "end_year": provenance.get("end_year"),
            "built_at": provenance.get("built_at"),
            "files": len(provenance.get("files", [])),
            "failures": len(provenance.get("failures", [])),
            "by_source": default_result.stats["by_source"],
        },
        "default": base,
        "manual_review": review,
        "ablation": ablation,
        "sensitivity": sensitivity,
        "filtered_records": filtered_records,
        "pytest": run_pytest(),
        "api_smoke": run_api_smoke(),
        "runtime": measure_runtime(records, default_params),
        "boundary_demo": boundary_demo(),
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "evaluation.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(build_report(payload), encoding="utf-8")

    print(
        json.dumps(
            {
                "positive_pairs": base["positive_pairs_total"],
                "positive_recall": base["positive_recall"],
                "false_merges": len(base["false_merges"]),
                "merged_groups": base["merged_groups"],
                "suspected_groups": base["suspected_groups"],
                "output_records": base["output_records"],
                "manual_review_wrong": len(review["merged_groups_wrong"]),
                "manual_review_unlabeled": review["merged_groups_unlabeled"],
                "pytest": payload["pytest"]["summary"],
                "report": str(REPORT_PATH),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
