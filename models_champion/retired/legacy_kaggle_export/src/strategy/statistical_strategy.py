"""
TẦNG 1 v2: BỘ LỌC THỐNG KÊ NÂNG CAO (Advanced Statistical Strategy)
Kết hợp 6 tín hiệu (signal) khác nhau để chấm điểm cho 100 số (00-99).

Các tín hiệu:
1. Frequency Score     — Tần suất xuất hiện trong N ngày (Momentum)
2. Hot Window Score    — Tần suất trong 7 ngày gần nhất (Short-term Momentum)
3. Gan Score           — Số ngày vắng mặt (Mean Reversion)
4. Pairs Score         — Tần suất xuất hiện theo CẶP với các số khác (Correlation)
5. Head/Tail Score     — Phân tích chữ số đầu (hàng chục) và chữ số cuối (hàng đơn vị) riêng biệt
6. Streak Score        — Phân tích chuỗi (xuất hiện/vắng mặt liên tục)
"""

import logging
from typing import List, Dict, Any
from collections import defaultdict
from src.data.database import SessionLocal, DailyDraw
import json

logger = logging.getLogger(__name__)


class StatisticalStrategy:
    """
    TẦNG 1 v2: BỘ LỌC THỐNG KÊ NÂNG CAO
    Phân tích dữ liệu lịch sử để tìm ra các con số (00-99) có xác suất nổ cao nhất.
    Sử dụng 6 tín hiệu (signal) kết hợp, có thể điều chỉnh trọng số bởi Optuna.
    """

    def __init__(self, history_days: int = 90):
        self.history_days = history_days

    def _get_historical_data(self, target_date: str) -> List[Dict[str, Any]]:
        """Lấy dữ liệu N ngày TRƯỚC ngày target_date từ Database."""
        db = SessionLocal()
        try:
            draws = db.query(DailyDraw)\
                      .filter(DailyDraw.date < target_date)\
                      .order_by(DailyDraw.date.desc())\
                      .limit(self.history_days)\
                      .all()
            result = []
            for draw in reversed(draws):
                result.append({
                    "date": draw.date,
                    "results": draw.get_all_prizes()
                })
            return result
        finally:
            db.close()

    def _extract_all_lo(self, results: Dict[str, List[str]]) -> List[str]:
        """Lấy 2 chữ số cuối của tất cả 27 giải."""
        lo_list = []
        for prize, numbers in results.items():
            for num in numbers:
                if len(num) >= 2:
                    lo_list.append(num[-2:])
        return lo_list

    def analyze(self, target_date: str, gan_threshold: int = 25,
                hot_window: int = 7,
                w_freq: float = 0.25, w_hot: float = 0.20,
                w_gan: float = 0.15, w_pairs: float = 0.15,
                w_headtail: float = 0.10, w_streak: float = 0.15) -> Dict[str, Any]:
        """
        Phân tích Thống Kê Nâng Cao với 6 tín hiệu.
        Tất cả trọng số (w_*) đều là Hyperparameter để Optuna điều chỉnh.
        """
        history = self._get_historical_data(target_date)
        if not history:
            logger.warning(f"Không có dữ liệu lịch sử trước ngày {target_date}.")
            return {"top_candidates": []}

        total_days = len(history)
        all_numbers = [str(i).zfill(2) for i in range(100)]

        # ═══════════════════════════════════════════════════════════
        # BƯỚC 1: Thu thập dữ liệu thô
        # ═══════════════════════════════════════════════════════════
        freq = defaultdict(int)        # Tần suất xuất hiện (tổng)
        hot_freq = defaultdict(int)    # Tần suất 7 ngày gần nhất
        gan = {n: 0 for n in all_numbers}  # Số ngày liên tục vắng mặt
        daily_sets = []                # Tập hợp số xuất hiện mỗi ngày (dùng cho Pairs)
        appearance_history = {n: [] for n in all_numbers}  # Lịch sử xuất hiện (1/0) mỗi ngày

        # Đếm tần suất chữ số đầu (0-9) và chữ số cuối (0-9)
        head_freq = defaultdict(int)   # Chữ số hàng chục
        tail_freq = defaultdict(int)   # Chữ số hàng đơn vị

        for i, day in enumerate(history):
            daily_lo = self._extract_all_lo(day["results"])
            daily_set = set(daily_lo)
            daily_sets.append(daily_set)
            is_hot = i >= (total_days - hot_window)

            for num in all_numbers:
                count = daily_lo.count(num)
                if count > 0:
                    freq[num] += count
                    if is_hot:
                        hot_freq[num] += count
                    gan[num] = 0
                    appearance_history[num].append(1)
                else:
                    gan[num] += 1
                    appearance_history[num].append(0)

            # Đếm Head/Tail
            for lo in daily_lo:
                head_freq[lo[0]] += 1
                tail_freq[lo[1]] += 1

        # ═══════════════════════════════════════════════════════════
        # BƯỚC 2: Tính từng tín hiệu (Signal) — đã normalize về [0, 100]
        # ═══════════════════════════════════════════════════════════

        # --- Signal 1: Frequency Score (Momentum dài hạn) ---
        max_freq = max(freq.values()) if freq else 1
        freq_scores = {n: (freq[n] / max_freq) * 100 for n in all_numbers}

        # --- Signal 2: Hot Window Score (Momentum ngắn hạn) ---
        max_hot = max(hot_freq.values()) if hot_freq else 1
        hot_scores = {n: (hot_freq[n] / max_hot) * 100 if max_hot > 0 else 0 for n in all_numbers}

        # --- Signal 3: Gan Score (Mean Reversion — "Sắp nổ") ---
        # Dùng phân bố thống kê: Trung bình mỗi số vắng ~3.7 ngày (100/27).
        # Nếu gan > threshold → điểm tăng phi tuyến (quadratic).
        gan_scores = {}
        for n in all_numbers:
            g = gan[n]
            if g >= gan_threshold:
                # Quadratic boost (Center Digit lâu Center Digit mạnh)
                overflow = g - gan_threshold
                gan_scores[n] = min(100, (overflow ** 1.5) * 3)
            else:
                gan_scores[n] = 0

        # --- Signal 4: Pairs Score (Tương quan cặp số) ---
        # Đếm số lần 2 con số xuất hiện CÙNG NGÀY với nhau.
        # Nếu 1 số trong Top Freq xuất hiện nhiều cặp → tăng điểm.
        pair_count = defaultdict(lambda: defaultdict(int))
        for ds in daily_sets:
            ds_list = list(ds)
            for i_idx in range(len(ds_list)):
                for j_idx in range(i_idx + 1, len(ds_list)):
                    a, b = ds_list[i_idx], ds_list[j_idx]
                    pair_count[a][b] += 1
                    pair_count[b][a] += 1

        # Điểm Pairs = Trung bình tần suất cặp với Top 10 số nóng nhất
        top10_hot = sorted(all_numbers, key=lambda n: freq[n], reverse=True)[:10]
        pair_scores = {}
        for n in all_numbers:
            if n in top10_hot:
                # Số nóng nhất thì tính trung bình cặp với các số nóng khác
                avg_pair = sum(pair_count[n][m] for m in top10_hot if m != n) / max(len(top10_hot) - 1, 1)
            else:
                # Số khác thì tính trung bình cặp với top 10
                avg_pair = sum(pair_count[n][m] for m in top10_hot) / max(len(top10_hot), 1)
            pair_scores[n] = avg_pair

        max_pair = max(pair_scores.values()) if pair_scores else 1
        pair_scores = {n: (pair_scores[n] / max_pair) * 100 if max_pair > 0 else 0 for n in all_numbers}

        # --- Signal 5: Head/Tail Score (Phân tích chữ số đầu + cuối) ---
        # Nếu chữ số đầu (head) HOẶC chữ số cuối (tail) đang "nóng" → cộng điểm
        max_head = max(head_freq.values()) if head_freq else 1
        max_tail = max(tail_freq.values()) if tail_freq else 1
        headtail_scores = {}
        for n in all_numbers:
            h_score = (head_freq[n[0]] / max_head) * 50
            t_score = (tail_freq[n[1]] / max_tail) * 50
            headtail_scores[n] = h_score + t_score

        # --- Signal 6: Streak Score (Phân tích chuỗi) ---
        # Nếu số đang "streak hit" (xuất hiện 3+ ngày liên tục gần đây) → boost
        # Nếu số đang "streak miss" (vắng 5+ ngày liên tục gần đây) → boost nhẹ (sắp nổ)
        streak_scores = {}
        for n in all_numbers:
            h = appearance_history[n]
            if not h:
                streak_scores[n] = 0
                continue

            # Đếm streak gần nhất (từ cuối mảng)
            recent = h[-min(14, len(h)):]  # Chỉ xét 14 ngày gần nhất
            recent.reverse()

            hit_streak = 0
            miss_streak = 0
            for val in recent:
                if val == 1:
                    hit_streak += 1
                else:
                    break
            for val in recent:
                if val == 0:
                    miss_streak += 1
                else:
                    break

            # Hit streak → đang nóng (momentum)
            if hit_streak >= 3:
                streak_scores[n] = min(100, hit_streak * 25)
            # Miss streak dài → mean reversion
            elif miss_streak >= 5:
                streak_scores[n] = min(60, miss_streak * 8)
            else:
                streak_scores[n] = 0

        # ═══════════════════════════════════════════════════════════
        # BƯỚC 3: Ensemble — Kết hợp 6 tín hiệu với trọng số
        # ═══════════════════════════════════════════════════════════
        candidates = []
        for n in all_numbers:
            final_score = (
                freq_scores[n] * w_freq +
                hot_scores[n] * w_hot +
                gan_scores[n] * w_gan +
                pair_scores[n] * w_pairs +
                headtail_scores[n] * w_headtail +
                streak_scores[n] * w_streak
            )

            reason_parts = []
            if freq_scores[n] > 70: reason_parts.append(f"HOT({freq[n]})")
            if hot_scores[n] > 70: reason_parts.append(f"7d({hot_freq[n]})")
            if gan_scores[n] > 0: reason_parts.append(f"GAN({gan[n]}d)")
            if pair_scores[n] > 70: reason_parts.append("PAIR")
            if streak_scores[n] > 50: reason_parts.append("STREAK")

            candidates.append({
                "number": n,
                "stat_score": round(final_score, 2),
                "freq": freq[n],
                "hot_freq": hot_freq[n],
                "gan": gan[n],
                "reason": ", ".join(reason_parts) if reason_parts else "base"
            })

        # 4. Sắp xếp lấy Top 15 số cao điểm nhất
        sorted_candidates = sorted(candidates, key=lambda x: x["stat_score"], reverse=True)
        top_15 = sorted_candidates[:15]

        return {
            "history_days_used": len(history),
            "top_candidates": top_15
        }
