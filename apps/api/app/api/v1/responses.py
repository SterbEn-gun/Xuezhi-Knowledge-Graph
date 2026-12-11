"""导出到 OpenAPI 的响应类型，供前端生成接口客户端。"""
from datetime import datetime
from typing import Generic, TypeVar
from uuid import UUID
from pydantic import BaseModel, ConfigDict

class RecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    deleted_at: datetime | None = None

class UserOut(RecordOut):
    email: str
    nickname: str
    role: str

class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str

class CourseOut(RecordOut):
    owner_id: UUID
    title: str
    school: str
    term: str

T = TypeVar('T')
class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int

class ChunkOut(RecordOut):
    material_id: UUID
    seq: int
    content: str
    heading_path: str
    page_no: int | None
    char_start: int | None
    char_end: int | None

class KpOut(RecordOut):
    course_id: UUID
    name: str
    canonical_name: str
    summary: str
    difficulty: int
    aliases: list[str]
    source_chunk_ids: list[UUID]
    source: str

class GraphNode(KpOut):
    p_mastery: float | None = None

class KpDetail(GraphNode):
    sources: list[ChunkOut]

class EdgeOut(RecordOut):
    course_id: UUID
    source_id: UUID
    target_id: UUID
    type: str
    confidence: float
    source: str

class GraphOut(BaseModel):
    nodes: list[GraphNode]
    edges: list[EdgeOut]

class Prerequisite(GraphNode):
    depth: int
    is_gap: bool

class PrerequisitesOut(BaseModel):
    items: list[Prerequisite]

class MaterialOut(RecordOut):
    course_id: UUID
    filename: str
    mime: str
    size: int
    sha256: str
    status: str
    stage_error: str | None
    progress: float
    chunk_count: int | None = None
    task: dict | None = None
