from typing import Literal
from uuid import UUID
from datetime import date
from pydantic import BaseModel, Field, ConfigDict, field_validator

class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class Register(Input):
    email: str = Field(min_length=3, max_length=254, pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
    password: str = Field(min_length=10, max_length=128)
    nickname: str = Field(default='', max_length=80)
    @field_validator('email')
    @classmethod
    def normalize_email(cls, value):
        return value.casefold()

class Login(Input):
    email: str
    password: str = Field(max_length=128)

class Refresh(Input):
    refresh_token: str

class CourseInput(Input):
    title: str = Field(min_length=1, max_length=200)
    school: str = Field(default='', max_length=200)
    term: str = Field(default='', max_length=80)

class KpInput(Input):
    name: str = Field(min_length=1, max_length=200)
    summary: str = Field(default='', max_length=3000)
    difficulty: int = Field(default=3, ge=1, le=5)
    aliases: list[str] = Field(default_factory=list, max_length=50)
    source_chunk_ids: list[UUID] = Field(default_factory=list, max_length=100)

class CoursePatch(Input):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    school: str | None = Field(default=None, max_length=200)
    term: str | None = Field(default=None, max_length=80)

class KpPatch(Input):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = Field(default=None, max_length=3000)
    difficulty: int | None = Field(default=None, ge=1, le=5)

class EdgeInput(Input):
    target_id: UUID
    type: Literal['contains', 'depends_on', 'analogy', 'related']
    confidence: float = Field(default=1, ge=0, le=1)

class FeedbackInput(Input):
    answer_id: UUID
    helpful: bool
    comment: str = Field(default='', max_length=2000)

class PlanInput(Input):
    course_id: UUID
    exam_date: date
    daily_minutes: int = Field(ge=1, le=1440)
    focus_kp_ids: list[UUID] = Field(default_factory=list, max_length=100)

class TaskPatch(Input):
    status: Literal['todo', 'done', 'skipped']

class QuizInput(Input):
    course_id: UUID
    kp_ids: list[UUID] = Field(min_length=1, max_length=100)
    types: list[Literal['single','multiple','blank','short','calc','variant']] = Field(min_length=1)
    difficulty: int = Field(ge=1, le=5)
    count: int = Field(ge=1, le=10)

class AnswerItem(Input):
    item_id: UUID
    answer: str = Field(max_length=5000)

class Submission(Input):
    answers: list[AnswerItem] = Field(min_length=1, max_length=100)

class ClassInput(Input):
    course_id: UUID
    name: str = Field(min_length=1, max_length=100)

class JoinClass(Input):
    join_code: str = Field(min_length=1, max_length=32)

class ReportInput(Input):
    course_id: UUID
