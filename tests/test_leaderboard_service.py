# -*- coding: utf-8 -*-
"""Unit tests for LeaderboardService and StreamParser.

Kiểm tra:
1. StreamParser: phân tách module và stream_key chuẩn xác (không fallback mù quáng sang m1_top2).
2. Hỗ trợ combo3 và các stream khác.
3. LeaderboardService:
   - Cách ly Reserve (Reserve models có numbers=[], status="RESERVE", signal_fresh=False).
   - Kiểm tra signal ngày hôm nay (chống leak signal cũ hôm qua).
   - Root isolation scenario: Active nhận signal thật, Reserve cùng stream KHÔNG nhận.
   - Combo 3 Triplet signal: parse vé triplet "XX-YY-ZZ" cho combo3.
   - Midnight crossing: vô hiệu hóa cache khi đổi ngày (trước vs sau 00:00).
   - Tách bạch PnL: giữ nguyên holdout net_pnl, sandbox_pnl riêng, pnl_vnd và pnl_basis.
   - Payout multiplier và mode: kiểm tra offline x70 vs online x99, lỗi có kiểm soát khi cost <= 0 hoặc sai mode.
   - Shared resolver & quarantine config đồng bộ.
"""

import json
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch

from src.utils.stream_parser import (
    extract_stream_key,
    split_module_and_stream,
    is_combo_stream,
    is_3d_stream,
)
from src.services.leaderboard_service import (
    LeaderboardService,
    INITIAL_BANKROLL_VND,
    VN_TZ,
)


class TestStreamParser(unittest.TestCase):
    """Kiểm tra parser stream key."""

    def test_extract_stream_key_m4_top2(self):
        assert extract_stream_key("MB_m4_top2_win_0_3cd1899") == "m4_top2"
        assert extract_stream_key("m4_top2_model") == "m4_top2"

    def test_extract_stream_key_combo3(self):
        assert extract_stream_key("MB_m1_combo3_best_001") == "m1_combo3"
        assert extract_stream_key("m2_combo3_xgb") == "m2_combo3"
        assert extract_stream_key("MB_combo3_ensemble") == "combo3"

    def test_extract_stream_key_special_models(self):
        assert extract_stream_key("MB_a_allocator_v2") == "a_allocator"
        assert extract_stream_key("a_allocator") == "a_allocator"
        assert extract_stream_key("MB_m8_consensus") == "m8_consensus"
        assert extract_stream_key("m8_consensus") == "m8_consensus"

    def test_extract_stream_key_unknown(self):
        assert extract_stream_key("random_unknown_test_model") == "unknown"

    def test_split_module_and_stream(self):
        mod, stream = split_module_and_stream("m4_top2")
        assert mod == "m4"
        assert stream == "top2"

        mod, stream = split_module_and_stream("m1_combo3")
        assert mod == "m1"
        assert stream == "combo3"

        mod, stream = split_module_and_stream("allocator")
        assert mod == "allocator"
        assert stream == "allocator"

    def test_stream_classifiers(self):
        assert is_combo_stream("m1_combo2") is True
        assert is_combo_stream("m2_combo3") is True
        assert is_combo_stream("combo3") is True
        assert is_combo_stream("m1_match2") is False
        assert is_combo_stream("m4_top2") is False

        assert is_3d_stream("top3") is True
        assert is_3d_stream("match3") is True
        assert is_3d_stream("combo3") is False
        assert is_3d_stream("m1_combo3") is False
        assert is_3d_stream("m1_combo2") is False
        assert is_3d_stream("top2") is False


