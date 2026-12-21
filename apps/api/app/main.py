from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from uuid import uuid4

from app.api.v1.qa import router as qa_router
from app.core.config import get_settings

def register_integrations():
    from app.services.plan_integration import register_plan_handlers
    register_plan_handlers()
    if get_settings().local_integration:
        from app.services.local_materials import register_local_materials
        register_local_materials()


register_integrations()
app = FastAPI(title="学智图谱 API", version="0.1.0")
app.include_router(qa_router, prefix="/api/v1")
from app.api.v1.business import router as business_router
from app.api.v1.materials import router as materials_router
from app.api.v1.delegated import router as delegated_router
app.include_router(business_router, prefix='/api/v1')
app.include_router(materials_router, prefix='/api/v1')
app.include_router(delegated_router, prefix='/api/v1')

@app.exception_handler(IntegrityError)
async def data_conflict(request: Request, exc: IntegrityError):
    return JSONResponse({'error': {'code': 'DATA_CONFLICT', 'message': '数据冲突，请刷新后重试。'}, 'trace_id': str(uuid4())}, status_code=409)

@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError):
    return JSONResponse({'error': {'code': 'DATABASE_UNAVAILABLE', 'message': '数据库暂不可用。'}, 'trace_id': str(uuid4())}, status_code=503)


@app.get("/health")
@app.get("/healthz")
def health():
    # 仅检查应用是否存活，不代表数据库或模型服务已就绪。
    return {"status": "ok", "demo_mode": get_settings().demo_mode}


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    payload = exc.detail if isinstance(exc.detail, dict) else {
        "error": {"code": "HTTP_ERROR", "message": str(exc.detail)}, "trace_id": str(uuid4())}
    return JSONResponse(payload, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    return JSONResponse({"error": {"code": "VALIDATION_ERROR", "message": "请求参数不符合接口约定。"},
                         "trace_id": str(uuid4())}, status_code=422)
