"""学习计划领域（F5.1 / F5.2 / F5.4）。

这里只导出**纯算法**，方便单测在没装 fastapi/pydantic 的环境里也能跑；
业务与路由按模块直接 import：

- ``from app.domains.plan.service import PlanService``
- ``from app.domains.plan.router import router, tasks_router``
"""

from .planner import DepEdge, KpNode, PlanResult, PlannedTask, build_plan

__all__ = ["build_plan", "KpNode", "DepEdge", "PlannedTask", "PlanResult"]
