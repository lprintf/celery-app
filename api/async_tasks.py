from typing import Any, Dict, List, Optional
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from celery.result import AsyncResult

from celery_app.main import app
from utils.response_utils import APIResponse

router = APIRouter(prefix="/async_task", tags=["async tasks"])


class AsyncTaskCreate(BaseModel):
    task: str = Field(..., description="Celery任务名，例如 demo.echo")
    args: Optional[List[Any]] = Field(default=[], description="任务位置参数")
    kwargs: Optional[Dict[str, Any]] = Field(default={}, description="任务关键字参数")


class AsyncTaskResponse(BaseModel):
    task_id: str
    task_name: Optional[str]
    status: str
    result: Any = None
    date_done: Optional[datetime] = None


@router.post("/", response_model=APIResponse[Dict[str, str]])
async def create_async_task(task_data: AsyncTaskCreate):
    """
    创建一个异步任务
    
    任务会被立即提交到队列中，并由可用的worker执行。
    返回任务ID，可用于查询任务状态。
    """
    # 提交任务到Celery队列
    result = app.send_task(
        task_data.task,
        args=task_data.args or [],
        kwargs=task_data.kwargs or {}
    )
    
    return APIResponse(
        data={
            "task_id": result.id,
            "message": "任务已提交到队列，等待执行"
        }
    )


@router.get("/{task_id}", response_model=APIResponse[AsyncTaskResponse])
async def get_task_status(task_id: str):
    """
    查询异步任务状态
    
    根据任务ID获取任务执行状态和结果。
    """
    # 获取任务结果
    result = AsyncResult(task_id, app=app)
    
    # 尝试从meta信息中获取任务名称，如果没有则使用Unknown
    task_name = result.name if result.name else "Unknown"
    
    # 构造响应数据
    task_response = AsyncTaskResponse(
        task_id=task_id,
        task_name=task_name,
        status=result.status,
        result=result.result if result.ready() else None,
        date_done=result.date_done
    )
    
    return APIResponse(data=task_response)


@router.get("/{task_id}/result", response_model=APIResponse[Any])
async def get_task_result(task_id: str):
    """
    获取异步任务执行结果
    
    如果任务已完成，返回任务执行结果；
    如果任务未完成，抛出409异常。
    """
    # 获取任务结果
    result = AsyncResult(task_id, app=app)
    
    if not result.ready():
        raise HTTPException(
            status_code=409,
            detail=f"任务尚未完成，当前状态: {result.status}"
        )
    
    if result.failed():
        raise HTTPException(
            status_code=500,
            detail=f"任务执行失败: {str(result.result)}"
        )
    
    return APIResponse(data=result.result)