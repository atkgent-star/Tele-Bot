# scripts/m8_integration_test.py
import sys
import os
sys.path.append(os.getcwd())

def test_m8_integration():
    print("🚀 Bắt đầu Integration Test cho M8 Top-K Consensus...")
    
    # 1. Test Khởi tạo Trainer M8
    try:
        from src.strategy.trainers.trainer_m8_consensus import TrainerM8Consensus
        trainer = TrainerM8Consensus()
        print("✅ [1/4] Trainer khởi tạo thành công.")
    except Exception as e:
        print(f"❌ [1/4] Lỗi khởi tạo: {e}")
        return
    
    # 2. Mock model loader
    def mock_model_loader(model_id):
        class MockModel:
            def predict_proba(self, X):
                import numpy as np
                return np.random.rand(len(X), 2)
        return MockModel()
    
    # 3. Tạo data giả
    import pandas as pd
    import numpy as np
    
    dates = pd.date_range(start='2020-01-01', periods=1000)
    df_mock = pd.DataFrame({
        "date": dates,
        "feature_1": np.random.rand(1000),
        "feature_2": np.random.rand(1000),
        "match_2_hits": np.random.randint(0, 2, 1000),
        "is_top_2": np.random.randint(0, 2, 1000),
        "number": np.random.randint(0, 100, 1000)
    })
    
    # Mock json leaderboard in an isolated TemporaryDirectory — NEVER overwrite production cache/holdout_results.json (F0-05)
    # (Tạo dữ liệu giả trong thư mục tạm để không bao giờ ghi đè cache/holdout_results.json production)
    import json
    import tempfile
    from pathlib import Path

    orig_cwd = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="m8_integration_") as tmp_dir:
        tmp_cache = Path(tmp_dir) / "cache"
        tmp_cache.mkdir(parents=True, exist_ok=True)
        with open(tmp_cache / "holdout_results.json", "w", encoding="utf-8") as f:
            json.dump({
                "champions": [
                    {"name": "m1_match2_v1", "stream_type": "match2", "net_pnl": 1000},
                    {"name": "m2_match2_v2", "stream_type": "match2", "net_pnl": 900},
                    {"name": "m3_match2_v3", "stream_type": "match2", "net_pnl": 800},
                    {"name": "m1_top2_v1", "stream_type": "top2", "net_pnl": 1000},
                    {"name": "m2_top2_v2", "stream_type": "top2", "net_pnl": 900},
                    {"name": "m3_top2_v3", "stream_type": "top2", "net_pnl": 800},
                ]
            }, f)

        print("✅ [2/4] Đã giả lập dữ liệu Leaderboard & Historical Data trong thư mục tạm cô lập.")

        # 4. Test run_infinite_loop với 1 loop nhỏ
        os.chdir(tmp_dir)
        try:
            from src.strategy.m8_consensus_engineer import build_consensus_matrix, assign_block_ids
            X, y, block_ids = trainer.prepare_m8_features(df_mock, mock_model_loader)

            assert X.shape[1] == 9, f"X phải có 9 cột (features), nhưng thực tế có {X.shape[1]}"
            assert y.shape[1] == 2, f"y phải có 2 cột (targets), nhưng thực tế có {y.shape[1]}"
            assert len(block_ids) == len(df_mock), "block_ids không khớp kích thước với df"

            # Test train một lần thủ công
            X_train, X_val, y_train, y_val = trainer.split_data(X, y, block_ids)
            assert len(X_train) + len(X_val) == len(X), "Split_data bỏ sót dòng"

            model = trainer.train(X_train, y_train, X_val, y_val)
            metrics = trainer.evaluate(model, X_val, y_val)
            print(f"✅ [3/4] Train thành công. Metrics mock: {metrics}")

        except Exception as e:
            print(f"❌ [3/4] Lỗi khi Train Pipeline: {e}")
            import traceback
            traceback.print_exc()
            return
        finally:
            os.chdir(orig_cwd)

    # 5. Test Inference Combo Generator
    from src.strategy.m8_combo_generator import generate_dynamic_combos
    try:
        mock_number_probas = {i: np.random.rand() for i in range(100)}
        combos = generate_dynamic_combos(mock_number_probas)
        assert len(combos) <= 10, f"Combo vượt quá budget cap: {len(combos)}"
        for c in combos:
            assert 2 <= len(c["numbers"]) <= 4, f"Độ dài combo không hợp lệ: {c['numbers']}"
        print(f"✅ [4/4] Sinh Combo thành công: {len(combos)} combos được sinh.")
    except Exception as e:
        print(f"❌ [4/4] Lỗi khi sinh Combo: {e}")
        return
        
    print("🎉 M8 Integration Test passed! [M8 INTEGRATION TEST] ALL PASS ✓")

if __name__ == "__main__":
    test_m8_integration()
