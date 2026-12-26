"""通用文本工具：单元格取值转文本、日期解析、文件名清理。"""

from __future__ import annotations

import re
from datetime import date, datetime, time
from typing import Any

_INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]+')

_DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
    "%Y/%m/%d %H:%M:%S",
    "%Y/%m/%d %H:%M",
    "%Y/%m/%d",
    "%Y.%m.%d %H:%M:%S",
    "%Y.%m.%d %H:%M",
    "%Y.%m.%d",
    "%Y%m%d",
)
_CN_DATE = re.compile(
    r"^\s*(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?\s*(?:(\d{1,2})[:：时](\d{1,2})(?:[:：分](\d{1,2}))?)?"
)


def cell_to_text(value: Any) -> str:
    """把 Excel 单元格的值转成文本。整数形式的小数（如 2021001.0）转成 "2021001"。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return f"{value:.10g}"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, datetime):
        if value.time() == time(0, 0):
            return value.strftime("%Y-%m-%d")
        if value.second == 0:
            return value.strftime("%Y-%m-%d %H:%M")
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, time):
        return value.strftime("%H:%M")
    return str(value).replace(" ", " ").strip()


def parse_datetime(text: str) -> datetime | None:
    """尽量解析各种常见的日期时间写法；失败返回 None。"""
    text = (text or "").strip()
    if not text:
        return None
    text = text.replace("T", " ").split("+")[0].strip()
    for fmt in _DATETIME_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    match = _CN_DATE.match(text)
    if match:
        y, m, d, hh, mm, ss = match.groups()
        try:
            return datetime(int(y), int(m), int(d), int(hh or 0), int(mm or 0), int(ss or 0))
        except ValueError:
            return None
    return None


def parse_number(text: str) -> float | None:
    text = (text or "").strip().replace(",", "").replace("，", "")
    if not text:
        return None
    if text.endswith("%"):
        try:
            return float(text[:-1]) / 100
        except ValueError:
            return None
    try:
        return float(text)
    except ValueError:
        return None


def sanitize_filename(name: str, max_len: int = 120) -> str:
    """去掉文件名中 Windows/macOS 不允许的字符。"""
    cleaned = _INVALID_FILENAME_CHARS.sub("_", name).strip().strip(".")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:max_len] or "未命名"


_CJK = re.compile(r"[㐀-鿿豈-﫿]")


def clean_name(value: str) -> str:
    """规范化姓名：中文姓名去掉所有空白（表格里常用"张　三"对齐两字名），外文姓名合并多余空格。"""
    text = str(value or "").strip()
    if _CJK.search(text):
        return "".join(text.split())
    return " ".join(text.split())


def unique_name(name: str, used: set[str]) -> str:
    """若重名，追加 (2)、(3)……；比较时忽略大小写（Windows 文件系统不区分大小写）。"""
    folder, slash, base = name.rpartition("/")
    if "." in base:
        stem, ext = base.rsplit(".", 1)
        ext = "." + ext
    else:
        stem, ext = base, ""
    stem = folder + slash + stem
    candidate = name
    n = 2
    while candidate.lower() in used:
        candidate = f"{stem}({n}){ext}"
        n += 1
    used.add(candidate.lower())
    return candidate


def fill_pattern(pattern: str, values: dict[str, str]) -> str:
    """用 {字段名} 形式的模式生成文本；未知字段替换为空字符串。"""

    def repl(match: re.Match[str]) -> str:
        return values.get(match.group(1).strip(), "")

    result = re.sub(r"\{([^{}]+)\}", repl, pattern)
    result = re.sub(r"[-_ ]{2,}", lambda m: m.group(0)[0], result)
    return result.strip("-_ ")
