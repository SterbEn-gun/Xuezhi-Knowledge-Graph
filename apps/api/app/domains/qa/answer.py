import asyncio
from uuid import uuid4

from langchain_core.output_parsers import StrOutputParser

from app.ai.provider import chat_model
from app.core.config import Settings
from app.domains.qa.prompt import QA_PROMPT
from app.domains.qa.reranker import rerank
from app.domains.qa.retriever import CourseTextRetriever, FixtureRetriever, live_retriever
from app.domains.qa.schemas import AskRequest, Citation

REFUSAL = "资料未涉及，无法根据现有资料回答。"


class QaService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.allowed_chunk_ids = None

    async def prepare(self, request: AskRequest):
        # 请求指定知识点时，由路由提供经过权限校验的知识点与资料片段关联。
        if self.settings.demo_mode:
            retriever = FixtureRetriever()
        elif self.settings.local_integration:
            retriever = CourseTextRetriever(self.settings)
        else:
            s = self.settings
            retriever = await asyncio.to_thread(live_retriever, s.database_url, s.chroma_host,
                                                s.chroma_port, s.ollama_base_url,
                                                s.embedding_model, s.rag_vector_min_score, s.chroma_api_version)
        chunks = await asyncio.to_thread(retriever.retrieve, str(request.course_id), request.question)
        if self.allowed_chunk_ids is not None:
            chunks = [chunk for chunk in chunks if chunk.chunk_id in self.allowed_chunk_ids]
        chunks = rerank(request.question, chunks, self.settings.rag_top_k)
        sources = [Citation(source_id=f"S{i}", chunk_id=c.chunk_id, material_id=c.material_id,
                            heading=c.heading_path, page_no=c.page_no,
                            char_start=c.char_start, char_end=c.char_end, snippet=c.content)
                   for i, c in enumerate(chunks, 1)]
        return chunks, sources

    async def events(self, request, chunks, sources):
        answer_id = str(uuid4())
        if not chunks:
            yield "token", {"text": REFUSAL}
            yield "citations", {"sources": []}
            yield "done", {"answer_id": answer_id, "refused": True,
                           "demo_mode": self.settings.demo_mode, "usage": None}
            return
        if self.settings.local_integration and not self.settings.demo_mode:
            yield "token", {"text": "在本课程资料中找到以下原文："}
            for i, chunk in enumerate(chunks, 1):
                excerpt = chunk.content[:300] + ("…" if len(chunk.content) > 300 else "")
                yield "token", {"text": f"\n\n[S{i}] {excerpt}"}
            yield "citations", {"sources": [s.model_dump() for s in sources]}
            yield "done", {"answer_id": answer_id, "refused": False, "demo_mode": False,
                           "mode": "local_search", "usage": None}
            return
        context = "\n\n".join(f"[S{i}] {c.content}" for i, c in enumerate(chunks, 1))
        demo_answer = "【离线演示：以下为检索片段摘录，非真实模型生成】\n" + "\n".join(
            f"{c.content} [S{i}]" for i, c in enumerate(chunks, 1))
        model = chat_model(self.settings, demo_answer)
        chain = QA_PROMPT | model | StrOutputParser()
        async for token in chain.astream({"question": request.question, "context": context}):
            if token:
                yield "token", {"text": token}
        # 来源列表表示提供给模型的检索证据，不代表模型实际使用了每一条引用，
        # 也不代表生成的每个结论都已经得到独立验证。
        yield "citations", {"sources": [s.model_dump() for s in sources]}
        yield "done", {"answer_id": answer_id, "refused": False,
                       "demo_mode": self.settings.demo_mode, "usage": None}
