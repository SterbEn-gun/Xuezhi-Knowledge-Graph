"""按课程范围检索；演示数据不会写入正式向量集合。"""
import json
import logging
import re
from collections import defaultdict
from functools import lru_cache

import jieba
from rank_bm25 import BM25Okapi

from app.core.config import ROOT, Settings
from app.domains.qa.schemas import Chunk

jieba.setLogLevel(logging.WARNING)
STOPWORDS = set("的 了 在 是 与 和 对 将 为 也 及 有 就 都 而 以 于 能 可以 为什么 怎么 如何 什么 多少 请问 一下 得到 进行 一个 这个 哪个 吗 呢".split())


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in jieba.lcut(text) if re.search(r"[\w]", t) and t not in STOPWORDS]


def keyword_search(question: str, chunks: list[Chunk], limit: int = 20) -> list[Chunk]:
    if not chunks:
        return []
    query = tokenize(question)
    if not query:
        return []
    corpus = [tokenize(c.content + " " + c.heading_path) for c in chunks]
    bm25_scores = BM25Okapi(corpus, epsilon=0.25).get_scores(query)
    # 语料很少时，Okapi 的 IDF 可能为零或负数；为实际命中的词项
    # 保留一个很小的正分数下限，不将未命中的片段作为证据。
    terms = set(query)
    scores = [max(float(score), 1e-6) if terms & set(tokens) else 0
              for score, tokens in zip(bm25_scores, corpus)]
    order = sorted(range(len(chunks)), key=lambda i: (-float(scores[i]), chunks[i].chunk_id))
    return [chunks[i] for i in order if scores[i] > 0][:limit]


def rrf_merge(*rankings: list[Chunk], k: int = 60) -> list[Chunk]:
    scores: dict[str, float] = defaultdict(float)
    chunks: dict[str, Chunk] = {}
    for ranking in rankings:
        seen = set()
        for rank, chunk in enumerate(ranking, 1):
            if chunk.chunk_id not in seen:
                seen.add(chunk.chunk_id)
                scores[chunk.chunk_id] += 1 / (k + rank)
                chunks[chunk.chunk_id] = chunk
    return [chunks[cid] for cid in sorted(scores, key=lambda cid: (-scores[cid], cid))]


class FixtureRetriever:
    def __init__(self):
        data = json.loads((ROOT / "fixtures/qa_chunks.json").read_text(encoding="utf-8"))
        self.chunks = [Chunk.model_validate(item) for item in data]

    def retrieve(self, course_id: str, question: str) -> list[Chunk]:
        chunks = [c for c in self.chunks if c.course_id == course_id]
        return keyword_search(question, chunks)


class CourseTextRetriever:
    """Search only ready documents visible to this course, without a vector service."""
    def __init__(self, settings: Settings):
        from app.db.session import engine_for
        self.engine = engine_for(settings.database_url)

    def retrieve(self, course_id: str, question: str) -> list[Chunk]:
        return keyword_search(question, self.course_chunks(course_id))

    def course_chunks(self, course_id: str) -> list[Chunk]:
        from sqlalchemy import select, bindparam
        from app.db.models.business import Chunk as StoredChunk, Material
        query = select(StoredChunk.id.label('chunk_id'), StoredChunk.material_id, Material.course_id,
                       StoredChunk.content, StoredChunk.heading_path, StoredChunk.page_no,
                       StoredChunk.char_start, StoredChunk.char_end).join(Material, Material.id == StoredChunk.material_id).where(
            Material.course_id == bindparam('course_id'), Material.status == 'ready',
            Material.deleted_at.is_(None), StoredChunk.deleted_at.is_(None))
        with self.engine.connect() as connection:
            return [Chunk.model_validate({**row, 'heading_path': row['heading_path'] or ''})
                    for row in connection.execute(query, {"course_id": course_id}).mappings().all()]


class LiveRetriever(CourseTextRetriever):
    """按构建指南的数据结构读取资料；数据写入由资料解析模块负责。

    初期 BM25 扫描课程内全部资料片段，适用于最小可用版本的规模。
    课程规模增大后应使用持久化关键词索引；向量集合名为 course_{course_id}。
    """
    def __init__(self, settings: Settings):
        import chromadb
        from langchain_chroma import Chroma
        from langchain_ollama import OllamaEmbeddings
        from app.db.session import engine_for

        self.settings = settings
        self.engine = engine_for(settings.database_url)
        self.legacy = settings.chroma_api_version == 'v1'
        if self.legacy:
            import httpx
            self.client = httpx.Client(base_url=f'http://{settings.chroma_host}:{settings.chroma_port}', timeout=30)
        else:
            self.client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
        self.embeddings = OllamaEmbeddings(model=settings.embedding_model,
                                          base_url=settings.ollama_base_url,
                                          client_kwargs={"timeout": 30})
        self.store_type = Chroma

    def retrieve(self, course_id: str, question: str) -> list[Chunk]:
        chunks = self.course_chunks(course_id)
        if not chunks:
            return []
        allowed = {c.chunk_id: c for c in chunks}
        collection_name = f"course_{course_id}"
        vectors = []
        if getattr(self, 'legacy', False):
            candidates = self.legacy_search(collection_name, question, min(20, len(chunks)))
        else:
            self.client.get_collection(collection_name)
            store = self.store_type(client=self.client, collection_name=collection_name,
                                    embedding_function=self.embeddings, create_collection_if_not_exists=False)
            candidates = [(doc.metadata.get('chunk_id') or doc.id, score)
                          for doc, score in store.similarity_search_with_relevance_scores(question, k=20)]
        for cid, score in candidates:
            if cid in allowed and score >= self.settings.rag_vector_min_score:
                vectors.append(allowed[cid])
        # 没有证据达到语义相关性阈值时拒答；阈值需要用真实资料校准。
        if not vectors:
            return []
        return rrf_merge(vectors, keyword_search(question, chunks))

    def legacy_search(self, collection_name, question, limit):
        response = self.client.get(f'/api/v1/collections/{collection_name}',
                                   params={'tenant': 'default_tenant', 'database': 'default_database'})
        response.raise_for_status()
        collection = response.json()
        response = self.client.post(f"/api/v1/collections/{collection['id']}/query", json={
            'query_embeddings': [self.embeddings.embed_query(question)], 'n_results': limit,
            'include': ['distances', 'metadatas']})
        response.raise_for_status()
        result = response.json()
        space = (collection.get('metadata') or {}).get('hnsw:space', 'l2')
        rows = []
        for cid, metadata, distance in zip(result['ids'][0], result['metadatas'][0], result['distances'][0]):
            score = 1/(1+max(float(distance), 0)) if space == 'l2' else max(0, min(1, 1-float(distance)))
            rows.append(((metadata or {}).get('chunk_id') or cid, score))
        return rows


@lru_cache
def live_retriever(database_url: str, chroma_host: str, chroma_port: int,
                   ollama_base_url: str, embedding_model: str, min_score: float, api_version: str = 'v1') -> LiveRetriever:
    return LiveRetriever(Settings(_env_file=None, database_url=database_url,
                                 chroma_host=chroma_host, chroma_port=chroma_port,
                                 ollama_base_url=ollama_base_url, embedding_model=embedding_model,
                                 rag_vector_min_score=min_score, chroma_api_version=api_version))
