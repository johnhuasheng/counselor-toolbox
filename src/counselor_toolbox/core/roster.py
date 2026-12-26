"""学生名单管理：以学号为主键，敏感字段加密存储。"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from ..errors import UserError
from ..security.crypto import FieldCipher
from ..security.masking import mask_id_number, mask_name, mask_phone
from ..storage.db import Database
from .columns import AliasBook
from .table_io import SheetSpec, Table, write_xlsx
from .textutil import clean_name

# 名单的固定字段（键与别名表中的字段组一致）。显示名来自别名表 label，可由用户修改。
PLAIN_FIELDS = ("student_id", "name", "gender", "grade", "class_name", "major", "dormitory")
SECRET_FIELDS = ("phone", "father_phone", "mother_phone", "id_number", "notes")
PHONE_FIELDS = ("phone", "father_phone", "mother_phone")
TEXT_FIELDS = ("student_id", *PHONE_FIELDS, "id_number")  # 导出时按文本保存，避免 Excel 把长数字变成科学计数法
ALL_FIELDS = PLAIN_FIELDS + SECRET_FIELDS
EXTRA = "__extra__"  # 映射到"其他信息"（整体加密保存）
IGNORE = ""  # 不导入


@dataclass
class Student:
    student_id: str
    name: str = ""
    gender: str = ""
    grade: str = ""
    class_name: str = ""
    major: str = ""
    dormitory: str = ""
    phone: str = ""
    father_phone: str = ""
    mother_phone: str = ""
    id_number: str = ""
    notes: str = ""
    extra: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def masked(self) -> dict[str, Any]:
        data = self.to_dict()
        for key in PHONE_FIELDS:
            data[key] = mask_phone(data[key]) if data[key] else ""
        data["id_number"] = mask_id_number(self.id_number) if self.id_number else ""
        return data


@dataclass
class ImportResult:
    added: int = 0
    updated: int = 0
    skipped_no_id: int = 0
    duplicate_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def clean_id(value: str) -> str:
    return "".join(str(value or "").split())


def suggest_mapping(headers: list[str], aliases: AliasBook) -> dict[str, str]:
    """根据别名表自动猜测每一列对应名单的哪个字段；猜不到的放进"其他信息"。"""
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for header in headers:
        group = aliases.group_of(header)
        if group in ALL_FIELDS and group not in used:
            mapping[header] = group
            used.add(group)
        else:
            mapping[header] = EXTRA
    return mapping


class RosterRepo:
    def __init__(self, db: Database, cipher: FieldCipher) -> None:
        self.db = db
        self.cipher = cipher

    # ---------------------------------------------------------- 读写转换

    def _row_to_student(self, row: dict[str, Any]) -> Student:
        extra_text = self.cipher.decrypt(row.get("extra_enc"))
        return Student(
            student_id=row["student_id"],
            name=row["name"],
            gender=row["gender"],
            grade=row["grade"],
            class_name=row["class_name"],
            major=row["major"],
            dormitory=row["dormitory"],
            **{f: self.cipher.decrypt(row.get(f"{f}_enc")) for f in SECRET_FIELDS},
            extra=json.loads(extra_text) if extra_text else {},
        )

    def _write(self, conn: Any, s: Student, now: str) -> bool:
        """插入或更新一名学生，返回是否为新增。"""
        exists = conn.execute("SELECT 1 FROM students WHERE student_id = ?", (s.student_id,)).fetchone()
        columns = [*PLAIN_FIELDS[1:], *(f"{f}_enc" for f in SECRET_FIELDS), "extra_enc"]
        values = (
            *(getattr(s, f) for f in PLAIN_FIELDS[1:]),
            *(self.cipher.encrypt(getattr(s, f)) for f in SECRET_FIELDS),
            self.cipher.encrypt(json.dumps(s.extra, ensure_ascii=False)) if s.extra else None,
        )
        if exists:
            assignments = ", ".join(f"{c}=?" for c in columns)
            conn.execute(
                f"UPDATE students SET {assignments}, updated_at=? WHERE student_id=?", (*values, now, s.student_id)
            )
            return False
        names = ", ".join([*columns, "created_at", "updated_at", "student_id"])
        marks = ", ".join("?" * (len(columns) + 3))
        conn.execute(f"INSERT INTO students({names}) VALUES({marks})", (*values, now, now, s.student_id))
        return True

    # ---------------------------------------------------------- 导入

    def import_table(self, table: Table, mapping: dict[str, str], replace_all: bool = False) -> ImportResult:
        """按映射导入。``mapping``: {原列名: 字段键 | EXTRA | IGNORE}。同一学号以表中最后一次出现为准。"""
        id_cols = [h for h, f in mapping.items() if f == "student_id"]
        if not id_cols:
            raise UserError("errors.roster_no_id_column")
        result = ImportResult()
        students: dict[str, Student] = {}
        for record in table.records():
            sid = clean_id(record.get(id_cols[0], ""))
            if not sid:
                result.skipped_no_id += 1
                continue
            stu = Student(student_id=sid)
            for header, target in mapping.items():
                value = record.get(header, "").strip()
                if target in (IGNORE, "student_id") or header not in record:
                    continue
                if target == EXTRA:
                    if value:
                        stu.extra[header] = value
                elif target in ALL_FIELDS:
                    setattr(stu, target, clean_name(value) if target == "name" else value)
            if sid in students:
                result.duplicate_ids.append(sid)
            students[sid] = stu
        now = datetime.now().isoformat(timespec="seconds")
        with self.db.transaction() as conn:
            if replace_all:
                conn.execute("DELETE FROM students")
            for stu in students.values():
                if self._write(conn, stu, now):
                    result.added += 1
                else:
                    result.updated += 1
        return result

    # ---------------------------------------------------------- 增删改查

    def upsert(self, student: Student) -> bool:
        student.student_id = clean_id(student.student_id)
        if not student.student_id:
            raise UserError("errors.student_id_required")
        student.name = clean_name(student.name)
        if not student.name:
            raise UserError("errors.student_name_required")
        now = datetime.now().isoformat(timespec="seconds")
        with self.db.transaction() as conn:
            return self._write(conn, student, now)

    def get(self, student_id: str) -> Student:
        row = self.db.query_one("SELECT * FROM students WHERE student_id = ?", (student_id,))
        if row is None:
            raise UserError("errors.student_not_found", status=404)
        return self._row_to_student(row)

    def delete(self, student_ids: list[str]) -> int:
        with self.db.transaction() as conn:
            count = 0
            for sid in student_ids:
                count += conn.execute("DELETE FROM students WHERE student_id = ?", (sid,)).rowcount
        return count

    def delete_all(self) -> int:
        with self.db.transaction() as conn:
            return conn.execute("DELETE FROM students").rowcount

    def _where(self, q: str = "", grade: str = "", class_name: str = "") -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if grade:
            clauses.append("grade = ?")
            params.append(grade)
        if class_name:
            clauses.append("class_name = ?")
            params.append(class_name)
        if q.strip():
            like = f"%{q.strip()}%"
            clauses.append("(student_id LIKE ? OR name LIKE ? OR class_name LIKE ? OR dormitory LIKE ? OR major LIKE ?)")
            params.extend([like] * 5)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return where, params

    def search(
        self, q: str = "", grade: str = "", class_name: str = "", limit: int = 50, offset: int = 0
    ) -> tuple[int, list[Student]]:
        where, params = self._where(q, grade, class_name)
        total_row = self.db.query_one(f"SELECT COUNT(*) AS n FROM students{where}", params)
        total = int(total_row["n"]) if total_row else 0
        rows = self.db.query(
            f"SELECT * FROM students{where} ORDER BY grade, class_name, student_id LIMIT ? OFFSET ?",
            [*params, limit, offset],
        )
        return total, [self._row_to_student(r) for r in rows]

    def all(self, grade: str = "", class_name: str = "") -> list[Student]:
        where, params = self._where("", grade, class_name)
        rows = self.db.query(f"SELECT * FROM students{where} ORDER BY grade, class_name, student_id", params)
        return [self._row_to_student(r) for r in rows]

    def lite(self, grade: str = "", class_name: str = "") -> list[dict[str, str]]:
        """只取学号/姓名/年级/班级（不解密），用于核对、匹配等批量场景。"""
        where, params = self._where("", grade, class_name)
        return self.db.query(
            f"SELECT student_id, name, grade, class_name, major FROM students{where} ORDER BY grade, class_name, student_id",
            params,
        )

    def count(self) -> int:
        row = self.db.query_one("SELECT COUNT(*) AS n FROM students")
        return int(row["n"]) if row else 0

    def groups(self) -> list[dict[str, Any]]:
        """按年级、班级分组统计人数。"""
        rows = self.db.query(
            "SELECT grade, class_name, COUNT(*) AS n FROM students GROUP BY grade, class_name ORDER BY grade, class_name"
        )
        result: dict[str, dict[str, Any]] = {}
        for r in rows:
            g = result.setdefault(r["grade"], {"grade": r["grade"], "count": 0, "classes": []})
            g["classes"].append({"class_name": r["class_name"], "count": r["n"]})
            g["count"] += r["n"]
        return list(result.values())

    def extra_keys(self, students: list[Student]) -> list[str]:
        keys: list[str] = []
        for s in students:
            for k in s.extra:
                if k not in keys:
                    keys.append(k)
        return keys

    # ---------------------------------------------------------- 导出

    def export(
        self,
        path: Path,
        labels: dict[str, str],
        grade: str = "",
        class_name: str = "",
        mask: bool = True,
        mask_names: bool = False,
    ) -> Path:
        students = self.all(grade, class_name)
        extra_keys = self.extra_keys(students)
        headers = [labels.get(f, f) for f in ALL_FIELDS] + extra_keys
        rows: list[list[Any]] = []
        for s in students:
            data = s.masked() if mask else s.to_dict()
            if mask_names:
                data["name"] = mask_name(s.name)
            rows.append([data[f] for f in ALL_FIELDS] + [s.extra.get(k, "") for k in extra_keys])
        text_cols = {labels.get(f, f) for f in TEXT_FIELDS}
        return write_xlsx(path, [SheetSpec(title=labels.get("roster_sheet", "名单"), headers=headers, rows=rows, text_columns=text_cols)])
