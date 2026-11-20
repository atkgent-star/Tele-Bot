import pytest
import json
from src.strategy.vltk.numerology_engine import NumerologyEngine
from src.strategy.vltk.wuxing_engine import WuxingEngine
from src.strategy.vltk.luoshu_engine import LuoshuEngine
from src.strategy.vltk.meihua_engine import MeihuaEngine
from src.strategy.vltk.iching_engine import IchingEngine

def test_all_five_engines_produce_valid_signals():
    special_prize = "82934" # 5 digit special prize
    engines = [
        NumerologyEngine,
        WuxingEngine,
        LuoshuEngine,
        MeihuaEngine,
        IchingEngine
    ]
    
    for engine_cls in engines:
        res = engine_cls.generate_signals(special_prize)
        assert "engine" in res
        assert "variant" in res
        assert "signals" in res
        assert isinstance(res["signals"], dict)
        assert len(res["signals"]) > 0

def test_generate_daily_vltk_function_structure():
    # Will import from src.scripts.generate_daily_vltk once created
    from src.scripts.generate_daily_vltk import generate_daily_vltk_signals
    
    signals = generate_daily_vltk_signals("2026-11-08", "82934", region="MB")
    assert len(signals) == 5
    for s in signals:
        assert s["date"] == "2026-11-08"
        assert s["region"] == "MB"
        assert s["engine"] in ["NUM", "WX", "LS", "MH", "IC"]
        assert isinstance(s["signals"], dict)

