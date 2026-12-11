"""统一在此适配层创建模型，业务代码通过此层使用模型。"""
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from app.core.config import Settings


def chat_model(settings: Settings, demo_answer: str):
    if settings.demo_mode:
        return FakeListChatModel(responses=[demo_answer])
    if settings.llm_provider == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=settings.llm_model, base_url=settings.ollama_base_url,
                          temperature=settings.llm_temperature,
                          client_kwargs={"timeout": settings.qa_timeout_seconds})
    key = settings.llm_api_key.get_secret_value()
    if not key or key == "sk-xxxxxxxxxxxxxxxx":
        raise ValueError("请配置 LLM_API_KEY，或显式启用 DEMO_MODE=1。")
    if settings.llm_provider == "deepseek":
        from langchain_deepseek import ChatDeepSeek
        return ChatDeepSeek(model=settings.llm_model, api_key=key, api_base=settings.llm_base_url,
                            temperature=settings.llm_temperature,
                            timeout=settings.qa_timeout_seconds, max_retries=1)
    if settings.llm_provider in {"qwen", "openai"}:
        # 仅使用标准 Chat Completions 字段，不使用服务商专有功能。
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model=settings.llm_model, api_key=key, base_url=settings.llm_base_url,
                          temperature=settings.llm_temperature,
                          timeout=settings.qa_timeout_seconds, max_retries=1)
    raise ValueError("不支持的 LLM_PROVIDER。")
