from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import select, func

from app.db.session import SessionLocal
from app.models import Task, TaskActivity, TaskEvidence, User, Role, Permission, Notification, Organization
from app.services.tasks import today, remind_tasks
from conftest import authenticate, create_user, post, csrf


def switch(client, cookies):
    client.cookies.clear()
    client.cookies.update(cookies)


def context(client):
    ceo, *_ = authenticate(client)
    org = post(client, '/organizations', {'name': 'Task customer', 'classifications': ['customer', 'partner', 'prospect']}).json()
    opportunity = post(client, '/opportunities', {'title': 'Delivery opportunity', 'organization_id': org['id'], 'owner_id': ceo}).json()
    return ceo, org, opportunity


def create(client, owner, opportunity=None, **changes):
    body = dict(title='Prepare delivery evidence', description='Confirm the installation with test results', owner_id=owner,
                due_date=str(today() + timedelta(days=2)))
    if opportunity:
        body['opportunity_id'] = opportunity['id']
    body.update(changes)
    response = post(client, '/tasks', body)
    assert response.status_code == 201, response.text
    return response.json()


def progress(client, row, **changes):
    body = dict(version=row['version'], status='In Progress', progress=25, note='Installed test environment', next_action='Run acceptance checks')
    body.update(changes)
    return post(client, f'/tasks/{row["id"]}/progress', body)


def test_creation_validation_scope_search_and_counts(client):
    ceo, org, opportunity = context(client)
    row = create(client, ceo, opportunity)
    assert row['status'] == 'Planned' and row['creator_id'] == ceo and row['assigned_at']
    body = dict(title='Valid title', description='Details', owner_id=ceo, due_date=str(today()))
    for changes in ({}, {'organization_id': org['id'], 'opportunity_id': opportunity['id']},
                    {'opportunity_id': str(uuid4())}, {'opportunity_id': opportunity['id'], 'status': 'Completed'},
                    {'opportunity_id': opportunity['id'], 'title': '  '},
                    {'opportunity_id': opportunity['id'], 'owner_id': None},
                    {'opportunity_id': opportunity['id'], 'contributor_ids': [ceo]}):
        assert post(client, '/tasks', {**body, **changes}).status_code in (404, 422)
    assert client.get('/api/tasks?q=delivery').json()['total'] == 1
    assert client.get('/api/tasks?q=%25').json()['total'] == 0
    assert client.get('/api/tasks?page_size=1').json()['counts']['active'] == 1
    assert client.get('/api/tasks?sort=priority&priority=Normal&status=Planned').json()['total'] == 1
    ceo_cookies = dict(client.cookies)
    client.cookies.clear()
    employee, *_ = authenticate(client, 'employee@example.org', 'Staff')
    assert client.get('/api/tasks').json()['total'] == 0
    assert all(count == 0 for count in client.get('/api/tasks').json()['counts'].values())
    assert client.get(f'/api/tasks/{row["id"]}').status_code == 404
    assert client.get(f'/api/tasks/{row["id"]}/history').status_code == 404
    assert progress(client, row).status_code == 404
    assert client.get('/api/tasks/people', params={'opportunity_id': opportunity['id']}).status_code == 403
    own = create(client, employee, opportunity)
    assert post(client, '/tasks', {**body, 'opportunity_id': opportunity['id']}).status_code == 403
    assert client.get('/api/tasks?view=mine').json()['total'] == 1
    switch(client, ceo_cookies)
    assert client.get('/api/tasks').json()['total'] == 2
    assert own['owner_id'] == employee


def test_all_statuses_reasons_completion_history_and_concurrency(client):
    ceo, _, opportunity = context(client)
    row = create(client, ceo, opportunity, due_date=str(today() - timedelta(days=1)))
    assert row['overdue']
    for status in ['Blocked', 'Cancelled', 'Completed']:
        assert progress(client, row, status=status).status_code == 422
    assert progress(client, row, critical_blocker=True).status_code == 422
    assert progress(client, row, progress=101).status_code == 422
    updated = progress(client, row)
    assert updated.status_code == 200, updated.text
    assert progress(client, row).status_code == 409
    row = updated.json()
    row = progress(client, row, status='Blocked', reason='Awaiting customer access', critical_blocker=True).json()
    assert row['critical_blocker']
    row = progress(client, row, status='Planned', progress=25).json()
    assert not row['critical_blocker']
    row = progress(client, row, status='Completed', outcome='Installation verified by customer').json()
    assert row['completed_at'] and row['outcome'] and row['progress'] == 100 and not row['overdue']
    assert progress(client, row).status_code == 409
    assert client.get('/api/tasks?view=overdue').json()['total'] == 0
    assert client.get('/api/tasks?view=completed').json()['total'] == 1
    history = client.get(f'/api/tasks/{row["id"]}/history?page_size=2').json()
    assert history['total'] == 5 and len(history['items']) == 2
    assert history['items'][0]['details']['outcome'] == 'Installation verified by customer'
    cancelled = create(client, ceo, opportunity, due_date=str(today() - timedelta(days=2)))
    cancelled = progress(client, cancelled, status='Cancelled', reason='Customer withdrew request').json()
    assert not cancelled['overdue'] and cancelled['reason']
    assert client.delete(f'/api/tasks/{row["id"]}', headers=csrf(client)).status_code == 405


