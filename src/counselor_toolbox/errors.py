"""面向用户的错误。

业务代码遇到用户可以理解、可以自己解决的问题时，抛出 ``UserError``，
携带 i18n 词条键与参数；Web 层负责翻译成当前界面语言的友好提示。
"""

from __future__ import annotations

from typing import Any


class UserError(Exception):
    """可直接展示给用户的错误。``key`` 为 i18n 词条键（如 ``errors.file_unreadable``）。"""

    def __init__(self, key: str, status: int = 400, **params: Any) -> None:
        super().__init__(key)
        self.key = key
        self.status = status
        self.params = params

    def __repr__(self) -> str:  # 不输出参数，避免参数中含有个人信息进入日志
        return f"UserError({self.key!r})"
