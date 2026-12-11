import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import ROOT, get_settings
from app.domains.qa.answer import QaService
from app.domains.qa.retriever import FixtureRetriever, keyword_search, rrf_merge
from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    get_settings.cache_clear()
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


def events(response):
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/event-stream')
    result = []
    for block in response.text.strip().split('\n\n'):
        event, data = block.split('\n', 1)
        result.append((event.removeprefix('event: '), json.loads(data.removeprefix('data: '))))
    return result


def ask(client, question, **kwargs):
    return client.post('/api/v1/qa/ask', json={'course_id': 'demo-ds', 'question': question, **kwargs})


def test_health_and_openapi(client):
    assert client.get('/healthz').json() == {'status': 'ok', 'demo_mode': True}
    assert '/api/v1/qa/ask' in client.get('/openapi.json').json()['paths']
    missing = client.get('/missing-route')
    assert missing.status_code == 404 and missing.json()['error']['code'] == 'HTTP_ERROR'


def test_answer_stream_and_citations(client):
    stream = events(ask(client, '为什么二叉搜索树的中序遍历能得到有序序列？'))
    answer = ''.join(data['text'] for event, data in stream if event == 'token')
    assert '离线演示' in answer and '[S1]' in answer and '有序序列' in answer
    assert [event for event, _ in stream][-2:] == ['citations', 'done']
    sources = next(data['sources'] for event, data in stream if event == 'citations')
    raw = (ROOT / 'fixtures/qa_notes.txt').read_text(encoding='utf-8')
    for source in sources:
        assert raw[source['char_start']:source['char_end']] == source['snippet']
        assert source['material_id'] == 'demo-notes'
    assert stream[-1][1]['refused'] is False


def test_unknown_question_refuses_without_model(client, monkeypatch):
    def no_model(*args):
        raise AssertionError('Refusal must not call a model')
    monkeypatch.setattr('app.domains.qa.answer.chat_model', no_model)
    stream = events(ask(client, '黑洞霍金辐射的温度公式？'))
    assert stream[-1][1]['refused'] is True
    assert stream[-2][1]['sources'] == []


@pytest.mark.parametrize('question', ['', '   ', '字' * 2001])
def test_invalid_questions(client, question):
    response = ask(client, question)
    assert response.status_code == 422
    assert response.json()['error']['code'] == 'VALIDATION_ERROR'


def test_course_isolation_and_kp_filter(client):
    response = ask(client, '栈', course_id='00000000-0000-0000-0000-000000000001')
    assert response.status_code == 404
    assert FixtureRetriever().retrieve('another-course', '栈') == []
    assert ask(client, '栈', kp_id='00000000-0000-0000-0000-000000000001').status_code == 422


def test_rrf_deduplicates():
    a, b = FixtureRetriever().chunks[:2]
    assert rrf_merge([a, a, b], [b, a]) == [a, b]


def test_keyword_search_works_with_one_chunk_and_rejects_no_overlap():
    chunk = FixtureRetriever().chunks[0]
    assert keyword_search('二叉搜索树中序遍历', [chunk]) == [chunk]
    assert keyword_search('霍金辐射', [chunk]) == []


def test_live_mode_requires_explicit_configuration(client, monkeypatch):
    monkeypatch.setenv('DEMO_MODE', '0')
    monkeypatch.setenv('QA_ACCESS_TOKEN', '')
    get_settings.cache_clear()
    response = ask(client, '栈')
    assert response.status_code == 503
    assert response.json()['error']['code'] == 'AUTH_NOT_CONFIGURED'


def test_live_mode_rejects_wrong_token(client, monkeypatch):
    monkeypatch.setenv('DEMO_MODE', '0')
    monkeypatch.setenv('QA_ACCESS_TOKEN', 'test-local-only')
    monkeypatch.setenv('JWT_SECRET', 'test-jwt-secret-32-characters-long-enough')
    get_settings.cache_clear()
    assert ask(client, '栈').status_code == 401
    response = client.post('/api/v1/qa/ask', headers={'Authorization': 'Bearer test-local-only'},
                           json={'course_id': 'demo-ds', 'question': '栈'})
    assert response.status_code == 401


