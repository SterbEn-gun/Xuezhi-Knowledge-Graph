"""Local-only synchronous ingestion. No background jobs, OCR or vector index."""
import hashlib
import logging
import re
from io import BytesIO
from pathlib import Path
from threading import Lock
from zipfile import ZipFile

from fastapi import HTTPException
from sqlalchemy import event, select

from app.core.config import get_settings
from app.core.security import course_access, error
from app.db.models.business import Chunk, Material, now
from app.services.integrations import handlers

logger = logging.getLogger(__name__)
MAX_BYTES = 20 * 1024 * 1024
MAX_CHARS = 2_000_000
MAX_PAGES = 500
CHUNK_SIZE = 900
_PDF_LOCK = Lock()  # PyMuPDF documents must not be processed concurrently.


def register_local_materials():
    """Explicitly enabled by the local entry point only."""
    handlers.update({
        'materials.parse': _parse,
        'materials.reparse': _parse,
        'materials.delete': _delete,
    })


def _checked_file(db, user, payload):
    row = db.get(Material, payload['material_id'])
    if row is None or row.deleted_at or row.course_id != str(payload['course_id']):
        error(404, 'MATERIAL_NOT_FOUND', '资料不存在。')
    course_access(db, row.course_id, user, write=True)
    root = Path(get_settings().storage_root).resolve()
    suffix = Path(row.storage_key).suffix
    expected = f'materials/{row.id}{suffix}'
    path = root / expected
    if row.storage_key != expected or path.resolve() != path:
        error(409, 'INVALID_STORAGE', '资料路径与上传记录不符。')
    return row, path


def _text(data):
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = data.decode('gb18030')
    if re.search(r'[\x00-\x08\x0b\x0e-\x1f]', text):
        error(422, 'INVALID_TEXT', '该文件包含二进制数据，请另存为 UTF-8 文本。')
    return text


def _docx(data):
    # Read only the main document. Never extract ZIP paths, open embedded
    # objects, or fetch linked templates, images or other relationships.
    from lxml import etree

    with ZipFile(BytesIO(data)) as archive:
        info = archive.getinfo('word/document.xml')
        if info.file_size > MAX_BYTES:
            error(413, 'DOCUMENT_TOO_LARGE', 'Word 正文解压后超过 20 MB，请拆分上传。')
        xml = archive.read(info)
    parser = etree.XMLParser(no_network=True, resolve_entities=False, load_dtd=False)
    doc = etree.fromstring(xml, parser)
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    if doc.tag != ns + 'document' or doc.getroottree().docinfo.doctype:
        error(422, 'INVALID_DOCUMENT', 'Word 正文格式不受支持，请另存为 DOCX。')
    # Paragraphs include table cells, but not hidden field instructions.
    paragraphs = []
    for paragraph in doc.iter(ns + 'p'):
        words = []
        for entry in paragraph.iter():
            if entry.tag == ns + 't':
                words.append(entry.text or '')
            elif entry.tag in (ns + 'tab', ns + 'br', ns + 'cr'):
                words.append(' ')
        paragraphs.append(''.join(words))
    return '\n'.join(paragraphs)


def _pages(data, suffix):
    if suffix in {'.txt', '.md'}:
        yield None, _text(data)
    elif suffix == '.docx':
        yield None, _docx(data)
    elif suffix == '.pdf':
        import pymupdf

        with _PDF_LOCK, pymupdf.open(stream=data, filetype='pdf') as pdf:
            if not pdf.is_pdf or pdf.needs_pass:
                error(422, 'INVALID_PDF', '请使用未加密的 PDF 文件。')
            if len(pdf) > MAX_PAGES:
                error(413, 'TOO_MANY_PAGES', '单份 PDF 最多 500 页，请拆分上传。')
            for page in pdf:
                yield page.number + 1, page.get_text('text', sort=True)
    else:
        error(422, 'OCR_UNAVAILABLE', '本地未启用图片 OCR，请上传含可复制文字的 PDF、DOCX、MD 或 TXT。')


def _split(data, suffix):
    """Offsets are relative to the extracted page. The end is exclusive."""
    total = 0
    result = []
    for page, text in _pages(data, suffix):
        total += len(text)
        if total > MAX_CHARS:
            error(413, 'TOO_MUCH_TEXT', '资料文字超过 200 万字符，请拆分上传。')
        start = 0
        while start < len(text):
            end = min(start + CHUNK_SIZE, len(text))
            if end < len(text):
                cut = max(text.rfind(mark, start + CHUNK_SIZE // 2, end)
                          for mark in ('\n', '。', '！', '？', '. ', ' '))
                if cut >= 0:
                    end = cut + 1
            raw = text[start:end]
            content = raw.strip()
            if content:
                left = start + len(raw) - len(raw.lstrip())
                result.append((page, left, left + len(content), content))
            start = end
    if not result:
        error(422, 'NO_TEXT', '未提取到文字。图片或扫描件需先做 OCR 再上传。')
    return result


def _parse(db, user, payload):
    row, path = _checked_file(db, user, payload)
    try:
        with path.open('rb') as source:
            data = source.read(MAX_BYTES + 1)
    except OSError:
        error(404, 'FILE_NOT_FOUND', '无法读取资料原文件。')
    if len(data) > MAX_BYTES:
        error(413, 'FILE_TOO_LARGE', '本地解析单份文件不能超过 20 MB。')
    if len(data) != row.size or hashlib.sha256(data).hexdigest() != row.sha256:
        error(409, 'FILE_CHANGED', '原文件已发生变化，请重新上传。')

    try:
        parts = _split(data, path.suffix)
    except HTTPException:
        raise
    except ImportError:
        error(503, 'PARSER_UNAVAILABLE', '当前环境未安装该格式的解析组件，请先使用 TXT 或 MD。')
    except Exception:
        error(422, 'INVALID_DOCUMENT', '文件损坏、已加密或格式不匹配，请检查文件后重试。')

    # Reparse the same file without invalidating unchanged manual references.
    old = db.scalars(select(Chunk).where(
        Chunk.material_id == row.id, Chunk.deleted_at.is_(None)
    )).all()
    existing = {(c.seq, c.page_no, c.char_start, c.char_end, c.content): c for c in old}
    reused = set()
    for seq, (page, start, end, content) in enumerate(parts):
        previous = existing.get((seq, page, start, end, content))
        if previous is not None:
            reused.add(previous.id)
        else:
            db.add(Chunk(material_id=row.id, seq=seq, content=content,
                         heading_path=row.filename, page_no=page, char_start=start, char_end=end))
    for chunk in old:
        if chunk.id not in reused:
            chunk.deleted_at = now()
    row.status, row.progress, row.stage_error = 'ready', 1.0, None
    db.flush()
    return {'mode': 'local_text', 'chunk_count': len(parts), 'ocr': False, 'vector_indexed': False}


def _delete(db, user, payload):
    row, path = _checked_file(db, user, payload)
    transaction = db.get_transaction()

    # The route soft-deletes metadata and chunks. Keep the original if that
    # transaction fails, even if the same Session is reused after a rollback.
    @event.listens_for(db, 'after_commit')
    def cleanup(session):
        if session.get_transaction() is not transaction or session.in_nested_transaction():
            return
        try:
            if path.resolve() != path:
                raise OSError('storage path changed')
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning('资料 %s 的原文件待清理。', row.id, exc_info=True)

    return {'mode': 'local_text', 'cleanup': 'after_commit'}
