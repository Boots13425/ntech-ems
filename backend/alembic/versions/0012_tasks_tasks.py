"""tasks

Revision ID: 0012_tasks
Revises: 0011_organization_recipients
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import uuid

revision = '0012_tasks'
down_revision = '0011_organization_recipients'
branch_labels = None
depends_on = None

def upgrade():
    # Add only the new capabilities; existing permission selections are untouched.
    codes = ['tasks.read', 'tasks.create', 'tasks.assign', 'tasks.update', 'tasks.evidence', 'tasks.deadline.approve', 'tasks.all']
    for code in codes:
        op.execute(sa.text("INSERT INTO permissions (id, code, created_at, updated_at) VALUES (:id, :code, now(), now()) ON CONFLICT (code) DO NOTHING").bindparams(id=uuid.uuid4(), code=code))
    op.execute("""INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
        WHERE p.code LIKE 'tasks.%' AND (r.name IN ('CEO', 'Manager')
          OR (r.name = 'Staff' AND p.code IN ('tasks.read','tasks.create','tasks.update','tasks.evidence')))
        ON CONFLICT DO NOTHING""")
    op.execute(sa.text("INSERT INTO responsibilities (id, name, created_at, updated_at) VALUES (:id, 'Task Coordination', now(), now()) ON CONFLICT (name) DO NOTHING").bindparams(id=uuid.uuid4()))
    op.execute("""INSERT INTO responsibility_permissions (responsibility_id, permission_id)
        SELECT r.id, p.id FROM responsibilities r CROSS JOIN permissions p
        WHERE r.name = 'Task Coordination' AND p.code LIKE 'tasks.%' AND p.code != 'tasks.all'
        ON CONFLICT DO NOTHING""")
    op.create_table('tasks',
    sa.Column('title', sa.String(length=180), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('owner_id', sa.UUID(), nullable=False),
    sa.Column('creator_id', sa.UUID(), nullable=False),
    sa.Column('organization_id', sa.UUID(), nullable=True),
    sa.Column('opportunity_id', sa.UUID(), nullable=True),
    sa.Column('priority', sa.String(length=12), nullable=False),
    sa.Column('status', sa.String(length=15), nullable=False),
    sa.Column('assigned_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('original_due_date', sa.Date(), nullable=False),
    sa.Column('due_date', sa.Date(), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('outcome', sa.Text(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('next_action', sa.Text(), nullable=False),
    sa.Column('progress', sa.Integer(), nullable=False),
    sa.Column('critical_blocker', sa.Boolean(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('due_notified', sa.Boolean(), nullable=False),
    sa.Column('overdue_notified', sa.Boolean(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("priority IN ('Low','Normal','High','Critical')", name='ck_task_priority'),
    sa.CheckConstraint("status != 'Completed' OR (completed_at IS NOT NULL AND length(trim(outcome)) > 0)", name='ck_task_completion'),
    sa.CheckConstraint("status IN ('Planned','In Progress','Blocked','Completed','Cancelled')", name='ck_task_status'),
    sa.CheckConstraint("status NOT IN ('Blocked','Cancelled') OR length(trim(reason)) > 0", name='ck_task_reason'),
    sa.CheckConstraint('(organization_id IS NOT NULL)::int + (opportunity_id IS NOT NULL)::int = 1', name='ck_task_link'),
    sa.CheckConstraint('progress BETWEEN 0 AND 100', name='ck_task_progress'),
    sa.ForeignKeyConstraint(['creator_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['opportunity_id'], ['opportunities.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_tasks_due_date'), 'tasks', ['due_date'], unique=False)
    op.create_index(op.f('ix_tasks_opportunity_id'), 'tasks', ['opportunity_id'], unique=False)
    op.create_index(op.f('ix_tasks_organization_id'), 'tasks', ['organization_id'], unique=False)
    op.create_index(op.f('ix_tasks_owner_id'), 'tasks', ['owner_id'], unique=False)
    op.create_index(op.f('ix_tasks_status'), 'tasks', ['status'], unique=False)
    op.create_table('task_activities',
    sa.Column('task_id', sa.UUID(), nullable=False),
    sa.Column('actor_id', sa.UUID(), nullable=True),
    sa.Column('action', sa.String(length=50), nullable=False),
    sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_task_activities_task_id'), 'task_activities', ['task_id'], unique=False)
    op.create_index('ix_task_history', 'task_activities', ['task_id', 'created_at', 'id'], unique=False)
    op.create_table('task_contributors',
    sa.Column('task_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('task_id', 'user_id')
    )
    op.create_table('task_deadlines',
    sa.Column('task_id', sa.UUID(), nullable=False),
    sa.Column('original_due_date', sa.Date(), nullable=False),
    sa.Column('previous_due_date', sa.Date(), nullable=False),
    sa.Column('requested_due_date', sa.Date(), nullable=False),
    sa.Column('effective_due_date', sa.Date(), nullable=True),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('requester_id', sa.UUID(), nullable=False),
    sa.Column('approver_id', sa.UUID(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decision', sa.String(length=12), nullable=False),
    sa.Column('decision_note', sa.Text(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("decision IN ('Pending','Approved','Rejected')", name='ck_task_deadline_decision'),
    sa.ForeignKeyConstraint(['approver_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['requester_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_task_deadlines_task_id'), 'task_deadlines', ['task_id'], unique=False)
    op.create_index('uq_task_pending_deadline', 'task_deadlines', ['task_id'], unique=True, postgresql_where=sa.text("decision = 'Pending'"))
    op.create_table('task_evidence',
    sa.Column('task_id', sa.UUID(), nullable=False),
    sa.Column('attachment_id', sa.UUID(), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['attachment_id'], ['email_attachments.id'], ),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('attachment_id')
    )
    op.create_index(op.f('ix_task_evidence_task_id'), 'task_evidence', ['task_id'], unique=False)
    # ### end Alembic commands ###

def downgrade():
    # Never silently discard business history during rollback.
    if op.get_bind().scalar(sa.text('SELECT EXISTS (SELECT 1 FROM tasks)')):
        raise RuntimeError('Task records exist. Keep the additive schema and roll back application code; do not discard task history.')
    op.drop_index(op.f('ix_task_evidence_task_id'), table_name='task_evidence')
    op.drop_table('task_evidence')
    op.drop_index('uq_task_pending_deadline', table_name='task_deadlines', postgresql_where=sa.text("decision = 'Pending'"))
    op.drop_index(op.f('ix_task_deadlines_task_id'), table_name='task_deadlines')
    op.drop_table('task_deadlines')
    op.drop_table('task_contributors')
    op.drop_index('ix_task_history', table_name='task_activities')
    op.drop_index(op.f('ix_task_activities_task_id'), table_name='task_activities')
    op.drop_table('task_activities')
    op.drop_index(op.f('ix_tasks_status'), table_name='tasks')
    op.drop_index(op.f('ix_tasks_owner_id'), table_name='tasks')
    op.drop_index(op.f('ix_tasks_organization_id'), table_name='tasks')
    op.drop_index(op.f('ix_tasks_opportunity_id'), table_name='tasks')
    op.drop_index(op.f('ix_tasks_due_date'), table_name='tasks')
    op.drop_table('tasks')
    # ### end Alembic commands ###
