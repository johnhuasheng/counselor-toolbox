"""学生记录：谈心谈话、请假、考勤等。标题与内容加密存储，按学生生成时间线。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from ..errors import UserError
from ..security.crypto import FieldCipher
from ..storage.db import Database
from .table_io import SheetSpec, write_xlsx
from .textutil import parse_datetime

KINDS = ("talk", "leave", "attendance", "other")


@dataclass
class Record:
    id: int
    student_id: str
    kind: str
    occurred_on: str
    end_on: str | None
    title: str
    content: str
    created_at: str
    updated_at: str
    student_name: str = ""
    class_name: str = ""
    in_roster: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _date(text: str | None, required: bool = True) -> str | None:
    if not text or not str(text).strip():
        if required:
            raise UserError("errors.record_bad_date")
        return None
    parsed = parse_datetime(str(text))
    if parsed is None:
        raise UserError("errors.record_bad_date")
    return parsed.strftime("%Y-%m-%d")


class RecordRepo:
    def __init__(self, db: Database, cipher: FieldCipher) -> None:
        self.db = db
        self.cipher = cipher

    def _to_record(self, row: dict[str, Any]) -> Record:
        return Record(
            id=row["id"], student_id=row["student_id"], kind=row["kind"], occurred_on=row["occurred_on"],
            end_on=row["end_on"], title=self.cipher.decrypt(row["title_enc"]), content=self.cipher.decrypt(row["content_enc"]),
            created_at=row["created_at"], updated_at=row["updated_at"],
            student_name=row.get("name") or "", class_name=row.get("class_name") or "", in_roster=row.get("name") is not None,
        )

    def _validate(self, kind: str, title: str, content: str) -> None:
        if kind not in KINDS:
            raise UserError("errors.record_bad_kind")
        if not title.strip() and not content.strip():
            raise UserError("errors.record_need_content")

    def create(self, student_id: str, kind: str, occurred_on: str, title: str, content: str, end_on: str | None = None) -> int:
        self._validate(kind, title, content)
        if self.db.query_one("SELECT 1 FROM students WHERE student_id=?", (student_id,)) is None:
            raise UserError("errors.student_not_found", status=404)
        now = datetime.now().isoformat(timespec="seconds")
        return self.db.execute(
            """INSERT INTO records(student_id, kind, occurred_on, end_on, title_enc, content_enc, created_at, updated_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            (student_id, kind, _date(occurred_on), _date(end_on, required=False),
             self.cipher.encrypt(title.strip()), self.cipher.encrypt(content.strip()), now, now),
        )

    def update(self, record_id: int, kind: str, occurred_on: str, title: str, content: str, end_on: str | None = None) -> None:
        self._validate(kind, title, content)
        self.get(record_id)
        self.db.execute(
            "UPDATE records SET kind=?, occurred_on=?, end_on=?, title_enc=?, content_enc=?, updated_at=? WHERE id=?",
            (kind, _date(occurred_on), _date(end_on, required=False), self.cipher.encrypt(title.strip()),
             self.cipher.encrypt(content.strip()), datetime.now().isoformat(timespec="seconds"), record_id),
        )

    def delete(self, record_id: int) -> None:
        self.get(record_id)
        self.db.execute("DELETE FROM records WHERE id=?", (record_id,))

    _SELECT = """SELECT r.*, s.name, s.class_name FROM records r LEFT JOIN students s ON s.student_id = r.student_id"""

    def get(self, record_id: int) -> Record:
        row = self.db.query_one(f"{self._SELECT} WHERE r.id=?", (record_id,))
        if row is None:
            raise UserError("errors.record_not_found", status=404)
        return self._to_record(row)

    def timeline(self, student_id: str, kind: str = "") -> list[Record]:
        sql = f"{self._SELECT} WHERE r.student_id=?"
        params: list[Any] = [student_id]
        if kind:
            sql += " AND r.kind=?"
            params.append(kind)
        rows = self.db.query(sql + " ORDER BY r.occurred_on DESC, r.id DESC", params)
        return [self._to_record(r) for r in rows]

    def recent(self, limit: int = 20) -> list[Record]:
        rows = self.db.query(f"{self._SELECT} ORDER BY r.occurred_on DESC, r.id DESC LIMIT ?", (limit,))
        return [self._to_record(r) for r in rows]

    def export_timeline(self, records: list[Record], path: Path, kind_labels: dict[str, str], headers: list[str]) -> Path:
        rows = [
            [r.occurred_on, r.end_on or "", kind_labels.get(r.kind, r.kind), r.title, r.content] for r in records
        ]
        return write_xlsx(path, [SheetSpec(headers[0], headers[1:], rows)])
