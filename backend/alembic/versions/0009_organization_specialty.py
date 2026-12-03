"""Add optional specialty without rewriting existing organizations."""
from alembic import op
import sqlalchemy as sa

revision = "0009_organization_specialty"
down_revision = "0008_opportunity_logbook"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("organizations", sa.Column("specialty", sa.String(2000), nullable=True))


def downgrade():
    op.drop_column("organizations", "specialty")
