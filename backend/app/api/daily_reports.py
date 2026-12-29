from datetime import date
from typing import Annotated, Literal
from uuid import UUID
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, or_, select

from app.api.dependencies import DB, require
from app.core.permissions import effective_permissions
from app.core.security import audit
from app.models import (DailyReport, DailyReportEntry, DailyReportDocument, DailyReportHistory,
    ReportCalendar, ReportDayException, TaskEvidence, EmailAttachment, User, utcnow)
from app.report_schemas import (CreateReport, SaveReport, Version, ReviewReport, CorrectReport,
    LinkDocument, CalendarInput, ExceptionInput, RevokeException, SECTIONS)
from app.services import daily_reports as service
from app.services.tasks import get_task, today
from app.services.file_uploads import read_upload

router = APIRouter(prefix='/daily-reports', tags=['Daily activity reports'])
Actor = Annotated[User, Depends(require('daily_reports.read'))]


@router.get('')
def reports(db: DB, actor: Actor, employee_id: UUID | None = None, date_from: date | None = None,
            date_to: date | None = None,
            status: Literal['Draft', 'Submitted', 'Returned for correction', 'Accepted'] | None = None,
            page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    query = service.scope(select(DailyReport), actor)
    if employee_id:
        query = query.where(DailyReport.employee_id == employee_id)
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, 'The end date must be on or after the start date')
    if date_from:
        query = query.where(DailyReport.working_date >= date_from)
    if date_to:
        query = query.where(DailyReport.working_date <= date_to)
    if status:
        query = query.where(DailyReport.status == status)
    return dict(total=db.scalar(select(func.count()).select_from(query.subquery())), page=page, page_size=page_size,
        items=[service.summary(r) for r in db.scalars(query.order_by(DailyReport.working_date.desc(), DailyReport.id)
            .offset((page-1)*page_size).limit(page_size))])


@router.get('/calendar')
def calendars(db: DB, actor: Actor, page: int = Query(1, ge=1)):
    rows = db.scalars(select(ReportCalendar).order_by(ReportCalendar.effective_from.desc()).offset((page-1)*50).limit(50))
    return dict(timezone='Africa/Douala', items=[dict(id=r.id, effective_from=r.effective_from,
        weekdays=r.weekdays, due_time=r.due_time, reason=r.reason, recorded_at=r.created_at) for r in rows],
        total=db.scalar(select(func.count()).select_from(ReportCalendar)), page=page)


@router.post('/calendar', status_code=201)
def add_calendar(data: CalendarInput, db: DB, actor: Actor):
    service.check_write(actor, 'daily_reports.calendar')
    row = ReportCalendar(**data.model_dump(), actor_id=actor.id)
    db.add(row)
    db.flush()
    audit(db, actor, 'daily_report.calendar_recorded', 'report_calendar', row.id, **data.model_dump(mode='json'))
    db.commit()
    return dict(id=row.id, effective_from=row.effective_from)


def calendar_employee(db, actor, employee_id):
    if employee_id and employee_id != actor.id and 'daily_reports.all' not in effective_permissions(actor):
        raise HTTPException(403, 'You may only read your own reporting calendar')
    employee = db.get(User, employee_id or actor.id)
    if not employee:
        raise HTTPException(404, 'Employee not found')
    return employee


@router.get('/calendar/day')
def calendar_day(working_date: date, db: DB, actor: Actor, employee_id: UUID | None = None):
    employee = calendar_employee(db, actor, employee_id)
    context = service.calendar_context(db, employee, working_date)
    report = db.scalar(select(DailyReport).where(DailyReport.employee_id == employee.id, DailyReport.working_date == working_date))
    if report and not db.scalar(service.scope(select(DailyReport.id).where(DailyReport.id == report.id), actor)):
        return {**context, 'report_id': None, 'missing': None, 'report_access_restricted': True}
    missing = None if context['obligation_required'] is None else bool(context['obligation_required'] and
        context['due_at'] and utcnow() > context['due_at'] and not (report and report.first_submitted_at))
    return {**context, 'report_id': report.id if report else None, 'missing': missing}


@router.get('/calendar/exceptions')
def exceptions(db: DB, actor: Actor, employee_id: UUID | None = None, page: int = Query(1, ge=1)):
    employee = calendar_employee(db, actor, employee_id)
    query = select(ReportDayException).where(or_(ReportDayException.employee_id.is_(None), ReportDayException.employee_id == employee.id))
    return dict(items=[dict(id=r.id, employee_id=r.employee_id, start_date=r.start_date, end_date=r.end_date,
        kind=r.kind, reason=r.reason, source_reference=r.source_reference, recorded_by_id=r.recorded_by_id,
        created_at=r.created_at, revoked_at=r.revoked_at, revocation_reason=r.revocation_reason)
        for r in db.scalars(query.order_by(ReportDayException.start_date.desc(), ReportDayException.id).offset((page-1)*50).limit(50))],
        total=db.scalar(select(func.count()).select_from(query.subquery())), page=page)


