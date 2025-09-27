from datetime import timedelta
from typing import Any, Dict, List, Optional, Union

import redis
from celery.schedules import crontab
from celery.schedules import schedule as interval
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from redbeat.schedulers import RedBeatSchedulerEntry

from celery_app.main import app
from utils.response_utils import APIResponse

router = APIRouter(prefix="/scheduled_task", tags=["tasks"])


def get_redis_client():
    """获取 Redis 客户端实例"""

    return redis.from_url(app.conf.redbeat_redis_url)


def get_periodic_task_entry(task_name):
    try:
        entry = RedBeatSchedulerEntry.from_key(f"redbeat:{task_name}", app=app)
    except KeyError:
        raise HTTPException(status_code=404, detail="任务未找到")
    return entry


class TaskCreate(BaseModel):
    name: str = Field(..., description="任务唯一名（用于 redbeat 键）")
    task: str = Field(..., description="Celery 任务名，例如 demo.echo")
    schedule: Union[Dict[str, Any], int, float, str]
    args: Optional[List[Any]] = []
    kwargs: Optional[Dict[str, Any]] = {}
    enabled: bool = True


class TaskUpdate(BaseModel):
    task: Optional[str] = None
    schedule: Optional[Union[Dict[str, Any], int, float, str]] = None
    args: Optional[List[Any]] = None
    kwargs: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = None


class TaskResponse(BaseModel):
    id: str
    name: str
    task: str
    args: List[Any]
    kwargs: Dict[str, Any]
    schedule: Union[Dict[str, Any], int, float, str]
    enabled: bool


@router.post("/", response_model=APIResponse[TaskResponse])
async def create_task(task_data: TaskCreate):
    """创建新任务"""
    # 解析调度配置
    schedule_obj = _parse_schedule(task_data.schedule)

    # 创建 RedBeat 任务条目
    entry = RedBeatSchedulerEntry(
        name=task_data.name,
        task=task_data.task,
        schedule=schedule_obj,
        args=tuple(task_data.args) if task_data.args else (),
        kwargs=task_data.kwargs or {},
        app=app,
        enabled=task_data.enabled,
    )
    entry.save()  # 交给 RedBeat 持久化

    # 创建响应
    task_response = TaskResponse(
        id=task_data.name,
        name=task_data.name,
        task=task_data.task,
        args=list(entry.args),
        kwargs=entry.kwargs,
        schedule=task_data.schedule,
        enabled=entry.enabled,
    )

    return APIResponse(data=task_response)


@router.get("/", response_model=APIResponse[Dict[str, TaskResponse]])
async def list_tasks():
    """列出所有任务"""
    # 获取 Redis 客户端
    redis_client = get_redis_client()

    # 获取所有任务键
    key_prefix = "redbeat:"
    keys = redis_client.keys(key_prefix + "*")

    tasks = {}
    for key in keys:
        # 跳过内部 RedBeat 键
        key_str = key.decode("utf-8") if isinstance(key, bytes) else key
        if key_str.endswith(":lock") or key_str.endswith(":statics"):
            continue

        # 检查键是否为 hash 类型
        if redis_client.type(key) != b"hash":
            continue

        try:
            # 从 Redis 反序列化为 Entry 对象
            entry = RedBeatSchedulerEntry.from_key(key_str, app=app)

            # 创建任务响应
            tasks[entry.name] = TaskResponse(
                id=entry.name,
                name=entry.name,
                task=entry.task,
                args=list(entry.args),
                kwargs=entry.kwargs,
                schedule=_schedule_to_public_json(entry.schedule),
                enabled=entry.enabled,
            )
        except (KeyError, TypeError):
            # 跳过无效键
            continue

    return APIResponse(data=tasks)


@router.get("/{task_name}", response_model=APIResponse[TaskResponse])
async def get_task(task_name: str):
    """获取指定任务"""
    entry = get_periodic_task_entry(task_name)

    # 创建任务响应
    task_response = TaskResponse(
        id=entry.name,
        name=entry.name,
        task=entry.task,
        args=list(entry.args),
        kwargs=entry.kwargs,
        schedule=_schedule_to_public_json(entry.schedule),
        enabled=entry.enabled,
    )

    return APIResponse(data=task_response)


