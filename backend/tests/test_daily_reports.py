from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError

from app.db.session import SessionLocal, engine
from app.models import (User, Role, Permission, DailyReport, DailyReportEntry, DailyReportHistory,
    DailyReportDocument, Task, TaskActivity, TaskEvidence, EmailAttachment, OpportunityActivity, utcnow)
from app.report_schemas import SECTIONS
from app.services.tasks import today
from conftest import authenticate, post, csrf


def switch(client, cookies):
    client.cookies.clear()
    client.cookies.update(cookies)


def report(client, day=None, populate=False):
    response = post(client, '/daily-reports', dict(working_date=str(day or today()), populate=populate))
    assert response.status_code == 201, response.text
    return response.json()


def fill(client, row, **changes):
    data = {s: 'Nothing to report in this section' for s in SECTIONS}
    data.update(completed_work='Onsite customer visit not otherwise recorded in EMS', results_achieved='Customer confirmed the service requirements')
    data.update(changes)
    response = post(client, f'/daily-reports/{row["id"]}', dict(version=row['version'], **data), method='put')
    assert response.status_code == 200, response.text
    return response.json()


def act(client, row, action, **values):
    return post(client, f'/daily-reports/{row["id"]}/{action}', dict(version=row['version'], **values))


def test_report_identity_validation_ownership_and_ceo_read_only(client):
    employee, *_ = authenticate(client, 'employee@example.org', 'Staff')
    row = report(client)
    cookies = dict(client.cookies)
    assert row['status'] == 'Draft' and row['employee_id'] == employee
    assert row['due_at'] is None and row['late'] is None
    assert post(client, '/daily-reports', dict(working_date=str(today()))).status_code == 409
    assert post(client, '/daily-reports', dict(working_date=str(today()), employee_id=str(uuid4()))).status_code == 422
    assert post(client, '/daily-reports', dict(working_date=str(today()+timedelta(days=1)))).status_code == 422
    assert act(client, row, 'submit').status_code == 422
    assert client.post('/api/daily-reports', json={'working_date': str(today())}).status_code == 403
    client.cookies.clear()
    authenticate(client, 'stranger@example.org', 'Staff')
    assert client.get('/api/daily-reports').json()['total'] == 0
    for suffix in ('', '/history'):
        assert client.get(f'/api/daily-reports/{row["id"]}{suffix}').status_code == 404
    assert act(client, row, 'submit').status_code == 404
    assert client.get('/api/daily-reports/calendar/day', params={'working_date': str(today()), 'employee_id': employee}).status_code == 403
    client.cookies.clear()
    authenticate(client, 'manager@example.org', 'Manager')
    assert client.get(f'/api/daily-reports/{row["id"]}').status_code == 200
    assert act(client, row, 'submit').status_code == 403
    assert post(client, f'/daily-reports/{row["id"]}', dict(version=1, completed_work='overwrite'), method='put').status_code == 403
    client.cookies.clear()
    ceo, *_ = authenticate(client)
    assert client.get('/api/daily-reports').json()['total'] == 1
    # CEO remains read-only even with explicit write grants and an additional Manager role.
    with SessionLocal() as db:
        user = db.get(User, UUID(ceo))
        user.roles.append(db.scalar(select(Role).where(Role.name == 'Manager')))
        db.commit()
    assert post(client, '/daily-reports', {'working_date': str(today())}).status_code == 403
    assert act(client, row, 'populate').status_code == 403
    assert act(client, row, 'review', decision='Accepted').status_code == 403
    assert post(client, '/daily-reports/calendar', dict(effective_from=str(today()), weekdays=[0,1,2,3,4], due_time='18:00', reason='Test')).status_code == 403
    switch(client, cookies)
    assert client.get('/api/daily-reports?date_from=2026-01-02&date_to=2026-01-01').status_code == 422


