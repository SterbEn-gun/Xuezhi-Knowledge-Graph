from app.api.v1.responses import MaterialOut, ChunkOut, Page
import hashlib
from pathlib import Path
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, UploadFile, File, Query
from fastapi.responses import FileResponse
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.db.models.business import User, Material, Chunk, now
from app.db.session import get_db
from app.core.config import ROOT, get_settings
from app.core.security import current_user, course_access, error
from app.api.v1.business import public
from app.services.integrations import dispatch, handlers

router = APIRouter(tags=['materials'])

def material_access(db, mid, user, write=False):
    row = db.get(Material, str(mid))
    if row is None or row.deleted_at:
        error(404, 'MATERIAL_NOT_FOUND', '资料不存在。')
    course_access(db, row.course_id, user, write)
    return row

def stored_path(row):
    root = Path(get_settings().storage_root).resolve()
    path = (root / row.storage_key).resolve()
    if not path.is_relative_to(root):
        error(500, 'INVALID_STORAGE', '资料存储路径无效。')
    return path

@router.get('/courses/{course_id}/materials', response_model=Page[MaterialOut])
def list_materials(course_id: UUID, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                   db: Session = Depends(get_db), user: User = Depends(current_user)):
    course_access(db, course_id, user)
    active = (Material.course_id == str(course_id), Material.deleted_at.is_(None))
    count = (select(func.count(Chunk.id)).where(Chunk.material_id == Material.id,
             Chunk.deleted_at.is_(None)).correlate(Material).scalar_subquery())
    rows = db.execute(select(Material, count).where(*active)
                      .order_by(Material.created_at.desc(), Material.id)
                      .offset((page - 1) * size).limit(size))
    return {'items': [{**public(row), 'chunk_count': n} for row, n in rows],
            'total': db.scalar(select(func.count()).select_from(Material).where(*active)),
            'page': page, 'size': size}


@router.post('/courses/{course_id}/materials', response_model=MaterialOut, status_code=202)
async def upload(course_id: UUID, file: UploadFile = File(), db: Session = Depends(get_db), user: User = Depends(current_user)):
    course_access(db, course_id, user, True)
    if 'materials.parse' not in handlers:
        error(503, 'MODULE_NOT_READY', '资料解析 worker 尚未接入，未保存本次上传。')
    filename = (file.filename or '').replace('\\', '/').rsplit('/', 1)[-1]
    if Path(filename).suffix.casefold() not in {'.pdf','.docx','.md','.txt','.png','.jpg','.jpeg'}:
        error(422, 'UNSUPPORTED_FILE', '不支持该文件格式。')
    row = Material(id=str(uuid4()), course_id=str(course_id), filename=filename[:255], mime=file.content_type or 'application/octet-stream',
                   storage_key='', size=0, sha256='', status='queued')
    row.storage_key = f'materials/{row.id}{Path(filename).suffix.casefold()}'
    path = stored_path(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open('xb') as output:
            while block := await file.read(1024*1024):
                size += len(block)
                if size > get_settings().max_upload_mb*1024*1024:
                    error(413, 'FILE_TOO_LARGE', '文件超过上传大小限制。')
                digest.update(block)
                output.write(block)
        if not size:
            error(422, 'EMPTY_FILE', '不能上传空文件。')
        row.size, row.sha256 = size, digest.hexdigest()
        db.add(row)
        db.flush()
        # 处理函数必须在同一个数据库会话中写入事务 outbox 记录。
        # 请求提交后，任务执行器才能读取该记录；不能在资料元数据提交前
        # 直接将任务发布到 Redis。
        task = dispatch('materials.parse', db, user, {'material_id': row.id, 'course_id': row.course_id,
                                                     'storage_key': row.storage_key, 'sha256': row.sha256})
        db.commit()
        return {**public(row), 'task': task, 'chunk_count': task.get('chunk_count') if isinstance(task, dict) else None}
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

@router.get('/materials/{material_id}', response_model=MaterialOut)
def material(material_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = material_access(db, material_id, user)
    count = db.scalar(select(func.count()).select_from(Chunk).where(Chunk.material_id == row.id, Chunk.deleted_at.is_(None)))
    return {**public(row), 'chunk_count': count}

@router.get('/materials/{material_id}/chunks', response_model=Page[ChunkOut])
def chunks(material_id: UUID, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
           db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = material_access(db, material_id, user)
    condition = (Chunk.material_id == row.id, Chunk.deleted_at.is_(None))
    return {'items': [public(c) for c in db.scalars(select(Chunk).where(*condition).order_by(Chunk.seq, Chunk.id).offset((page-1)*size).limit(size))],
            'total': db.scalar(select(func.count()).select_from(Chunk).where(*condition)), 'page': page, 'size': size}

@router.get('/materials/{material_id}/file')
def download(material_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = material_access(db, material_id, user)
    path = stored_path(row)
    if not path.is_file():
        error(404, 'FILE_NOT_FOUND', '原文件不存在。')
    return FileResponse(path, filename=row.filename, media_type=row.mime)

@router.post('/materials/{material_id}/reparse', response_model=MaterialOut, status_code=202)
def reparse(material_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = material_access(db, material_id, user, True)
    if row.status not in {'ready', 'failed'}:
        error(409, 'TASK_IN_PROGRESS', '资料已有处理任务。')
    row.status, row.progress, row.stage_error = 'queued', 0, None
    task = dispatch('materials.reparse', db, user, {'material_id': row.id, 'course_id': row.course_id})
    return {**public(row), 'task': task, 'chunk_count': task.get('chunk_count') if isinstance(task, dict) else None}

@router.delete('/materials/{material_id}', status_code=202)
def delete(material_id: UUID, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = material_access(db, material_id, user, True)
    task = dispatch('materials.delete', db, user, {'material_id': row.id, 'course_id': row.course_id})
    row.deleted_at = now()
    for chunk in db.scalars(select(Chunk).where(Chunk.material_id == row.id)):
        chunk.deleted_at = now()
    return {'id': row.id, 'deleted': True, 'cleanup_task': task}
