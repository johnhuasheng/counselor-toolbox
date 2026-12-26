"""程序入口：双击可执行文件 → 启动本地服务 → 自动打开浏览器。"""

from __future__ import annotations

import argparse
import contextlib
import logging
import secrets
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

from . import __version__, i18n, instance
from .errors import UserError
from .logging_setup import setup_logging
from .paths import default_data_dir, is_frozen

PREFERRED_PORTS = range(8765, 8800)


def _utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except Exception:
            pass


def pick_folder_dialog() -> None:
    """子进程模式：弹出系统"选择文件夹"对话框，把结果打印到标准输出。"""
    _utf8_stdout()
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askdirectory(parent=root)
        root.destroy()
    except Exception:
        path = ""
    print(path or "")


def _release_console_hotkey() -> None:
    """Windows 用快捷键启动程序时，会把这个快捷键绑定到程序的第一个窗口（这里是黑色控制台窗口），
    之后再按快捷键只会把控制台窗口切到前面。解除绑定后，再按快捷键会重新走快捷方式：
    新启动的进程发现工具箱已在运行，就直接在浏览器中打开它（见 instance.py）。"""
    if sys.platform != "win32":
        return
    with contextlib.suppress(Exception):
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()  # type: ignore[attr-defined]
        if hwnd:
            ctypes.windll.user32.SendMessageW(hwnd, 0x0032, 0, 0)  # type: ignore[attr-defined]  # WM_SETHOTKEY(0)


def find_free_port() -> int:
    for port in PREFERRED_PORTS:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_before_exit() -> None:
    if is_frozen():
        with contextlib.suppress(EOFError):
            input(i18n.t("console.press_enter"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="counselor-toolbox", description="辅导员工具箱 / Counselor Toolbox")
    parser.add_argument("--pick-folder", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=0, help="指定端口（默认自动选择）")
    parser.add_argument("--no-browser", action="store_true", help="启动时不自动打开浏览器")
    parser.add_argument("--data-dir", default="", help="数据目录（默认使用系统用户目录）")
    parser.add_argument("--launcher", action="store_true", help=argparse.SUPPRESS)  # 由快捷方式/快捷键启动
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    if args.pick_folder:
        pick_folder_dialog()
        return 0

    _utf8_stdout()
    if args.launcher:
        _release_console_hotkey()
    import uvicorn

    from .app import create_app
    from .context import AppContext

    data_dir = Path(args.data_dir).expanduser() if args.data_dir else default_data_dir()
    setup_logging(data_dir / "logs")
    log = logging.getLogger("counselor_toolbox")

    running = instance.find_running(data_dir)
    if running:
        # 程序已经在运行（例如用户关掉了浏览器又双击了一次）：直接打开它，不再启动第二个
        print(i18n.t("console.already_running"))
        if args.no_browser:
            print("  " + running)
        else:
            webbrowser.open(running)
        if is_frozen() and not args.launcher:
            time.sleep(4)  # 双击启动时让用户看清提示再关闭窗口；快捷键启动时窗口是最小化的，直接退出
        return 0

    try:
        ctx = AppContext.open(data_dir)
    except UserError as err:
        print(i18n.t(err.key, **err.params))
        _wait_before_exit()
        return 1

    port = args.port or find_free_port()
    token = secrets.token_urlsafe(24)
    app = create_app(ctx, token=token, allowed_hosts={f"127.0.0.1:{port}", f"localhost:{port}"})
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False, log_config=None)
    server = uvicorn.Server(config)

    def request_shutdown() -> None:
        server.should_exit = True

    ctx.shutdown = request_shutdown
    url = instance.app_url(port, token)
    print("=" * 60)
    print(i18n.t("console.title", version=__version__))
    print(i18n.t("console.running") if not args.no_browser else i18n.t("console.running_no_browser"))
    print(i18n.t("console.url_hint"))
    print("  " + url)
    print(i18n.t("console.close_hint"))
    print(i18n.t("console.data_dir", path=str(data_dir)))
    print("=" * 60, flush=True)
    log.info("started version %s", __version__)
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    instance.register(data_dir, port, token)
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        instance.unregister(data_dir, token)
        ctx.jobs.clear()
        ctx.db.close()
        log.info("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
