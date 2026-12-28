from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID
from pathlib import Path
from urllib.parse import quote
from io import BytesIO
from zipfile import ZipFile, BadZipFile

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import case, func, or_, select

from app.api.dependencies import DB, require
from app.models import Task, TaskActivity, TaskDeadline, TaskEvidence, EmailAttachment, User, Organization, Opportunity, utcnow
from app.task_schemas import CreateTask, Progress, Assignment, DeadlineRequest, DeadlineDecision, Status, Priority
from app.services import tasks as service
from app.services.email_attachments import MAX_FILE, TYPES

router = APIRouter(prefix='/tasks', tags=['Tasks'])
Actor = Annotated[User, Depends(require('tasks.read'))]


@router.get('')
def list_tasks(db: DB, actor: Actor, q: str = Query('', max_length=180), status: Status | None = None,
               priority: Priority | None = None, view: Literal['all', 'mine', 'overdue', 'today', 'upcoming', 'blocked', 'completed', 'active'] = 'all',
               sort: Literal['due', 'recent', 'priority'] = 'due', page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
               organization_id: UUID | None = None, opportunity_id: UUID | None = None):
    base = service.scope(select(Task), actor)
    active = Task.status.notin_(['Completed', 'Cancelled'])
    filters = dict(active=active, mine=or_(Task.owner_id == actor.id, Task.contributors.any(User.id == actor.id)),
        overdue=active & (Task.due_date < service.today()), today=active & (Task.due_date == service.today()),
        upcoming=active & Task.due_date.between(service.today(), service.today() + timedelta(days=7)),
        blocked=Task.status == 'Blocked', completed=Task.status == 'Completed')
    counts = dict(db.execute(service.scope(select(*[
        func.count(Task.id).filter(clause).label(key) for key, clause in filters.items()
    ]), actor)).mappings().one())
    query = base
    if view != 'all':
        query = query.where(filters[view])
    if status:
        query = query.where(Task.status == status)
    if priority:
        query = query.where(Task.priority == priority)
    if organization_id:
        query = query.where(Task.organization_id == organization_id)
    if opportunity_id:
        query = query.where(Task.opportunity_id == opportunity_id)
    for word in q.split():
        query = query.where(or_(Task.title.icontains(word, autoescape=True), Task.description.icontains(word, autoescape=True)))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = {'due': Task.due_date, 'recent': Task.created_at.desc(),
        'priority': case((Task.priority == 'Critical', 0), (Task.priority == 'High', 1), (Task.priority == 'Normal', 2), else_=3)}[sort]
    rows = db.scalars(query.order_by(order, Task.id).offset((page-1)*page_size).limit(page_size))
    return dict(items=[service.task_json(t) for t in rows], total=total, counts=counts, page=page, page_size=page_size)


@router.get('/links')
def links(db: DB, actor: Actor, kind: Literal['organization', 'opportunity'], q: str = Query('', max_length=180),
          id: UUID | None = None, page: int = Query(1, ge=1)):
    from app.api.organizations import scoped
    if kind == 'organization':
        service.check(actor, 'organizations.read')
        query = scoped(select(Organization), actor)
        model, label = Organization, Organization.name
    else:
        service.check(actor, 'opportunities.read')
        query, model, label = select(Opportunity), Opportunity, Opportunity.title
    if id:
        query = query.where(model.id == id)
    for word in q.split():
        query = query.where(label.icontains(word, autoescape=True))
    rows = db.scalars(query.order_by(label, model.id).offset((page-1)*20).limit(20))
    return [dict(id=r.id, name=r.name if kind == 'organization' else r.title) for r in rows]


