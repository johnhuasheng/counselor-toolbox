"""随机生成演示数据。所有姓名、学号、证件号、电话均为随机虚构：

- 证件号以 "99" 开头（不存在的地区码），校验位随机，不可能对应真实的人；
- 手机号以 "100" 开头（不存在的号段）；
- 姓名由常见姓氏与常用字随机组合。

既用于 ``scripts/generate_sample_data.py`` 生成 examples/，也用于测试和程序内"载入演示数据"。
"""

from __future__ import annotations

import csv
import io
import json
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

SURNAMES = list("王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史")
GIVEN = list("伟芳娜敏静丽强磊军洋勇艳杰娟涛明超秀霞平刚桂英华玉萍红娥玲芬燕彬鹏辉宇浩然子轩梓涵一诺欣怡思远晨阳雨萱博文嘉怡俊杰诗琪佳琪天宇昊天若曦")
POLITICAL = ["共青团员", "共青团员", "共青团员", "群众", "中共预备党员"]


@dataclass
class FakeStudent:
    student_id: str
    name: str
    gender: str
    grade: str
    class_name: str
    major: str
    dormitory: str
    phone: str
    id_number: str
    political: str
    father_phone: str = ""
    mother_phone: str = ""


CLASSES = [
    # (年级, 班级, 专业, 学号前缀)
    ("2023级", "计科2301班", "计算机科学与技术", "20230101"),
    ("2023级", "计科2302班", "计算机科学与技术", "20230102"),
    ("2023级", "软工2301班", "软件工程", "20230201"),
    ("2024级", "计科2401班", "计算机科学与技术", "20240101"),
]


def _fake_name(rng: random.Random) -> str:
    given_len = rng.choice([1, 2, 2])
    return rng.choice(SURNAMES) + "".join(rng.choice(GIVEN) for _ in range(given_len))


def _fake_id_number(rng: random.Random, year: int) -> str:
    birth = datetime(year, 1, 1) + timedelta(days=rng.randint(0, 364))
    body = "99" + f"{rng.randint(0, 9999):04d}" + birth.strftime("%Y%m%d") + f"{rng.randint(0, 999):03d}"
    return body + rng.choice("0123456789X")


def make_students(seed: int = 2024, per_class: int = 30) -> list[FakeStudent]:
    rng = random.Random(seed)
    students: list[FakeStudent] = []
    used_names: set[str] = set()
    for grade, class_name, major, prefix in CLASSES:
        birth_year = int(grade[:4]) - 18
        for seq in range(1, per_class + 1):
            name = _fake_name(rng)
            while name in used_names:
                name = _fake_name(rng)
            used_names.add(name)
            students.append(
                FakeStudent(
                    student_id=f"{prefix}{seq:02d}",
                    name=name,
                    gender=rng.choice(["男", "女"]),
                    grade=grade,
                    class_name=class_name,
                    major=major,
                    dormitory=f"{rng.randint(1, 12)}栋{rng.randint(1, 6)}{rng.randint(1, 30):02d}",
                    phone="100" + f"{rng.randint(0, 99999999):08d}",
                    id_number=_fake_id_number(rng, birth_year),
                    political=rng.choice(POLITICAL),
                )
            )
    # 父母手机号用单独的随机数生成器，不影响上面已有字段的随机结果
    parent_rng = random.Random(seed + 1)
    for s in students:
        s.father_phone = "100" + f"{parent_rng.randint(0, 99999999):08d}"
        s.mother_phone = "100" + f"{parent_rng.randint(0, 99999999):08d}"
        if parent_rng.random() < 0.08:  # 少数学生只填了一位家长
            setattr(s, parent_rng.choice(["father_phone", "mother_phone"]), "")
    # 故意制造一对同名学生（不同班），用于演示"同名无法确定"的情况
    students[-1].name = students[5].name
    return students


ROSTER_HEADERS = ["学号", "姓名", "性别", "年级", "班级", "专业", "宿舍", "联系电话", "身份证号", "政治面貌", "父亲电话", "母亲联系方式"]


def roster_rows(students: list[FakeStudent]) -> list[list[str]]:
    return [
        [s.student_id, s.name, s.gender, s.grade, s.class_name, s.major, s.dormitory, s.phone, s.id_number, s.political, s.father_phone, s.mother_phone]
        for s in students
    ]


def _xlsx_bytes(build: Any) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    build(wb.active)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def roster_xlsx(students: list[FakeStudent]) -> bytes:
    def build(ws: Any) -> None:
        ws.title = "学生名单"
        ws.append(["示例学院 学生基本信息表（随机生成，纯属虚构）"])
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(ROSTER_HEADERS))
        ws.append(ROSTER_HEADERS)
        for row in roster_rows(students):
            ws.append(row)

    return _xlsx_bytes(build)


