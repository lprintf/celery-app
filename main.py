from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse

from api import api_router
from utils.response_utils import APIResponse

# from db import init_db, close_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    # # 应用启动时初始化数据库
    # await init_db()
    yield
    # # 应用关闭时清理数据库连接
    # await close_db()


app = FastAPI(lifespan=lifespan)


@app.exception_handler(HTTPException)
async def api_exception_handler(request: Request, exc: HTTPException):
    """处理自定义API异常"""
    return JSONResponse(
        content=APIResponse(
            status_code=exc.status_code, detail=exc.detail
        ).model_dump(),
        headers={"Cache-Control": "public, max-age=30"},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """处理请求参数验证异常"""
    return JSONResponse(
        content=APIResponse(
            status_code=400,
            detail=f"参数验证错误: {', '.join([err['msg'] for err in exc.errors()])}",
            data=None,
        ).model_dump(),
        headers={"Cache-Control": "public, max-age=30"},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """处理未捕获的通用异常"""
    return JSONResponse(
        content=APIResponse(
            status_code=500, detail=f"服务器内部错误: {str(exc)}", data=None
        ).model_dump(),
        headers={"Cache-Control": "public, max-age=30"},
    )


# Include API routers
app.include_router(api_router, prefix="/api/v1")
