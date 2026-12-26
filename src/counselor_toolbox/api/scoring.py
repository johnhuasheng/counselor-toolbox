"""评分计算器接口：规则的增删改查、导入导出，以及计算并生成公示表。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel

from .. import i18n
from ..core.scoring import ScoringConfig, compute, export_result
from ..core.textutil import sanitize_filename
from ..errors import UserError
from ..storage.settings import load_default_file
from .common import get_ctx, output_payload, read_upload, read_upload_table, sheet_notice

router = APIRouter(prefix="/api/scoring")


@router.get("/configs")
def list_configs(request: Request) -> list[dict[str, Any]]:
    return get_ctx(request).db.query("SELECT id, name, updated_at FROM scoring_configs ORDER BY updated_at DESC")


def _load(request: Request, config_id: int) -> ScoringConfig:
    row = get_ctx(request).db.query_one("SELECT config_json FROM scoring_configs WHERE id=?", (config_id,))
    if row is None:
        raise UserError("errors.scoring_not_found", status=404)
    return ScoringConfig.from_dict(json.loads(row["config_json"]))


@router.get("/configs/{config_id}")
def get_config(request: Request, config_id: int) -> dict[str, Any]:
    return _load(request, config_id).to_dict()


@router.get("/example")
def example() -> dict[str, Any]:
    return ScoringConfig.from_dict(load_default_file("scoring_example.json")).to_dict()


class SaveBody(BaseModel):
    id: int | None = None
    config: dict[str, Any]


def _save(request: Request, config: ScoringConfig, config_id: int | None = None) -> int:
    db = get_ctx(request).db
    now = datetime.now().isoformat(timespec="seconds")
    payload = json.dumps(config.to_dict(), ensure_ascii=False)
    if config_id and db.query_one("SELECT 1 FROM scoring_configs WHERE id=?", (config_id,)):
        db.execute("UPDATE scoring_configs SET name=?, config_json=?, updated_at=? WHERE id=?", (config.name, payload, now, config_id))
        return config_id
    return db.execute("INSERT INTO scoring_configs(name, config_json, updated_at) VALUES(?,?,?)", (config.name, payload, now))


@router.post("/configs")
def save_config(request: Request, body: SaveBody) -> dict[str, Any]:
    config = ScoringConfig.from_dict(body.config)
    return {"id": _save(request, config, body.id), "config": config.to_dict()}


@router.delete("/configs/{config_id}")
def delete_config(request: Request, config_id: int) -> dict[str, bool]:
    _load(request, config_id)
    get_ctx(request).db.execute("DELETE FROM scoring_configs WHERE id=?", (config_id,))
    return {"ok": True}


@router.post("/import")
async def import_config(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
    data = await read_upload(file)
    try:
        raw = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise UserError("errors.scoring_config_unreadable") from exc
    config = ScoringConfig.from_dict(raw)
    return {"id": _save(request, config), "config": config.to_dict()}


@router.post("/configs/{config_id}/export")
def export_config(request: Request, config_id: int) -> dict[str, Any]:
    ctx = get_ctx(request)
    config = _load(request, config_id)
    folder = ctx.new_output_dir("feature.scoring")
    path = folder / f"{sanitize_filename(config.name)}.json"
    path.write_text(json.dumps(config.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return output_payload(ctx, path, folder)


@router.post("/run")
async def run(request: Request, config_id: int = Form(...), file: UploadFile = File(...)) -> dict[str, Any]:
    ctx = get_ctx(request)
    config = _load(request, config_id)
    table = await read_upload_table(ctx, file)
    result = compute(table, config)
    labels = {
        "rank": i18n.t("scoring.col_rank"), "bonus": i18n.t("scoring.col_bonus"), "total": i18n.t("scoring.col_total"),
        "detail": i18n.t("scoring.col_detail"), "sheet_publish": i18n.t("scoring.sheet_publish"),
        "sheet_detail": i18n.t("scoring.sheet_detail"), "sheet_rules": i18n.t("scoring.sheet_rules"),
    }
    folder = ctx.new_output_dir("feature.scoring")
    path = folder / f"{sanitize_filename(config.name)}-{i18n.t('scoring.output_file')}.xlsx"
    export_result(result, config, path, labels)
    items = [i.column for i in config.items]
    return {
        "headers": [labels["rank"], config.id_column, config.name_column, config.group_column, *items, labels["bonus"], labels["total"]],
        "rows": [
            [r.rank, r.student_id, r.name, r.group, *[r.item_scores[c] for c in items], r.bonus, r.total]
            for r in result.rows[:300]
        ],
        "count": len(result.rows),
        "warnings": [i18n.t(w["key"], **w["params"]) for w in result.warnings],
        "sheet_notice": sheet_notice(table),
        "output": output_payload(ctx, path, folder),
    }
