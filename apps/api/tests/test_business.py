import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.main import app
from app.core.config import get_settings
from app.db.session import get_db
from app.db.models.business import Base, User, ClassRoom, Answer
from app.services.integrations import handlers

@pytest.fixture
def setup(tmp_path, monkeypatch):
    saved_handlers = handlers.copy()
    handlers.clear()
    monkeypatch.setenv('DEMO_MODE','0')
    monkeypatch.setenv('JWT_SECRET','integration-test-secret-with-at-least-32-characters')
    monkeypatch.setenv('STORAGE_ROOT',str(tmp_path/'uploads'))
    url='sqlite:///'+str(tmp_path/'db.sqlite')
    monkeypatch.setenv('DATABASE_URL',url)
    get_settings.cache_clear()
    engine=create_engine(url,connect_args={'check_same_thread':False})
    Base.metadata.create_all(engine)
    def db_dependency():
        with Session(engine,expire_on_commit=False) as db:
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise
    app.dependency_overrides[get_db]=db_dependency
    with TestClient(app) as client:
        yield client,engine
    app.dependency_overrides.clear()
    handlers.clear()
    engine.dispose()
    handlers.update(saved_handlers)
    get_settings.cache_clear()

def account(client, email='alice@example.com'):
    assert client.post('/api/v1/auth/register',json={'email':email,'password':'long-password-123'}).status_code==201
    result=client.post('/api/v1/auth/login',json={'email':email,'password':'long-password-123'})
    assert result.status_code==200,result.text
    return {'Authorization':'Bearer '+result.json()['access_token']},result.json()

def course(client,header):
    r=client.post('/api/v1/courses',headers=header,json={'title':'数据结构'})
    assert r.status_code==201,r.text
    return r.json()['id']

def kp(client,header,cid,name):
    r=client.post(f'/api/v1/courses/{cid}/kps',headers=header,json={'name':name})
    assert r.status_code==201,r.text
    return r.json()['id']

def test_auth_course_and_permissions(setup):
    c,_=setup
    a,tokens=account(c)
    b,_=account(c,'bob@example.com')
    assert c.get('/api/v1/auth/me',headers=a).json()['role']=='student'
    assert c.post('/api/v1/auth/register',json={'email':'admin@example.com','password':'long-password-123','role':'teacher'}).status_code==422
    cid=course(c,a)
    assert c.get(f'/api/v1/courses/{cid}',headers=b).status_code==404
    assert c.get('/api/v1/courses',headers=b).json()['total']==0
    assert c.post('/api/v1/auth/refresh',json={'refresh_token':tokens['access_token']}).status_code==401
    assert c.post('/api/v1/auth/refresh',json={'refresh_token':tokens['refresh_token']}).status_code==200
    assert c.get('/api/v1/auth/me',headers={'Authorization':'Bearer '+tokens['refresh_token']}).status_code==401
    assert c.post('/api/v1/auth/login',json={'email':'alice@example.com','password':'wrong'}).status_code==401
    assert c.delete(f'/api/v1/courses/{cid}',headers=a).status_code==204
    assert c.get(f'/api/v1/courses/{cid}',headers=a).status_code==404

def test_graph_recursive_direction_cycles_and_manual_patch(setup):
    c,_=setup
    a,_=account(c)
    b,_=account(c,'bob@example.com')
    cid=course(c,a)
    root,child,base=[kp(c,a,cid,n) for n in ['遍历','递归','函数']]
    assert c.post(f'/api/v1/kps/{root}/edges',headers=a,json={'target_id':child,'type':'depends_on'}).status_code==201
    assert c.post(f'/api/v1/kps/{child}/edges',headers=a,json={'target_id':base,'type':'depends_on'}).status_code==201
    rows=c.get(f'/api/v1/kps/{root}/prerequisites',headers=a).json()['items']
    assert [(r['id'],r['depth']) for r in rows]==[(child,1),(base,2)]
    assert c.post(f'/api/v1/kps/{base}/edges',headers=a,json={'target_id':root,'type':'depends_on'}).status_code==409
    assert c.get(f'/api/v1/kps/{root}',headers=b).status_code==404
    assert c.patch(f'/api/v1/kps/{root}',headers=a,json={'name':'中序遍历'}).json()['source']=='manual'
    assert len(c.get(f'/api/v1/courses/{cid}/graph',headers=a).json()['edges'])==2
    assert c.delete(f'/api/v1/kps/{child}',headers=a).status_code==204
    assert not c.get(f'/api/v1/courses/{cid}/graph',headers=a).json()['edges']

