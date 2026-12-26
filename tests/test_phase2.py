"""第二阶段：评分计算器、学生记录、备份与迁移。"""

from __future__ import annotations

import json
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from counselor_toolbox.app import create_app
from counselor_toolbox.context import AppContext
from counselor_toolbox.core.backup import export_backup, read_backup, restore
from counselor_toolbox.core.records import RecordRepo
from counselor_toolbox.core.roster import Student
from counselor_toolbox.core.scoring import ScoringConfig, compute
from counselor_toolbox.core.table_io import Table
from counselor_toolbox.errors import UserError
from counselor_toolbox.sample_data import scoring_config

LABELS = {"rank": "排名", "bonus": "加分", "total": "总分", "detail": "明细", "sheet_publish": "公示",
          "sheet_detail": "明细", "sheet_rules": "规则"}


def _table() -> Table:
    return Table(
        headers=["学号", "姓名", "班级", "学业", "德育", "奖励", "班干部", "挂科"],
        rows=[
            ["1", "甲", "A", "90", "80", "5", "是", "0"],
            ["2", "乙", "A", "80", "90", "0", "否", "1"],
            ["3", "丙", "B", "90", "80", "5", "是", "0"],
            ["4", "丁", "B", "abc", "70", "", "否", "0"],
            ["", "无学号", "B", "100", "100", "", "", ""],
        ],
    )


def _config(**over: object) -> ScoringConfig:
    data = {
        "name": "测试",
        "items": [{"column": "学业", "weight": 0.7}, {"column": "德育", "weight": 0.3}],
        "bonus_rules": [
            {"column": "奖励", "type": "per_unit", "points": 2, "cap": 6, "description": "奖励"},
            {"column": "班干部", "type": "equals", "value": "是", "points": 1},
            {"column": "挂科", "type": "compare", "op": ">=", "value": 1, "points": -5},
        ],
        "bonus_cap": 6.5,
        "tie_break": ["学业"],
    }
    data.update(over)
    return ScoringConfig.from_dict(data)


def test_scoring_compute_and_rank() -> None:
    result = compute(_table(), _config())
    by_id = {r.student_id: r for r in result.rows}
    # 甲：90*0.7+80*0.3=87；奖励 5*2=10→上限6，班干部+1 → 7 → 总上限 6.5 → 93.5
    assert by_id["1"].total == 93.5 and by_id["1"].bonus == 6.5
    assert by_id["2"].total == 80 * 0.7 + 90 * 0.3 - 5
    assert by_id["1"].rank == by_id["3"].rank == 1  # 完全相同 → 并列
    assert by_id["2"].rank == 3
    assert by_id["4"].item_scores["学业"] == 0
    keys = {w["key"] for w in result.warnings}
    assert {"scoring.warn_bad_values", "scoring.warn_no_id"} <= keys
    grouped = compute(_table(), _config(rank_scope="group"))
    assert {r.student_id: r.rank for r in grouped.rows} == {"1": 1, "2": 2, "3": 1, "4": 2}


def test_scoring_config_validation() -> None:
    with pytest.raises(UserError) as err:
        ScoringConfig.from_dict({"items": []})
    assert err.value.key == "errors.scoring_no_items"
    with pytest.raises(UserError):
        ScoringConfig.from_dict({"items": [{"column": "a", "weight": "x"}]})
    with pytest.raises(UserError):
        ScoringConfig.from_dict({"items": [{"column": "a", "weight": 1}], "bonus_rules": [{"column": "b", "type": "eval", "points": 1}]})
    with pytest.raises(UserError):
        compute(_table(), _config(id_column="不存在"))
    example = ScoringConfig.from_dict(scoring_config())
    assert ScoringConfig.from_dict(example.to_dict()) == example  # 导出再导入不变


def test_records_encrypted_timeline(ctx: AppContext) -> None:
    ctx.roster.upsert(Student(student_id="S1", name="测试生"))
    repo = RecordRepo(ctx.db, ctx.cipher)
    a = repo.create("S1", "talk", "2024-03-01", "学业谈话", "家庭经济困难，情绪低落")
    repo.create("S1", "leave", "2024-03-05", "病假", "感冒", end_on="2024-03-06")
    raw = repr(ctx.db.query("SELECT * FROM records"))
    assert "家庭经济困难" not in raw and "学业谈话" not in raw
    timeline = repo.timeline("S1")
    assert [r.kind for r in timeline] == ["leave", "talk"] and timeline[0].end_on == "2024-03-06"
    assert repo.timeline("S1", "talk")[0].content == "家庭经济困难，情绪低落"
    repo.update(a, "talk", "2024/03/02", "改", "改后")
    assert repo.get(a).occurred_on == "2024-03-02"
    with pytest.raises(UserError):
        repo.create("NOPE", "talk", "2024-03-01", "x", "y")
    with pytest.raises(UserError):
        repo.create("S1", "hack", "2024-03-01", "x", "y")
    with pytest.raises(UserError):
        repo.create("S1", "talk", "不是日期", "x", "y")
    repo.delete(a)
    assert len(repo.timeline("S1")) == 1


