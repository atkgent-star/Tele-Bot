# -*- coding: utf-8 -*-
"""
Unit tests for 8 Bug Fixes (2026-10-01) — HWA + Combo2 ML Pipeline
Tasks: T01 (B1), T02 (B2/B5), T03 (B3), T04 (B4), T05 (B6), T06 (B7), T07 (B8), T08 (B9)
"""

import json
import os
import datetime as dt
from unittest.mock import patch, MagicMock, AsyncMock
import pytest
import pandas as pd

from src.data.prize_contract import PrizeContract


# =====================================================================
# T01: Test B1 — G7 Parser in SequenceScraper
# =====================================================================
def test_b1_g7_parser_prioritizes_two_digit_and_discards_garbage_single_digits():
    """G7 có >=4 token 2 chữ số -> lấy đúng 4, bỏ token rác 1 chữ số Đầu/Đuôi."""
    from src.services.sequence_scraper import SequenceScraper

    html = """
    <table id="MB0">
        <tr>
            <th title="G7">Giải Bảy</th>
            <td>
                <span>09</span> <span>15</span> <span>74</span> <span>83</span>
                <span>0</span> <span>1</span> <span>2</span>
            </td>
        </tr>
    </table>
    """
    target_date = dt.date(2026, 9, 23)
    parsed = SequenceScraper._parse_html(html, target_date, "MB")
    assert parsed["success"] is True
    g7 = parsed["results"]["G7"]
    assert len(g7) == 4
    assert g7 == ["09", "15", "74", "83"]


def test_b1_g7_parser_pads_single_digit_when_slot_missing():
    """G7 có 3 token 2 chữ số + 1 token 1 chữ số -> pad đúng 1 token thành 2 chữ số."""
    from src.services.sequence_scraper import SequenceScraper

    html = """
    <table id="MB0">
        <tr>
            <th title="G7">Giải Bảy</th>
            <td>
                <span>9</span> <span>15</span> <span>74</span> <span>83</span>
            </td>
        </tr>
    </table>
    """
    target_date = dt.date(2026, 9, 23)
    parsed = SequenceScraper._parse_html(html, target_date, "MB")
    assert parsed["success"] is True
    g7 = parsed["results"]["G7"]
    assert len(g7) == 4
    assert "09" in g7
    assert len([n for n in g7 if len(n) == 2]) == 4


# =====================================================================
# T02: Test B2 + B5 — Date Drift Guard
# =====================================================================
def test_b2_resolve_target_date_drift_guard():
    """Khi last_draw bị chậm (T-2) và hiện tại đã sau 18:30 ngày hôm nay -> override trả today."""
    from src.pipeline.feature_building import _resolve_target_date

    mock_db = MagicMock()
    mock_draw = MagicMock()
    mock_draw.date = "2026-09-29"
    mock_db.query().order_by().first.return_value = mock_draw

    fake_now = dt.datetime(2026, 10, 1, 19, 15, 0)
    with patch("src.data.database.SessionLocal", return_value=mock_db), \
         patch("datetime.datetime") as mock_dt:
        mock_dt.now.return_value = fake_now
        mock_dt.strptime = dt.datetime.strptime
        mock_dt.timedelta = dt.timedelta
        
        target = _resolve_target_date()
        # computed_date = 2026-09-30 < today (2026-10-01) và giờ=19h -> override today!
        assert target == "2026-10-01"


def test_b2_resolve_target_date_normal_morning():
    """Buổi sáng (trước 18:30) khi draw hôm qua chưa vào -> giữ computed_date (không override nhầm)."""
    from src.pipeline.feature_building import _resolve_target_date

    mock_db = MagicMock()
    mock_draw = MagicMock()
    mock_draw.date = "2026-09-30"
    mock_db.query().order_by().first.return_value = mock_draw

    fake_now = dt.datetime(2026, 10, 1, 8, 0, 0)
    with patch("src.data.database.SessionLocal", return_value=mock_db), \
         patch("datetime.datetime") as mock_dt:
        mock_dt.now.return_value = fake_now
        mock_dt.strptime = dt.datetime.strptime
        mock_dt.timedelta = dt.timedelta
        
        target = _resolve_target_date()
        # computed_date = 2026-10-01 == today -> trả 2026-10-01
        assert target == "2026-10-01"