def test_generation_error_is_an_sse_event(client, monkeypatch):
    def fail_model(*args):
        raise RuntimeError('do not expose internal errors')
    monkeypatch.setattr('app.domains.qa.answer.chat_model', fail_model)
    stream = events(ask(client, '二叉搜索树中序遍历'))
    assert stream[-1][0] == 'error'
    assert stream[-1][1]['code'] == 'QA_GENERATION_FAILED'
    assert 'do not expose' not in str(stream)


def test_retrieval_error_precedes_stream(client, monkeypatch):
    async def broken_prepare(*args):
        raise RuntimeError('database password must not leak')
    monkeypatch.setattr(QaService, 'prepare', broken_prepare)
    response = ask(client, '栈')
    assert response.status_code == 503
    assert response.json()['error']['code'] == 'QA_RETRIEVAL_FAILED'
    assert 'password' not in response.text


def test_stream_timeout_is_terminal_error(client, monkeypatch):
    import asyncio

    async def fast_prepare(*args):
        return [], []

    async def slow_events(*args):
        yield 'token', {'text': 'start'}
        await asyncio.sleep(0.2)
        yield 'done', {}

    monkeypatch.setenv('QA_TIMEOUT_SECONDS', '0.05')
    get_settings.cache_clear()
    monkeypatch.setattr(QaService, 'prepare', fast_prepare)
    monkeypatch.setattr(QaService, 'events', slow_events)
    stream = events(ask(client, '栈'))
    assert [event for event, _ in stream] == ['token', 'error']


def test_live_retriever_filters_stale_vectors_and_scopes_sql():
    from types import SimpleNamespace
    from app.domains.qa.retriever import LiveRetriever

    course_id = '00000000-0000-0000-0000-000000000001'
    calls = {}
    chunk = FixtureRetriever().chunks[0]
    row = {**chunk.model_dump(), 'course_id': course_id}

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, query, parameters):
            calls['parameters'] = parameters
            calls['sql'] = str(query)
            return self

        def mappings(self):
            return self

        def all(self):
            return [row]

    class Store:
        def __init__(self, **kwargs):
            calls['collection'] = kwargs['collection_name']

        def similarity_search_with_relevance_scores(self, *args, **kwargs):
            return [(SimpleNamespace(metadata={'chunk_id': 'deleted-or-other-course'}, id=None), 0.99),
                    (SimpleNamespace(metadata={'chunk_id': chunk.chunk_id}, id=None), 0.9)]

    retriever = object.__new__(LiveRetriever)
    retriever.settings = SimpleNamespace(rag_vector_min_score=0.35)
    retriever.engine = SimpleNamespace(connect=Connection)
    retriever.client = SimpleNamespace(get_collection=lambda name: None)
    retriever.embeddings = None
    retriever.store_type = Store
    found = retriever.retrieve(course_id, '二叉搜索树')
    assert [item.chunk_id for item in found] == [chunk.chunk_id]
    assert calls['parameters'] == {'course_id': course_id}
    assert 'deleted_at IS NULL' in calls['sql']
    assert calls['collection'] == f'course_{course_id}'


def test_deepseek_model_configuration_without_network(monkeypatch):
    from app.ai.provider import chat_model
    from app.core.config import Settings
    monkeypatch.setenv('DEMO_MODE', '0')
    monkeypatch.setenv('LLM_PROVIDER', 'deepseek')
    settings = Settings(_env_file=None, llm_api_key='sk-test-not-real',
                        llm_base_url='https://api.deepseek.com', llm_model='deepseek-chat')
    model = chat_model(settings, '')
    assert model.model_name == 'deepseek-chat'
    assert model.api_base == 'https://api.deepseek.com'
