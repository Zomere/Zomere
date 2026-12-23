"""FastAPI 应用入口。

启动：PYTHONPATH=<pylibs> uvicorn app.main:app --reload --port 8000
"""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.errors import BizCode, BizError, ok

settings = get_settings()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
# 隐私红线：日志禁止打印心理数据正文，只打 ID 与耗时
logger = logging.getLogger("qgz")


def create_app() -> FastAPI:
    app = FastAPI(
        title="栖光镇 · 后端服务",
        version="0.1.0",
        description=(
            "学生端小程序与教师端网页共用的后端服务。\n\n"
            "依据《栖光镇后端接口说明文档 V1.2》与《教师端功能与数据需求确认单 V2.0》。\n\n"
            "隐私约定：心绪湖情绪记录与私人笔记仅学生本人可见，"
            "教师与管理员接口不得返回这两类数据。"
        ),
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # 小程序 wx.request 无跨域问题；教师端网页开发期需要
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.app_env == "dev" else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(BizError)
    async def _biz_error_handler(request: Request, exc: BizError):
        return JSONResponse(
            status_code=exc.http_status,
            content={"code": exc.code, "msg": exc.msg, "data": None},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(request: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
        detail = f"{loc}: {first.get('msg', '参数不合法')}" if loc else first.get("msg", "参数不合法")
        return JSONResponse(
            status_code=200,
            content={"code": BizCode.BAD_PARAM, "msg": detail, "data": None},
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        logger.exception("未处理异常 path=%s", request.url.path)
        return JSONResponse(
            status_code=200,
            content={"code": BizCode.SERVER_ERROR, "msg": "服务端错误", "data": None},
        )

    from app.api import (
        admin,
        assignment,
        auth,
        dev,
        echo,
        notice,
        quiz,
        score,
        solar_term,
        story,
        teacher,
        teacher_web,
        upload,
        xuhu,
        year,
    )

    prefix = settings.api_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(quiz.router, prefix=prefix)
    app.include_router(score.router, prefix=prefix)
    app.include_router(assignment.router, prefix=prefix)
    app.include_router(story.router, prefix=prefix)
    app.include_router(echo.router, prefix=prefix)
    app.include_router(solar_term.router, prefix=prefix)
    app.include_router(xuhu.router, prefix=prefix)
    app.include_router(notice.router, prefix=prefix)
    app.include_router(year.router, prefix=prefix)
    app.include_router(upload.router, prefix=prefix)
    app.include_router(teacher.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)
    # 教师端网页（Vue3）与学生端统一走 /api（前端 baseURL=/api，2026-11-28 整改）
    # 注意：teacher_web 内部路由需避开学生端同名路径（/auth/login、/story），
    #       登录走独立 /teacher-auth/login，详见 teacher_web.py。
    app.include_router(teacher_web.router, prefix=prefix)
    # 开发辅助接口只在 dev 环境注册，正式环境物理上不存在
    if settings.app_env == "dev":
        app.include_router(dev.router, prefix=prefix)

    @app.get("/health", tags=["运维"], summary="健康检查")
    def health():
        return ok({"status": "up", "env": settings.app_env, "version": "0.1.0"})

    # 节气卡合成图等静态资源。正式部署换成 COS，这里只服务本地开发。
    from pathlib import Path

    from fastapi.staticfiles import StaticFiles

    static_dir = Path(__file__).resolve().parent.parent / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/", include_in_schema=False)
    def root():
        return ok(
            {
                "service": "栖光镇后端",
                "docs": "/docs",
                "health": "/health",
            }
        )

    return app


app = create_app()