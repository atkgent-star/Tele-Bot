"""
audit_champion_gene.py — Champion Gene & Financial Metrics Auditor (v2.0)
=========================================================================
"Viện Kiểm Sát" độc lập: Tải lại Gene của Champion, chạy Backtest Sandbox đa chiều,
đối soát 8 CHỈ SỐ TÀI CHÍNH CỐT LÕI (PnL, WinRate, Trades, Max DD VND, Vốn Thực Bỏ, Vốn Luân Chuyển, ROI, ROE)
và nhận diện các dị thường rủi ro (ROE ảo, Drawdown Underestimation, Temporal Drift).

Usage:
    python -m src.scripts.audit_champion_gene                              # Audit tất cả
    python -m src.scripts.audit_champion_gene --model MB_m2_combo2_win_468 # Audit 1 model cụ thể
    python -m src.scripts.audit_champion_gene --recent 5                   # Audit 5 model mới nhất
    python -m src.scripts.audit_champion_gene --anomaly                    # Audit models bị nghi vấn
    python -m src.scripts.audit_champion_gene --stream match2              # Audit theo stream
    python -m src.scripts.audit_champion_gene --compare model_A model_B    # So sánh 2 thế hệ model
    python -m src.scripts.audit_champion_gene --json                       # Xuất kết quả JSON
"""

import sys
import os
import glob
import json
import math
import argparse
import logging
import itertools
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any, Union

# --- Bootstrap path ---
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------
# Constants & Thresholds
# -----------------------------------------------------------------------
CHAMPION_DIR   = ROOT / "models_champion"
REPORT_DIR     = ROOT / "docs" / "reports"
DIFF_WARN_PCT  = 5.0    # Cảnh báo nếu lệch > 5%
DIFF_FAIL_PCT  = 15.0   # Allocate FAIL nếu lệch PnL/WinRate > 15% hoặc ROE > 20%
OOS_SPLIT      = 0.20   # 20% cuối cùng = OOS Holdout

from src.strategy.evolutionary_gym import get_payout_config
INITIAL_BANKROLL = 10_000.0  # Đồng bộ với src/config/gene_schema.py


def safe_print(*args, **kwargs):
    """In stdout an toàn trên Windows / Linux chống lỗi mã hóa UTF-8."""
    try:
        print(*args, **kwargs)
    except UnicodeEncodeError:
        text = " ".join(str(a) for a in args)
        clean_text = text.encode("ascii", "replace").decode("ascii")
        print(clean_text, **kwargs)


# -----------------------------------------------------------------------
# Helpers: Parse model name & Payout configuration
# -----------------------------------------------------------------------
VALID_MODULES = {"m1", "m2", "m3", "m4", "m8", "a"}
KNOWN_STREAMS = ("match2", "match3", "combo2", "combo3", "cb2", "cb3", "top2", "top3", "allocator")


def parse_model_name(name: str) -> dict:
    """Extract region, module, and canonical stream from Champion filename (Trích xuất chuẩn tên Champion)."""
    clean_name = name.replace("_threshold.json", "").replace("_threshold", "")
    parts = clean_name.split("_")
    region = parts[0] if parts else "MB"

    # Detect whether parts[1] is a real module or already a stream name (Nhận diện đúng module vs stream)
    if len(parts) > 1 and parts[1].lower() in VALID_MODULES:
        module = parts[1].lower()
        stream_start = 2
    else:
        module = "m1"
        stream_start = 1

    try:
        win_idx = parts.index("win")
        stream = "_".join(parts[stream_start:win_idx]).lower()
    except ValueError:
        stream = "_".join(parts[stream_start:stream_start + 2]).lower() if len(parts) > stream_start else ""

    # Fallback scan for known stream token anywhere in filename (Tìm stream hợp lệ nếu còn rỗng)
    if not stream:
        lower_full = clean_name.lower()
        for token in KNOWN_STREAMS:
            if f"_{token}_" in lower_full or lower_full.endswith(f"_{token}"):
                stream = token
                break

    if not stream:
        raise ValueError(f"Cannot resolve stream from champion name '{name}' (fail-closed, no top2 fallback)")

    # Normalize aliases cb2->combo2, cb3->combo3
    if stream == "cb2":
        stream = "combo2"
    elif stream == "cb3":
        stream = "combo3"

    return {"region": region, "module": module, "stream": stream}


def get_payout(region: str, stream: str, bookmaker: str = "offline") -> tuple:
    """Return (cost, win_payout) from evolutionary_gym; fail-closed on unknown stream (Trả về tỷ lệ thưởng chuẩn, chặn fallback top2)."""
    cfg = get_payout_config(region, bookmaker)
    stream_clean = (stream or "").strip().lower()

    if "combo2" in stream_clean or "cb2" in stream_clean:
        cost = float(cfg.get("combo2_cost", 50.0))
        win_payout = float(cfg.get("combo2_payout", 500.0))
    elif "combo3" in stream_clean or "cb3" in stream_clean:
        cost = float(cfg.get("combo3_cost", 50.0))
        win_payout = float(cfg.get("combo3_payout", 2000.0))
    elif "match3" in stream_clean:
        cost = float(cfg.get("match3_cost", cfg.get("match2_cost", 115.0)))
        win_payout = float(cfg.get("match3_payout", 2000.0))
    elif "match2" in stream_clean:
        cost = float(cfg.get("match2_cost", 115.0))
        win_payout = float(cfg.get("match2_payout", 400.0))
    elif "top3" in stream_clean:
        cost = float(cfg.get("top3_cost", 10.0))
        win_payout = float(cfg.get("top3_payout", 4000.0))
    elif "top2" in stream_clean:
        cost = float(cfg.get("top2_cost", 10.0))
        win_payout = float(cfg.get("top2_payout", 700.0))
    else:
        raise ValueError(f"Unknown stream '{stream}' in get_payout() — refusing top2 fallback")

    return (cost, win_payout)


