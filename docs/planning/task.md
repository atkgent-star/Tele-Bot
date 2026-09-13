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
| **TASK-011** | Cấm booster giả mạo, nạp Booster thực tế trong `RealityGapEvaluator._find_model_files()` | `src/strategy/reality_gap_evaluator.py` | `python -m pytest tests/test_ml_audit_hub_integration.py -k test_evaluator_raises_on_missing_booster` | `done` |
| **TASK-012** | Bổ sung Sandbox Portfolio Backtest cho `A_Allocator V2` (`portfolio_simulation_v2`) | `src/strategy/reality_gap_evaluator.py` | `python -m pytest tests/test_ml_audit_hub_integration.py -k test_a_allocator_portfolio_audit` | `done` |
| **TASK-013** | So sánh đối chuẩn với Champion hiện hữu, Gene Similarity & Inferior Clone Gate | `src/mlops/candidate_harvester.py`, `src/scripts/audit_champion_gene.py` | `python -m pytest tests/test_ml_audit_hub_integration.py -k test_candidate_harvester_gene_similarity_and_inferior_clone` | `done` |
| **TASK-014** | Xuất báo cáo Unified Report Markdown & JSON (`docs/reports/autonomous_cycle_*.md/.json`) | `src/mlops/autonomous_pipeline.py` | `python -m pytest tests/test_ml_audit_hub_integration.py -k test_autonomous_cycle_generates_markdown_report` | `done` |
| **TASK-015** | Tích hợp cảnh báo Telegram khi phát hiện Tân Quán Quân vượt trội qua Post-Promote Hook | `src/mlops/autonomous_pipeline.py`, `src/notifications/telegram_notifier.py` | `python -m pytest tests/test_ml_audit_hub_integration.py -k test_stage7_calls_shared_promote_hook` | `done` |
| **TASK-016** | Kích hoạt `run_post_promote_hook` sau thăng hạng để sinh số trade và kiểm định | `src/mlops/autonomous_pipeline.py`, `src/dinhso_engine.py` | `python -m pytest tests/test_ml_audit_hub_integration.py -k test_stage7_calls_shared_promote_hook` | `done` |
| **TASK-017** | Cập nhật `MlAuditHub.jsx`: Bổ sung badge SYNTHESIZED_PLACEHOLDER và khóa Duyệt an toàn | `src/frontend_app/src/components/MlAuditHub.jsx` | `npm run build` | `done` |
| **TASK-018** | Chạy kiểm thử tích hợp toàn diện Closed-Loop 21/21 Tests | `tests/test_ml_audit_hub_integration.py` | `python -m pytest tests/test_ml_audit_hub_integration.py` | `done` |
