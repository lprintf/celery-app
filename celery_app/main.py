import math
import time

from celery import Celery

from config import REDIS_URL

# Create the Celery app instance
app = Celery("fb_monitoring")

# Configure Celery with Redis as broker and backend
app.conf.update(
    broker_url=REDIS_URL,
    result_backend=REDIS_URL,
    # Task queue configuration
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=False,
    # Worker configuration
    # worker_concurrency=4, # worker进程数，不配置默认=CPU核心数
    worker_prefetch_multiplier=1,  # 任务执行时，每个worker进程最多执行一个任务
    task_acks_late=True,  # 任务只有在worker完全执行完成后才被确认
    # Beat schedule configuration
    beat_scheduler="redbeat.RedBeatScheduler",
    redbeat_redis_url=REDIS_URL,
    beat_schedule={},
)

# app.autodiscover_tasks()
app.autodiscover_tasks(packages=["celery_app"])


@app.task(bind=True)
def debug_task(self):
    """A simple debug task to test the Celery setup"""
    print(f"Request: {self.request!r}")
    return f"Request: {self.request!r}"


@app.task(bind=True)
def long_running_task(self, duration: int = 10):
    """
    一个模拟耗时操作的任务

    Args:
        duration (int): 任务执行的持续时间（秒），默认为10秒

    Returns:
        dict: 包含任务执行信息的字典
    """
    print(f"开始执行耗时任务，预计耗时 {duration} 秒")

    # 模拟耗时操作，每秒更新一次进度
    for i in range(duration):
        # 模拟一些计算工作
        _ = math.sqrt(i * i + (i + 1) * (i + 1))
        time.sleep(1)
        # 更新任务状态
        self.update_state(
            state="PROGRESS",
            meta={
                "current": i + 1,
                "total": duration,
                "status": f"处理中... {i + 1}/{duration}",
            },
        )

    result = {
        "task_id": self.request.id,
        "duration": duration,
        "status": "任务完成",
        "result": f"成功完成了 {duration} 秒的计算任务",
    }

    print(f"耗时任务完成: {result}")
    return result


@app.task
def cpu_intensive_task(numbers: list):
    """
    CPU密集型任务示例

    Args:
        numbers (list): 需要处理的数字列表

    Returns:
        list: 每个数字的平方根结果
    """
    print(f"开始处理 {len(numbers)} 个数字的平方根计算")
    results = []

    for num in numbers:
        # 模拟复杂的数学计算
        sqrt_result = math.sqrt(num)
        results.append({"number": num, "sqrt": sqrt_result})
        # 模拟计算耗时
        time.sleep(0.1)

    print(f"CPU密集型任务完成，处理了 {len(numbers)} 个数字")
    return results
