"""plan tables: study_plans / plan_tasks / kp_attempts

Revision ID: 0001_plan_tables
Revises:
Create Date: 2026-11-30 15:40:00

为什么手写而不是 autogenerate：这一步只有计划域的三张表，而 users / courses /
knowledge_points 还在并行开发；autogenerate 要连库，还会把别人半成品的表一起卷进来。

外键策略：**目标表存在才建 FK**。这样这条迁移今天就能单独跑通，等全员 schema 齐了，
建议用一次 autogenerate 重生成初始迁移、把这条删掉（见 docs/backend-b-handoff.md）。
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_plan_tables"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)


def _existing_tables() -> set[str]:
    try:
        return set(sa.inspect(op.get_bind()).get_table_names())
    except Exception:  # noqa: BLE001 - 离线模式（--sql）没有 bind，按全量生成
        return {"users", "courses", "knowledge_points"}


def upgrade() -> None:
    existing = _existing_tables()

    op.create_table(
        "study_plans",
        sa.Column("id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("course_id", UUID, nullable=False),
        sa.Column("exam_date", sa.Date(), nullable=False),
        sa.Column("daily_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
        sa.Column("total_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_study_plans_user_id", "study_plans", ["user_id"])
    op.create_index("ix_study_plans_course_id", "study_plans", ["course_id"])

    op.create_table(
        "plan_tasks",
        sa.Column("id", UUID, nullable=False),
        sa.Column("plan_id", UUID, nullable=False),
        sa.Column("kp_id", UUID, nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("est_minutes", sa.Integer(), nullable=False, server_default="22"),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="todo"),
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="learn"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_plan_tasks_plan_id", "plan_tasks", ["plan_id"])
    op.create_index("ix_plan_tasks_due_date", "plan_tasks", ["due_date"])
    op.create_index("ix_plan_tasks_plan_due", "plan_tasks", ["plan_id", "due_date"])
    op.create_index("ix_plan_tasks_plan_kind", "plan_tasks", ["plan_id", "kind"])

    op.create_table(
        "kp_attempts",
        sa.Column("id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("course_id", UUID, nullable=False),
        sa.Column("kp_id", UUID, nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("p_mastery", sa.Float(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_kp_attempts_user_kp_ts", "kp_attempts", ["user_id", "kp_id", "created_at"])
    op.create_index(
        "ix_kp_attempts_user_course_ts", "kp_attempts", ["user_id", "course_id", "created_at"]
    )

    # ---- 外键：目标表在才建，避免「别人的迁移还没跑」时卡住 ----
    op.create_foreign_key(
        "fk_plan_tasks_plan", "plan_tasks", "study_plans", ["plan_id"], ["id"], ondelete="CASCADE"
    )
    if "users" in existing:
        op.create_foreign_key(
            "fk_study_plans_user", "study_plans", "users", ["user_id"], ["id"], ondelete="CASCADE"
        )
        op.create_foreign_key(
            "fk_kp_attempts_user", "kp_attempts", "users", ["user_id"], ["id"], ondelete="CASCADE"
        )
    if "courses" in existing:
        op.create_foreign_key(
            "fk_study_plans_course", "study_plans", "courses", ["course_id"], ["id"], ondelete="CASCADE"
        )
        op.create_foreign_key(
            "fk_kp_attempts_course", "kp_attempts", "courses", ["course_id"], ["id"], ondelete="CASCADE"
        )
    if "knowledge_points" in existing:
        op.create_foreign_key(
            "fk_plan_tasks_kp", "plan_tasks", "knowledge_points", ["kp_id"], ["id"], ondelete="SET NULL"
        )
        op.create_foreign_key(
            "fk_kp_attempts_kp", "kp_attempts", "knowledge_points", ["kp_id"], ["id"], ondelete="CASCADE"
        )


def downgrade() -> None:
    op.drop_table("kp_attempts")
    op.drop_table("plan_tasks")
    op.drop_table("study_plans")
