"""最小可用版本采用确定性规则重排，后续可替换为交叉编码器。"""
from app.domains.qa.retriever import tokenize
from app.domains.qa.schemas import Chunk


def rerank(question: str, chunks: list[Chunk], top_k: int) -> list[Chunk]:
    terms = set(tokenize(question))
    # 分数相同时沿用融合后的检索顺序，不把规则分数当作模型置信度。
    ranked = sorted(enumerate(chunks), key=lambda item: (
        -len(terms & set(tokenize(item[1].heading_path + " " + item[1].content))), item[0]))
    return [c for _, c in ranked[:top_k]]
