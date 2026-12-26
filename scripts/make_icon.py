"""生成程序图标 packaging/icon.ico（纯 Python，无需额外依赖）。

图形：蓝色圆角底 + 白色工具箱 + 橙色锁扣。用 4×4 超采样做抗锯齿，
输出 Windows .ico（16–256 七种尺寸，PNG 格式嵌入）、macOS .icns（128/256/512）和 PNG。

用法：python scripts/make_icon.py
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIZES = (16, 24, 32, 48, 64, 128, 256)
SUPERSAMPLE = 4

RGBA = tuple[int, int, int, int]
BLUE: RGBA = (37, 99, 235, 255)
DARK_BLUE: RGBA = (29, 78, 216, 255)
WHITE: RGBA = (255, 255, 255, 255)
AMBER: RGBA = (245, 158, 11, 255)


def rounded_rect(x0: float, y0: float, x1: float, y1: float, r: float) -> Callable[[float, float], bool]:
    def inside(x: float, y: float) -> bool:
        if not (x0 <= x <= x1 and y0 <= y <= y1):
            return False
        cx = min(max(x, x0 + r), x1 - r)
        cy = min(max(y, y0 + r), y1 - r)
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r

    return inside


# 图层从下到上；坐标以 256×256 为基准
_handle_outer = rounded_rect(84, 44, 172, 112, 22)
_handle_inner = rounded_rect(104, 64, 152, 120, 8)
LAYERS: list[tuple[Callable[[float, float], bool], RGBA]] = [
    (rounded_rect(8, 8, 248, 248, 52), BLUE),
    (lambda x, y: _handle_outer(x, y) and not _handle_inner(x, y), WHITE),
    (rounded_rect(40, 92, 216, 212, 18), WHITE),
    (rounded_rect(40, 130, 216, 140, 0), DARK_BLUE),
    (rounded_rect(112, 116, 144, 156, 6), AMBER),
]


def render(size: int) -> bytes:
    """返回 RGBA 像素（逐行）。每个像素取 SUPERSAMPLE² 个采样点的平均。"""
    scale = 256 / size
    n = SUPERSAMPLE * SUPERSAMPLE
    out = bytearray()
    for py in range(size):
        for px in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(SUPERSAMPLE):
                for sx in range(SUPERSAMPLE):
                    x = (px + (sx + 0.5) / SUPERSAMPLE) * scale
                    y = (py + (sy + 0.5) / SUPERSAMPLE) * scale
                    color: RGBA = (0, 0, 0, 0)
                    for inside, c in LAYERS:
                        if inside(x, y):
                            color = c
                    # 预乘 alpha 再平均，边缘颜色才不会发黑
                    a = color[3]
                    acc[0] += color[0] * a
                    acc[1] += color[1] * a
                    acc[2] += color[2] * a
                    acc[3] += a
            alpha = acc[3] / n
            if acc[3]:
                out += bytes((round(acc[0] / acc[3]), round(acc[1] / acc[3]), round(acc[2] / acc[3]), round(alpha)))
            else:
                out += b"\0\0\0\0"
    return bytes(out)


def png(size: int, rgba: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    stride = size * 4
    raw = b"".join(b"\0" + rgba[y * stride:(y + 1) * stride] for y in range(size))
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # 8 位 RGBA
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def ico(images: list[tuple[int, bytes]]) -> bytes:
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, data in images:
        dim = 0 if size >= 256 else size  # ICO 中 0 表示 256
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    return head + entries + blobs


def icns(pngs: dict[int, bytes]) -> bytes:
    """macOS 图标：ic07=128、ic08=256、ic09=512，均为 PNG。"""
    body = b""
    for kind, size in ((b"ic07", 128), (b"ic08", 256), (b"ic09", 512)):
        body += kind + struct.pack(">I", 8 + len(pngs[size])) + pngs[size]
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


def main() -> None:
    pngs = {s: png(s, render(s)) for s in (*SIZES, 512)}
    ico_bytes = ico([(s, pngs[s]) for s in SIZES])
    # 打包用（PyInstaller 把它嵌入 exe）
    (ROOT / "packaging" / "icon.ico").write_bytes(ico_bytes)
    (ROOT / "packaging" / "icon-256.png").write_bytes(pngs[256])
    # 运行时用（创建桌面快捷方式 / 启动器时复制出去）
    res = ROOT / "src" / "counselor_toolbox" / "resources"
    (res / "icons").mkdir(exist_ok=True)
    (res / "icons" / "app.ico").write_bytes(ico_bytes)
    (res / "icons" / "app.png").write_bytes(pngs[256])
    (res / "icons" / "app.icns").write_bytes(icns(pngs))
    (res / "static" / "favicon.png").write_bytes(pngs[64])  # 浏览器标签页图标
    print("已生成图标：packaging/icon.ico、resources/icons/、static/favicon.png")


if __name__ == "__main__":
    main()
