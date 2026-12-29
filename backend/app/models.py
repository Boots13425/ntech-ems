import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Index, Integer, LargeBinary, Numeric, String, Table, Text, Time, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class BackupSchedule(Base):
    __tablename__ = 'backup_schedule'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    next_run: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    heartbeat: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint('id = 1', name='ck_backup_schedule_singleton'),)


class BackupRun(Base):
    __tablename__ = 'backup_runs'
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    trigger: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12), default='queued')
    filename: Mapped[str | None] = mapped_column(String(100))
    size_bytes: Mapped[int | None] = mapped_column(Numeric(20, 0))
    error: Mapped[str | None] = mapped_column(String(300))
    __table_args__ = (
        CheckConstraint("trigger IN ('manual','scheduled')", name='ck_backup_trigger'),
        CheckConstraint("status IN ('queued','running','completed','failed','expired')", name='ck_backup_status'),
    )


class EmailConfiguration(Base):
    __tablename__ = "email_configuration"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    host: Mapped[str] = mapped_column(String(253))
    port: Mapped[int] = mapped_column(Integer)
    security: Mapped[str] = mapped_column(String(10))
    sender_name: Mapped[str] = mapped_column(String(150))
    sender_email: Mapped[str] = mapped_column(String(254))
    username_encrypted: Mapped[str | None] = mapped_column(Text)
    password_encrypted: Mapped[str | None] = mapped_column(Text)
    imap_host: Mapped[str | None] = mapped_column(String(253))
    imap_port: Mapped[int] = mapped_column(Integer, default=993)
    imap_username_encrypted: Mapped[str | None] = mapped_column(Text)
    imap_password_encrypted: Mapped[str | None] = mapped_column(Text)
    hourly_limit: Mapped[int] = mapped_column(Integer, default=50)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_email_configuration_singleton"),
        CheckConstraint("port BETWEEN 1 AND 65535", name="ck_email_configuration_port"),
        CheckConstraint("security IN ('starttls', 'tls', 'none')", name="ck_email_configuration_security"),
    )


def association(name, left, right):
    tables = {"responsibility": "responsibilities"}
    return Table(name, Base.metadata,
                 Column(f"{left}_id", UUID(as_uuid=True), ForeignKey(f"{tables.get(left, left + 's')}.id", ondelete="CASCADE"), primary_key=True),
                 Column(f"{right}_id", UUID(as_uuid=True), ForeignKey(f"{tables.get(right, right + 's')}.id", ondelete="CASCADE"), primary_key=True))


user_roles = association("user_roles", "user", "role")
role_permissions = association("role_permissions", "role", "permission")
user_responsibilities = association("user_responsibilities", "user", "responsibility")
responsibility_permissions = association("responsibility_permissions", "responsibility", "permission")


class Entity:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Permission(Entity, Base):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(100), unique=True)


class Role(Entity, Base):
    __tablename__ = "roles"
    name: Mapped[str] = mapped_column(String(40), unique=True)
    permissions: Mapped[list[Permission]] = relationship(secondary=role_permissions, lazy="selectin")


class Responsibility(Entity, Base):
    __tablename__ = "responsibilities"
    name: Mapped[str] = mapped_column(String(80), unique=True)
    permissions: Mapped[list[Permission]] = relationship(secondary=responsibility_permissions, lazy="selectin")


class User(Entity, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(150))
    password_hash: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_secret: Mapped[str | None] = mapped_column(Text)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_last_counter: Mapped[int | None] = mapped_column(Integer)
    roles: Mapped[list[Role]] = relationship(secondary=user_roles, lazy="selectin")
    responsibilities: Mapped[list[Responsibility]] = relationship(secondary=user_responsibilities, lazy="selectin")


class Session(Entity, Base):
    __tablename__ = "sessions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(30))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    user: Mapped[User] = relationship(lazy="joined")


class RecoveryCode(Entity, Base):
    __tablename__ = "recovery_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)


class AuthAttempt(Entity, Base):
    __tablename__ = "auth_attempts"
    key: Mapped[str] = mapped_column(String(64), index=True)
    __table_args__ = (Index("ix_auth_attempt_window", "key", "created_at"),)


