import pytest
from telegram_bot.registry import BotRegistry
from aiogram import Bot

def test_bot_registry_singleton():
    """Kiểm tra xem BotRegistry có trả về cùng một instance Bot cho cùng 1 token không"""
    registry = BotRegistry()
    token = "123:ABC"
    
    bot1 = registry.register(token)
    bot2 = registry.register(token)
    
    assert isinstance(bot1, Bot)
    assert bot1 is bot2
    
def test_bot_registry_get_bot():
    """Kiểm tra get_bot"""
    registry = BotRegistry()
    token = "123:ABC"
    
    assert registry.get_bot(token) is None
    
    registry.register(token)
    assert registry.get_bot(token) is not None
