"""归一化规则测试。"""

from __future__ import annotations

from litmerge.normalize import (
    completeness_score,
    normalize_arxiv_id,
    normalize_doi,
    normalize_venue,
    normalize_year,
    numeric_signature,
    parse_author_name,
    parse_authors,
    title_compact,
    title_key,
    title_tokens,
)


def test_normalize_doi_strips_prefixes_and_lowercases():
    assert normalize_doi("https://doi.org/10.1000/XYZ") == "10.1000/xyz"
    assert normalize_doi("DOI: 10.1000/xyz") == "10.1000/xyz"
    assert normalize_doi("10.1000/xyz.") == "10.1000/xyz"
    assert normalize_doi("not-a-doi") is None
    assert normalize_doi("") is None
    assert normalize_doi(None) is None


def test_normalize_arxiv_id_from_url_doi_and_bare():
    assert normalize_arxiv_id("http://arxiv.org/abs/2312.06677v2") == "2312.06677"
    assert normalize_arxiv_id("https://arxiv.org/pdf/2312.06677v1") == "2312.06677"
    assert normalize_arxiv_id("10.48550/arXiv.2312.06677") == "2312.06677"
    assert normalize_arxiv_id("arXiv:2312.06677") == "2312.06677"
    assert normalize_arxiv_id("2312.06677") == "2312.06677"
    assert normalize_arxiv_id("10.1000/xyz") is None


def test_title_tokens_and_key_ignore_punctuation_and_case():
    assert title_key("Intelligent Agents: A Survey") == title_key("intelligent agents - a survey")
    assert title_tokens("基于深度学习的智能体")[:3] == ["基", "于", "深"]
    assert title_compact("Intelligent Agents") == "intelligentagents"
    assert title_key("") is None


def test_title_key_normalizes_typographic_dashes():
    assert title_key("A\u2013B study") == title_key("A-B study")


def test_numeric_signature_detects_part_numbers():
    assert numeric_signature(title_tokens("Intelligent Agents Part 2")) == ["2"]
    assert numeric_signature(title_tokens("Intelligent Agents")) == []


def test_parse_author_name_variants_share_one_key():
    keys = {
        parse_author_name("Xiaoli Tang").key,
        parse_author_name("Tang, Xiaoli").key,
        parse_author_name("Tang X").key,
        parse_author_name("X. Tang").key,
    }
    assert len(keys) == 1
    assert keys.pop() == "tang|X"


def test_parse_author_name_keeps_family_for_normal_words():
    author = parse_author_name("Tom M. Mitchell")
    assert author.family == "Mitchell"
    assert author.initials == "TM"
    assert author.key == "mitchell|TM"


def test_parse_author_name_handles_particles_and_suffix():
    author = parse_author_name("van der Berg")
    assert author.family == "van der Berg"
    author = parse_author_name("Smith, J. A. Jr.")
    assert author.family == "Smith"
    assert author.initials == "JA"


def test_parse_author_name_cjk():
    author = parse_author_name("王佳俊")
    assert author.is_cjk is True
    assert author.key == "cjk:王佳俊"


def test_parse_authors_deduplicates_and_splits():
    authors = parse_authors("Xiaoli Tang; Han Yu; Tang, Xiaoli; et al.")
    assert [author.key for author in authors] == ["tang|X", "yu|H"]


def test_parse_authors_accepts_structured_dicts():
    authors = parse_authors([{"family": "Tang", "given": "Xiaoli"}, {"name": "Han Yu"}])
    assert [author.key for author in authors] == ["tang|X", "yu|H"]


def test_normalize_year_accepts_reliable_values_only():
    assert normalize_year(2024) == 2024
    assert normalize_year("2024-05-01") == 2024
    assert normalize_year({"date-parts": [[2023, 5]]}) == 2023
    assert normalize_year(0) is None
    assert normalize_year("unknown") is None
    assert normalize_year(None) is None


def test_normalize_venue_and_completeness():
    assert normalize_venue("  Journal   of  Testing ") == "Journal of Testing"
    assert normalize_venue(None) is None
    assert completeness_score(
        title="T", authors=[], year=None, doi=None, arxiv_id=None, venue=None, record_type=None
    ) == 0.2


def test_parse_authors_splits_cjk_separators():
    authors = parse_authors("张三、李四，王五")
    assert [author.key for author in authors] == ["cjk:张三", "cjk:李四", "cjk:王五"]


def test_parse_author_name_cjk_ignores_spaces():
    author = parse_author_name("张 三")
    assert author.key == "cjk:张三"
    assert author.family == "张"