@router.get('/people')
def people(db: DB, actor: Actor, organization_id: UUID | None = None, opportunity_id: UUID | None = None):
    service.check(actor, 'tasks.assign')
    service.linked_record(db, actor, organization_id, opportunity_id)
    from app.core.permissions import effective_permissions
    result = []
    for person in db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)):
        if 'tasks.read' not in effective_permissions(person):
            continue
        try:
            service.linked_record(db, person, organization_id, opportunity_id)
        except HTTPException:
            continue
        result.append(dict(id=person.id, name=person.full_name))
    return result


@router.post('', status_code=201)
def create(data: CreateTask, db: DB, actor: Actor):
    service.check(actor, 'tasks.create')
    service.linked_record(db, actor, data.organization_id, data.opportunity_id)
    if data.owner_id != actor.id or data.contributor_ids:
        service.check(actor, 'tasks.assign')
    from app.core.permissions import effective_permissions
    if 'tasks.all' not in effective_permissions(actor) and actor.id not in {data.owner_id, *data.contributor_ids}:
        raise HTTPException(403, 'You must remain a participant when assigning within your task scope')
    row = Task(**data.model_dump(exclude={'contributor_ids'}), creator_id=actor.id, original_due_date=data.due_date)
    service.participants(db, actor, row, data.owner_id, data.contributor_ids)
    db.add(row)
    db.flush()
    service.record(db, row, actor, 'created', title=row.title, owner_id=str(row.owner_id),
        owner_name=row.owner.full_name, contributor_names=[p.full_name for p in row.contributors],
        contributors=[str(p.id) for p in row.contributors], due_date=str(row.due_date), status='Planned')
    service.alert(db, row, 'assigned')
    db.commit()
    return service.task_json(row)


@router.get('/{id}')
def detail(id: UUID, db: DB, actor: Actor):
    row = service.get_task(db, actor, id)
    linked = service.linked_record(db, actor, row.organization_id, row.opportunity_id)
    return {**service.task_json(row), 'linked_name': linked.name if row.organization_id else linked.title,
        'deadlines': [deadline_json(d) for d in db.scalars(select(TaskDeadline).where(TaskDeadline.task_id == id).order_by(TaskDeadline.created_at.desc()))],
        'evidence': [evidence_json(e) for e in db.scalars(select(TaskEvidence).where(TaskEvidence.task_id == id).order_by(TaskEvidence.created_at))]}


@router.get('/{id}/history')
def history(id: UUID, db: DB, actor: Actor, page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100)):
    service.get_task(db, actor, id)
    query = select(TaskActivity).where(TaskActivity.task_id == id)
    return dict(total=db.scalar(select(func.count()).select_from(query.subquery())),
        items=[dict(id=a.id, action=a.action, at=a.created_at, actor=a.actor.full_name if a.actor else 'System', details=a.details)
            for a in db.scalars(query.order_by(TaskActivity.created_at.desc(), TaskActivity.id.desc()).offset((page-1)*page_size).limit(page_size))])


@router.post('/{id}/progress')
def progress(id: UUID, data: Progress, db: DB, actor: Actor):
    row = service.versioned(db, actor, id, data.version, 'tasks.update')
    previous = row.status
    was_critical = row.critical_blocker
    if data.status in ('Completed', 'Cancelled') and db.scalar(select(TaskDeadline.id).where(
            TaskDeadline.task_id == id, TaskDeadline.decision == 'Pending')):
        raise HTTPException(409, 'Resolve the pending deadline request before closing this task')
    row.status, row.progress = data.status, data.progress
    row.next_action, row.reason = data.next_action, data.reason
    row.critical_blocker = data.critical_blocker
    if data.status == 'Completed':
        row.completed_at, row.outcome, row.progress = utcnow(), data.outcome, 100
    row.version += 1
    service.record(db, row, actor, 'progress', previous_status=previous,
        **{**data.model_dump(exclude={'version'}), 'progress': row.progress})
    if row.critical_blocker and not was_critical:
        service.alert(db, row, 'blocked', management=True)
    if row.status == 'Completed':
        service.alert(db, row, 'completed', extra=[row.creator_id])
    db.commit()
    return service.task_json(row)


