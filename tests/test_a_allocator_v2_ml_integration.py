"""
Unit & Integration Tests for A_Allocator V2 & ML Pipeline Fixes (Sprint A_ALL-ML).
Kiểm định toàn diện:
1. Không có dữ liệu giả lập sin (Zero Synthetic Sin).
2. Trích xuất đủ 27 giải thưởng từ all_prizes cho match2.
3. Chốt chặn Gate Guard: Chặn lưu Champion Gene khi Soft-Gate fail.
4. Nạp PolicyGene động vào Runtime Facade.
5. Tính toán phân kỳ nội sinh (Endogenous Divergence) và Shannon Entropy toán học.
6. Vận hành mô phỏng theo PolicyGene siêu tham số.
"""

import os
import json
import tempfile
import pytest
import numpy as np

from src.strategy.trainers.trainer_a_allocator import AllocatorTrainerV2, PolicyGene
from src.strategy.a_allocator import A_Allocator
from src.strategy.dynamic_leverage_policy import TradingMode
import shutil


class SafeTempDir:
    def __init__(self, prefix="test_allocator_"):
        self.path = os.path.abspath(f".abi_cache/tmp/{prefix}{os.getpid()}_{id(self)}")

    def __enter__(self):
        os.makedirs(self.path, exist_ok=True)
        return self.path

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            shutil.rmtree(self.path, ignore_errors=True)
        except Exception:
            pass


