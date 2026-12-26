"""docx → PDF。完全离线：调用本机已安装的 Microsoft Word（仅 Windows）或 LibreOffice。

两者都没有时返回 None，界面会提示"可安装免费的 LibreOffice 后再试"，不影响生成 docx。
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ..errors import UserError

log = logging.getLogger(__name__)

_SOFFICE_CANDIDATES = [
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    "/usr/bin/soffice",
    "/usr/bin/libreoffice",
    "/snap/bin/libreoffice",
]


def find_soffice() -> str | None:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    return next((p for p in _SOFFICE_CANDIDATES if os.path.exists(p)), None)


# 本机办公软件的 COM 名称：Microsoft Word，以及兼容 Word 接口的 WPS 文字
OFFICE_PROGIDS = {"word": "Word.Application", "wps": "KWPS.Application"}


def _progid_registered(progid: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + r"\CLSID"):
            pass
        import win32com.client  # noqa: F401
    except Exception:
        return False
    return True


def word_available() -> bool:
    return _progid_registered(OFFICE_PROGIDS["word"])


def available_converters() -> list[str]:
    """本机可用的转换方式，按优先顺序：Word → WPS → LibreOffice。"""
    found = [name for name, progid in OFFICE_PROGIDS.items() if _progid_registered(progid)]
    if find_soffice():
        found.append("libreoffice")
    return found


def detect_converter() -> str | None:
    found = available_converters()
    return found[0] if found else None


def _convert_office(files: list[Path], out_dir: Path, progid: str) -> list[Path]:
    import pythoncom  # type: ignore[import-not-found]
    import win32com.client  # type: ignore[import-not-found]

    pythoncom.CoInitialize()
    app = None
    results: list[Path] = []
    try:
        app = win32com.client.DispatchEx(progid)
        app.Visible = False
        app.DisplayAlerts = 0
        for f in files:
            target = out_dir / (f.stem + ".pdf")
            doc = app.Documents.Open(str(f.resolve()), ReadOnly=True)
            try:
                try:
                    doc.SaveAs2(str(target.resolve()), FileFormat=17)  # 17 = PDF
                except Exception:
                    doc.ExportAsFixedFormat(str(target.resolve()), 17)  # 部分 WPS 版本只支持这个接口
            finally:
                doc.Close(False)
            results.append(target)
    finally:
        if app is not None:
            app.Quit()
        pythoncom.CoUninitialize()
    return results


def _convert_soffice(files: list[Path], out_dir: Path, soffice: str) -> list[Path]:
    with tempfile.TemporaryDirectory() as profile:
        cmd = [
            soffice, f"-env:UserInstallation={Path(profile).as_uri()}", "--headless", "--norestore",
            "--convert-to", "pdf", "--outdir", str(out_dir), *[str(f) for f in files],
        ]
        kwargs: dict[str, object] = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(cmd, check=True, timeout=60 + 20 * len(files), capture_output=True, **kwargs)  # type: ignore[call-overload]
    return [out_dir / (f.stem + ".pdf") for f in files if (out_dir / (f.stem + ".pdf")).exists()]


def convert_to_pdf(files: list[Path], out_dir: Path) -> list[Path]:
    """依次尝试本机可用的转换方式；某个软件出错（如 Word 损坏、弹出激活窗口）时自动换下一个。"""
    converters = available_converters()
    if not converters:
        raise UserError("errors.pdf_no_converter")
    out_dir.mkdir(parents=True, exist_ok=True)
    for converter in converters:
        try:
            if converter in OFFICE_PROGIDS:
                return _convert_office(files, out_dir, OFFICE_PROGIDS[converter])
            soffice = find_soffice()
            if soffice:
                return _convert_soffice(files, out_dir, soffice)
        except Exception as exc:
            log.warning("PDF conversion failed via %s: %s", converter, type(exc).__name__)
    raise UserError("errors.pdf_failed")
