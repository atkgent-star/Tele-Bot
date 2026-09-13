"""
signal_replay.py — Nguồn chân lý duy nhất cho chuỗi PnL ngày từ dinhso.db (HN3 & MN3).
=====================================================================================
Dùng chung cho cả check_horizon_alignment() trong RealityGapEvaluator và
replay_audit_from_db() trong audit_champion_gene.py.
Triệt tiêu lỗi '2 nguồn chân lý' và đảm bảo lọc chính xác ngày chưa có kết quả (MN3).
"""

import os
import sqlite3
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

logger = logging.getLogger("SignalReplay")


def get_daily_pnl_series(
    model_name: str,
    days: int = 90,
    db_path: str = "dinhso.db",
    region: str = "MB",
) -> List[Dict[str, Any]]:
    """
    HN3 FIX: Nguồn chân lý DUY NHẤT cho chuỗi PnL ngày từ dinhso.db.
    Dùng chung cho cả check_horizon_alignment() và replay_audit_from_db().
    KHÔNG viết SQL trùng ở 2 nơi.

    MN3 FIX: Lọc `actual_numbers IS NOT NULL` / `all_prizes IS NOT NULL`
    để triệt tiêu ngày lag đồng bộ chưa công bố kết quả.

    Returns:
        List[Dict]: [{"date": str, "pnl": float, "has_result": bool, "stake": float}, ...]
    """
    if not os.path.exists(db_path):
        logger.warning(f"[SignalReplay] Database không tồn tại: {db_path}")
        return []

    cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    table_draws = "daily_draws_mt" if region == "MT" else "daily_draws_mn" if region == "MN" else "daily_draws"

    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        # Kiểm tra bảng table_model_signals có tồn tại không
        table_check = c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='table_model_signals'"
        ).fetchone()
        if not table_check:
            conn.close()
            return []

        # Trích xuất base token nhận diện stream
        stream_alias = model_name
        for prefix in ["MB_", "MT_", "MN_"]:
            if stream_alias.startswith(prefix):
                stream_alias = stream_alias[len(prefix):]
        tokens = stream_alias.split("_win_")
        clean_model = tokens[0] if tokens else stream_alias

        # C-4 FIX: Nếu là candidate mới từ staging (có win_ hoặc candidate_), chỉ dùng exact match model_name = ?
        # Tuyệt đối không dùng LIKE fuzzy để tránh gán tín hiệu thua lỗ của model cũ vào candidate mới.
        is_staged_candidate = "win_" in model_name or "candidate_" in model_name

        if is_staged_candidate:
            query = f"""
                SELECT s.date, s.actual_pnl, s.status, s.confidence_score,
                       d.all_prizes, d.special_prize
                FROM table_model_signals s
                LEFT JOIN {table_draws} d ON s.date = d.date
                WHERE s.model_name = ?
                  AND s.date >= ?
                  AND (s.status IS NULL OR s.status NOT IN ('NO_TRADE', 'WAITING'))
                  AND d.all_prizes IS NOT NULL
                ORDER BY s.date ASC
            """
            rows = c.execute(query, (model_name, cutoff)).fetchall()
        else:
            query = f"""
                SELECT s.date, s.actual_pnl, s.status, s.confidence_score,
                       d.all_prizes, d.special_prize
                FROM table_model_signals s
                LEFT JOIN {table_draws} d ON s.date = d.date
                WHERE (s.model_name = ? OR s.model_name = ?)
                  AND s.date >= ?
                  AND (s.status IS NULL OR s.status NOT IN ('NO_TRADE', 'WAITING'))
                  AND d.all_prizes IS NOT NULL
                ORDER BY s.date ASC
            """
            rows = c.execute(query, (model_name, clean_model, cutoff)).fetchall()
        conn.close()

        results = []
        for r in rows:
            all_p = r["all_prizes"]
            has_result = bool(all_p and str(all_p).strip() != "" and str(all_p).strip() != "[]")
            if not has_result:
                # MN3: Bỏ qua ngày chưa có kết quả mở thưởng
                continue

            raw_pnl = r["actual_pnl"]
            pnl_val = float(raw_pnl) if raw_pnl is not None else 0.0
            # Chuẩn hóa đơn vị: nếu pnl trong DB là k VND (ví dụ: 105.0, -5.0), nhân 1000
            if 0 < abs(pnl_val) < 100_000:
                pnl_vnd = pnl_val * 1000.0
            else:
                pnl_vnd = pnl_val

            results.append({
                "date": str(r["date"]),
                "stake": 50000.0,
                "pnl": pnl_vnd,
                "has_result": True,
            })

        return results

    except Exception as e:
        logger.warning(f"[SignalReplay] Lỗi truy vấn chuỗi PnL cho {model_name}: {e}")
        return []
