# -*- coding: utf-8 -*-
"""
Tests for Ingest Guard (P0.3): sequence_scraper.py and database.py data integrity validation.
"""

import json
import os
import tempfile
from unittest.mock import patch, MagicMock
import pytest

from src.data.database import save_daily_draw, DailyDraw, DataIntegrityError
from src.data.prize_contract import PrizeContract


def test_save_daily_draw_rejects_incomplete_draw_mb():
    """Kiểm tra: save_daily_draw từ chối upsert ngày MB nếu thiếu giải hoặc sai độ dài."""
    incomplete_results = {
        "DB": ["76406"],
        # Thiếu G1, G2, G3...
        "G7": ["09", "15"]
    }

    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = None

    with patch("src.data.database.SessionLocal", return_value=mock_db), \
         patch("src.data.database.logger") as mock_logger:
        
        save_daily_draw("2026-09-23", incomplete_results, region_code="MB")

        # Phải rollback hoặc không commit
        assert not mock_db.commit.called, "Must NOT commit incomplete MB draw"


def test_save_daily_draw_does_not_overwrite_good_record_with_bad_data():
    """Kiểm tra: Nếu DB đã có bản ghi tốt, không được ghi đè bằng dữ liệu lỗi."""
    bad_results = {
        "DB": ["1234"],  # Sai độ dài (4 số)
        "G1": ["56789"]
    }

    existing_good_draw = DailyDraw(
        date="2026-09-23",
        special_prize="76406",
        first_prize="15822",
        all_prizes=json.dumps({"DB": ["76406"], "G1": ["15822"]})
    )

    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = existing_good_draw

    with patch("src.data.database.SessionLocal", return_value=mock_db):
        save_daily_draw("2026-09-23", bad_results, region_code="MB")

        # Không được commit sửa đổi đè lên existing_good_draw
        assert not mock_db.commit.called
        assert existing_good_draw.special_prize == "76406"


def test_save_daily_draw_commits_clean_prizes_when_complete():
    """Kiểm tra: Khi kết quả đầy đủ 27 giải, save_daily_draw ghi dữ liệu đã chuẩn hóa vào DB."""
    clean_27_results = {
        "DB": ["76406", "0", "3"],  # Dính token phụ
        "G1": ["15822"],
        "G2": ["23415", "67890"],
        "G3": ["11111", "22222", "33333", "44444", "55555", "66666"],
        "G4": ["1234", "5678", "9012", "3456"],
        "G5": ["1111", "2222", "3333", "4444", "5555", "6666"],
        "G6": ["123", "456", "789"],
        "G7": ["09", "15", "74", "83"],
    }

    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = None

    with patch("src.data.database.SessionLocal", return_value=mock_db), \
         patch("src.data.feature_cache.FeatureCacheManager"):
        
        save_daily_draw("2026-09-23", clean_27_results, region_code="MB", invalidate_cache=False)

        assert mock_db.commit.called, "Must commit clean complete MB draw"
        added_draw = mock_db.add.call_args[0][0]
        # DB giải chỉ chứa 1 số "76406", token rác 0, 3 đã bị lọc bỏ
        assert added_draw.special_prize == "76406"
        prizes_dict = added_draw.get_all_prizes()
        assert len(prizes_dict["DB"]) == 1
        assert prizes_dict["DB"][0] == "76406"