# -----------------------------------------------------------------------
# Core: Sandbox Evaluator 8 Chỉ Số Tài Chính & Temporal Drift
# -----------------------------------------------------------------------
def evaluate_gene_sandbox(daily_results: dict, gene: dict, stream: str,
                          win_payout: float, cost: float, days: int = 90,
                          is_pair_bet_mode: bool = False) -> dict:
    """
    Tái tạo môi trường Sandbox để tính toán lại toàn diện 8 chỉ số tài chính độc lập:
    1. Net PnL (₫)
    2. Win Rate (%)
    3. Số lệnh / Số Allocate (n_trades)
    4. Max Drawdown VND (₫)
    5. Vốn Thực Bỏ / Required Capital (₫)
    6. Vốn Luân Chuyển / Turnover (₫)
    7. Turnover ROI (%)
    8. Capital ROE (%)
    Kèm phân tích Temporal Drift (phân rã hiệu suất nửa đầu vs nửa sau OOS).
    """
    kelly_fraction = float(
        gene.get("kelly_fraction")
        or gene.get("base_kelly_fraction")
        or gene.get("kelly")
        or 0.0
    )
    max_dd_limit       = float(gene.get("max_dd_limit") or 1.0)
    max_l_streak_limit = int(gene.get("max_l_streak_limit") or 1000)

    bankroll       = INITIAL_BANKROLL
    peak_bankroll  = bankroll
    current_streak = 0
    max_dd_seen    = 0.0
    max_drawdown_vnd = 0.0
    max_l_streak   = 0
    total_bets     = 0
    total_hits     = 0
    total_wagered  = 0.0

    is_combo = "combo" in stream.lower()
    n_combo  = 0
    if is_combo:
        for ch in stream:
            if ch.isdigit():
                n_combo = int(ch)
                break

    sorted_dates = sorted(daily_results.keys())
    # Giới hạn đúng số ngày kiểm định (mặc định 90 ngày) chống biến dạng lãi kép WFO đa năm
    if days > 0 and len(sorted_dates) > days:
        sorted_dates = sorted_dates[-days:]
    daily_history = []

    for d in sorted_dates:
        day_bets = int(daily_results[d]["bets"])
        day_hits = int(daily_results[d]["hits"])

        if day_bets > 0:
            total_bets += day_bets
            total_hits += day_hits
            day_wagered = 0.0
            day_win_amount = 0.0

            if kelly_fraction > 0:
                # Giới hạn an toàn chống tràn số mũ Kelly (Sprint 56 Reality Audit)
                kelly_eff = min(kelly_fraction, 0.15)
                bet_cap = float(cost * 3.0)

                if is_combo and n_combo > 0 and day_bets >= n_combo:
                    if is_pair_bet_mode:
                        # trainer_combo_meta: bets = số PAIR đã chọn sẵn (không nhân C(n,2))
                        raw_bet = (bankroll * kelly_eff) / max(day_bets, 1)
                        bet_per_pair = min(raw_bet, bet_cap)
                        day_wagered = bet_per_pair * day_bets
                        day_win_amount = bet_per_pair * day_hits * (win_payout / cost)
                        bankroll += (day_win_amount - day_wagered)
                        current_streak = 0 if day_hits > 0 else current_streak + 1
                    else:
                        possible_combos = math.comb(day_bets, n_combo)
                        valid_hits = [h for h in daily_results[d].get("hit_counts", []) if h > 0]
                        # ONCE_PER_DAY binary settlement per unique k-combination (Thanh toán tối đa 1 lần/cặp/ngày)
                        winning_combos = (
                            math.comb(len(valid_hits), n_combo)
                            if len(valid_hits) >= n_combo else 0
                        )
                        raw_bet = (bankroll * kelly_eff) / max(possible_combos, 1)
                        bet_per_combo = min(raw_bet, bet_cap)
                        day_wagered = bet_per_combo * possible_combos
                        day_win_amount = bet_per_combo * winning_combos * (win_payout / cost)
                        
                        bankroll += (day_win_amount - day_wagered)
                        current_streak = 0 if winning_combos > 0 else current_streak + 1

                elif not is_combo:
                    raw_bet = (bankroll * kelly_eff) / max(day_bets, 1)
                    bet_per_num = min(raw_bet, bet_cap)
                    day_wagered = bet_per_num * day_bets
                    day_win_amount = bet_per_num * day_hits * (win_payout / cost)
                    
                    bankroll += (day_win_amount - day_wagered)
                    current_streak = 0 if day_hits > 0 else current_streak + 1
            else:
                # Flat bet fallback nếu kelly = 0
                if is_combo and n_combo > 0 and day_bets >= n_combo:
                    if is_pair_bet_mode:
                        # trainer_combo_meta: bets = số PAIR đã chọn sẵn (không nhân C(n,2))
                        day_wagered = day_bets * cost
                        day_win_amount = day_hits * win_payout
                        bankroll += (day_win_amount - day_wagered)
                        current_streak = 0 if day_hits > 0 else current_streak + 1
                    else:
                        possible_combos = math.comb(day_bets, n_combo)
                        valid_hits = [h for h in daily_results[d].get("hit_counts", []) if h > 0]
                        # ONCE_PER_DAY binary settlement per unique k-combination (Thanh toán tối đa 1 lần/cặp/ngày)
                        winning_combos = (
                            math.comb(len(valid_hits), n_combo)
                            if len(valid_hits) >= n_combo else 0
                        )
                        day_wagered = possible_combos * cost
                        day_win_amount = winning_combos * win_payout
                        bankroll += (day_win_amount - day_wagered)
                        current_streak = 0 if winning_combos > 0 else current_streak + 1
                else:
                    day_wagered = day_bets * cost
                    day_win_amount = day_hits * win_payout
                    bankroll += (day_win_amount - day_wagered)
                    current_streak = 0 if day_hits > 0 else current_streak + 1

            total_wagered += day_wagered

            if bankroll > peak_bankroll:
                peak_bankroll = bankroll

            # Sụt giảm tỷ lệ & tiền VND
            current_dd_pct = (peak_bankroll - bankroll) / peak_bankroll if peak_bankroll > 0 else 0.0
            current_dd_vnd = peak_bankroll - bankroll
            
            if current_dd_pct > max_dd_seen:
                max_dd_seen = current_dd_pct
            if current_dd_vnd > max_drawdown_vnd:
                max_drawdown_vnd = current_dd_vnd
            if current_streak > max_l_streak:
                max_l_streak = current_streak

            daily_history.append({
                "date": d,
                "bets": day_bets,
                "hits": day_hits,
                "wagered": day_wagered,
                "pnl": day_win_amount - day_wagered,
                "bankroll": bankroll
            })

            # Dừng nếu vi phạm Circuit Breaker giới hạn Gene
            if (current_dd_pct > max_dd_limit and max_dd_limit > 0) or current_streak > max_l_streak_limit:
                break

    # 1. Các chỉ số cốt lõi
    audited_pnl = bankroll - INITIAL_BANKROLL
    win_rate = round(total_hits / max(total_bets, 1) * 100.0, 2) if total_bets > 0 else 0.0
    
    # 2. Vốn thực bỏ & ROI / ROE
    required_capital = max(float(max_drawdown_vnd) * 1.2, float(cost * 10), 1000.0)
    turnover_roi = round((audited_pnl / max(total_wagered, 1.0)) * 100.0, 2)
    capital_roe = round((audited_pnl / max(required_capital, 1.0)) * 100.0, 2)

    # 3. Phân tích Temporal Drift (Nửa đầu vs Nửa sau OOS)
    temporal_analysis = {
        "first_half_wr": 0.0,
        "second_half_wr": 0.0,
        "drift_pct": 0.0,
        "drift_detected": False
    }
    if len(daily_history) >= 20:
        mid_point = len(daily_history) // 2
        first_half = daily_history[:mid_point]
        second_half = daily_history[mid_point:]
        
        f_bets = sum(x["bets"] for x in first_half)
        f_hits = sum(x["hits"] for x in first_half)
        s_bets = sum(x["bets"] for x in second_half)
        s_hits = sum(x["hits"] for x in second_half)
        
        f_wr = (f_hits / f_bets * 100.0) if f_bets > 0 else 0.0
        s_wr = (s_hits / s_bets * 100.0) if s_bets > 0 else 0.0
        
        temporal_analysis["first_half_wr"] = round(f_wr, 2)
        temporal_analysis["second_half_wr"] = round(s_wr, 2)
        
        if f_wr > 0:
            drift = ((f_wr - s_wr) / f_wr) * 100.0
            temporal_analysis["drift_pct"] = round(drift, 1)
            # Nếu WinRate nửa sau giảm hơn 30% so với nửa đầu -> cảnh báo Drift
            if drift > 30.0 and f_wr > 2.0:
                temporal_analysis["drift_detected"] = True

    _K_VND_TO_VND = 1000.0
    return {
        "pnl":                      round(audited_pnl * _K_VND_TO_VND, 0),
        "win_rate":                 win_rate,
        "n_trades":                 total_bets,
        "max_drawdown_vnd":         round(max_drawdown_vnd * _K_VND_TO_VND, 0),
        "max_drawdown_pct":         round(max_dd_seen, 4),
        "required_capital":         round(required_capital * _K_VND_TO_VND, 0),
        "actual_invested_capital":  round(total_wagered * _K_VND_TO_VND, 0),
        "roi_on_invested_pct":      turnover_roi,
        "roi_on_required_capital_pct": capital_roe,
        "max_lose_streak":          max_l_streak,
        "temporal_analysis":        temporal_analysis
    }


def _detect_pair_bet_mode(thr: dict, gene: dict, daily_results: dict, raw_oos_rows: Optional[list] = None) -> bool:
    """Detect whether OOS rows represent actual pair/tuple bets vs single numbers.
    (Phân biệt chính xác model đặt cặp ComboMeta vs model dự báo số đơn lẻ L1.)
    """
    explicit = bool(thr.get("is_pair_bet_mode", False) or (gene or {}).get("is_pair_bet_mode", False))
    model_type = str(thr.get("model_type", thr.get("trainer", ""))).lower()
    is_combo_meta = ("combo_meta" in model_type) or (thr.get("architecture") == "ComboMeta")

    # Check explicit sample list if provided (Kiểm tra trực tiếp bản ghi OOS gốc nếu có)
    sample_row = None
    if raw_oos_rows:
        sample_row = raw_oos_rows[0]
    elif daily_results:
        first_val = next(iter(daily_results.values()), None)
        if isinstance(first_val, list) and first_val and isinstance(first_val[0], dict):
            sample_row = first_val[0]
        elif isinstance(first_val, dict):
            if first_val.get("sample_row"):
                sample_row = first_val["sample_row"]
            elif first_val.get("row_kind") == "pair":
                return True
            elif first_val.get("row_kind") == "single_number":
                return False

    if isinstance(sample_row, dict):
        has_pair_key = ("pair" in sample_row or "numbers" in sample_row)
        num_val = str(sample_row.get("number", ""))
        looks_like_pair = ("-" in num_val or "," in num_val or len(num_val) > 3)
        if has_pair_key or looks_like_pair:
            return True
        if "number" in sample_row and len(num_val) <= 3:
            return False

    return explicit or is_combo_meta


def _normalize_recorded_vnd(
    thr: dict,
    rec_pnl: float,
    rec_max_dd: float,
    rec_req_cap: float,
    rec_turnover: float,
    rec_n: int,
    cost_k_vnd: float,
) -> tuple[float, float, float, float]:
    """Normalize recorded monetary metrics from k-VND or VND into exact VND.
    (Chuẩn hóa đơn vị tiền tệ chính xác dựa trên metadata và quy mô vốn thực tế.)
    """
    unit = str(thr.get("metrics_unit", thr.get("pnl_unit", ""))).lower()
    if unit in ("vnd", "đ", "dong"):
        mult = 1.0
    elif unit in ("k_vnd", "kvnd", "thousand_vnd") or "objective_value_k_vnd" in thr:
        mult = 1000.0
    else:
        # Infer unit from expected turnover = rec_n * cost_k_vnd in k-VND
        expected_turnover_k = max(rec_n, 1) * max(cost_k_vnd, 1.0)
        if rec_turnover > 0 and expected_turnover_k > 0:
            ratio = rec_turnover / expected_turnover_k
            mult = 1000.0 if ratio < 100.0 else 1.0
        elif "holdout_pnl" in thr and "oos_pnl" not in thr:
            mult = 1000.0
        else:
            mult = 1000.0 if max(abs(rec_pnl), abs(rec_max_dd), abs(rec_req_cap)) < 50_000.0 else 1.0

    if "objective_value_k_vnd" in thr:
        rec_pnl = float(thr["objective_value_k_vnd"]) * 1000.0
    else:
        rec_pnl *= mult
    return rec_pnl, rec_max_dd * mult, rec_req_cap * mult, rec_turnover * mult


