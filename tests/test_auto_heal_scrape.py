# -*- coding: utf-8 -*-
"""
Unit tests cho Auto-Heal Engine:
- Smart Incremental Scraper (bulk_scrape)
- save_daily_draw cache isolation
- Startup Auto-Heal Inference
- Scheduled Auto-Heal & Holiday Guard State Machine
"""

import os
import json
import pytest
import asyncio
from datetime import date, timedelta
from unittest.mock import patch, MagicMock, AsyncMock

from src.scripts.bulk_scrape import bulk_scrape
from src.data.database import save_daily_draw
import src.dinhso_engine as engine


# ---------------------------------------------------------------------------
# 1. Tests cho Smart Incremental Scraper (bulk_scrape)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_bulk_scrape_skip_existing():
    """Ngày đã có trong DB → skip, không gọi HTTP request."""
    today = date.today()
    target_dates = [today - timedelta(days=i) for i in range(3)]
    existing_mb = {d.isoformat() for d in target_dates}

    with patch("src.scripts.bulk_scrape.init_db"), \
         patch("src.scripts.bulk_scrape.SessionLocal") as mock_session_cls, \
         patch("src.scripts.bulk_scrape.SequenceScraper.fetch_results", new_callable=AsyncMock) as mock_fetch, \
         patch("src.scripts.bulk_scrape.save_daily_draw") as mock_save, \
         patch("src.scripts.bulk_scrape.FeatureCacheManager") as mock_cache:
        
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        # Mock pre-fetch queries: return all existing
        mock_db.query.return_value.filter.return_value.all.return_value = [(d,) for d in existing_mb]

        stats = await bulk_scrape(days=2, region="MB", skip_existing=True)

        # Vì tất cả các ngày đều đã có trong existing_mb, mock_fetch không được gọi
        assert mock_fetch.call_count == 0
        assert mock_save.call_count == 0
        assert stats["skipped"] >= 3
        assert stats["scraped"] == 0


@pytest.mark.asyncio
async def test_bulk_scrape_scrape_missing():
    """Ngày thiếu trong DB → gọi SequenceScraper và lưu DB với invalidate_cache=False."""
    today = date.today()
    date_str = today.isoformat()

    with patch("src.scripts.bulk_scrape.init_db"), \
         patch("src.scripts.bulk_scrape.SessionLocal") as mock_session_cls, \
         patch("src.scripts.bulk_scrape.SequenceScraper.fetch_results", new_callable=AsyncMock) as mock_fetch, \
         patch("src.scripts.bulk_scrape.save_daily_draw") as mock_save, \
         patch("src.scripts.bulk_scrape.FeatureCacheManager") as mock_cache:

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        # DB rỗng, chưa có ngày nào
        mock_db.query.return_value.filter.return_value.all.return_value = []

        mock_fetch.return_value = {
            "success": True,
            "results": {"DB": ["12345"], "G1": ["67890"]}
        }

        stats = await bulk_scrape(days=0, region="MB", skip_existing=True)

        assert mock_fetch.call_count == 1
        assert mock_save.call_count == 1
        # Phải truyền invalidate_cache=False trong batch
        mock_save.assert_called_with(date_str, {"DB": ["12345"], "G1": ["67890"]}, "MB", invalidate_cache=False)
        assert stats["scraped"] == 1
        # Cache manager invalidate_all được gọi đúng 1 lần sau batch
        mock_cache.return_value.invalidate_all.assert_called_once()


@pytest.mark.asyncio
async def test_bulk_scrape_force_mode():
    """Khi skip_existing=False (force mode) → cào lại cả ngày đã có."""
    today = date.today()
    existing_mb = {today.isoformat()}

    with patch("src.scripts.bulk_scrape.init_db"), \
         patch("src.scripts.bulk_scrape.SessionLocal") as mock_session_cls, \
         patch("src.scripts.bulk_scrape.SequenceScraper.fetch_results", new_callable=AsyncMock) as mock_fetch, \
         patch("src.scripts.bulk_scrape.save_daily_draw") as mock_save, \
         patch("src.scripts.bulk_scrape.FeatureCacheManager"):

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.query.return_value.filter.return_value.all.return_value = [(d,) for d in existing_mb]

        mock_fetch.return_value = {"success": True, "results": {"DB": ["11111"]}}

        stats = await bulk_scrape(days=0, region="MB", skip_existing=False)

        assert mock_fetch.call_count == 1
        assert stats["scraped"] == 1


# ---------------------------------------------------------------------------
# 2. Tests cho save_daily_draw cache isolation
# ---------------------------------------------------------------------------

def test_save_daily_draw_invalidate_cache_param():
    """Kiểm tra cờ invalidate_cache trong save_daily_draw.

    Dùng region_code='MN' để bypass IngestGuard MB (P0.3 chỉ áp dụng cho MB).
    Mục tiêu: xác minh behaviour của tham số invalidate_cache, không phải MB validation.
    """
    with patch("src.data.database.SessionLocal") as mock_session_cls, \
         patch("src.data.feature_cache.FeatureCacheManager") as mock_cache:

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.query.return_value.filter.return_value.first.return_value = None

        # Khi invalidate_cache=False → không gọi invalidate_all
        save_daily_draw("2026-09-25", {"DB": ["12345"]}, region_code="MN", invalidate_cache=False)
        assert mock_cache.return_value.invalidate_all.call_count == 0

        # Khi invalidate_cache=True (mặc định) → gọi invalidate_all
        save_daily_draw("2026-09-25", {"DB": ["12345"]}, region_code="MN", invalidate_cache=True)
        assert mock_cache.return_value.invalidate_all.call_count == 1


