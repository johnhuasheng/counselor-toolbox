"""数据备份与迁移。

备份文件（.ctbak）= 全部数据（敏感字段先解密）→ JSON → 压缩 → 用户密码加密（scrypt + AES-256-GCM）。
因此备份不依赖本机的 key.bin，换电脑只需"备份文件 + 密码"。
恢复时：先把当前数据库和密钥另存到数据目录 backups/ 下，再在一个事务里整体替换，失败则全部回滚。
"""

from __future__ import annotations

import json
import shutil
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import __version__
from ..errors import UserError
from ..security.crypto import FieldCipher, decrypt_backup, encrypt_backup
from ..storage.db import Database
from .roster import PLAIN_FIELDS, SECRET_FIELDS

FORMAT = "counselor-toolbox-backup"
FORMAT_VERSION = 1


def collect(db: Database, cipher: FieldCipher) -> dict[str, Any]:
    students = []
    for row in db.query("SELECT * FROM students ORDER BY student_id"):
        extra = cipher.decrypt(row["extra_enc"])
        students.append({
            "student_id": row["student_id"], "name": row["name"], "gender": row["gender"], "grade": row["grade"],
            "class_name": row["class_name"], "major": row["major"], "dormitory": row["dormitory"],
            **{f: cipher.decrypt(row[f"{f}_enc"]) for f in SECRET_FIELDS},
            "extra": json.loads(extra) if extra else {},
            "created_at": row["created_at"], "updated_at": row["updated_at"],
        })
    records = []
    for row in db.query("SELECT * FROM records ORDER BY id"):
        records.append({
            "student_id": row["student_id"], "kind": row["kind"], "occurred_on": row["occurred_on"], "end_on": row["end_on"],
            "title": cipher.decrypt(row["title_enc"]), "content": cipher.decrypt(row["content_enc"]),
            "created_at": row["created_at"], "updated_at": row["updated_at"],
        })
    return {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "app_version": __version__,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "students": students,
        "records": records,
        "tasks": db.query("SELECT title, description, due_at, done, done_at, created_at FROM tasks ORDER BY id"),
        "settings": db.query("SELECT key, value FROM settings"),
        "scoring_configs": db.query("SELECT name, config_json, updated_at FROM scoring_configs ORDER BY id"),
    }


def export_backup(db: Database, cipher: FieldCipher, password: str) -> bytes:
    payload = json.dumps(collect(db, cipher), ensure_ascii=False).encode("utf-8")
    return encrypt_backup(zlib.compress(payload, 9), password)


def read_backup(blob: bytes, password: str) -> dict[str, Any]:
    raw = decrypt_backup(blob, password)
    try:
        data: dict[str, Any] = json.loads(zlib.decompress(raw).decode("utf-8"))
    except (zlib.error, ValueError) as exc:
        raise UserError("errors.backup_invalid_file") from exc
    if data.get("format") != FORMAT:
        raise UserError("errors.backup_invalid_file")
    if int(data.get("version", 0)) > FORMAT_VERSION:
        raise UserError("errors.backup_version")
    return data


def snapshot(db: Database, data_dir: Path) -> Path:
    """恢复前把当前数据（加密状态）另存一份，万一导错了还能找回。"""
    target = data_dir / "backups" / f"pre-restore-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    target.mkdir(parents=True, exist_ok=True)
    db.backup_to(target / "toolbox.db")
    key = data_dir / "key.bin"
    if key.exists():
        shutil.copy2(key, target / "key.bin")
    return target


def restore(db: Database, cipher: FieldCipher, data: dict[str, Any]) -> dict[str, int]:
    enc = cipher.encrypt
    now = datetime.now().isoformat(timespec="seconds")
    with db.transaction() as conn:
        for table in ("students", "records", "tasks", "settings", "scoring_configs"):
            conn.execute(f"DELETE FROM {table}")
        for s in data.get("students", []):
            # 旧版本的备份没有父母手机号等新字段，按空值处理
            columns = [*PLAIN_FIELDS, *(f"{f}_enc" for f in SECRET_FIELDS), "extra_enc", "created_at", "updated_at"]
            conn.execute(
                f"INSERT INTO students({', '.join(columns)}) VALUES({', '.join('?' * len(columns))})",
                (s["student_id"], *(s.get(f, "") for f in PLAIN_FIELDS[1:]), *(enc(s.get(f)) for f in SECRET_FIELDS),
                 enc(json.dumps(s["extra"], ensure_ascii=False)) if s.get("extra") else None,
                 s.get("created_at") or now, s.get("updated_at") or now),
            )
        for r in data.get("records", []):
            conn.execute(
                """INSERT INTO records(student_id, kind, occurred_on, end_on, title_enc, content_enc, created_at, updated_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (r["student_id"], r["kind"], r["occurred_on"], r.get("end_on"), enc(r.get("title")), enc(r.get("content")),
                 r.get("created_at") or now, r.get("updated_at") or now),
            )
        for t in data.get("tasks", []):
            conn.execute(
                "INSERT INTO tasks(title, description, due_at, done, done_at, created_at) VALUES(?,?,?,?,?,?)",
                (t["title"], t.get("description", ""), t["due_at"], int(t.get("done", 0)), t.get("done_at"), t.get("created_at") or now),
            )
        for s in data.get("settings", []):
            conn.execute("INSERT INTO settings(key, value) VALUES(?,?)", (s["key"], s["value"]))
        for c in data.get("scoring_configs", []):
            conn.execute(
                "INSERT INTO scoring_configs(name, config_json, updated_at) VALUES(?,?,?)",
                (c["name"], c["config_json"], c.get("updated_at") or now),
            )
    return {
        "students": len(data.get("students", [])),
        "records": len(data.get("records", [])),
        "tasks": len(data.get("tasks", [])),
    }
