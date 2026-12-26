"""可配置评分计算器。

评分规则全部来自用户配置（JSON），代码里不含任何学校的具体规则：
- ``items``：加权求和的评分项 {column, weight}；
- ``bonus_rules``：加分/扣分规则，三种类型：
  - ``per_unit``  按数量计分：单元格数值 × points，可设 cap（单条规则上限）；
  - ``equals``    单元格等于 value 时得 points；
  - ``compare``   单元格数值 op value 成立时得 points（op: > >= < <= == !=）；
- ``bonus_cap``：加分（正数部分）总上限；扣分不受上限影响；
- 总分 = Σ(分项 × 权重) + 加分，按 ``decimals`` 四舍五入后排名；
- 排名：总分高者在前，相同则依次比较 ``tie_break`` 列；仍相同则并列（1,2,2,4）；
  ``rank_scope`` = "group" 时按 ``group_column``（如班级）分别排名。
"""

from __future__ import annotations

import operator
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from ..errors import UserError
from ..i18n import t
from ..security.masking import mask_id_number, mask_name
from .roster import clean_id
from .table_io import SheetSpec, Table, write_xlsx
from .textutil import parse_number

OPS: dict[str, Callable[[float, float], bool]] = {
    ">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le, "==": operator.eq, "!=": operator.ne,
}
RULE_TYPES = ("per_unit", "equals", "compare")


@dataclass
class ScoreItem:
    column: str
    weight: float


@dataclass
class BonusRule:
    column: str
    type: str
    points: float
    description: str = ""
    value: Any = None
    op: str = ">="
    cap: float | None = None


@dataclass
class ScoringConfig:
    name: str
    items: list[ScoreItem]
    bonus_rules: list[BonusRule] = field(default_factory=list)
    bonus_cap: float | None = None
    decimals: int = 2
    tie_break: list[str] = field(default_factory=list)
    rank_scope: str = "all"
    id_column: str = "学号"
    name_column: str = "姓名"
    group_column: str = "班级"
    publish_columns: list[str] = field(default_factory=list)
    mask_id: bool = False
    mask_name: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Any) -> ScoringConfig:
        """校验并构造配置；任何问题都转成通俗的中文说明。"""
        if not isinstance(data, dict):
            raise UserError("errors.scoring_config_unreadable")

        def num(value: Any, what: str, allow_none: bool = False) -> float | None:
            if value is None or value == "":
                if allow_none:
                    return None
                raise UserError("errors.scoring_invalid", reason=t("scoring.reason.empty", what=what))
            try:
                return float(value)
            except (TypeError, ValueError) as exc:
                raise UserError("errors.scoring_invalid", reason=t("scoring.reason.not_number", what=what)) from exc

        name = str(data.get("name") or "").strip() or t("scoring.unnamed")
        items: list[ScoreItem] = []
        for raw in data.get("items") or []:
            column = str((raw or {}).get("column") or "").strip()
            if not column:
                continue
            items.append(ScoreItem(column=column, weight=num(raw.get("weight"), t("scoring.what.weight", column=column)) or 0.0))
        if not items:
            raise UserError("errors.scoring_no_items")
        rules: list[BonusRule] = []
        for raw in data.get("bonus_rules") or []:
            raw = raw or {}
            column = str(raw.get("column") or "").strip()
            if not column:
                continue
            rtype = str(raw.get("type") or "per_unit")
            if rtype not in RULE_TYPES:
                raise UserError("errors.scoring_invalid", reason=t("scoring.reason.bad_type", value=rtype))
            op = str(raw.get("op") or ">=")
            if rtype == "compare":
                if op not in OPS:
                    raise UserError("errors.scoring_invalid", reason=t("scoring.reason.bad_op", value=op))
                num(raw.get("value"), t("scoring.what.value", column=column))
            rules.append(BonusRule(
                column=column, type=rtype, points=num(raw.get("points"), t("scoring.what.points", column=column)) or 0.0,
                description=str(raw.get("description") or ""), value=raw.get("value"), op=op,
                cap=num(raw.get("cap"), t("scoring.what.cap", column=column), allow_none=True),
            ))
        decimals = int(num(data.get("decimals", 2), t("scoring.decimals")) or 0)
        rank_scope = "group" if data.get("rank_scope") == "group" else "all"

        def str_list(value: Any) -> list[str]:
            if isinstance(value, str):
                value = value.replace("，", ",").split(",")
            return [str(v).strip() for v in (value or []) if str(v).strip()]

        return cls(
            name=name, items=items, bonus_rules=rules,
            bonus_cap=num(data.get("bonus_cap"), t("scoring.bonus_cap"), allow_none=True),
            decimals=max(0, min(decimals, 6)), tie_break=str_list(data.get("tie_break")), rank_scope=rank_scope,
            id_column=str(data.get("id_column") or "学号").strip(), name_column=str(data.get("name_column") or "姓名").strip(),
            group_column=str(data.get("group_column") or "班级").strip(),
            publish_columns=str_list(data.get("publish_columns")),
            mask_id=bool(data.get("mask_id")), mask_name=bool(data.get("mask_name")),
        )


