"""
Sprint 59 Phase 1 & Phase 2 Unit Tests (Kiểm thử đơn vị sửa lỗi domain M1/M2/M3 và bộ khung Backtest T-59-B1).
Covers AC-RC-D01, AC-RC-D02, AC-RC-D05, AC-RC-D06, AC-RC-D07, AC-RC-D08, AC-RC-D10, AC-RC-B03, AC-RC-B04, AC-RC-020.
"""

import numpy as np
import pandas as pd
import pytest

from src.scripts.backtest_domain_vs_random import (
    compute_mde,
    holm_adjust,
    load_design_cutoff_date,
    run_backtest_vs_random,
)
from src.strategy.feature_builders.bazi_qimen_builder import BaziQimenBuilder
from src.strategy.feature_builders.lottery_tech_builder import LotteryTechBuilder
from src.strategy.feature_builders.market_regime_builder import MarketRegimeVectorBuilder
from src.strategy.vltk.bz_personal_engine import BaziPersonalEngine
from src.strategy.vltk.iching_engine import IchingEngine
from src.strategy.vltk.meihua_engine import MeihuaEngine
from src.strategy.vltk.qm_personal_engine import PALACE_ELEMENTS
from src.strategy.vltk.wuxing_engine import WuxingEngine


class TestSprint59M3DomainRepair:
    """Verify M3 VLTK engines (Hà Đồ, Quẻ Biến/Quẻ Hỗ, Iching full 00..99 range)."""

    def test_wuxing_hado_element_map(self):
        # AC-RC-D01: True Hà Đồ digit-to-element mapping (Bảng Ngũ Hành Hà Đồ chuẩn)
        expected = {
            "1": "Thủy", "6": "Thủy",
            "2": "Hỏa",  "7": "Hỏa",
            "3": "Mộc",  "8": "Mộc",
            "4": "Kim",  "9": "Kim",
            "5": "Thổ",  "0": "Thổ",
        }
        assert WuxingEngine.ELEMENT_MAP == expected

    def test_meihua_que_bien_and_que_ho(self):
        # AC-RC-D02: MeihuaEngine emits Que_Bien and Que_Ho roles with distinct trigrams
        res = MeihuaEngine.generate_signals("12345")
        signals = res.get("signals", {})
        roles = {v.get("s") for v in signals.values() if isinstance(v, dict)}
        assert "Que_Bien" in roles
        assert "Que_Ho" in roles
        # Verify all 8 trigrams map to distinct pairs (no duplicate sets across trigrams)
        trigram_sets = [frozenset(v) for v in MeihuaEngine.TRIGRAM_NUMBERS.values()]
        assert len(trigram_sets) == 8
        assert len(set(trigram_sets)) == 8

    def test_iching_covers_previously_blind_numbers(self):
        # AC-RC-D02: IchingEngine reaches the 16 previously unreachable numbers (66..69, 76..79, 86..89, 96..99)
        blind_set = {f"{a}{b}" for a in (6, 7, 8, 9) for b in (6, 7, 8, 9)}
        reached = set()
        for seed in range(10000, 10500):
            res = IchingEngine.generate_signals(str(seed))
            reached.update(res.get("signals", {}).keys())
        assert len(reached & blind_set) > 0, "IchingEngine must reach previously blind numbers via Que_Full"


class TestSprint59M2DomainRepair:
    """Verify M2 Bazi/Qimen/Ziwei per-number mapping and bug fixes."""

    def test_qimen_palace_elements_has_zero(self):
        assert PALACE_ELEMENTS.get("0") == "Thổ"

    def test_bazi_personal_preserves_day_pillar_relation(self):
        # Day pillar Wood (Giáp) vs Hour pillar Fire (Bính) on user Metal (Kim)
        # Ensure Day-priority numbers are not overwritten by Hour-priority relation
        bazi_data = {"day": "甲子", "hour": "丙寅"}
        res = BaziPersonalEngine.generate_signals(bazi_data, user_element="Kim")
        signals = res.get("signals", {})
        assert len(signals) > 0
        # Day element = Mộc -> Kim Khắc Mộc (KhacXuat). Numbers from Mộc ('03','08','38','83') keep Day relation.
        assert signals.get("03", {}).get("rel") == "KhacXuat"

    def test_number_day_relation_hado(self):
        # AC-RC-D06: Hà Đồ number-to-day element relation
        assert BaziQimenBuilder.get_number_day_relation("16", "Thuy") == "BinhHoa"
        assert BaziQimenBuilder.get_number_day_relation("13", "Thuy") == "SinhNhap"  # Mộc sinh nhập từ Thủy
        assert BaziQimenBuilder.get_number_day_relation("12", "Tho") == "SinhXuat"   # Hỏa sinh xuất sang Thổ

    def test_qimen_palace_cues_extraction(self):
        # AC-RC-D07: Extract 9-palace cues from Qimen JSON
        qm = {"zhiFuGong": 3, "zhiShiGong": 7, "kongWangGong": [1, 6], "maStar": {"zhi": "寅", "gong": 8}}
        cues = BaziQimenBuilder.extract_qimen_palace_cues(qm)
        assert "3" in cues["zhifu_digits"] and "8" in cues["zhifu_digits"]
        assert "7" in cues["zhishi_digits"] and "2" in cues["zhishi_digits"]
        assert "1" in cues["kongwang_digits"] and "6" in cues["kongwang_digits"]
        assert "8" in cues["mastar_digits"]

    def test_ziwei_major_stars_camelcase_extraction(self):
        # AC-RC-D05: camelCase majorStars (and snake_case major_stars fallback)
        zw_camel = {
            "palaces": [
                {"index": 2, "name": "命宫", "majorStars": [{"name": "紫微"}, {"name": "天府"}]},
                {"index": 5, "name": "财帛", "majorStars": [{"name": "武曲"}]},
            ]
        }
        scores = BaziQimenBuilder.extract_ziwei_digit_scores(zw_camel)
        assert len(scores) == 10
        assert scores[2] > 0.0 and scores[7] > 0.0
        assert scores[5] > 0.0 and scores[0] > 0.0


