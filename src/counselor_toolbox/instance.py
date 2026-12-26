"""单实例：同一个数据目录只运行一个程序。

用户关掉浏览器后常常会"再双击一次程序"。如果程序其实还在运行，第二次启动不应该再开一个新服务
（两个进程同时写一个数据库容易出问题，也让人困惑），而是直接在浏览器里打开正在运行的那个。

做法：启动后把端口和本次会话令牌写入数据目录的 ``instance.json``（与 key.bin 同目录、同等保护）；
再次启动时读取它，用令牌向 127.0.0.1 上的该端口发一个请求，确认确实是本程序在运行。
只连接本机回环地址，不涉及任何外部网络。
"""

from __future__ import annotations

import contextlib
import http.client
import json
import os
from pathlib import Path

INSTANCE_FILE = "instance.json"
COOKIE_NAME = "ct_session"  # 会话 Cookie 名，app.py 也使用它


def _path(data_dir: Path) -> Path:
    return data_dir / INSTANCE_FILE


def app_url(port: int, token: str) -> str:
    return f"http://127.0.0.1:{port}/?token={token}"


def find_running(data_dir: Path, timeout: float = 1.5) -> str | None:
    """如果该数据目录已有程序在运行，返回可以直接打开的地址；否则返回 None。"""
    try:
        info = json.loads(_path(data_dir).read_text(encoding="utf-8"))
        port, token = int(info["port"]), str(info["token"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("GET", "/api/system/info", headers={"Cookie": f"{COOKIE_NAME}={token}"})
        alive = conn.getresponse().status == 200
    except OSError:
        alive = False
    finally:
        conn.close()
    return app_url(port, token) if alive else None


def register(data_dir: Path, port: int, token: str) -> None:
    path = _path(data_dir)
    path.write_text(json.dumps({"port": port, "token": token, "pid": os.getpid()}), encoding="utf-8")
    with contextlib.suppress(OSError):
        path.chmod(0o600)


def unregister(data_dir: Path, token: str) -> None:
    """只删除自己写的记录，避免误删另一个实例刚写入的文件。"""
    path = _path(data_dir)
    with contextlib.suppress(OSError, ValueError):
        if json.loads(path.read_text(encoding="utf-8")).get("token") == token:
            path.unlink()
