"""Daily reports: employee ownership, source access and immutable submission history."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import false, or_, select

from app.core.permissions import effective_permissions
from app.core.security import audit
from app.models import (DailyReport, DailyReportEntry, DailyReportDocument, DailyReportHistory,
    ReportCalendar, ReportDayException, Task, TaskActivity, TaskEvidence, Opportunity, OpportunityActivity,
    Organization, User, utcnow)
from app.report_schemas import SECTIONS
from app.services import tasks

ZONE = ZoneInfo('Africa/Douala')


def is_ceo(user):
    return any(r.name == 'CEO' for r in user.roles)


def manager(user):
    return any(r.name == 'Manager' for r in user.roles)


def check_write(user, permission='daily_reports.write'):
    # CEO read-only takes precedence even over custom grants or multiple roles.
    if is_ceo(user) or permission not in effective_permissions(user):
        raise HTTPException(403, 'You cannot perform this daily-report action')
    if permission in ('daily_reports.review', 'daily_reports.calendar') and not manager(user):
        raise HTTPException(403, 'This action requires an authorised manager')


def source_scope(query, user):
    from app.api.organizations import scoped as org_scope
    permissions = effective_permissions(user)
    task_ids = tasks.scope(select(Task.id), user)
    org_ids = org_scope(select(Organization.id), user)
    if 'organizations.read' not in permissions:
        org_ids = org_ids.where(false())
    opportunity_ids = select(Opportunity.id)
    if 'opportunities.read' not in permissions:
        opportunity_ids = opportunity_ids.where(false())
    # Include archived entries, since they can still appear in historical snapshots.
    denied_entries = select(DailyReportEntry.report_id).where(or_(
        DailyReportEntry.task_id.is_not(None) & DailyReportEntry.task_id.not_in(task_ids),
        DailyReportEntry.organization_id.is_not(None) & DailyReportEntry.organization_id.not_in(org_ids),
        DailyReportEntry.opportunity_id.is_not(None) & DailyReportEntry.opportunity_id.not_in(opportunity_ids)))
    denied_documents = select(DailyReportDocument.report_id).join(TaskEvidence,
        TaskEvidence.id == DailyReportDocument.task_evidence_id).where(TaskEvidence.task_id.not_in(task_ids))
    return query.where(DailyReport.id.not_in(denied_entries), DailyReport.id.not_in(denied_documents))


def scope(query, user):
    if not user.is_active or 'daily_reports.read' not in effective_permissions(user):
        return query.where(false())
    if 'daily_reports.all' not in effective_permissions(user):
        query = query.where(DailyReport.employee_id == user.id)
    return source_scope(query, user)


def get_report(db, user, id, lock=False):
    query = scope(select(DailyReport).where(DailyReport.id == id), user)
    if lock:
        query = query.with_for_update(of=DailyReport)
    row = db.scalar(query)
    if not row:
        raise HTTPException(404, 'Daily report not found')
    return row


def edit_report(db, user, id, version, states=('Draft',)):
    check_write(user)
    row = get_report(db, user, id, True)
    if row.employee_id != user.id:
        raise HTTPException(403, 'You may only change your own report')
    if row.version != version:
        raise HTTPException(409, 'This report changed. Refresh before saving again.')
    if row.status not in states:
        raise HTTPException(409, 'This report cannot be edited in its current state')
    return row


def check_link(db, user, entry):
    if entry.task_id:
        tasks.get_task(db, user, entry.task_id)
    elif entry.organization_id or entry.opportunity_id:
        tasks.linked_record(db, user, entry.organization_id, entry.opportunity_id)


def calendar_context(db, employee, day):
    end = day + timedelta(days=366)
    schedules = list(db.scalars(select(ReportCalendar).where(ReportCalendar.effective_from <= end)
        .order_by(ReportCalendar.effective_from.desc())))
    exceptions = list(db.scalars(select(ReportDayException).where(ReportDayException.revoked_at.is_(None),
        ReportDayException.start_date <= end, ReportDayException.end_date >= day,
        or_(ReportDayException.employee_id.is_(None), ReportDayException.employee_id == employee.id))))

    def evaluate(value):
        schedule = next((s for s in schedules if s.effective_from <= value), None)
        matches = [e for e in exceptions if e.start_date <= value <= e.end_date]
        for kind in ('approved_leave', 'non_working'):
            if any(e.kind == kind for e in matches):
                return False, kind, schedule
        if not schedule:
            return None, 'calendar_unconfigured', None
        working = value.weekday() in schedule.weekdays or any(e.kind == 'working' for e in matches)
        return working, 'working_day' if working else 'non_working', schedule

    working, reason, schedule = evaluate(day)
    required = working
    if is_ceo(employee) or not employee.is_active or day < employee.created_at.astimezone(ZONE).date():
        required = False
        reason = 'employee_not_required'
    next_date = None
    for offset in range(1, 367):
        candidate = day + timedelta(days=offset)
        if evaluate(candidate)[0] is True:
            next_date = candidate
            break
    due = datetime.combine(day, schedule.due_time, ZONE).astimezone(timezone.utc) if working and schedule else None
    return dict(working_date=day, working=working, obligation_required=required, reason=reason,
        due_at=due, next_working_date=next_date, calendar_id=schedule.id if schedule else None)


def stamp_context(db, row):
    context = calendar_context(db, row.employee, row.working_date)
    row.due_at = context['due_at']
    row.next_working_date = context['next_working_date']
    row.calendar_context = {k: str(v) if k in ('working_date', 'due_at', 'next_working_date', 'calendar_id') and v is not None else v
                            for k, v in context.items()}


def summary(row):
    def timestamp(value):
        return value.astimezone(timezone.utc).isoformat() if value else None
    return dict(id=str(row.id), employee_id=str(row.employee_id), employee=row.employee.full_name,
        working_date=row.working_date.isoformat(), status=row.status, version=row.version,
        first_submitted_at=timestamp(row.first_submitted_at),
        last_submitted_at=timestamp(row.last_submitted_at),
        accepted_at=timestamp(row.accepted_at), due_at=timestamp(row.due_at),
        late=(row.last_submitted_at > row.due_at) if row.last_submitted_at and row.due_at else None,
        next_working_date=row.next_working_date.isoformat() if row.next_working_date else None,
        calendar_context=row.calendar_context,
        **{s: getattr(row, s) for s in SECTIONS})


def entry_json(row):
    return dict(id=str(row.id), section=row.section, text=row.text, active=row.active,
        source='ems' if row.task_activity_id or row.opportunity_activity_id else 'manual',
        **{k: str(getattr(row, k)) if getattr(row, k) else None for k in
            ('task_id', 'organization_id', 'opportunity_id', 'task_activity_id', 'opportunity_activity_id')})


def document_json(row):
    return dict(id=str(row.id), name=row.attachment.name, size=row.size_bytes,
        content_type=row.attachment.content_type, created_at=row.created_at.isoformat(),
        added_by_id=str(row.added_by_id), task_evidence_id=str(row.task_evidence_id) if row.task_evidence_id else None)


def snapshot(db, row):
    return {**summary(row), 'entries': [entry_json(e) for e in db.scalars(select(DailyReportEntry)
        .where(DailyReportEntry.report_id == row.id, DailyReportEntry.active.is_(True)).order_by(DailyReportEntry.created_at, DailyReportEntry.id))],
        'documents': [document_json(d) for d in db.scalars(select(DailyReportDocument)
            .where(DailyReportDocument.report_id == row.id).order_by(DailyReportDocument.created_at, DailyReportDocument.id))]}


def record(db, row, actor, action, reason=''):
    db.flush()
    db.add(DailyReportHistory(report_id=row.id, actor_id=actor.id, action=action, reason=reason,
        report_version=row.version, snapshot=snapshot(db, row)))
    audit(db, actor, 'daily_report.' + action, 'daily_report', row.id, report_version=row.version)


def populate(db, row, actor):
    start = datetime.combine(row.working_date, time.min, ZONE).astimezone(timezone.utc)
    end = start + timedelta(days=1)
    task_ids = tasks.scope(select(Task.id), actor)
    # Only the employee's own recorded actions, never everybody's activity on an assigned task.
    events = list(db.scalars(select(TaskActivity).where(TaskActivity.actor_id == actor.id,
        TaskActivity.created_at >= start, TaskActivity.created_at < end, TaskActivity.task_id.in_(task_ids))
        .order_by(TaskActivity.created_at, TaskActivity.id)))
    seen_tasks = set(db.scalars(select(DailyReportEntry.task_activity_id).where(DailyReportEntry.report_id == row.id)))
    seen_opportunities = set(db.scalars(select(DailyReportEntry.opportunity_activity_id).where(DailyReportEntry.report_id == row.id)))
    added = 0
    for event in events:
        if event.id in seen_tasks:
            continue
        details = event.details
        status = details.get('status')
        section = 'completed_work' if status == 'Completed' else 'blockers_decisions' if status == 'Blocked' else 'pending_work'
        text = '\n'.join(str(details[k]) for k in ('note', 'outcome', 'reason', 'next_action', 'title', 'name') if details.get(k))
        db.add(DailyReportEntry(report_id=row.id, section=section, text=text or event.action.replace('_', ' '),
            task_id=event.task_id, task_activity_id=event.id))
        added += 1
    if 'opportunities.read' in effective_permissions(actor):
        events = db.scalars(select(OpportunityActivity).where(OpportunityActivity.actor_id == actor.id,
            OpportunityActivity.occurred_at >= start, OpportunityActivity.occurred_at < end)
            .order_by(OpportunityActivity.occurred_at, OpportunityActivity.id))
        for event in events:
            if event.id in seen_opportunities:
                continue
            # Copy a human-readable activity summary, not the business entity itself.
            details = event.details
            text = '\n'.join(str(details[k]) for k in ('title', 'summary', 'notes', 'outcome', 'next_action') if details.get(k))
            db.add(DailyReportEntry(report_id=row.id, section='completed_work', text=text or event.action.replace('opportunity.', '').replace('_', ' '),
                opportunity_id=event.opportunity_id, opportunity_activity_id=event.id))
            added += 1
    return added


def validate_submission(db, row, actor):
    entries = list(db.scalars(select(DailyReportEntry).where(DailyReportEntry.report_id == row.id,
        DailyReportEntry.active.is_(True))))
    filled = {e.section for e in entries if e.text.strip()}
    missing = [s for s in SECTIONS if not getattr(row, s).strip() and s not in filled]
    if missing:
        raise HTTPException(422, 'Complete these sections, or explicitly state that none apply: ' + ', '.join(missing))
    for entry in entries:
        check_link(db, actor, entry)