def test_contributors_reassignment_and_attachment_access_revocation(client):
    ceo, _, opportunity = context(client)
    manager_cookies = dict(client.cookies)
    client.cookies.clear()
    staff, *_ = authenticate(client, 'owner@example.org', 'Staff')
    owner_cookies = dict(client.cookies)
    client.cookies.clear()
    contributor, *_ = authenticate(client, 'contributor@example.org', 'Staff')
    contributor_cookies = dict(client.cookies)
    switch(client, manager_cookies)
    row = create(client, staff, opportunity, contributor_ids=[contributor])
    switch(client, contributor_cookies)
    assert client.get(f'/api/tasks/{row["id"]}').status_code == 200
    assert progress(client, row).status_code == 200
    upload = client.post(f'/api/tasks/{row["id"]}/evidence?name=results.txt', content=b'Checks passed', headers=csrf(client))
    assert upload.status_code == 201, upload.text
    file_id = upload.json()['id']
    with SessionLocal() as db:
        attachment_id = db.get(TaskEvidence, UUID(file_id)).attachment_id
    assert client.get(f'/api/campaigns/attachments/{attachment_id}').status_code == 404
    assert client.get(f'/api/tasks/{row["id"]}/evidence/{file_id}').content == b'Checks passed'
    switch(client, manager_cookies)
    row = client.get(f'/api/tasks/{row["id"]}').json()
    assert post(client, f'/tasks/{row["id"]}/assignment', dict(version=row['version'], owner_id=ceo, contributor_ids=[], reason='Handover to management')).status_code == 200
    switch(client, contributor_cookies)
    assert client.get(f'/api/tasks/{row["id"]}/evidence/{file_id}').status_code == 404
    assert client.get(f'/api/campaigns/attachments/{attachment_id}').status_code == 404
    assert not any(n['kind'].startswith('task.') for n in client.get('/api/notifications').json()['items'])
    switch(client, owner_cookies)
    assert client.get(f'/api/tasks/{row["id"]}').status_code == 404
    switch(client, manager_cookies)
    history = client.get(f'/api/tasks/{row["id"]}/history').json()
    assert any(e['action'] == 'assignment' and e['details']['previous']['owner_id'] == staff for e in history['items'])
    assert client.get(f'/api/tasks/{row["id"]}/evidence/{file_id}').status_code == 200


def test_linked_organization_access_and_technical_admin_isolation(client):
    ceo, org, _ = context(client)
    staff, _ = create_user('restricted@example.org', 'Staff', ['Business Development'])
    assert post(client, '/tasks', dict(title='Restricted work', description='Private', organization_id=org['id'], owner_id=staff, due_date=str(today()))).status_code == 422
    row = create(client, ceo, organization_id=org['id'])
    ceo_cookies = dict(client.cookies)
    client.cookies.clear()
    manager, *_ = authenticate(client, 'lead@example.org', 'Manager')
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.name == 'Manager'))
        role.permissions = [p for p in role.permissions if p.code != 'organizations.all']
        db.commit()
    assert client.get(f'/api/tasks/{row["id"]}').status_code == 404
    assert client.get('/api/tasks').json()['counts']['active'] == 0
    assert client.get('/api/tasks/links?kind=organization').json() == []
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.name == 'Manager'))
        role.permissions = list(db.scalars(select(Permission).where(Permission.code == 'access.manage')))
        db.commit()
    assert client.get('/api/tasks').status_code == 403
    switch(client, ceo_cookies)
    with SessionLocal() as db:
        db.get(Organization, UUID(org['id'])).is_archived = True
        db.commit()
    assert client.get(f'/api/tasks/{row["id"]}').status_code == 404
    assert client.get('/api/tasks').json()['total'] == 0