def test_submission_return_correction_acceptance_and_immutable_snapshots(client):
    authenticate(client, 'worker@example.org', 'Staff')
    row = fill(client, report(client))
    staff_cookies = dict(client.cookies)
    response = act(client, row, 'submit')
    assert response.status_code == 200, response.text
    submitted = response.json()
    first = submitted['first_submitted_at']
    assert first == submitted['last_submitted_at']
    assert act(client, row, 'submit').status_code == 409
    assert post(client, f'/daily-reports/{row["id"]}', dict(version=submitted['version'], results_achieved='Changed'), method='put').status_code == 409
    client.cookies.clear()
    authenticate(client, 'reviewer@example.org', 'Manager')
    reviewer_cookies = dict(client.cookies)
    assert act(client, submitted, 'review', decision='Returned for correction', reason='  ').status_code == 422
    returned = act(client, submitted, 'review', decision='Returned for correction', reason='Explain the customer result').json()
    assert returned['status'] == 'Returned for correction'
    switch(client, staff_cookies)
    assert act(client, returned, 'submit').status_code == 409
    corrected = act(client, returned, 'correct', reason='Adding the agreed outcome').json()
    corrected = fill(client, corrected, results_achieved='Customer signed acceptance notes')
    resubmitted = act(client, corrected, 'submit').json()
    assert resubmitted['first_submitted_at'] == first
    assert resubmitted['last_submitted_at'] > first
    switch(client, reviewer_cookies)
    accepted = act(client, resubmitted, 'review', decision='Accepted', reason='Outcome confirmed').json()
    assert accepted['accepted_at'] and accepted['status'] == 'Accepted'
    assert act(client, resubmitted, 'review', decision='Returned for correction', reason='Stale review').status_code == 409
    switch(client, staff_cookies)
    for action in ('submit', 'populate'):
        assert act(client, accepted, action).status_code == 409
    assert act(client, accepted, 'correct', reason='Change accepted result').status_code == 409
    assert post(client, f'/daily-reports/{row["id"]}', dict(version=accepted['version'], results_achieved='Overwrite'), method='put').status_code == 409
    history = client.get(f'/api/daily-reports/{row["id"]}/history?page_size=50').json()
    assert history['total'] == 8
    submissions = [h for h in history['items'] if h['action'] == 'submitted']
    assert submissions[1]['snapshot']['results_achieved'] == 'Customer confirmed the service requirements'
    assert submissions[0]['snapshot']['results_achieved'] == 'Customer signed acceptance notes'
    assert any(h['action'] == 'returned' and h['reason'] == 'Explain the customer result' for h in history['items'])
    with engine.begin() as connection:
        with pytest.raises(IntegrityError):
            connection.execute(text("UPDATE daily_reports SET results_achieved = 'tampered' WHERE id = :id"), {'id': row['id']})
    with engine.begin() as connection:
        with pytest.raises(IntegrityError):
            connection.execute(text('DELETE FROM daily_report_history WHERE report_id = :id'), {'id': row['id']})


def test_calendar_unknown_weekends_leave_next_day_and_late_submissions(client):
    employee, *_ = authenticate(client, 'calendar-worker@example.org', 'Staff')
    with SessionLocal() as db:
        db.get(User, UUID(employee)).created_at = utcnow() - timedelta(days=60)
        db.commit()
    employee_cookies = dict(client.cookies)
    day = today() - timedelta(days=14)
    unknown = client.get('/api/daily-reports/calendar/day', params={'working_date': str(day)}).json()
    assert unknown['missing'] is None and unknown['due_at'] is None and unknown['obligation_required'] is None
    client.cookies.clear()
    authenticate(client, 'calendar-manager@example.org', 'Manager')
    manager_cookies = dict(client.cookies)
    calendar = dict(effective_from=str(day-timedelta(days=7)), weekdays=[0,1,2,3,4], due_time='18:00', reason='Approved workweek')
    assert post(client, '/daily-reports/calendar', calendar).status_code == 201
    assert post(client, '/daily-reports/calendar', calendar).status_code == 409
    assert post(client, '/daily-reports/calendar', {**calendar, 'weekdays': [7]}).status_code == 422
    monday = day - timedelta(days=day.weekday())
    saturday = monday + timedelta(days=5)
    weekend = client.get('/api/daily-reports/calendar/day', params={'employee_id': employee, 'working_date': str(saturday)}).json()
    assert weekend['missing'] is False and weekend['working'] is False
    leave = dict(employee_id=employee, start_date=str(monday), end_date=str(monday), kind='approved_leave', reason='Approved absence', source_reference='Approval register 42')
    response = post(client, '/daily-reports/calendar/exceptions', leave)
    assert response.status_code == 201
    exception_id = response.json()['id']
    exempt = client.get('/api/daily-reports/calendar/day', params={'employee_id': employee, 'working_date': str(monday)}).json()
    assert exempt['missing'] is False and exempt['reason'] == 'approved_leave'
    assert post(client, '/daily-reports/calendar/exceptions', {**leave, 'source_reference': ''}).status_code == 422
    assert post(client, f'/daily-reports/calendar/exceptions/{exception_id}/revoke', {'reason': 'Leave withdrawn'}).status_code == 200
    working = client.get('/api/daily-reports/calendar/day', params={'employee_id': employee, 'working_date': str(monday)}).json()
    assert working['missing'] is True and working['due_at'].endswith('17:00:00+00:00')
    friday = monday + timedelta(days=4)
    future_monday = monday + timedelta(days=7)
    assert post(client, '/daily-reports/calendar/exceptions', dict(start_date=str(future_monday), end_date=str(future_monday), kind='non_working', reason='Company holiday')).status_code == 201
    next_day = client.get('/api/daily-reports/calendar/day', params={'employee_id': employee, 'working_date': str(friday)}).json()
    assert next_day['next_working_date'] == str(future_monday+timedelta(days=1))
    switch(client, employee_cookies)
    row = fill(client, report(client, monday))
    submitted = act(client, row, 'submit').json()
    assert submitted['late'] is True
    assert datetime.fromisoformat(submitted['first_submitted_at']) > datetime.fromisoformat(submitted['due_at'])
    assert client.get('/api/daily-reports/calendar/day', params={'working_date': str(monday)}).json()['missing'] is False
    assert post(client, '/daily-reports/calendar', calendar).status_code == 403
    switch(client, manager_cookies)
    assert client.get('/api/daily-reports/calendar/exceptions', params={'employee_id': employee}).json()['total'] == 2