class TestLeaderboardServiceConstants(unittest.TestCase):
    """Kiểm tra các hằng số chuẩn hóa ngân sách và payout."""

    def test_initial_bankroll_10m(self):
        assert INITIAL_BANKROLL_VND == 10_000_000.0

    def test_payout_multipliers_contract(self):
        service = LeaderboardService()
        # Offline mode
        mult_top2_off, mode_off = service._resolve_payout_multiplier("top2", mode="offline")
        assert mult_top2_off == 70.0
        assert mode_off == "OFFLINE"

        mult_cb2_off, _ = service._resolve_payout_multiplier("combo2", mode="offline")
        assert mult_cb2_off == 10.0

        mult_cb3_off, _ = service._resolve_payout_multiplier("combo3", mode="offline")
        assert mult_cb3_off == 40.0

        mult_m2_off, _ = service._resolve_payout_multiplier("match2", mode="offline")
        assert mult_m2_off == round(400.0 / 115.0, 2)

        # Online mode
        mult_top2_on, mode_on = service._resolve_payout_multiplier("top2", mode="online")
        assert mult_top2_on == 99.0
        assert mode_on == "ONLINE"

        mult_cb2_on, _ = service._resolve_payout_multiplier("combo2", mode="online")
        assert mult_cb2_on == 17.0

        mult_cb3_on, _ = service._resolve_payout_multiplier("combo3", mode="online")
        assert mult_cb3_on == 74.0

    def test_payout_error_handling(self):
        service = LeaderboardService()
        # Invalid mode
        with self.assertRaises(ValueError):
            service._resolve_payout_multiplier("top2", mode="unsupported_mode")

        # Missing region
        with self.assertRaises(ValueError):
            service._resolve_payout_multiplier("top2", region="UNKNOWN_REGION", mode="offline")

        # Cost <= 0
        mock_cfg = {"offline": {"MB": {"top2_cost": 0.0, "top2_payout": 700.0}}}
        with patch.object(service, "_load_json_file", return_value=mock_cfg):
            with self.assertRaises(ValueError):
                service._resolve_payout_multiplier("top2", region="MB", mode="offline")


MOCK_PAYOUT_CONFIG = {
    "offline": {
        "MB": {
            "top2_cost": 10.0, "top2_payout": 700.0,
            "top3_cost": 10.0, "top3_payout": 4000.0,
            "match2_cost": 115.0, "match2_payout": 400.0,
            "match3_cost": 115.0, "match3_payout": 2000.0,
            "combo2_cost": 50.0, "combo2_payout": 500.0,
            "combo3_cost": 50.0, "combo3_payout": 2000.0,
        }
    },
    "online": {
        "MB": {
            "top2_cost": 10.0, "top2_payout": 990.0,
            "top3_cost": 10.0, "top3_payout": 9700.0,
            "match2_cost": 135.0, "match2_payout": 495.0,
            "match3_cost": 115.0, "match3_payout": 4850.0,
            "combo2_cost": 50.0, "combo2_payout": 850.0,
            "combo3_cost": 50.0, "combo3_payout": 3700.0,
        }
    }
}

def _make_loader(mock_holdout, trade_champions=None):
    def _mock_load(path):
        if "holdout" in path:
            return mock_holdout
        if "payout" in path:
            return MOCK_PAYOUT_CONFIG
        if "trade_champions" in path:
            return trade_champions or {}
        return None
    return _mock_load


