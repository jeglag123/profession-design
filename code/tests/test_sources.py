"""来源适配器测试。"""

from __future__ import annotations

import json

from litmerge.sources import detect_format, parse_text


def _ids(records):
    return [record.source for record in records]


def test_detect_format():
    assert detect_format('{"message": {"items": []}}') == "crossref"
    assert detect_format('{"results": []}') == "openalex"
    assert detect_format("<?xml version='1.0'?><feed></feed>") == "arxiv"
    assert detect_format("@article{key, title={T}}") == "bibtex"
    assert detect_format("title,year\nA,2024") == "csv"


def test_parse_crossref_items():
    payload = {
        "message": {
            "items": [
                {
                    "DOI": "10.1000/XYZ",
                    "title": ["Intelligent Agents: A Survey"],
                    "author": [{"family": "Tang", "given": "Xiaoli"}],
                    "issued": {"date-parts": [[2024, 5, 1]]},
                    "container-title": ["Journal of Testing"],
                    "type": "journal-article",
                    "is-referenced-by-count": 7,
                    "URL": "https://doi.org/10.1000/xyz",
                }
            ]
        }
    }
    records = parse_text(json.dumps(payload), filename="crossref.json")
    assert _ids(records) == ["crossref"]
    record = records[0]
    assert record.doi == "10.1000/xyz"
    assert record.year == 2024
    assert record.venue == "Journal of Testing"
    assert record.citation_count == 7
    assert [author.key for author in record.authors] == ["tang|X"]


def test_parse_openalex_results():
    payload = {
        "results": [
            {
                "id": "https://openalex.org/W1",
                "doi": "https://doi.org/10.1000/xyz",
                "display_name": "Intelligent Agents",
                "publication_year": 2023,
                "type": "article",
                "cited_by_count": 3,
                "authorships": [{"author": {"display_name": "Xiaoli Tang"}}],
                "primary_location": {"source": {"display_name": "Journal of Testing"}},
                "ids": {"arxiv": "https://arxiv.org/abs/2312.06677"},
            }
        ]
    }
    records = parse_text(json.dumps(payload), filename="openalex.json")
    record = records[0]
    assert record.source == "openalex"
    assert record.doi == "10.1000/xyz"
    assert record.arxiv_id == "2312.06677"
    assert record.venue == "Journal of Testing"


def test_parse_arxiv_feed():
    xml = """<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2312.06677v1</id>
    <title>Intelligent Virtual Assistants</title>
    <published>2023-12-04T07:51:58Z</published>
    <author><name>Yanchu Guan</name></author>
    <arxiv:primary_category term="cs.AI"/>
  </entry>
</feed>"""
    records = parse_text(xml, filename="arxiv.xml")
    record = records[0]
    assert record.source == "arxiv"
    assert record.arxiv_id == "2312.06677"
    assert record.year == 2023
    assert record.raw["primary_category"] == "cs.AI"
    assert [author.key for author in record.authors] == ["guan|Y"]


def test_parse_csv_with_chinese_headers():
    text = "题名,作者,年份,DOI,期刊\n智能体研究,王佳俊;李四,2024,10.1000/xyz,测试学报\n"
    records = parse_text(text, filename="sample.csv")
    record = records[0]
    assert record.source == "csv"
    assert record.title == "智能体研究"
    assert record.year == 2024
    assert record.doi == "10.1000/xyz"
    assert record.venue == "测试学报"
    assert [author.key for author in record.authors] == ["cjk:王佳俊", "cjk:李四"]


def test_parse_bibtex():
    text = """@article{tang2024,
  title = {Intelligent Agents: A Survey},
  author = {Tang, Xiaoli and Yu, Han},
  journal = {Journal of Testing},
  year = {2024},
  doi = {10.1000/xyz}
}"""
    records = parse_text(text, filename="sample.bib")
    record = records[0]
    assert record.source == "bibtex"
    assert record.doi == "10.1000/xyz"
    assert record.year == 2024
    assert [author.key for author in record.authors] == ["tang|X", "yu|H"]


def test_parse_csv_strips_bom():
    text = "\ufefftitle,authors,year\nA study of deduplication,Smith J,2024\n"
    records = parse_text(text, filename="t.csv", origin="t.csv")
    assert [record.title for record in records] == ["A study of deduplication"]
    assert [author.key for author in records[0].authors] == ["smith|J"]


def test_parse_csv_keeps_cjk_authors():
    text = "题名,作者\n基于元数据的文献去重方法研究,张三、李四\n"
    records = parse_text(text, filename="c.csv", origin="c.csv")
    assert [author.key for author in records[0].authors] == ["cjk:张三", "cjk:李四"]
