"""Alembic migration script template for COSMOS INTELLIGENCE."""

${imports if imports else ""}
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = ${repr(branch_labels)}
depends_on = ${repr(depends_on)}


def upgrade() -> None:
    ${upgrade_ops if upgrade_ops else "pass"}


def downgrade() -> None:
    ${downgrade_ops if downgrade_ops else "pass"}