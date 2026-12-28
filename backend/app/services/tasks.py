"""Task scope is shared by reads, writes, dashboards, downloads and notifications."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import false, or_, select

from app.core.permissions import effective_permissions
from app.core.security import audit
from app.models import Task, TaskActivity, Organization, Opportunity, User, utcnow
from app.services.notifications import notify

TASK_PERMISSIONS = ['tasks.read', 'tasks.create', 'tasks.assign', 'tasks.update',
                    'tasks.evidence', 'tasks.deadline.approve', 'tasks.all']
BASIC_PERMISSIONS = ['tasks.read', 'tasks.create', 'tasks.update', 'tasks.evidence']


def today():
    return datetime.now(ZoneInfo('Africa/Douala')).date()


def check(user, permission):
    if permission not in effective_permissions(user):
        raise HTTPException(403, 'You do not have permission for this task action')


def link_clause(user):
    permissions = effective_permissions(user)
    organizations = select(Organization.id).where(Organization.is_archived.is_(False))
    if 'organizations.all' not in permissions:
        organizations = organizations.where(Organization.owner_id == user.id)
    org_access = Task.organization_id.in_(organizations) if 'organizations.read' in permissions else false()
    # Existing opportunities are readable with opportunities.read. Preserve that boundary.
    opportunity_access = Task.opportunity_id.in_(select(Opportunity.id)) if 'opportunities.read' in permissions else false()
    return or_(org_access, opportunity_access)


def scope(query, user):
    if not user.is_active or 'tasks.read' not in effective_permissions(user):
        return query.where(false())
    query = query.where(link_clause(user))
    if 'tasks.all' not in effective_permissions(user):
        query = query.where(or_(Task.owner_id == user.id, Task.contributors.any(User.id == user.id)))
    return query


def get_task(db, user, id, lock=False):
    query = scope(select(Task).where(Task.id == id), user)
    if lock:
        query = query.with_for_update(of=Task)
    row = db.scalar(query)
    if not row:
        raise HTTPException(404, 'Task not found')
    return row


def versioned(db, user, id, version, permission):
    check(user, permission)
    row = get_task(db, user, id, True)
    if row.version != version:
        raise HTTPException(409, 'This task changed. Refresh before saving again.')
    if row.status in ('Completed', 'Cancelled'):
        raise HTTPException(409, 'This task is closed; its outcome and history are retained')
    return row


def linked_record(db, user, organization_id=None, opportunity_id=None):
    if bool(organization_id) == bool(opportunity_id):
        raise HTTPException(422, 'Choose exactly one organization or opportunity')
    if organization_id:
        check(user, 'organizations.read')
        from app.api.organizations import get_organization
        return get_organization(db, user, organization_id)
    from app.services.opportunities import get_opportunity
    return get_opportunity(db, user, opportunity_id)


def participants(db, actor, row, owner_id, contributor_ids):
    if owner_id in contributor_ids or len(set(contributor_ids)) != len(contributor_ids):
        raise HTTPException(422, 'Choose distinct contributors; the owner is already accountable')
    ids = {owner_id, *contributor_ids}
    people = list(db.scalars(select(User).where(User.id.in_(ids))))
    if len(people) != len(ids):
        raise HTTPException(422, 'Choose active staff with task and linked-record access')
    for person in people:
        if not person.is_active or 'tasks.read' not in effective_permissions(person):
            raise HTTPException(422, 'Choose active staff with task and linked-record access')
        try:
            linked_record(db, person, row.organization_id, row.opportunity_id)
        except HTTPException:
            raise HTTPException(422, 'Every participant must have access to the linked record') from None
    row.owner_id = owner_id
    row.owner = next(p for p in people if p.id == owner_id)
    row.contributors = [p for p in people if p.id != owner_id]


def record(db, row, actor, action, **details):
    db.add(TaskActivity(task_id=row.id, actor_id=actor.id if actor else None, action=action, details=details))
    audit(db, actor, 'task.' + action, 'task', row.id, **details)


def alert(db, row, kind, management=False, extra=()):
    db.flush()
    ids = {row.owner_id, *(p.id for p in row.contributors), *extra}
    if management:
        # Explicit approval permission, never access.manage or an employee identity.
        for person in db.scalars(select(User).where(User.is_active.is_(True))):
            if 'tasks.deadline.approve' in effective_permissions(person):
                ids.add(person.id)
    for id in ids:
        person = db.get(User, id)
        if person and db.scalar(scope(select(Task.id).where(Task.id == row.id), person)):
            notify(db, id, 'task.' + kind, {
                'assigned': 'Task assignment updated', 'contributor': 'You are a task contributor',
                'blocked': 'Critical task blocker', 'completed': 'Task completed',
                'deadline_requested': 'Deadline approval requested', 'deadline_decided': 'Deadline request decided',
                'due': 'Task due soon', 'overdue': 'Task overdue',
            }.get(kind, 'Task updated'), row.title, path=f'/tasks/{row.id}', permission='tasks.read')


def task_json(row):
    return dict(id=row.id, title=row.title, description=row.description, owner_id=row.owner_id,
        owner=row.owner.full_name, creator_id=row.creator_id,
        contributors=[dict(id=p.id, name=p.full_name) for p in row.contributors],
        organization_id=row.organization_id, opportunity_id=row.opportunity_id,
        priority=row.priority, status=row.status, assigned_at=row.assigned_at,
        original_due_date=row.original_due_date, due_date=row.due_date, completed_at=row.completed_at,
        outcome=row.outcome, reason=row.reason, next_action=row.next_action, progress=row.progress,
        critical_blocker=row.critical_blocker, version=row.version,
        overdue=row.status not in ('Completed', 'Cancelled') and row.due_date < today())


def remind_tasks(db):
    for row in db.scalars(select(Task).where(Task.status.notin_(['Completed', 'Cancelled']),
            Task.due_date <= today() + timedelta(days=3),
            or_(Task.due_notified.is_(False), Task.overdue_notified.is_(False)))
            .with_for_update(skip_locked=True)):
        overdue = row.due_date < today()
        if overdue and not row.overdue_notified:
            alert(db, row, 'overdue')
            row.overdue_notified = True
            row.due_notified = True
        elif not overdue and not row.due_notified:
            alert(db, row, 'due')
            row.due_notified = True