class Classification(Entity, Base):
    __tablename__ = "classifications"
    name: Mapped[str] = mapped_column(String(30), unique=True)


organization_classifications = Table("organization_classifications", Base.metadata,
    Column("organization_id", UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
    Column("classification_id", UUID(as_uuid=True), ForeignKey("classifications.id", ondelete="CASCADE"), primary_key=True))


class Organization(Entity, Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(String(180))
    normalized_name: Mapped[str] = mapped_column(String(180), unique=True)
    industry: Mapped[str | None] = mapped_column(String(100), index=True)
    specialty: Mapped[str | None] = mapped_column(String(2000))
    country: Mapped[str] = mapped_column(String(100), default="Cameroon", index=True)
    city: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    website: Mapped[str | None] = mapped_column(String(500))
    address: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    classifications: Mapped[list[Classification]] = relationship(secondary=organization_classifications, lazy="selectin")
    contacts: Mapped[list["Contact"]] = relationship(back_populates="organization", cascade="all, delete-orphan", lazy="selectin")
    partner_profile: Mapped["PartnerProfile | None"] = relationship(back_populates="organization", uselist=False, cascade="all, delete-orphan", lazy="selectin")
    __table_args__ = (CheckConstraint("length(trim(name)) >= 2", name="ck_organization_name"),)


class Contact(Entity, Base):
    __tablename__ = "contacts"
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    full_name: Mapped[str] = mapped_column(String(150))
    job_title: Mapped[str | None] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    organization: Mapped[Organization] = relationship(back_populates="contacts")
    __table_args__ = (
        UniqueConstraint("organization_id", "email", name="uq_contact_org_email"),
        Index("uq_contact_primary", "organization_id", unique=True, postgresql_where=Column("is_primary", Boolean) == True),
    )


partner_capability_links = Table("partner_capability_links", Base.metadata,
    Column("partner_id", UUID(as_uuid=True), ForeignKey("partner_profiles.id", ondelete="CASCADE"), primary_key=True),
    Column("capability_id", UUID(as_uuid=True), ForeignKey("partner_capabilities.id", ondelete="CASCADE"), primary_key=True))


class PartnerCapability(Entity, Base):
    __tablename__ = "partner_capabilities"
    name: Mapped[str] = mapped_column(String(120), unique=True)


class PartnerProfile(Entity, Base):
    __tablename__ = "partner_profiles"
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="prospective")
    category: Mapped[str | None] = mapped_column(String(100))
    commercial_model: Mapped[str | None] = mapped_column(String(100))
    organization: Mapped[Organization] = relationship(back_populates="partner_profile")
    capabilities: Mapped[list[PartnerCapability]] = relationship(secondary=partner_capability_links, lazy="selectin")


class AuditEvent(Entity, Base):
    __tablename__ = "audit_events"
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    __table_args__ = (Index("ix_audit_org_time", "organization_id", "created_at"),)


class EmailAttachment(Entity, Base):
    __tablename__ = "email_attachments"
    name: Mapped[str] = mapped_column(String(180))
    content_type: Mapped[str] = mapped_column(String(120))
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    creator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)


class EmailTemplate(Entity, Base):
    __tablename__ = "email_templates"
    name: Mapped[str] = mapped_column(String(150))
    category: Mapped[str] = mapped_column(String(60))
    subject: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text)
    attachments: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    creator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")


class EmailCampaign(Entity, Base):
    __tablename__ = "email_campaigns"
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('opportunities.id'), index=True)
    name: Mapped[str] = mapped_column(String(150))
    objective: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    subject: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text)
    attachments: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    steps: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(25), default="draft", index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    approved_version: Mapped[int | None] = mapped_column(Integer)
    sender_email: Mapped[str | None] = mapped_column(String(254))
    sender_name: Mapped[str | None] = mapped_column(String(150))
    issue: Mapped[str | None] = mapped_column(Text)


class CampaignRecipient(Entity, Base):
    __tablename__ = "campaign_recipients"
    recipient_type: Mapped[str] = mapped_column(String(20), default="contact", server_default="contact")
    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("email_campaigns.id"), index=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contacts.id", ondelete="SET NULL"), index=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String(254), index=True)
    variables: Mapped[dict] = mapped_column(JSONB)
    outcome: Mapped[str] = mapped_column(String(30), default="pending")
    stopped: Mapped[bool] = mapped_column(Boolean, default=False)
    outreach_active: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("campaign_id", "email", name="uq_campaign_email"),
                     Index("uq_active_outreach_email", "email", unique=True, postgresql_where=Column("outreach_active", Boolean) == True))


