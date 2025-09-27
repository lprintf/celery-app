from typing import Any, Generic, Optional, TypeVar

from fastapi.responses import JSONResponse
from pydantic import BaseModel

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    """统一API响应模型"""

    status_code: int = 200
    detail: str = "success"
    data: Optional[T] = None

    class Config:
        """配置模型可接受任意类型数据"""

        arbitrary_types_allowed = True


def frontend_cached(data: Any, max_age: int = 60) -> JSONResponse:
    """
    创建带有缓存控制头的响应

    Args:
        data: 要返回的数据
        max_age: 缓存有效期（秒），默认为60秒
    """
    headers = {
        "Cache-Control": f"public, max-age={max_age}",
        # "Expires": "",  # 让浏览器主要使用max-age
        # "Pragma": "",  # HTTP/1.0兼容性
    }
    return JSONResponse(content=APIResponse(data=data).model_dump(), headers=headers)