@router.post('/calendar/exceptions', status_code=201)
def add_exception(data: ExceptionInput, db: DB, actor: Actor):
    service.check_write(actor, 'daily_reports.calendar')
    if data.employee_id and not db.get(User, data.employee_id):
        raise HTTPException(422, 'Choose an existing employee')
    row = ReportDayException(**data.model_dump(), recorded_by_id=actor.id)
    db.add(row)
    db.flush()
    audit(db, actor, 'daily_report.calendar_exception_recorded', 'report_day_exception', row.id)
    db.commit()
    return dict(id=row.id)


@router.post('/calendar/exceptions/{id}/revoke')
def revoke_exception(id: UUID, data: RevokeException, db: DB, actor: Actor):
    service.check_write(actor, 'daily_reports.calendar')
    row = db.scalar(select(ReportDayException).where(ReportDayException.id == id).with_for_update())
    if not row:
        raise HTTPException(404, 'Calendar exception not found')
    if row.revoked_at:
        raise HTTPException(409, 'This exception has already been revoked')
    row.revoked_at, row.revoked_by_id, row.revocation_reason = utcnow(), actor.id, data.reason
    audit(db, actor, 'daily_report.calendar_exception_revoked', 'report_day_exception', row.id, reason=data.reason)
    db.commit()
    return dict(id=row.id, revoked_at=row.revoked_at)


@router.post('', status_code=201)
def create(data: CreateReport, db: DB, actor: Actor):
    service.check_write(actor)
    if data.working_date > today():
        raise HTTPException(422, 'A daily report cannot be created for a future date')
    if db.scalar(select(DailyReport.id).where(DailyReport.employee_id == actor.id, DailyReport.working_date == data.working_date)):
        raise HTTPException(409, 'You already have a report for this date')
    row = DailyReport(employee_id=actor.id, employee=actor, working_date=data.working_date)
    db.add(row)
    db.flush()
    service.stamp_context(db, row)
    populated = service.populate(db, row, actor) if data.populate else 0
    service.record(db, row, actor, 'created')
    db.commit()
    return {**service.snapshot(db, row), 'populated_entries': populated}


@router.get('/{id}')
def detail(id: UUID, db: DB, actor: Actor):
    return service.snapshot(db, service.get_report(db, actor, id))


@router.put('/{id}')
def save(id: UUID, data: SaveReport, db: DB, actor: Actor):
    row = service.edit_report(db, actor, id, data.version)
    for section in SECTIONS:
        if section in data.model_fields_set:
            setattr(row, section, getattr(data, section))
    if data.entries is not None:
        for entry in data.entries:
            service.check_link(db, actor, entry)
        for previous in db.scalars(select(DailyReportEntry).where(DailyReportEntry.report_id == id,
                DailyReportEntry.active.is_(True), DailyReportEntry.task_activity_id.is_(None), DailyReportEntry.opportunity_activity_id.is_(None))):
            previous.active = False
        for entry in data.entries:
            db.add(DailyReportEntry(report_id=id, **entry.model_dump()))
    for entry_id in set(data.exclude_entry_ids):
        entry = db.get(DailyReportEntry, entry_id)
        if not entry or entry.report_id != id:
            raise HTTPException(422, 'Choose an entry belonging to this report')
        entry.active = False
    row.version += 1
    service.record(db, row, actor, 'draft_saved')
    db.commit()
    return service.snapshot(db, row)


@router.post('/{id}/populate')
def populate(id: UUID, data: Version, db: DB, actor: Actor):
    row = service.edit_report(db, actor, id, data.version)
    added = service.populate(db, row, actor)
    if added:
        row.version += 1
        service.record(db, row, actor, 'activities_populated')
    db.commit()
    return {**service.snapshot(db, row), 'populated_entries': added}


@router.post('/{id}/submit')
def submit(id: UUID, data: Version, db: DB, actor: Actor):
    row = service.edit_report(db, actor, id, data.version)
    service.validate_submission(db, row, actor)
    service.stamp_context(db, row)
    now = utcnow()
    row.first_submitted_at = row.first_submitted_at or now
    row.last_submitted_at = now
    row.status, row.version = 'Submitted', row.version + 1
    service.record(db, row, actor, 'submitted')
    db.commit()
    return service.snapshot(db, row)


