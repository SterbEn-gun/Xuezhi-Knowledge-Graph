"""ORM 模型汇总。

Alembic 的 autogenerate 只看得见「被 import 过」的模型，所以每新增一个模型文件，
一定要在这里补一行。其他同学的表（users / courses / materials / graph / mastery）
就绪后按同样格式加进来。
"""

from app.db.base import Base
from app.db.models.plan import KpAttempt, PlanTask, StudyPlan

__all__ = ["Base", "StudyPlan", "PlanTask", "KpAttempt"]