# ------------------------------------------------------------------ 多表合并样例


def submission_files(students: list[FakeStudent], seed: int = 7) -> dict[str, bytes]:
    """模拟 4 位班长各自汇总的"心理健康活动报名表"，格式各不相同。"""
    rng = random.Random(seed)
    by_class: dict[str, list[FakeStudent]] = {}
    for s in students:
        by_class.setdefault(s.class_name, []).append(s)
    base = datetime(2024, 10, 8, 9, 0)

    def when() -> datetime:
        return base + timedelta(minutes=rng.randint(0, 60 * 48))

    files: dict[str, bytes] = {}

    # 1) 计科2301班：有大标题，表头在第 2 行；漏交 3 人
    c1 = by_class["计科2301班"][:-3]

    def b1(ws: Any) -> None:
        ws.append(["计科2301班 心理健康活动报名汇总"])
        ws.merge_cells("A1:F1")
        ws.append(["学号", "姓名", "班级", "提交时间", "是否参加", "备注"])
        for s in c1:
            ws.append([int(s.student_id), s.name, s.class_name, when(), rng.choice(["是", "是", "否"]), ""])

    files["计科2301班-报名汇总.xlsx"] = _xlsx_bytes(b1)

    # 2) 计科2302班：表头在第 3 行、列名不同、班级列是合并单元格、有一人重复提交（后一次修改了选项）
    c2 = by_class["计科2302班"][:-2]

    def b2(ws: Any) -> None:
        ws.append(["填表说明：请各位同学如实填写，周五前交给班长"])
        ws.append(["注：一人一行"])
        ws.append(["学生学号", "学生姓名", "所在班级", "填写时间", "是否参加活动"])
        start = ws.max_row + 1
        for s in c2:
            ws.append([s.student_id, s.name, s.class_name, when().strftime("%Y/%m/%d %H:%M"), "否"])
        dup = c2[0]
        ws.append([dup.student_id, dup.name, dup.class_name, (base + timedelta(days=3)).strftime("%Y/%m/%d %H:%M"), "是"])
        ws.merge_cells(start_row=start, start_column=3, end_row=ws.max_row, end_column=3)

    files["计科2302班.xlsx"] = _xlsx_bytes(b2)

    # 3) 软工2301班：CSV（GBK 编码，Excel 另存为 CSV 的默认效果），列名带"（必填）"；漏交 4 人
    c3 = by_class["软工2301班"][:-4]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["学号（必填）", "姓名", "班级", "提交时间", "参加意向"])
    for s in c3:
        writer.writerow([s.student_id, s.name, s.class_name, when().strftime("%Y-%m-%d %H:%M:%S"), rng.choice(["参加", "不参加"])])
    files["软工2301班.csv"] = buf.getvalue().encode("gb18030")

    # 4) 计科2401班：两行表头（合并单元格）；另有一位 2301 班同学交错了班，时间更晚
    c4 = by_class["计科2401班"][:-1]
    wrong = by_class["计科2301班"][0]

    def b4(ws: Any) -> None:
        ws.append(["计科2401班 报名表"])
        ws.merge_cells("A1:E1")
        ws.append(["学号", "姓名", "班级", "活动信息", None])
        ws.append([None, None, None, "是否参加", "备注"])
        ws.merge_cells("A2:A3")
        ws.merge_cells("B2:B3")
        ws.merge_cells("C2:C3")
        ws.merge_cells("D2:E2")
        for s in c4:
            ws.append([s.student_id, s.name, s.class_name, rng.choice(["是", "否"]), ""])
        ws.append([wrong.student_id, wrong.name, wrong.class_name, "是", "交错班了"])

    files["计科2401班.xlsx"] = _xlsx_bytes(b4)
    return files


# ------------------------------------------------------------------ Word 模板


def template_docx() -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    doc = Document()
    doc.sections[0].header.paragraphs[0].text = "示例学院学生工作办公室（演示模板）  {{今天}}"
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("在 读 证 明")
    run.bold = True
    run.font.size = Pt(20)
    p = doc.add_paragraph("兹证明 ")
    # 故意把占位符拆在多个格式不同的 run 里，模拟 Word 编辑后的真实情况
    r = p.add_run("{{姓")
    r.bold = True
    r2 = p.add_run("名}}")
    r2.bold = True
    p.add_run("（学号：{{学号}}），系我院{{专业}}专业{{年级}}学生，现就读于{{班级}}。")
    doc.add_paragraph("特此证明。")
    table = doc.add_table(rows=2, cols=2)
    table.style = "Table Grid"
    table.cell(0, 0).text = "宿舍"
    table.cell(0, 1).text = "{{宿舍}}"
    table.cell(1, 0).text = "辅导员"
    table.cell(1, 1).text = "{{辅导员}}"
    end = doc.add_paragraph("{{年}}年{{月}}月{{日}}日")
    end.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ 文件整理样例


