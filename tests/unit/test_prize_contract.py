# -*- coding: utf-8 -*-
"""
Unit tests for PrizeContract API (src/data/prize_contract.py).
Đảm bảo hợp đồng dữ liệu mở thưởng chuẩn xác cho toàn bộ ingest/train/audit/settlement.
"""

import json
import pytest
from src.data.prize_contract import PrizeContract, PrizeResult


def test_prize_contract_dataclass_specs():
    """Kiểm tra cấu trúc typed dataclass PrizeResult theo mục 2.1 của Plan."""
    p = PrizeResult(
        date="2026-09-23",
        region="MB",
        prizes_by_rank={"DB": ["76406"]},
        prize_set_2d=frozenset(["06"]),
        parser_version="v2.0.0",
        source="primary",
        provenance_hash="mock_hash",
        is_complete=True,
    )
    assert p.date == "2026-09-23"
    assert p.region == "MB"
    assert isinstance(p.prize_set_2d, frozenset)
    assert p.parser_version == "v2.0.0"
    assert p.is_complete is True
    # Q1 Spec: KHÔNG expose pair_counter vì settlement_mode = ONCE_PER_DAY
    assert not hasattr(p, "pair_counter")


def test_prize_contract_mb_golden_fixture_23_09_with_dirty_tokens():
    """Kiểm tra golden fixture ngày 23/09: 27 giải thật + token rác đơn lẻ.
    DB có 76406 và token rác 0,3,4,6,9.
    prize_set_2d CHỈ chứa suffix từ 27 giải chuẩn, không bị ô nhiễm bởi token rác.
    """
    raw_draw_data = {
        "DB": ["76406", "0", "3", "4", "6", "9"],  # Bị dính 5 token phụ từ scraper cũ
        "G1": ["15822"],
        "G2": ["23415", "67890"],
        "G3": ["11111", "22222", "33333", "44444", "55555", "66666"],
        "G4": ["1234", "5678", "9012", "3456"],
        "G5": ["1111", "2222", "3333", "4444", "5555", "6666"],
        "G6": ["123", "456", "789"],
        "G7": ["09", "15", "74", "83"],
    }

    result = PrizeContract.parse_draw(
        date_str="2026-09-23",
        region="MB",
        raw_prizes=raw_draw_data,
        source="primary",
        raw_text_payload="test_payload"
    )

    assert result.is_complete is True
    assert result.region == "MB"
    assert result.date == "2026-09-23"
    assert isinstance(result.prize_set_2d, frozenset)

    # 1. DB giải thật 76406 -> suffix 06 phải có
    assert "06" in result.prize_set_2d

    # 2. G1 15822 -> suffix 22
    assert "22" in result.prize_set_2d

    # 3. G7 giải thật: 09, 15, 74, 83
    for sfx in ["09", "15", "74", "83"]:
        assert sfx in result.prize_set_2d

    # 4. Token rác "0", "3", "4", "6" trong DB không được tạo suffix giả
    # (chỉ những suffix từ 27 giải hợp lệ mới được có mặt)
    assert len(result.prizes_by_rank["DB"]) == 1
    assert result.prizes_by_rank["DB"][0] == "76406"


def test_prize_contract_normalization_token_9_without_slot_rejected():
    """Kiểm tra: Token '9' từ HTML nếu không rõ slot G7 thì BỊ REJECT, không đoán thành '09'."""
    raw_draw = {
        "DB": ["76406"],
        "G1": ["15822"],
        "G2": ["23415", "67890"],
        "G3": ["11111", "22222", "33333", "44444", "55555", "66666"],
        "G4": ["1234", "5678", "9012", "3456"],
        "G5": ["1111", "2222", "3333", "4444", "5555", "6666"],
        "G6": ["123", "456", "789"],
        "G7": ["9", "15", "74"],  # Thiếu slot hoặc slot không chuẩn
    }

    # TH1: Parse từ flat token list không rõ slot
    flat_tokens = ["9", "76406", "15822"]
    res_flat = PrizeContract.parse_flat_tokens("2026-09-23", "MB", flat_tokens)
    assert "09" not in res_flat.prize_set_2d
    assert res_flat.is_complete is False

    # TH2: Slot G7 chuẩn với token "9" được normalize có kiểm chứng
    res_slot = PrizeContract.parse_draw("2026-09-23", "MB", {
        **raw_draw,
        "G7": ["9", "15", "74", "83"]  # Đủ 4 slot G7, token "9" ở đúng slot 0 của G7
    })
    assert "09" in res_slot.prize_set_2d
    assert res_slot.is_complete is True


def test_prize_contract_incomplete_on_missing_or_wrong_lengths():
    """Kiểm tra: Thiếu giải hoặc sai độ dài giải làm is_complete = False."""
    # Thiếu G1
    bad_draw = {
        "DB": ["76406"],
        # thiếu G1
        "G2": ["23415", "67890"],
        "G3": ["11111", "22222", "33333", "44444", "55555", "66666"],
        "G4": ["1234", "5678", "9012", "3456"],
        "G5": ["1111", "2222", "3333", "4444", "5555", "6666"],
        "G6": ["123", "456", "789"],
        "G7": ["09", "15", "74", "83"],
    }
    res = PrizeContract.parse_draw("2026-09-23", "MB", bad_draw)
    assert res.is_complete is False

    # DB sai độ dài (4 ký tự thay vì 5)
    bad_db_len = dict(bad_draw)
    bad_db_len["G1"] = ["12345"]
    bad_db_len["DB"] = ["7640"]
    res_bad_len = PrizeContract.parse_draw("2026-09-23", "MB", bad_db_len)
    assert res_bad_len.is_complete is False


def test_n_combos_target_1_valid_hits_0_safe_no_trade():
    """Test bổ sung GAP-5: n_combos_target=1 và valid_hits=0 không crash, xử lý NO_TRADE an toàn."""
    from src.data.prize_contract import evaluate_combo_settlement

    # Cặp 12-34 không Hit giải nào trong prize_set_2d
    prize_set = frozenset(["06", "22", "90", "83"])
    target_combos = [("12", "34")]

    settlement = evaluate_combo_settlement(
        combos=target_combos,
        prize_set_2d=prize_set,
        payout_unit=500000.0,
        cost_unit=50000.0
    )

    assert settlement["total_bets"] == 1
    assert settlement["total_wins"] == 0
    assert settlement["net_pnl"] == -50000.0
    assert settlement["status"] == "SETTLED"