@router.post('/{id}/assignment')
def assign(id: UUID, data: Assignment, db: DB, actor: Actor):
    row = service.versioned(db, actor, id, data.version, 'tasks.assign')
    old = dict(owner_id=str(row.owner_id), contributors=[str(p.id) for p in row.contributors])
    old_owner = row.owner.full_name
    service.participants(db, actor, row, data.owner_id, data.contributor_ids)
    row.assigned_at, row.version = utcnow(), row.version + 1
    service.record(db, row, actor, 'assignment', previous=old, owner_id=str(row.owner_id),
        previous_owner=old_owner, owner_name=row.owner.full_name,
        contributor_names=[p.full_name for p in row.contributors],
        contributors=[str(p.id) for p in row.contributors], reason=data.reason)
    service.alert(db, row, 'assigned')
    db.commit()
    db.refresh(row)
    return service.task_json(row)


def deadline_json(row):
    return {name: getattr(row, name) for name in ['id', 'original_due_date', 'previous_due_date', 'requested_due_date',
        'effective_due_date', 'reason', 'requester_id', 'approver_id', 'created_at', 'decided_at', 'decision', 'decision_note']}


@router.post('/{id}/deadlines', status_code=201)
def request_deadline(id: UUID, data: DeadlineRequest, db: DB, actor: Actor):
    row = service.versioned(db, actor, id, data.version, 'tasks.update')
    if data.requested_due_date == row.due_date:
        raise HTTPException(422, 'Choose a different deadline')
    if db.scalar(select(TaskDeadline.id).where(TaskDeadline.task_id == id, TaskDeadline.decision == 'Pending')):
        raise HTTPException(409, 'A deadline request is already awaiting review')
    request = TaskDeadline(task_id=id, original_due_date=row.original_due_date, previous_due_date=row.due_date,
        requested_due_date=data.requested_due_date, reason=data.reason, requester_id=actor.id)
    db.add(request)
    row.version += 1
    db.flush()
    service.record(db, row, actor, 'deadline_requested', request_id=str(request.id),
        previous_due_date=str(row.due_date), requested_due_date=str(data.requested_due_date), reason=data.reason)
    service.alert(db, row, 'deadline_requested', management=True)
    db.commit()
    return deadline_json(request)


@router.post('/{id}/deadlines/{request_id}/decision')
def decide_deadline(id: UUID, request_id: UUID, data: DeadlineDecision, db: DB, actor: Actor):
    row = service.versioned(db, actor, id, data.version, 'tasks.deadline.approve')
    request = db.scalar(select(TaskDeadline).where(TaskDeadline.id == request_id, TaskDeadline.task_id == id).with_for_update())
    if not request:
        raise HTTPException(404, 'Deadline request not found')
    if request.requester_id == actor.id:
        raise HTTPException(403, 'A different authorised person must review your deadline request')
    if request.decision != 'Pending' or request.previous_due_date != row.due_date:
        raise HTTPException(409, 'This request has already been decided or its deadline has changed')
    request.decision, request.decision_note = data.decision, data.note
    request.approver_id, request.decided_at = actor.id, utcnow()
    if data.decision == 'Approved':
        row.due_date = request.requested_due_date
        row.due_notified = row.overdue_notified = False
        request.effective_due_date = row.due_date
    row.version += 1
    service.record(db, row, actor, 'deadline_decided', request_id=str(request.id), decision=data.decision,
        previous_due_date=str(request.previous_due_date), effective_due_date=str(row.due_date), note=data.note)
    service.alert(db, row, 'deadline_decided', extra=[request.requester_id])
    db.commit()
    return deadline_json(request)


def evidence_json(e):
    return dict(id=e.id, name=e.attachment.name, size=e.size_bytes, content_type=e.attachment.content_type,
        uploader_id=e.attachment.creator_id, created_at=e.created_at)


