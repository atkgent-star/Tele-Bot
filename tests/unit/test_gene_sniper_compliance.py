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
        """Kiểm tra _get_active_champion_threshold trả về tuple 3 phần tử (thr_pct, p_abs, kelly)"""
        thr, p_abs, kelly = _get_active_champion_threshold("m2_combo2")
        self.assertIsInstance(thr, int)
        self.assertIsInstance(p_abs, float)
        self.assertIsInstance(kelly, float)
        self.assertEqual(thr, 97)
        self.assertGreaterEqual(p_abs, 0.50) # Grand champion có p_abs = 0.5601
        self.assertGreater(kelly, 0.0)

    def test_02_fallback_threshold(self):
        """Kiểm tra fallback an toàn khi model không tồn tại"""
        thr, p_abs, kelly = _get_active_champion_threshold("non_existent_model_xyz")
        self.assertEqual(thr, 97)
        self.assertEqual(p_abs, 0.0)
        self.assertEqual(kelly, 0.01)

    def test_03_save_signals_no_trade_when_below_pabs(self):
        """Kiểm tra khi P_max < P_abs -> Tự động đánh dấu NO_TRADE và không cấp số"""
        # Giả lập proba thấp hơn p_abs của m2_combo2 (0.5601)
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
        self.assertEqual(len(nums), 0) # Không có số nào được allocate
        self.assertAlmostEqual(signal.confidence_score, 0.45, places=2)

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
