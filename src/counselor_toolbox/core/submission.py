"""提交核对与催交：对照名单找出未提交的学生，生成可直接粘贴到聊天软件的提醒文本。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from ..i18n import safe_format
from .columns import AliasBook
from .roster import clean_id
from .table_io import Table
from .textutil import clean_name

StudentLite = dict[str, str]  # student_id / name / grade / class_name


@dataclass
class CheckResult:
    expected: int
    submitted: list[StudentLite]
    missing: list[StudentLite]
    unknown: list[dict[str, str]]  # 提交表里有、名单里找不到的
    ambiguous: list[dict[str, str]]  # 只有姓名且名单中有同名的
    matched_by: str  # student_id / name
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def check_submissions(
    roster: list[StudentLite],
    tables: list[Table],
    aliases: AliasBook,
) -> CheckResult:
    """在提交表格中寻找学号列（优先）或姓名列，与名单比对。"""
    by_id = {s["student_id"]: s for s in roster}
    by_name: dict[str, list[StudentLite]] = {}
    for s in roster:
        by_name.setdefault(clean_name(s["name"]), []).append(s)

    found: set[str] = set()
    unknown: list[dict[str, str]] = []
    ambiguous: list[dict[str, str]] = []
    used_id = False
    for table in tables:
        id_col = aliases.find_column(table.headers, "student_id")
        name_col = aliases.find_column(table.headers, "name")
        if id_col is None and name_col is None:
            from ..errors import UserError

            raise UserError("errors.check_no_key_column", name=table.source_name)
        used_id = used_id or id_col is not None
        for record in table.records():
            sid = clean_id(record.get(id_col, "")) if id_col else ""
            name = clean_name(record.get(name_col, "")) if name_col else ""
            if sid and sid in by_id:
                found.add(sid)
                continue
            if name and not sid:
                same = by_name.get(name, [])
                if len(same) == 1:
                    found.add(same[0]["student_id"])
                    continue
                if len(same) > 1:
                    ambiguous.append({"student_id": "", "name": name, "source": table.source_name})
                    continue
            if sid or name:
                # 学号对不上但姓名能唯一对上：多半是学号填错了，提示用户核实（不自动算作已交）
                same = by_name.get(name, []) if name else []
                hint = same[0]["student_id"] if len(same) == 1 else ""
                unknown.append({"student_id": sid, "name": name, "source": table.source_name, "hint_student_id": hint})
    submitted = [s for s in roster if s["student_id"] in found]
    missing = [s for s in roster if s["student_id"] not in found]
    return CheckResult(
        expected=len(roster),
        submitted=submitted,
        missing=missing,
        unknown=unknown,
        ambiguous=ambiguous,
        matched_by="student_id" if used_id else "name",
    )


def format_names(missing: list[StudentLite], style: str) -> str:
    """名单格式：by_class（按班级分行）、at（@姓名，适合群聊）、plain（顿号分隔）。"""
    if style == "at":
        return " ".join(f"@{s['name']}" for s in missing)
    if style == "plain":
        return "、".join(s["name"] for s in missing)
    groups: dict[str, list[str]] = {}
    for s in missing:
        groups.setdefault(s.get("class_name") or "-", []).append(s["name"])
    return "\n".join(f"{cls}（{len(names)}人）：{'、'.join(names)}" for cls, names in groups.items())


def build_reminder(
    missing: list[StudentLite],
    template: str,
    style: str = "by_class",
    task: str = "",
    deadline: str = "",
    deadline_template: str = "（截止时间：{deadline}）",
) -> str:
    """用模板生成提醒文本。模板可用 {count} {task} {deadline} {names} 四个变量。"""
    deadline_part = safe_format(deadline_template, deadline=deadline) if deadline else ""
    return safe_format(
        template,
        count=len(missing),
        task=task or "",
        deadline=deadline_part,
        names=format_names(missing, style),
    ).strip()