class TestSprint59M1DomainRepair:
    """Verify M1 per-number MN/MT bleed-over and bounded MarketRegimeVectorBuilder."""

    def test_bleed_over_index_per_number(self):
        # AC-RC-D08: Per-number MN/MT head, tail, and exact match counts
        mn = {"G1": ["12345", "99045"]}
        mt = {"DB": ["88745"]}
        idx = LotteryTechBuilder.build_bleed_over_index(mn, mt)
        assert idx["mn_exact"].get("45") == 2
        assert idx["mt_exact"].get("45") == 1
        assert idx["mn_dau"][4] == 2
        assert idx["mn_duoi"][5] == 2
        assert idx["mt_dau"][4] == 1

    def test_regime_dim_8_and_11_bounded(self):
        # AC-RC-D10: regime_dim_8 & regime_dim_11 stay finite and bounded (no 3.24e+14 explosion)
        dates = pd.date_range("2024-01-01", periods=130, freq="D").strftime("%Y-%m-%d")
        rows = []
        rng = np.random.default_rng(7)
        for d in dates:
            hits = rng.poisson(0.27, size=100)
            for num in range(100):
                rows.append({"date": d, "number": num, "match_2_hits": int(hits[num])})
        df = pd.DataFrame(rows)
        reg = MarketRegimeVectorBuilder(window_size=30, spectral_window_size=90).compute_batch(df)
        assert not reg.empty
        assert np.all(np.isfinite(reg["regime_dim_8"].values))
        assert np.all(np.isfinite(reg["regime_dim_11"].values))
        assert float(reg["regime_dim_8"].max()) < 50.0
        assert float(reg["regime_dim_11"].max()) < 50.0


class TestSprint59Phase2BacktestHelpers:
    """Verify Phase 2 T-59-B1 governance, MDE, and Holm-Bonferroni helpers."""

    def test_design_cutoff_date_loaded(self):
        # AC-RC-B04: Reads 2026-09-25 from config/evolution_engine.yaml
        assert load_design_cutoff_date() == "2026-09-25"

    def test_mde_offline_match2_and_top2(self):
        # AC-RC-020: MDE exceeds breakeven and larger k reduces relative lift required on top2
        m2_k1 = compute_mde("match2", n_days=1300, k_per_day=1, payout_mode="offline")
        t2_k1 = compute_mde("top2", n_days=1300, k_per_day=1, payout_mode="offline")
        t2_k20 = compute_mde("top2", n_days=1300, k_per_day=20, payout_mode="offline")
        assert m2_k1["mde_per_num"] > m2_k1["breakeven_per_num"]
        assert t2_k1["mde_per_num"] > t2_k1["breakeven_per_num"]
        assert t2_k20["relative_lift_pct"] < t2_k1["relative_lift_pct"]

    def test_holm_bonferroni_adjustment(self):
        # AC-RC-B03: Exact step-down Holm-Bonferroni correction
        adj = holm_adjust([0.005, 0.02, 0.20])
        assert pytest.approx(adj, abs=1e-6) == [0.015, 0.04, 0.20]

    def test_unregistered_hypothesis_rejected(self):
        # AC-RC-B03: Reject ad-hoc hypothesis IDs outside pre-registered H01..H12
        with pytest.raises(ValueError, match="Unregistered hypotheses"):
            run_backtest_vs_random(hypothesis_ids=["H99_FAKE"])
