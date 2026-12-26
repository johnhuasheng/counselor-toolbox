"""文件批量整理：识别文件属于哪位学生 → 按规则重命名 → 按学生/班级归档 → 对照名单找出缺交。

安全原则：**原文件永不改动**，整理结果复制到新的目标文件夹；先预览、确认后再执行。

识别规则（按顺序）：
1. 文件名中包含名单里的学号（前后不是数字）→ 确定；
2. 否则文件名中包含名单里的姓名（取最长匹配，如"张三丰"优先于"张三"）；
   如果该姓名在名单中有多人同名 → 标记为"无法确定"，需要人工处理。
"""

from __future__ import annotations

import re
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from ..errors import UserError
from .submission import StudentLite
from .textutil import clean_name, fill_pattern, sanitize_filename, unique_name

ARCHIVE_MODES = ("none", "student", "class")
IGNORED_FILES = {"thumbs.db", ".ds_store", "desktop.ini"}


@dataclass
class PlannedFile:
    source: str  # 相对源文件夹的路径
    status: str  # matched / ambiguous / unmatched
    student_id: str = ""
    name: str = ""
    class_name: str = ""
    target: str = ""  # 相对目标文件夹的路径（未匹配的放入"未识别"文件夹）
    candidates: list[str] = field(default_factory=list)


@dataclass
class OrganizePlan:
    source_dir: str
    target_dir: str
    files: list[PlannedFile]
    missing: list[StudentLite]
    counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def list_files(source: Path, recursive: bool) -> list[Path]:
    if not source.is_dir():
        raise UserError("errors.folder_not_found", path=str(source))
    iterator = source.rglob("*") if recursive else source.glob("*")
    files = [
        p for p in iterator
        if p.is_file() and p.name.lower() not in IGNORED_FILES and not p.name.startswith(("~$", "."))
    ]
    return sorted(files, key=lambda p: str(p).lower())


class StudentMatcher:
    def __init__(self, roster: list[StudentLite]) -> None:
        self.by_id = {s["student_id"]: s for s in roster if s["student_id"]}
        self.by_name: dict[str, list[StudentLite]] = {}
        for s in roster:
            name = clean_name(s["name"])
            if len(name) >= 2:
                self.by_name.setdefault(name, []).append(s)
        ids = sorted(self.by_id, key=len, reverse=True)
        self._id_re = re.compile("(?<!\\d)(" + "|".join(map(re.escape, ids)) + ")(?!\\d)") if ids else None
        names = sorted(self.by_name, key=len, reverse=True)
        self._name_re = re.compile("|".join(map(re.escape, names))) if names else None

    def match_path(self, rel: Path) -> tuple[str, list[StudentLite]]:
        """先看文件名；认不出来再依次看所在文件夹名（由近到远），
        适配"2023010101-张三/申请表.docx"这类按学生分文件夹提交的情况。"""
        status, people = self.match(rel.stem)
        if status != "unmatched":
            return status, people
        for folder in reversed(rel.parent.parts):
            status, people = self.match(folder)
            if status != "unmatched":
                return status, people
        return "unmatched", []

    def match(self, filename: str) -> tuple[str, list[StudentLite]]:
        """返回 (状态, 候选学生)。状态：matched / ambiguous / unmatched。"""
        filename = clean_name(filename)
        if self._id_re is not None:
            ids = {m.group(1) for m in self._id_re.finditer(filename)}
            if len(ids) == 1:
                return "matched", [self.by_id[ids.pop()]]
            if len(ids) > 1:
                return "ambiguous", [self.by_id[i] for i in sorted(ids)]
        if self._name_re is not None:
            names = {m.group(0) for m in self._name_re.finditer(filename)}
            # 去掉被更长姓名包含的匹配（"张三丰"里的"张三"）
            names = {n for n in names if not any(n != other and n in other for other in names)}
            if len(names) == 1:
                people = self.by_name[names.pop()]
                return ("matched" if len(people) == 1 else "ambiguous"), people
            if len(names) > 1:
                return "ambiguous", [p for n in sorted(names) for p in self.by_name[n]]
        return "unmatched", []


