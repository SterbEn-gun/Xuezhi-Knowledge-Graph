"""计划模块的阈值与权重。

答辩前调参只改这一个文件，别让数字散落在代码里。
所有阈值和《从 0 构建指南》6.7 保持一致。
"""

# ---- 图与前置 ----
#: 低于此置信度的 depends_on 边不参与排序（与前端「低于 0.5 不画」一致）
MIN_EDGE_CONFIDENCE = 0.5
#: 补前置最多递归几层（与 mastery/gap.py 的递归 CTE 上限一致）
MAX_PREREQ_DEPTH = 5

# ---- 时间估算 ----
#: 单个知识点：看讲解 10 分钟 + 3 题 × 4 分钟
DEFAULT_MINUTES_PER_KP = 22
DEFAULT_DAILY_MINUTES = 60

# ---- 掌握度分档（与 mastery 模块保持一致）----
MASTERED_THRESHOLD = 0.8
WEAK_THRESHOLD = 0.45

# ---- 优先级权重：0.5*(1-p) + 0.3*被依赖 + 0.2*重点 ----
PRIORITY_W_MASTERY = 0.5
PRIORITY_W_DEPENDENTS = 0.3
PRIORITY_W_EXAM = 0.2

# ---- 保护 ----
#: 单份计划最多排多少条任务，防止异常数据把计划撑爆
MAX_TASKS_PER_PLAN = 200
