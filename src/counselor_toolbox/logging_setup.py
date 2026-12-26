"""日志配置。

隐私原则：日志只记录"做了什么、成功与否、数量"，绝不记录单元格内容、姓名、文件内容或请求地址。
作为兜底，``SensitiveScrubber`` 会把日志里任何连续 6 位以上的数字（学号/证件号/手机号）和邮箱替换掉。
"""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_DIGITS = re.compile(r"\d{6,}[\dXx]?")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_ID_LIKE = re.compile(r"\b\d{3}[\d*]{4,}\d{3,4}[\dXx]?\b")


def scrub(text: str) -> str:
    text = _EMAIL.sub("[email]", text)
    text = _ID_LIKE.sub("[number]", text)
    return _DIGITS.sub("[number]", text)


class SensitiveScrubber(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        record.msg = scrub(message)
        record.args = None
        if record.exc_text:
            record.exc_text = scrub(record.exc_text)
        return True


def setup_logging(log_dir: Path, console: bool = True) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    file_handler = RotatingFileHandler(log_dir / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(fmt)
    file_handler.addFilter(SensitiveScrubber())
    root.addHandler(file_handler)
    if console:
        stream = logging.StreamHandler()
        stream.setLevel(logging.WARNING)
        stream.setFormatter(fmt)
        stream.addFilter(SensitiveScrubber())
        root.addHandler(stream)
    # 访问日志会包含请求地址（可能带搜索关键词），一律关闭
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("uvicorn.access").propagate = False