def plan_organize(
    source_dir: Path,
    target_dir: Path,
    roster: list[StudentLite],
    pattern: str,
    material: str,
    archive_mode: str = "none",
    recursive: bool = False,
    unmatched_folder: str = "未识别",
) -> OrganizePlan:
    if archive_mode not in ARCHIVE_MODES:
        archive_mode = "none"
    source_dir = source_dir.expanduser()
    target_dir = target_dir.expanduser()
    if source_dir.resolve() == target_dir.resolve():
        raise UserError("errors.organize_same_folder")
    if recursive and target_dir.resolve().is_relative_to(source_dir.resolve()):
        raise UserError("errors.organize_target_inside")
    files = [f for f in list_files(source_dir, recursive) if not f.resolve().is_relative_to(target_dir.resolve())]
    if not files:
        raise UserError("errors.organize_no_files")
    matcher = StudentMatcher(roster)
    # 目标文件夹里已有的文件（例如上次整理的结果）也算"已占用"，新文件自动加 (2)，绝不覆盖
    used: set[str] = set()
    if target_dir.is_dir():
        used = {p.relative_to(target_dir).as_posix().lower() for p in target_dir.rglob("*") if p.is_file()}
    planned: list[PlannedFile] = []
    found_ids: set[str] = set()
    for index, path in enumerate(files, start=1):
        rel_path = path.relative_to(source_dir)
        rel = str(rel_path)
        status, people = matcher.match_path(rel_path)
        item = PlannedFile(source=rel, status=status)
        if status == "matched":
            s = people[0]
            found_ids.add(s["student_id"])
            item.student_id, item.name, item.class_name = s["student_id"], s["name"], s.get("class_name", "")
            values = {
                "学号": s["student_id"], "姓名": s["name"], "班级": s.get("class_name", ""),
                "年级": s.get("grade", ""), "专业": s.get("major", ""), "材料名": material,
                "原文件名": path.stem, "序号": str(index),
            }
            stem = sanitize_filename(fill_pattern(pattern, values) or path.stem)
            if archive_mode == "student":
                folder = sanitize_filename(f"{s['student_id']}-{s['name']}")
            elif archive_mode == "class":
                folder = sanitize_filename(s.get("class_name") or "-")
            else:
                folder = ""
            filename = stem + path.suffix.lower()
            item.target = unique_name(f"{folder}/{filename}" if folder else filename, used)
        else:
            item.candidates = [f"{p['student_id']} {p['name']}" for p in people]
            item.target = unique_name(f"{unmatched_folder}/{path.name}", used)
        planned.append(item)
    missing = [s for s in roster if s["student_id"] not in found_ids]
    counts = {
        "total": len(planned),
        "matched": sum(1 for p in planned if p.status == "matched"),
        "ambiguous": sum(1 for p in planned if p.status == "ambiguous"),
        "unmatched": sum(1 for p in planned if p.status == "unmatched"),
        "students_found": len(found_ids),
        "students_missing": len(missing),
    }
    return OrganizePlan(str(source_dir), str(target_dir), planned, missing, counts)


def execute_plan(plan: OrganizePlan) -> int:
    """按计划复制文件（不移动、不改原文件），返回复制的数量。"""
    source = Path(plan.source_dir)
    target = Path(plan.target_dir)
    try:
        target.mkdir(parents=True, exist_ok=True)
        count = 0
        for item in plan.files:
            dest = _free_path(target / item.target)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / item.source, dest)
            count += 1
    except PermissionError as exc:
        raise UserError("errors.organize_permission") from exc
    except OSError as exc:
        raise UserError("errors.organize_copy_failed") from exc
    return count


def _free_path(dest: Path) -> Path:
    """预览之后目标文件夹里又出现了同名文件时，换一个不冲突的名字，保证不覆盖任何已有文件。"""
    if not dest.exists():
        return dest
    m = re.fullmatch(r"(.*)\((\d+)\)", dest.stem)  # 已经是"xx(3)"时接着编号，避免"xx(3)(2)"
    base, n = (m.group(1), int(m.group(2)) + 1) if m else (dest.stem, 2)
    candidate = dest.with_name(f"{base}({n}){dest.suffix}")
    while candidate.exists():
        n += 1
        candidate = dest.with_name(f"{base}({n}){dest.suffix}")
    return candidate
