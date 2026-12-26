"""学生记录接口（谈话、请假、考勤），内容加密存储。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from .. import i18n
from ..core.records import KINDS, RecordRepo
from ..core.textutil import sanitize_filename
from .common import get_ctx, output_payload

router = APIRouter(prefix="/api/records")


def _repo(request: Request) -> RecordRepo:
    ctx = get_ctx(request)
    return RecordRepo(ctx.db, ctx.cipher)


@router.get("/recent")
def recent(request: Request) -> list[dict[str, Any]]:
    # 最近记录列表只显示标题，不返回详细内容
    return [{**r.to_dict(), "content": ""} for r in _repo(request).recent(20)]


@router.get("/student/{student_id}")
def timeline(request: Request, student_id: str, kind: str = "") -> dict[str, Any]:
    ctx = get_ctx(request)
    student = ctx.roster.get(student_id)
    return {
        "student": {"student_id": student.student_id, "name": student.name, "class_name": student.class_name, "grade": student.grade},
        "records": [r.to_dict() for r in _repo(request).timeline(student_id, kind)],
    }


class RecordBody(BaseModel):
    student_id: str = ""
    kind: str
    occurred_on: str
    end_on: str | None = None
    title: str = ""
    content: str = ""


@router.post("")
def create(request: Request, body: RecordBody) -> dict[str, int]:
    rid = _repo(request).create(body.student_id, body.kind, body.occurred_on, body.title, body.content, body.end_on)
    return {"id": rid}


@router.put("/{record_id}")
def update(request: Request, record_id: int, body: RecordBody) -> dict[str, bool]:
    _repo(request).update(record_id, body.kind, body.occurred_on, body.title, body.content, body.end_on)
    return {"ok": True}


@router.delete("/{record_id}")
def delete(request: Request, record_id: int) -> dict[str, bool]:
    _repo(request).delete(record_id)
    return {"ok": True}


@router.post("/student/{student_id}/export")
def export(request: Request, student_id: str) -> dict[str, Any]:
    ctx = get_ctx(request)
    student = ctx.roster.get(student_id)
    records = _repo(request).timeline(student_id)
    folder = ctx.new_output_dir("feature.records")
    path = folder / f"{sanitize_filename(student.student_id + '-' + student.name)}-{i18n.t('records.output_file')}.xlsx"
    headers = [
        i18n.t("records.output_file"), i18n.t("records.date"), i18n.t("records.end_date"), i18n.t("records.kind"),
        i18n.t("records.record_title"), i18n.t("records.content"),
    ]
    kind_labels = {k: i18n.t(f"records.kind.{k}") for k in KINDS}
    _repo(request).export_timeline(records, path, kind_labels, headers)
    return output_payload(ctx, path, folder)
