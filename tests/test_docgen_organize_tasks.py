"""批量生成文档、文件整理、截止日期看板。"""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from docx import Document

from counselor_toolbox.core.deadlines import TaskRepo, classify
from counselor_toolbox.core.docgen import find_placeholders, generate_batch, render_document
from counselor_toolbox.core.organizer import execute_plan, plan_organize
from counselor_toolbox.errors import UserError
from counselor_toolbox.sample_data import make_students, template_docx
from counselor_toolbox.storage.db import Database

THRESHOLDS = {"urgent_hours": 24, "soon_days": 3, "upcoming_days": 7}


def _doc_text(data: bytes) -> str:
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        parts += [c.text for row in table.rows for c in row.cells]
    parts += [p.text for p in doc.sections[0].header.paragraphs]
    return "\n".join(parts)


def test_placeholders_found_even_when_split_across_runs() -> None:
    names = find_placeholders(template_docx())
    assert names[0] == "姓名" and "今天" in names
    assert {"学号", "专业", "年级", "班级", "宿舍", "辅导员", "年", "月", "日"} <= set(names)


def test_render_keeps_formatting_and_fills_everywhere() -> None:
    out = render_document(template_docx(), {"姓名": "测试生", "学号": "001", "宿舍": "1栋101", "今天": "某日"})
    text = _doc_text(out)
    assert "兹证明 测试生（学号：001）" in text
    assert "1栋101" in text and "某日" in text and "{{" not in text
    para = next(p for p in Document(io.BytesIO(out)).paragraphs if "测试生" in p.text)
    bold_run = next(r for r in para.runs if "测试生" in r.text)
    assert bold_run.bold  # 沿用占位符的加粗格式


def test_fullwidth_braces() -> None:
    doc = Document()
    doc.add_paragraph("你好，｛｛姓名｝｝同学")
    buf = io.BytesIO()
    doc.save(buf)
    assert "你好，甲同学" in _doc_text(render_document(buf.getvalue(), {"姓名": "甲"}))


def test_generate_batch(tmp_path: Path) -> None:
    records = [{"学号": "001", "姓名": "甲"}, {"学号": "002", "姓名": "乙"}, {"学号": "002", "姓名": "乙"}]
    result = generate_batch(
        template_docx(), records, tmp_path, "{学号}-{姓名}-证明", {"辅导员": "王老师"}, today=date(2024, 3, 1)
    )
    names = sorted(p.name for p in result.files)
    assert names == ["001-甲-证明.docx", "002-乙-证明(2).docx", "002-乙-证明.docx"]
    text = _doc_text((tmp_path / "001-甲-证明.docx").read_bytes())
    assert "王老师" in text and "2024年3月1日" in text and "2024年3月1日日" not in text
    assert "专业" in result.missing_placeholders  # 记录里没有专业列
    with pytest.raises(UserError):
        generate_batch(template_docx(), [], tmp_path, "{学号}")


def _roster() -> list[dict[str, str]]:
    return [
        {"student_id": s.student_id, "name": s.name, "grade": s.grade, "class_name": s.class_name, "major": s.major}
        for s in make_students() if s.class_name == "计科2301班"
    ]


def test_organize_plan_and_execute(examples: Path, tmp_path: Path) -> None:
    source = examples / "文件整理" / "心得体会"
    before = sorted(p.name for p in source.iterdir())
    target = tmp_path / "out"
    plan = plan_organize(source, target, _roster(), "{学号}-{姓名}-{材料名}", "心得体会", "student")
    assert plan.counts["matched"] == 25 and plan.counts["unmatched"] == 2
    assert plan.counts["students_missing"] == 5
    matched = [f for f in plan.files if f.status == "matched"]
    assert all(f.target.startswith(f"{f.student_id}-{f.name}/{f.student_id}-{f.name}-心得体会") for f in matched)
    copied = execute_plan(plan)
    assert copied == 27
    assert sorted(p.name for p in source.iterdir()) == before  # 原文件不动
    assert (target / "未识别" / "新建文本文档.txt").exists()


def test_organize_guards(examples: Path, tmp_path: Path) -> None:
    source = examples / "文件整理" / "心得体会"
    with pytest.raises(UserError):
        plan_organize(source, source, _roster(), "{学号}", "x")
    with pytest.raises(UserError):
        plan_organize(tmp_path / "nope", tmp_path / "o", _roster(), "{学号}", "x")
    with pytest.raises(UserError):
        plan_organize(source, source / "sub", _roster(), "{学号}", "x", recursive=True)


def test_name_matching_prefers_longest_and_flags_duplicates(tmp_path: Path) -> None:
    roster = [
        {"student_id": "1", "name": "张三", "class_name": "A"},
        {"student_id": "2", "name": "张三丰", "class_name": "A"},
        {"student_id": "3", "name": "李四", "class_name": "A"},
        {"student_id": "4", "name": "李四", "class_name": "B"},
        {"student_id": "11", "name": "王五", "class_name": "B"},
    ]
    src = tmp_path / "src"
    src.mkdir()
    for name in ("张三丰作业.txt", "李四作业.txt", "11号作业.txt", "作业-11.txt"):
        (src / name).write_text("x", encoding="utf-8")
    plan = plan_organize(src, tmp_path / "o", roster, "{学号}-{姓名}", "作业")
    status = {f.source: (f.status, f.student_id) for f in plan.files}
    assert status["张三丰作业.txt"] == ("matched", "2")
    assert status["李四作业.txt"][0] == "ambiguous"
    assert status["作业-11.txt"] == ("matched", "11")


def test_task_classification_and_crud() -> None:
    now = datetime(2024, 10, 1, 12, 0)
    assert classify(now - timedelta(hours=1), False, now, THRESHOLDS)[0] == "overdue"
    assert classify(now + timedelta(hours=5), False, now, THRESHOLDS)[0] == "urgent"
    assert classify(now + timedelta(days=2), False, now, THRESHOLDS)[0] == "soon"
    assert classify(now + timedelta(days=6), False, now, THRESHOLDS)[0] == "upcoming"
    assert classify(now + timedelta(days=30), False, now, THRESHOLDS)[0] == "later"
    assert classify(now - timedelta(days=1), True, now, THRESHOLDS)[0] == "done"

    repo = TaskRepo(Database(":memory:"))
    a = repo.create("交材料", "2024-10-01 18:00")
    repo.create("开会", "2024-10-10")
    tasks = repo.list(THRESHOLDS, now)
    assert [t.title for t in tasks] == ["交材料", "开会"]
    assert tasks[0].level == "urgent" and tasks[1].due_at == "2024-10-10 23:59"
    repo.set_done(a, True)
    assert repo.summary(THRESHOLDS, now)["done"] == 1
    repo.update(a, "交材料（改）", "2024-10-02 09:00")
    repo.delete(a)
    with pytest.raises(UserError):
        repo.delete(a)
    with pytest.raises(UserError):
        repo.create("", "2024-10-01")
    with pytest.raises(UserError):
        repo.create("x", "明天")
