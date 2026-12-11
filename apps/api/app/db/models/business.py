"""共享的数据存储约定，供业务与算法模块使用这些数据表。"""
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import String, Text, JSON, Float, Integer, ForeignKey, UniqueConstraint, DateTime, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

def now():
    return datetime.now(timezone.utc)

class Base(DeclarativeBase):
    pass

class Record:
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class User(Record, Base):
    __tablename__ = 'users'
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    nickname: Mapped[str] = mapped_column(String(80), default='')
    role: Mapped[str] = mapped_column(String(16), default='student')

class Course(Record, Base):
    __tablename__ = 'courses'
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    title: Mapped[str] = mapped_column(String(200))
    school: Mapped[str] = mapped_column(String(200), default='')
    term: Mapped[str] = mapped_column(String(80), default='')

class Material(Record, Base):
    __tablename__ = 'materials'
    course_id: Mapped[str] = mapped_column(ForeignKey('courses.id'), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    mime: Mapped[str] = mapped_column(String(100), default='application/octet-stream')
    size: Mapped[int] = mapped_column(Integer)
    storage_key: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(24), default='queued')
    stage_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress: Mapped[float] = mapped_column(Float, default=0)

class Chunk(Record, Base):
    __tablename__ = 'material_chunks'
    material_id: Mapped[str] = mapped_column(ForeignKey('materials.id'), index=True)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text)
    heading_path: Mapped[str] = mapped_column(Text, default='')
    page_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)

class KnowledgePoint(Record, Base):
    __tablename__ = 'knowledge_points'
    __table_args__ = (UniqueConstraint('course_id', 'canonical_name'),)
    course_id: Mapped[str] = mapped_column(ForeignKey('courses.id'), index=True)
    name: Mapped[str] = mapped_column(String(200))
    canonical_name: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text, default='')
    difficulty: Mapped[int] = mapped_column(Integer, default=3)
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    source_chunk_ids: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String(16), default='manual')

class Edge(Record, Base):
    __tablename__ = 'kp_edges'
    __table_args__ = (UniqueConstraint('source_id', 'target_id', 'type'),)
    course_id: Mapped[str] = mapped_column(ForeignKey('courses.id'), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey('knowledge_points.id'), index=True)
    target_id: Mapped[str] = mapped_column(ForeignKey('knowledge_points.id'))
    type: Mapped[str] = mapped_column(String(24))
    confidence: Mapped[float] = mapped_column(Float, default=1)
    source: Mapped[str] = mapped_column(String(16), default='manual')

class Mastery(Record, Base):
    __tablename__ = 'user_kp_mastery'
    __table_args__ = (UniqueConstraint('user_id', 'kp_id'),)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    kp_id: Mapped[str] = mapped_column(ForeignKey('knowledge_points.id'))
    p_mastery: Mapped[float] = mapped_column(Float, default=0.3)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    correct: Mapped[int] = mapped_column(Integer, default=0)

class MasteryLog(Record, Base):
    __tablename__ = 'mastery_log'
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    kp_id: Mapped[str] = mapped_column(ForeignKey('knowledge_points.id'))
    p_before: Mapped[float] = mapped_column(Float)
    p_after: Mapped[float] = mapped_column(Float)
    item_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

class ClassRoom(Record, Base):
    __tablename__ = 'classes'
    teacher_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    course_id: Mapped[str] = mapped_column(ForeignKey('courses.id'))
    name: Mapped[str] = mapped_column(String(100))
    join_code: Mapped[str] = mapped_column(String(32), unique=True)

class ClassMember(Record, Base):
    __tablename__ = 'class_members'
    __table_args__ = (UniqueConstraint('class_id', 'student_id'),)
    class_id: Mapped[str] = mapped_column(ForeignKey('classes.id'), index=True)
    student_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)

class Answer(Record, Base):
    __tablename__ = 'qa_answers'
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    course_id: Mapped[str] = mapped_column(ForeignKey('courses.id'))
    question: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    citations: Mapped[list] = mapped_column(JSON, default=list)

class Feedback(Record, Base):
    __tablename__ = 'qa_feedback'
    __table_args__ = (UniqueConstraint('answer_id', 'user_id'),)
    answer_id: Mapped[str] = mapped_column(ForeignKey('qa_answers.id'))
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    helpful: Mapped[bool]
    comment: Mapped[str] = mapped_column(Text, default='')
