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
    worker_prefetch_multiplier=1,
    task_acks_late=True,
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
