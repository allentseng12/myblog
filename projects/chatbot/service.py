"""Service 層：負責流程。

讀取並快取 profile.txt → 組上下文 → 呼叫 provider → 處理失敗與輸出長度。
這一層不知道 provider 是 mock 還是真 LLM，也不碰 HTTP。
"""
import logging
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

from projects.chatbot.providers import create_provider
from projects.chatbot.providers.base import (
    ChatContext,
    ChatProvider,
    ProfileData,
    ProfileSection,
)

logger = logging.getLogger(__name__)

# projects/chatbot/service.py → 專案根目錄是上兩層
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PROFILE_PATH = REPO_ROOT / "profile.txt"

GUIDELINES_TITLE = "回答原則"
KEYWORD_PREFIXES = ("關鍵字：", "關鍵字:")
MAX_REPLY_LEN = 1200
FALLBACK_TEXT = "抱歉，我現在暫時無法回答，請稍後再試，或到 Contact 頁面留言給作者。"

HEADER_RE = re.compile(r"^【(.+?)】$")
KEYWORD_SPLIT_RE = re.compile(r"[,，、;；]+")
PLACEHOLDER_RE = re.compile(r"\[待填[^\]]*\]")
DANGLING_TAIL = "：:，, "


@dataclass(frozen=True)
class ChatReply:
    text: str
    source: str  # provider 名稱；出錯時為 "fallback"


def _clean_line(line: str):
    """移除 [待填：…] 占位文字；處理後沒有意義的行回傳 None。

    - 沒有占位文字：原樣保留。
    - 條列項目「- 名稱：[待填：…]」：只有一個占位且在行尾時，保留名稱。
    - 其他含占位文字的行（句子中間有空洞）：整行丟掉，避免產生破碎的句子。
    """
    placeholders = PLACEHOLDER_RE.findall(line)
    if not placeholders:
        return line

    is_list_item = line.startswith("- ")
    ends_with_placeholder = PLACEHOLDER_RE.search(line.rstrip("。. ")) is not None and \
        line.rstrip("。. ").endswith("]")
    if is_list_item and len(placeholders) == 1 and ends_with_placeholder:
        kept = PLACEHOLDER_RE.sub("", line).rstrip(DANGLING_TAIL + "。.").strip()
        return kept if kept and kept != "-" else None
    return None


def parse_profile(text: str) -> ProfileData:
    """把 profile.txt 解析成段落。

    格式：
      【標題】
      關鍵字：a, b, c
      內文…
    - 以 # 開頭的行是註解。
    - [待填：…] 的占位文字會被移除，訪客不會看到。
    - 標題為「回答原則」的段落不參與比對，內容放進 guidelines。
    """
    blocks = []  # [(title, [lines])]
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        header = HEADER_RE.match(line)
        if header:
            blocks.append((header.group(1).strip(), []))
        elif blocks:
            blocks[-1][1].append(line)

    sections, guidelines = [], []
    for title, lines in blocks:
        keywords, body = [], []
        for line in lines:
            prefix = next((p for p in KEYWORD_PREFIXES if line.startswith(p)), None)
            if prefix:
                keywords.extend(k.strip() for k in KEYWORD_SPLIT_RE.split(line[len(prefix):]) if k.strip())
                continue
            cleaned = _clean_line(line)
            if cleaned:
                body.append(cleaned)

        if title == GUIDELINES_TITLE:
            guidelines.extend(body)
        else:
            sections.append(ProfileSection(title=title, keywords=tuple(keywords), body="\n".join(body)))

    return ProfileData(sections=tuple(sections), guidelines=tuple(guidelines))


class ProfileStore:
    """讀取 profile.txt 並快取；檔案修改後（mtime 改變）會自動重新載入。"""

    def __init__(self, path):
        self._path = Path(path)
        self._lock = threading.Lock()
        self._mtime = None
        self._data = None

    def load(self) -> ProfileData:
        mtime = self._path.stat().st_mtime  # 檔案不存在會丟 FileNotFoundError
        with self._lock:
            if self._data is None or mtime != self._mtime:
                self._data = parse_profile(self._path.read_text(encoding="utf-8-sig"))
                self._mtime = mtime
            return self._data


class ChatService:
    def __init__(self, provider: ChatProvider, store: ProfileStore):
        self._provider = provider
        self._store = store

    def reply(self, message: str, page: str, history=None) -> ChatReply:
        try:
            context = ChatContext(
                page=page,
                profile=self._store.load(),
                history=tuple(history or ()),
            )
            text = (self._provider.generate(message, context) or "").strip()
            if not text:
                raise ValueError("provider 回傳空字串")
            return ChatReply(text=text[:MAX_REPLY_LEN], source=self._provider.name)
        except Exception:
            logger.exception("聊天機器人產生回覆失敗")
            return ChatReply(text=FALLBACK_TEXT, source="fallback")


_service = None
_service_lock = threading.Lock()


def get_chat_service() -> ChatService:
    """第一次呼叫時才建立，之後共用同一個實例。"""
    global _service
    if _service is None:
        with _service_lock:
            if _service is None:
                path = os.environ.get("CHATBOT_PROFILE_PATH") or DEFAULT_PROFILE_PATH
                _service = ChatService(create_provider(), ProfileStore(path))
    return _service


def reset_chat_service() -> None:
    """測試用：清掉已建立的實例。"""
    global _service
    with _service_lock:
        _service = None