def test_manual_activities_and_idempotent_ems_population(client):
    employee, *_ = authenticate(client, 'activity-worker@example.org', 'Staff', ['Business Development'])
    org = post(client, '/organizations', {'name': 'Report client', 'classifications': ['prospect']}).json()
    opportunity = post(client, '/opportunities', {'title': 'Report opportunity', 'organization_id': org['id']}).json()
    task_response = post(client, '/tasks', dict(title='Prepare delivery', description='Check equipment', owner_id=employee, opportunity_id=opportunity['id'], due_date=str(today())))
    task = task_response.json()
    assert task_response.status_code == 201
    assert post(client, f'/tasks/{task["id"]}/progress', dict(version=task['version'], status='Completed', progress=100, outcome='Test results confirmed')).status_code == 200
    row = report(client, populate=True)
    source_ids = [e['task_activity_id'] for e in row['entries'] if e['task_activity_id']]
    assert len(source_ids) == 2 and len(source_ids) == len(set(source_ids))
    assert any('Test results confirmed' in e['text'] for e in row['entries'])
    populated = act(client, row, 'populate').json()
    assert populated['populated_entries'] == 0 and populated['version'] == row['version']
    row = fill(client, row, entries=[dict(section='completed_work', text='Visited supplier offline', organization_id=org['id'])])
    assert any(e['source'] == 'manual' and e['text'] == 'Visited supplier offline' for e in row['entries'])
    auto_id = next(e['id'] for e in row['entries'] if e['source'] == 'ems')
    response = post(client, f'/daily-reports/{row["id"]}', dict(version=row['version'], exclude_entry_ids=[auto_id]), method='put')
    assert response.status_code == 200
    row = response.json()
    assert auto_id not in [e['id'] for e in row['entries']]
    assert act(client, row, 'populate').json()['populated_entries'] == 0
    assert post(client, f'/daily-reports/{row["id"]}', dict(version=row['version'], entries=[dict(section='pending_work', text='Invalid source', task_id=str(uuid4()))]), method='put').status_code == 404
    assert post(client, f'/daily-reports/{row["id"]}', dict(version=row['version'], entries=[dict(section='pending_work', text='Invalid source', project_id=str(uuid4()))]), method='put').status_code == 422
    # Prior manual versions are retained, not deleted, when a replacement is saved.
    changed = post(client, f'/daily-reports/{row["id"]}', dict(version=row['version'], entries=[]), method='put')
    assert changed.status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(DailyReportEntry).where(DailyReportEntry.report_id == UUID(row['id']), DailyReportEntry.active.is_(False))) >= 2


