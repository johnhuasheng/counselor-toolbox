"""内存中的临时工作区。

上传的表格、模板、合并中间结果只放在内存里，不写临时文件；2 小时未使用自动清除，程序退出即消失。
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

from .errors import UserError

DEFAULT_TTL_SECONDS = 2 * 60 * 60


class JobStore:
    def __init__(self, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> None:
        self.ttl = ttl_seconds
        self._items: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def put(self, value: Any) -> str:
        job_id = uuid.uuid4().hex
        with self._lock:
            self._cleanup()
            self._items[job_id] = (time.monotonic(), value)
        return job_id

    def get(self, job_id: str) -> Any:
        with self._lock:
            self._cleanup()
            item = self._items.get(job_id)
            if item is None:
                raise UserError("errors.job_expired", status=410)
            self._items[job_id] = (time.monotonic(), item[1])
            return item[1]

    def _cleanup(self) -> None:
        now = time.monotonic()
        expired = [k for k, (ts, _) in self._items.items() if now - ts > self.ttl]
        for key in expired:
            del self._items[key]

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class OutputRegistry:
    """把生成的文件登记为随机令牌，浏览器只能通过令牌下载，不能请求任意路径。"""

    def __init__(self) -> None:
        self._files: dict[str, str] = {}
        self._lock = threading.Lock()

    def register(self, path: str) -> str:
        token = uuid.uuid4().hex
        with self._lock:
            self._files[token] = path
        return token

    def resolve(self, token: str) -> str:
        with self._lock:
            path = self._files.get(token)
        if path is None:
            raise UserError("errors.file_not_found", status=404)
        return path
