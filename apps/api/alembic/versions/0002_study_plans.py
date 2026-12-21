"""学习计划与任务。业务表和用户数据沿用 0001。"""
from alembic import op
import sqlalchemy as sa


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def record_fields():
    return (
        sa.Column("id", sa.Uuid(as_uuid=False), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )


def upgrade():
    op.create_table(
        "study_plans",
        *record_fields(),
        sa.Column("user_id", sa.Uuid(as_uuid=False), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("course_id", sa.Uuid(as_uuid=False), sa.ForeignKey("courses.id"), nullable=False),
        sa.Column("exam_date", sa.Date(), nullable=False),
        sa.Column("daily_minutes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
    )
    active = sa.text("status = 'active' AND deleted_at IS NULL")
    op.create_index(
        "uq_study_plans_active", "study_plans", ["user_id", "course_id"],
        unique=True, sqlite_where=active, postgresql_where=active,
    )
    op.create_table(
        "plan_tasks",
        *record_fields(),
        sa.Column("plan_id", sa.Uuid(as_uuid=False), sa.ForeignKey("study_plans.id"), nullable=False),
        sa.Column("kp_id", sa.Uuid(as_uuid=False), sa.ForeignKey("knowledge_points.id"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("est_minutes", sa.Integer(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
    )
    op.create_index("ix_plan_tasks_plan_order", "plan_tasks", ["plan_id", "sort_order"])


def downgrade():
    op.drop_table("plan_tasks")
    op.drop_table("study_plans")
