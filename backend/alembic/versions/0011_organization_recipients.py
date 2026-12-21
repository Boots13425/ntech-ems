"""Distinguish general organization addresses from contact recipients."""
from alembic import op
import sqlalchemy as sa

revision = '0011_organization_recipients'
down_revision = '0010_email_attachments'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('campaign_recipients', sa.Column('recipient_type', sa.String(20), nullable=False, server_default='contact'))


def downgrade():
    op.drop_column('campaign_recipients', 'recipient_type')
