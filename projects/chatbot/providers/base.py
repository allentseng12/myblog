"""Provider 層的共用型別與介面。

provider 只負責「想答案」：收到問題與上下文，回傳一段文字。
它不碰 HTTP，也不讀檔；資料由 service 準備好再傳進來。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class ProfileSection:
    """profile.txt 中的一個段落。"""

    title: str
    keywords: tuple
    body: str


@dataclass(frozen=True)
class ProfileData:
    """解析後的 profile.txt。guidelines 是「回答原則」，給之後的 LLM 使用。"""

    sections: tuple = ()
    guidelines: tuple = ()


@dataclass(frozen=True)
class ChatContext:
    """provider 回答時可以參考的所有資訊。"""

    page: str
    profile: ProfileData
    history: tuple = ()


class ChatProvider(ABC):
    name = "base"

    @abstractmethod
    def generate(self, message: str, context: ChatContext) -> str:
        """回傳答案文字。出錯時直接丟例外，由 service 統一處理。"""
