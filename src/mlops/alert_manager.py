"""
alert_manager.py — Pipeline Alert Rate-Limiting & Grouping (v1.0)
==================================================================
Gom nhóm thông báo Telegram theo champion_hash trong cửa sổ 15 phút,
ngăn chặn tình trạng spam bão alert (Alert Fatigue).
"""
import time
import logging

logger = logging.getLogger(__name__)

_alert_buffer = {}  # champion_hash -> list of (timestamp, stage, severity, msg)
ALERT_WINDOW_SECS = 900  # 15 phút


def send_pipeline_alert(champion_hash: str, stage: str, msg: str, severity: str = "WARN"):
    """
    Gom alert theo champion_hash trong cửa sổ 15 phút.
    Nếu có cảnh báo CRITICAL -> Flush ngay lập tức.
    """
    now = time.time()
    buf = _alert_buffer.setdefault(champion_hash, [])
    buf.append((now, stage, severity, msg))

    if severity.upper() == "CRITICAL" or (buf and now - buf[0][0] >= ALERT_WINDOW_SECS):
        _flush_alerts(champion_hash)


def _flush_alerts(champion_hash: str):
    """Xả bộ đệm và gửi 1 bản tin tổng hợp lên Telegram."""
    buf = _alert_buffer.pop(champion_hash, [])
    if not buf:
        return
    try:
        from src.pipeline.notifications import send_telegram_message
        has_critical = any(s.upper() == "CRITICAL" for _, _, s, _ in buf)
        icon = "🔴" if has_critical else "🟡"
        summary_lines = [f"• [{sev}] {stage}: {m}" for _, stage, sev, m in buf]
        summary = "\n".join(summary_lines)
        send_telegram_message(f"{icon} [PIPELINE ALARM] Champion {champion_hash[:12]}...\n{summary}")
    except Exception as e:
        logger.warning(f"Lỗi gửi alert tổng hợp Telegram: {e}")
