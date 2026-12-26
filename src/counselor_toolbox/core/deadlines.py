"""截止日期看板。紧急程度阈值来自设置（可调整），不写死在代码里。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from ..errors import UserError
from ..storage.db import Database
from .textutil import parse_datetime

LEVELS = ("overdue", "urgent", "soon", "upcoming", "later", "done")


@dataclass
class Task:
    id: int
    title: str
    description: str
    due_at: str
    done: bool
    done_at: str | None
    created_at: str
    level: str = "later"
    hours_left: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def classify(due: datetime, done: bool, now: datetime, thresholds: dict[str, Any]) -> tuple[str, float]:
    hours = (due - now).total_seconds() / 3600
    if done:
        return "done", hours
    if hours < 0:
        return "overdue", hours
    if hours <= float(thresholds.get("urgent_hours", 24)):
        return "urgent", hours
    if hours <= float(thresholds.get("soon_days", 3)) * 24:
        return "soon", hours
    if hours <= float(thresholds.get("upcoming_days", 7)) * 24:
        return "upcoming", hours
    return "later", hours


def _parse_due(text: str) -> datetime:
    due = parse_datetime(text)
    if due is None:
        raise UserError("errors.task_bad_date")
    if len(text.strip()) <= 10:  # 只填了日期 → 视为当天 23:59 截止
        due = due.replace(hour=23, minute=59)
    return due


class TaskRepo:
    def __init__(self, db: Database) -> None:
        self.db = db

    def _to_task(self, row: dict[str, Any], now: datetime, thresholds: dict[str, Any]) -> Task:
        due = parse_datetime(row["due_at"]) or now
        level, hours = classify(due, bool(row["done"]), now, thresholds)
        return Task(
            id=row["id"], title=row["title"], description=row["description"], due_at=row["due_at"],
            done=bool(row["done"]), done_at=row["done_at"], created_at=row["created_at"],
            level=level, hours_left=round(hours, 1),
        )

    def list(self, thresholds: dict[str, Any], now: datetime | None = None, include_done: bool = True) -> list[Task]:
        now = now or datetime.now()
        rows = self.db.query("SELECT * FROM tasks ORDER BY done, due_at")
        tasks = [self._to_task(r, now, thresholds) for r in rows]
        return [t for t in tasks if include_done or not t.done]

    def create(self, title: str, due_at: str, description: str = "") -> int:
        if not title.strip():
            raise UserError("errors.task_title_required")
        due = _parse_due(due_at)
        return self.db.execute(
            "INSERT INTO tasks(title, description, due_at, created_at) VALUES(?,?,?,?)",
            (title.strip(), description.strip(), due.strftime("%Y-%m-%d %H:%M"), datetime.now().isoformat(timespec="seconds")),
        )

    def update(self, task_id: int, title: str, due_at: str, description: str = "") -> None:
        if not title.strip():
            raise UserError("errors.task_title_required")
        due = _parse_due(due_at)
        self._require(task_id)
        self.db.execute(
            "UPDATE tasks SET title=?, description=?, due_at=? WHERE id=?",
            (title.strip(), description.strip(), due.strftime("%Y-%m-%d %H:%M"), task_id),
        )

    def set_done(self, task_id: int, done: bool) -> None:
        self._require(task_id)
        self.db.execute(
            "UPDATE tasks SET done=?, done_at=? WHERE id=?",
            (1 if done else 0, datetime.now().isoformat(timespec="seconds") if done else None, task_id),
        )

    def delete(self, task_id: int) -> None:
        self._require(task_id)
        self.db.execute("DELETE FROM tasks WHERE id=?", (task_id,))

    def _require(self, task_id: int) -> None:
        if self.db.query_one("SELECT id FROM tasks WHERE id=?", (task_id,)) is None:
            raise UserError("errors.task_not_found", status=404)

    def summary(self, thresholds: dict[str, Any], now: datetime | None = None) -> dict[str, int]:
        counts = dict.fromkeys(LEVELS, 0)
        for t in self.list(thresholds, now):
            counts[t.level] += 1
        return counts
