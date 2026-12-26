"""真实表格/文件中常见的"脏数据"情况。"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from counselor_toolbox.context import AppContext
from counselor_toolbox.core.columns import AliasBook
from counselor_toolbox.core.organizer import execute_plan, plan_organize
from counselor_toolbox.core.roster import Student
from counselor_toolbox.core.submission import check_submissions
from counselor_toolbox.core.table_io import Table
from counselor_toolbox.core.textutil import clean_name

ROSTER = [
    {"student_id": "2023010101", "name": "张三", "class_name": "一班", "grade": "2023级", "major": "计科"},
    {"student_id": "2023010102", "name": "欧阳娜娜", "class_name": "一班", "grade": "2023级", "major": "计科"},
    {"student_id": "2023010103", "name": "Li Ming", "class_name": "二班", "grade": "2023级", "major": "计科"},
]


def test_clean_name() -> None:
    assert clean_name("张　三") == "张三"  # 全角空格对齐
    assert clean_name(" 欧阳 娜娜 ") == "欧阳娜娜"
    assert clean_name("  Li   Ming ") == "Li Ming"
    assert clean_name("") == ""


def test_roster_normalizes_padded_names(ctx: AppContext, aliases: AliasBook) -> None:
    table = Table(headers=["学号", "姓名"], rows=[["2023010101", "张　三"], ["2023010103", "Li  Ming"]])
    ctx.roster.import_table(table, {"学号": "student_id", "姓名": "name"})
    assert ctx.roster.get("2023010101").name == "张三"
    assert ctx.roster.get("2023010103").name == "Li Ming"
    ctx.roster.upsert(Student(student_id="2023010104", name="王　五"))
    assert ctx.roster.get("2023010104").name == "王五"


def test_check_matches_padded_names(aliases: AliasBook) -> None:
    table = Table(headers=["姓名", "备注"], rows=[["张 三", ""], ["欧阳　娜娜", ""]], source_name="提交.xlsx")
    result = check_submissions(ROSTER, [table], aliases)
    assert [s["student_id"] for s in result.submitted] == ["2023010101", "2023010102"]
    assert not result.unknown


def test_organize_uses_folder_names(tmp_path: Path) -> None:
    src = tmp_path / "收到的材料"
    (src / "2023010101-张三").mkdir(parents=True)
    (src / "2023010101-张三" / "申请表.docx").write_bytes(b"a")
    (src / "欧阳娜娜的材料").mkdir()
    (src / "欧阳娜娜的材料" / "扫描件.pdf").write_bytes(b"b")
    (src / "无关文件夹").mkdir()
    (src / "无关文件夹" / "说明.txt").write_bytes(b"c")
    plan = plan_organize(src, tmp_path / "out", ROSTER, "{学号}-{姓名}-{材料名}", "申请表", recursive=True)
    targets = {f.source.replace("\\", "/"): (f.status, f.target) for f in plan.files}
    assert targets["2023010101-张三/申请表.docx"] == ("matched", "2023010101-张三-申请表.docx")
    assert targets["欧阳娜娜的材料/扫描件.pdf"] == ("matched", "2023010102-欧阳娜娜-申请表.pdf")
    assert targets["无关文件夹/说明.txt"][0] == "unmatched"


def test_organize_never_overwrites_previous_results(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "张三.docx").write_bytes(b"first")
    out = tmp_path / "out"
    execute_plan(plan_organize(src, out, ROSTER, "{学号}-{姓名}", "x"))
    (src / "张三.docx").write_bytes(b"second")
    plan = plan_organize(src, out, ROSTER, "{学号}-{姓名}", "x")
    assert plan.files[0].target == "2023010101-张三(2).docx"
    execute_plan(plan)
    assert (out / "2023010101-张三.docx").read_bytes() == b"first"
    assert (out / "2023010101-张三(2).docx").read_bytes() == b"second"
    # 预览后、执行前目标里又出现了同名文件：也不能覆盖
    plan = plan_organize(src, out, ROSTER, "{学号}-{姓名}", "x")
    (out / plan.files[0].target).write_bytes(b"sneaked in")
    execute_plan(plan)
    assert (out / "2023010101-张三(3).docx").read_bytes() == b"sneaked in"
    assert (out / "2023010101-张三(4).docx").read_bytes() == b"second"


def test_single_instance_detection(ctx: AppContext, tmp_path: Path) -> None:
    import socket
    import threading
    import time

    import uvicorn

    from counselor_toolbox import instance
    from counselor_toolbox.app import create_app

    data_dir = tmp_path / "inst"
    data_dir.mkdir()
    assert instance.find_running(data_dir) is None  # 没有记录
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(ctx, token="tok-1"), host="127.0.0.1", port=port, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        instance.register(data_dir, port, "tok-1")
        assert instance.find_running(data_dir) == f"http://127.0.0.1:{port}/?token=tok-1"
        instance.register(data_dir, port, "wrong-token")  # 端口被别的程序占用的情况
        assert instance.find_running(data_dir) is None
        instance.unregister(data_dir, "tok-1")  # 不是自己的记录，不删
        assert (data_dir / instance.INSTANCE_FILE).exists()
        instance.unregister(data_dir, "wrong-token")
        assert not (data_dir / instance.INSTANCE_FILE).exists()
    finally:
        server.should_exit = True
        thread.join(5)
    instance.register(data_dir, port, "tok-1")
    assert instance.find_running(data_dir, timeout=0.5) is None  # 程序已退出：记录作废


def _multi_sheet_workbook() -> bytes:
    import io

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "填表说明"
    ws["A1"] = "请各班长按班级填写，截止周五。"
    for cls, rows in (("一班", [("2023010101", "张三")]), ("二班", [("2023010103", "Li Ming")])):
        sh = wb.create_sheet(cls)
        sh.append(["学号", "姓名", "联系电话"])
        for sid, name in rows:
            sh.append([sid, name, "10000000000"])
    hidden = wb.create_sheet("隐藏")
    hidden.append(["学号", "姓名"])
    hidden.append(["2023010102", "欧阳娜娜"])
    hidden.sheet_state = "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_read_table_prefers_sheet_with_student_columns(aliases: AliasBook) -> None:
    from counselor_toolbox.core.table_io import read_table, read_tables

    data = _multi_sheet_workbook()
    assert [t.sheet_name for t in read_tables(data, "班级汇总.xlsx")] == ["填表说明", "一班", "二班"]  # 不读隐藏表
    table = read_table(data, "班级汇总.xlsx", prefer=lambda t: aliases.find_column(t.headers, "student_id") is not None)
    assert table.sheet_name == "一班" and table.other_sheets == ["填表说明", "二班"]
    assert read_table(data, "班级汇总.xlsx", sheet="二班").rows[0][:2] == ["2023010103", "Li Ming"]


def test_merge_and_check_read_every_class_sheet(client: TestClient, ctx: AppContext) -> None:
    for s in ROSTER:
        ctx.roster.upsert(Student(student_id=s["student_id"], name=s["name"], class_name=s["class_name"]))
    data = _multi_sheet_workbook()
    r = client.post("/api/merge/analyze", files=[("files", ("班级汇总.xlsx", data))])
    assert r.status_code == 200, r.text
    assert [f["name"] for f in r.json()["files"]] == ["班级汇总.xlsx · 一班", "班级汇总.xlsx · 二班"]
    r = client.post("/api/check/run", files=[("files", ("班级汇总.xlsx", data))])
    assert [s["student_id"] for s in r.json()["missing"]] == ["2023010102"]
    # 导入名单：两个班的工作表合并读取，并用工作表名补出"班级"列；"填表说明"被跳过
    r = client.post("/api/roster/preview", files=[("file", ("班级汇总.xlsx", data))]).json()
    assert r["row_count"] == 2 and r["headers"][-1] == "班级" and r["mapping"]["班级"] == "class_name"
    assert "一班、二班" in r["sheet_notice"] and "填表说明" in r["sheet_notice"]
    assert [row[0] for row in r["preview"]] == ["2023010101", "2023010103"]
    assert [row[-1] for row in r["preview"]] == ["一班", "二班"]


def test_pdf_falls_back_to_next_converter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from counselor_toolbox.core import pdf
    from counselor_toolbox.errors import UserError

    calls: list[str] = []

    def office(files: list[Path], out: Path, progid: str) -> list[Path]:
        calls.append(progid)
        raise RuntimeError("Word 弹出了激活窗口")

    def soffice(files: list[Path], out: Path, exe: str) -> list[Path]:
        calls.append("soffice")
        return [out / "a.pdf"]

    monkeypatch.setattr(pdf, "available_converters", lambda: ["word", "wps", "libreoffice"])
    monkeypatch.setattr(pdf, "find_soffice", lambda: "soffice")
    monkeypatch.setattr(pdf, "_convert_office", office)
    monkeypatch.setattr(pdf, "_convert_soffice", soffice)
    assert pdf.convert_to_pdf([tmp_path / "a.docx"], tmp_path) == [tmp_path / "a.pdf"]
    assert calls == ["Word.Application", "KWPS.Application", "soffice"]
    monkeypatch.setattr(pdf, "available_converters", lambda: ["word"])
    with pytest.raises(UserError) as err:
        pdf.convert_to_pdf([tmp_path / "a.docx"], tmp_path)
    assert err.value.key == "errors.pdf_failed"
    monkeypatch.setattr(pdf, "available_converters", lambda: [])
    with pytest.raises(UserError) as err:
        pdf.convert_to_pdf([tmp_path / "a.docx"], tmp_path)
    assert err.value.key == "errors.pdf_no_converter"
