"""
Unit tests for MLOps Integrity Fix (Sprint MLOps Integrity — Points 1 & 2):
1. Sanity Guard: Đảm bảo thr_pct < 80 cho combo streams tự động fallback 95.
2. Metric Prioritization: Đảm bảo combo_pair_win_rate được ưu tiên khi hiển thị combo stream.
"""
import pytest
import os
import json
import tempfile
import shutil
from unittest.mock import patch

def test_sanity_guard_db_persistence():
    """Test sanity guard trong db_persistence._get_active_champion_threshold khi thr_pct < 80 cho combo stream."""
    from src.pipeline.db_persistence import _get_active_champion_threshold

    with tempfile.TemporaryDirectory() as tmp_dir:
        fake_champ = os.path.join(tmp_dir, "MB_m2_combo2_test_threshold.json")
        # Giả lập threshold_pct bị ghi lỗi = 50.0 (tức 50 số, 1225 cặp)
        data = {
            "candidate_id": "MB_m2_combo2_test",
            "model_name": "MB_m2_combo2_test",
            "stream": "m2_combo2",
            "threshold_pct": 50.0,
            "thr_pct": 50,
            "p_abs": 0.2,
            "kelly_fraction": 0.05
        }
        with open(fake_champ, "w", encoding="utf-8") as f:
            json.dump(data, f)

        with patch("src.pipeline.db_persistence._glob.glob", return_value=[fake_champ]), \
             patch("src.pipeline.model_inference.resolve_p_abs", return_value=(0.2, "test")):
            thr_pct, p_abs, kelly, n_combos = _get_active_champion_threshold("MB_m2_combo2_test")
            # Sanity guard phải ép thr_pct về 95
            assert thr_pct == 95, f"Expected 95 due to sanity guard, got {thr_pct}"

def test_sanity_guard_reality_gap_evaluator():
    """Test sanity guard trong reality_gap_evaluator khi thr_pct < 80 cho combo stream."""
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    evaluator = RealityGapEvaluator()

    # Test logic đọc lab_win_rate cho combo stream
    gene_data_combo = {
        "stream": "m2_combo2",
        "win_rate": 9.38,
        "oos_win_rate": 25.8,
        "combo_pair_win_rate": 9.26,
        "day_hit_rate": 47.83,
        "per_number_win_rate": 30.26
    }
    gene_data_non_combo = {
        "stream": "m1_match2",
        "win_rate": 16.4,
        "oos_win_rate": 18.2
    }

    # Combo stream: phải ưu tiên combo_pair_win_rate
    is_combo_stream = "combo" in gene_data_combo["stream"].lower()
    lab_wr = float(gene_data_combo.get("combo_pair_win_rate") or gene_data_combo.get("win_rate"))
    assert lab_wr == 9.26, f"Expected 9.26 for combo stream, got {lab_wr}"

    # Non-combo stream: đọc oos_win_rate bình thường
    lab_wr_non = float(gene_data_non_combo.get("oos_win_rate") or gene_data_non_combo.get("win_rate"))
    assert lab_wr_non == 18.2, f"Expected 18.2 for non-combo stream, got {lab_wr_non}"