class CampaignApproval(Entity, Base):
    __tablename__ = "campaign_approvals"
    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("email_campaigns.id"), index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    version: Mapped[int] = mapped_column(Integer)
    decision: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="")


class OutboundEmail(Entity, Base):
    __tablename__ = "outbound_emails"
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaign_recipients.id"), index=True)
    step: Mapped[int] = mapped_column(Integer)
    subject: Mapped[str] = mapped_column(String(500))
    body: Mapped[str] = mapped_column(Text)
    attachments: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    message_id: Mapped[str] = mapped_column(String(255), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("recipient_id", "step", name="uq_recipient_step"),)


class InboundEmail(Entity, Base):
    __tablename__ = "inbound_emails"
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaign_recipients.id"), index=True)
    mailbox_key: Mapped[str] = mapped_column(String(100), unique=True)
    message_id: Mapped[str | None] = mapped_column(String(998))
    subject: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    sender: Mapped[str] = mapped_column(String(254))


class EmailSuppression(Entity, Base):
    __tablename__ = "email_suppressions"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    reason: Mapped[str] = mapped_column(String(300))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class MailboxSyncState(Base):
    __tablename__ = "mailbox_sync_state"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    identity: Mapped[str] = mapped_column(String(64), default="")
    uid_validity: Mapped[str] = mapped_column(String(40), default="")
    last_uid: Mapped[int] = mapped_column(Integer, default=0)
    last_success: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


class CampaignWorkerState(Base):
    __tablename__ = "campaign_worker_state"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    last_heartbeat: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_completed: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phase: Mapped[str] = mapped_column(String(30))
    error: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (CheckConstraint("id = 1", name="ck_campaign_worker_singleton"),)


class Notification(Entity, Base):
    __tablename__ = "notifications"
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(150))
    message: Mapped[str] = mapped_column(Text)
    path: Mapped[str] = mapped_column(String(200))
    required_permission: Mapped[str | None] = mapped_column(String(100))
    reviewer_only: Mapped[bool] = mapped_column(Boolean, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        Index("ix_notifications_recipient_created", "recipient_id", "created_at", "id"),
        Index("ix_notifications_unread", "recipient_id", postgresql_where=read_at.is_(None)),
    )


class Opportunity(Entity, Base):
    __tablename__ = 'opportunities'
    title: Mapped[str] = mapped_column(String(180))
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('organizations.id'), index=True)
    creator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'), index=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'), index=True)
    stage: Mapped[str] = mapped_column(String(20), default='new', index=True)
    estimated_value: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    currency: Mapped[str] = mapped_column(String(3), default='XAF')
    expected_close: Mapped[date | None] = mapped_column(Date)
    loss_reason: Mapped[str] = mapped_column(String(1000), default='')
    notes: Mapped[str] = mapped_column(Text, default='')
    version: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (
        CheckConstraint("stage IN ('new','qualified','proposal','negotiation','won','lost')", name='ck_opportunity_stage'),
        CheckConstraint('estimated_value IS NULL OR estimated_value >= 0', name='ck_opportunity_value'),
        CheckConstraint("stage != 'lost' OR length(trim(loss_reason)) > 0", name='ck_opportunity_loss_reason'),
    )


class OpportunitySource(Entity, Base):
    __tablename__ = 'opportunity_sources'
    opportunity_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('opportunities.id'), index=True)
    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('email_campaigns.id'), index=True)
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('campaign_recipients.id'), unique=True)


class OpportunityTask(Entity, Base):
    __tablename__ = 'opportunity_tasks'
    opportunity_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('opportunities.id'), index=True)
    title: Mapped[str] = mapped_column(String(180))
    notes: Mapped[str] = mapped_column(Text, default='')
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    overdue_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)


class OpportunityActivity(Entity, Base):
    __tablename__ = 'opportunity_activities'
    opportunity_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('opportunities.id'))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'), index=True)
    action: Mapped[str] = mapped_column(String(100))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    __table_args__ = (Index('ix_opportunity_activity_timeline', 'opportunity_id', 'occurred_at', 'id'),)