@router.put("/{task_name}", response_model=APIResponse[TaskResponse])
async def update_task(task_name: str, task_update: TaskUpdate):
    """更新任务"""
    # 获取现有任务
    entry = get_periodic_task_entry(task_name)

    # 更新字段（如果提供了）
    if task_update.task is not None:
        entry.task = task_update.task
    if task_update.schedule is not None:
        entry.schedule = _parse_schedule(task_update.schedule)
    if task_update.args is not None:
        entry.args = tuple(task_update.args)
    if task_update.kwargs is not None:
        entry.kwargs = task_update.kwargs
    if task_update.enabled is not None:
        entry.enabled = task_update.enabled

    # 保存更新后的任务
    entry.save()

    # 创建响应
    task_response = TaskResponse(
        id=entry.name,
        name=entry.name,
        task=entry.task,
        args=list(entry.args),
        kwargs=entry.kwargs,
        schedule=(
            task_update.schedule
            if task_update.schedule is not None
            else _schedule_to_public_json(entry.schedule)
        ),
        enabled=entry.enabled,
    )

    return APIResponse(data=task_response)


@router.delete("/{task_name}", response_model=APIResponse[Dict[str, str]])
async def delete_task(task_name: str):
    """删除任务"""
    entry = get_periodic_task_entry(task_name)

    # 删除任务
    entry.delete()

    return APIResponse(data={"message": f"Task '{task_name}' deleted successfully"})


def _parse_schedule(schedule):
    """解析调度配置为 Celery 调度对象"""
    if isinstance(schedule, dict):
        if "seconds" in schedule:
            return interval(run_every=timedelta(seconds=schedule["seconds"]))
        elif "crontab" in schedule:
            # 如果是字符串格式的 crontab
            if isinstance(schedule["crontab"], str):
                parts = schedule["crontab"].split()
                if len(parts) == 5:
                    return crontab(
                        minute=parts[0],
                        hour=parts[1],
                        day_of_week=parts[2],
                        day_of_month=parts[3],
                        month_of_year=parts[4],
                    )
            # 如果是详细字段格式的 crontab
            elif isinstance(schedule["crontab"], dict):
                cron_data = schedule["crontab"]
                return crontab(
                    minute=cron_data.get("minute", "0"),
                    hour=cron_data.get("hour", "*"),
                    day_of_week=cron_data.get("day_of_week", "*"),
                    day_of_month=cron_data.get("day_of_month", "*"),
                    month_of_year=cron_data.get("month_of_year", "*"),
                    tz=cron_data.get("tz"),
                )
    elif isinstance(schedule, (int, float)):
        # 直接的秒数
        return interval(run_every=timedelta(seconds=schedule))

    # 如果无法解析，直接返回原始值让 RedBeat 处理
    return schedule


def _schedule_to_public_json(sch):
    """将调度对象转换为可 JSON 序列化的格式（仅用于 API 输出）"""
    # 处理 interval 调度
    if hasattr(sch, "run_every"):  # interval
        secs = (
            sch.run_every.total_seconds()
            if hasattr(sch.run_every, "total_seconds")
            else sch.run_every
        )
        return {"seconds": int(secs)}

    # 处理 crontab 调度
    if hasattr(sch, "minute") and hasattr(sch, "hour"):  # crontab
        # 尝试获取原始值
        minute = getattr(sch, "_orig_minute", sch.minute)
        hour = getattr(sch, "_orig_hour", sch.hour)
        day_of_week = getattr(sch, "_orig_day_of_week", sch.day_of_week)
        day_of_month = getattr(sch, "_orig_day_of_month", sch.day_of_month)
        month_of_year = getattr(sch, "_orig_month_of_year", sch.month_of_year)

        return {
            "crontab": {
                "minute": str(minute),
                "hour": str(hour),
                "day_of_week": str(day_of_week),
                "day_of_month": str(day_of_month),
                "month_of_year": str(month_of_year),
                "tz": (
                    str(getattr(sch, "tz", None)) if getattr(sch, "tz", None) else None
                ),
            }
        }

    # 其他类型直接返回
    return str(sch)
