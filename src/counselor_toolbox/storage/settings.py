"""用户设置。默认值来自 ``resources/defaults/settings.json``，用户修改后存入数据库。"""

from __future__ import annotations

import json
from functools import cache
from typing import Any

from ..paths import resource_dir
from .db import Database


@cache
def load_default_file(name: str) -> Any:
    with (resource_dir() / "defaults" / name).open(encoding="utf-8") as fh:
        return json.load(fh)


class SettingsStore:
    def __init__(self, db: Database) -> None:
        self.db = db

    @property
    def defaults(self) -> dict[str, Any]:
        data: dict[str, Any] = load_default_file("settings.json")
        return data

    def get(self, key: str, default: Any = None) -> Any:
        row = self.db.query_one("SELECT value FROM settings WHERE key = ?", (key,))
        if row is not None:
            return json.loads(row["value"])
        return self.defaults.get(key, default)

    def set(self, key: str, value: Any) -> None:
        if value is None:
            self.db.execute("DELETE FROM settings WHERE key = ?", (key,))
            return
        self.db.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )

    def all(self) -> dict[str, Any]:
        merged = dict(self.defaults)
        for row in self.db.query("SELECT key, value FROM settings"):
            merged[row["key"]] = json.loads(row["value"])
        return merged
