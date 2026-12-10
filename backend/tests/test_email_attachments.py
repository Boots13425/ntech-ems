from email.message import EmailMessage
from uuid import UUID

from sqlalchemy import select
from conftest import post, csrf, authenticate
from test_campaigns import setup, launch, work, due_and_healthy, act
from app.db.session import SessionLocal
from app.models import OutboundEmail
from app.services.email_attachments import compose, html_body


def upload(client, name='brochure.pdf', data=b'%PDF-1.7 sample'):
    return client.post('/api/campaigns/attachments', params={'name': name}, content=data,
        headers={**csrf(client), 'Content-Type': 'application/octet-stream'})


def test_files_inline_links_and_followup_snapshots(client):
    c, payload, *_ = setup(client)
    pdf = upload(client).json()
    image = upload(client, 'photo.png', b'\x89PNG\r\n\x1a\nimage').json()
    image['inline'] = True
    payload.update(version=c['version'], attachments=[pdf, image], body='Hello <script>bad</script> https://example.org/?a=1&b=2')
    payload['steps'][0]['attachments'] = [pdf]
    c = post(client, f"/campaigns/{c['id']}", payload, method='put').json()
    launch(client, c)
    with SessionLocal() as db:
        job = db.scalar(select(OutboundEmail))
        message = EmailMessage()
        compose(message, job, db)
        assert message.get_body(preferencelist=('plain',)).get_content().startswith('Hello <script>')
        html = message.get_body(preferencelist=('html',)).get_content()
        assert '&lt;script&gt;' in html and '<script>' not in html
        assert 'href="https://example.org/?a=1&amp;b=2"' in html
        assert f"cid:{image['id']}@ntech" in html
        parts = list(message.walk())
        assert any(p.get_content_disposition() == 'inline' and p.get_payload(decode=True).startswith(b'\x89PNG') for p in parts)
        assert any(p.get_filename() == 'brochure.pdf' and p.get_payload(decode=True) == b'%PDF-1.7 sample' for p in parts)
    work()
    with SessionLocal() as db:
        followup = db.scalar(select(OutboundEmail).where(OutboundEmail.step == 1))
        assert followup.attachments == [pdf]
    due_and_healthy()
    assert work().call_count == 1
    assert client.get(f"/api/campaigns/attachments/{pdf['id']}").content == b'%PDF-1.7 sample'


def test_attachment_permissions_validation_and_approval(client):
    c, payload, *_ = setup(client)
    private = upload(client).json()
    assert upload(client, '../bad.pdf').status_code == 422
    assert upload(client, 'bad.html').status_code == 422
    assert upload(client, 'fake.png', b'not an image').status_code == 422
    assert upload(client, data=b'').status_code == 422
    assert upload(client, data=b'x' * (5 * 1024 * 1024 + 1)).status_code == 413
    payload.update(version=c['version'], attachments=[{**private, 'inline': True}])
    assert post(client, f"/campaigns/{c['id']}", payload, method='put').status_code == 422
    payload['attachments'] = [private, private]
    assert post(client, f"/campaigns/{c['id']}", payload, method='put').status_code == 422
    act(client, c, 'submit'); act(client, c, 'approve')
    payload['attachments'] = [private]
    changed = post(client, f"/campaigns/{c['id']}", payload, method='put').json()
    assert changed['status'] == 'draft' and changed['approved_version'] is None
    unpublished = upload(client, 'private.txt', b'private').json()
    post(client, '/auth/logout')
    authenticate(client, email='other@example.org', role='Staff', responsibilities=['Sales and Outreach'])
    assert client.get(f"/api/campaigns/attachments/{unpublished['id']}").status_code == 404
    assert client.get(f"/api/campaigns/attachments/{private['id']}").status_code == 200
    template = dict(name='copy', category='test', subject='subject', body='body', attachments=[unpublished])
    assert post(client, '/campaigns/templates', template).status_code == 404
    template['attachments'] = [private]
    saved = post(client, '/campaigns/templates', template)
    assert saved.status_code == 201
    assert saved.json()['attachments'] == [private]
    payload.update(version=changed['version'])
    assert post(client, f"/campaigns/{c['id']}", payload, method='put').status_code == 403
    post(client, '/auth/logout')
    assert client.get(f"/api/campaigns/attachments/{private['id']}").status_code == 401


def test_safe_html():
    rendered = html_body('<img onerror="bad"> https://example.org/ javascript:alert(1)')
    assert '<img' not in rendered
    assert 'href="javascript:' not in rendered