def material_files(students: list[FakeStudent], seed: int = 11) -> dict[str, bytes]:
    """模拟学生交上来的"心得体会"，命名五花八门。"""
    rng = random.Random(seed)
    pool = [s for s in students if s.class_name == "计科2301班"]
    files: dict[str, bytes] = {}
    patterns = [
        "{sid}{name}心得体会.docx",
        "心得-{name}.docx",
        "{name} {sid}.txt",
        "{sid}_{name}_学习心得.pdf",
        "{name}的心得.txt",
    ]
    for s in pool[:-5]:
        name = rng.choice(patterns).format(sid=s.student_id, name=s.name)
        files[name] = f"演示文件：{s.name} 的心得体会（虚构内容）".encode()
    files["新建文本文档.txt"] = "没有写名字的文件".encode()
    files["心得体会(1).docx"] = "无法识别是谁交的".encode()
    return files


# ------------------------------------------------------------------ 评分样例


def scoring_xlsx(students: list[FakeStudent], seed: int = 3) -> bytes:
    rng = random.Random(seed)
    pool = [s for s in students if s.grade == "2023级"]

    def build(ws: Any) -> None:
        ws.title = "综测原始数据"
        ws.append(["学号", "姓名", "班级", "学业成绩", "德育成绩", "体育成绩", "校级奖励次数", "班干部", "不及格门数"])
        for s in pool:
            ws.append([
                s.student_id, s.name, s.class_name,
                round(rng.uniform(60, 98), 1), round(rng.uniform(70, 100), 1), round(rng.uniform(60, 100), 1),
                rng.choice([0, 0, 0, 1, 1, 2, 3]), rng.choice(["是", "否", "否", "否"]), rng.choice([0, 0, 0, 0, 1, 2]),
            ])

    return _xlsx_bytes(build)


def scoring_config() -> dict[str, Any]:
    from .paths import resource_dir

    with (resource_dir() / "defaults" / "scoring_example.json").open(encoding="utf-8") as fh:
        data: dict[str, Any] = json.load(fh)
    return data


EXAMPLES_README = """# 演示数据说明

本目录下所有文件均由 `scripts/generate_sample_data.py` **随机生成**，姓名、学号、证件号、电话全部虚构：

- 证件号以 `99` 开头（不存在的地区码），手机号以 `100` 开头（不存在的号段）；
- 姓名由常见姓氏与常用字随机组合，如与真实人物重名纯属巧合。

| 目录 | 用途 |
|---|---|
| `名单/学生名单.xlsx` | 导入【学生名单】（第一行是大标题，表头在第二行） |
| `合并/` | 【表格合并】与【提交核对】：4 个班长交来的报名表，格式各不相同（表头位置不同、列名不同、合并单元格、两行表头、GBK 编码的 CSV、重复提交） |
| `模板/在读证明模板.docx` | 【批量生成文档】的 Word 模板（含 `{{姓名}}` 等占位符） |
| `文件整理/心得体会/` | 【文件整理】：学生交来的文件，命名五花八门 |
| `评分/` | 【评分计算】：原始成绩表与评分配置示例 |

重新生成：`python scripts/generate_sample_data.py`
"""


def write_examples(out_dir: Path, seed: int = 2024) -> dict[str, Any]:
    """把全部演示文件写入 ``out_dir``，返回生成清单。"""
    students = make_students(seed)
    written: list[str] = []

    def save(rel: str, data: bytes) -> None:
        path = out_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        written.append(rel)

    save("名单/学生名单.xlsx", roster_xlsx(students))
    for name, data in submission_files(students).items():
        save(f"合并/{name}", data)
    save("模板/在读证明模板.docx", template_docx())
    for name, data in material_files(students).items():
        save(f"文件整理/心得体会/{name}", data)
    save("评分/综合测评原始成绩.xlsx", scoring_xlsx(students))
    save("评分/综合测评配置示例.json", json.dumps(scoring_config(), ensure_ascii=False, indent=2).encode("utf-8"))
    save("README.md", EXAMPLES_README.encode("utf-8"))
    return {"students": len(students), "files": written}
