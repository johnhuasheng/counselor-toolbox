"""学生名单接口。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Request, UploadFile
from pydantic import BaseModel, Field

from ..core.roster import ALL_FIELDS, EXTRA, IGNORE, Student, suggest_mapping
from ..core.table_io import Table
from ..errors import UserError
from .common import get_ctx, output_payload, preview_rows, read_upload_table, sheet_notice

router = APIRouter(prefix="/api/roster")


@router.post("/preview")
async def preview(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
    ctx = get_ctx(request)
    table = await read_upload_table(ctx, file)
    labels = ctx.field_labels()
    return {
        "job_id": ctx.jobs.put(table),
        "file_name": table.source_name,
        "sheet_notice": sheet_notice(table),
        "header_row": table.header_row,
        "headers": table.headers,
        "preview": preview_rows(table),
        "row_count": len(table.rows),
        "mapping": suggest_mapping(table.headers, ctx.aliases()),
        "fields": [{"key": f, "label": labels.get(f, f)} for f in ALL_FIELDS],
        "existing_count": ctx.roster.count(),
    }


class ImportBody(BaseModel):
    job_id: str
    mapping: dict[str, str]
    replace_all: bool = False


@router.post("/import")
def import_roster(request: Request, body: ImportBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    table: Table = ctx.jobs.get(body.job_id)
    allowed = set(ALL_FIELDS) | {EXTRA, IGNORE}
    mapping = {k: (v if v in allowed else IGNORE) for k, v in body.mapping.items() if k in table.headers}
    targets = [v for v in mapping.values() if v in ALL_FIELDS]
    if len(targets) != len(set(targets)):
        raise UserError("errors.roster_duplicate_mapping")
    result = ctx.roster.import_table(table, mapping, replace_all=body.replace_all)
    return result.to_dict()


@router.get("")
def list_students(
    request: Request, q: str = "", grade: str = "", class_name: str = "", page: int = 1, page_size: int = 50
) -> dict[str, Any]:
    ctx = get_ctx(request)
    page_size = max(1, min(page_size, 500))
    total, items = ctx.roster.search(q, grade, class_name, limit=page_size, offset=(max(page, 1) - 1) * page_size)
    return {"total": total, "page": page, "page_size": page_size, "items": [s.masked() for s in items]}


@router.get("/groups")
def groups(request: Request) -> list[dict[str, Any]]:
    return get_ctx(request).roster.groups()


@router.get("/fields")
def fields(request: Request) -> list[dict[str, str]]:
    labels = get_ctx(request).field_labels()
    return [{"key": f, "label": labels.get(f, f)} for f in ALL_FIELDS]


class StudentBody(BaseModel):
    student_id: str = Field(min_length=1)
    name: str = ""
    gender: str = ""
    grade: str = ""
    class_name: str = ""
    major: str = ""
    dormitory: str = ""
    phone: str = ""
    father_phone: str = ""
    mother_phone: str = ""
    id_number: str = ""
    notes: str = ""
    extra: dict[str, str] = Field(default_factory=dict)


@router.get("/student/{student_id}")
def get_student(request: Request, student_id: str) -> dict[str, Any]:
    return get_ctx(request).roster.get(student_id).to_dict()


@router.post("/student")
def create_student(request: Request, body: StudentBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    existing = ctx.db.query_one("SELECT 1 FROM students WHERE student_id = ?", (body.student_id.strip(),))
    if existing:
        raise UserError("errors.student_exists", student_id=body.student_id.strip())
    ctx.roster.upsert(Student(**body.model_dump()))
    return {"ok": True}


@router.put("/student/{student_id}")
def update_student(request: Request, student_id: str, body: StudentBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    ctx.roster.get(student_id)  # 不存在时报错
    if body.student_id.strip() != student_id:
        # 修改学号 = 新建 + 删除旧记录
        if ctx.db.query_one("SELECT 1 FROM students WHERE student_id = ?", (body.student_id.strip(),)):
            raise UserError("errors.student_exists", student_id=body.student_id.strip())
        ctx.roster.upsert(Student(**body.model_dump()))
        ctx.roster.delete([student_id])
        ctx.db.execute("UPDATE records SET student_id=? WHERE student_id=?", (body.student_id.strip(), student_id))
    else:
        ctx.roster.upsert(Student(**body.model_dump()))
    return {"ok": True}


class DeleteBody(BaseModel):
    student_ids: list[str]


@router.post("/delete")
def delete_students(request: Request, body: DeleteBody) -> dict[str, int]:
    return {"deleted": get_ctx(request).roster.delete(body.student_ids)}


class ClearBody(BaseModel):
    confirm: str


@router.post("/clear")
def clear(request: Request, body: ClearBody) -> dict[str, int]:
    if body.confirm.strip() not in ("清空", "CLEAR"):
        raise UserError("errors.clear_confirm_mismatch")
    return {"deleted": get_ctx(request).roster.delete_all()}


class ExportBody(BaseModel):
    grade: str = ""
    class_name: str = ""
    mask: bool = True
    mask_names: bool = False


@router.post("/export")
def export(request: Request, body: ExportBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    if ctx.roster.count() == 0:
        raise UserError("errors.roster_empty")
    from .. import i18n

    folder = ctx.new_output_dir("feature.roster")
    path = folder / f"{i18n.t('roster.export_file')}.xlsx"
    ctx.roster.export(path, ctx.field_labels(), body.grade, body.class_name, body.mask, body.mask_names)
    return output_payload(ctx, path, folder)