def test_backup_roundtrip_to_new_computer(ctx: AppContext, tmp_path: Path) -> None:
    ctx.roster.upsert(Student(student_id="S1", name="甲", phone="10012345678", id_number="990000200001011234", extra={"家庭情况": "单亲"}))
    RecordRepo(ctx.db, ctx.cipher).create("S1", "talk", "2024-03-01", "谈话", "内容")
    ctx.tasks.create("任务", "2030-01-01")
    ctx.settings.set("reminder_style", "at")
    blob = export_backup(ctx.db, ctx.cipher, "password1")
    assert b"10012345678" not in blob
    with pytest.raises(UserError):
        read_backup(blob, "wrong-password")
    # 模拟新电脑：全新的数据目录和密钥
    other = AppContext.open(tmp_path / "new-computer")
    counts = restore(other.db, other.cipher, read_backup(blob, "password1"))
    assert counts == {"students": 1, "records": 1, "tasks": 1}
    s = other.roster.get("S1")
    assert s.phone == "10012345678" and s.extra == {"家庭情况": "单亲"}
    assert RecordRepo(other.db, other.cipher).timeline("S1")[0].content == "内容"
    assert other.settings.get("reminder_style") == "at"
    other.db.close()


def test_phase2_api_flows(client: TestClient, ctx: AppContext, examples: Path) -> None:
    # 评分：载入示例规则 → 保存 → 用示例成绩表计算
    example = client.get("/api/scoring/example").json()
    saved = client.post("/api/scoring/configs", json={"config": example}).json()
    cid = saved["id"]
    assert client.get("/api/scoring/configs").json()[0]["id"] == cid
    path = examples / "评分" / "综合测评原始成绩.xlsx"
    r = client.post("/api/scoring/run", data={"config_id": str(cid)}, files=[("file", (path.name, path.read_bytes()))])
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["count"] == 90 and data["rows"][0][0] == 1
    wb = openpyxl.load_workbook(data["output"]["path"])
    assert wb.sheetnames == ["公示表", "计算明细", "计算规则"]
    first_id = wb["公示表"].cell(2, 2).value
    assert first_id.startswith("******")  # 示例规则开启了学号打码
    out = client.post(f"/api/scoring/configs/{cid}/export").json()
    reimported = client.post("/api/scoring/import", files=[("file", ("r.json", Path(out["path"]).read_bytes()))]).json()
    assert reimported["config"]["name"] == example["name"]
    bad = client.post("/api/scoring/import", files=[("file", ("r.json", b"{not json"))])
    assert bad.status_code == 400
    assert client.delete(f"/api/scoring/configs/{cid}").status_code == 200

    # 记录
    client.post("/api/system/load-demo")
    sid = client.get("/api/roster", params={"page_size": 1}).json()["items"][0]["student_id"]
    rid = client.post("/api/records", json={"student_id": sid, "kind": "talk", "occurred_on": "2024-05-01", "title": "谈话", "content": "保密内容"}).json()["id"]
    tl = client.get(f"/api/records/student/{sid}").json()
    assert tl["records"][0]["content"] == "保密内容"
    assert client.get("/api/records/recent").json()[0]["content"] == ""  # 列表不返回详细内容
    assert Path(client.post(f"/api/records/student/{sid}/export").json()["path"]).exists()
    assert client.put(f"/api/records/{rid}", json={"kind": "other", "occurred_on": "2024-05-02", "title": "x"}).status_code == 200

    # 备份 → 清空 → 恢复
    exp = client.post("/api/backup/export", json={"password": "abc12345"}).json()
    blob = Path(exp["path"]).read_bytes()
    client.post("/api/roster/clear", json={"confirm": "清空"})
    r = client.post("/api/backup/import", data={"password": "bad-pass"}, files=[("file", ("b.ctbak", blob))])
    assert r.status_code == 400 and "密码不对" in r.json()["error"]["message"]
    r = client.post("/api/backup/import", data={"password": "abc12345"}, files=[("file", ("b.ctbak", blob))])
    assert r.json()["students"] == 120 and r.json()["records"] == 1
    assert any((ctx.data_dir / "backups").iterdir())  # 恢复前自动留了一份
    assert client.post("/api/backup/export", json={"password": "123"}).status_code == 400


def test_static_frontend_served(ctx: AppContext) -> None:
    client = TestClient(create_app(ctx))
    assert "辅导员工具箱" in client.get("/").text
    for name in ("core.js", "app.js", "pages/scoring.js"):
        assert client.get(f"/static/js/{name}").status_code == 200
    # 前端不引用任何外部网络资源
    static = Path(__file__).resolve().parent.parent / "src" / "counselor_toolbox" / "resources" / "static"
    for f in static.rglob("*"):
        if f.suffix in (".html", ".js", ".css"):
            text = f.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")  # XML 命名空间不是网络请求
            assert "http://" not in text and "https://" not in text and "//cdn" not in text, f
    assert json.loads(client.get("/api/i18n/zh-CN").text)["app.title"] == "辅导员工具箱"
