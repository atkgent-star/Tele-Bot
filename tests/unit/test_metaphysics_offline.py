import json
import os
import subprocess
from src.strategy.vltk.bz_time_engine import BaziTimeEngine
from src.strategy.vltk.qm_time_engine import QimenTimeEngine

def test_bazi_time_engine_dict_input():
    # Test với input dạng dictionary (Tiếng Việt)
    bazi_data = {
        "day": {"stem": "Đinh", "branch": "Hợi"},
        "hour": {"stem": "Bính", "branch": "Ngọ"}
    }
    res = BaziTimeEngine.generate_signals(bazi_data)
    assert res["engine"] == "BZ-Time"
    assert "signals" in res
    assert len(res["signals"]) > 0
    # Đinh = Hỏa, Bính = Hỏa, Hợi = Thủy, Ngọ = Hỏa. Tất cả đều phải có tín hiệu Hà Đồ tương ứng
    assert "27" in res["signals"] or "72" in res["signals"] # Hỏa
    assert "16" in res["signals"] or "61" in res["signals"] # Thủy

def test_bazi_time_engine_chinese_string_input():
    # Test với input dạng string chữ Hán thô (Giáp Tý, Ất Sửu...)
    bazi_data = {
        "day": "癸卯",  # Quý (Thủy) Mão (Mộc)
        "hour": "甲辰"  # Giáp (Mộc) Thìn (Thổ)
    }
    res = BaziTimeEngine.generate_signals(bazi_data)
    assert res["engine"] == "BZ-Time"
    assert len(res["signals"]) > 0
    # Quý = Thủy, Mão = Mộc, Giáp = Mộc, Thìn = Thổ
    # Check tín hiệu Mộc (03, 30, 08, 80...)
    assert "03" in res["signals"] or "30" in res["signals"]
    # Check tín hiệu Thủy (01, 10, 06, 60...)
    assert "01" in res["signals"] or "10" in res["signals"]

def test_bazi_time_engine_empty_input():
    # Test trường hợp rỗng
    res = BaziTimeEngine.generate_signals(None)
    assert res["signals"] == []
    
    res = BaziTimeEngine.generate_signals({})
    assert res["signals"] == []

def test_qimen_time_engine_vietnamese_input():
    # Test Qimen với tiếng Việt
    qimen_data = {
        "zhiShi": "Hưu Môn",
        "zhiFu": "Thiên Bồng"
    }
    res = QimenTimeEngine.generate_signals(qimen_data)
    assert res["engine"] == "QM-Time"
    # Hưu = 1, Bồng = 1. Kết hợp 1 và 1 thành 11
    assert "11" in res["signals"]

def test_qimen_time_engine_chinese_input():
    # Test Qimen với chữ Hán thô
    qimen_data = {
        "zhiShiMen": "生门", # Sinh = 8
        "zhiFuXing": "天芮"   # Nhuế = 2
    }
    res = QimenTimeEngine.generate_signals(qimen_data)
    assert res["engine"] == "QM-Time"
    # Sinh = 8, Nhuế = 2. Kết hợp 8 và 2 -> 82, 28
    assert "82" in res["signals"]
    assert "28" in res["signals"]

def test_qimen_time_engine_empty_input():
    res = QimenTimeEngine.generate_signals(None)
    assert res["signals"] == []
    
    res = QimenTimeEngine.generate_signals({})
    assert res["signals"] == []
