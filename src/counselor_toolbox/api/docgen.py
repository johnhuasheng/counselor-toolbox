"""批量生成文档接口。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Request, UploadFile
from pydantic import BaseModel, Field

from .. import i18n
from ..context import AppContext
from ..core.docgen import builtin_values, find_placeholders, generate_batch, zip_folder
from ..core.pdf import convert_to_pdf, detect_converter
from ..core.roster import ALL_FIELDS
from ..core.table_io import Table
from ..errors import UserError
from .common import get_ctx, output_payload, read_upload, read_upload_table, sheet_notice

router = APIRouter(prefix="/api/docgen")
log = logging.getLogger(__name__)


@router.post("/template")
async def upload_template(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
    ctx = get_ctx(request)
    name = file.filename or "template.docx"
    if not name.lower().endswith(".docx"):
        raise UserError("errors.template_not_docx")
    data = await read_upload(file)
    placeholders = find_placeholders(data)
    template_id = ctx.jobs.put({"data": data, "name": Path(name).stem})
    return {"template_id": template_id, "name": name, "placeholders": placeholders}


@router.post("/source")
async def upload_source(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
    ctx = get_ctx(request)
    table = await read_upload_table(ctx, file)
    return {"source_id": ctx.jobs.put(table), "name": table.source_name, "headers": table.headers, "count": len(table.rows),
            "sheet_notice": sheet_notice(table)}


class SourceBody(BaseModel):
    template_id: str
    source: str = "roster"  # roster / file
    source_id: str = ""
    grade: str = ""
    class_name: str = ""
    student_ids: list[str] = Field(default_factory=list)


def _records(ctx: AppContext, body: SourceBody) -> list[dict[str, str]]:
    if body.source == "file":
        if not body.source_id:
            raise UserError("errors.docgen_need_source")
        table: Table = ctx.jobs.get(body.source_id)
        return table.records()
    labels = ctx.field_labels()
    students = ctx.roster.all(body.grade, body.class_name)
    if body.student_ids:
        wanted = set(body.student_ids)
        students = [s for s in students if s.student_id in wanted]
    records = []
    for s in students:
        data = s.to_dict()
        record = {labels.get(f, f): str(data[f]) for f in ALL_FIELDS}
        record.update(s.extra)
        records.append(record)
    return records


@router.post("/inspect")
def inspect(request: Request, body: SourceBody) -> dict[str, Any]:
    """对照模板占位符和数据列：哪些能自动填、哪些是内置值、哪些缺少需要手动填写。"""
    ctx = get_ctx(request)
    template = ctx.jobs.get(body.template_id)
    placeholders = find_placeholders(template["data"])
    records = _records(ctx, body)
    columns: list[str] = []
    for r in records[:1000]:
        for k in r:
            if k not in columns:
                columns.append(k)
    builtins = set(builtin_values()) | {"序号"}
    items = []
    for p in placeholders:
        status = "column" if p in columns else ("builtin" if p in builtins else "missing")
        items.append({"name": p, "status": status})
    return {"placeholders": items, "record_count": len(records), "columns": columns}


class GenerateBody(SourceBody):
    fixed_values: dict[str, str] = Field(default_factory=dict)
    filename_pattern: str = ""
    to_pdf: bool = False


@router.post("/generate")
def generate(request: Request, body: GenerateBody) -> dict[str, Any]:
    ctx = get_ctx(request)
    template = ctx.jobs.get(body.template_id)
    records = _records(ctx, body)
    pattern = body.filename_pattern.strip() or str(ctx.settings.get("docgen_filename_pattern") or "{学号}-{姓名}")
    if "{" not in pattern:
        pattern = pattern + "-{序号}"
    pattern = pattern.replace("{模板名}", template["name"])
    folder = ctx.new_output_dir("feature.docgen")
    result = generate_batch(
        template["data"], records, folder, pattern, body.fixed_values, lang=i18n.get_language()
    )
    response: dict[str, Any] = {"count": len(result.files), "pdf_count": 0, "pdf_error": None}
    files_for_zip = list(result.files)
    if body.to_pdf:
        try:
            pdfs = convert_to_pdf(result.files, folder / "PDF")
            response["pdf_count"] = len(pdfs)
            files_for_zip += pdfs
        except UserError as err:
            response["pdf_error"] = i18n.t(err.key, **err.params)
    zip_path = zip_folder(files_for_zip, folder.parent / f"{folder.name}.zip")
    response["output"] = output_payload(ctx, zip_path, folder)
    log.info("docgen generated %d documents", len(result.files))
    return response


@router.get("/pdf-support")
def pdf_support() -> dict[str, Any]:
    return {"converter": detect_converter()}
