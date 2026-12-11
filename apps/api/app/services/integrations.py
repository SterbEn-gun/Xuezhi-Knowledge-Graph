"""模块接入口：由对应负责人在应用初始化时注册具体实现。

处理函数接收数据库会话、当前用户及校验后的请求数据。
未注册的算法或任务模块不能返回成功，也不能动态导入客户端指定的路径。
"""
from app.core.security import error

handlers = {}

def dispatch(name, db, user, payload):
    handler = handlers.get(name)
    if handler is None:
        error(503, 'MODULE_NOT_READY', f'{name} 模块尚未接入，请与对应负责人联调。')
    return handler(db, user, payload)