def test_cross_course_edge_confidence_and_duplicate_names(setup):
    c,_=setup
    a,_=account(c)
    cid,cid2=course(c,a),course(c,a)
    p,q=kp(c,a,cid,'Stack'),kp(c,a,cid2,'栈')
    assert c.post(f'/api/v1/kps/{p}/edges',headers=a,json={'target_id':q,'type':'related'}).status_code==422
    assert c.post(f'/api/v1/courses/{cid}/kps',headers=a,json={'name':'Ｓｔａｃｋ'}).status_code==409
    q=kp(c,a,cid,'队列')
    edge=c.post(f'/api/v1/kps/{p}/edges',headers=a,json={'target_id':q,'type':'related','confidence':0.2})
    assert edge.status_code==201
    assert c.get(f'/api/v1/courses/{cid}/graph',headers=a).json()['edges']==[]

def test_unconnected_algorithms_return_503_not_success(setup):
    c,_=setup
    a,_=account(c)
    cid=course(c,a)
    assert c.post('/api/v1/plans/generate',headers=a,json={'course_id':cid,'exam_date':'2027-01-01','daily_minutes':30}).status_code==503
    handlers['plans.generate']=lambda db,user,payload:{'course_id':payload['course_id'],'user_id':user.id,'tasks':[]}
    assert c.post('/api/v1/plans/generate',headers=a,json={'course_id':cid,'exam_date':'2027-01-01','daily_minutes':30}).status_code==200
    assert c.post(f'/api/v1/courses/{cid}/materials',headers=a,files={'file':('notes.txt',b'hello','text/plain')}).status_code==503

def test_teacher_membership_and_student_read_only(setup):
    c,engine=setup
    a,_=account(c)
    b,_=account(c,'bob@example.com')
    cid=course(c,a)
    with Session(engine) as db:
        db.scalar(select(User).where(User.email=='alice@example.com')).role='teacher'
        db.commit()
    result=c.post('/api/v1/teacher/classes',headers=a,json={'course_id':cid,'name':'一班'})
    assert result.status_code==201,result.text
    room=result.json()
    assert c.post('/api/v1/classes/join',headers=b,json={'join_code':room['join_code']}).status_code==200
    assert c.get(f'/api/v1/courses/{cid}/graph',headers=b).status_code==200
    assert c.post(f'/api/v1/courses/{cid}/kps',headers=b,json={'name':'不允许修改'}).status_code==404
    assert c.get(f"/api/v1/teacher/classes/{room['id']}/overview",headers=a).json()['student_count']==1
    assert c.get('/api/v1/teacher/classes',headers=b).status_code==403

def test_live_qa_jwt_ownership_persistence_feedback(setup,monkeypatch):
    from app.domains.qa.answer import QaService
    c,_=setup
    a,_=account(c)
    b,_=account(c,'bob@example.com')
    cid=course(c,a)
    async def prepare(*args):return [],[]
    monkeypatch.setattr(QaService,'prepare',prepare)
    body={'course_id':cid,'question':'无资料的问题'}
    assert c.post('/api/v1/qa/ask',headers=b,json=body).status_code==404
    response=c.post('/api/v1/qa/ask',headers=a,json=body)
    assert response.status_code==200,response.text
    import json
    done=json.loads(response.text.split('event: done\ndata: ')[1].split('\n')[0])
    assert c.post('/api/v1/qa/feedback',headers=a,json={'answer_id':done['answer_id'],'helpful':True}).status_code==200
    assert c.post('/api/v1/qa/feedback',headers=b,json={'answer_id':done['answer_id'],'helpful':False}).status_code==404

def test_material_upload_preview_download_and_cleanup_hooks(setup):
    from app.db.models.business import Material, Chunk
    c,engine=setup
    a,_=account(c)
    b,_=account(c,'bob@example.com')
    cid=course(c,a)
    handlers['materials.parse']=lambda db,user,payload:{'task_id':payload['material_id']}
    r=c.post(f'/api/v1/courses/{cid}/materials',headers=a,files={'file':('../notes.txt',b'course notes','text/plain')})
    assert r.status_code==202,r.text
    mid=r.json()['id']
    assert 'storage_key' not in r.json()
    assert c.get(f'/api/v1/materials/{mid}/file',headers=a).content==b'course notes'
    assert c.get(f'/api/v1/materials/{mid}/file',headers=b).status_code==404
    with Session(engine) as db:
        db.get(Material,mid).status='ready'
        db.add(Chunk(material_id=mid,content='course notes',seq=0))
        db.commit()
    assert c.get(f'/api/v1/materials/{mid}/chunks',headers=a).json()['total']==1
    handlers['materials.reparse']=lambda *args:{'task_id':'reparse'}
    assert c.post(f'/api/v1/materials/{mid}/reparse',headers=a).status_code==202
    assert c.post(f'/api/v1/materials/{mid}/reparse',headers=a).status_code==409
    handlers['materials.delete']=lambda *args:{'task_id':'cleanup'}
    assert c.delete(f'/api/v1/materials/{mid}',headers=a).status_code==202
    assert c.get(f'/api/v1/materials/{mid}/file',headers=a).status_code==404

