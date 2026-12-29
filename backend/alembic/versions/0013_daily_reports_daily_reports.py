"""daily_reports

Revision ID: 0013_daily_reports
Revises: 0012_tasks
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import uuid

revision = '0013_daily_reports'
down_revision = '0012_tasks'
branch_labels = None
depends_on = None

def upgrade():
    # No calendar or leave records are invented. Management configures them explicitly.
    for code in ('daily_reports.read', 'daily_reports.write', 'daily_reports.review', 'daily_reports.all', 'daily_reports.calendar'):
        op.execute(sa.text('INSERT INTO permissions (id, code, created_at, updated_at) VALUES (:id, :code, now(), now()) ON CONFLICT (code) DO NOTHING').bindparams(id=uuid.uuid4(), code=code))
    op.execute("""INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
        WHERE p.code LIKE 'daily_reports.%' AND
        (r.name = 'Manager' OR (r.name = 'Staff' AND p.code IN ('daily_reports.read','daily_reports.write'))
        OR (r.name = 'CEO' AND p.code IN ('daily_reports.read','daily_reports.all')))
        ON CONFLICT DO NOTHING""")
    op.create_table('daily_reports',
    sa.Column('employee_id', sa.UUID(), nullable=False),
    sa.Column('working_date', sa.Date(), nullable=False),
    sa.Column('status', sa.String(length=25), nullable=False),
    sa.Column('completed_work', sa.Text(), nullable=False),
    sa.Column('results_achieved', sa.Text(), nullable=False),
    sa.Column('pending_work', sa.Text(), nullable=False),
    sa.Column('blockers_decisions', sa.Text(), nullable=False),
    sa.Column('next_priorities', sa.Text(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('first_submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('due_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('next_working_date', sa.Date(), nullable=True),
    sa.Column('calendar_context', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("(status = 'Accepted') = (accepted_at IS NOT NULL)", name='ck_daily_report_acceptance'),
    sa.CheckConstraint("status = 'Draft' OR (first_submitted_at IS NOT NULL AND last_submitted_at IS NOT NULL)", name='ck_daily_report_submission'),
    sa.CheckConstraint("status IN ('Draft','Submitted','Returned for correction','Accepted')", name='ck_daily_report_status'),
    sa.CheckConstraint('version > 0', name='ck_daily_report_version'),
    sa.ForeignKeyConstraint(['employee_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('employee_id', 'working_date', name='uq_daily_report_employee_date')
    )
    op.create_index(op.f('ix_daily_reports_employee_id'), 'daily_reports', ['employee_id'], unique=False)
    op.create_index(op.f('ix_daily_reports_status'), 'daily_reports', ['status'], unique=False)
    op.create_index(op.f('ix_daily_reports_working_date'), 'daily_reports', ['working_date'], unique=False)
    op.create_table('report_calendars',
    sa.Column('effective_from', sa.Date(), nullable=False),
    sa.Column('weekdays', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('due_time', sa.Time(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('actor_id', sa.UUID(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("jsonb_typeof(weekdays) = 'array' AND jsonb_array_length(weekdays) BETWEEN 1 AND 7", name='ck_report_calendar_weekdays'),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('effective_from')
    )
    op.create_table('report_day_exceptions',
    sa.Column('employee_id', sa.UUID(), nullable=True),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('source_reference', sa.String(length=500), nullable=False),
    sa.Column('recorded_by_id', sa.UUID(), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_by_id', sa.UUID(), nullable=True),
    sa.Column('revocation_reason', sa.Text(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("kind != 'approved_leave' OR (employee_id IS NOT NULL AND length(trim(source_reference)) > 0)", name='ck_report_leave_source'),
    sa.CheckConstraint("kind IN ('approved_leave','non_working','working')", name='ck_report_exception_kind'),
    sa.CheckConstraint('end_date >= start_date', name='ck_report_exception_dates'),
    sa.ForeignKeyConstraint(['employee_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['revoked_by_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_report_day_exceptions_employee_id'), 'report_day_exceptions', ['employee_id'], unique=False)
    op.create_index(op.f('ix_report_day_exceptions_start_date'), 'report_day_exceptions', ['start_date'], unique=False)
    op.create_table('daily_report_history',
    sa.Column('report_id', sa.UUID(), nullable=False),
    sa.Column('actor_id', sa.UUID(), nullable=False),
    sa.Column('action', sa.String(length=40), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('report_version', sa.Integer(), nullable=False),
    sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['report_id'], ['daily_reports.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('report_id', 'report_version', name='uq_report_history_version')
    )
    op.create_index(op.f('ix_daily_report_history_report_id'), 'daily_report_history', ['report_id'], unique=False)
    op.create_index('ix_report_history_time', 'daily_report_history', ['report_id', 'created_at', 'id'], unique=False)
    op.create_table('daily_report_documents',
    sa.Column('report_id', sa.UUID(), nullable=False),
    sa.Column('attachment_id', sa.UUID(), nullable=False),
    sa.Column('task_evidence_id', sa.UUID(), nullable=True),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('added_by_id', sa.UUID(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('size_bytes > 0', name='ck_report_document_size'),
    sa.ForeignKeyConstraint(['added_by_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['attachment_id'], ['email_attachments.id'], ),
    sa.ForeignKeyConstraint(['report_id'], ['daily_reports.id'], ),
    sa.ForeignKeyConstraint(['task_evidence_id'], ['task_evidence.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('report_id', 'attachment_id', name='uq_report_document')
    )
    op.create_index(op.f('ix_daily_report_documents_attachment_id'), 'daily_report_documents', ['attachment_id'], unique=False)
    op.create_index(op.f('ix_daily_report_documents_report_id'), 'daily_report_documents', ['report_id'], unique=False)
    op.create_table('daily_report_entries',
    sa.Column('report_id', sa.UUID(), nullable=False),
    sa.Column('section', sa.String(length=30), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('active', sa.Boolean(), nullable=False),
    sa.Column('task_id', sa.UUID(), nullable=True),
    sa.Column('organization_id', sa.UUID(), nullable=True),
    sa.Column('opportunity_id', sa.UUID(), nullable=True),
    sa.Column('task_activity_id', sa.UUID(), nullable=True),
    sa.Column('opportunity_activity_id', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("section IN ('completed_work','results_achieved','pending_work','blockers_decisions','next_priorities')", name='ck_report_entry_section'),
    sa.CheckConstraint('length(trim(text)) > 0', name='ck_report_entry_text'),
    sa.CheckConstraint('num_nonnulls(task_activity_id, opportunity_activity_id) <= 1', name='ck_report_entry_source'),
    sa.CheckConstraint('num_nonnulls(task_id, organization_id, opportunity_id) <= 1', name='ck_report_entry_link'),
    sa.CheckConstraint('opportunity_activity_id IS NULL OR opportunity_id IS NOT NULL', name='ck_report_entry_opportunity_source'),
    sa.CheckConstraint('task_activity_id IS NULL OR task_id IS NOT NULL', name='ck_report_entry_task_source'),
    sa.ForeignKeyConstraint(['opportunity_activity_id'], ['opportunity_activities.id'], ),
    sa.ForeignKeyConstraint(['opportunity_id'], ['opportunities.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['report_id'], ['daily_reports.id'], ),
    sa.ForeignKeyConstraint(['task_activity_id'], ['task_activities.id'], ),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('report_id', 'opportunity_activity_id', name='uq_report_opportunity_activity'),
    sa.UniqueConstraint('report_id', 'task_activity_id', name='uq_report_task_activity')
    )
    op.create_index(op.f('ix_daily_report_entries_opportunity_id'), 'daily_report_entries', ['opportunity_id'], unique=False)
    op.create_index(op.f('ix_daily_report_entries_organization_id'), 'daily_report_entries', ['organization_id'], unique=False)
    op.create_index(op.f('ix_daily_report_entries_report_id'), 'daily_report_entries', ['report_id'], unique=False)
    op.create_index(op.f('ix_daily_report_entries_task_id'), 'daily_report_entries', ['task_id'], unique=False)
    op.execute("""CREATE FUNCTION protect_daily_report() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Daily reports must retain their history' USING ERRCODE = '23514';
      END IF;
      IF OLD.status = 'Accepted' THEN
        RAISE EXCEPTION 'Accepted reports are immutable' USING ERRCODE = '23514';
      END IF;
      IF NEW.employee_id <> OLD.employee_id OR NEW.working_date <> OLD.working_date OR
         (OLD.first_submitted_at IS NOT NULL AND NEW.first_submitted_at IS DISTINCT FROM OLD.first_submitted_at) THEN
        RAISE EXCEPTION 'Report identity and first submission cannot change' USING ERRCODE = '23514';
      END IF;
      RETURN NEW;
    END $$""")
    op.execute('CREATE TRIGGER protect_daily_report BEFORE UPDATE OR DELETE ON daily_reports FOR EACH ROW EXECUTE FUNCTION protect_daily_report()')
    op.execute("""CREATE FUNCTION protect_report_content() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE parent_id uuid; parent_status varchar;
    BEGIN
      IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Report content must be retained' USING ERRCODE = '23514';
      END IF;
      parent_id := NEW.report_id;
      IF TG_OP = 'UPDATE' AND NEW.report_id <> OLD.report_id THEN
        RAISE EXCEPTION 'Report content cannot be moved' USING ERRCODE = '23514';
      END IF;
      SELECT status INTO parent_status FROM daily_reports WHERE id = parent_id FOR UPDATE;
      IF parent_status <> 'Draft' THEN
        RAISE EXCEPTION 'Only draft report content can change' USING ERRCODE = '23514';
      END IF;
      RETURN NEW;
    END $$""")
    for table in ('daily_report_entries', 'daily_report_documents'):
        op.execute(f'CREATE TRIGGER protect_report_content BEFORE INSERT OR UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION protect_report_content()')
    op.execute("""CREATE FUNCTION retain_report_history() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      RAISE EXCEPTION 'Report history and calendar versions are append-only' USING ERRCODE = '23514';
    END $$""")
    for table in ('daily_report_history', 'report_calendars'):
        op.execute(f'CREATE TRIGGER retain_report_history BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION retain_report_history()')

def downgrade():
    if op.get_bind().scalar(sa.text('SELECT EXISTS (SELECT 1 FROM daily_reports) OR EXISTS (SELECT 1 FROM report_calendars) OR EXISTS (SELECT 1 FROM report_day_exceptions)')):
        raise RuntimeError('Report or calendar records exist; retain the additive schema instead of deleting history')
    op.drop_index(op.f('ix_daily_report_entries_task_id'), table_name='daily_report_entries')
    op.drop_index(op.f('ix_daily_report_entries_report_id'), table_name='daily_report_entries')
    op.drop_index(op.f('ix_daily_report_entries_organization_id'), table_name='daily_report_entries')
    op.drop_index(op.f('ix_daily_report_entries_opportunity_id'), table_name='daily_report_entries')
    op.drop_table('daily_report_entries')
    op.drop_index(op.f('ix_daily_report_documents_report_id'), table_name='daily_report_documents')
    op.drop_index(op.f('ix_daily_report_documents_attachment_id'), table_name='daily_report_documents')
    op.drop_table('daily_report_documents')
    op.drop_index('ix_report_history_time', table_name='daily_report_history')
    op.drop_index(op.f('ix_daily_report_history_report_id'), table_name='daily_report_history')
    op.drop_table('daily_report_history')
    op.drop_index(op.f('ix_report_day_exceptions_start_date'), table_name='report_day_exceptions')
    op.drop_index(op.f('ix_report_day_exceptions_employee_id'), table_name='report_day_exceptions')
    op.drop_table('report_day_exceptions')
    op.drop_table('report_calendars')
    op.drop_index(op.f('ix_daily_reports_working_date'), table_name='daily_reports')
    op.drop_index(op.f('ix_daily_reports_status'), table_name='daily_reports')
    op.drop_index(op.f('ix_daily_reports_employee_id'), table_name='daily_reports')
    op.drop_table('daily_reports')
    for name in ('protect_daily_report', 'protect_report_content', 'retain_report_history'):
        op.execute(f'DROP FUNCTION {name}()')
    # ### end Alembic commands ###