task_contributors = Table('task_contributors', Base.metadata,
    Column('task_id', UUID(as_uuid=True), ForeignKey('tasks.id'), primary_key=True),
    Column('user_id', UUID(as_uuid=True), ForeignKey('users.id'), primary_key=True))


class Task(Entity, Base):
    __tablename__ = 'tasks'
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'), index=True)
    creator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'))
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('organizations.id'), index=True)
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('opportunities.id'), index=True)
    priority: Mapped[str] = mapped_column(String(12), default='Normal')
    status: Mapped[str] = mapped_column(String(15), default='Planned', index=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    original_due_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(Text, default='')
    reason: Mapped[str] = mapped_column(Text, default='')
    next_action: Mapped[str] = mapped_column(Text, default='')
    progress: Mapped[int] = mapped_column(Integer, default=0)
    critical_blocker: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    due_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    overdue_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    owner: Mapped[User] = relationship(foreign_keys=[owner_id], lazy='selectin')
    contributors: Mapped[list[User]] = relationship(secondary=task_contributors, lazy='selectin')
    __table_args__ = (
        CheckConstraint('(organization_id IS NOT NULL)::int + (opportunity_id IS NOT NULL)::int = 1', name='ck_task_link'),
        CheckConstraint("status IN ('Planned','In Progress','Blocked','Completed','Cancelled')", name='ck_task_status'),
        CheckConstraint("priority IN ('Low','Normal','High','Critical')", name='ck_task_priority'),
        CheckConstraint('progress BETWEEN 0 AND 100', name='ck_task_progress'),
        CheckConstraint("status NOT IN ('Blocked','Cancelled') OR length(trim(reason)) > 0", name='ck_task_reason'),
        CheckConstraint("status != 'Completed' OR (completed_at IS NOT NULL AND length(trim(outcome)) > 0)", name='ck_task_completion'),
    )


class TaskActivity(Entity, Base):
    __tablename__ = 'task_activities'
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('tasks.id'), index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'))
    action: Mapped[str] = mapped_column(String(50))
    details: Mapped[dict] = mapped_column(JSONB)
    actor: Mapped[User | None] = relationship(lazy='selectin')
    __table_args__ = (Index('ix_task_history', 'task_id', 'created_at', 'id'),)


class TaskDeadline(Entity, Base):
    __tablename__ = 'task_deadlines'
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('tasks.id'), index=True)
    original_due_date: Mapped[date] = mapped_column(Date)
    previous_due_date: Mapped[date] = mapped_column(Date)
    requested_due_date: Mapped[date] = mapped_column(Date)
    effective_due_date: Mapped[date | None] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    requester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'))
    approver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision: Mapped[str] = mapped_column(String(12), default='Pending')
    decision_note: Mapped[str] = mapped_column(Text, default='')
    __table_args__ = (
        CheckConstraint("decision IN ('Pending','Approved','Rejected')", name='ck_task_deadline_decision'),
        Index('uq_task_pending_deadline', 'task_id', unique=True, postgresql_where=Column('decision', String) == 'Pending'),
    )


class TaskEvidence(Entity, Base):
    __tablename__ = 'task_evidence'
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('tasks.id'), index=True)
    attachment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('email_attachments.id'), unique=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    attachment: Mapped[EmailAttachment] = relationship(lazy='selectin')


class ReportCalendar(Entity, Base):
    __tablename__ = 'report_calendars'
    effective_from: Mapped[date] = mapped_column(Date, unique=True)
    weekdays: Mapped[list] = mapped_column(JSONB)
    due_time: Mapped[time] = mapped_column(Time(timezone=False))
    reason: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'))
    __table_args__ = (CheckConstraint("jsonb_typeof(weekdays) = 'array' AND jsonb_array_length(weekdays) BETWEEN 1 AND 7", name='ck_report_calendar_weekdays'),)


