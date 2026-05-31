"""
Bot Registry - Nơi quản lý danh sách các Bot (Multi-Bot Architecture)
"""
from aiogram import Bot
from typing import Dict, Optional

class BotRegistry:
    """Quản lý các instance của aiogram.Bot dựa trên Token."""
    
    def __init__(self):
        self._bots: Dict[str, Bot] = {}

    def register(self, token: str) -> Bot:
        """Đăng ký một bot mới hoặc trả về bot đã tồn tại."""
        if token not in self._bots:
            self._bots[token] = Bot(token=token)
        return self._bots[token]

    def get_bot(self, token: str) -> Optional[Bot]:
        """Lấy instance của bot dựa trên token."""
        return self._bots.get(token)