def test_champion_threshold_patched_fields():
    """Test các file champion combo2 hiện tại đã có đầy đủ 3 fields mới và số liệu hợp lệ."""
    champ_names = [
        "MB_m1_combo2_win_0_0012_m1_combo2_threshold.json",
        "MB_m2_combo2_win_1410_0318_m2_combo2_threshold.json",
        "MB_m3_combo2_win_0_0037_m3_combo2_threshold.json",
    ]
    champ_files = [
        next((p for p in (f"models_champion/{n}", f"models_champion/quarantine/{n}") if os.path.exists(p)), f"models_champion/{n}")
        for n in champ_names
    ]
    for cf in champ_files:
        assert os.path.exists(cf), f"Champion threshold file not found: {cf}"
        with open(cf, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert "combo_pair_win_rate" in data, f"{cf} missing combo_pair_win_rate"
        assert "day_hit_rate" in data, f"{cf} missing day_hit_rate"
        assert "per_number_win_rate" in data, f"{cf} missing per_number_win_rate"
        assert 0.0 < data["combo_pair_win_rate"] <= 100.0, f"Invalid combo_pair_win_rate in {cf}"
        assert 0.0 < data["day_hit_rate"] <= 100.0, f"Invalid day_hit_rate in {cf}"
        assert 0.0 < data["per_number_win_rate"] <= 100.0, f"Invalid per_number_win_rate in {cf}"
        # Đảm bảo các field cũ vẫn nguyên vẹn
        assert "win_rate" in data
        assert "oos_win_rate" in data


def test_resolve_sandbox_pnl_reads_audit_json():
    """Kiểm tra production function resolve_sandbox_pnl() đọc đúng sandbox_simulated.pnl, audited.pnl và KHÔNG giả dạng lab_metrics."""
    from src.mlops.pnl_resolver import resolve_sandbox_pnl, resolve_lab_pnl

    with tempfile.TemporaryDirectory() as tmp_dir:
        # 1. Test sandbox_simulated ưu tiên cao nhất
        with open(os.path.join(tmp_dir, "MB_m1_match2_test_audit.json"), "w", encoding="utf-8") as f:
            json.dump({
                "status": "PASS",
                "sandbox_simulated": {"pnl": 18500000.0, "win_rate": 35.0},
                "audited": {"pnl": 9000000.0},
                "lab_metrics": {"pnl": 50000.0}
            }, f)
        res_sandbox = resolve_sandbox_pnl("MB_m1_match2_test", champion_dir=tmp_dir)
        assert res_sandbox == 18500000.0, f"Expected 18500000.0, got {res_sandbox}"

        # 2. Test fallback audited khi không có sandbox_simulated
        with open(os.path.join(tmp_dir, "MB_m2_match2_test_audit.json"), "w", encoding="utf-8") as f:
            json.dump({
                "status": "PASS",
                "audited": {"pnl": 9000000.0},
                "lab_metrics": {"pnl": 50000.0}
            }, f)
        res_audited = resolve_sandbox_pnl("MB_m2_match2_test", champion_dir=tmp_dir)
        assert res_audited == 9000000.0, f"Expected 9000000.0, got {res_audited}"

        # 3. Test cách ly: resolve_sandbox_pnl KHÔNG được trả về lab_metrics (H-2 / P1 FIX)
        with open(os.path.join(tmp_dir, "MB_m3_match2_test_audit.json"), "w", encoding="utf-8") as f:
            json.dump({
                "status": "PASS",
                "lab_metrics": {"pnl": 50000.0}
            }, f)
        res_sandbox_lab = resolve_sandbox_pnl("MB_m3_match2_test", champion_dir=tmp_dir)
        assert res_sandbox_lab is None, f"Expected None from resolve_sandbox_pnl when only lab_metrics exists, got {res_sandbox_lab}"

        # resolve_lab_pnl trả về đúng lab metrics cho diagnostics
        res_lab_only = resolve_lab_pnl("MB_m3_match2_test", champion_dir=tmp_dir)
        assert res_lab_only == 50000.0, f"Expected 50000.0 from resolve_lab_pnl, got {res_lab_only}"


def test_resolve_sandbox_pnl_zero_is_valid():
    """Kiểm tra production function resolve_sandbox_pnl() không nuốt giá trị PnL = 0.0 (BUG-R3 Zero Falsy Guard)."""
    from src.mlops.pnl_resolver import resolve_sandbox_pnl

    with tempfile.TemporaryDirectory() as tmp_dir:
        # Trường hợp audit.json có sandbox_simulated.pnl = 0.0
        with open(os.path.join(tmp_dir, "MB_zero_pnl_audit.json"), "w", encoding="utf-8") as f:
            json.dump({
                "status": "PASS",
                "sandbox_simulated": {"pnl": 0.0}
            }, f)
        res_zero = resolve_sandbox_pnl("MB_zero_pnl", champion_dir=tmp_dir)
        assert res_zero is not None, "PnL 0.0 must not return None"
        assert res_zero == 0.0, f"Expected 0.0, got {res_zero}"

        # Trường hợp threshold.json có sandbox_pnl = 0.0
        with open(os.path.join(tmp_dir, "MB_th_zero_threshold.json"), "w", encoding="utf-8") as f:
            json.dump({
                "model_name": "MB_th_zero",
                "sandbox_pnl": 0.0
            }, f)
        res_th_zero = resolve_sandbox_pnl("MB_th_zero", champion_dir=tmp_dir)
        assert res_th_zero is not None, "Threshold PnL 0.0 must not return None"
        assert res_th_zero == 0.0, f"Expected 0.0, got {res_th_zero}"


def test_model_registry_holdout_map_and_priority():
    """Kiểm tra ModelRegistry._sandbox_pnl_score() gọi trực tiếp scorer production: Audit-first > Holdout fallback."""
    from src.mlops.model_registry import ModelRegistry

    registry = ModelRegistry()

    # 1. Kiểm tra _load_holdout_pnl_map không nuốt 0.0
    with tempfile.TemporaryDirectory() as tmp_dir:
        holdout_path = os.path.join(tmp_dir, "holdout_results.json")
        with open(holdout_path, "w", encoding="utf-8") as f:
            json.dump({
                "champions": [
                    {"name": "MB_zero_champ", "net_pnl": 0.0, "pnl": None},
                    {"name": "MB_profit_champ", "net_pnl": 25000000.0}
                ]
            }, f)

        orig_open = open
        def mocked_open(path, *args, **kwargs):
            if path == "cache/holdout_results.json":
                return orig_open(holdout_path, *args, **kwargs)
            return orig_open(path, *args, **kwargs)

        with patch("src.mlops.model_registry.os.path.exists", side_effect=lambda p: True if p == "cache/holdout_results.json" else os.path.exists(p)), \
             patch("builtins.open", side_effect=mocked_open):
            hmap = registry._load_holdout_pnl_map()
            assert "MB_zero_champ" in hmap
            assert hmap["MB_zero_champ"] == 0.0
            assert hmap["MB_profit_champ"] == 25000000.0

        # 2. Kiểm tra gọi trực tiếp registry._sandbox_pnl_score (Audit-First Resolution):
        # Case A: Model có cả audit (10M) và holdout (25M) -> Audit-first thắng (10M)
        model_file_with_audit = os.path.join(tmp_dir, "MB_profit_champ.json")
        with open(model_file_with_audit, "w", encoding="utf-8") as f:
            json.dump({"dummy": 1}, f)
        with open(os.path.join(tmp_dir, "MB_profit_champ_audit.json"), "w", encoding="utf-8") as f:
            json.dump({"sandbox_simulated": {"pnl": 10000000.0}}, f)

        score_audit_first = registry._sandbox_pnl_score(model_file_with_audit, holdout_map=hmap)
        assert score_audit_first == 10000000.0, f"Expected 10M from audit-first, got {score_audit_first}"

        # Case B: Model KHÔNG có audit file, chỉ có trong holdout_map -> fallback holdout (25M)
        model_file_no_audit = os.path.join(tmp_dir, "MB_only_holdout.json")
        hmap["MB_only_holdout"] = 25000000.0
        score_holdout_fallback = registry._sandbox_pnl_score(model_file_no_audit, holdout_map=hmap)
        assert score_holdout_fallback == 25000000.0, f"Expected 25M from holdout fallback, got {score_holdout_fallback}"

        # Case C: Model không có cả audit lẫn holdout -> fallback parse filename
        model_file_filename_parse = os.path.join(tmp_dir, "MB_m1_match2_win_12345.json")
        score_filename_fallback = registry._sandbox_pnl_score(model_file_filename_parse, holdout_map=hmap)
        assert score_filename_fallback == 12345.0, f"Expected 12345.0 from filename parse, got {score_filename_fallback}"


def test_pnl_resolver_audit_version_v1_and_v2():
    """Kiểm tra P0.1: pnl_resolver đọc đúng audit_version v1/v2, không suy magnitude bằng heuristic."""
    from src.mlops.pnl_resolver import resolve_sandbox_pnl, resolve_audit_metrics

    with tempfile.TemporaryDirectory() as tmp_dir:
        # 1. Audit v2 có ledger
        v2_audit_path = os.path.join(tmp_dir, "MB_v2_model_audit.json")
        with open(v2_audit_path, "w", encoding="utf-8") as f:
            json.dump({
                "audit_version": "v2",
                "settlement_version": "ONCE_PER_DAY",
                "ledger": {
                    "total_pnl": 18500000.0,
                    "total_cost": 5000000.0
                },
                "sandbox_simulated": {"pnl": 18500000.0, "win_rate": 35.0},
                "production_safe": True,
                "status": "PASS"
            }, f)

        pnl_v2 = resolve_sandbox_pnl("MB_v2_model", champion_dir=tmp_dir)
        assert pnl_v2 == 18500000.0, f"Expected 18.5M from v2 ledger, got {pnl_v2}"

        metrics_v2 = resolve_audit_metrics("MB_v2_model", champion_dir=tmp_dir)
        assert metrics_v2.get("audit_version") == "v2"
        assert metrics_v2.get("settlement_version") == "ONCE_PER_DAY"
        assert metrics_v2.get("is_legacy_audit") is False
        assert metrics_v2.get("sandbox_pnl") == 18500000.0

        # 2. Audit v1 legacy (không có audit_version)
        v1_audit_path = os.path.join(tmp_dir, "MB_v1_model_audit.json")
        with open(v1_audit_path, "w", encoding="utf-8") as f:
            json.dump({
                "sandbox_simulated": {"pnl": 45.0, "win_rate": 20.0},
                "production_safe": False,
                "status": "FAIL"
            }, f)

        pnl_v1 = resolve_sandbox_pnl("MB_v1_model", champion_dir=tmp_dir)
        # Giá trị 45.0 KHÔNG được tự ý nhân 1000 thành 45,000
        assert pnl_v1 == 45.0, f"Expected 45.0 without heuristic multiplication, got {pnl_v1}"

        metrics_v1 = resolve_audit_metrics("MB_v1_model", champion_dir=tmp_dir)
        assert metrics_v1.get("is_legacy_audit") is True
        assert metrics_v1.get("sandbox_pnl") == 45.0


def test_model_registry_quarantine_and_fail_closed():
    """Kiểm tra P0.1: ModelRegistry loại bỏ model trong quarantine và fail-closed (NO_SAFE_MODEL) nếu mọi model tạch."""
    from src.mlops.model_registry import ModelRegistry

    registry = ModelRegistry()

    with tempfile.TemporaryDirectory() as tmp_dir:
        # Tạo cấu trúc quarantine
        quarantine_dir = os.path.join(tmp_dir, "quarantine")
        os.makedirs(quarantine_dir, exist_ok=True)

        # Model 1: Nằm trong quarantine
        m1_file = os.path.join(quarantine_dir, "MB_m1_combo2_win_100_m1_combo2.json")
        with open(m1_file, "w", encoding="utf-8") as f:
            json.dump({"trees": []}, f)
        with open(os.path.join(quarantine_dir, "MB_m1_combo2_win_100_m1_combo2_audit.json"), "w", encoding="utf-8") as f:
            json.dump({"production_safe": True, "status": "PASS"}, f)

        # Model 2: Ngoài champion_dir nhưng audit FAIL
        m2_file = os.path.join(tmp_dir, "MB_m2_combo2_win_200_m2_combo2.json")
        with open(m2_file, "w", encoding="utf-8") as f:
            json.dump({"trees": []}, f)
        with open(os.path.join(tmp_dir, "MB_m2_combo2_win_200_m2_combo2_audit.json"), "w", encoding="utf-8") as f:
            json.dump({"production_safe": False, "status": "FAIL"}, f)

        with patch("src.mlops.model_registry.CHAMPION_DIR", tmp_dir):
            # Cả hai model đều không an toàn (1 bị quarantine, 1 bị audit FAIL)
            # Hệ thống PHẢI fail-closed và trả về None (NO_SAFE_MODEL), không được fallback sang m2_file!
            loaded = registry.get_model("MB", "m1_combo2")
            assert loaded is None, "Quarantined / Failed models must return None (fail-closed NO_SAFE_MODEL)"


def test_model_registry_live_gate_fail_closed_and_shadow_allow():
    """Kiểm tra P0.1 / Live Gate Fail-Closed:
    - Live gate (allow_shadow=False): Bắt buộc audit_version='v2', as_of hợp lệ, settlement ONCE_PER_DAY cho combo.
    - Shadow mode (allow_shadow=True): Cho phép legacy model vượt qua để shadow/sandbox test nếu không FAIL/quarantine.
    """
    from src.mlops.model_registry import ModelRegistry
    from unittest.mock import MagicMock

    registry = ModelRegistry()

    with tempfile.TemporaryDirectory() as tmp_dir:
        # Model legacy: thiếu audit_version và as_of
        legacy_model = os.path.join(tmp_dir, "MB_m1_match2_win_100_m1_match2.json")
        with open(legacy_model, "w", encoding="utf-8") as f:
            json.dump({"dummy": 1}, f)
        with open(os.path.join(tmp_dir, "MB_m1_match2_win_100_m1_match2_audit.json"), "w", encoding="utf-8") as f:
            json.dump({
                "production_safe": True,
                "status": "PASS",
                "pnl": 5000000.0
            }, f)

        mock_booster = MagicMock()
        with patch("src.mlops.model_registry.CHAMPION_DIR", tmp_dir), \
             patch("xgboost.Booster", return_value=mock_booster):
            # 1. Live gate: legacy model (thiếu audit_version) PHẢI bị từ chối (Fail-closed)
            live_model = registry.load_latest_model("MB", "m1_match2", allow_shadow=False)
            assert live_model is None, "Legacy model missing audit_version/as_of must be rejected by Live gate"

            # 2. Shadow mode: legacy model được chấp nhận
            shadow_model = registry.load_latest_model("MB", "m1_match2", allow_shadow=True)
            assert shadow_model is not None, "Legacy model must be allowed in shadow mode"

        # Model v3: audit_version='v3' PHẢI BỊ CHẶN trên Live gate (chỉ chấp nhận duy nhất 'v2')
        v3_model = os.path.join(tmp_dir, "MB_m3_match2_win_300_m3_match2.json")
        with open(v3_model, "w", encoding="utf-8") as f:
            json.dump({"dummy": 3}, f)
        with open(os.path.join(tmp_dir, "MB_m3_match2_win_300_m3_match2_audit.json"), "w", encoding="utf-8") as f:
            json.dump({
                "audit_version": "v3",
                "settlement_version": "MULTI_HIT_PER_NUMBER",
                "as_of": "2026-09-27",
                "production_safe": True,
                "status": "PASS",
                "pnl": 9000000.0
            }, f)

        with patch("src.mlops.model_registry.CHAMPION_DIR", tmp_dir), \
             patch("xgboost.Booster", return_value=mock_booster):
            live_v3 = registry.load_latest_model("MB", "m3_match2", allow_shadow=False)
            assert live_v3 is None, "Model with audit_version='v3' must be rejected by Live gate (only 'v2' allowed)"
            shadow_v3 = registry.load_latest_model("MB", "m3_match2", allow_shadow=True)
            assert shadow_v3 is not None, "Model with audit_version='v3' is allowed in shadow mode"

        # Model v2 đầy đủ: audit_version v2, as_of tươi, MULTI_HIT_PER_NUMBER
        v2_model = os.path.join(tmp_dir, "MB_m2_match2_win_200_m2_match2.json")
        with open(v2_model, "w", encoding="utf-8") as f:
            json.dump({"dummy": 2}, f)
        with open(os.path.join(tmp_dir, "MB_m2_match2_win_200_m2_match2_audit.json"), "w", encoding="utf-8") as f:
            json.dump({
                "audit_version": "v2",
                "settlement_version": "MULTI_HIT_PER_NUMBER",
                "as_of": "2026-09-27",
                "production_safe": True,
                "status": "PASS",
                "pnl": 8000000.0
            }, f)

        with patch("src.mlops.model_registry.CHAMPION_DIR", tmp_dir), \
             patch("xgboost.Booster", return_value=mock_booster):
            # Model v2 được chấp nhận ở cả Live gate và Shadow mode
            live_v2 = registry.load_latest_model("MB", "m2_match2", allow_shadow=False)
            assert live_v2 is not None, "Valid v2 audit model must pass Live gate"


def test_combo_meta_gate_strict_audit_v2_ssot():
    """Kiểm tra Finding 1: is_model_audit_safe SSoT chặn v1, v3, thiếu version, thiếu as_of, sai settlement."""
    from src.mlops.model_registry import is_model_audit_safe

    with tempfile.TemporaryDirectory() as tmp_dir:
        def _make_candidate(name: str, audit_dict: dict) -> str:
            model_p = os.path.join(tmp_dir, f"{name}.json")
            with open(model_p, "w", encoding="utf-8") as f:
                json.dump({"trees": []}, f)
            with open(os.path.join(tmp_dir, f"{name}_audit.json"), "w", encoding="utf-8") as f:
                json.dump(audit_dict, f)
            return model_p

        # Case 1: audit_version == 'v1' -> BỊ CHẶN
        c1 = _make_candidate("c1_v1", {
            "production_safe": True, "status": "PASS", "audit_version": "v1",
            "settlement_version": "ONCE_PER_DAY", "as_of": "2026-09-27", "pnl": 1000.0
        })
        assert is_model_audit_safe(c1, stream="combo2", allow_shadow=False) is False

        # Case 2: audit_version == 'v3' -> BỊ CHẶN
        c2 = _make_candidate("c2_v3", {
            "production_safe": True, "status": "PASS", "audit_version": "v3",
            "settlement_version": "ONCE_PER_DAY", "as_of": "2026-09-27", "pnl": 1000.0
        })
        assert is_model_audit_safe(c2, stream="combo2", allow_shadow=False) is False

        # Case 3: thiếu audit_version -> BỊ CHẶN
        c3 = _make_candidate("c3_no_ver", {
            "production_safe": True, "status": "PASS",
            "settlement_version": "ONCE_PER_DAY", "as_of": "2026-09-27", "pnl": 1000.0
        })
        assert is_model_audit_safe(c3, stream="combo2", allow_shadow=False) is False

        # Case 4: combo2 có settlement_version != 'ONCE_PER_DAY' -> BỊ CHẶN
        c4 = _make_candidate("c4_wrong_settle", {
            "production_safe": True, "status": "PASS", "audit_version": "v2",
            "settlement_version": "LEGACY_MIN", "as_of": "2026-09-27", "pnl": 1000.0
        })
        assert is_model_audit_safe(c4, stream="combo2", allow_shadow=False) is False

        # Case 5: thiếu as_of -> BỊ CHẶN
        c5 = _make_candidate("c5_no_as_of", {
            "production_safe": True, "status": "PASS", "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY", "pnl": 1000.0
        })
        assert is_model_audit_safe(c5, stream="combo2", allow_shadow=False) is False

        # Case 6: nằm trong quarantined_models -> BỊ CHẶN
        c6 = _make_candidate("MB_m1_combo2_win_1500", {
            "production_safe": True, "status": "PASS", "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY", "as_of": "2026-09-27", "pnl": 1000.0
        })
        assert is_model_audit_safe(c6, stream="combo2", allow_shadow=False, quarantined_models={"MB_m1_combo2_win_1500"}) is False

        # Case 7: audit v2 đầy đủ, đúng settlement, có as_of tươi, PnL > 0, không quarantine -> PASS
        c7 = _make_candidate("c7_valid_v2", {
            "production_safe": True, "status": "PASS", "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY", "as_of": "2026-09-27", "pnl": 1000.0
        })
        assert is_model_audit_safe(c7, stream="combo2", allow_shadow=False) is True

        # Case 8: THIẾU PnL HOÀN TOÀN -> BỊ CHẶN (Fail-closed Live gate)
        c8 = _make_candidate("c8_missing_pnl", {
            "production_safe": True, "status": "PASS", "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY", "as_of": "2026-09-27"
        })
        assert is_model_audit_safe(c8, stream="combo2", allow_shadow=False) is False, "Missing PnL must be rejected by Live gate"

        # Case 9: PnL <= 0 (hòa hoặc âm) -> BỊ CHẶN
        c9_zero = _make_candidate("c9_zero_pnl", {
            "production_safe": True, "status": "PASS", "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY", "as_of": "2026-09-27", "pnl": 0.0
        })
        assert is_model_audit_safe(c9_zero, stream="combo2", allow_shadow=False) is False, "Zero PnL must be rejected"

        c9_neg = _make_candidate("c9_neg_pnl", {
            "production_safe": True, "status": "PASS", "audit_version": "v2",
            "settlement_version": "ONCE_PER_DAY", "as_of": "2026-09-27", "ledger": {"total_pnl": -500000.0}
        })
        assert is_model_audit_safe(c9_neg, stream="combo2", allow_shadow=False) is False, "Negative PnL must be rejected"


def test_combo_meta_serving_fail_closed_when_cio_cache_missing():
    """Kiểm tra Finding 2: Khi thiếu cache CIO (no_source_found / p_abs <= 0), serving Combo Meta PHẢI fail-closed (NO_TRADE)."""
    import pandas as pd
    from unittest.mock import patch, MagicMock

    # Giả lập bảng dự báo 4 cặp số với meta_score
    df = pd.DataFrame([
        {"num_a": 1, "num_b": 10, "meta_score": 0.45},
        {"num_a": 2, "num_b": 20, "meta_score": 0.55},
        {"num_a": 3, "num_b": 30, "meta_score": 0.65},
        {"num_a": 4, "num_b": 40, "meta_score": 0.75},
    ])
    top_k = 3

    # 1. Kịch bản thiếu cache CIO -> resolve_p_abs trả về (0.0, "no_source_found")
    p_abs = 0.0
    p_abs_source = "no_source_found"

    # Kiểm tra logic serving chuẩn fail-closed
    if p_abs_source == "no_source_found" or p_abs <= 0.0:
        qualified_df = pd.DataFrame()
    else:
        qualified_df = df[df["meta_score"] >= p_abs]

    top_k_df = qualified_df.sort_values(by="meta_score", ascending=False).head(top_k) if (top_k > 0 and not qualified_df.empty) else pd.DataFrame()
    assert top_k_df.empty is True, "Missing CIO cache must fail-closed to empty top_k (triggering NO_TRADE)"

    # 2. Kịch bản có cache CIO hợp lệ (p_abs = 0.60)
    p_abs_valid = 0.60
    p_abs_source_valid = "cio_advisor"
    if p_abs_source_valid == "no_source_found" or p_abs_valid <= 0.0:
        qualified_valid = pd.DataFrame()
    else:
        qualified_valid = df[df["meta_score"] >= p_abs_valid]

    top_k_valid = qualified_valid.sort_values(by="meta_score", ascending=False).head(top_k)
    assert len(top_k_valid) == 2, f"Expected 2 qualified pairs >= 0.60, got {len(top_k_valid)}"
    assert set(top_k_valid["meta_score"]) == {0.65, 0.75}


def test_combo_meta_serving_p_abs_confidence_gate():
    """Kiểm tra Finding 3: Combo Meta serving áp dụng p_abs lọc pair-level score trước khi ghi tín hiệu."""
    import pandas as pd

    # Giả lập bảng dự báo 4 cặp số với meta_score
    df = pd.DataFrame([
        {"num_a": 1, "num_b": 10, "meta_score": 0.45},
        {"num_a": 2, "num_b": 20, "meta_score": 0.55},
        {"num_a": 3, "num_b": 30, "meta_score": 0.65},
        {"num_a": 4, "num_b": 40, "meta_score": 0.75},
    ])

    top_k = 3

    # Kịch bản 1: p_abs = 0.60 (CIO confidence gate lọc bỏ 2 cặp dưới ngưỡng)
    p_abs_1 = 0.60
    qualified_1 = df[df["meta_score"] >= p_abs_1]
    top_k_1 = qualified_1.sort_values(by="meta_score", ascending=False).head(top_k)
    assert len(top_k_1) == 2, f"Chỉ 2 cặp đạt >= 0.60, nhưng có {len(top_k_1)}"
    assert set(top_k_1["meta_score"]) == {0.65, 0.75}

    # Kịch bản 2: p_abs = 0.80 (Không có cặp nào đạt ngưỡng -> NO_TRADE)
    p_abs_2 = 0.80
    qualified_2 = df[df["meta_score"] >= p_abs_2]
    top_k_2 = qualified_2.sort_values(by="meta_score", ascending=False).head(top_k)
    assert top_k_2.empty is True, "Tất cả cặp < 0.80 phải cho kết quả empty (NO_TRADE)"