def test_merge_idempotent_and_preserves_manual_edits(setup):
    from app.domains.graph.merger import merge_graph
    c,engine=setup
    a,_=account(c)
    cid=course(c,a)
    points=[{'name':'递归','summary':'原摘要'},{'name':'函数'}]
    edges=[{'source':'递归','target':'函数','type':'depends_on','confidence':0.8}]
    with Session(engine) as db:
        assert merge_graph(db,cid,points,edges)['created_points']==2
        assert merge_graph(db,cid,points,edges)['created_points']==0
        db.commit()
    nodes=c.get(f'/api/v1/courses/{cid}/graph',headers=a).json()['nodes']
    pid=next(n['id'] for n in nodes if n['name']=='递归')
    c.patch(f'/api/v1/kps/{pid}',headers=a,json={'name':'递归思想','summary':'人工修正'})
    with Session(engine) as db:
        assert merge_graph(db,cid,points,edges)['created_points']==0
        db.commit()
    assert c.get(f'/api/v1/kps/{pid}',headers=a).json()['summary']=='人工修正'

def test_legacy_chroma_protocol_without_running_server():
    import httpx
    from types import SimpleNamespace
    from app.domains.qa.retriever import LiveRetriever
    seen=[]
    def server(request):
        seen.append(request.url.path)
        if request.method=='GET':
            return httpx.Response(200,json={'id':'collection-id','metadata':{'hnsw:space':'cosine'}})
        return httpx.Response(200,json={'ids':[['chunk']], 'metadatas':[[None]],'distances':[[0.1]]})
    r=object.__new__(LiveRetriever)
    r.client=httpx.Client(base_url='http://chroma.test',transport=httpx.MockTransport(server))
    r.embeddings=SimpleNamespace(embed_query=lambda q:[0.1,0.2])
    assert r.legacy_search('course_1','question',1)==[('chunk',0.9)]
    assert seen==['/api/v1/collections/course_1','/api/v1/collections/collection-id/query']

def test_live_rag_reads_database_and_filters_knowledge_point(setup,monkeypatch):
    import httpx
    from types import SimpleNamespace
    from langchain_core.language_models.fake_chat_models import FakeListChatModel
    from app.db.models.business import Material, Chunk
    from app.domains.qa.retriever import LiveRetriever, live_retriever
    c,engine=setup
    a,_=account(c)
    cid=course(c,a)
    with Session(engine) as db:
        material=Material(course_id=cid,filename='notes.txt',size=12,storage_key='notes.txt',sha256='a'*64,status='ready')
        db.add(material);db.flush()
        chunk=Chunk(material_id=material.id,content='二叉搜索树的中序遍历得到有序序列。',seq=0,page_no=1,char_start=0,char_end=21)
        db.add(chunk);db.flush();chid=chunk.id;db.commit()
    point=c.post(f'/api/v1/courses/{cid}/kps',headers=a,json={'name':'中序遍历','source_chunk_ids':[chid]}).json()['id']
    def init(self,settings):
        self.engine=engine;self.settings=settings;self.legacy=True
        self.embeddings=SimpleNamespace(embed_query=lambda q:[0.1,0.2])
        def server(request):
            if request.method=='GET':return httpx.Response(200,json={'id':'col','metadata':{'hnsw:space':'cosine'}})
            return httpx.Response(200,json={'ids':[[chid]],'metadatas':[[None]],'distances':[[0.1]]})
        self.client=httpx.Client(base_url='http://chroma.test',transport=httpx.MockTransport(server))
    monkeypatch.setattr(LiveRetriever,'__init__',init)
    monkeypatch.setattr('app.domains.qa.answer.chat_model',lambda *args:FakeListChatModel(responses=['根据资料，中序遍历得到有序序列。[S1]']))
    live_retriever.cache_clear()
    result=c.post('/api/v1/qa/ask',headers=a,json={'course_id':cid,'kp_id':point,'question':'中序遍历的顺序？'})
    assert result.status_code==200,result.text
    import json
    answer=''.join(json.loads(block.split('\ndata: ')[1])['text'] for block in result.text.strip().split('\n\n') if block.startswith('event: token'))
    assert '根据资料' in answer and chid in result.text and '"demo_mode": false' in result.text
    live_retriever.cache_clear()
