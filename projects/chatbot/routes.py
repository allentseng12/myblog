"""Routes 層：守門員。

只檢查 HTTP 輸入（格式、長度、頁面、頻率）並統一回傳格式，不寫任何答題邏輯。
"""
import logging
import threading
import time
from collections import defaultdict, deque

from flask import Blueprint, jsonify, request

from projects.chatbot.service import get_chat_service

logger = logging.getLogger(__name__)

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/api")

ALLOWED_PAGES = {"home", "about", "contact"}
ALLOWED_ROLES = {"user", "assistant"}
MAX_BODY_BYTES = 8 * 1024
MAX_MESSAGE_LEN = 300
MAX_HISTORY_ITEMS = 6
MAX_HISTORY_CONTENT_LEN = 600

# 簡單的記憶體頻率限制：每個來源 IP 在視窗內最多幾次。
# 只在單一程序內有效；若部署成多程序，之後可換成 Flask-Limiter 之類的方案。
RATE_LIMIT_MAX_REQUESTS = 20
RATE_LIMIT_WINDOW_SEC = 60
_PRUNE_THRESHOLD = 1000
_hits = defaultdict(deque)
_hits_lock = threading.Lock()


def _error(code: str, message: str, status: int):
    return jsonify(ok=False, error={"code": code, "message": message}), status


def _is_rate_limited(key: str) -> bool:
    now = time.monotonic()
    with _hits_lock:
        if len(_hits) > _PRUNE_THRESHOLD:
            stale = [k for k, q in _hits.items() if not q or now - q[-1] > RATE_LIMIT_WINDOW_SEC]
            for k in stale:
                del _hits[k]

        hits = _hits[key]
        while hits and now - hits[0] > RATE_LIMIT_WINDOW_SEC:
            hits.popleft()
        if len(hits) >= RATE_LIMIT_MAX_REQUESTS:
            return True
        hits.append(now)
        return False


def _clean_history(raw) -> list:
    """只保留格式正確的最近幾筆；壞資料直接丟掉，不報錯。"""
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw[-MAX_HISTORY_ITEMS:]:
        if not isinstance(item, dict):
            continue
        role, content = item.get("role"), item.get("content")
        if role in ALLOWED_ROLES and isinstance(content, str) and content.strip():
            cleaned.append({"role": role, "content": content.strip()[:MAX_HISTORY_CONTENT_LEN]})
    return cleaned


@chatbot_bp.route("/chat", methods=["POST"])
def chat():
    if _is_rate_limited(request.remote_addr or "unknown"):
        return _error("rate_limited", "訊息送得太快了，請稍後再試。", 429)

    if request.content_length and request.content_length > MAX_BODY_BYTES:
        return _error("payload_too_large", "送出的內容太大。", 413)

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("invalid_json", "請求格式不正確。", 400)

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        return _error("empty_message", "請輸入想問的內容。", 400)
    message = message.strip()
    if len(message) > MAX_MESSAGE_LEN:
        return _error("message_too_long", f"訊息請在 {MAX_MESSAGE_LEN} 字以內。", 400)

    page = payload.get("page", "home")
    if not isinstance(page, str) or page not in ALLOWED_PAGES:
        return _error("invalid_page", "不支援的頁面。", 400)

    history = _clean_history(payload.get("history"))

    try:
        reply = get_chat_service().reply(message=message, page=page, history=history)
    except Exception:
        logger.exception("聊天機器人服務初始化或執行失敗")
        return _error("server_error", "服務暫時無法使用，請稍後再試。", 500)

    return jsonify(ok=True, reply=reply.text, source=reply.source)