class TestLeaderboardServiceLogic(unittest.TestCase):
    """Kiểm tra logic xử lý của LeaderboardService."""

    def test_reserve_lockdown_and_include_toggle(self):
        """Mô hình Reserve phải bị cách ly hoàn toàn, và include_reserve lọc chính xác."""
        service = LeaderboardService()
        mock_holdout = {
            "champions": [
                {
                    "name": "MB_m1_match2_active_01",
                    "stream": "m1_match2",
                    "net_pnl": 500_000.0,
                    "max_drawdown": 1_000_000.0,
                    "win_rate": 55.0,
                },
                {
                    "name": "MB_m1_match2_reserve_01",
                    "stream": "m1_match2",
                    "net_pnl": 200_000.0,
                    "max_drawdown": 800_000.0,
                    "win_rate": 50.0,
                }
            ]
        }

        with patch.object(service, "_load_json_file", side_effect=_make_loader(mock_holdout)):
            with patch.object(service.registry, "select_champion_path") as mock_select:
                mock_select.side_effect = lambda mod, st, **kwargs: (
                    "models_champion/MB_m1_match2_active_01.json" if mod == "m1" and st == "match2" else None
                )
                with patch("src.data.database.SessionLocal") as mock_session_cls:
                    mock_db = MagicMock()
                    mock_session_cls.return_value = mock_db
                    mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

                    # 1. include_reserve = False
                    data_active_only = service.get_leaderboard_data(include_reserve=False)
                    champs_active = data_active_only["champions"]
                    assert len(champs_active) == 1
                    assert champs_active[0]["name"] == "MB_m1_match2_active_01"
                    assert champs_active[0]["is_active_stream_champion"] is True
                    assert champs_active[0]["bankroll_base_vnd"] == 10_000_000.0
                    assert champs_active[0]["max_drawdown_pct"] == 10.0

                    # 2. include_reserve = True
                    data_all = service.get_leaderboard_data(include_reserve=True)
                    champs_all = data_all["champions"]
                    assert len(champs_all) == 2

                    reserve_c = next(c for c in champs_all if c["name"] == "MB_m1_match2_reserve_01")
                    assert reserve_c["is_active_stream_champion"] is False
                    assert reserve_c["lifecycle_state"] == "RESERVE"
                    assert reserve_c["today_status"] == "RESERVE"
                    assert reserve_c["numbers"] == []
                    assert reserve_c["signal_fresh"] is False

    def test_stale_signal_lockout(self):
        """Active Champion nhưng nếu chưa có signal hôm nay thì numbers=[] và signal_fresh=False."""
        service = LeaderboardService()
        mock_holdout = {
            "champions": [
                {
                    "name": "MB_m1_match2_active_01",
                    "stream": "m1_match2",
                    "net_pnl": 500_000.0,
                    "max_drawdown": 500_000.0,
                    "win_rate": 55.0,
                }
            ]
        }

        with patch.object(service, "_load_json_file", side_effect=_make_loader(mock_holdout)):
            with patch.object(service.registry, "select_champion_path", return_value="models_champion/MB_m1_match2_active_01.json"):
                with patch("src.data.database.SessionLocal") as mock_session_cls:
                    mock_db = MagicMock()
                    mock_session_cls.return_value = mock_db
                    mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

                    data = service.get_leaderboard_data(include_reserve=False)
                    champ = data["champions"][0]
                    assert champ["is_active_stream_champion"] is True
                    assert champ["today_status"] == "WAITING"
                    assert champ["numbers"] == []
                    assert champ["signal_fresh"] is False

    def test_root_isolation_active_receives_signal_reserve_does_not(self):
        """TÌNH HUỐNG GỐC: Active nhận signal thật từ DB, Reserve cùng stream KHÔNG nhận signal."""
        service = LeaderboardService()
        mock_holdout = {
            "champions": [
                {
                    "name": "MB_m1_match2_active_01",
                    "stream": "m1_match2",
                    "net_pnl": 800_000.0,
                    "max_drawdown": 400_000.0,
                    "win_rate": 60.0,
                },
                {
                    "name": "MB_m1_match2_reserve_01",
                    "stream": "m1_match2",
                    "net_pnl": 300_000.0,
                    "max_drawdown": 600_000.0,
                    "win_rate": 48.0,
                }
            ]
        }

        # Giả lập signal hôm nay trong DB cho luồng m1_match2
        today_str = datetime.now(VN_TZ).strftime("%Y-%m-%d")
        mock_signal = MagicMock()
        mock_signal.model_name = "m1_match2"
        mock_signal.date = today_str
        mock_signal.status = "PENDING"
        mock_signal.predicted_numbers = json.dumps(["18", "81"])

        with patch.object(service, "_load_json_file", side_effect=_make_loader(mock_holdout)):
            with patch.object(service.registry, "select_champion_path") as mock_select:
                mock_select.side_effect = lambda mod, st, **kwargs: (
                    "models_champion/MB_m1_match2_active_01.json" if mod == "m1" and st == "match2" else None
                )
                with patch("src.data.database.SessionLocal") as mock_session_cls:
                    mock_db = MagicMock()
                    mock_session_cls.return_value = mock_db
                    mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [mock_signal]

                    data = service.get_leaderboard_data(include_reserve=True, force_refresh=True)
                    champs = data["champions"]

                    active = next(c for c in champs if c["name"] == "MB_m1_match2_active_01")
                    reserve = next(c for c in champs if c["name"] == "MB_m1_match2_reserve_01")

                    # Active PHẢI nhận signal đầy đủ
                    assert active["is_active_stream_champion"] is True
                    assert active["lifecycle_state"] == "ACTIVE"
                    assert active["today_status"] == "TRADE"
                    assert active["numbers"] == ["18", "81"]
                    assert active["signal_fresh"] is True

                    # Reserve cùng stream TUYỆT ĐỐI KHÔNG nhận signal
                    assert reserve["is_active_stream_champion"] is False
                    assert reserve["lifecycle_state"] == "RESERVE"
                    assert reserve["today_status"] == "RESERVE"
                    assert reserve["numbers"] == []
                    assert reserve["signal_fresh"] is False

    def test_combo3_triplet_signal_pipeline(self):
        """Combo3: Signal Triplet [01, 23, 45] được parse thành vé combo '01-23-45'."""
        service = LeaderboardService()
        mock_holdout = {
            "champions": [
                {
                    "name": "MB_m1_combo3_active",
                    "stream": "m1_combo3",
                    "net_pnl": 1_200_000.0,
                    "max_drawdown": 600_000.0,
                    "win_rate": 35.0,
                }
            ]
        }

        today_str = datetime.now(VN_TZ).strftime("%Y-%m-%d")
        mock_sig = MagicMock()
        mock_sig.model_name = "m1_combo3"
        mock_sig.date = today_str
        mock_sig.status = "PENDING"
        mock_sig.predicted_numbers = json.dumps([{"stream": "cb3", "numbers": ["01", "23", "45"]}])

        with patch.object(service, "_load_json_file", side_effect=_make_loader(mock_holdout)):
            with patch.object(service.registry, "select_champion_path", return_value="models_champion/MB_m1_combo3_active.json"):
                with patch("src.data.database.SessionLocal") as mock_session_cls:
                    mock_db = MagicMock()
                    mock_session_cls.return_value = mock_db
                    mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [mock_sig]

                    data = service.get_leaderboard_data(include_reserve=False, force_refresh=True)
                    champ = data["champions"][0]

                    assert champ["is_active_stream_champion"] is True
                    assert champ["today_status"] == "TRADE"
                    assert champ["numbers"] == ["01-23-45"]
                    assert champ["signal_fresh"] is True

    def test_midnight_crossing_cache_invalidation(self):
        """Freshness: qua thời điểm đổi ngày (00:00), cache cũ phải bị vô hiệu hóa ngay lập tức."""
        service = LeaderboardService(cache_ttl_sec=300.0)  # TTL dài 5 phút
        mock_holdout = {
            "champions": [
                {
                    "name": "MB_m1_match2_active_01",
                    "stream": "m1_match2",
                    "net_pnl": 500_000.0,
                    "max_drawdown": 500_000.0,
                    "win_rate": 55.0,
                }
            ]
        }

        day1_dt = datetime(2026, 10, 10, 23, 59, 59, tzinfo=VN_TZ)
        day2_dt = datetime(2026, 10, 11, 0, 0, 1, tzinfo=VN_TZ)

        with patch.object(service, "_load_json_file", side_effect=_make_loader(mock_holdout)):
            with patch.object(service.registry, "select_champion_path", return_value="models_champion/MB_m1_match2_active_01.json"):
                with patch("src.data.database.SessionLocal") as mock_session_cls:
                    mock_db = MagicMock()
                    mock_session_cls.return_value = mock_db
                    mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

                    # 1. Request lúc 23:59:59 Ngày 10
                    with patch("src.services.leaderboard_service.datetime") as mock_dt:
                        mock_dt.now.return_value = day1_dt
                        res_day1 = service.get_leaderboard_data(force_refresh=False)
                        assert res_day1["today_date"] == "2026-10-10"

                    # 2. Request lúc 00:00:01 Ngày 11 (không force_refresh, trong vòng TTL 2 giây)
                    with patch("src.services.leaderboard_service.datetime") as mock_dt:
                        mock_dt.now.return_value = day2_dt
                        res_day2 = service.get_leaderboard_data(force_refresh=False)
                        # Cache ngày cũ phải bị vô hiệu hóa, trả về ngày mới 2026-10-11
                        assert res_day2["today_date"] == "2026-10-11"

    def test_pnl_and_basis_separation(self):
        """PnL: giữ nguyên net_pnl Holdout; sandbox_pnl ở field riêng; pnl_vnd và pnl_basis chuẩn xác."""
        service = LeaderboardService()

        # Trường hợp 1: Có Audit Sandbox PnL
        champ_audited = {
            "name": "MB_m1_match2_audited",
            "net_pnl": 1_000_000.0,  # Holdout 10Y
            "audit": {"audited_pnl": 250_000.0}  # Sandbox 90D
        }
        with patch("src.services.leaderboard_service.resolve_sandbox_pnl", return_value=250_000.0):
            holdout_pnl, sandbox_pnl, pnl_vnd, basis = service._resolve_pnl(champ_audited)
            assert holdout_pnl == 1_000_000.0
            assert sandbox_pnl == 250_000.0
            assert pnl_vnd == 250_000.0
            assert basis == "SANDBOX_90D"

        # Trường hợp 2: Không có Audit Sandbox PnL, chỉ có Holdout
        champ_holdout_only = {
            "name": "MB_m1_match2_holdout_only",
            "net_pnl": 750_000.0
        }
        with patch("src.services.leaderboard_service.resolve_sandbox_pnl", return_value=None):
            holdout_pnl, sandbox_pnl, pnl_vnd, basis = service._resolve_pnl(champ_holdout_only)
            assert holdout_pnl == 750_000.0
            assert sandbox_pnl is None
            assert pnl_vnd == 750_000.0
            assert basis == "HOLDOUT_10Y"

    def test_quarantine_config_and_shared_resolver(self):
        """Quarantine: Model bị cách ly phải bị loại khỏi Active selection."""
        service = LeaderboardService()
        mock_cfg = {
            "quarantined": ["MB_m1_match2_bad_model"],
            "selected_models": ["m1_match2"]
        }
        with patch.object(service, "_load_json_file", return_value=mock_cfg):
            quarantined, selected = service._get_quarantined_and_selected()
            assert "MB_m1_match2_bad_model" in quarantined
            assert "m1_match2" in selected

    def test_evening_target_date_signal_pickup(self):
        """Buổi tối sau quay: Signal lưu ở target_date (ngày mai) phải được nạp và hiển thị số trade."""
        service = LeaderboardService()
        mock_holdout = {
            "champions": [
                {
                    "name": "MB_m1_match2_active_01",
                    "stream": "m1_match2",
                    "net_pnl": 500_000.0,
                    "max_drawdown": 500_000.0,
                    "win_rate": 55.0,
                }
            ]
        }

        # Hôm nay 13/10, target phiên tiếp theo là 14/10
        tomorrow_str = "2026-10-14"
        mock_sig = MagicMock()
        mock_sig.model_name = "m1_match2"
        mock_sig.date = tomorrow_str
        mock_sig.status = "PENDING"
        mock_sig.predicted_numbers = json.dumps(["14", "41"])

        with patch.object(service, "_load_json_file", side_effect=_make_loader(mock_holdout)):
            with patch.object(service.registry, "select_champion_path", return_value="models_champion/MB_m1_match2_active_01.json"):
                with patch("src.pipeline.feature_building._resolve_target_date", return_value=tomorrow_str):
                    with patch("src.data.database.SessionLocal") as mock_session_cls:
                        mock_db = MagicMock()
                        mock_session_cls.return_value = mock_db
                        mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = [mock_sig]

                        data = service.get_leaderboard_data(include_reserve=False, force_refresh=True)
                        champ = data["champions"][0]

                        # Phải nhận đúng signal ngày mai, không bị kẹt ở WAITING
                        assert champ["is_active_stream_champion"] is True
                        assert champ["today_status"] == "TRADE"
                        assert champ["numbers"] == ["14", "41"]
                        assert champ["signal_fresh"] is True
                        assert data["target_date"] == tomorrow_str