class ReportDayException(Entity, Base):
    __tablename__ = 'report_day_exceptions'
    employee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'), index=True)
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text)
    source_reference: Mapped[str] = mapped_column(String(500), default='')
    recorded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'))
    revocation_reason: Mapped[str] = mapped_column(Text, default='')
    __table_args__ = (
        CheckConstraint('end_date >= start_date', name='ck_report_exception_dates'),
        CheckConstraint("kind IN ('approved_leave','non_working','working')", name='ck_report_exception_kind'),
        CheckConstraint("kind != 'approved_leave' OR (employee_id IS NOT NULL AND length(trim(source_reference)) > 0)", name='ck_report_leave_source'),
    )


class DailyReport(Entity, Base):
    __tablename__ = 'daily_reports'
    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'), index=True)
    working_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(25), default='Draft', index=True)
    completed_work: Mapped[str] = mapped_column(Text, default='')
    results_achieved: Mapped[str] = mapped_column(Text, default='')
    pending_work: Mapped[str] = mapped_column(Text, default='')
    blockers_decisions: Mapped[str] = mapped_column(Text, default='')
    next_priorities: Mapped[str] = mapped_column(Text, default='')
    version: Mapped[int] = mapped_column(Integer, default=1)
    first_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_working_date: Mapped[date | None] = mapped_column(Date)
    calendar_context: Mapped[dict] = mapped_column(JSONB, default=dict)
    employee: Mapped[User] = relationship(lazy='selectin')
    __table_args__ = (
        UniqueConstraint('employee_id', 'working_date', name='uq_daily_report_employee_date'),
        CheckConstraint("status IN ('Draft','Submitted','Returned for correction','Accepted')", name='ck_daily_report_status'),
        CheckConstraint('version > 0', name='ck_daily_report_version'),
        CheckConstraint("status = 'Draft' OR (first_submitted_at IS NOT NULL AND last_submitted_at IS NOT NULL)", name='ck_daily_report_submission'),
        CheckConstraint("(status = 'Accepted') = (accepted_at IS NOT NULL)", name='ck_daily_report_acceptance'),
    )


class DailyReportEntry(Entity, Base):
    __tablename__ = 'daily_report_entries'
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('daily_reports.id'), index=True)
    section: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('tasks.id'), index=True)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('organizations.id'), index=True)
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('opportunities.id'), index=True)
    task_activity_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('task_activities.id'))
    opportunity_activity_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('opportunity_activities.id'))
    __table_args__ = (
        CheckConstraint("section IN ('completed_work','results_achieved','pending_work','blockers_decisions','next_priorities')", name='ck_report_entry_section'),
        CheckConstraint('num_nonnulls(task_id, organization_id, opportunity_id) <= 1', name='ck_report_entry_link'),
        CheckConstraint('num_nonnulls(task_activity_id, opportunity_activity_id) <= 1', name='ck_report_entry_source'),
        CheckConstraint('task_activity_id IS NULL OR task_id IS NOT NULL', name='ck_report_entry_task_source'),
        CheckConstraint('opportunity_activity_id IS NULL OR opportunity_id IS NOT NULL', name='ck_report_entry_opportunity_source'),
        CheckConstraint('length(trim(text)) > 0', name='ck_report_entry_text'),
        UniqueConstraint('report_id', 'task_activity_id', name='uq_report_task_activity'),
        UniqueConstraint('report_id', 'opportunity_activity_id', name='uq_report_opportunity_activity'),
    )


class DailyReportDocument(Entity, Base):
    __tablename__ = 'daily_report_documents'
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('daily_reports.id'), index=True)
    attachment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('email_attachments.id'), index=True)
    task_evidence_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('task_evidence.id'))
    size_bytes: Mapped[int] = mapped_column(Integer)
    added_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'))
    attachment: Mapped[EmailAttachment] = relationship(lazy='selectin')
    __table_args__ = (UniqueConstraint('report_id', 'attachment_id', name='uq_report_document'),
                     CheckConstraint('size_bytes > 0', name='ck_report_document_size'))


class DailyReportHistory(Entity, Base):
    __tablename__ = 'daily_report_history'
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('daily_reports.id'), index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'))
    action: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text, default='')
    report_version: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSONB)
    actor: Mapped[User] = relationship(lazy='selectin')
    __table_args__ = (UniqueConstraint('report_id', 'report_version', name='uq_report_history_version'),
                     Index('ix_report_history_time', 'report_id', 'created_at', 'id'))