# ---------------------------------------------------------------------------
# 3. Tests cho Auto-Heal Startup Inference Hook
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_auto_heal_no_signal():
    """Không có tín hiệu ngày hôm nay → kích hoạt thread post_train_inference_job."""
    with patch("src.pipeline.feature_building._resolve_target_date", return_value="2026-09-25"), \
         patch("src.data.database.SessionLocal") as mock_session_cls, \
         patch("threading.Thread") as mock_thread:

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        # Không tìm thấy signal nào
        mock_db.query.return_value.filter.return_value.all.return_value = []

        await engine._startup_auto_heal_check()

        assert mock_thread.call_count == 1
        mock_thread.return_value.start.assert_called_once()
        kwargs = mock_thread.call_args[1]
        assert kwargs.get("name") == "AutoHealInference"


@pytest.mark.asyncio
async def test_auto_heal_locked_signal():
    """Signal đã có và telegram_sent_at không rỗng → Bỏ qua, không chạy lại."""
    signal_mock = MagicMock()
    signal_mock.telegram_sent_at = "2026-09-25T18:45:00"

    with patch("src.pipeline.feature_building._resolve_target_date", return_value="2026-09-25"), \
         patch("src.data.database.SessionLocal") as mock_session_cls, \
         patch("threading.Thread") as mock_thread:

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.query.return_value.filter.return_value.all.return_value = [signal_mock]

        await engine._startup_auto_heal_check()

        # Không tạo thread chạy inference
        assert mock_thread.call_count == 0


@pytest.mark.asyncio
async def test_auto_heal_unsent_signal():
    """Signal đã có nhưng telegram_sent_at là None → Kích hoạt AutoHealResend."""
    signal_mock = MagicMock()
    signal_mock.telegram_sent_at = None

    with patch("src.pipeline.feature_building._resolve_target_date", return_value="2026-09-25"), \
         patch("src.data.database.SessionLocal") as mock_session_cls, \
         patch("threading.Thread") as mock_thread:

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.query.return_value.filter.return_value.all.return_value = [signal_mock]

        await engine._startup_auto_heal_check()

        assert mock_thread.call_count == 1
        kwargs = mock_thread.call_args[1]
        assert kwargs.get("name") == "AutoHealResend"


# ---------------------------------------------------------------------------
# 4. Tests cho Scheduled Auto-Heal & Holiday Guard State Machine
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_heal_no_draw_holiday(tmp_path):
    """Khi cào về success=False → ghi NO_DRAW_DAY và dừng retry, gửi cảnh báo."""
    state_file = str(tmp_path / "heal_state.json")
    today_str = date.today().isoformat()

    with patch("src.dinhso_engine.HEAL_STATE_FILE", state_file), \
         patch("src.data.database.SessionLocal") as mock_session_cls, \
         patch("src.services.sequence_scraper.SequenceScraper.fetch_results", new_callable=AsyncMock) as mock_fetch, \
         patch("src.dinhso_engine._send_heal_alert") as mock_alert, \
         patch("threading.Thread") as mock_thread:

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        # Chưa có draw, chưa có signal
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_db.query.return_value.filter.return_value.all.return_value = []

        # Cào về thất bại (ngày nghỉ lễ)
        mock_fetch.return_value = {"success": False, "results": {}}

        await engine._run_scheduled_heal_check(checkpoint="23:00")

        # Kiểm tra state file
        assert os.path.exists(state_file)
        with open(state_file) as f:
            st = json.load(f)
        assert st["status"] == "NO_DRAW_DAY"
        assert st["heal_attempts"] == 1
        assert mock_thread.call_count == 0
        assert mock_alert.call_count == 1


@pytest.mark.asyncio
async def test_heal_max_2_attempts(tmp_path):
    """Đã retry >= 2 lần → bỏ qua lần chạy tiếp theo."""
    state_file = str(tmp_path / "heal_state.json")
    today_str = date.today().isoformat()

    # Tạo state với heal_attempts = 2
    initial_state = {
        "date": today_str,
        "heal_attempts": 2,
        "status": "PENDING"
    }
    with open(state_file, "w") as f:
        json.dump(initial_state, f)

    with patch("src.dinhso_engine.HEAL_STATE_FILE", state_file), \
         patch("src.data.database.SessionLocal") as mock_session_cls, \
         patch("threading.Thread") as mock_thread:

        await engine._run_scheduled_heal_check(checkpoint="23:00")

        assert mock_thread.call_count == 0
        assert mock_session_cls.call_count == 0


@pytest.mark.asyncio
async def test_heal_state_reset_00h05(tmp_path):
    """Job lúc 00:05 reset heal_state.json cho ngày mới."""
    state_file = str(tmp_path / "heal_state.json")
    old_state = {
        "date": "2026-09-24",
        "heal_attempts": 2,
        "status": "NO_DRAW_DAY"
    }
    with open(state_file, "w") as f:
        json.dump(old_state, f)

    with patch("src.dinhso_engine.HEAL_STATE_FILE", state_file):
        await engine._heal_state_reset_job()

        with open(state_file) as f:
            new_st = json.load(f)

        assert new_st["date"] == date.today().isoformat()
        assert new_st["heal_attempts"] == 0
        assert new_st["status"] == "PENDING"
