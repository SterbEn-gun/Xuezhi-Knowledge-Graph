from io import BytesIO
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.business import Material, User
from app.services import local_materials
from app.services.integrations import dispatch
from test_business import account, course, setup  # reuse the isolated DB fixture


@pytest.fixture
def library(setup):
    client, engine = setup
    local_materials.register_local_materials()
    auth, _ = account(client)
    course_id = course(client, auth)
    return client, auth, f'/api/v1/courses/{course_id}/materials', engine


def test_real_upload_read_reparse_and_delete(library):
    client, auth, url, engine = library
    notes = '# 数据结构\n' + '二叉搜索树的中序遍历得到有序序列。' * 100
    data = notes.encode('utf-8-sig')
    response = client.post(url, headers=auth, files={'file': ('../讲义.md', data)})
    assert response.status_code == 202, response.text
    row = response.json()
    assert row['status'] == 'ready' and row['progress'] == 1
    assert row['task']['vector_indexed'] is False and row['task']['ocr'] is False
    assert row['filename'] == '讲义.md' and row['chunk_count'] >= 2
    mid = row['id']
    base = f'/api/v1/materials/{mid}'
    listing = client.get(url, headers=auth).json()
    assert listing['total'] == 1 and listing['items'][0]['chunk_count'] == row['chunk_count']
    assert client.get(base + '/file', headers=auth).content == data
    chunks = client.get(base + '/chunks', headers=auth).json()['items']
    assert all(notes[c['char_start']:c['char_end']] == c['content'] for c in chunks)
    assert client.post(base + '/reparse', headers=auth).json()['status'] == 'ready'
    assert client.get(base + '/chunks', headers=auth).json()['items'] == chunks

    other, _ = account(client, 'other@example.com')
    assert client.get(url, headers=other).status_code == 404
    assert client.delete(base, headers=other).status_code == 404
    path = Path(get_settings().storage_root) / 'materials' / f'{mid}.md'
    with Session(engine) as db:
        record = db.get(Material, mid)
        operator = db.get(User, client.get('/api/v1/auth/me', headers=auth).json()['id'])
        dispatch('materials.delete', db, operator, {'course_id': record.course_id, 'material_id': mid})
        db.rollback()
        db.commit()  # A new transaction on the same session must not delete the file.
    assert path.read_bytes() == data
    assert client.delete(base, headers=auth).status_code == 202
    assert not path.exists()
    assert client.get(url, headers=auth).json()['total'] == 0
    assert client.get(base + '/chunks', headers=auth).status_code == 404


def test_rejected_uploads_leave_no_rows_or_files(library, monkeypatch):
    client, auth, url, _ = library
    monkeypatch.setattr(local_materials, 'MAX_BYTES', 100)
    for name, data, status in [
        ('photo.jpg', b'photo', 422),
        ('empty.txt', b'   \n', 422),
        ('big.txt', b'a' * 101, 413),
        ('not-a-doc.docx', b'bad', 422),
        ('binary.txt', b'abc\x00def', 422),
    ]:
        r = client.post(url, headers=auth, files={'file': (name, data)})
        assert r.status_code == status, r.text
    assert client.get(url, headers=auth).json()['total'] == 0
    assert not list((Path(get_settings().storage_root) / 'materials').iterdir())


def test_reparse_failed_integrity_check_preserves_prior_chunks(library):
    client, auth, url, _ = library
    text = '可读的中文笔记'
    row = client.post(url, headers=auth, files={'file': ('notes.txt', text.encode('gb18030'))}).json()
    mid = row['id']
    base = f'/api/v1/materials/{mid}'
    path = Path(get_settings().storage_root) / 'materials' / f'{mid}.txt'
    path.write_text('changed', encoding='utf8')
    assert client.post(base + '/reparse', headers=auth).status_code == 409
    assert client.get(base, headers=auth).json()['status'] == 'ready'
    assert client.get(base + '/chunks', headers=auth).json()['items'][0]['content'] == text


def test_pdf_page_numbers_and_scanned_document_rejection(library):
    import pymupdf

    client, auth, url, _ = library
    with pymupdf.open() as pdf:
        pdf.new_page()
        blank = pdf.tobytes()
        pdf.new_page().insert_text((40, 60), 'Reference on page two.')
        data = pdf.tobytes()
    rejected = client.post(url, headers=auth, files={'file': ('blank.pdf', blank)})
    assert rejected.status_code == 422 and rejected.json()['error']['code'] == 'NO_TEXT'
    row = client.post(url, headers=auth, files={'file': ('intro.pdf', data)}).json()
    chunks = client.get(f"/api/v1/materials/{row['id']}/chunks", headers=auth).json()['items']
    assert chunks[0]['page_no'] == 2 and chunks[0]['content'] == 'Reference on page two.'


def test_docx_paragraphs_and_table_cells(library):
    from docx import Document

    client, auth, url, _ = library
    doc = Document()
    doc.add_paragraph('课程安排')
    doc.add_table(rows=1, cols=1).cell(0, 0).text = '第一章'
    stream = BytesIO()
    doc.save(stream)
    row = client.post(url, headers=auth, files={'file': ('表格.docx', stream.getvalue())}).json()
    chunks = client.get(f"/api/v1/materials/{row['id']}/chunks", headers=auth).json()['items']
    assert chunks[0]['content'] == '课程安排\n第一章'
