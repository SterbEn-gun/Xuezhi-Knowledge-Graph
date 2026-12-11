from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    course_id: UUID | Literal["demo-ds"]
    question: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    kp_id: UUID | None = None


class Chunk(BaseModel):
    chunk_id: str
    material_id: str
    course_id: str
    content: str
    heading_path: str = ""
    page_no: int | None = None
    char_start: int | None = None
    char_end: int | None = None


class Citation(BaseModel):
    source_id: str
    chunk_id: str
    material_id: str
    heading: str
    page_no: int | None
    char_start: int | None
    char_end: int | None
    snippet: str
