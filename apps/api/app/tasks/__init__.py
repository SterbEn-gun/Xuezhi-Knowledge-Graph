"""异步任务包。

所有任务都在这里注册，worker 的启动命令是::

    celery -A app.tasks.celery_app worker -l info -Q default,parse,ai,report

Windows 本地调试必须加 ``-P solo``（指南 7.2 的坑）。
"""

from .celery_app import celery_app

__all__ = ["celery_app"]
