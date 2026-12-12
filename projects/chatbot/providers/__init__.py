"""依環境變數 CHATBOT_PROVIDER 建立 provider（預設 mock）。"""
import os

from projects.chatbot.providers.base import ChatProvider
from projects.chatbot.providers.mock_provider import MockProvider


def create_provider(name=None) -> ChatProvider:
    name = (name or os.environ.get("CHATBOT_PROVIDER", "mock")).strip().lower()
    if name == "mock":
        return MockProvider()
    if name == "llm":
        # 階段 4：在這裡回傳 LLMProvider()
        raise NotImplementedError("LLM provider 尚未實作，請先使用 CHATBOT_PROVIDER=mock")
    raise ValueError(f"未知的 CHATBOT_PROVIDER：{name}")
