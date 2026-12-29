"""Immutable database-backed files and safe multipart email composition."""
import re
from html import escape
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.models import EmailAttachment, EmailTemplate, EmailCampaign, TaskEvidence, DailyReportDocument

MAX_FILE = 5 * 1024 * 1024
MAX_TOTAL = 10 * 1024 * 1024
TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
         '.gif': 'image/gif', '.webp': 'image/webp', '.pdf': 'application/pdf',
         '.txt': 'text/plain', '.csv': 'text/csv',
         '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
         '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
         '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation'}


def metadata(row, inline=False):
    return dict(id=str(row.id), name=row.name, size=len(row.data), content_type=row.content_type, inline=inline)


def accessible(db, actor, id):
    if db.scalar(select(DailyReportDocument.id).where(DailyReportDocument.attachment_id == id)):
        raise HTTPException(404, 'Attachment not found')
    # Task evidence must only be served through its parent task's access check.
    if db.scalar(select(TaskEvidence.id).where(TaskEvidence.attachment_id == id)):
        raise HTTPException(404, 'Attachment not found')
    row = db.get(EmailAttachment, id)
    if not row:
        raise HTTPException(404, 'Attachment not found')
    if row.creator_id == actor.id:
        return row
    # Campaigns and templates already have shared read access for campaign users.
    needle = [dict(id=str(id))]
    if db.scalar(select(EmailTemplate.id).where(EmailTemplate.attachments.contains(needle)).limit(1)):
        return row
    if db.scalar(select(EmailCampaign.id).where(EmailCampaign.attachments.contains(needle) |
            EmailCampaign.steps.contains([dict(attachments=needle)])).limit(1)):
        return row
    raise HTTPException(404, 'Attachment not found')


def normalize(db, actor, attachments):
    result, total, seen = [], 0, set()
    for item in attachments:
        id = UUID(str(item['id']))
        if id in seen:
            raise HTTPException(422, 'An attachment can only be included once per message')
        seen.add(id)
        row = accessible(db, actor, id)
        if item['inline'] and not row.content_type.startswith('image/'):
            raise HTTPException(422, 'Only images can be displayed inside the email')
        total += len(row.data)
        result.append(metadata(row, item['inline']))
    if total > MAX_TOTAL:
        raise HTTPException(422, 'Attachments must total no more than 10 MB per message')
    return result


def html_body(body):
    # Escape all user text; only HTTP(S) URLs become HTML anchors.
    pieces, start = [], 0
    for match in re.finditer(r'https?://[^\s<>"\x27]+', body):
        pieces.append(escape(body[start:match.start()]))
        url = escape(match.group(), quote=True)
        pieces.append(f'<a href="{url}">{url}</a>')
        start = match.end()
    pieces.append(escape(body[start:]))
    return '<div style="white-space:pre-wrap">' + ''.join(pieces).replace('\n', '<br>') + '</div>'


def compose(message, job, db):
    message.set_content(job.body)
    files = [(item, db.get(EmailAttachment, UUID(item['id']))) for item in (job.attachments or [])]
    if any(row is None for _, row in files):
        raise ValueError('A saved attachment is unavailable')
    html = html_body(job.body)
    for item, row in files:
        if item['inline']:
            html += f'<p><img src="cid:{row.id}@ntech" alt="{escape(row.name, quote=True)}" style="max-width:100%;height:auto"></p>'
    if any(item['inline'] for item, _ in files) or re.search(r'https?://', job.body):
        message.add_alternative(html, subtype='html')
    for item, row in files:
        main, sub = row.content_type.split('/', 1)
        if item['inline']:
            message.get_payload()[1].add_related(row.data, maintype=main, subtype=sub,
                cid=f'<{row.id}@ntech>', filename=row.name, disposition='inline')
        else:
            message.add_attachment(row.data, maintype=main, subtype=sub, filename=row.name)
