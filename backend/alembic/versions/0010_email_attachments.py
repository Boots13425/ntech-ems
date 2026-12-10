"""Add immutable email files and per-message attachment snapshots."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0010_email_attachments'
down_revision = '0009_organization_specialty'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('email_attachments',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('name', sa.String(180), nullable=False),
        sa.Column('content_type', sa.String(120), nullable=False),
        sa.Column('data', sa.LargeBinary(), nullable=False),
        sa.Column('creator_id', sa.UUID(), sa.ForeignKey('users.id'), nullable=False))
    op.create_index('ix_email_attachments_creator_id', 'email_attachments', ['creator_id'])
    for table in ('email_templates', 'email_campaigns', 'outbound_emails'):
        op.add_column(table, sa.Column('attachments', postgresql.JSONB(), nullable=False, server_default='[]'))


def downgrade():
    for table in ('outbound_emails', 'email_campaigns', 'email_templates'):
        op.drop_column(table, 'attachments')
    op.drop_table('email_attachments')
