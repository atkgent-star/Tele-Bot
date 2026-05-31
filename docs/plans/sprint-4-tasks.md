| Task ID | Description | File | Test Command | Status |
|---|---|---|---|---|
| S4-1 | Cập nhật Database Schema thêm Astro Cache | `src/data/database.py` | `python -c "from src.data.database import init_db; init_db()"` | ✅ Done |
| S4-2 | Viết Data Aggregator kéo 730 ngày Vanly | `src/scripts/astro_aggregator.py` | `python -m src.scripts.astro_aggregator` | ✅ Done |
| S4-3 | Cài đặt thư viện ML (xgboost, pandas, sklearn) | `requirements.txt` / CLI | `pip install xgboost pandas scikit-learn` | ✅ Done |
| S4-4 | Viết hàm trích xuất Feature (Feature Engineering) | `src/strategy/feature_engineer.py` | `pytest tests/test_features.py` | ✅ Done |
| S4-5 | Viết kịch bản Train XGBoost & Lưu Model | `src/optimizer/xgboost_trainer.py` | `python -m src.optimizer.xgboost_trainer` | ✅ Done |
| S4-6 | Refactor FastAPI để nhúng file `.pkl` và Predict | `src/api/server.py` | `uvicorn src.api.server:app --reload` | ✅ Done |
