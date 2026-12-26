"""列名归一化与匹配。

不同老师下发的表格列名写法不同（"学号" / "学生学号" / "学号（必填）"），
这里先把列名归一化，再借助可配置的别名表和相似度判断它们是否指同一列。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

_BRACKETS = re.compile(r"[（(【\[<《].*?[）)】\]>》]")
_NOISE = re.compile(r"[\s*＊:：·.。,，、_\-—/\\|'\"“”‘’!！?？]+")


def normalize(name: str, drop_brackets: bool = True) -> str:
    """归一化列名：全角转半角、转小写、去掉空格标点；默认去掉括号里的补充说明。"""
    text = unicodedata.normalize("NFKC", str(name or "")).lower().strip()
    if drop_brackets:
        stripped = _BRACKETS.sub("", text)
        if _NOISE.sub("", stripped):
            text = stripped
    return _NOISE.sub("", text)


def similarity(a: str, b: str) -> float:
    """0~1 的相似度。一方包含另一方（且至少 2 个字）时视为较相似。"""
    na, nb = normalize(a), normalize(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ratio = SequenceMatcher(None, na, nb).ratio()
    shorter, longer = sorted((na, nb), key=len)
    if len(shorter) >= 2 and shorter in longer:
        ratio = max(ratio, 0.75)
    return ratio


@dataclass
class AliasBook:
    """别名表：``groups`` 为 {字段键: {"label": 显示名, "aliases": [各种写法]}}。"""

    groups: dict[str, dict[str, Any]]
    _index: dict[str, str] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        for key, group in self.groups.items():
            names = [group.get("label", key), *group.get("aliases", [])]
            for alias in names:
                norm = normalize(alias)
                if norm:
                    self._index.setdefault(norm, key)

    @classmethod
    def from_config(cls, data: dict[str, Any]) -> AliasBook:
        return cls(groups=dict(data.get("groups", {})))

    def group_of(self, name: str) -> str | None:
        """列名属于哪个字段组；不属于任何组返回 None。"""
        for variant in (normalize(name), normalize(name, drop_brackets=False)):
            if variant in self._index:
                return self._index[variant]
        return None

    def label(self, key: str) -> str:
        return str(self.groups.get(key, {}).get("label", key))

    def all_aliases(self) -> set[str]:
        return set(self._index)

    def find_column(self, headers: list[str], key: str) -> str | None:
        """在表头中找到属于某字段组的列（取第一个）。"""
        for header in headers:
            if self.group_of(header) == key:
                return header
        return None