def test_deadline_approval_original_date_and_separation_of_duties(client):
    ceo, _, opportunity = context(client)
    row = create(client, ceo, opportunity)
    initial_date = row['due_date']
    body = dict(version=row['version'], requested_due_date=str(today() + timedelta(days=8)), reason='Customer postponed access')
    response = post(client, f'/tasks/{row["id"]}/deadlines', body)
    assert response.status_code == 201, response.text
    request = response.json()
    row = client.get(f'/api/tasks/{row["id"]}').json()
    assert row['due_date'] == initial_date
    assert post(client, f'/tasks/{row["id"]}/deadlines', {**body, 'version': row['version']}).status_code == 409
    decision = dict(version=row['version'], decision='Approved', note='Approved customer schedule')
    path = f'/tasks/{row["id"]}/deadlines/{request["id"]}/decision'
    assert post(client, path, decision).status_code == 403
    client.cookies.clear()
    authenticate(client, 'approver@example.org', 'Manager')
    assert post(client, path, {**decision, 'note': ''}).status_code == 422
    assert post(client, path, decision).status_code == 200
    row = client.get(f'/api/tasks/{row["id"]}').json()
    assert row['original_due_date'] == initial_date and row['due_date'] == body['requested_due_date']
    assert row['deadlines'][0]['approver_id'] and row['deadlines'][0]['decided_at']
    assert post(client, path, {**decision, 'version': row['version']}).status_code == 409
    assert len([a for a in client.get(f'/api/tasks/{row["id"]}/history').json()['items'] if a['action'].startswith('deadline_')]) == 2


def test_evidence_validation_no_parent_bypass_and_terminal_retention(client):
    ceo, _, opportunity = context(client)
    row = create(client, ceo, opportunity)
    path = f'/api/tasks/{row["id"]}/evidence'
    for name, data, status in [('run.exe', b'MZ', 422), ('../file.txt', b'text', 422), ('fake.pdf', b'wrong', 422),
                               ('empty.txt', b'', 422), ('macro.docx', b'not an Office file', 422),
                               ('binary.txt', b'\x00', 422), ('large.txt', b'a' * (5*1024*1024+1), 413)]:
        assert client.post(path, params={'name': name}, content=data, headers=csrf(client)).status_code == status
    response = client.post(path, params={'name': 'report.pdf'}, content=b'%PDF-1.7 evidence', headers=csrf(client))
    assert response.status_code == 201
    file = response.json()
    response = client.get(f'{path}/{file["id"]}')
    assert response.headers['content-disposition'].startswith('attachment;')
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert client.get(f'/api/tasks/{uuid4()}/evidence/{file["id"]}').status_code == 404
    row = client.get(f'/api/tasks/{row["id"]}').json()
    assert progress(client, row, status='Completed', outcome='Evidence delivered').status_code == 200
    assert client.get(f'{path}/{file["id"]}').status_code == 200
    assert client.post(path, params={'name': 'late.txt'}, content=b'late', headers=csrf(client)).status_code == 409


def test_notifications_reminders_and_inactive_access(client):
    ceo, _, opportunity = context(client)
    row = create(client, ceo, opportunity, due_date=str(today()))
    with SessionLocal() as db:
        remind_tasks(db); db.commit()
        remind_tasks(db); db.commit()
        assert db.scalar(select(func.count()).select_from(Notification).where(Notification.kind == 'task.due')) == 1
        task = db.get(Task, UUID(row['id']))
        task.due_date = today() - timedelta(days=1)
        db.commit()
        remind_tasks(db); db.commit()
        remind_tasks(db); db.commit()
        assert db.scalar(select(func.count()).select_from(Notification).where(Notification.kind == 'task.overdue')) == 1
    row = progress(client, row, status='Blocked', reason='Critical dependency failure', critical_blocker=True).json()
    assert any(n['kind'] == 'task.blocked' for n in client.get('/api/notifications').json()['items'])
    row = progress(client, row, status='Blocked', reason='Still blocked', critical_blocker=True).json()
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Notification).where(Notification.kind == 'task.blocked')) == 1
        db.get(User, UUID(ceo)).is_active = False
        db.commit()
    assert client.get(f'/api/tasks/{row["id"]}').status_code == 401
    with SessionLocal() as db:
        assert db.get(Task, UUID(row['id'])) is not None
        assert db.scalar(select(func.count()).select_from(TaskActivity).where(TaskActivity.task_id == UUID(row['id']))) == 3