def test_documents_reuse_storage_and_parent_permissions_without_leaking_to_campaigns(client):
    employee, *_ = authenticate(client, 'file-worker@example.org', 'Staff')
    row = report(client)
    base = f'/api/daily-reports/{row["id"]}/documents'
    response = client.post(base, params={'version': row['version'], 'name': 'evidence.txt'}, content=b'Work evidence', headers=csrf(client))
    assert response.status_code == 201, response.text
    document = response.json()
    assert client.get(f'{base}/{document["id"]}').content == b'Work evidence'
    with SessionLocal() as db:
        file_id = db.get(DailyReportDocument, UUID(document['id'])).attachment_id
    assert client.get(f'/api/campaigns/attachments/{file_id}').status_code == 404
    row = client.get(f'/api/daily-reports/{row["id"]}').json()
    assert client.post(base, params={'version': row['version'], 'name': 'invalid.pdf'}, content=b'bad', headers=csrf(client)).status_code == 422
    assert client.post(base, params={'version': row['version'], 'name': 'program.exe'}, content=b'MZ', headers=csrf(client)).status_code == 422
    assert client.post(base, params={'version': row['version'], 'name': '../bad.txt'}, content=b'text', headers=csrf(client)).status_code == 422
    assert client.post(base, params={'version': row['version'], 'name': 'huge.txt'}, content=b'x'*(5*1024*1024+1), headers=csrf(client)).status_code == 413
    cookies = dict(client.cookies)
    client.cookies.clear()
    authenticate(client, 'file-stranger@example.org', 'Staff')
    assert client.get(f'{base}/{document["id"]}').status_code == 404
    assert client.get(f'/api/campaigns/attachments/{file_id}').status_code == 404
    client.cookies.clear()
    authenticate(client)
    assert client.get(f'{base}/{document["id"]}').status_code == 200
    assert client.post(base, params={'version': row['version'], 'name': 'ceo.txt'}, content=b'no', headers=csrf(client)).status_code == 403
    switch(client, cookies)
    row = fill(client, row)
    row = act(client, row, 'submit').json()
    assert client.post(base, params={'version': row['version'], 'name': 'submitted.txt'}, content=b'no', headers=csrf(client)).status_code == 409


def test_linked_task_evidence_and_historical_source_access_revocation(client):
    ceo, *_ = authenticate(client)
    org = post(client, '/organizations', {'name': 'Linked document client', 'classifications': ['customer']}).json()
    opportunity = post(client, '/opportunities', {'title': 'Linked work', 'organization_id': org['id']}).json()
    ceo_cookies = dict(client.cookies)
    client.cookies.clear()
    employee, *_ = authenticate(client, 'linked-worker@example.org', 'Staff')
    task = post(client, '/tasks', dict(title='Linked evidence task', description='Evidence', owner_id=employee, opportunity_id=opportunity['id'], due_date=str(today()))).json()
    evidence = client.post(f'/api/tasks/{task["id"]}/evidence?name=results.txt', content=b'Results', headers=csrf(client)).json()
    row = report(client)
    with SessionLocal() as db:
        files_before = db.scalar(select(func.count()).select_from(EmailAttachment))
    response = act(client, row, 'documents/link', task_evidence_id=evidence['id'])
    assert response.status_code == 201, response.text
    document = response.json()
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(EmailAttachment)) == files_before
    employee_cookies = dict(client.cookies)
    switch(client, ceo_cookies)
    task = client.get(f'/api/tasks/{task["id"]}').json()
    assert post(client, f'/tasks/{task["id"]}/assignment', dict(version=task['version'], owner_id=ceo, reason='Transferred')).status_code == 200
    switch(client, employee_cookies)
    assert client.get(f'/api/daily-reports/{row["id"]}').status_code == 404
    assert client.get(f'/api/daily-reports/{row["id"]}/history').status_code == 404
    assert client.get(f'/api/daily-reports/{row["id"]}/documents/{document["id"]}').status_code == 404
    assert client.get('/api/daily-reports').json()['total'] == 0
    switch(client, ceo_cookies)
    assert client.get(f'/api/daily-reports/{row["id"]}/documents/{document["id"]}').content == b'Results'


def test_manager_cannot_accept_own_report_and_technical_permissions_grant_no_access(client):
    manager, *_ = authenticate(client, 'own-manager@example.org', 'Manager')
    row = fill(client, report(client))
    row = act(client, row, 'submit').json()
    assert act(client, row, 'review', decision='Accepted').status_code == 403
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.name == 'Manager'))
        role.permissions = list(db.scalars(select(Permission).where(Permission.code == 'access.manage')))
        db.commit()
    assert client.get('/api/daily-reports').status_code == 403


