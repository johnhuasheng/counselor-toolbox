"""FastAPI 应用工厂。

安全措施（本机程序也要防范"恶意网页偷偷访问本地服务"）：
- 只监听 127.0.0.1；
- 校验 Host 头，阻止 DNS 重绑定攻击；
- 启动时生成随机令牌，浏览器首次打开带令牌的地址后写入 SameSite=Strict 的 Cookie，
  之后所有 /api 请求都必须带此 Cookie —— 其他网站无法跨站调用本程序的接口。
"""

from __future__ import annotations

import logging
import secrets
import traceback
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from . import i18n, instance
from .api import backup, check, docgen, merge, organize, records, roster, scoring, system, tasks
from .context import AppContext
from .errors import UserError
from .paths import resource_dir

log = logging.getLogger(__name__)
COOKIE_NAME = instance.COOKIE_NAME


class LocalGuard(BaseHTTPMiddleware):
    def __init__(self, app: FastAPI, token: str | None, allowed_hosts: set[str]) -> None:
        super().__init__(app)
        self.token = token
        self.allowed_hosts = allowed_hosts

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        host = request.headers.get("host", "")
        if self.allowed_hosts and host not in self.allowed_hosts:
            return Response("Forbidden host", status_code=403)
        if self.token is None:
            return _no_cache(await call_next(request))
        path = request.url.path
        if path == "/" and request.query_params.get("token"):
            if secrets.compare_digest(request.query_params["token"], self.token):
                resp = RedirectResponse("/", status_code=303)
                resp.set_cookie(COOKIE_NAME, self.token, httponly=True, samesite="strict")
                return resp
        has_cookie = secrets.compare_digest(request.cookies.get(COOKIE_NAME, ""), self.token)
        if path.startswith("/api/") and not has_cookie:
            return JSONResponse(
                {"error": {"code": "errors.session_expired", "message": i18n.t("errors.session_expired")}},
                status_code=401,
            )
        if path == "/" and not has_cookie:
            return HTMLResponse(_reopen_page(), status_code=401)
        return _no_cache(await call_next(request))


def _no_cache(resp: Response) -> Response:
    """所有内容都来自本机，不需要缓存；禁止缓存可保证升级后浏览器立即用上新界面，也避免数据留在浏览器缓存里。"""
    resp.headers.setdefault("Cache-Control", "no-store")
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


def _reopen_page() -> str:
    return (
        "<!doctype html><meta charset='utf-8'><title>辅导员工具箱</title>"
        "<body style='font-family:sans-serif;padding:40px;line-height:1.8'>"
        f"<h2>{i18n.t('errors.session_expired_title')}</h2><p>{i18n.t('errors.session_expired')}</p></body>"
    )


def create_app(ctx: AppContext, token: str | None = None, allowed_hosts: set[str] | None = None) -> FastAPI:
    app = FastAPI(title="Counselor Toolbox", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.ctx = ctx
    app.add_middleware(LocalGuard, token=token, allowed_hosts=allowed_hosts or set())

    @app.exception_handler(UserError)
    async def _user_error(_: Request, exc: UserError) -> JSONResponse:
        log.info("user error: %s", exc.key)
        return JSONResponse(
            {"error": {"code": exc.key, "message": i18n.t(exc.key, **exc.params)}}, status_code=exc.status
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({str(e.get("loc", ["", "?"])[-1]) for e in exc.errors()})
        log.info("validation error on fields: %s", ",".join(fields))
        return JSONResponse(
            {"error": {"code": "errors.bad_request", "message": i18n.t("errors.bad_request")}}, status_code=422
        )

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        # 只记录异常类型和代码位置，不记录异常消息（消息里可能带有学生信息）
        frames = "".join(traceback.format_tb(exc.__traceback__))
        log.error("unexpected %s\n%s", type(exc).__name__, frames)
        return JSONResponse(
            {"error": {"code": "errors.unexpected", "message": i18n.t("errors.unexpected")}}, status_code=500
        )

    for module in (system, roster, merge, check, docgen, organize, tasks, scoring, records, backup):
        app.include_router(module.router)

    static_dir = resource_dir() / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(Path(static_dir) / "index.html", headers={"Cache-Control": "no-store"})

    return app
