"""父母手机号：加密存储、脱敏显示、导入识别、旧数据库升级、旧备份恢复。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient

from counselor_toolbox.context import AppContext
from counselor_toolbox.core.backup import collect, restore
from counselor_toolbox.core.columns import AliasBook
from counselor_toolbox.core.roster import EXTRA, Student, suggest_mapping
from counselor_toolbox.core.table_io import read_table_path
from counselor_toolbox.storage.db import Database

FATHER, MOTHER = "10011112222", "10033334444"


def test_parent_phones_encrypted_and_masked(client: TestClient, ctx: AppContext) -> None:
    ctx.roster.upsert(Student(student_id="S1", name="甲", phone="10012345678", father_phone=FATHER, mother_phone=MOTHER))
    blob = repr(ctx.db.query("SELECT * FROM students"))
    assert FATHER not in blob and MOTHER not in blob  # 数据库里只有密文
    item = client.get("/api/roster").json()["items"][0]
    assert item["father_phone"] == "100****2222" and item["mother_phone"] == "100****4444"
    full = client.get("/api/roster/student/S1").json()
    assert (full["father_phone"], full["mother_phone"]) == (FATHER, MOTHER)
    body = {**full, "mother_phone": ""}
    assert client.put("/api/roster/student/S1", json=body).status_code == 200
    assert ctx.roster.get("S1").mother_phone == "" and ctx.roster.get("S1").father_phone == FATHER
    keys = [f["key"] for f in client.get("/api/roster/fields").json()]
    assert keys.index("phone") < keys.index("father_phone") < keys.index("mother_phone") < keys.index("id_number")


def test_parent_phone_columns_recognized(aliases: AliasBook, examples: Path, ctx: AppContext) -> None:
    for header in ("父亲电话", "爸爸手机号", "父亲联系方式（手机）"):
        assert aliases.group_of(header) == "father_phone", header
    for header in ("母亲联系方式", "妈妈电话", "母亲手机号码"):
        assert aliases.group_of(header) == "mother_phone", header
    assert aliases.group_of("联系电话") == "phone"  # 本人电话不受影响
    table = read_table_path(examples / "名单" / "学生名单.xlsx", ctx.aliases().all_aliases())
    mapping = suggest_mapping(table.headers, ctx.aliases())
    assert mapping["父亲电话"] == "father_phone" and mapping["母亲联系方式"] == "mother_phone"
    assert mapping["政治面貌"] == EXTRA
    ctx.roster.import_table(table, mapping)
    students = ctx.roster.all()
    assert sum(1 for s in students if s.father_phone.startswith("100")) > 100
    assert any(not s.father_phone or not s.mother_phone for s in students)  # 演示数据里有只填一位家长的


def test_export_keeps_parent_phones_as_text(ctx: AppContext, tmp_path: Path) -> None:
    ctx.roster.upsert(Student(student_id="S1", name="甲", father_phone=FATHER, mother_phone=MOTHER))
    path = ctx.roster.export(tmp_path / "out.xlsx", ctx.field_labels(), mask=False)
    ws = openpyxl.load_workbook(path).active
    headers = [c.value for c in ws[1]]
    row = dict(zip(headers, [c.value for c in ws[2]], strict=False))
    assert row["父亲手机号"] == FATHER and row["母亲手机号"] == MOTHER
    masked = ctx.roster.export(tmp_path / "masked.xlsx", ctx.field_labels(), mask=True)
    values = [c.value for c in openpyxl.load_workbook(masked).active[2]]
    assert FATHER not in values and "100****2222" in values


def test_old_database_is_upgraded(tmp_path: Path) -> None:
    """旧版本（没有父母手机号列）的数据库打开后自动补列，原有数据不变。"""
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE students (student_id TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', gender TEXT NOT NULL DEFAULT '',
            grade TEXT NOT NULL DEFAULT '', class_name TEXT NOT NULL DEFAULT '', major TEXT NOT NULL DEFAULT '',
            dormitory TEXT NOT NULL DEFAULT '', phone_enc TEXT, id_number_enc TEXT, notes_enc TEXT, extra_enc TEXT,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO meta VALUES ('schema_version', '1');
        INSERT INTO students(student_id, name, created_at, updated_at) VALUES ('S1', '甲', 'x', 'x');
    """)
    conn.commit()
    conn.close()
    db = Database(path)
    try:
        row = db.query_one("SELECT * FROM students WHERE student_id='S1'")
        assert row is not None and row["name"] == "甲" and row["father_phone_enc"] is None
        assert db.query_one("SELECT value FROM meta WHERE key='schema_version'") == {"value": "2"}
    finally:
        db.close()
    Database(path).close()  # 再次打开不会重复加列


def test_backup_with_and_without_parent_phones(ctx: AppContext) -> None:
    ctx.roster.upsert(Student(student_id="S1", name="甲", father_phone=FATHER, mother_phone=MOTHER))
    data = collect(ctx.db, ctx.cipher)
    assert data["students"][0]["father_phone"] == FATHER
    restore(ctx.db, ctx.cipher, data)
    assert ctx.roster.get("S1").mother_phone == MOTHER
    # 旧版本生成的备份没有这两个字段
    old = {**data, "students": [{k: v for k, v in data["students"][0].items() if k not in ("father_phone", "mother_phone")}]}
    restore(ctx.db, ctx.cipher, old)
    s = ctx.roster.get("S1")
    assert s.name == "甲" and s.father_phone == "" and s.mother_phone == ""


def test_custom_alias_table_gets_new_groups(ctx: AppContext) -> None:
    """用户以前改过别名表（里面没有父母手机号），升级后仍能识别新字段，且保留用户自己的修改。"""
    ctx.settings.set("column_aliases", {"groups": {
        "student_id": {"label": "学号", "aliases": ["学号", "学生号码"]},
        "name": {"label": "姓名", "aliases": ["姓名"]},
    }})
    book = ctx.aliases()
    assert book.group_of("学生号码") == "student_id"
    assert book.group_of("父亲电话") == "father_phone" and ctx.field_labels()["mother_phone"] == "母亲手机号"
