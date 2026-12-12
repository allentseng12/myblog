"""MockProvider：不呼叫任何外部服務，用關鍵字比對 profile.txt 的段落來回答。

之後要換成真正的 LLM，只要新增另一個 ChatProvider 並在 __init__.py 註冊即可，
routes 與 service 都不用改。
"""
import os
import re
import time

from projects.chatbot.providers.base import ChatContext, ChatProvider, ProfileSection

# 各頁面在分數相同時優先採用的段落（只做同分排序，不會讓沒命中的段落被選中）
PAGE_PREFERRED_SECTION = {
    "home": "基本介紹",
    "about": "學習與經歷",
    "contact": "聯絡方式",
}

PAGE_GREETING = {
    "home": "你好！我可以介紹這個網站和作者，也可以聊聊做過的專案。",
    "about": "你好！想多了解作者的背景、技能或經歷，都可以問我。",
    "contact": "你好！想聯絡作者的話，我可以告訴你方式；也可以直接用本頁的表單留言。",
}

GREETING_WORDS = ("你好", "您好", "哈囉", "嗨", "早安", "午安", "晚安", "hello", "hi", "hey")
THANKS_WORDS = ("謝謝", "感謝", "thanks", "thank you")

# 第二個段落分數要達到第一名的這個比例，才會一起回答
SECOND_SECTION_RATIO = 0.6
MAX_SECTIONS_IN_REPLY = 2


def _contains(text: str, keyword: str) -> bool:
    """中文用子字串比對；英文用單字邊界，避免 hi 命中 this。"""
    if keyword.isascii():
        pattern = r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])"
        return re.search(pattern, text) is not None
    return keyword in text


class MockProvider(ChatProvider):
    name = "mock"

    def __init__(self, delay=None):
        if delay is None:
            delay = float(os.environ.get("CHATBOT_MOCK_DELAY", "0.3"))
        self._delay = max(0.0, delay)

    def generate(self, message: str, context: ChatContext) -> str:
        if self._delay:
            time.sleep(self._delay)  # 模擬真實 AI 的等待感

        text = message.lower()
        matched = self._match_sections(text, context)

        if matched:
            return self._compose(matched)
        if self._contains_any(text, GREETING_WORDS):
            return PAGE_GREETING.get(context.page, PAGE_GREETING["home"])
        if self._contains_any(text, THANKS_WORDS):
            return "不客氣！還有想知道的，隨時問我。"
        return self._no_data_reply(context)

    # -- 比對 ------------------------------------------------------------

    @staticmethod
    def _contains_any(text, words):
        return any(_contains(text, w) for w in words)

    @staticmethod
    def _score(text: str, section: ProfileSection) -> int:
        """命中的關鍵字越長分數越高；標題本身也算一個關鍵字。"""
        terms = {section.title.lower(), *(k.lower() for k in section.keywords)}
        return sum(len(t) for t in terms if t and _contains(text, t))

    def _match_sections(self, text, context):
        preferred = PAGE_PREFERRED_SECTION.get(context.page)
        ranked = []
        for index, section in enumerate(context.profile.sections):
            score = self._score(text, section)
            if score > 0:
                tie_break = 0 if section.title == preferred else 1
                ranked.append((-score, tie_break, index, section))
        ranked.sort(key=lambda item: item[:3])
        if not ranked:
            return []

        top_score = -ranked[0][0]
        picked = [ranked[0][3]]
        for neg_score, _, _, section in ranked[1:MAX_SECTIONS_IN_REPLY]:
            if -neg_score >= top_score * SECOND_SECTION_RATIO:
                picked.append(section)
        return picked

    # -- 組合回覆 --------------------------------------------------------

    @staticmethod
    def _compose(sections) -> str:
        parts = []
        for section in sections:
            if section.body:
                parts.append(section.body if len(sections) == 1 else f"{section.title}\n{section.body}")
            else:
                parts.append(f"關於「{section.title}」，我目前還沒有公開的資料。")
        return "\n\n".join(parts)

    @staticmethod
    def _no_data_reply(context: ChatContext) -> str:
        topics = [s.title for s in context.profile.sections if s.body]
        reply = "這方面我沒有資料。"
        if topics:
            reply += "你可以問我：" + "、".join(topics) + "。"
        if context.page == "contact":
            reply += "也可以直接用本頁的表單留言給作者。"
        return reply