@dataclass
class ScoredRow:
    student_id: str
    name: str
    group: str
    record: dict[str, str]
    item_scores: dict[str, float]
    bonus: float
    bonus_details: list[str]
    total: float
    rank: int = 0


@dataclass
class ScoringResult:
    rows: list[ScoredRow]
    warnings: list[dict[str, Any]]  # {"key": 词条键, "params": {...}}


def _round(value: float, decimals: int) -> float:
    q = Decimal(1).scaleb(-decimals)
    return float(Decimal(str(value)).quantize(q, rounding=ROUND_HALF_UP))


def _rule_points(rule: BonusRule, cell: str) -> float:
    if rule.type == "equals":
        return rule.points if cell.strip() == str(rule.value if rule.value is not None else "").strip() else 0.0
    number = parse_number(cell)
    if number is None:
        return 0.0
    if rule.type == "compare":
        target = parse_number(str(rule.value))
        return rule.points if target is not None and OPS[rule.op](number, target) else 0.0
    points = rule.points * number  # per_unit
    if rule.cap is not None:
        cap = abs(rule.cap)
        points = max(-cap, min(cap, points))
    return points


def compute(table: Table, config: ScoringConfig) -> ScoringResult:
    headers = set(table.headers)
    warnings: list[dict[str, Any]] = []
    needed = [i.column for i in config.items] + [r.column for r in config.bonus_rules]
    for column in dict.fromkeys(needed):
        if column not in headers:
            warnings.append({"key": "scoring.warn_missing_column", "params": {"column": column}})
    if config.id_column not in headers:
        raise UserError("errors.scoring_invalid", reason=t("scoring.reason.no_id_column", column=config.id_column))

    bad_values: dict[str, list[str]] = {}
    rows: list[ScoredRow] = []
    skipped = 0
    for record in table.records():
        sid = clean_id(record.get(config.id_column, ""))
        if not sid:
            skipped += 1
            continue
        item_scores: dict[str, float] = {}
        weighted = 0.0
        for item in config.items:
            raw = record.get(item.column, "")
            value = parse_number(raw)
            if value is None:
                if raw.strip() and item.column in headers:
                    bad_values.setdefault(item.column, []).append(raw)
                value = 0.0
            item_scores[item.column] = value
            weighted += value * item.weight
        positive = negative = 0.0
        details: list[str] = []
        for rule in config.bonus_rules:
            pts = _rule_points(rule, record.get(rule.column, ""))
            if pts:
                details.append(f"{rule.description or rule.column}：{pts:+g}")
                if pts > 0:
                    positive += pts
                else:
                    negative += pts
        if config.bonus_cap is not None and positive > config.bonus_cap:
            details.append(t("scoring.detail.capped", cap=f"{config.bonus_cap:g}"))
            positive = config.bonus_cap
        bonus = positive + negative
        total = _round(weighted + bonus, config.decimals)
        rows.append(ScoredRow(
            student_id=sid, name=record.get(config.name_column, ""), group=record.get(config.group_column, ""),
            record=record, item_scores=item_scores, bonus=_round(bonus, config.decimals), bonus_details=details, total=total,
        ))
    if not rows:
        raise UserError("errors.scoring_no_rows")
    for column, values in bad_values.items():
        warnings.append({"key": "scoring.warn_bad_values", "params": {"column": column, "count": len(values), "example": values[0]}})
    if skipped:
        warnings.append({"key": "scoring.warn_no_id", "params": {"count": skipped}})
    _rank(rows, config)
    return ScoringResult(rows=rows, warnings=warnings)