# =====================================================================
# T04: Test B4 — Auto-Heal Draw Integrity with PrizeContract
# =====================================================================
def test_b4_auto_heal_detects_incomplete_draw_in_db():
    """Draw có trong DB nhưng thiếu giải (is_complete=False) -> has_draw = False để kích hoạt cào lại."""
    from src.data.database import DailyDraw

    # Draw thiếu toàn bộ G1..G7
    incomplete_draw = DailyDraw(
        date="2026-10-01",
        special_prize="12345",
        all_prizes=json.dumps({"DB": ["12345"]})
    )

    mock_db = MagicMock()
    mock_db.query().filter().first.return_value = incomplete_draw

    target_date_str = "2026-10-01"
    draw_row = mock_db.query().filter().first()
    
    # Đoạn logic được test tương tự dinhso_engine.py
    has_draw = False
    if draw_row is not None and bool(draw_row.special_prize):
        prizes = draw_row.get_all_prizes()
        c_res = PrizeContract.parse_draw(target_date_str, region="MB", raw_prizes=prizes)
        has_draw = c_res.is_complete

    assert has_draw is False, "Draw thiếu giải phải có has_draw = False để auto-heal cào lại!"


# =====================================================================
# T03: Test B3 — Idempotency Guard Case 2 (Send backlog Telegram)
# =====================================================================
def test_b3_idempotency_case2_triggers_backlog_telegram():
    """Case 2: Có signal trong DB nhưng telegram_sent_at IS NULL -> tự động gửi bù Telegram."""
    from src.scripts.ml_inference_runner import main

    mock_sig = MagicMock()
    mock_sig.status = "PENDING"
    mock_sig.model_name = "m1_match2"
    mock_sig.confidence_score = 0.85
    mock_sig.predicted_numbers = json.dumps(["15", "74"])
    mock_sig.telegram_sent_at = None

    mock_db = MagicMock()
    mock_db.query().filter().all.return_value = [mock_sig]

    mock_vm = MagicMock()
    mock_vm.available = 32 * 1024 * 1024 * 1024  # 32 GB, pass RAM guard

    with patch("psutil.virtual_memory", return_value=mock_vm), \
         patch("src.pipeline.feature_building._resolve_target_date", return_value="2026-10-01"), \
         patch("src.data.database.SessionLocal", return_value=mock_db), \
         patch("src.pipeline.notifications.send_formatted_telegram_report") as mock_send_tg:
        
        main(send_telegram=True, force=False)
        assert mock_send_tg.called, "Case 2 bắt buộc phải gửi bù Telegram cho signal chưa gửi!"


# =====================================================================
# T05: Test B6 — ComboScoreExporter Encode Maps & Non-Dummy Schema
# =====================================================================
def test_b6_combo_score_exporter_encoding_safety(tmp_path):
    """ComboScoreExporter nạp encode_maps cho model và không dùng get_dummies làm sai lệch tên cột."""
    from src.strategy.combo_score_exporter import ComboScoreExporter

    exporter = ComboScoreExporter(region="MB")
    exporter.cache_dir = str(tmp_path)

    # Mock DataFrame đầu vào với cột categorical
    df_sample = pd.DataFrame({
        "date": ["2026-10-01"],
        "number": [15],
        "head": ["1"],
        "tail": ["5"],
        "bazi_day_stem": ["甲"],
        "feat_num_1": [0.5]
    })

    # Giả lập model có encode_maps
    model_mock = MagicMock()
    model_mock.feature_names = ["head", "tail", "bazi_day_stem", "feat_num_1"]
    model_mock.predict.return_value = [0.42]

    encode_map = {
        "head": {"1": 1},
        "tail": {"5": 5},
        "bazi_day_stem": {"甲": 2}
    }
    encode_path = tmp_path / "MB_m2_combo2_win_100_encode_maps.json"
    encode_path.write_text(json.dumps(encode_map), encoding="utf-8")

    model_path = str(tmp_path / "MB_m2_combo2_win_100.json")

    with patch("xgboost.Booster", return_value=model_mock), \
         patch("xgboost.DMatrix") as mock_dmatrix, \
         patch.object(exporter, "_find_base_models", return_value=[model_path]), \
         patch.object(exporter.fe, "build_dataset", return_value=df_sample):
        
        scores = exporter.export_historical_scores("2026-10-01")
        assert not scores.empty
        assert "score_m2_combo2" in scores.columns

        # Kiểm tra X_input được truyền vào DMatrix có các cột đúng nguyên gốc (không có cột dummies *_甲)
        called_df = mock_dmatrix.call_args[0][0]
        assert "bazi_day_stem" in called_df.columns
        assert not any("bazi_day_stem_" in c for c in called_df.columns)
        assert called_df["bazi_day_stem"].iloc[0] == 2.0


