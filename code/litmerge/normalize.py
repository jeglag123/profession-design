"""字段归一化：DOI、arXiv ID、题名、作者、年份与会议期刊名。

归一化只做可逆或可解释的整理，不补造缺失字段：上游没有的值保持 ``None``。
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

from .models import AuthorName

DASHES = {
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2015": "-",
    "\u2212": "-",
}

QUOTES = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u00ab": '"',
    "\u00bb": '"',
}

PARTICLES = {
    "van",
    "von",
    "de",
    "der",
    "den",
    "da",
    "di",
    "del",
    "della",
    "dos",
    "das",
    "la",
    "le",
    "du",
    "al",
    "el",
    "bin",
    "ibn",
}

SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "phd", "md", "esq"}

DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$")
ARXIV_ID_PATTERN = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?$")
ARXIV_DOI_PATTERN = re.compile(r"^10\.48550/arxiv\.(\d{4}\.\d{4,5})(?:v\d+)?$")


def _looks_like_initials(token: str) -> bool:
    """判断末位词是否为姓名缩写。

    只有"带点"或"全大写且不超过 4 个字母"的词才视为缩写，避免把 ``Tang``
    这类正常姓氏误判成缩写。
    """

    letters = [char for char in token if char.isalpha()]
    if not letters or len(letters) > 4:
        return False
    if "." in token:
        return True
    return all(char.isupper() for char in letters)


def basic_text(value: object) -> str:
    """统一 Unicode 形态、替换排版符号并压缩空白。"""

    if value is None:
        return ""
    text = str(value)
    text = unicodedata.normalize("NFKC", text)
    for source, target in {**DASHES, **QUOTES}.items():
        text = text.replace(source, target)
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", text).strip()


def normalize_doi(value: object) -> str | None:
    """清理 DOI 前缀并小写；不合法时返回 ``None``。"""

    text = basic_text(value).lower()
    if not text:
        return None
    text = re.sub(r"^https?://(dx\.)?doi\.org/", "", text)
    text = re.sub(r"^doi:\s*", "", text)
    text = text.strip().rstrip(".")
    if not DOI_PATTERN.match(text):
        return None
    return text


def normalize_arxiv_id(value: object) -> str | None:
    """从 arXiv URL、DOI 或裸 ID 中提取无版本号 ID。"""

    text = basic_text(value)
    if not text:
        return None
    lowered = text.lower()
    match = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?", lowered)
    if match:
        return match.group(1)
    match = ARXIV_DOI_PATTERN.match(lowered)
    if match:
        return match.group(1)
    match = re.match(r"^arxiv:(\d{4}\.\d{4,5})(?:v\d+)?$", lowered)
    if match:
        return match.group(1)
    match = ARXIV_ID_PATTERN.match(lowered)
    if match:
        return match.group(1)
    return None


def _is_cjk(char: str) -> bool:
    return "\u4e00" <= char <= "\u9fff" or "\u3400" <= char <= "\u4dbf"


def title_tokens(value: object) -> list[str]:
    """题名分词：拉丁与数字按连续串切分，CJK 逐字切分。"""

    text = basic_text(value).lower()
    tokens: list[str] = []
    buffer: list[str] = []
    for char in text:
        if _is_cjk(char):
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
            tokens.append(char)
        elif char.isalnum():
            buffer.append(char)
        else:
            if buffer:
                tokens.append("".join(buffer))
                buffer = []
    if buffer:
        tokens.append("".join(buffer))
    return tokens


def title_key(value: object) -> str | None:
    tokens = title_tokens(value)
    if not tokens:
        return None
    return " ".join(tokens)


def title_compact(value: object) -> str:
    return "".join(title_tokens(value))


def numeric_signature(tokens: list[str]) -> list[str]:
    """题名中的数字标记，用于识别分卷、分部与年份冲突。"""

    return sorted({token for token in tokens if token.isdigit()})


def _initials(given: str) -> str:
    parts: list[str] = []
    for token in given.replace(".", " ").split():
        for piece in re.split(r"[-']", token):
            piece = piece.strip()
            if piece:
                parts.append(piece[0].upper())
    return "".join(parts)


def _family_key(family: str) -> str:
    return re.sub(r"[^0-9a-z\u00c0-\u024f]", "", family.lower())


def parse_author_name(value: object) -> AuthorName | None:
    """把各种写法的作者名解析成统一结构。

    支持 ``Given Family``、``Family, Given``、``Family Initials`` 与中文姓名。
    姓名键为 ``姓|首字母``，因此 ``John Smith``、``J. Smith`` 与 ``Smith, J``
    会得到同一个键，可作为去重的作者证据。
    """

    text = basic_text(value)
    if not text:
        return None
    text = re.sub(r"\bet\s+al\.?$", "", text, flags=re.IGNORECASE).strip(" ,;.")
    if not text:
        return None

    if re.search(r"[\u4e00-\u9fff]", text) and "," not in text:
        compact = re.sub(r"\s+", "", text)
        family = compact[0]
        given = compact[1:]
        return AuthorName(
            display=text,
            family=family,
            given=given,
            initials="",
            key=f"cjk:{compact}",
            is_cjk=True,
        )

    if "," in text:
        parts = [part.strip() for part in text.split(",") if part.strip()]
        family = parts[0]
        given = " ".join(parts[1:])
    else:
        tokens = [token for token in text.split(" ") if token]
        if len(tokens) >= 2 and _looks_like_initials(tokens[-1]):
            family = " ".join(tokens[:-1])
            given = tokens[-1]
        else:
            index = len(tokens) - 1
            while index > 0 and tokens[index - 1].lower().strip(".") in PARTICLES:
                index -= 1
            family = " ".join(tokens[index:])
            given = " ".join(tokens[:index])

    family_tokens = [
        token for token in family.split(" ") if token.lower().strip(".") not in SUFFIXES
    ]
    family = " ".join(family_tokens) or family
    given_tokens = [
        token for token in given.split(" ") if token and token.lower().strip(".") not in SUFFIXES
    ]
    given = " ".join(given_tokens)
    family_key = _family_key(family)
    initials = _initials(given)
    if not family_key:
        return None
    return AuthorName(
        display=text,
        family=family,
        given=given,
        initials=initials,
        key=f"{family_key}|{initials}",
    )


def _split_cjk_items(items: list[str]) -> list[str]:
    """中文作者串常以顿号、全角逗号或空格分隔，需再拆一层。

    只有当拆出的每一段都含中文字符时才视为多作者，避免把 ``Smith, John``
    这类"姓, 名"写法拆成两个人。
    """

    expanded: list[str] = []
    for item in items:
        pieces = [piece.strip() for piece in re.split(r"[，,]", item) if piece.strip()]
        if len(pieces) > 1 and all(re.search(r"[\u4e00-\u9fff]", piece) for piece in pieces):
            expanded.extend(pieces)
            continue
        if len(pieces) == 1 and re.fullmatch(r"[\u4e00-\u9fff\s]+", item) and " " in item:
            tokens = item.split()
            if len(tokens) > 1 and all(len(token) >= 2 for token in tokens):
                expanded.extend(tokens)
                continue
        expanded.append(item)
    return expanded


def parse_authors(values: object) -> list[AuthorName]:
    """解析作者列表，兼容字符串、字符串列表与结构化字典。"""

    if values is None:
        return []
    items: list[object]
    if isinstance(values, str):
        items = re.split(r"\s*(?:;|；|\||、|\band\b|&)\s*", values)
        items = _split_cjk_items(items)
    elif isinstance(values, (list, tuple)):
        items = list(values)
    else:
        items = [values]

    authors: list[AuthorName] = []
    seen: set[str] = set()
    for item in items:
        if isinstance(item, dict):
            family = basic_text(item.get("family") or item.get("last") or item.get("surname"))
            given = basic_text(item.get("given") or item.get("first") or item.get("forename"))
            display = basic_text(item.get("display") or item.get("name"))
            if family:
                text = f"{family}, {given}".strip(", ") if given else family
                parsed = parse_author_name(text)
                if parsed and display:
                    parsed.display = display
            else:
                parsed = parse_author_name(display)
        else:
            parsed = parse_author_name(item)
        if parsed is None or not parsed.key or parsed.key in seen:
            continue
        seen.add(parsed.key)
        authors.append(parsed)
    return authors


def normalize_year(value: object) -> int | None:
    """只接受可靠年份；无法解析时返回 ``None``，不写 0。"""

    if value is None or isinstance(value, bool):
        return None
    current = datetime.now(timezone.utc).year
    candidates: list[int] = []

    def _collect(item: object) -> None:
        if item is None:
            return
        if isinstance(item, bool):
            return
        if isinstance(item, int):
            candidates.append(item)
            return
        if isinstance(item, float):
            if float(item).is_integer():
                candidates.append(int(item))
            return
        if isinstance(item, str):
            text = item.strip()
            match = re.search(r"(1[0-9]{3}|20[0-9]{2})", text)
            if match:
                candidates.append(int(match.group(1)))
            return
        if isinstance(item, dict):
            if "date-parts" in item:
                _collect(item["date-parts"])
            for key in ("year", "date", "date-time", "raw"):
                if key in item:
                    _collect(item[key])
            return
        if isinstance(item, (list, tuple)):
            for element in item:
                _collect(element)

    _collect(value)
    for year in candidates:
        if 1000 <= year <= current + 1:
            return year
    return None


def normalize_venue(value: object) -> str | None:
    text = basic_text(value)
    if not text:
        return None
    text = re.sub(r"\s*;\s*", "; ", text)
    return text or None


def completeness_score(
    *,
    title: str | None,
    authors: list[AuthorName],
    year: int | None,
    doi: str | None,
    arxiv_id: str | None,
    venue: str | None,
    record_type: str | None,
) -> float:
    """字段完整度，用于挑选合并代表记录。"""

    weights = {
        "title": 0.2,
        "authors": 0.2,
        "year": 0.15,
        "doi": 0.2,
        "arxiv": 0.05,
        "venue": 0.15,
        "type": 0.05,
    }
    score = 0.0
    score += weights["title"] if title else 0.0
    score += weights["authors"] if authors else 0.0
    score += weights["year"] if year else 0.0
    score += weights["doi"] if doi else 0.0
    score += weights["arxiv"] if arxiv_id else 0.0
    score += weights["venue"] if venue else 0.0
    score += weights["type"] if record_type else 0.0
    return round(score, 4)