def test_scoped_lead_management_and_action_permissions(client):
    ceo, _, opportunity = context(client)
    ceo_cookies = dict(client.cookies)
    client.cookies.clear()
    lead, *_ = authenticate(client, 'scoped-lead@example.org', 'Manager')
    lead_cookies = dict(client.cookies)
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.name == 'Manager'))
        role.permissions = [p for p in role.permissions if p.code != 'tasks.all']
        db.commit()
    switch(client, ceo_cookies)
    assigned = create(client, lead, opportunity)
    hidden = create(client, ceo, opportunity)
    switch(client, lead_cookies)
    assert client.get('/api/tasks').json()['total'] == 1
    assert client.get(f'/api/tasks/{hidden["id"]}').status_code == 404
    assert progress(client, assigned).status_code == 200
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.name == 'Manager'))
        role.permissions = [p for p in role.permissions if not p.code.startswith('tasks.') or p.code == 'tasks.read']
        db.commit()
    assigned = client.get(f'/api/tasks/{assigned["id"]}').json()
    assert progress(client, assigned).status_code == 403
    assert client.post(f'/api/tasks/{assigned["id"]}/evidence?name=read-only.txt', content=b'test', headers=csrf(client)).status_code == 403
    assert post(client, f'/tasks/{assigned["id"]}/assignment', dict(version=assigned['version'], owner_id=lead, reason='test')).status_code == 403


def test_deadline_rejection_and_pending_request_cannot_be_silently_discarded(client):
    ceo, _, opportunity = context(client)
    row = create(client, ceo, opportunity)
    response = post(client, f'/tasks/{row["id"]}/deadlines', dict(version=row['version'], requested_due_date=str(today()+timedelta(days=5)), reason='Extra testing'))
    request = response.json()
    assert response.status_code == 201
    row = client.get(f'/api/tasks/{row["id"]}').json()
    assert progress(client, row, status='Completed', outcome='Finished').status_code == 409
    client.cookies.clear()
    authenticate(client, 'reviewer@example.org', 'Manager')
    response = post(client, f'/tasks/{row["id"]}/deadlines/{request["id"]}/decision', dict(version=row['version'], decision='Rejected', note='Original deadline remains achievable'))
    assert response.status_code == 200, response.text
    after = client.get(f'/api/tasks/{row["id"]}').json()
    assert after['due_date'] == row['due_date'] and after['original_due_date'] == row['original_due_date']
    assert after['deadlines'][0]['decision'] == 'Rejected'


def test_additive_migration_preserves_existing_records_and_blocks_lossy_downgrade(client):
    from alembic import command
    from alembic.config import Config
    import pytest
    ceo, org, opportunity = context(client)
    config = Config('alembic.ini')
    # This entire suite is guarded to use the separate _test database by conftest.
    command.downgrade(config, '0011_organization_recipients')
    command.upgrade(config, 'head')
    with SessionLocal() as db:
        assert db.get(Organization, UUID(org['id'])).name == 'Task customer'
        assert db.get(User, UUID(ceo)).is_active
    row = create(client, ceo, opportunity)
    with pytest.raises(RuntimeError, match='Task records exist'):
        command.downgrade(config, '0011_organization_recipients')
    assert client.get(f'/api/tasks/{row["id"]}').status_code == 200
    assert client.get('/api/health').status_code == 200
    command.check(config)


def test_task_coordination_is_explicit_scoped_delegation(client):
    ceo, _, opportunity = context(client)
    ceo_cookies = dict(client.cookies)
    client.cookies.clear()
    lead, *_ = authenticate(client, 'coordinator@example.org', 'Staff', ['Task Coordination'])
    lead_cookies = dict(client.cookies)
    with SessionLocal() as db:
        from app.core.permissions import effective_permissions
        permissions = effective_permissions(db.get(User, UUID(lead)))
        assert 'tasks.assign' in permissions and 'tasks.deadline.approve' in permissions
        assert 'tasks.all' not in permissions and 'access.manage' not in permissions
    switch(client, ceo_cookies)
    hidden = create(client, ceo, opportunity)
    visible = create(client, ceo, opportunity, contributor_ids=[lead])
    switch(client, lead_cookies)
    assert client.get('/api/tasks').json()['total'] == 1
    assert client.get(f'/api/tasks/{hidden["id"]}').status_code == 404
    response = post(client, f'/tasks/{visible["id"]}/assignment', dict(version=visible['version'], owner_id=lead, reason='Coordinator accepts responsibility'))
    assert response.status_code == 200, response.text
    assert response.json()['owner_id'] == lead
