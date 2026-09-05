import unittest
import json
import os
import sys
from pathlib import Path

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

    def tearDown(self):
        self.db.query(ModelSignal).filter_by(date=self.test_date).delete()
        self.db.commit()
        self.db.close()

    def test_01_get_active_champion_threshold_tuple(self):
        """Kiem tra _get_active_champion_threshold tra ve tuple 3 phan tu (thr_pct, p_abs, kelly)"""
        thr, p_abs, kelly = _get_active_champion_threshold("m2_combo2")
        self.assertIsInstance(thr, int)
        self.assertIsInstance(p_abs, float)
        self.assertIsInstance(kelly, float)
        # thr_pct co the thay doi sau moi vong Cloud Train (95 hien tai, 97 cu, 99 moi sau dedup)
        self.assertIn(thr, [95, 96, 97, 98, 99], msg=f"thr_pct={thr} khong nam trong khoang cho phep [95,96,97,98,99]")
        # p_abs duoc lay tu CIO Advisor cache (0.20) hoac threshold.json (0.5601)
        self.assertGreater(p_abs, 0.0, msg="p_abs phai > 0 (Sniper Gate phai active)")
        self.assertGreater(kelly, 0.0)

    def test_02_fallback_threshold(self):
        """Kiểm tra fallback an toàn khi model không tồn tại"""
        thr, p_abs, kelly = _get_active_champion_threshold("non_existent_model_xyz")
        self.assertEqual(thr, 97)
        self.assertEqual(p_abs, 0.0)
        self.assertEqual(kelly, 0.01)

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

if __name__ == "__main__":
    unittest.main()