@router.post('/{id}/review')
def review(id: UUID, data: ReviewReport, db: DB, actor: Actor):
    service.check_write(actor, 'daily_reports.review')
    row = service.get_report(db, actor, id, True)
    if row.employee_id == actor.id:
        raise HTTPException(403, 'You cannot review your own report')
    if row.version != data.version or row.status != 'Submitted':
        raise HTTPException(409, 'Only the current submitted report can be reviewed')
    row.status, row.version = data.decision, row.version + 1
    if row.status == 'Accepted':
        row.accepted_at = utcnow()
    service.record(db, row, actor, 'accepted' if row.status == 'Accepted' else 'returned', data.reason)
    db.commit()
    return service.snapshot(db, row)


@router.post('/{id}/correct')
def correct(id: UUID, data: CorrectReport, db: DB, actor: Actor):
    row = service.edit_report(db, actor, id, data.version, ('Returned for correction',))
    row.status, row.version = 'Draft', row.version + 1
    service.record(db, row, actor, 'correction_started', data.reason)
    db.commit()
    return service.snapshot(db, row)


@router.get('/{id}/history')
def history(id: UUID, db: DB, actor: Actor, page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=50)):
    service.get_report(db, actor, id)
    query = select(DailyReportHistory).where(DailyReportHistory.report_id == id)
    return dict(total=db.scalar(select(func.count()).select_from(query.subquery())), page=page, page_size=page_size,
        items=[dict(id=r.id, at=r.created_at, actor_id=r.actor_id, actor=r.actor.full_name, action=r.action,
            reason=r.reason, version=r.report_version, snapshot=r.snapshot) for r in db.scalars(
                query.order_by(DailyReportHistory.report_version.desc()).offset((page-1)*page_size).limit(page_size))])


def document_quota(db, report_id, size):
    total, count = db.execute(select(func.coalesce(func.sum(DailyReportDocument.size_bytes), 0), func.count())
        .where(DailyReportDocument.report_id == report_id)).one()
    if total + size > 50 * 1024 * 1024 or count >= 100:
        raise HTTPException(413, 'A report can contain up to 100 documents and 50 MB of evidence')


@router.post('/{id}/documents', status_code=201)
async def upload_document(id: UUID, request: Request, db: DB, actor: Actor,
                          version: int = Query(ge=1), name: str = Query(min_length=1, max_length=180)):
    row = service.edit_report(db, actor, id, version)
    content_type, content = await read_upload(request, name)
    document_quota(db, id, len(content))
    file = EmailAttachment(name=name, content_type=content_type, data=content, creator_id=actor.id)
    db.add(file)
    db.flush()
    document = DailyReportDocument(report_id=id, attachment_id=file.id, size_bytes=len(content), added_by_id=actor.id)
    db.add(document)
    row.version += 1
    service.record(db, row, actor, 'document_uploaded')
    db.commit()
    return service.document_json(document)


@router.post('/{id}/documents/link', status_code=201)
def link_document(id: UUID, data: LinkDocument, db: DB, actor: Actor):
    row = service.edit_report(db, actor, id, data.version)
    evidence = db.get(TaskEvidence, data.task_evidence_id)
    if not evidence:
        raise HTTPException(404, 'Task evidence not found')
    get_task(db, actor, evidence.task_id)
    document_quota(db, id, evidence.size_bytes)
    document = DailyReportDocument(report_id=id, attachment_id=evidence.attachment_id,
        task_evidence_id=evidence.id, size_bytes=evidence.size_bytes, added_by_id=actor.id)
    db.add(document)
    row.version += 1
    service.record(db, row, actor, 'document_linked')
    db.commit()
    return service.document_json(document)


@router.get('/{id}/documents/{document_id}')
def download_document(id: UUID, document_id: UUID, db: DB, actor: Actor):
    service.get_report(db, actor, id)
    document = db.scalar(select(DailyReportDocument).where(DailyReportDocument.id == document_id, DailyReportDocument.report_id == id))
    if not document:
        raise HTTPException(404, 'Report document not found')
    # Linked task evidence retains its original restrictions, even after report acceptance.
    if document.task_evidence_id:
        get_task(db, actor, db.get(TaskEvidence, document.task_evidence_id).task_id)
    audit(db, actor, 'daily_report.document_downloaded', 'daily_report', id, document_id=str(document.id))
    db.commit()
    return Response(document.attachment.data, media_type=document.attachment.content_type,
        headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(document.attachment.name)}",
                 'Content-Security-Policy': "default-src 'none'; sandbox"})
