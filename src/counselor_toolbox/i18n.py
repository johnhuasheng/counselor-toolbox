"""国际化：前后端共用 ``resources/i18n/<lang>.json`` 中的扁平词条。"""

from __future__ import annotations

import json
from functools import cache
from typing import Any

from .paths import resource_dir

DEFAULT_LANG = "zh-CN"
SUPPORTED_LANGS = ("zh-CN", "en")

_current_lang = DEFAULT_LANG


class _SafeDict(dict):  # type: ignore[type-arg]
    """格式化时缺失的参数原样保留，避免用户自定义模板写错导致崩溃。"""

    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


@cache
def load_messages(lang: str) -> dict[str, str]:
    path = resource_dir() / "i18n" / f"{lang}.json"
    with path.open(encoding="utf-8") as fh:
        data: dict[str, str] = json.load(fh)
    return data


def set_language(lang: str) -> None:
    global _current_lang
    _current_lang = lang if lang in SUPPORTED_LANGS else DEFAULT_LANG


def get_language() -> str:
    return _current_lang


def safe_format(template: str, **params: Any) -> str:
    return template.format_map(_SafeDict(params))


def t(key: str, lang: str | None = None, **params: Any) -> str:
    """翻译词条；找不到时回退到简体中文，再找不到返回键本身。"""
    lang = lang or _current_lang
    text = load_messages(lang).get(key)
    if text is None:
        text = load_messages(DEFAULT_LANG).get(key, key)
    return safe_format(text, **params) if params else text
