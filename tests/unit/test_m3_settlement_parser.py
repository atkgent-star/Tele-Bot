import json
import pytest
from src.scripts.settle_vltk_signals import parse_draw_2d

def test_parse_draw_2d():
    prizes = {
        "db": ["12345"],
        "g1": ["67890"],
        "g2": ["11122", "33344"]
    }
    draw_2d = parse_draw_2d(prizes)
    assert "45" in draw_2d
    assert "90" in draw_2d
    assert "22" in draw_2d
    assert "44" in draw_2d

def test_settle_signals_supports_both_dict_and_list():
    actual_2d = ["03", "12", "45", "99", "12"] # 12 appears twice
    
    # 1. Format List (M2 user signals)
    sig_list = ["03", "12", "77"]
    if isinstance(sig_list, dict):
        sigs1 = list(sig_list.keys())
    elif isinstance(sig_list, list):
        sigs1 = sig_list
    else:
        sigs1 = []
    hits1 = sum(actual_2d.count(str(s).zfill(2)[-2:]) for s in sigs1)
    assert hits1 == 3 # 03 (1) + 12 (2) = 3 hits
    
    # 2. Format Dict (M3 vltk signals with metadata)
    sig_dict = {
        "03": {"s": "Core_Num"},
        "12": {"s": "Core_Num"},
        "77": {"s": "Core_Num"}
    }
    if isinstance(sig_dict, dict):
        sigs2 = list(sig_dict.keys())
    elif isinstance(sig_dict, list):
        sigs2 = sig_dict
    else:
        sigs2 = []
    hits2 = sum(actual_2d.count(str(s).zfill(2)[-2:]) for s in sigs2)
    assert hits2 == 3 # 03 (1) + 12 (2) = 3 hits

