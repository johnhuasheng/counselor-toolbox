"""Word 模板批量生成。

占位符写法：``{{姓名}}``、``{{学号}}``……（全角花括号 ｛｛姓名｝｝ 也可以，中文输入法下常见）。
占位符名可以是中文、可以带空格，直接对应名单的列名。

Word 经常把一段文字拆成多个"run"（例如 ``{{姓`` 和 ``名}}`` 分属两个格式片段），
简单的字符串替换会失败。这里先拼出整段文字定位占位符，再回写到各个 run，
替换后的文字沿用占位符第一个字符所在 run 的格式。
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from ..errors import UserError
from .textutil import fill_pattern, sanitize_filename, unique_name

PLACEHOLDER = re.compile(r"[{｛]{2}\s*([^{}｛｝]+?)\s*[}｝]{2}")


def builtin_values(today: date | None = None, lang: str = "zh-CN") -> dict[str, str]:
    """内置占位符：今天、日期、年、月、日（每份文档相同）。"""
    d = today or date.today()
    return {
        "今天": f"{d.year}年{d.month}月{d.day}日" if lang == "zh-CN" else d.strftime("%B %d, %Y"),
        "日期": d.isoformat(),
        "年": str(d.year),
        "月": str(d.month),
        "日": str(d.day),
    }


def _load(template: bytes) -> Any:
    try:
        return Document(io.BytesIO(template))
    except Exception as exc:  # python-docx 对损坏文件抛出多种异常
        raise UserError("errors.template_unreadable") from exc


def _all_paragraphs(doc: Any) -> Iterator[Paragraph]:
    """正文（含表格、文本框）以及所有页眉页脚中的段落。"""
    parts = [doc.element.body]
    for section in doc.sections:
        for hf in (
            section.header, section.footer, section.first_page_header, section.first_page_footer,
            section.even_page_header, section.even_page_footer,
        ):
            # 沿用上一节的页眉页脚没有自己的内容；此时访问 _element 会新建空页眉，必须跳过
            if hf.is_linked_to_previous:
                continue
            parts.append(hf._element)
    # 注意：不能用 id() 给 lxml 元素去重——代理对象会被回收复用，导致段落被错误跳过
    for part in parts:
        for p in list(part.iter(qn("w:p"))):
            yield Paragraph(p, None)


def find_placeholders(template: bytes) -> list[str]:
    doc = _load(template)
    names: list[str] = []
    for para in _all_paragraphs(doc):
        text = "".join(run.text for run in para.runs)
        for match in PLACEHOLDER.finditer(text):
            if match.group(1) not in names:
                names.append(match.group(1))
    return names


def _replace_in_paragraph(para: Paragraph, values: dict[str, str]) -> None:
    runs = para.runs
    if not runs:
        return
    texts = [r.text for r in runs]
    full = "".join(texts)
    matches = list(PLACEHOLDER.finditer(full))
    if not matches:
        return
    # 每个字符位置属于哪个 run
    owners: list[tuple[int, int]] = []  # (run 下标, run 内偏移)
    for i, t in enumerate(texts):
        owners.extend((i, j) for j in range(len(t)))
    for match in reversed(matches):
        value = values.get(match.group(1), "")
        start_run, start_off = owners[match.start()]
        end_run, end_off = owners[match.end() - 1]
        if start_run == end_run:
            t = texts[start_run]
            texts[start_run] = t[:start_off] + value + t[end_off + 1 :]
        else:
            texts[start_run] = texts[start_run][:start_off] + value
            for k in range(start_run + 1, end_run):
                texts[k] = ""
            texts[end_run] = texts[end_run][end_off + 1 :]
    for run, text in zip(runs, texts, strict=False):
        if run.text != text:
            run.text = text


def render_document(template: bytes, values: dict[str, str]) -> bytes:
    doc = _load(template)
    for para in _all_paragraphs(doc):
        _replace_in_paragraph(para, values)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@dataclass
class GenerateResult:
    folder: Path
    files: list[Path] = field(default_factory=list)
    zip_path: Path | None = None
    missing_placeholders: list[str] = field(default_factory=list)


def generate_batch(
    template: bytes,
    records: list[dict[str, str]],
    out_dir: Path,
    filename_pattern: str,
    fixed_values: dict[str, str] | None = None,
    today: date | None = None,
    lang: str = "zh-CN",
) -> GenerateResult:
    """为每条记录生成一份 docx。``fixed_values`` 为所有文档共用的值（如"辅导员"）。"""
    if not records:
        raise UserError("errors.docgen_no_records")
    placeholders = find_placeholders(template)
    if not placeholders:
        raise UserError("errors.template_no_placeholders")
    base = {**builtin_values(today, lang), **(fixed_values or {})}
    available = set(base) | set().union(*(r.keys() for r in records))
    result = GenerateResult(folder=out_dir, missing_placeholders=[p for p in placeholders if p not in available])
    out_dir.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    for index, record in enumerate(records, start=1):
        values = {**base, "序号": str(index), **{k: v for k, v in record.items() if v != "" or k not in base}}
        stem = sanitize_filename(fill_pattern(filename_pattern, values) or f"{index:03d}")
        name = unique_name(f"{stem}.docx", used)
        path = out_dir / name
        path.write_bytes(render_document(template, values))
        result.files.append(path)
    return result


def zip_folder(files: list[Path], zip_path: Path) -> Path:
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, arcname=f.name)
    return zip_path
