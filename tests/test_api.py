"""通过 HTTP 接口把第一阶段的功能完整走一遍（使用 examples 样例数据）。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from counselor_toolbox.app import COOKIE_NAME, create_app
from counselor_toolbox.context import AppContext

MERGE_FILES = ["计科2301班-报名汇总.xlsx", "计科2302班.xlsx", "软工2301班.csv", "计科2401班.xlsx"]


def _upload(path: Path, field: str = "file") -> tuple[str, tuple[str, bytes]]:
    return (field, (path.name, path.read_bytes()))


def _import_roster(client: TestClient, examples: Path) -> None:
    r = client.post("/api/roster/preview", files=[_upload(examples / "名单" / "学生名单.xlsx")])
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["header_row"] == 2 and data["row_count"] == 120
    r = client.post("/api/roster/import", json={"job_id": data["job_id"], "mapping": data["mapping"]})
    assert r.json()["added"] == 120


def test_security_guard_requires_token(ctx: AppContext) -> None:
    app = create_app(ctx, token="secret-token", allowed_hosts={"testserver"})
    client = TestClient(app)
    assert client.get("/api/system/info").status_code == 401
    assert client.get("/").status_code == 401
    r = client.get("/?token=secret-token", follow_redirects=False)
    assert r.status_code == 303 and COOKIE_NAME in r.headers["set-cookie"]
    assert "samesite=strict" in r.headers["set-cookie"].lower()
    client.cookies.set(COOKIE_NAME, "secret-token")
    assert client.get("/api/system/info").status_code == 200
    evil = TestClient(app, base_url="http://evil.example")
    assert evil.get("/api/system/info").status_code == 403


def test_errors_are_friendly_chinese(client: TestClient) -> None:
    r = client.post("/api/roster/preview", files=[("file", ("坏文件.xlsx", b"not excel"))])
    assert r.status_code == 400
    msg = r.json()["error"]["message"]
    assert "坏文件.xlsx" in msg and "无法读取" in msg
    r = client.post("/api/roster/import", json={"job_id": "nope", "mapping": {}})
    assert r.status_code == 410 and "过期" in r.json()["error"]["message"]
    r = client.post("/api/tasks", json={"title": 1})
    assert r.status_code == 422 and r.json()["error"]["code"] == "errors.bad_request"


def test_roster_flow(client: TestClient, examples: Path) -> None:
    _import_roster(client, examples)
    r = client.get("/api/roster", params={"q": "计科2302", "page_size": 10})
    body = r.json()
    assert body["total"] == 30 and len(body["items"]) == 10
    item = body["items"][0]
    assert "****" in item["phone"] and item["id_number"].startswith("*")
    full = client.get(f"/api/roster/student/{item['student_id']}").json()
    assert "*" not in full["phone"]
    full["dormitory"] = "9栋999"
    assert client.put(f"/api/roster/student/{item['student_id']}", json=full).status_code == 200
    assert client.get(f"/api/roster/student/{item['student_id']}").json()["dormitory"] == "9栋999"
    r = client.post("/api/roster/student", json=full)
    assert r.status_code == 400 and "已经存在" in r.json()["error"]["message"]
    groups = client.get("/api/roster/groups").json()
    assert len(groups) == 2
    out = client.post("/api/roster/export", json={"class_name": "计科2301班"}).json()
    assert Path(out["path"]).exists()
    assert client.get(f"/api/files/{out['file_token']}").status_code == 200
    assert client.post("/api/roster/clear", json={"confirm": "不对"}).status_code == 400
    assert client.post("/api/roster/clear", json={"confirm": "清空"}).json()["deleted"] == 120


def test_demo_data_only_when_empty(client: TestClient) -> None:
    assert client.post("/api/system/load-demo").json()["added"] == 120
    assert client.post("/api/system/load-demo").status_code == 400


def test_merge_then_check_flow(client: TestClient, examples: Path) -> None:
    _import_roster(client, examples)
    files = [_upload(examples / "合并" / n, "files") for n in MERGE_FILES]
    r = client.post("/api/merge/analyze", files=files, data={"mtimes": json.dumps([1, 2, 3, 4])})
    assert r.status_code == 200, r.text
    analysis = r.json()
    proposal = analysis["proposal"]
    assert [f["header_row"] for f in analysis["files"]] == [2, 3, 1, 3]
    mappings = [{p["source"]: p["target"] for p in file} for file in proposal["files"]]
    r = client.post(
        "/api/merge/execute",
        json={"job_id": analysis["job_id"], "mappings": mappings, "dedupe_key": proposal["dedupe_key"],
              "time_column": proposal["time_column"]},
    )
    assert r.status_code == 200, r.text
    merged = r.json()
    assert merged["duplicates"] and Path(merged["output"]["path"]).exists()

    r = client.post("/api/check/run", data={"merged_id": merged["merged_id"], "task": "报名表", "deadline": "周五"})
    result = r.json()
    # 2301 漏 3 人、2302 漏 2 人、软工 漏 4 人、2401 漏 1 人
    assert result["expected"] == 120 and len(result["missing"]) == 10
    assert "10 位同学" in result["reminder"] and "报名表" in result["reminder"]
    r = client.post("/api/check/reminder", json={"check_id": result["check_id"], "style": "at", "task": "报名表"})
    assert r.json()["reminder"].count("@") == 10
    out = client.post("/api/check/export", json={"check_id": result["check_id"]}).json()
    assert Path(out["path"]).exists()

    # 只核对某个班 + 直接上传文件
    r = client.post(
        "/api/check/run", data={"class_name": "计科2302班"}, files=[_upload(examples / "合并" / MERGE_FILES[1], "files")]
    )
    assert len(r.json()["missing"]) == 2


def test_docgen_flow(client: TestClient, examples: Path) -> None:
    _import_roster(client, examples)
    t = client.post("/api/docgen/template", files=[_upload(examples / "模板" / "在读证明模板.docx")]).json()
    assert "姓名" in t["placeholders"]
    body = {"template_id": t["template_id"], "source": "roster", "class_name": "计科2401班"}
    info = client.post("/api/docgen/inspect", json=body).json()
    status = {p["name"]: p["status"] for p in info["placeholders"]}
    assert status["姓名"] == "column" and status["今天"] == "builtin" and status["辅导员"] == "missing"
    assert info["record_count"] == 30
    r = client.post(
        "/api/docgen/generate",
        json={**body, "fixed_values": {"辅导员": "王老师"}, "filename_pattern": "{学号}-{姓名}-在读证明",
              "student_ids": ["2024010101", "2024010102"]},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["count"] == 2 and Path(data["output"]["path"]).suffix == ".zip"
    r = client.post("/api/docgen/template", files=[("file", ("a.doc", b"x"))])
    assert r.status_code == 400


def test_organize_flow(client: TestClient, examples: Path, tmp_path: Path) -> None:
    _import_roster(client, examples)
    source = examples / "文件整理" / "心得体会"
    target = tmp_path / "整理"
    r = client.post(
        "/api/organize/preview",
        json={"source_dir": str(source), "target_dir": str(target), "material": "心得体会",
              "archive_mode": "class", "class_name": "计科2301班"},
    )
    assert r.status_code == 200, r.text
    plan = r.json()
    assert plan["counts"]["matched"] == 25 and len(plan["missing"]) == 5
    assert "5 位同学" in plan["reminder"]
    r = client.post("/api/organize/execute", json={"plan_id": plan["plan_id"]})
    assert r.json()["copied"] == 27
    assert (target / "计科2301班").is_dir()


def test_tasks_and_settings_flow(client: TestClient) -> None:
    r = client.post("/api/tasks", json={"title": "交材料", "due_at": "2099-01-01 10:00"})
    tid = r.json()["id"]
    assert client.post("/api/tasks", json={"title": "过期", "due_at": "2000-01-01"}).status_code == 200
    data = client.get("/api/tasks").json()
    assert data["summary"]["overdue"] == 1 and len(data["tasks"]) == 2
    assert client.post(f"/api/tasks/{tid}/done", json={"done": True}).status_code == 200
    assert client.delete(f"/api/tasks/{tid}").status_code == 200
    assert client.delete(f"/api/tasks/{tid}").status_code == 404

    s = client.put("/api/settings", json={"language": "en", "reminder_style": "at", "evil": 1}).json()
    assert s["language"] == "en" and "evil" not in s
    r = client.post("/api/roster/import", json={"job_id": "nope", "mapping": {}})
    assert "expired" in r.json()["error"]["message"]
    assert client.put("/api/settings", json={"column_aliases": {"groups": {}}}).status_code == 400
    client.put("/api/settings", json={"language": "zh-CN"})
    assert client.get("/api/i18n/en").json()["nav.home"] == "Home"
