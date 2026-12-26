"""多表合并与提交核对。"""

from __future__ import annotations

from pathlib import Path

from counselor_toolbox.core.columns import AliasBook
from counselor_toolbox.core.merge import merge_tables, propose_mapping
from counselor_toolbox.core.submission import build_reminder, check_submissions, format_names
from counselor_toolbox.core.table_io import Table, read_table_path
from counselor_toolbox.sample_data import make_students

MERGE_FILES = ["计科2301班-报名汇总.xlsx", "计科2302班.xlsx", "软工2301班.csv", "计科2401班.xlsx"]


def _tables(examples: Path, aliases: AliasBook) -> list[Table]:
    return [read_table_path(examples / "合并" / name, aliases.all_aliases()) for name in MERGE_FILES]


def _accept(proposal) -> list[dict[str, str | None]]:  # type: ignore[no-untyped-def]
    return [{p.source: p.target for p in file} for file in proposal.files]


def test_proposal_matches_aliases_and_flags_similar(examples: Path, aliases: AliasBook) -> None:
    tables = _tables(examples, aliases)
    proposal = propose_mapping(tables, aliases)
    assert proposal.targets[:4] == ["学号", "姓名", "班级", "提交时间"]
    f2 = {p.source: p for p in proposal.files[1]}
    assert f2["学生学号"].target == "学号" and f2["学生学号"].confidence == "alias"
    assert f2["填写时间"].target == "提交时间"
    assert f2["是否参加活动"].target == "是否参加" and f2["是否参加活动"].needs_confirm
    f3 = {p.source: p for p in proposal.files[2]}
    assert f3["学号（必填）"].target == "学号" and not f3["学号（必填）"].needs_confirm
    assert proposal.dedupe_key == "学号" and proposal.time_column == "提交时间"
    # 第一份表的列都不需要确认
    assert not any(p.needs_confirm for p in proposal.files[0])


def test_merge_dedupes_keeping_latest(examples: Path, aliases: AliasBook) -> None:
    tables = _tables(examples, aliases)
    proposal = propose_mapping(tables, aliases)
    result = merge_tables(tables, _accept(proposal), dedupe_key="学号", time_column="提交时间")
    students = make_students()
    c2302 = [s for s in students if s.class_name == "计科2302班"]
    keys = [r[0] for r in result.rows]
    assert len(keys) == len(set(keys)), "去重后学号应唯一"
    # 2302 班第一位同学提交了两次，保留时间较晚、选"是"的那条
    row = next(r for r in result.rows if r[0] == c2302[0].student_id)
    assert row[result.headers.index("是否参加")] == "是"
    dup_keys = {d.key for d in result.duplicates}
    assert c2302[0].student_id in dup_keys
    # 2301 班第一位同学在 2401 班的表里又交了一次（无时间列）→ 有时间的那次更"新"? 不，无时间视为最旧
    wrong = [s for s in students if s.class_name == "计科2301班"][0]
    assert wrong.student_id in dup_keys
    assert result.headers[-1] == "来源文件"
    assert result.total_input_rows == sum(len(t.rows) for t in tables)


def test_merge_ignore_column_and_no_dedupe(aliases: AliasBook) -> None:
    a = Table(headers=["学号", "备注"], rows=[["1", "x"], ["1", "y"]], source_name="a")
    result = merge_tables([a], [{"学号": "学号", "备注": None}], dedupe_key=None)
    assert result.headers == ["学号", "来源文件"] and len(result.rows) == 2
    result2 = merge_tables([a], [{"学号": "学号", "备注": "备注"}], dedupe_key="学号")
    assert len(result2.rows) == 1 and result2.rows[0][1] == "y"  # 同一文件后面的行更新


def test_file_order_decides_latest_without_time() -> None:
    old = Table(headers=["学号", "v"], rows=[["1", "old"]], source_name="old")
    new = Table(headers=["学号", "v"], rows=[["1", "new"]], source_name="new")
    mapping = [{"学号": "学号", "v": "v"}] * 2
    # 上传顺序 new, old；但按修改时间 old 更早
    result = merge_tables([new, old], mapping, file_order=[1, 0], dedupe_key="学号")
    assert result.rows[0][1] == "new"


def test_check_submissions_and_reminder(examples: Path, aliases: AliasBook) -> None:
    students = make_students()
    roster = [
        {"student_id": s.student_id, "name": s.name, "grade": s.grade, "class_name": s.class_name}
        for s in students if s.class_name == "计科2301班"
    ]
    tables = [read_table_path(examples / "合并" / MERGE_FILES[0], aliases.all_aliases())]
    result = check_submissions(roster, tables, aliases)
    assert result.expected == 30 and len(result.missing) == 3 and len(result.submitted) == 27
    text = build_reminder(result.missing, "共{count}人未交「{task}」{deadline}\n{names}", "by_class", "报名表", "周五", "（{deadline}）")
    assert "共3人未交「报名表」（周五）" in text and "计科2301班（3人）" in text
    assert format_names(result.missing, "at").count("@") == 3


def test_check_reports_unknown_and_name_only(aliases: AliasBook) -> None:
    roster = [
        {"student_id": "1", "name": "张三", "class_name": "A"},
        {"student_id": "2", "name": "李四", "class_name": "A"},
        {"student_id": "3", "name": "李四", "class_name": "B"},
    ]
    by_id = Table(headers=["学号", "姓名"], rows=[["1", "张三"], ["9", "王五"], ["8", "张三"]], source_name="x")
    result = check_submissions(roster, [by_id], aliases)
    assert [s["student_id"] for s in result.submitted] == ["1"]
    assert {u["student_id"] for u in result.unknown} == {"9", "8"}
    assert next(u for u in result.unknown if u["student_id"] == "8")["hint_student_id"] == "1"
    by_name = Table(headers=["姓名"], rows=[["张三"], ["李四"]], source_name="y")
    result2 = check_submissions(roster, [by_name], aliases)
    assert result2.matched_by == "name" and len(result2.ambiguous) == 1
