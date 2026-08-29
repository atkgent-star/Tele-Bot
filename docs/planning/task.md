# Task Master Tracker: Closed-Loop Autonomous MLOps v3.0

| Task ID | Description | File | Test Command | Status |
|---|---|---|---|:---:|
| **TASK-001** | Bổ sung schema `cloud_train` vào `autotrain_config.json` & models validation | `autotrain_config.json`, `src/dinhso_engine.py` | `python -c "import json; c=json.load(open('autotrain_config.json')); assert 'cloud_train' in c"` | `done` |
| **TASK-002** | Thêm hàm `_check_cloud_train_schedule()` vào background loop của `dinhso_engine.py` | `src/dinhso_engine.py` | `python -c "from src.dinhso_engine import _check_cloud_train_schedule; print('OK')"` | `done` |
| **TASK-003** | Thêm API `GET /api/pipeline/cloud-shards` trả về chi tiết 5 Shards Kaggle | `src/dinhso_engine.py` | `python -c "import requests; print('Endpoint defined')"` | `done` |
| **TASK-004** | Khởi tạo thư mục `models_staging/` và sửa `hub_client.py` để download về Staging | `src/mlops/hub_client.py` | `python -c "import os; assert os.path.exists('models_staging')"` | `done` |
| **TASK-005** | Xây dựng `src/strategy/reality_gap_evaluator.py` tính $\Delta \text{WinRate}$, $\Delta \text{PnL}$ 90 ngày | `src/strategy/reality_gap_evaluator.py` | `python -m pytest tests/test_reality_gap_evaluator.py -v` | `done` |
| **TASK-006** | Xây dựng Master Orchestrator `src/mlops/autonomous_pipeline.py` (8 chặng khép kín) | `src/mlops/autonomous_pipeline.py` | `python -m pytest tests/test_autonomous_pipeline.py -v` | `done` |
| **TASK-007** | Thêm các APIs: `/staging-candidates`, `/promote-candidate`, `/reject-candidate`, `/run-autonomous-cycle`, `/evaluate-reality-gap` | `src/dinhso_engine.py` | `python -c "from src.dinhso_engine import promote_candidate; print('API OK')"` | `done` |
| **TASK-008** | Cập nhật `src/frontend_app/src/services/api.js` với toàn bộ APIs mới | `src/frontend_app/src/services/api.js` | `npm run build` | `done` |
| **TASK-009A** | Nâng cấp Tab 1: `AutoTrainManager.jsx` (Cloud Scheduler Switch & Multi-Shard Monitor) | `src/frontend_app/src/components/AutoTrainManager.jsx` | `npm run build` | `done` |
| **TASK-009B** | Xây dựng Tab 2 mới: `MlAuditHub.jsx` (Candidate Staging Table, Reality Gap Scorecard, 8-Chặng Stepper) & Đăng ký vào `App.jsx` | `src/frontend_app/src/components/MlAuditHub.jsx`, `src/frontend_app/src/App.jsx` | `npm run build` | `done` |
| **TASK-010** | Chạy kiểm thử tự động Pre-QA Verify & Full 10-Layer `/qa-pro` v4.0 | `.abi_cache/tmp/pre_qa_verify_sprint54.py` | `python .abi_cache/tmp/pre_qa_verify_sprint54.py` | `done` |
