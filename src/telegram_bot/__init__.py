"""
Telegram Bot Module (Embeddable Core Foundation)
Tuân thủ kiến trúc Zero-Trust Security và Modular Monolith.
"""

__version__ = "1.1.0"
__author__ = "GrowMindset Architecture Team"

# Expose main APIs for Host App
from .setup import setup_telegram_module, start_telegram_workers
from .interface import HostAppInterface
from .schemas import UnifiedDTO
from .cache import InMemoryCacheBackend, CacheBackend

__all__ = [
    "setup_telegram_module",
    "start_telegram_workers",
    "HostAppInterface",
    "UnifiedDTO",
    "InMemoryCacheBackend",
    "CacheBackend",
]
