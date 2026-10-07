# -*- coding: utf-8 -*-
"""
daily_series_adapter.py — Adapter chuẩn hóa chuỗi quan sát ngày có Provenance (PR1b / AC-02)
=============================================================================================
Nhiệm vụ (T1.2, T1.3, AC-02):
1. Chuyển đổi trade tickets thành chuỗi ngày {date, pnl_vnd, source, snapshot_hash}.
2. Điền PnL = 0.0 cho các ngày mở thưởng (draw dates) hợp lệ nhưng không có lệnh phát sinh.
3. Chặn cứng Data Leakage: Kiểm tra train_end_date < mọi ngày trong chuỗi holdout/sandbox.
4. Chặn dữ liệu thiếu/unsettled: Nếu có ticket có pnl_vnd là None/NULL -> raise DailySeriesIncompleteError.
5. Gom nhóm nhiều ticket cùng ngày hoặc tuân thủ luật ONCE_PER_DAY cho Combo2.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime


class DataLeakageError(Exception):
    """Lỗi rò rỉ dữ liệu tương lai vào tập huấn luyện."""
    pass


class DailySeriesIncompleteError(Exception):
    """Lỗi chuỗi ngày không hoàn chỉnh hoặc chứa lệnh chưa tất toán."""
    pass


class DailySeriesAdapter:
    """Adapter chuẩn hóa chuỗi PnL hàng ngày cho Viện Kiểm Sát và Reality Gap Evaluator."""

    def build_daily_series(
        self,
        tickets: List[Dict[str, Any]],
        valid_draw_dates: List[str],
        source: str,
        snapshot_hash: str,
        train_end_date: Optional[str] = None,
        settlement_rule: str = "DEFAULT",
    ) -> List[Dict[str, Any]]:
        """
        Xây dựng chuỗi quan sát ngày có provenance đầy đủ và kiểm tra leakage.
        """
        # 1. Kiểm tra Data Leakage
        if train_end_date:
            train_dt = datetime.strptime(train_end_date[:10], "%Y-%m-%d").date()
            for t in tickets:
                t_date_str = str(t.get("date", ""))[:10]
                if t_date_str:
                    t_dt = datetime.strptime(t_date_str, "%Y-%m-%d").date()
                    if train_dt >= t_dt:
                        raise DataLeakageError(
                            f"Data Leakage phát hiện: train_end_date {train_end_date} >= trade date {t_date_str}"
                        )
            for d in valid_draw_dates:
                d_str = str(d)[:10]
                if d_str:
                    d_dt = datetime.strptime(d_str, "%Y-%m-%d").date()
                    if train_dt >= d_dt:
                        raise DataLeakageError(
                            f"Data Leakage phát hiện: train_end_date {train_end_date} >= draw date {d_str}"
                        )

        # 2. Gom nhóm PnL theo ngày
        daily_map: Dict[str, float] = {}
        for t in tickets:
            d_str = str(t.get("date", ""))[:10]
            raw_pnl = t.get("pnl_vnd")
            if raw_pnl is None:
                raise DailySeriesIncompleteError(
                    f"Ticket ngày {d_str} có pnl_vnd là NULL/None (chưa tất toán hoặc không hợp lệ)."
                )
            pnl_val = float(raw_pnl)
            daily_map[d_str] = daily_map.get(d_str, 0.0) + pnl_val

        # 3. Duyệt danh sách các ngày mở thưởng hợp lệ theo thứ tự
        sorted_draws = sorted(set(str(d)[:10] for d in valid_draw_dates))
        series: List[Dict[str, Any]] = []

        for d in sorted_draws:
            # Ngày có draw nhưng không trade -> PnL 0.0
            pnl_vnd = daily_map.get(d, 0.0)
            series.append({
                "date": d,
                "pnl_vnd": pnl_vnd,
                "source": source,
                "snapshot_hash": snapshot_hash,
            })

        return series
