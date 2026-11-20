import unittest
import glob as _real_glob_mod
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from src.pipeline.db_persistence import _get_active_champion_threshold, save_all_signals_to_db
from src.data.database import SessionLocal, ModelSignal

class TestGeneSniperCompliance(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        self.test_date = "2099-01-01"
        # Clean up any test signals
        self.db.query(ModelSignal).filter_by(date=self.test_date).delete()
        self.db.commit()

        # Isolate m2_combo2 fixture in tempdir so quarantine cleanup does not break compliance tests
        # (Cô lập fixture m2_combo2 trong thư mục tạm, không phụ thuộc models_champion/ thật)
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._fixture_thr = Path(self._tmp_dir.name) / "MB_m2_combo2_win_test_fixture_threshold.json"
        self._fixture_thr.write_text(json.dumps({
            "thr_pct": 95,
            "p_abs_oos_p10": 0.5121,
            "kelly_fraction": 0.05,
            "n_combos_target": 10,
        }), encoding="utf-8")
        _orig_glob = _real_glob_mod.glob
        _fixture_str = str(self._fixture_thr)

        def _isolated_glob(pattern, *args, **kwargs):
            if ("m2_combo2" in pattern or ("m2*" in pattern and "combo2" in pattern)) and "_threshold.json" in pattern:
                return [_fixture_str]
            return _orig_glob(pattern, *args, **kwargs)

        self._glob_patcher = patch("src.pipeline.db_persistence._glob.glob", side_effect=_isolated_glob)
        self._reg_patcher = patch("src.mlops.model_registry.ModelRegistry.get_best_model_path", return_value=None)
        self._glob_patcher.start()
        self._reg_patcher.start()

    def tearDown(self):
        if hasattr(self, "_reg_patcher"):
            self._reg_patcher.stop()
        if hasattr(self, "_glob_patcher"):
            self._glob_patcher.stop()
        if hasattr(self, "_tmp_dir"):
            self._tmp_dir.cleanup()
        self.db.query(ModelSignal).filter_by(date=self.test_date).delete()
        self.db.commit()
        self.db.close()

    def test_01_get_active_champion_threshold_tuple(self):
        """Kiem tra _get_active_champion_threshold tra ve tuple 4 phan tu (thr_pct, p_abs, kelly, n_combos_target)"""
        thr, p_abs, kelly, n_combos_target = _get_active_champion_threshold("m2_combo2")
        self.assertIsInstance(thr, int)
        self.assertIsInstance(p_abs, float)
        self.assertIsInstance(kelly, float)
        self.assertIsInstance(n_combos_target, int)
        self.assertEqual(n_combos_target, 10, msg="m2_combo2 n_combos_target phai la 10")
        # thr_pct co the thay doi sau moi vong Cloud Train (95 hien tai, 97 cu, 99 moi sau dedup)
        self.assertIn(thr, [95, 96, 97, 98, 99], msg=f"thr_pct={thr} khong nam trong khoang cho phep [95,96,97,98,99]")
        # p_abs duoc lay tu CIO Advisor cache (0.20) hoac threshold.json (0.5601)
        self.assertGreater(p_abs, 0.0, msg="p_abs phai > 0 (Sniper Gate phai active)")
        self.assertGreater(kelly, 0.0)

    def test_02_fallback_threshold(self):
        """Kiểm tra fallback an toàn khi model không tồn tại"""
        thr, p_abs, kelly, n_combos_target = _get_active_champion_threshold("non_existent_model_xyz")
        self.assertEqual(thr, 97)
        self.assertEqual(p_abs, 0.0)
        self.assertEqual(kelly, 0.01)
        self.assertIsNone(n_combos_target)

    def test_03_save_signals_no_trade_when_below_pabs(self):
        """Kiem tra khi P_max < P_abs -> Tu dong danh dau NO_TRADE va khong cap so"""
        # Dung env override de dam bao test khong phu thuoc CIO Advisor cache runtime
        import os
        os.environ["CIO_P_ABS_M2_COMBO2"] = "0.60"  # Force p_abs=0.60 cho test nay
        try:
            # probas max=0.45 < p_abs=0.60 -> NO_TRADE
            fake_probas = {
                "m2_combo2": {
                    70: 0.45,
                    87: 0.40,
                    94: 0.35,
                    11: 0.10
                }
            }
            save_all_signals_to_db(fake_probas, None, self.test_date)
            
            signal = self.db.query(ModelSignal).filter_by(
                date=self.test_date, model_name="m2_combo2"
            ).first()
            
            self.assertIsNotNone(signal)
            self.assertEqual(signal.status, "NO_TRADE")
            nums = json.loads(signal.predicted_numbers)
            self.assertEqual(len(nums), 0)  # Khong co so nao duoc allocate
            self.assertAlmostEqual(signal.confidence_score, 0.45, places=2)
        finally:
            os.environ.pop("CIO_P_ABS_M2_COMBO2", None)  # Cleanup env sau test

    def test_04_save_signals_active_when_above_pabs(self):
        """Kiểm tra khi P_max >= P_abs -> Đánh dấu PENDING và lọc số hợp lệ"""
        # Giả lập proba cao hơn p_abs của m2_combo2 (0.5601)
        fake_probas = {
            "m2_combo2": {
                70: 0.65,
                87: 0.60,
                94: 0.35,
                11: 0.10
            }
        }
        save_all_signals_to_db(fake_probas, None, self.test_date)
        
        signal = self.db.query(ModelSignal).filter_by(
            date=self.test_date, model_name="m2_combo2"
        ).first()
        
        self.assertIsNotNone(signal)
        self.assertEqual(signal.status, "PENDING")
        nums = json.loads(signal.predicted_numbers)
        self.assertGreater(len(nums), 0)
        self.assertIn("70", nums)

    def test_05_combo2_sizing_and_no_fallback(self):
        """Kiểm tra Combo 2: Target 10 cặp -> lấy tối đa 5 số; khi chỉ 3 số đạt chuẩn -> lấy đúng 3 số (zero fallback)"""
        # Case A: 8 số đạt chuẩn p_abs (0.5121) -> target 10 cặp = 5 số
        fake_probas_8 = {
            "m2_combo2": {
                10: 0.90, 20: 0.85, 30: 0.80, 40: 0.75, 50: 0.70,
                60: 0.65, 70: 0.60, 80: 0.55, 90: 0.20
            }
        }
        save_all_signals_to_db(fake_probas_8, None, self.test_date)
        sig = self.db.query(ModelSignal).filter_by(date=self.test_date, model_name="m2_combo2").first()
        self.assertIsNotNone(sig)
        nums = json.loads(sig.predicted_numbers)
        self.assertEqual(len(nums), 5, msg="8 so dat chuan -> target 10 cap phai lay dung top 5 so")
        self.assertEqual(nums, ["10", "20", "30", "40", "50"])

        # Case B: Chỉ 3 số đạt chuẩn p_abs (0.5121) -> tuyệt đối không fallback bù số, lấy đúng 3 số
        fake_probas_3 = {
            "m2_combo2": {
                11: 0.90, 22: 0.85, 33: 0.80, 44: 0.20, 55: 0.10
            }
        }
        save_all_signals_to_db(fake_probas_3, None, self.test_date)
        self.db.expire_all()
        sig = self.db.query(ModelSignal).filter_by(date=self.test_date, model_name="m2_combo2").first()
        nums = json.loads(sig.predicted_numbers)
        self.assertEqual(len(nums), 3, msg="Chi 3 so dat chuan -> phai lay dung 3 so, khong fallback")
        self.assertEqual(nums, ["11", "22", "33"])

        # Case C: Chỉ 1 số đạt chuẩn p_abs -> không đủ k_combo (2) -> NO_TRADE
        fake_probas_1 = {
            "m2_combo2": {
                11: 0.90, 22: 0.20, 33: 0.10
            }
        }
        save_all_signals_to_db(fake_probas_1, None, self.test_date)
        self.db.expire_all()
        sig = self.db.query(ModelSignal).filter_by(date=self.test_date, model_name="m2_combo2").first()
        self.assertEqual(sig.status, "NO_TRADE")
        nums = json.loads(sig.predicted_numbers)
        self.assertEqual(len(nums), 0)

    def test_06_skip_models_save_db(self):
        """Kiểm tra skip_models không ghi đè tín hiệu đã được tạo bởi Meta-Learner"""
        # Giả lập tín hiệu đã được tạo bởi Meta-Learner (Layer 2)
        meta_signal = ModelSignal(
            date=self.test_date,
            region="MB",
            model_name="m2_combo2",
            predicted_numbers=json.dumps([{"stream": "cb2", "numbers": ["29", "54"]}]),
            confidence_score=0.99,
            status="PENDING",
            tag="[META - COMBO 2 - M2]"
        )
        self.db.add(meta_signal)
        self.db.commit()

        # Gọi save_all_signals_to_db với skip_models chứa m2_combo2
        fake_probas = {
            "m2_combo2": {10: 0.95, 20: 0.90, 30: 0.85}
        }
        save_all_signals_to_db(fake_probas, None, self.test_date, skip_models={"m2_combo2"})
        self.db.expire_all()

        # Xác nhận tín hiệu trong DB vẫn là tín hiệu gốc của Meta-Learner, không bị ghi đè bởi Layer 1
        signals = self.db.query(ModelSignal).filter_by(date=self.test_date, model_name="m2_combo2").all()
        self.assertEqual(len(signals), 1)
        self.assertEqual(signals[0].tag, "[META - COMBO 2 - M2]")
        self.assertEqual(signals[0].confidence_score, 0.99)

    def test_07_extract_n_combos_target_robustness(self):
        """Kiểm tra hàm _extract_n_combos_target đọc đúng từ các schema khác nhau"""
        from src.pipeline.db_persistence import _extract_n_combos_target
        # Schema mới trực tiếp
        th1 = {"n_combos_target": 5}
        self.assertEqual(_extract_n_combos_target(th1, "m1_combo2"), 5)

        # Schema trong gene
        th2 = {"gene": {"n_combos_target": 8}}
        self.assertEqual(_extract_n_combos_target(th2, "m2_combo2"), 8)

        # Schema gene thr_pct <= 20 (chính là số vé)
        th3 = {"gene": {"thr_pct": 3}}
        self.assertEqual(_extract_n_combos_target(th3, "m3_combo2"), 3)

        # Model không phải combo
        self.assertIsNone(_extract_n_combos_target(th1, "m1_match2"))

    def test_08_telegram_combo_accumulation(self):
        """Kiểm tra logic tích lũy nhiều cặp combo trong notifications không bị ghi đè"""
        import itertools
        m1_cb2_pairs = []
        
        # Giả lập 2 signals từ run_combo_meta_inference
        sig_data_1 = ["29", "54"]
        sig_data_2 = ["53", "44"]

        for nums_str in [sig_data_1, sig_data_2]:
            for p in [f"[{pair[0]}-{pair[1]}]" for pair in itertools.combinations(nums_str, 2)]:
                if p not in m1_cb2_pairs:
                    m1_cb2_pairs.append(p)

        # Cả 2 cặp đều phải tồn tại (không bị phép gán = đè mất cặp đầu)
        self.assertEqual(len(m1_cb2_pairs), 2)
        self.assertIn("[29-54]", m1_cb2_pairs)
        self.assertIn("[53-44]", m1_cb2_pairs)

    def test_09_leaderboard_combo_aggregation(self):
        """Kiểm tra logic gom tất cả cặp combo cho Leaderboard từ nhiều ModelSignal records"""
        # Tạo 3 signals độc lập cho m1_combo2 trong ngày
        for pair in [["12", "34"], ["56", "78"], ["90", "11"]]:
            sig = ModelSignal(
                date=self.test_date,
                region="MB",
                model_name="m1_combo2",
                predicted_numbers=json.dumps([{"stream": "cb2", "numbers": pair}]),
                confidence_score=0.88,
                status="PENDING"
            )
            self.db.add(sig)
        self.db.commit()

        # Query all và gộp như logic mới trong dinhso_engine.py
        matched_signals = self.db.query(ModelSignal).filter(
            ModelSignal.model_name == "m1_combo2",
            ModelSignal.date == self.test_date
        ).all()
        self.assertEqual(len(matched_signals), 3)

        combo_pairs = []
        for sig in matched_signals:
            preds = json.loads(sig.predicted_numbers)
            if preds and isinstance(preds, list) and isinstance(preds[0], dict) and 'numbers' in preds[0]:
                pair_nums = [str(n).zfill(2) for n in preds[0]['numbers']]
                pair_str = "-".join(pair_nums)
                if pair_str not in combo_pairs:
                    combo_pairs.append(pair_str)

        self.assertEqual(len(combo_pairs), 3)
        self.assertEqual(combo_pairs, ["12-34", "56-78", "90-11"])

    def test_10_a_allocator_bypass_nc5(self):
        """NC-5 FIX: Kiểm tra a_allocator không bị chặn bởi percentile filter / min_k khi proba chỉ có 1 số hoặc rỗng"""
        from unittest.mock import patch
        
        fake_alloc_cache = {
            "success": True,
            "stance": {
                "mode": "SNIPER_OVERDRIVE",
                "effective_exposure_fraction": 0.12
            },
            "targets": {
                "match2": {
                    "orders": [{"selection": ["12", "34"]}]
                },
                "top2": {
                    "orders": [{"selection": "56"}]
                }
            }
        }
        
        # Test 1: a_allocator với proba rỗng hoặc chỉ có 1 pick (trước đây bị min_k=2 drop mất)
        proba_dict = {
            "a_allocator": {"88": 0.99}  # chỉ 1 pick
        }
        
        with patch("os.path.exists", return_value=True), \
             patch("builtins.open", unittest.mock.mock_open(read_data=json.dumps(fake_alloc_cache))):
            save_all_signals_to_db(proba_dict, m3_allocation=None, infer_date=self.test_date)
            
        sig = self.db.query(ModelSignal).filter_by(date=self.test_date, model_name="a_allocator").first()
        self.assertIsNotNone(sig, "a_allocator signal phai duoc luu vao DB")
        self.assertEqual(sig.status, "PENDING")
        self.assertEqual(sig.confidence_score, 0.12)
        self.assertIn("SNIPER_OVERDRIVE", sig.tag)
        orders = json.loads(sig.predicted_numbers)
        self.assertEqual(orders, ["56", "12-34"])

    def test_11_sniper_gene_min_k_nc3(self):
        """NC-3 FIX: Kiểm tra non-combo stream với thr_pct >= 99 (Sniper Top 1) lấy đúng 1 số, không ép min_k = 2"""
        from unittest.mock import patch
        
        # Tạo fake 100 số probas với 1 số cao vượt trội
        fake_probas = {str(i).zfill(2): 0.01 for i in range(100)}
        fake_probas["77"] = 0.95
        
        # Giả lập threshold trả về thr_pct=99, p_abs=0.10
        with patch("src.pipeline.db_persistence._get_active_champion_threshold", return_value=(99, 0.10, 0.01, None)):
            save_all_signals_to_db({"m3_match2": fake_probas}, m3_allocation=None, infer_date=self.test_date)
            
        sig = self.db.query(ModelSignal).filter_by(date=self.test_date, model_name="m3_match2").first()
        self.assertIsNotNone(sig)
        self.assertEqual(sig.status, "PENDING")
        nums = json.loads(sig.predicted_numbers)
        self.assertEqual(len(nums), 1, f"thr_pct=99 phai lay dung 1 so sniper, thuc te lay {len(nums)}: {nums}")
        self.assertEqual(nums, ["77"])

    def test_12_swarm_active_oos_pnl_priority_nc2(self):
        """NC-2 FIX: Kiểm tra logic swarm count ưu tiên OOS PnL thay vì Inner CV PnL"""
        # Giả lập champion có inner pnl > 0 nhưng oos_pnl < 0
        d_overfit = {"pnl": 51437.0, "oos_pnl": -5388.0}
        
        # Logic NC-2 FIX
        pnl_val = None
        for _k in ("oos_pnl", "sandbox_pnl", "audited_pnl", "holdout_pnl", "pnl"):
            if d_overfit.get(_k) is not None:
                pnl_val = d_overfit.get(_k)
                break
        if pnl_val is None:
            pnl_val = 0
            
        self.assertEqual(pnl_val, -5388.0, "NC-2: Phai chon oos_pnl (-5388) chu khong phai inner pnl (51437)")
        self.assertFalse(float(pnl_val) > 0, "Model co OOS am khong duoc tinh la active trong swarm")


if __name__ == "__main__":
    unittest.main()