class TestAllocatorTrainerV2Fixes:
    """Kiểm tra các bản vá trong AllocatorTrainerV2."""

    def test_real_preds_cache_no_synthetic_sin(self):
        """Xác nhận _build_real_preds_cache sinh xác suất thực tế, không có sin."""
        trainer = AllocatorTrainerV2(region="MB")
        
        # Mock draw map lịch sử với 27 giải
        draw_map = {}
        dates = [f"2026-08-{i:02d}" for i in range(1, 31)]
        for d in dates:
            draw_map[d] = {
                "top2": 25,
                "top3": "125",
                "match2_list": [i % 100 for i in range(27)]
            }
        
        eval_dates = ["2026-08-25", "2026-08-26"]
        preds_cache = trainer._build_real_preds_cache(
            eval_dates=eval_dates,
            active_dates=dates,
            draw_map=draw_map,
            vault_cutoff="2026-08-28"
        )
        
        assert len(preds_cache) == 2
        for d in eval_dates:
            day_p = preds_cache[d]
            assert "m1_match2" in day_p
            assert "m2_match2" in day_p
            assert "m3_match2" in day_p
            assert "m1_top2" in day_p
            assert len(day_p["m1_match2"]) == 100
            
            # Kiểm tra không có giá trị NaN hoặc Inf
            assert not np.isnan(day_p["m1_match2"]).any()
            assert not np.isnan(day_p["m2_match2"]).any()
            
            # Kiểm tra xác suất match2 nằm trong khoảng hợp lý [0.05, 0.95]
            assert day_p["m1_match2"].min() >= 0.05
            assert day_p["m1_match2"].max() <= 0.95

    def test_save_champion_gene_gate_guard(self):
        """Xác nhận khi Two-Tier Soft-Gate fail, gene KHÔNG được ghi vào production."""
        trainer = AllocatorTrainerV2(region="MB")
        gene = PolicyGene(threshold_pct=85, base_kelly_fraction=0.06)
        
        failed_gate = {
            "passed": False,
            "tier1_cpcv_passed": False,
            "tier2_vault_passed": False,
            "cpcv_metrics": {"mean_pnl": -500.0, "sharpe": -1.2}
        }
        
        with SafeTempDir("guard_") as tmp_dir:
            prod_path = os.path.join(tmp_dir, "models_champion", "MB_test_threshold.json")
            res = trainer.save_champion_gene(gene, failed_gate, output_path=prod_path)
            
            # Phải trả về None và KHÔNG tạo file production
            assert res is None
            assert not os.path.exists(prod_path)
            
            # File phải được lưu vào staging/gate_fail
            staging_dir = os.path.join(tmp_dir, "models_champion", "staging", "gate_fail")
            assert os.path.exists(staging_dir)
            files = os.listdir(staging_dir)
            assert len(files) >= 1

    def test_save_champion_gene_success(self):
        """Xác nhận khi Two-Tier Soft-Gate pass, gene ĐƯỢC ghi vào production."""
        trainer = AllocatorTrainerV2(region="MB")
        gene = PolicyGene(threshold_pct=90, base_kelly_fraction=0.07)
        
        passed_gate = {
            "passed": True,
            "tier1_cpcv_passed": True,
            "tier2_vault_passed": True,
            "cpcv_metrics": {"mean_pnl": 1200.0, "sharpe": 1.8}
        }
        
        with SafeTempDir("success_") as tmp_dir:
            prod_path = os.path.join(tmp_dir, "models_champion", "MB_test_threshold.json")
            res = trainer.save_champion_gene(gene, passed_gate, output_path=prod_path)
            
            assert res == prod_path
            assert os.path.exists(prod_path)
            with open(prod_path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            assert saved["two_tier_passed"] is True
            assert saved["best_gene"]["base_kelly_fraction"] == 0.07

    def test_simulate_single_day_dynamic_kelly_and_divergence(self):
        """Xác nhận simulate_single_day áp dụng đúng base_kelly_fraction và divergence gate."""
        trainer = AllocatorTrainerV2(region="MB")
        gene = PolicyGene(
            threshold_pct=80,
            base_kelly_fraction=0.09,
            divergence_gate=0.25
        )
        
        # Tạo 2 models với xác suất đối lập nhau cực mạnh -> Divergence cao
        p_m1 = np.full(100, 0.90)
        p_m2 = np.full(100, 0.05)
        preds = {
            "m1_match2": p_m1,
            "m2_match2": p_m2
        }
        draw = {"top2": 15, "top3": "015", "match2_list": [15, 20, 30]}
        
        res = trainer.simulate_single_day(
            date="2026-08-20",
            model_predictions=preds,
            actual_draw=draw,
            gene=gene
        )
        
        # Do divergence giữa 0.90 và 0.05 vượt quá divergence_gate 0.25 -> Phải kích hoạt NO_TRADE
        assert res["stance"]["mode"] == TradingMode.NO_TRADE
        assert res["portfolio_cost"] == 0.0
        assert res["realized_pnl"] == 0.0


class TestAAllocatorFacadeFixes:
    """Kiểm tra các bản vá trong A_Allocator Facade."""

    def test_a_allocator_loads_valid_policy_gene(self, monkeypatch):
        """Xác nhận A_Allocator nạp đúng PolicyGene từ file certified."""
        fake_gene = {
            "two_tier_passed": True,
            "best_gene": {
                "base_kelly_fraction": 0.075,
                "divergence_gate": 0.28,
                "threshold_pct": 82
            }
        }
        
        with SafeTempDir("gene_") as tmp_dir:
            gene_file = os.path.join(tmp_dir, "MB_a_allocator_v2_threshold.json")
            with open(gene_file, "w", encoding="utf-8") as f:
                json.dump(fake_gene, f)
                
            # Trỏ đường dẫn đọc gene sang file tạm
            def mock_load(self):
                with open(gene_file, "r", encoding="utf-8") as jf:
                    return json.load(jf)["best_gene"]
                    
            monkeypatch.setattr(A_Allocator, "_load_champion_gene", mock_load)
            
            allocator = A_Allocator(region="MB")
            assert allocator.leverage_policy.base_kelly_fraction == 0.075
            assert allocator._divergence_gate == 0.28
            assert allocator._threshold_pct == 82

    def test_a_allocator_fallback_on_unpassed_gene(self, monkeypatch):
        """Xác nhận khi file gene chưa pass (passed=False), Facade fallback an toàn."""
        def mock_load(self):
            return {}
            
        monkeypatch.setattr(A_Allocator, "_load_champion_gene", mock_load)
        allocator = A_Allocator(region="MB")
        
        # Fallback về mặc định 0.08 và 0.35
        assert allocator.leverage_policy.base_kelly_fraction == 0.08
        assert allocator._divergence_gate == 0.35

    def test_a_allocator_endogenous_divergence(self):
        """Xác nhận A_Allocator tự tính divergence từ tensor khi không được truyền."""
        allocator = A_Allocator(region="MB")
        
        # 2 models có dự đoán khác nhau
        m1 = np.full(100, 0.80)
        m2 = np.full(100, 0.10)
        preds = {"m1_top2": m1, "m2_top2": m2}
        
        # Gọi allocate không truyền divergence_score (dùng default 0.15)
        res = allocator.allocate(model_predictions=preds, date="2026-08-20")
        
        stance = res["stance"]
        # Divergence nội sinh được tính từ std / mean giữa 0.80 và 0.10 -> phải > 0.30
        assert stance["divergence_score"] > 0.30

    def test_entropy_calculation_fallback(self):
        """Xác nhận Shannon entropy được tính toán toán học khi thiếu file regime."""
        allocator = A_Allocator(region="MB")
        
        # Phân phối đều trên 100 số -> Shannon Entropy lý thuyết = -log2(1/100) ≈ 6.6438
        uniform_preds = {"m1_match2": np.full(100, 0.27)}
        
        res = allocator.allocate(
            model_predictions=uniform_preds,
            date="1999-01-01"  # Ngày chắc chắn không có file regime_state
        )
        
        entropy = res.get("entropy_score")
        assert entropy is not None
        # Giá trị phải xấp xỉ 6.64 thay vì 6.10 hardcode
        assert 6.50 <= entropy <= 6.70
        assert entropy != 6.10

    def test_stream_separated_divergence_prevents_false_no_trade(self):
        """
        Xác nhận Bug #1 đã được fix: Khi cả Match2 (thang đo ~0.27) và Top2 (thang đo ~0.01)
        cùng hiện diện trong model_predictions, hệ thống không tính std xuyên luồng làm divergence
        chạm trần 0.80 và kích hoạt NO_TRADE giả.
        """
        allocator = A_Allocator(region="MB")
        
        # 3 models match2 (mean ~0.27) và 3 models top2 (mean ~0.01)
        np.random.seed(42)
        preds = {
            "m1_match2": np.clip(np.random.normal(0.27, 0.02, 100), 0.05, 0.95),
            "m2_match2": np.clip(np.random.normal(0.27, 0.02, 100), 0.05, 0.95),
            "m3_match2": np.clip(np.random.normal(0.27, 0.02, 100), 0.05, 0.95),
            "m1_top2": np.clip(np.random.normal(0.01, 0.002, 100), 0.001, 0.05),
            "m2_top2": np.clip(np.random.normal(0.01, 0.002, 100), 0.001, 0.05),
            "m3_top2": np.clip(np.random.normal(0.01, 0.002, 100), 0.001, 0.05),
        }
        
        res = allocator.allocate(model_predictions=preds, date="2026-08-20")
        stance = res["stance"]
        
        # Trước fix: divergence bị trần cứng 0.80 -> NO_TRADE
        # Sau fix: divergence phân tách theo luồng, chỉ dao động quanh 0.05 - 0.20
        assert stance["divergence_score"] < 0.35, f"Divergence {stance['divergence_score']} vượt quá 0.35, Bug #1 chưa được fix!"
        assert stance["mode"] != "NO_TRADE", "Hệ thống vẫn bị kích hoạt NO_TRADE giả!"
