"""表格读取（表头定位、合并单元格、编码）与学生名单管理。"""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
import pytest

from counselor_toolbox.context import AppContext
from counselor_toolbox.core.columns import AliasBook, normalize, similarity
from counselor_toolbox.core.roster import EXTRA, Student, suggest_mapping
from counselor_toolbox.core.table_io import read_table, read_table_path
from counselor_toolbox.core.textutil import cell_to_text, fill_pattern, parse_datetime, unique_name
from counselor_toolbox.errors import UserError


def _xlsx(rows: list[list[object]], merges: list[str] = ()) -> bytes:  # type: ignore[assignment]
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    for m in merges:
        ws.merge_cells(m)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_cell_to_text_and_dates() -> None:
    assert cell_to_text(2023010101.0) == "2023010101"
    assert cell_to_text(85.5) == "85.5"
    assert cell_to_text(None) == ""
    assert parse_datetime("2024/10/08 15:39").hour == 15  # type: ignore[union-attr]
    assert parse_datetime("2024年3月1日 8:05").minute == 5  # type: ignore[union-attr]
    assert parse_datetime("不是日期") is None


def test_filename_helpers() -> None:
    used: set[str] = set()
    assert unique_name("a.docx", used) == "a.docx"
    assert unique_name("A.docx", used) == "A(2).docx"
    assert unique_name("班/a.docx", used) == "班/a.docx"
    assert fill_pattern("{学号}-{姓名}-{材料名}", {"学号": "1", "材料名": "心得"}) == "1-心得"


def test_normalize_and_similarity(aliases: AliasBook) -> None:
    assert normalize("学号（必填）") == "学号"
    assert normalize(" 学 生：姓名 ") == "学生姓名"
    assert aliases.group_of("学生学号") == "student_id"
    assert aliases.group_of("学号（必填）") == "student_id"
    assert aliases.group_of("联系电话") == "phone"
    assert aliases.group_of("政治面貌") is None
    assert similarity("是否参加", "是否参加活动") >= 0.6


def test_header_detection_title_and_notes(aliases: AliasBook) -> None:
    data = _xlsx(
        [["2024级 学生信息表"], ["填表说明：请勿修改表头"], ["学号", "姓名", "班级"], [2024001, "甲", "一班"], [2024002, "乙", "一班"]],
        ["A1:C1"],
    )
    table = read_table(data, "t.xlsx", aliases.all_aliases())
    assert table.header_row == 3
    assert table.headers == ["学号", "姓名", "班级"]
    assert table.rows[0] == ["2024001", "甲", "一班"]


def test_vertical_merged_cells_are_filled(aliases: AliasBook) -> None:
    data = _xlsx([["学号", "姓名", "班级"], ["1", "甲", "一班"], ["2", "乙", None], ["3", "丙", None]], ["C2:C4"])
    table = read_table(data, "t.xlsx", aliases.all_aliases())
    assert [r[2] for r in table.rows] == ["一班", "一班", "一班"]


def test_two_row_header(aliases: AliasBook) -> None:
    data = _xlsx(
        [["学号", "姓名", "成绩", None], [None, None, "语文", "数学"], ["1", "甲", 90, 80]],
        ["A1:A2", "B1:B2", "C1:D1"],
    )
    table = read_table(data, "t.xlsx", aliases.all_aliases())
    assert table.headers[:2] == ["学号", "姓名"]
    assert len(table.rows) == 1 and table.rows[0][:2] == ["1", "甲"]


def test_csv_gbk_and_errors(aliases: AliasBook) -> None:
    data = "学号,姓名\n001,张三\n".encode("gbk")
    table = read_table(data, "a.csv", aliases.all_aliases())
    assert table.rows == [["001", "张三"]]
    with pytest.raises(UserError) as err:
        read_table(b"junk", "a.xlsx")
    assert err.value.key == "errors.file_unreadable_named"
    with pytest.raises(UserError):
        read_table(b"x", "a.pdf")
    with pytest.raises(UserError):
        read_table(b"", "a.csv")


def test_examples_are_readable(examples: Path, aliases: AliasBook) -> None:
    roster = read_table_path(examples / "名单" / "学生名单.xlsx", aliases.all_aliases())
    assert roster.header_row == 2 and len(roster.rows) == 120
    t2 = read_table_path(examples / "合并" / "计科2302班.xlsx", aliases.all_aliases())
    assert t2.header_row == 3 and t2.headers[0] == "学生学号"
    assert all(r[2] == "计科2302班" for r in t2.rows)  # 合并单元格已填充
    csv_t = read_table_path(examples / "合并" / "软工2301班.csv", aliases.all_aliases())
    assert csv_t.headers[0] == "学号（必填）"


def _import_examples(ctx: AppContext, examples: Path) -> None:
    table = read_table_path(examples / "名单" / "学生名单.xlsx", ctx.aliases().all_aliases())
    mapping = suggest_mapping(table.headers, ctx.aliases())
    assert mapping["联系电话"] == "phone" and mapping["政治面貌"] == EXTRA
    result = ctx.roster.import_table(table, mapping)
    assert result.added == 120


def test_roster_import_search_and_encryption(ctx: AppContext, examples: Path) -> None:
    _import_examples(ctx, examples)
    total, items = ctx.roster.search(q="计科2301")
    assert total == 30
    first = ctx.roster.get(items[0].student_id)
    assert first.phone.startswith("100") and first.extra.get("政治面貌")
    # 数据库文件中不能出现明文电话、证件号
    raw = ctx.db.query("SELECT * FROM students")
    blob = repr(raw)
    assert first.phone not in blob and first.id_number not in blob
    groups = ctx.roster.groups()
    assert {g["grade"] for g in groups} == {"2023级", "2024级"}
    assert sum(g["count"] for g in groups) == 120


def test_roster_reimport_updates_and_crud(ctx: AppContext, examples: Path) -> None:
    _import_examples(ctx, examples)
    table = read_table_path(examples / "名单" / "学生名单.xlsx", ctx.aliases().all_aliases())
    result = ctx.roster.import_table(table, suggest_mapping(table.headers, ctx.aliases()))
    assert result.added == 0 and result.updated == 120
    assert ctx.roster.upsert(Student(student_id="X001", name="测试"))
    assert ctx.roster.get("X001").name == "测试"
    with pytest.raises(UserError):
        ctx.roster.upsert(Student(student_id=" ", name="无学号"))
    assert ctx.roster.delete(["X001"]) == 1
    with pytest.raises(UserError):
        ctx.roster.get("X001")


def test_roster_import_requires_id_column(ctx: AppContext, aliases: AliasBook) -> None:
    table = read_table(_xlsx([["姓名"], ["甲"]]), "t.xlsx")
    with pytest.raises(UserError) as err:
        ctx.roster.import_table(table, {"姓名": "name"})
    assert err.value.key == "errors.roster_no_id_column"


def test_roster_export_masked(ctx: AppContext, examples: Path, tmp_path: Path) -> None:
    _import_examples(ctx, examples)
    path = ctx.roster.export(tmp_path / "out.xlsx", ctx.field_labels(), class_name="计科2301班", mask=True)
    ws = openpyxl.load_workbook(path).active
    headers = [c.value for c in ws[1]]
    row = [c.value for c in ws[2]]
    id_value = row[headers.index("身份证号")]
    assert id_value.startswith("*" * 10) and len(id_value) == 18
    assert "****" in row[headers.index("手机号")]
    assert ws.max_row == 31
    assert isinstance(row[headers.index("学号")], str)  # 学号按文本保存