def test_database_constraints_and_draft_concurrency(client):
    employee, *_ = authenticate(client, 'constraint-worker@example.org', 'Staff')
    row = report(client)
    updated = fill(client, row)
    assert post(client, f'/daily-reports/{row["id"]}', dict(version=row['version'], completed_work='Stale'), method='put').status_code == 409
    with SessionLocal() as db:
        db.add(DailyReport(employee_id=UUID(employee), working_date=today()))
        with pytest.raises(IntegrityError):
            db.commit()
    submitted = act(client, updated, 'submit').json()
    with SessionLocal() as db:
        db.add(DailyReportEntry(report_id=UUID(row['id']), section='completed_work', text='Late direct write'))
        with pytest.raises(IntegrityError):
            db.commit()
    assert client.delete(f'/api/daily-reports/{row["id"]}', headers=csrf(client)).status_code == 405
    assert client.get(f'/api/daily-reports/{row["id"]}').json()['status'] == submitted['status']


def test_manager_history_and_list_respect_restricted_source_records(client):
    employee, *_ = authenticate(client, 'private-worker@example.org', 'Staff', ['Business Development'])
    org = post(client, '/organizations', {'name': 'Restricted report client', 'classifications': ['prospect']}).json()
    row = fill(client, report(client), entries=[dict(section='completed_work', text='Private client visit', organization_id=org['id'])])
    row = act(client, row, 'submit').json()
    client.cookies.clear()
    authenticate(client, 'restricted-reviewer@example.org', 'Manager')
    assert client.get(f'/api/daily-reports/{row["id"]}').status_code == 200
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.name == 'Manager'))
        role.permissions = [p for p in role.permissions if p.code != 'organizations.all']
        db.commit()
    assert client.get('/api/daily-reports').json()['total'] == 0
    assert client.get(f'/api/daily-reports/{row["id"]}/history').status_code == 404
    assert act(client, row, 'review', decision='Accepted').status_code == 404
    assert client.get('/api/daily-reports/calendar/day', params={'working_date': str(today()), 'employee_id': employee}).json()['missing'] is None


def test_activity_day_uses_cameroon_time_and_never_imports_other_staff_work(client):
    employee, *_ = authenticate(client, 'timezone-worker@example.org', 'Staff', ['Business Development'])
    org = post(client, '/organizations', {'name': 'Timezone client', 'classifications': ['prospect']}).json()
    opportunity = post(client, '/opportunities', {'title': 'Timezone opportunity', 'organization_id': org['id']}).json()
    day = today() - timedelta(days=2)
    from conftest import create_user
    other, _ = create_user('other-author@example.org', 'Staff')
    with SessionLocal() as db:
        for hour, minute, author, title in [(22, 59, employee, 'Before Cameroon day'), (23, 1, employee, 'Within Cameroon day'), (23, 2, other, 'Someone else did this')]:
            at = datetime.combine(day-timedelta(days=1), datetime.min.time(), timezone.utc).replace(hour=hour, minute=minute)
            db.add(OpportunityActivity(opportunity_id=UUID(opportunity['id']), actor_id=UUID(author),
                action='opportunity.log_entry', occurred_at=at, details={'title': title}))
        db.commit()
    row = report(client, day, populate=True)
    assert len(row['entries']) == 1 and row['entries'][0]['text'] == 'Within Cameroon day'


def test_report_migration_preserves_existing_entities_and_refuses_history_loss(client):
    from alembic import command
    from alembic.config import Config
    employee, *_ = authenticate(client, 'migration-worker@example.org', 'Staff', ['Business Development'])
    org = post(client, '/organizations', {'name': 'Migration retained company', 'classifications': ['customer']}).json()
    config = Config('alembic.ini')
    command.downgrade(config, '0012_tasks')
    command.upgrade(config, 'head')
    assert client.get(f'/api/organizations/{org["id"]}').status_code == 200
    row = report(client)
    with pytest.raises(RuntimeError, match='Report or calendar records exist'):
        command.downgrade(config, '0012_tasks')
    assert client.get(f'/api/daily-reports/{row["id"]}').status_code == 200
    command.check(config)
