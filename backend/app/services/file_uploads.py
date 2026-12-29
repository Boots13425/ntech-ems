"""Shared validation for immutable task and daily-report evidence."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile, BadZipFile
from fastapi import HTTPException
from app.services.email_attachments import MAX_FILE, TYPES


async def read_upload(request, name):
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
    return content_type, bytes(data)
