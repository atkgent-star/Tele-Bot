# -*- coding: utf-8 -*-
"""
PrizeContract API (Single Source of Truth for Lottery Draw Results).
Hợp đồng dữ liệu kết quả mở thưởng chuẩn hóa có phiên bản.
Dùng thống nhất từ Scraping -> DB Ingest -> Feature Engineering -> Reality Gap Audit -> Settlement.

Architecture Standards:
- Settlement rule Q1: ONCE_PER_DAY (1 lần/ngày nếu cả 2 số có mặt trong 27 giải hợp lệ).
- Typings: Typed dataclass PrizeResult với prize_set_2d là frozenset.
- Strict Ingest Guard: Không ép kiểu số làm mất số 0 đầu, lọc sạch token rác ngoài ô giải.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Any, Tuple, Iterable, Set
import hashlib
import json
import logging

logger = logging.getLogger("DinhSo.Data.PrizeContract")

PARSER_VERSION = "v2.0.0"

MB_RANK_RULES = {
    "DB": {"count": 1, "len": 5},
    "G1": {"count": 1, "len": 5},
    "G2": {"count": 2, "len": 5},
    "G3": {"count": 6, "len": 5},
    "G4": {"count": 4, "len": 4},
    "G5": {"count": 6, "len": 4},
    "G6": {"count": 3, "len": 3},
    "G7": {"count": 4, "len": 2},
}

TOTAL_MB_PRIZES = 27


@dataclass(frozen=True)
class PrizeResult:
    """
    Typed Data Contract cho kết quả mở thưởng đã được kiểm chứng.
    """
    date: str                               # YYYY-MM-DD
    region: str                             # "MB", "MT", "MN"
    prizes_by_rank: Dict[str, List[str]]    # {"DB": ["76406"], "G7": ["09","15","74","83"], ...}
    prize_set_2d: frozenset                 # frozenset[str] — Suffix 2 chữ số từ 27 giải hợp lệ
    parser_version: str                     # "v2.0.0"
    source: str                             # "primary" | "fallback_daiphat" | "manual"
    provenance_hash: str                    # SHA256 của raw HTML/JSON nguồn
    is_complete: bool                       # True nếu đủ 27 giải đúng hạng (với MB)
    prize_list_2d: Tuple[str, ...] = ()     # Tuple 2D suffixes giữ nguyên số lần lặp đa nháy (27 giải MB)


class PrizeContract:
    """
    Bộ phân tích và xác thực kết quả mở thưởng chuẩn hóa (SSoT).
    """

    @classmethod
    def _compute_hash(cls, payload: Any) -> str:
        """Tính SHA-256 fingerprint của dữ liệu đầu vào."""
        if isinstance(payload, str):
            text = payload
        else:
            try:
                text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
            except Exception:
                text = str(payload)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    @classmethod
    def parse_draw(
        cls,
        date_str: str,
        region: str = "MB",
        raw_prizes: Dict[str, Any] = None,
        source: str = "primary",
        raw_text_payload: Optional[str] = None
    ) -> PrizeResult:
        """
        Phân tích kết quả Match có cấu trúc rank (ví dụ: DB, G1, ..., G7).
        Chỉ chấp nhận các ô số hợp lệ theo đặc tả từng hạng giải.
        """
        raw_prizes = raw_prizes or {}
        provenance = cls._compute_hash(raw_text_payload if raw_text_payload is not None else raw_prizes)

        clean_prizes_by_rank: Dict[str, List[str]] = {}
        all_valid_prizes_list: List[str] = []
        is_all_valid = True

        if region == "MB":
            for rank, rule in MB_RANK_RULES.items():
                expected_count = rule["count"]
                expected_len = rule["len"]

                rank_tokens = raw_prizes.get(rank, [])
                if isinstance(rank_tokens, (str, int)):
                    rank_tokens = [str(rank_tokens)]
                elif isinstance(rank_tokens, (list, tuple)):
                    rank_tokens = [str(t).strip() for t in rank_tokens]
                else:
                    rank_tokens = []

                # Lọc và chuẩn hóa tokens trong hạng giải này
                # Pass 1: Lấy các token đã có độ dài chuẩn
                correct_len_tokens = [
                    t for t in rank_tokens
                    if t.isdigit() and len(t) == expected_len
                ]

                # Pass 2: Nếu đã đủ số lượng giải chuẩn -> lấy đúng số lượng chuẩn (bỏ token rác thừa)
                if len(correct_len_tokens) == expected_count:
                    valid_rank_tokens = correct_len_tokens
                elif rank == "G7" and len(correct_len_tokens) < expected_count:
                    # Trường hợp G7 bị mất số 0 đầu (ví dụ '9' -> '09')
                    # Chỉ pad bù token 1 chữ số khi G7 đang bị thiếu slot và không trùng lặp số đã có (Dedup padded 1-digit token)
                    valid_rank_tokens = list(correct_len_tokens)
                    for t in rank_tokens:
                        if not t.isdigit() or len(t) != 1:
                            continue
                        padded = t.zfill(2)
                        if padded not in valid_rank_tokens:
                            valid_rank_tokens.append(padded)
                            if len(valid_rank_tokens) == expected_count:
                                break
                elif len(correct_len_tokens) > expected_count:
                    # Nếu có nhiều hơn expected_count (ví dụ do lọt cột loto rác ở cuối),
                    # nhưng phần đầu chứa đúng expected_count giải hợp lệ -> lấy đúng expected_count giải đầu tiên
                    valid_rank_tokens = correct_len_tokens[:expected_count]
                else:
                    valid_rank_tokens = correct_len_tokens

                # Kiểm tra số lượng giải trong hạng
                if len(valid_rank_tokens) != expected_count:
                    is_all_valid = False
                    logger.debug(
                        f"[PrizeContract] Lệch số giải {rank} ngày {date_str}: "
                        f"có {len(valid_rank_tokens)}/{expected_count}"
                    )

                clean_prizes_by_rank[rank] = valid_rank_tokens
                all_valid_prizes_list.extend(valid_rank_tokens)

            is_complete = is_all_valid and (len(all_valid_prizes_list) == TOTAL_MB_PRIZES)
        else:
            # Miền Trung / Miền Nam giữ cấu trúc thô, không ép theo schema MB (ngoài phạm vi plan)
            for k, v in raw_prizes.items():
                if isinstance(v, list):
                    clean_prizes_by_rank[k] = [str(item).strip() for item in v if str(item).strip().isdigit()]
                    all_valid_prizes_list.extend(clean_prizes_by_rank[k])
            is_complete = len(all_valid_prizes_list) > 0

        # Trích 2 chữ số cuối (2D suffix) từ danh sách các giải hợp lệ
        list_2d = tuple(p[-2:] for p in all_valid_prizes_list if len(p) >= 2)
        suffixes_2d = set(list_2d)

        return PrizeResult(
            date=date_str,
            region=region,
            prizes_by_rank=clean_prizes_by_rank,
            prize_set_2d=frozenset(suffixes_2d),
            parser_version=PARSER_VERSION,
            source=source,
            provenance_hash=provenance,
            is_complete=is_complete,
            prize_list_2d=list_2d,
        )

    @classmethod
    def parse_flat_tokens(
        cls,
        date_str: str,
        region: str = "MB",
        flat_tokens: Iterable[Any] = None,
        source: str = "primary"
    ) -> PrizeResult:
        """
        Phân tích kết quả từ danh sách token không phân biệt rank (ví dụ từ HTML flat scraper).
        Quy tắc an toàn: Không đoán token 1 chữ số thành '09' khi không rõ slot.
        """
        flat_tokens = flat_tokens or []
        provenance = cls._compute_hash(list(flat_tokens))

        valid_tokens: List[str] = []
        for t in flat_tokens:
            s = str(t).strip()
            # Bỏ token không phải số hoặc token 1 chữ số khi không rõ slot
            if s.isdigit() and len(s) >= 2:
                valid_tokens.append(s)

        list_2d = tuple(p[-2:] for p in valid_tokens if len(p) >= 2)
        suffixes_2d = set(list_2d)

        # Nếu không có thông tin rank thì không thể xác thực 100% is_complete cho MB
        is_complete = (len(valid_tokens) == TOTAL_MB_PRIZES) if region == "MB" else len(valid_tokens) > 0

        return PrizeResult(
            date=date_str,
            region=region,
            prizes_by_rank={"RAW": valid_tokens},
            prize_set_2d=frozenset(suffixes_2d),
            parser_version=PARSER_VERSION,
            source=source,
            provenance_hash=provenance,
            is_complete=is_complete,
            prize_list_2d=list_2d,
        )


def evaluate_combo_settlement(
    combos: List[Tuple[str, str]],
    prize_set_2d: frozenset,
    payout_unit: float = 500000.0,
    cost_unit: float = 50000.0,
) -> Dict[str, Any]:
    """
    Quyết định Q1 (26/09/2026): Settlement = ONCE_PER_DAY.
    1 lần/ngày nếu cả hai số của cặp có mặt trong 27 giải MB hợp lệ (prize_set_2d).
    Không tính nhiều nháy (bỏ nhánh min(hit_counts)).
    """
    total_bets = len(combos)
    total_cost = total_bets * cost_unit

    total_wins = 0
    winning_combos = []

    for pair in combos:
        if len(pair) == 2:
            num1, num2 = str(pair[0]).zfill(2), str(pair[1]).zfill(2)
            if num1 in prize_set_2d and num2 in prize_set_2d:
                total_wins += 1
                winning_combos.append((num1, num2))

    total_revenue = total_wins * payout_unit
    net_pnl = total_revenue - total_cost

    return {
        "status": "SETTLED",
        "settlement_version": "ONCE_PER_DAY",
        "total_bets": total_bets,
        "total_wins": total_wins,
        "total_cost": float(total_cost),
        "total_revenue": float(total_revenue),
        "net_pnl": float(net_pnl),
        "winning_combos": winning_combos,
    }


# ---------------------------------------------------------------------------
# F1-04a: Stream-Specific Settlement Single Source of Truth (AMD-01)
# ---------------------------------------------------------------------------
SETTLEMENT_MULTI_HIT = "MULTI_HIT_PER_NUMBER"
SETTLEMENT_ONCE_PER_DAY = "ONCE_PER_DAY"


def settlement_version_for_stream(stream: str) -> str:
    """Return canonical settlement_version for a stream (MULTI_HIT_PER_NUMBER for match2, ONCE_PER_DAY for combo2/top2)."""
    s = (stream or "").strip().lower()
    return SETTLEMENT_MULTI_HIT if "match2" in s or "match_2" in s else SETTLEMENT_ONCE_PER_DAY


def settle_match2_day(
    selected: Iterable[Any],
    draw_numbers: Iterable[Any],
    payout: float,
    cost: float,
) -> Dict[str, Any]:
    """Settle a single match2 day using multi-hit Counter parity (Chấm điểm 1 ngày match2 theo số lần nổ thực tế)."""
    from collections import Counter

    selected_list = [str(n).strip().zfill(2) for n in (selected or []) if str(n).strip()]
    counts = Counter(str(n).strip().zfill(2) for n in (draw_numbers or []) if str(n).strip())
    hits = sum(int(counts.get(n, 0)) for n in selected_list)
    total_cost = float(len(selected_list) * float(cost))
    total_payout = float(hits * float(payout))
    return {
        "bets": len(selected_list),
        "hits": hits,
        "payout": total_payout,
        "cost": total_cost,
        "net_pnl": total_payout - total_cost,
        "settlement_version": SETTLEMENT_MULTI_HIT,
    }
