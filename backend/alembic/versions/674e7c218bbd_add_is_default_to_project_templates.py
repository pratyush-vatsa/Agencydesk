"""add is_default to project_templates

Revision ID: 674e7c218bbd
Revises: d28afb91d30d
Create Date: 2026-08-20 21:21:20.394943

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '674e7c218bbd'
down_revision: Union[str, None] = 'd28afb91d30d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STARTER_TEMPLATE_NAMES = (
    "Website Redesign", "Logo Design", "Brand Marketing Campaign", "Mobile App Development",
    "SEO Audit & Optimization", "Social Media Management (Monthly)", "Email Marketing Campaign",
    "E-commerce Store Launch", "Content Marketing / Blog Strategy", "Video Production",
)


def upgrade() -> None:
    op.add_column('project_templates', sa.Column('is_default', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.alter_column('project_templates', 'is_default', server_default=None)

    conn = op.get_bind()
    placeholders = ", ".join(f":name{i}" for i in range(len(STARTER_TEMPLATE_NAMES)))
    params = {f"name{i}": name for i, name in enumerate(STARTER_TEMPLATE_NAMES)}
    conn.execute(
        sa.text(f"UPDATE project_templates SET is_default = true WHERE name IN ({placeholders})"),
        params,
    )


def downgrade() -> None:
    op.drop_column('project_templates', 'is_default')