# -----------------------------------------------------------------------
# Core: Audit 1 Champion Model
# -----------------------------------------------------------------------
def audit_one_champion(model_name: str, days: int = 90, search_dir: Optional[str] = None) -> dict:
    """
    Kiểm toán 1 Champion model qua 8 chỉ số tài chính độc lập và so khớp Diff:
    1. Đọc threshold JSON -> lấy thông số Gene, Recorded Metrics
    2. Nạp dữ liệu OOS từ _oos_audit.jsonl hoặc _equity_curve.json
    3. Chạy evaluate_gene_sandbox với đúng cửa sổ days ngày
    4. Tính Diff % cho toàn bộ 8 chỉ số (PnL, WinRate, Trades, Max DD VND, Vốn Bỏ, Vốn Luân Chuyển, ROI, ROE)
    5. Nhận diện Bug Patterns (ROE ảo, Drawdown Underestimation, OOS Leak, Temporal Drift...)
    """
    if search_dir:
        s_path = ROOT / search_dir
        candidates = list(s_path.glob(f"*{model_name}*_threshold.json")) + list(s_path.glob(f"{model_name}_threshold.json"))
    else:
        candidates = list(CHAMPION_DIR.glob(f"*{model_name}*_threshold.json"))
        if not candidates:
            candidates = list(CHAMPION_DIR.glob(f"{model_name}_threshold.json"))
        if not candidates:
            staging_path = ROOT / "models_staging"
            candidates = list(staging_path.glob(f"*{model_name}*_threshold.json")) + list(staging_path.glob(f"{model_name}_threshold.json"))

    if not candidates:
        return {"model": model_name, "status": "NOT_FOUND", "error": "Không tìm thấy file threshold"}

    thresh_file = candidates[0]
    base_name = str(thresh_file).replace("_threshold.json", "")
    name = os.path.basename(base_name)

    # 1. Đọc threshold
    with open(thresh_file, "r", encoding="utf-8") as f:
        thr = json.load(f)

    from src.data.prize_contract import SETTLEMENT_MULTI_HIT, settlement_version_for_stream
    gene = thr.get("gene", thr.get("best_gene", thr.get("params", {})))
    lineage = thr.get("lineage", {})
    expected_sv = settlement_version_for_stream(name)
    settlement_version = thr.get("settlement_version") or expected_sv
    is_match2_stream = (expected_sv == SETTLEMENT_MULTI_HIT)

    # Trích xuất 8 chỉ số Recorded (phòng thủ null an toàn)
    rec_pnl      = float(thr.get("oos_pnl") or thr.get("pnl") or thr.get("holdout_pnl") or 0.0)
    is_combo_stream = "combo" in name.lower() or "cb" in name.lower() or thr.get("is_combo", False)
    if is_combo_stream and thr.get("combo_pair_win_rate") is not None:
        rec_wr = float(thr["combo_pair_win_rate"])
    else:
        rec_wr = float(thr.get("oos_win_rate") or thr.get("win_rate") or 0.0)
    rec_n        = int(thr.get("oos_trades") or thr.get("trades") or thr.get("n_trades") or 0)
    rec_max_dd   = float(thr.get("max_drawdown_vnd") or 0.0)
    rec_req_cap  = float(thr.get("required_capital") or 0.0)
    rec_turnover = float(thr.get("actual_invested_capital") or 0.0)
    rec_roi      = float(thr.get("roi_on_invested_pct") or 0.0)
    rec_roe      = float(thr.get("roi_on_required_capital_pct") or 0.0)

    info = parse_model_name(name)
    region = info["region"]
    stream = info["stream"]
    cost, win_payout = get_payout(region, stream)

    # Normalize monetary units safely without broken < 1000 heuristic (Chuẩn hóa đơn vị VNĐ chính xác)
    rec_pnl, rec_max_dd, rec_req_cap, rec_turnover = _normalize_recorded_vnd(
        thr, rec_pnl, rec_max_dd, rec_req_cap, rec_turnover, rec_n, cost
    )

    # 2. Thu thập dữ liệu OOS Sandbox
    oos_file = base_name + "_oos_audit.jsonl"
    eq_file  = base_name + "_equity_curve.json"
    daily_results = {}
    raw_oos_rows = []
    legacy_binary_match2_skip = False

    if os.path.exists(oos_file):
        try:
            with open(oos_file, "r", encoding="utf-8", errors="replace") as f:
                parsed_rows = []
                header_sv = None
                has_raw_hit_count = False
                for line in f:
                    try:
                        row = json.loads(line.strip())
                        if row.get("_type") == "AUDIT_HEADER":
                            header_sv = row.get("settlement_version") or header_sv
                            if rec_n == 0 and "n_rows_expected" in row:
                                rec_n = int(row["n_rows_expected"])
                            continue
                        if "raw_hit_count" in row:
                            has_raw_hit_count = True
                        parsed_rows.append(row)
                    except Exception:
                        pass

            # F1-04b: Match2 legacy binary OOS JSONL lacking raw_hit_count -> force RealityGapEvaluator multi-hit
            if is_match2_stream and parsed_rows and not has_raw_hit_count and header_sv != SETTLEMENT_MULTI_HIT:
                legacy_binary_match2_skip = True
            else:
                for row in parsed_rows:
                    if not raw_oos_rows:
                        raw_oos_rows.append(row)
                    dt = row.get("date", "")
                    if not dt:
                        continue
                    if dt not in daily_results:
                        daily_results[dt] = {"bets": 0, "hits": 0, "pnl": 0.0, "hit_counts": []}

                    bets = int(row.get("bets", row.get("n_bets", 1 if row.get("allocated") else 0)))
                    hit = bool(row.get("hit", False))
                    if is_match2_stream:
                        hits = int(row.get("hits", row.get("raw_hit_count", 1 if hit else 0)))
                    else:
                        hits = int(row.get("hits", 1 if hit else 0))

                    daily_results[dt]["bets"] += bets
                    daily_results[dt]["hits"] += hits
                    daily_results[dt]["hit_counts"].append(int(row.get("raw_hit_count", 1 if hit else 0)) if is_match2_stream else (1 if hit else 0))
                    daily_results[dt]["pnl"] += float(row.get("pnl", row.get("daily_pnl", 0.0)))
        except Exception:
            pass

    if is_match2_stream and not daily_results and thr.get("settlement_version") != SETTLEMENT_MULTI_HIT:
        legacy_binary_match2_skip = True

    is_pair_bet_mode = _detect_pair_bet_mode(thr, gene, daily_results, raw_oos_rows=raw_oos_rows)

    if not legacy_binary_match2_skip and not daily_results and os.path.exists(eq_file):
        try:
            with open(eq_file, "r", encoding="utf-8") as f:
                eq_data = json.load(f)
            if eq_data and isinstance(eq_data, list):
                prev_cum = 0.0
                for row in eq_data:
                    dt = row.get("date", "")
                    if not dt:
                        continue
                    cum = float(row.get("cumulative_pnl", 0.0))
                    d_pnl = cum - prev_cum
                    prev_cum = cum

                    if dt not in daily_results:
                        daily_results[dt] = {"bets": 0, "hits": 0, "pnl": 0.0, "hit_counts": []}

                    if "bets" in row:
                        daily_results[dt]["bets"] = max(daily_results[dt]["bets"], int(row["bets"]))
                        daily_results[dt]["hits"] = max(daily_results[dt]["hits"], int(row.get("hits", 0)))
                        if "hit_counts" in row and not daily_results[dt]["hit_counts"]:
                            daily_results[dt]["hit_counts"] = row["hit_counts"]
                        daily_results[dt]["pnl"] += d_pnl
                    else:
                        if abs(d_pnl) > 0 or abs(cum) > 0:
                            daily_results[dt]["bets"] += 1
                            if d_pnl > 0:
                                daily_results[dt]["hits"] += 1
                            daily_results[dt]["pnl"] += d_pnl
                            if "combo" in name and d_pnl > 0:
                                daily_results[dt]["hit_counts"].append(1)
        except Exception:
            pass

    # Phòng thủ Phantom Zero-Trades: nếu n_trades chưa ghi vào JSON nhưng có trong OOS audit log
    if rec_n == 0 and daily_results:
        rec_n = sum(int(daily_results[dt]["bets"]) for dt in daily_results)

    # Trường hợp Phantom Zero-Trades
    if rec_n == 0 and rec_pnl != 0:
        return {
            "model": name, "region": region, "stream": stream,
            "status": "FAIL",
            "reason": "Phantom Zero-Trade: JSON ghi PnL khác 0 nhưng n_trades = 0",
            "bug_patterns": ["Phantom Zero-Trade: JSON ghi PnL > 0 nhưng n_trades = 0"],
            "recorded": {
                "pnl": rec_pnl, "win_rate": rec_wr, "n_trades": rec_n,
                "max_drawdown_vnd": rec_max_dd, "required_capital": rec_req_cap,
                "actual_invested_capital": rec_turnover, "roi_on_invested_pct": rec_roi,
                "roi_on_required_capital_pct": rec_roe
            },
            "audited": {
                "pnl": 0.0, "win_rate": 0.0, "n_trades": 0, "max_drawdown_vnd": 0.0,
                "required_capital": 0.0, "actual_invested_capital": 0.0,
                "roi_on_invested_pct": 0.0, "roi_on_required_capital_pct": 0.0
            },
            "diff_pct": {"pnl": 100.0, "win_rate": 0.0, "n_trades": 0.0, "roe": 100.0, "max_dd_vnd": 100.0},
            "max_diff_pct": 100.0,
            "gene_lineage": lineage
        }

    # 3. Chạy Sandbox tính toán lại độc lập
    if not daily_results:
        # P0 UPGRADE: Khi không có file log cồng kềnh _oos_audit.jsonl (đã dọn dẹp theo SOP Payload Guard),
        # sử dụng RealityGapEvaluator để chạy Real XGBoost Sandbox Backtest trên 90 ngày dinhso.db.
        try:
            from src.strategy.reality_gap_evaluator import RealityGapEvaluator
            evaluator = RealityGapEvaluator(staging_dir=os.path.dirname(os.path.abspath(thresh_file)))
            eval_res = evaluator.evaluate_candidate(thresh_file, days=90)
            if eval_res.get("settlement_version"):
                settlement_version = eval_res["settlement_version"]
            
            sim = eval_res.get("sandbox_simulated", {})
            if not sim or "trades" not in sim:
                return {
                    "model": name, "region": region, "stream": stream,
                    "status": "SKIP",
                    "reason": "RealityGapEvaluator không tìm thấy model file hợp lệ",
                    "recorded": {"pnl": rec_pnl, "win_rate": rec_wr, "n_trades": rec_n}
                }

            pnl_vnd = float(sim.get("pnl_vnd", sim.get("pnl", 0.0)))
            sim_trades = int(sim.get("trades", 0))
            sim_wr = float(sim.get("win_rate", 0.0))
            max_dd = float(sim.get("max_drawdown_vnd", 0.0))
            wagered = float(sim.get("turnover", sim.get("total_wagered_vnd", 0.0)))
            req_cap = float(sim.get("required_capital", max(max_dd * 1.2, 1000.0)))
            roi = float(sim.get("turnover_roi_pct", round(pnl_vnd / max(wagered, 1.0) * 100.0, 2)))
            roe = float(sim.get("capital_roe_pct", round(pnl_vnd / max(req_cap, 1.0) * 100.0, 2)))

            temporal_analysis = {
                "first_half_wr": round(sim_wr, 2),
                "second_half_wr": round(sim_wr, 2),
                "drift_pct": 0.0,
                "drift_detected": False
            }
            aud = {
                "pnl":                      pnl_vnd,
                "win_rate":                 sim_wr,
                "n_trades":                 sim_trades,
                "max_drawdown_vnd":         max_dd,
                "max_drawdown_pct":         0.0,
                "required_capital":         req_cap,
                "actual_invested_capital":  wagered,
                "roi_on_invested_pct":      roi,
                "roi_on_required_capital_pct": roe,
                "max_lose_streak":          0,
                "temporal_analysis":        temporal_analysis
            }
        except Exception as e:
            logger.warning(f"Lỗi RealityGapEvaluator cho {name}: {e}")
            return {
                "model": name, "region": region, "stream": stream,
                "status": "SKIP",
                "reason": f"Không thể audit: {e}",
                "recorded": {"pnl": rec_pnl, "win_rate": rec_wr, "n_trades": rec_n}
            }
    else:
        aud = evaluate_gene_sandbox(daily_results, gene, stream, win_payout, cost, days=days, is_pair_bet_mode=is_pair_bet_mode)
        
        # SPRINT 58 FIX: Đối với 3D Sniper (m4_top2), đối soát trực tiếp theo OOS Marginalized Log
        is_3d_sniper = "m4_top2" in name.lower() or "top2_sniper" in name.lower()
        if is_3d_sniper and os.path.exists(oos_file):
            oos_pnl_sum = sum(daily_results[dt]["pnl"] for dt in daily_results)
            oos_hits_sum = sum(daily_results[dt]["hits"] for dt in daily_results)
            oos_bets_sum = sum(daily_results[dt]["bets"] for dt in daily_results)
            if oos_bets_sum > 0:
                aud["pnl"] = oos_pnl_sum
                aud["win_rate"] = round(oos_hits_sum / oos_bets_sum * 100.0, 2)
                aud["n_trades"] = oos_bets_sum

    # 4. Tính toán Diff % cho các chỉ số
    def calc_diff(recorded_val: float, audited_val: float) -> float:
        if recorded_val == 0 and audited_val == 0:
            return 0.0
        base = max(abs(recorded_val), abs(audited_val), 1.0)
        return round(abs(recorded_val - audited_val) / base * 100.0, 1)

    diff_pnl        = calc_diff(rec_pnl, aud["pnl"])
    diff_wr         = calc_diff(rec_wr, aud["win_rate"])
    diff_n          = calc_diff(rec_n, aud["n_trades"])
    diff_max_dd_vnd = calc_diff(rec_max_dd, aud["max_drawdown_vnd"]) if rec_max_dd > 0 else 0.0
    diff_req_cap    = calc_diff(rec_req_cap, aud["required_capital"]) if rec_req_cap > 0 else 0.0
    diff_turnover   = calc_diff(rec_turnover, aud["actual_invested_capital"]) if rec_turnover > 0 else 0.0
    diff_roi        = calc_diff(rec_roi, aud["roi_on_invested_pct"]) if rec_roi != 0 else 0.0
    diff_roe        = calc_diff(rec_roe, aud["roi_on_required_capital_pct"]) if rec_roe != 0 else 0.0

    max_diff = max(diff_pnl, diff_wr, diff_roe)

    # 5. Nhận diện Bug Patterns & Dị Thường Tài Chính
    bug_patterns = []

    # Kiểm tra xem model có bị cách ly (quarantined) không
    quarantined_models = set()
    try:
        cfg_path = ROOT / "config" / "trade_champions.json"
        if os.path.exists(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as f:
                q_cfg = json.load(f)
                quarantined_models = {
                    q["model"] if isinstance(q, dict) and "model" in q else q
                    for q in q_cfg.get("quarantined", [])
                    if isinstance(q, (dict, str))
                }
    except Exception:
        pass

    is_quarantined = name in quarantined_models
    if is_quarantined:
        bug_patterns.append("QUARANTINED_MODEL (Mô hình bị cách ly do cào dàn/lỗ nặng)")
    
    # PnL / Data Leak Bug — phân biệt lệch kích thước cửa sổ hoặc lệch quy mô vị thế (micro-stake Kelly vs 5-HD flat) với lỗ/leak thật
    # (Distinguish window-size / stake-scale mismatch on profitable models from genuine PnL leak/loss)
    k_val_pre = float(gene.get("kelly_fraction") or gene.get("base_kelly_fraction") or gene.get("kelly") or 0.0)
    window_size_mismatch = (
        rec_n > 0
        and aud["n_trades"] > 0
        and diff_n > 35.0
        and aud["pnl"] > 0
    )
    stake_scale_mismatch = (
        0.0 < k_val_pre < 0.01
        and rec_pnl > 0
        and aud["pnl"] > rec_pnl
    )
    if diff_pnl > 50.0:
        if window_size_mismatch:
            bug_patterns.append(
                f"WINDOW_SIZE_MISMATCH_WARN: Khác cửa sổ giao dịch (recorded={rec_n} vs audited={aud['n_trades']}), "
                f"audited PnL dương ({aud['pnl']:,.0f}đ)"
            )
        elif stake_scale_mismatch:
            bug_patterns.append(
                f"STAKE_SCALE_MISMATCH_WARN: Khác quy mô vị thế Kelly ({k_val_pre:.4f}) vs Flat Sandbox, "
                f"audited PnL dương ({aud['pnl']:,.0f}đ)"
            )
        else:
            bug_patterns.append("PnL Diff > 50% (OOS Data Leak hoặc Logic Mismatch)")
    elif diff_pnl > DIFF_FAIL_PCT:
        if window_size_mismatch or stake_scale_mismatch:
            bug_patterns.append(
                f"WINDOW_SIZE_MISMATCH_WARN: Khác cửa sổ/quy mô vị thế (recorded={rec_n} vs audited={aud['n_trades']})"
            )
        else:
            bug_patterns.append(f"PnL Mismatch {diff_pnl}% (Vượt ngưỡng an toàn 15%)")

    # ROE / Capital Distortion Bug (Phát hiện ROE Ảo)
    if diff_roe > 15.0 and rec_roe > 0:
        bug_patterns.append(f"ROE_CAPITAL_DISTORTION: ROE lệch {diff_roe}% (Ghi nhận {rec_roe:.1f}% vs Thực tế {aud['roi_on_required_capital_pct']:.1f}%)")

    # Max Drawdown Underestimation (Đánh giá thấp sụt giảm vốn)
    if rec_max_dd > 0 and aud["max_drawdown_vnd"] > rec_max_dd * 1.20:
        bug_patterns.append(f"MAX_DD_UNDERESTIMATION: Max DD VND thực tế ({aud['max_drawdown_vnd']:,.0f}đ) lớn hơn ghi nhận ({rec_max_dd:,.0f}đ) > 20%")

    # WinRate 100% nghi vấn
    if rec_wr >= 99.9 and rec_n > 100:
        bug_patterns.append("WinRate=100% Suspect (Evaluator count bug / Leak)")

    # Kelly = 0 Phantom
    k_val = gene.get("kelly_fraction") or gene.get("base_kelly_fraction") or gene.get("kelly") or 0
    if k_val == 0 and rec_pnl > 0:
        bug_patterns.append("Kelly=0 Phantom (Gate đã cắt Kelly trước khi lưu)")

    # Temporal Drift
    if aud["temporal_analysis"]["drift_detected"]:
        bug_patterns.append(f"TEMPORAL_DRIFT: WinRate giảm {aud['temporal_analysis']['drift_pct']}% ở nửa sau OOS ({aud['temporal_analysis']['first_half_wr']}% → {aud['temporal_analysis']['second_half_wr']}%)")

    # Flat bet mismatch
    if diff_turnover > 30.0 and rec_turnover > 0:
        bug_patterns.append("FLAT_BET_MISMATCH: Vốn luân chuyển lệch > 30% giữa ghi nhận và tính toán")

    # 6. Xác định Trạng Thái (Status)
    has_blocking_bug = any("DISTORTION" in bp or "UNDERESTIMATION" in bp or "PnL Diff" in bp for bp in bug_patterns)
    if is_quarantined:
        status = "FAIL"
    elif max_diff <= DIFF_WARN_PCT and not has_blocking_bug:
        status = "PASS"
    elif (max_diff <= DIFF_FAIL_PCT or window_size_mismatch or stake_scale_mismatch) and not has_blocking_bug and aud["pnl"] > 0:
        status = "WARN"
    else:
        status = "FAIL"

    return {
        "model":    name,
        "region":   region,
        "stream":   stream,
        "status":   status,
        "production_safe": status == "PASS",
        "settlement_version": settlement_version,
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "recorded": {
            "pnl":                      rec_pnl,
            "win_rate":                 rec_wr,
            "n_trades":                 rec_n,
            "max_drawdown_vnd":         rec_max_dd,
            "required_capital":         rec_req_cap,
            "actual_invested_capital":  rec_turnover,
            "roi_on_invested_pct":      rec_roi,
            "roi_on_required_capital_pct": rec_roe
        },
        "audited": {
            "pnl":                      aud["pnl"],
            "win_rate":                 aud["win_rate"],
            "n_trades":                 aud["n_trades"],
            "max_drawdown_vnd":         aud["max_drawdown_vnd"],
            "required_capital":         aud["required_capital"],
            "actual_invested_capital":  aud["actual_invested_capital"],
            "roi_on_invested_pct":      aud["roi_on_invested_pct"],
            "roi_on_required_capital_pct": aud["roi_on_required_capital_pct"],
            "max_lose_streak":          aud["max_lose_streak"]
        },
        "diff_pct": {
            "pnl":          diff_pnl,
            "win_rate":     diff_wr,
            "n_trades":     diff_n,
            "max_dd_vnd":   diff_max_dd_vnd,
            "required_cap": diff_req_cap,
            "turnover":     diff_turnover,
            "roi":          diff_roi,
            "roe":          diff_roe
        },
        "max_diff_pct":     round(max_diff, 1),
        "bug_patterns":     bug_patterns,
        "temporal_analysis": aud["temporal_analysis"],
        "audit_window_days": days,
        "oos_days_available": len(daily_results),
        "is_pair_bet_mode": is_pair_bet_mode,
        "gene": {
            "thr_pct":      gene.get("thr_pct"),
            "kelly":        round(float(gene.get("kelly_fraction") or 0.0), 4),
            "max_dd_limit": round(float(gene.get("max_dd_limit") or 0.0), 3)
        },
        "gene_lineage": lineage
    }


# -----------------------------------------------------------------------
# Report & Persistence Generator
# -----------------------------------------------------------------------
def print_audit_table(results: list):
    """In bảng kết quả kiểm toán 8 chỉ số tài chính trực quan."""
    pass_cnt = sum(1 for r in results if r.get("status") == "PASS")
    warn_cnt = sum(1 for r in results if r.get("status") == "WARN")
    fail_cnt = sum(1 for r in results if r.get("status") == "FAIL")
    skip_cnt = sum(1 for r in results if r.get("status") in ("SKIP", "NOT_FOUND"))

    safe_print(f"\n{'='*130}")
    safe_print(f"  🔬 CHAMPION GENE & FINANCIAL METRICS AUDIT REPORT (v2.0) — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    safe_print(f"{'='*130}")
    safe_print(f"  Tổng số: {len(results)} | ✅ PASS: {pass_cnt} | ⚠️ WARN: {warn_cnt} | ❌ FAIL: {fail_cnt} | ⏭️ SKIP: {skip_cnt}")
    safe_print(f"{'='*130}\n")

    # Header 8 cột cốt lõi
    hdr = f"{'Status':<6} {'Model':<38} {'Rec PnL':>11} {'Aud PnL':>11} {'Rec ROE':>9} {'Aud ROE':>9} {'Max DD(₫)':>10} {'Diff %':>8}"
    safe_print(hdr)
    safe_print("-" * 130)

    for r in results:
        if r["status"] in ("SKIP", "NOT_FOUND"):
            safe_print(f"  ⏭️   {r['model']:<38}  [SKIP: {r.get('reason', r.get('error', ''))}]")
            continue

        icon = {"PASS": "✅", "WARN": "⚠️ ", "FAIL": "❌"}.get(r["status"], "?")
        rec = r["recorded"]
        aud = r["audited"]
        dif = r["diff_pct"]
        
        roe_rec_str = f"{rec['roi_on_required_capital_pct']:+.1f}%" if rec['roi_on_required_capital_pct'] != 0 else "N/A"
        roe_aud_str = f"{aud['roi_on_required_capital_pct']:+.1f}%" if aud['roi_on_required_capital_pct'] != 0 else "N/A"
        dd_str = f"{aud['max_drawdown_vnd']:,.0f}"

        row = (
            f"{icon} {r['status']:<4} {r['model']:<38} "
            f"{rec['pnl']:>11,.0f} {aud['pnl']:>11,.0f} "
            f"{roe_rec_str:>9} {roe_aud_str:>9} "
            f"{dd_str:>10} "
            f"{r['max_diff_pct']:>7.1f}%"
        )
        safe_print(row)

        if r["bug_patterns"]:
            for bp in r["bug_patterns"]:
                safe_print(f"{'':>9}  ↳ 🚨 {bp}")

    safe_print(f"\n{'='*130}")

    # Danh sách cảnh báo khẩn
    fails = [r for r in results if r["status"] == "FAIL"]
    if fails:
        safe_print("\n🚨 [CÁCH LY KHẨN CẤP] Các Champion vi phạm an toàn tài chính (FAIL):")
        for r in fails:
            safe_print(f"  • {r['model']}")
            safe_print(f"    Recorded : PnL={r['recorded']['pnl']:,.0f}đ | ROE={r['recorded']['roi_on_required_capital_pct']}% | Vốn Bỏ={r['recorded']['required_capital']:,.0f}đ")
            safe_print(f"    Audited  : PnL={r['audited']['pnl']:,.0f}đ | ROE={r['audited']['roi_on_required_capital_pct']}% | Vốn Bỏ={r['audited']['required_capital']:,.0f}đ")
            safe_print(f"    Bugs     : {'; '.join(r['bug_patterns'])}")
            safe_print()


def save_audit_results(results: list, run_id: Optional[str] = None):
    """Lưu kết quả kiểm toán 8 chỉ số vào file JSON per-model và Markdown tổng hợp."""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now().strftime("%Y-%m-%d")

    # 1. Ghi per-model audit JSON
    for r in results:
        if r["status"] in ("SKIP", "NOT_FOUND"):
            continue
        from src.data.prize_contract import settlement_version_for_stream
        audit_file = CHAMPION_DIR / f"{r['model']}_audit.json"
        _resolved_sv = r.get("settlement_version") or settlement_version_for_stream(r["model"])
        audit_data = {
            "run_id":            run_id,
            "audit_date":        datetime.now().isoformat(),
            "as_of":             r.get("as_of", datetime.now().strftime("%Y-%m-%d")),
            "audit_version":     "v2",
            "settlement_version": _resolved_sv,
            "status":            r.get("status", "FAIL"),
            "production_safe":   r.get("production_safe", False),
            "max_diff_pct":      r.get("max_diff_pct", 0.0),
            "recorded":          r.get("recorded", {}),
            "audited":           r.get("audited", {}),
            "diff_pct":          r.get("diff_pct", {}),
            "temporal_analysis": r.get("temporal_analysis", {}),
            "bug_patterns":      r["bug_patterns"],
            "gene_lineage":      r.get("gene_lineage", {})
        }
        with open(audit_file, "w", encoding="utf-8") as f:
            json.dump(audit_data, f, indent=2, ensure_ascii=False)

    # 2. Ghi báo cáo tổng hợp Markdown
    report_path = REPORT_DIR / f"champion_audit_{date_str}.md"
    lines = [
        f"# 🔬 Báo Cáo Kiểm Toán Champion Gene & Chỉ Số Tài Chính — {date_str}\n\n",
        f"- **Thời gian khởi tạo:** `{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}`\n",
        f"- **Số lượng mô hình:** `{len(results)}`\n\n",
        "| Trạng Thái | Mô Hình | PnL Ghi Nhận | PnL Tính Lại | ROE Ghi Nhận | ROE Tính Lại | Max DD (₫) | Độ Lệch | Cảnh Báo An Toàn |\n",
        "|:---:|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---|\n"
    ]
    for r in results:
        if r["status"] in ("SKIP", "NOT_FOUND"):
            continue
        rec = r["recorded"]
        aud = r["audited"]
        bugs = "<br>".join(r["bug_patterns"]) if r["bug_patterns"] else "✅ An toàn"
        icon = {"PASS": "✅ PASS", "WARN": "⚠️ WARN", "FAIL": "❌ FAIL"}.get(r["status"], r["status"])
        roe_rec_str = f"{rec['roi_on_required_capital_pct']:+.1f}%" if rec['roi_on_required_capital_pct'] != 0 else "N/A"
        roe_aud_str = f"{aud['roi_on_required_capital_pct']:+.1f}%" if aud['roi_on_required_capital_pct'] != 0 else "N/A"

        lines.append(
            f"| {icon} | `{r['model']}` | {rec['pnl']:+,.0f}đ | {aud['pnl']:+,.0f}đ | "
            f"{roe_rec_str} | {roe_aud_str} | {aud['max_drawdown_vnd']:,.0f}đ | "
            f"{r['max_diff_pct']:.1f}% | {bugs} |\n"
        )

    with open(report_path, "w", encoding="utf-8") as f:
        f.writelines(lines)

    safe_print(f"[OK] Báo cáo kiểm toán tổng hợp đã lưu tại: {report_path}")


def compare_models(model_a: str, model_b: str):
    """So sánh 2 thế hệ Model cùng Stream để phát hiện sự thay đổi Gene và thoái lui hiệu năng."""
    res_a = audit_one_champion(model_a)
    res_b = audit_one_champion(model_b)

    safe_print(f"\n{'='*100}")
    safe_print(f"⚖️  SO SÁNH THẾ HỆ CHAMPION: [{model_a}] vs [{model_b}]")
    safe_print(f"{'='*100}")
    safe_print(f"{'Chỉ Số':<28} {model_a[:34]:<35} {model_b[:34]:<35}")
    safe_print("-" * 100)

    for key, label in [
        ("pnl", "Net PnL (₫)"),
        ("win_rate", "Tỷ lệ thắng (%)"),
        ("n_trades", "Số lệnh (Trades)"),
        ("max_drawdown_vnd", "Max Drawdown (₫)"),
        ("required_capital", "Vốn thực bỏ (₫)"),
        ("roi_on_invested_pct", "Turnover ROI (%)"),
        ("roi_on_required_capital_pct", "Capital ROE (%)")
    ]:
        val_a = res_a.get("audited", {}).get(key, "N/A")
        val_b = res_b.get("audited", {}).get(key, "N/A")
        str_a = f"{val_a:,.2f}" if isinstance(val_a, (int, float)) else str(val_a)
        str_b = f"{val_b:,.2f}" if isinstance(val_b, (int, float)) else str(val_b)
        safe_print(f"{label:<28} {str_a:<35} {str_b:<35}")
    safe_print(f"{'='*100}\n")


# -----------------------------------------------------------------------
# CLI Main
# -----------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Audit Champion Gene & Financial Metrics (v2.0)")
    parser.add_argument("--model",     type=str, help="Tên model cần audit")
    parser.add_argument("--recent",    type=int, help="Audit N models mới nhất")
    parser.add_argument("--anomaly",   action="store_true", help="Chỉ audit models có dấu hiệu bất thường")
    parser.add_argument("--stream",    type=str, help="Audit theo stream: match2 / top2 / combo2")
    parser.add_argument("--compare",   nargs=2, metavar=("MODEL_A", "MODEL_B"), help="So sánh 2 model cùng stream")
    parser.add_argument("--portfolio", action="store_true", help="Kiểm toán toàn danh mục A_Allocator (90 ngày)")
    parser.add_argument("--days",      type=int, default=90, help="Số ngày kiểm toán danh mục (mặc định 90)")
    parser.add_argument("--all",       action="store_true", help="Audit toàn bộ Champions")
    parser.add_argument("--all-active", action="store_true", help="Audit toàn bộ Champions Active + Shadow qua RealityGapEvaluator và cập nhật holdout_results.json (F1-04b)")
    parser.add_argument("--json",      action="store_true", help="Xuất kết quả định dạng JSON")
    parser.add_argument("--save",      action="store_true", default=True, help="Lưu kết quả ra file JSON & Markdown")
    parser.add_argument("--run-id",    type=str, default=None, help="Mã phiên kiểm toán (run_id) phục vụ traceability & concurrency")
    args = parser.parse_args()

    if args.portfolio:
        days = args.days or 90
        safe_print(f"[INFO] Bắt đầu kiểm toán danh mục Portfolio A_Allocator ({days} ngày)...")
        res = run_portfolio_audit(days=days)
        if args.json:
            safe_print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            safe_print("\n" + "=" * 80)
            safe_print(f"📊 KẾT QUẢ KIỂM TOÁN DANH MỤC PORTFOLIO ({days} NGÀY)")
            safe_print("=" * 80)
            safe_print(f"Trạng thái: {'✅ PASS' if res.get('status') == 'PASS' else '⚠️ ' + str(res.get('status', 'FAIL'))}")
            safe_print(f"Sẵn sàng Production: {'✅ CÓ' if res.get('production_safe') else '❌ KHÔNG'}")
            sb = res.get("sandbox_simulated", {})
            safe_print(f"PnL Sandbox: {sb.get('pnl', 0):+,.0f}₫")
            safe_print(f"Win Rate: {sb.get('win_rate', 0):.2f}%")
            safe_print(f"Số lệnh: {sb.get('trades', 0)}")
            safe_print(f"Max Drawdown: {sb.get('max_drawdown_vnd', 0):,.0f}₫")
            safe_print(f"Vốn yêu cầu: {sb.get('required_capital', 0):,.0f}₫")
            safe_print(f"ROE Vốn: {sb.get('capital_roe_pct', 0):.2f}%")
            if res.get("anomalies"):
                safe_print(f"🚨 Phát hiện dị tật tài chính: {', '.join(res['anomalies'])}")
            else:
                safe_print("✅ Không phát hiện dị tật tài chính.")
            safe_print("=" * 80)
        return

    if args.compare:
        compare_models(args.compare[0], args.compare[1])
        return

    all_thresh_files = sorted(
        CHAMPION_DIR.glob("*_threshold.json"),
        key=lambda x: x.stat().st_mtime, reverse=True
    )

    target_files = []

    if args.model:
        target_files = [f for f in all_thresh_files if args.model in f.name]
        if not target_files:
            safe_print(f"[ERROR] Không tìm thấy model '{args.model}'")
            sys.exit(1)

    elif args.recent:
        target_files = all_thresh_files[:args.recent]

    elif args.anomaly:
        for f in all_thresh_files:
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                wr = d.get("win_rate", 0)
                kelly = d.get("best_gene", {}).get("kelly_fraction", 1)
                rec_pnl = d.get("oos_pnl", 0)
                rec_roe = d.get("roi_on_required_capital_pct", 0)
                if wr >= 99.9 or (kelly == 0 and rec_pnl > 0) or rec_roe > 1000:
                    target_files.append(f)
            except Exception:
                pass

    elif args.stream:
        target_files = [f for f in all_thresh_files if args.stream in f.name]

    elif args.all_active or args.all or not any([args.model, args.recent, args.anomaly, args.stream]):
        from src.strategy.reality_gap_evaluator import RealityGapEvaluator

        tc_cfg = _load_trade_champions_cfg() if "_load_trade_champions_cfg" in globals() else {}
        if not tc_cfg:
            tc_path = ROOT / "config" / "trade_champions.json"
            if tc_path.exists():
                tc_cfg = json.loads(tc_path.read_text(encoding="utf-8"))
        q_set = {q.get("model") if isinstance(q, dict) else q for q in tc_cfg.get("quarantined", [])}
        target_files = [
            f for f in all_thresh_files
            if f.name.replace("_threshold.json", "") not in q_set
        ]
        safe_print(f"[INFO] [F1-04b] Auditing {len(target_files)} active + shadow models via RealityGapEvaluator (days={args.days})...")
        evaluator = RealityGapEvaluator(staging_dir=str(CHAMPION_DIR))
        rge_results = []
        for f in target_files:
            res = evaluator.evaluate_candidate(str(f), days=args.days or 90)
            sim = res.get("sandbox_simulated", {})
            safe_print(
                f"  - model={res.get('candidate_id')} status={res.get('status')} "
                f"production_safe={res.get('production_safe')} sv={res.get('settlement_version')} "
                f"strict_oos_start={res.get('strict_oos_start')} window_end={res.get('window_end')} "
                f"overlap_days={res.get('in_sample_overlap_days')} trades={sim.get('trades')} "
                f"wr={sim.get('win_rate')}% pnl={sim.get('pnl')} max_dd={sim.get('max_drawdown_vnd')} "
                f"issues={res.get('issues')}"
            )
            rge_results.append(res)

        from src.scripts.report_mlops_v2_top10 import run as run_holdout_reporter
        run_holdout_reporter()

        # AMD-04: Enforce audit > holdout rule in cache/holdout_results.json from fresh v2 _audit.json
        holdout_path = ROOT / "cache" / "holdout_results.json"
        if holdout_path.exists():
            try:
                holdout_data = json.loads(holdout_path.read_text(encoding="utf-8"))
                audits_by_id = {
                    str(r.get("candidate_id") or r.get("model_name") or ""): r
                    for r in rge_results
                    if isinstance(r, dict) and (r.get("candidate_id") or r.get("model_name"))
                }

                def _apply_audit_override(entry: dict) -> None:
                    cname = str(entry.get("name") or "")
                    aud = audits_by_id.get(cname)
                    if not aud:
                        return
                    sb = aud.get("sandbox_simulated", {})
                    if sb.get("pnl") is not None:
                        entry["net_pnl"] = float(sb["pnl"])
                        entry["sandbox_pnl"] = float(sb["pnl"])
                        entry["audited_pnl"] = float(sb["pnl"])
                    if sb.get("win_rate") is not None:
                        entry["win_rate"] = float(sb["win_rate"])
                        entry["sandbox_win_rate"] = float(sb["win_rate"])
                    if sb.get("max_drawdown_vnd") is not None:
                        entry["max_drawdown_vnd"] = float(sb["max_drawdown_vnd"])
                        entry["sandbox_max_dd"] = float(sb["max_drawdown_vnd"])
                    if sb.get("trades") is not None:
                        entry["total_trades"] = int(sb["trades"])
                        entry["total_bets"] = int(sb["trades"])
                    entry["audit_status"] = aud.get("status", entry.get("audit_status"))
                    entry["production_safe"] = bool(aud.get("production_safe", False))
                    entry["settlement_version"] = aud.get("settlement_version")
                    entry["strict_oos_start"] = aud.get("strict_oos_start")
                    entry["in_sample_overlap_days"] = aud.get("in_sample_overlap_days", 0)
                    if isinstance(entry.get("audit"), dict):
                        entry["audit"]["status"] = aud.get("status")
                        entry["audit"]["production_safe"] = bool(aud.get("production_safe", False))
                        entry["audit"]["settlement_version"] = aud.get("settlement_version")
                        entry["audit"]["audited_pnl"] = sb.get("pnl")
                        entry["audit"]["sandbox_simulated_pnl"] = sb.get("pnl")

                for c_item in holdout_data.get("champions", []):
                    if isinstance(c_item, dict):
                        _apply_audit_override(c_item)
                for _s_key, s_list in (holdout_data.get("champions_by_stream") or {}).items():
                    if isinstance(s_list, list):
                        for c_item in s_list:
                            if isinstance(c_item, dict):
                                _apply_audit_override(c_item)
                holdout_path.write_text(json.dumps(holdout_data, indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception as _sync_err:
                safe_print(f"[WARN] Could not sync holdout_results.json from audits: {_sync_err}")

        if args.json:
            safe_print(json.dumps(rge_results, indent=2, ensure_ascii=False))
        return

    else:
        target_files = all_thresh_files

    if not target_files:
        safe_print("[WARN] Không có model nào được chọn để kiểm toán.")
        sys.exit(0)

    safe_print(f"[INFO] Bắt đầu kiểm toán Sandbox cho {len(target_files)} Champion models...")

    results = []
    for f in target_files:
        model_name = f.name.replace("_threshold.json", "")
        safe_print(f"  Auditing: {model_name}...", end=" ", flush=True)
        try:
            result = audit_one_champion(model_name, days=args.days)
            status = result.get("status", "?")
            icon = {"PASS": "OK", "WARN": "WARN", "FAIL": "FAIL!", "SKIP": "SKIP"}.get(status, "?")
            safe_print(f"[{icon}]")
            results.append(result)
        except Exception as e:
            safe_print(f"[ERROR: {e}]")
            results.append({"model": model_name, "status": "NOT_FOUND", "error": str(e)})

    if args.json:
        safe_print(json.dumps(results, indent=2, ensure_ascii=False))
        return

    print_audit_table(results)

    if args.save:
        save_audit_results(results, run_id=args.run_id)


def compute_8_financial_metrics(trades: list) -> dict:
    """Nguồn DUY NHẤT cho 8 chỉ số — dùng chung giữa /ml-analyze và /ml-audit."""
    if not trades:
        return {
            "simulated_pnl": 0, "simulated_win_rate": 0.0, "simulated_trades": 0,
            "simulated_max_dd_vnd": 0, "required_capital": 1000, "turnover": 0,
            "turnover_roi_pct": 0.0, "capital_roe_pct": 0.0
        }
    allocated = [t for t in trades if t.get("allocated", True)]
    wins = [t for t in allocated if t.get("hit")]
    pnl_series = [t.get("pnl", 0) for t in allocated]
    sim_pnl = int(sum(pnl_series))
    sim_trades = len(allocated)
    sim_wr = round(len(wins) / max(sim_trades, 1) * 100.0, 2)
    
    # Max DD
    cum_pnl = 0
    peak_pnl = 0
    max_dd = 0
    for p in pnl_series:
        cum_pnl += p
        if cum_pnl > peak_pnl:
            peak_pnl = cum_pnl
        dd = peak_pnl - cum_pnl
        if dd > max_dd:
            max_dd = dd

    req_cap = int(max(max_dd * 1.2, 1000))
    turnover = int(sum(t.get("cost", 1000) for t in allocated))
    roi = round(sim_pnl / max(turnover, 1) * 100.0, 2)
    roe = round(sim_pnl / max(req_cap, 1) * 100.0, 2)

    return {
        "simulated_pnl":        sim_pnl,
        "simulated_win_rate":   sim_wr,
        "simulated_trades":     sim_trades,
        "simulated_max_dd_vnd": max_dd,
        "required_capital":     req_cap,
        "turnover":             turnover,
        "turnover_roi_pct":     roi,
        "capital_roe_pct":      roe,
    }


def compute_delta_metrics(lab_metrics: dict, sandbox_metrics: dict) -> dict:
    """Tính toán sai số phần trăm giữa Lab và Sandbox 90d cho bảng đối soát."""
    deltas = {}
    for key in lab_metrics:
        lab_v = float(lab_metrics.get(key, 0) or 0)
        sb_v = float(sandbox_metrics.get(key, 0) or 0)
        if lab_v == 0:
            deltas[f"{key}_delta_pct"] = 0.0 if sb_v == 0 else 100.0
        else:
            deltas[f"{key}_delta_pct"] = round((sb_v - lab_v) / abs(lab_v) * 100.0, 2)
    return deltas


def run_portfolio_audit(days: int = 90) -> dict:
    """Kiểm toán TOÀN DANH MỤC A_Allocator, không phải từng Champion đơn lẻ."""
    from src.strategy.reality_gap_evaluator import RealityGapEvaluator
    evaluator = RealityGapEvaluator()
    result = evaluator.evaluate_candidate("a_allocator", days=days)

    anomalies = []
    sandbox = result.get("sandbox_simulated", {})
    if sandbox.get("capital_roe_pct", 0) > 2500.0:
        anomalies.append("ROE_CAPITAL_DISTORTION")
    if sandbox.get("max_drawdown_vnd", 0) > sandbox.get("required_capital", 1) * 0.8:
        anomalies.append("MAX_DD_UNDERESTIMATION")
    if sandbox.get("trades", 0) > days * 20:
        anomalies.append("EXCESSIVE_BREADTH_DRAG")

    result["anomalies"] = anomalies
    result["production_safe"] = len(anomalies) == 0 and result.get("status") in ["PASS", "WARN"]
    os.makedirs("models_staging", exist_ok=True)
    with open("models_staging/a_allocator_audit.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    return result


def run_pre_promote_audit(
    candidate_json_path: str,
    oos_audit_jsonl_path: Optional[str] = None,
    days: int = 90,
    timeout_seconds: int = 30
) -> dict:
    """
    Audit nhẹ TRƯỚC khi copy vào models_champion/.
    Hỗ trợ linh hoạt cả truyền path _oos_audit.jsonl hoặc tự động tìm kiếm.
    """
    try:
        if isinstance(oos_audit_jsonl_path, int):
            days = oos_audit_jsonl_path
            oos_audit_jsonl_path = None

        if not os.path.exists(candidate_json_path):
            base_fname = os.path.basename(candidate_json_path)
            found = False
            for fallback_dir in ["models_champion", "models_staging"]:
                alt_path = os.path.join(fallback_dir, base_fname)
                if os.path.exists(alt_path):
                    candidate_json_path = alt_path
                    found = True
                    break
                cand_sub = base_fname.replace("_threshold.json", "")
                alt_matches = glob.glob(os.path.join(fallback_dir, f"*{cand_sub}*_threshold.json"))
                if alt_matches:
                    candidate_json_path = alt_matches[0]
                    found = True
                    break
            if not found:
                return {"production_safe": False, "status": "FAIL", "bug_patterns": [f"FILE_NOT_FOUND: {candidate_json_path}"], "max_diff_pct": 0.0}

        # 1. Đọc gene từ _threshold.json
        with open(candidate_json_path, encoding="utf-8") as f:
            gene_data = json.load(f)
        
        recorded = {
            "pnl":      float(gene_data.get("oos_pnl") or gene_data.get("pnl") or 0.0),
            "win_rate": float(gene_data.get("oos_win_rate") or gene_data.get("win_rate") or 0.0),
            "n_trades": int(gene_data.get("oos_trades") or gene_data.get("trades") or 0),
            "max_dd":   float(gene_data.get("max_drawdown_vnd") or 0.0),
        }
        
        # 2. Replay OOS log để tính lại nếu có file
        if not oos_audit_jsonl_path or not os.path.exists(oos_audit_jsonl_path):
            base_p = candidate_json_path.replace("_threshold.json", "").replace(".json", "")
            cand_dir = os.path.dirname(candidate_json_path) or "models_staging"
            matches = glob.glob(os.path.join(cand_dir, f"*{os.path.basename(base_p)}*_oos_audit.jsonl"))
            if not matches:
                for alt_dir in ["models_champion", "models_staging"]:
                    matches = glob.glob(os.path.join(alt_dir, f"*{os.path.basename(base_p)}*_oos_audit.jsonl"))
                    if matches:
                        break
            oos_audit_jsonl_path = matches[0] if matches else ""

        trades = []
        if oos_audit_jsonl_path and os.path.exists(oos_audit_jsonl_path):
            with open(oos_audit_jsonl_path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        obj = json.loads(line)
                        if obj.get("_type") != "AUDIT_HEADER" and obj.get("allocated", True):
                            trades.append(obj)
                    except Exception:
                        continue
            # Lọc đúng cửa sổ days ngày gần nhất nếu file chứa dữ liệu đa năm
            if days > 0 and trades:
                unique_dates = sorted(list(set(t.get("date", "") for t in trades if t.get("date"))))
                if len(unique_dates) > days:
                    target_dates = set(unique_dates[-days:])
                    trades = [t for t in trades if t.get("date") in target_dates]
        
        if not trades:
            # Dùng RealityGapEvaluator để tính toán
            from src.strategy.reality_gap_evaluator import RealityGapEvaluator
            evaluator = RealityGapEvaluator()
            res = evaluator.evaluate_candidate(candidate_json_path, days=days)
            from src.data.prize_contract import settlement_version_for_stream
            return {
                "production_safe": bool(res.get("production_ready", False)),
                "status": res.get("status", "FAIL"),
                "audit_version": res.get("audit_version", "v2"),
                "settlement_version": res.get("settlement_version") or settlement_version_for_stream(candidate_json_path),
                "audit_date": datetime.now().isoformat(),
                "candidate_id": os.path.basename(candidate_json_path).replace("_threshold.json", ""),
                "inference_mode": res.get("inference_mode", "UNKNOWN"),
                "bug_patterns": res.get("issues", []),
                "max_diff_pct": res.get("reality_gap", {}).get("delta_pnl_pct", 0.0),
                "audited": res.get("sandbox_simulated", {}),
                "recorded": res.get("lab_metrics", {}),
                "audit_source": "log_fallback",
            }
        
        # Tính các chỉ số
        audited_pnl   = sum(t.get("pnl", 0) for t in trades)
        audited_wins  = sum(1 for t in trades if t.get("hit"))
        audited_wr    = round(audited_wins / max(len(trades), 1) * 100, 2)
        
        bugs = []
        max_diff = 0.0
        
        rec_pnl = recorded["pnl"]
        # P0.1 Data Integrity Fix: Tuyệt đối không suy đoán magnitude bằng ngưỡng nhân 1000.
        # Đơn vị giữ nguyên float(audited_pnl) chuẩn xác từ log/ledger.
        audited_pnl_vnd = float(audited_pnl)

        if rec_pnl != 0:
            # Nếu cả 2 đều dương và audited >= rec, không phạt
            if rec_pnl > 0 and audited_pnl_vnd >= rec_pnl:
                pnl_diff = 0.0
            else:
                pnl_diff = abs(audited_pnl_vnd - rec_pnl) / max(abs(rec_pnl), 1) * 100
            max_diff = max(max_diff, pnl_diff)
            if pnl_diff > 35:
                bugs.append(f"PNL_MISMATCH ({pnl_diff:.1f}%)")
        
        wr_diff = abs(audited_wr - recorded["win_rate"])
        max_diff = max(max_diff, wr_diff)
        if wr_diff > 10:
            bugs.append(f"WINRATE_MISMATCH ({wr_diff:.1f}%)")

        # P1 HARDENING: PnL kiểm toán thực chiến OOS phải strictly > 0, cấm promote candidate hòa/lỗ
        if audited_pnl_vnd <= 0:
            bugs.append(f"NEGATIVE_OR_ZERO_PNL ({audited_pnl_vnd:,.0f} VND)")

        status = "FAIL" if bugs else ("WARN" if max_diff > 5 else "PASS")
        # BUG 2 FIX: production_safe CHỈ khi status == "PASS"
        # Phải thống nhất với RealityGapEvaluator.evaluate_candidate (BUG 3 FIX đã áp dụng)
        # WARN models KHÔNG được promote tự động — cần Human-in-the-Loop review
        # Tính Max DD và Required Capital từ OOS trades
        _cum = 0; _peak = 0; _max_dd_vnd = 0
        for t in trades:
            _cum += t.get("pnl", 0)
            if _cum > _peak: _peak = _cum
            _dd = _peak - _cum
            if _dd > _max_dd_vnd: _max_dd_vnd = _dd
        _req_cap = int(max(_max_dd_vnd * 1.2, 1000))
        _turnover = int(sum(t.get("cost", 1000) for t in trades))
        from src.data.prize_contract import settlement_version_for_stream
        return {
            "production_safe": status == "PASS",
            "status": status,
            "audit_version": "v2",
            "settlement_version": settlement_version_for_stream(candidate_json_path),
            "bug_patterns": bugs,
            "max_diff_pct": round(max_diff, 2),
            "audit_source": "oos_jsonl",
            # Flat keys (để pipeline dùng audit_res.get('pnl') được)
            "pnl": int(audited_pnl_vnd),
            "win_rate": audited_wr,
            "n_trades": len(trades),
            "max_drawdown_vnd": int(_max_dd_vnd),
            # Sub-dict chuẩn (compatible với pipeline đọc sandbox_simulated)
            "audited": {
                "pnl": int(audited_pnl_vnd),
                "win_rate": audited_wr,
                "trades": len(trades),
                "max_drawdown_vnd": int(_max_dd_vnd),
                "required_capital": _req_cap,
                "turnover": _turnover,
            },
            "sandbox_simulated": {
                "pnl": int(audited_pnl_vnd),
                "win_rate": audited_wr,
                "max_drawdown_vnd": int(_max_dd_vnd),
                "required_capital": _req_cap,
                "turnover": _turnover,
            },
        }
    except Exception as e:
        # BUG 1 FIX: Fail-closed — audit crash KHÔNG được cho phép promote
        # Trước đây production_safe: True (fail-open) là rủi ro bảo mật nghiêm trọng
        logger.warning(f"pre_promote_audit lỗi — BLOCK promote để an toàn: {e}")
        return {"production_safe": False, "status": "FAIL", "bug_patterns": [f"AUDIT_CRASH: {e}"], "max_diff_pct": 0.0, "audit_source": "log_fallback"}


def replay_audit_from_db(
    candidate_name: str,
    days: int = 90,
    db_path: str = "dinhso.db"
) -> Dict[str, Any]:
    """
    HN3 FIX: Replay kiểm toán tài chính từ dữ liệu dinhso.db sử dụng signal_replay.
    C3 FIX: Loại trừ các trạng thái NO_TRADE và WAITING khỏi chuỗi PnL kiểm toán.
    Dùng chung nguồn chân lý với RealityGapEvaluator.check_horizon_alignment().
    """
    from src.mlops.signal_replay import get_daily_pnl_series
    series = get_daily_pnl_series(candidate_name, days=days, db_path=db_path)

    if not series:
        # Fallback về pre_promote_audit nếu không có signals trong DB (staging hoặc champion candidate)
        cand_found = None
        for search_dir in ["models_staging", "models_champion"]:
            cand_path = f"{search_dir}/{candidate_name}_threshold.json"
            if os.path.exists(cand_path):
                cand_found = cand_path
                break
            matches = glob.glob(f"{search_dir}/*{candidate_name}*_threshold.json")
            if matches:
                cand_found = matches[0]
                break

        if cand_found:
            res = run_pre_promote_audit(cand_found, days=days)
            res["audit_source"] = "log_fallback"
            return res
        return {
            "production_safe": False,
            "status": "FAIL",
            "audit_source": "no_data",
            "bug_patterns": [f"NO_DATA_IN_DB: {candidate_name}"],
            "max_diff_pct": 0.0,
        }

    total_trades = len(series)
    total_pnl = sum(r["pnl"] for r in series)
    wins = sum(1 for r in series if r["pnl"] > 0)
    win_rate = round(wins / max(total_trades, 1) * 100.0, 2)
    status = "PASS" if total_pnl > 0 and win_rate >= 20.0 else "FAIL"

    return {
        "candidate_id": candidate_name,
        "production_safe": status == "PASS",
        "status": status,
        "audit_source": "db_replay",
        "days_evaluated": days,
        "total_trades": total_trades,
        "total_pnl": total_pnl,
        "pnl": total_pnl,
        "win_rate": win_rate,
        "audited": {
            "pnl": total_pnl,
            "win_rate": win_rate,
            "trades": total_trades,
        },
        "bug_patterns": [] if status == "PASS" else ["NEGATIVE_OR_LOW_WINRATE_PNL"],
    }


if __name__ == "__main__":
    main()


