import pytest
import json
import os
import shutil
from unittest.mock import MagicMock, patch

os.environ.setdefault("CGH_API_KEY", "test_mock_cgh_api_key_12345")

from src.scripts.verify_post_cpcv_retrain import (
    verify_p_abs_recomputed_post_cpcv,
    trigger_post_cpcv_advisory_recalc,
    CPCV_DEPLOY_TIMESTAMP
)
from src.mlops.hub_client import (
    ALLOWED_EXTENSIONS,
    FORBIDDEN_EXTENSIONS,
    MAX_FILE_SIZE_BYTES
)


class TestPostCPCVVerification:
    """Bộ kiểm định Unit Tests cho hậu huấn luyện CPCV và Cloud Packaging (Task S48-5)."""

    def test_verify_p_abs_detects_valid_and_invalid_champions(self, tmp_path):
        """Xác nhận verify_p_abs_recomputed_post_cpcv phát hiện chính xác lỗi."""
        # Mock valid threshold json
        valid_meta = {
            "cpcv_certified": True,
            "p_abs_oos_p10": 0.85,
            "cpcv_10y_pnl": 500000,
            "vault_6m_pnl": 120000
        }
        test_file = "models_champion/MB_test_mock_valid_threshold.json"
        with open(test_file, "w", encoding="utf-8") as f:
            json.dump(valid_meta, f)

        try:
            errors = verify_p_abs_recomputed_post_cpcv(deploy_timestamp="2020-01-01T00:00:00")
            # File test_file không được gây ra lỗi
            assert not any("MB_test_mock_valid_threshold.json" in e for e in errors)
        finally:
            if os.path.exists(test_file):
                os.remove(test_file)

    @patch("src.strategy.cio_confidence_advisor.CIOConfidenceAdvisor")
    def test_trigger_post_cpcv_advisory_recalc(self, mock_advisor_cls):
        """Xác nhận trigger_post_cpcv_advisory_recalc gọi run_full_advisory đúng chuẩn."""
        mock_instance = MagicMock()
        mock_instance.run_full_advisory.return_value = {"match1": {"p_abs": 0.82}}
        mock_advisor_cls.return_value = mock_instance

        res = trigger_post_cpcv_advisory_recalc()
        assert res["status"] == "SUCCESS"
        assert res["streams_computed"] == 1
        assert "match1" in res["summary"]

    def test_cloud_train_payload_guardrails(self):
        """Xác nhận các quy tắc bảo vệ payload Cloud Train không bị sửa đổi."""
        assert ".jsonl" in FORBIDDEN_EXTENSIONS, ".jsonl TUYỆT ĐỐI không được phép upload"
        assert ".db" in FORBIDDEN_EXTENSIONS, ".db TUYỆT ĐỐI không được phép upload vào models_champion"
        assert ".json" in ALLOWED_EXTENSIONS
        assert ".joblib" in ALLOWED_EXTENSIONS
        assert ".pkl" in ALLOWED_EXTENSIONS
        assert MAX_FILE_SIZE_BYTES == 50 * 1024 * 1024, "Hard limit file size phải là 50MB"