@router.post('/{id}/evidence', status_code=201)
async def upload(id: UUID, request: Request, db: DB, actor: Actor, name: str = Query(min_length=1, max_length=180)):
    service.check(actor, 'tasks.evidence')
    row = service.get_task(db, actor, id, True)
    if row.status in ('Completed', 'Cancelled'):
        raise HTTPException(409, 'Upload evidence before closing the task')
    if any(ord(c) < 32 for c in name) or '/' in name or '\\' in name:
        raise HTTPException(422, 'Use a filename without paths or control characters')
    extension = Path(name).suffix.lower()
    content_type = TYPES.get(extension)
    if not content_type:
        raise HTTPException(422, 'Choose PDF, Office, text, CSV or a supported image')
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_FILE:
            raise HTTPException(413, 'Each file must be no larger than 5 MB')
        data.extend(chunk)
    if not data:
        raise HTTPException(422, 'Empty files cannot be attached')
    signatures = {'.pdf': data.startswith(b'%PDF-'), '.png': data.startswith(b'\x89PNG\r\n\x1a\n'),
        '.jpg': data.startswith(b'\xff\xd8\xff'), '.jpeg': data.startswith(b'\xff\xd8\xff'),
        '.gif': data[:6] in (b'GIF87a', b'GIF89a'), '.webp': data[:4] == b'RIFF' and data[8:12] == b'WEBP'}
    if extension in signatures and not signatures[extension]:
        raise HTTPException(422, 'File contents do not match the selected format')
    if extension in ('.txt', '.csv'):
        try:
            data.decode('utf-8')
        except UnicodeDecodeError:
            raise HTTPException(422, 'Text and CSV files must use UTF-8') from None
        if b'\x00' in data:
            raise HTTPException(422, 'Binary files cannot be uploaded as text')
    if extension in ('.docx', '.xlsx', '.pptx'):
        try:
            with ZipFile(BytesIO(data)) as archive:
                names = archive.namelist()
                prefix = {'.docx': 'word/', '.xlsx': 'xl/', '.pptx': 'ppt/'}[extension]
                if '[Content_Types].xml' not in names or not any(n.startswith(prefix) for n in names) or any('vbaproject' in n.lower() for n in names):
                    raise ValueError()
        except (BadZipFile, ValueError):
            raise HTTPException(422, 'Choose a valid Office file without macros') from None
    size = db.scalar(select(func.coalesce(func.sum(TaskEvidence.size_bytes), 0)).where(TaskEvidence.task_id == id))
    if size + len(data) > 50 * 1024 * 1024:
        raise HTTPException(413, 'Task evidence is limited to 50 MB in total')
    file = EmailAttachment(name=name, content_type=content_type, data=bytes(data), creator_id=actor.id)
    db.add(file)
    db.flush()
    evidence = TaskEvidence(task_id=id, attachment_id=file.id, size_bytes=len(data))
    db.add(evidence)
    db.flush()
    row.version += 1
    service.record(db, row, actor, 'evidence_uploaded', evidence_id=str(evidence.id), name=name, size=len(data))
    db.commit()
    return evidence_json(evidence)


@router.get('/{id}/evidence/{evidence_id}')
def download(id: UUID, evidence_id: UUID, db: DB, actor: Actor):
    row = service.get_task(db, actor, id)
    evidence = db.scalar(select(TaskEvidence).where(TaskEvidence.task_id == id, TaskEvidence.id == evidence_id))
    if not evidence:
        raise HTTPException(404, 'Evidence not found')
    from app.core.security import audit
    audit(db, actor, 'task.evidence_downloaded', 'task', row.id, evidence_id=str(evidence.id))
    db.commit()
    return Response(evidence.attachment.data, media_type=evidence.attachment.content_type,
        headers={'Content-Disposition': f"attachment; filename*=UTF-8''{quote(evidence.attachment.name)}",
            'Content-Security-Policy': "default-src 'none'; sandbox"})