def _rank(rows: list[ScoredRow], config: ScoringConfig) -> None:
    def key(r: ScoredRow) -> tuple[float, ...]:
        tie = [-(parse_number(r.record.get(c, "")) or 0.0) for c in config.tie_break]
        return (-r.total, *tie)

    groups: dict[str, list[ScoredRow]] = {}
    for r in rows:
        groups.setdefault(r.group if config.rank_scope == "group" else "", []).append(r)
    for members in groups.values():
        members.sort(key=key)
        prev: tuple[float, ...] | None = None
        for position, r in enumerate(members, start=1):
            k = key(r)
            r.rank = position if k != prev else members[position - 2].rank
            prev = k
    rows.sort(key=lambda r: (r.group if config.rank_scope == "group" else "", r.rank, r.student_id))


def describe_rules(config: ScoringConfig) -> list[list[str]]:
    """把规则翻译成人能读懂的文字，写进导出文件的"计算规则"页，方便公示和核查。"""
    lines = [[t("scoring.config_name"), config.name]]
    lines += [[t("scoring.rule.item", column=i.column), t("scoring.rule.weight", weight=f"{i.weight:g}")] for i in config.items]
    for r in config.bonus_rules:
        if r.type == "per_unit":
            text = t("scoring.rule.per_unit", points=f"{r.points:g}")
            if r.cap is not None:
                text += t("scoring.rule.cap", cap=f"{r.cap:g}")
        elif r.type == "equals":
            text = t("scoring.rule.equals", value=r.value, points=f"{r.points:+g}")
        else:
            text = t("scoring.rule.compare", op=r.op, value=r.value, points=f"{r.points:+g}")
        lines.append([t("scoring.rule.bonus", name=r.description or r.column), f"{r.column} {text}"])
    if config.bonus_cap is not None:
        lines.append([t("scoring.bonus_cap"), f"{config.bonus_cap:g}"])
    lines.append([t("scoring.rank_scope"), t("scoring.rank_group" if config.rank_scope == "group" else "scoring.rank_all")])
    if config.tie_break:
        lines.append([t("scoring.tie_break"), "、".join(config.tie_break)])
    return lines


def export_result(result: ScoringResult, config: ScoringConfig, path: Path, labels: dict[str, str]) -> Path:
    items = [i.column for i in config.items]
    info_cols = config.publish_columns or [config.id_column, config.name_column, config.group_column]
    pub_headers = [labels["rank"], *info_cols, *items, labels["bonus"], labels["total"]]
    pub_rows: list[list[Any]] = []
    for r in result.rows:
        info: list[Any] = []
        for col in info_cols:
            value = r.record.get(col, "")
            if col == config.id_column and config.mask_id:
                value = mask_id_number(value, keep_last=4)
            elif col == config.name_column and config.mask_name:
                value = mask_name(value)
            info.append(value)
        pub_rows.append([r.rank, *info, *[r.item_scores[c] for c in items], r.bonus, r.total])
    detail_headers = [labels["rank"], config.id_column, config.name_column, config.group_column, *items,
                      labels["bonus"], labels["total"], labels["detail"]]
    detail_rows = [
        [r.rank, r.student_id, r.name, r.group, *[r.item_scores[c] for c in items], r.bonus, r.total, "；".join(r.bonus_details)]
        for r in result.rows
    ]
    return write_xlsx(path, [
        SheetSpec(labels["sheet_publish"], pub_headers, pub_rows, {config.id_column}),
        SheetSpec(labels["sheet_detail"], detail_headers, detail_rows, {config.id_column}),
        SheetSpec(labels["sheet_rules"], ["", ""], describe_rules(config)),
    ])