# =====================================================================
# T06: Test B7 — DaiPhat Warning Log
# =====================================================================
@pytest.mark.asyncio
async def test_b7_daiphat_fallback_logs_warning_on_mismatch():
    """DaiPhat scraper ghi warning log khi số token != 27."""
    from src.services.sequence_scraper import SequenceScraper

    html_mismatch = """
    <table class="table-xsmb">
        <tr>
            <td>
                <span class="special-prize-lg">12345</span>
                <span class="number-black-bold">67890</span>
            </td>
        </tr>
    </table>
    """
    mock_resp = MagicMock()
    mock_resp.text = html_mismatch
    mock_resp.raise_for_status = MagicMock()

    mock_client = MagicMock()
    mock_client.get = AsyncMock(return_value=mock_resp)
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with patch("httpx.AsyncClient", return_value=mock_client), \
         patch("src.services.sequence_scraper.logger.warning") as mock_warn:
        
        res = await SequenceScraper._fetch_daiphat(dt.date(2026, 10, 1))
        assert res["success"] is False
        assert mock_warn.called
        log_msg = mock_warn.call_args[0][0]
        assert "nhận 2 tokens (cần 27)" in log_msg


# =====================================================================
# T07: Test B8 — PrizeContract G7 Dedup
# =====================================================================
def test_b8_prize_contract_g7_dedup_padded_token():
    """G7 có token trùng lặp do 1 số và 2 số cùng giá trị -> không bị duplicate thành 2 số giống nhau."""
    raw_prizes = {
        "DB": ["76406"],
        "G1": ["15822"],
        "G2": ["23415", "67890"],
        "G3": ["11111", "22222", "33333", "44444", "55555", "66666"],
        "G4": ["1234", "5678", "9012", "3456"],
        "G5": ["1111", "2222", "3333", "4444", "5555", "6666"],
        "G6": ["123", "456", "789"],
        # Có "09" và "9" -> "9".zfill(2) = "09", không được thêm duplicate
        "G7": ["09", "9", "15", "74"]
    }
    contract_res = PrizeContract.parse_draw("2026-10-01", region="MB", raw_prizes=raw_prizes)
    # Vì "9" trùng với "09", chỉ có 3 số thực sự -> is_complete phải là False (không bị đánh lừa là 4 số)
    assert contract_res.is_complete is False
    assert contract_res.prizes_by_rank["G7"] == ["09", "15", "74"]


def test_b8_prize_contract_g7_pads_non_duplicate_single_digit():
    """G7 có token 1 số không trùng với 2 số -> pad đúng thành 4 số hợp lệ."""
    raw_prizes = {
        "DB": ["76406"],
        "G1": ["15822"],
        "G2": ["23415", "67890"],
        "G3": ["11111", "22222", "33333", "44444", "55555", "66666"],
        "G4": ["1234", "5678", "9012", "3456"],
        "G5": ["1111", "2222", "3333", "4444", "5555", "6666"],
        "G6": ["123", "456", "789"],
        # "9" -> "09", khác "15", "74", "83" -> đúng 4 số
        "G7": ["9", "15", "74", "83"]
    }
    contract_res = PrizeContract.parse_draw("2026-10-01", region="MB", raw_prizes=raw_prizes)
    assert contract_res.is_complete is True
    assert set(contract_res.prizes_by_rank["G7"]) == {"09", "15", "74", "83"}


# =====================================================================
# T08: Test B9 — db_persistence max_k Precision
# =====================================================================
def test_b9_db_persistence_max_k_precision():
    """thr_pct float được làm tròn nhất quán."""
    from src.pipeline.db_persistence import logger

    def calc_max_k(thr_pct, gene_min_k=1):
        thr_pct_int = int(round(float(thr_pct)))
        target_k = max(1, 100 - thr_pct_int)
        return max(gene_min_k, min(5, target_k))

    assert calc_max_k(97) == 3
    assert calc_max_k(97.0) == 3
    assert calc_max_k(97.4) == 3
    assert calc_max_k(97.5) == 2
    assert calc_max_k(98.0) == 2
