"""
audit_champion_gene.py
======================
"Vien Kiem Sat" doc lap: Tai lai Gene cua Champion, chay Backtest Sandbox,
roi so sanh (Diff) voi con so da duoc ghi trong JSON.

Usage:
    python -m src.scripts.audit_champion_gene                    # Audit tat ca
    python -m src.scripts.audit_champion_gene --model MB_m1_combo2_win_337  # Audit 1 model
    python -m src.scripts.audit_champion_gene --recent 5         # Audit 5 model moi nhat
    python -m src.scripts.audit_champion_gene --anomaly          # Audit model co WinRate=100%
    python -m src.scripts.audit_champion_gene --stream match2    # Audit stream match2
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

# --- Bootstrap path ---
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

# Encoding fix for Windows terminal
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------
CHAMPION_DIR = ROOT / "models_champion"
REPORT_DIR   = ROOT / "docs" / "reports"
DIFF_WARN_PCT  = 5.0    # Warn neu diff > 5%
DIFF_FAIL_PCT  = 15.0   # Fail neu diff > 15%
OOS_SPLIT      = 0.20   # 20% cuoi cung = OOS Holdout

# Payout config (lay tu evolutionary_gym, fallback hardcode)
PAYOUT_MAP = {
    "MB": {
        "match2":        (23000, 80000),
        "match3":        (23000, 400000),
        "center_match3": (23000, 400000),
        "top2":          (1000,  70000),
        "top3":          (1000,  400000),
        "center_top3":   (1000,  400000),
        "combo2":        (1.0,   15.0),
        "combo3":        (1.0,   50.0),
    },
    "MT": {
        "match2":        (18000, 80000),
        "match3":        (18000, 400000),
        "center_match3": (18000, 400000),
        "top2":          (1000,  70000),
        "top3":          (1000,  400000),
        "center_top3":   (1000,  400000),
        "combo2":        (1.0,   15.0),
        "combo3":        (1.0,   50.0),
    },
    "MN": {
        "match2":        (16000, 80000),
        "match3":        (16000, 400000),
        "center_match3": (16000, 400000),
        "top2":          (1000,  70000),
        "top3":          (1000,  400000),
        "center_top3":   (1000,  400000),
        "combo2":        (1.0,   15.0),
        "combo3":        (1.0,   50.0),
    },
}

INITIAL_BANKROLL = 10_000.0  # Dong bo voi src/config/gene_schema.py


# -----------------------------------------------------------------------
# Helpers: Parse model name
# -----------------------------------------------------------------------
def parse_model_name(name: str) -> dict:
    """
    Tu ten model nhu 'MB_m1_combo2_win_337_abc123', trich xuat:
    - region: MB / MT / MN
    - module: m1 / m2 / m3
    - stream: combo2 / match2 / top2 / center_match3 ...
    """
    parts = name.replace("_threshold", "").split("_")
    region  = parts[0] if parts else "MB"
    module  = parts[1] if len(parts) > 1 else "m1"

    # Stream la phan giua: MB_m1_[stream]_win_...
    # Tim "win" va lay phan truoc no
    try:
        win_idx = parts.index("win")
        stream_parts = parts[2:win_idx]
        stream = "_".join(stream_parts)
    except ValueError:
        stream = "_".join(parts[2:4])

    return {"region": region, "module": module, "stream": stream}


def get_payout(region: str, stream: str):
    """Tra ve (cost, win_payout) cho region+stream."""
    region_map = PAYOUT_MAP.get(region, PAYOUT_MAP["MB"])
    # Try exact match, then fallback
    if stream in region_map:
        return region_map[stream]
    # Fallback
    for key, val in region_map.items():
        if key in stream:
            return val
    return (23000, 80000)  # default match2


# -----------------------------------------------------------------------
# Core: Sandbox Evaluator (monkey-patch tu base_stream_trainer)
# -----------------------------------------------------------------------
def evaluate_gene_sandbox(daily_results: dict, gene: dict, stream: str,
                           win_payout: float, cost: float) -> dict:
    """
    Chay lai tinh toan PnL doc lap voi Gene da cho.
    Logic dong bo tuyet doi voi BaseStreamTrainer._evaluate_gene_on_daily_results.
    """
    kelly_fraction     = gene.get("kelly_fraction", 0.0)
    max_dd_limit       = gene.get("max_dd_limit", 1.0)
    max_l_streak_limit = gene.get("max_l_streak_limit", 1000)
    dd_penalty_mult    = gene.get("dd_penalty_mult", 0.0)

    bankroll       = INITIAL_BANKROLL
    peak_bankroll  = bankroll
    survival_days  = 0
    current_streak = 0
    fold_pnl       = 0.0
    max_dd_seen    = 0.0
    max_l_streak   = 0
    last_dd        = 0.0

    is_combo = "combo" in stream.lower()
    n_combo  = 0
    if is_combo:
        for ch in stream:
            if ch.isdigit():
                n_combo = int(ch)
                break

    total_bets = 0
    total_hits = 0

    if kelly_fraction > 0:
        for d in sorted(daily_results.keys()):
            day_bets = daily_results[d]["bets"]
            day_hits = daily_results[d]["hits"]

            if day_bets > 0:
                total_bets += day_bets
                total_hits += day_hits

                if is_combo and n_combo > 0 and day_bets >= n_combo:
                    possible_combos = math.comb(day_bets, n_combo)
                    valid_hits = [h for h in daily_results[d].get("hit_counts", []) if h > 0]
                    winning_combos = (
                        sum(min(sub) for sub in itertools.combinations(valid_hits, n_combo))
                        if len(valid_hits) >= n_combo else 0
                    )
                    bet_per_combo = (bankroll * kelly_fraction) / possible_combos
                    bankroll += bet_per_combo * winning_combos * (win_payout / cost) - bet_per_combo * possible_combos
                    current_streak = 0 if winning_combos > 0 else current_streak + 1
                elif not is_combo:
                    bet_per_num = (bankroll * kelly_fraction) / day_bets
                    bankroll += bet_per_num * day_hits * (win_payout / cost) - bet_per_num * day_bets
                    current_streak = 0 if day_hits > 0 else current_streak + 1

                if bankroll > peak_bankroll:
                    peak_bankroll = bankroll

                current_dd = (peak_bankroll - bankroll) / peak_bankroll if peak_bankroll > 0 else 0
                last_dd = current_dd
                if current_dd > max_dd_seen:
                    max_dd_seen = current_dd
                if current_streak > max_l_streak:
                    max_l_streak = current_streak

                if current_dd > max_dd_limit or current_streak > max_l_streak_limit:
                    break

                survival_days += 1

    kelly_pnl = bankroll - INITIAL_BANKROLL
    win_rate = round(total_hits / max(total_bets, 1) * 100, 2) if total_bets > 0 else 0

    return {
        "kelly_pnl":      kelly_pnl,
        "win_rate":       win_rate,
        "n_trades":       total_bets,
        "max_dd":         round(max_dd_seen, 4),
        "max_l_streak":   max_l_streak,
        "survival_days":  survival_days,
    }


# -----------------------------------------------------------------------
# Core: Load OOS data & run inference for a champion
# -----------------------------------------------------------------------
def audit_one_champion(model_name: str) -> dict:
    """
    Audit mot Champion:
    1. Doc threshold JSON -> lay gene, recorded metrics
    2. Doc equity_curve JSON -> tinh max_lose_streak thuc te (tu data ghi)
    3. Xay dung daily_results tu oos_log (neu co) hoac tu equity curve
    4. Chay evaluate_gene_sandbox
    5. So sanh Diff
    Returns: audit_result dict
    """
    # --- Tim file threshold ---
    # model_name co the la ten day du hoac ten ngan (khong co _threshold.json)
    candidates = list(CHAMPION_DIR.glob(f"*{model_name}*_threshold.json"))
    if not candidates:
        # Thu chinh xac hon
        candidates = list(CHAMPION_DIR.glob(f"{model_name}_threshold.json"))

    if not candidates:
        return {"model": model_name, "status": "NOT_FOUND", "error": "Khong tim thay file threshold"}

    thresh_file = candidates[0]
    base_name = str(thresh_file).replace("_threshold.json", "")
    name = os.path.basename(base_name)

    # --- Load threshold ---
    with open(thresh_file, "r", encoding="utf-8") as f:
        thr = json.load(f)

    gene    = thr.get("best_gene", {})
    rec_pnl = thr.get("oos_pnl", 0)
    rec_wr  = thr.get("win_rate", 0)
    rec_n   = thr.get("n_trades", 0)

    # --- Parse stream info ---
    info    = parse_model_name(name)
    region  = info["region"]
    stream  = info["stream"]
    cost, win_payout = get_payout(region, stream)

    # --- Thu tai du lieu tu oos_audit.jsonl hoac equity_curve ---
    oos_file = base_name + "_oos_audit.jsonl"
    eq_file  = base_name + "_equity_curve.json"
    daily_results = {}

    if os.path.exists(oos_file):
        try:
            with open(oos_file, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        row = json.loads(line.strip())
                        if row.get("_type") == "AUDIT_HEADER" or not row.get("allocated", False):
                            continue
                        dt = row.get("date", "")
                        if not dt: continue
                        if dt not in daily_results:
                            daily_results[dt] = {"bets": 0, "hits": 0, "pnl": 0, "hit_counts": []}
                        daily_results[dt]["bets"] += 1
                        hit = bool(row.get("hit", False))
                        if hit:
                            daily_results[dt]["hits"] += 1
                        daily_results[dt]["hit_counts"].append(1 if hit else 0)
                        daily_results[dt]["pnl"] += float(row.get("pnl", 0))
                    except Exception:
                        pass
        except Exception:
            pass

    if not daily_results and os.path.exists(eq_file):
        with open(eq_file, "r", encoding="utf-8") as f:
            eq_data = json.load(f)

        if eq_data and isinstance(eq_data, list):
            prev_cum = 0.0
            for row in eq_data:
                dt = row.get("date", "")
                if not dt: continue
                cum = row.get("cumulative_pnl", 0)
                d_pnl = cum - prev_cum
                prev_cum = cum

                if dt not in daily_results:
                    daily_results[dt] = {"bets": 0, "hits": 0, "pnl": 0, "hit_counts": []}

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
                        if "combo" in model_name and d_pnl > 0:
                            daily_results[dt]["hit_counts"].append(1)

    # --- Kiem tra truong hop Zero-Trades Phantom Model ---
    if rec_n == 0 and rec_pnl != 0:
        return {
            "model": name, "region": region, "stream": stream,
            "status": "FAIL",
            "reason": "Phantom Zero-Trade: JSON ghi PnL khac 0 nhung n_trades = 0 (Loi bo loc Outer Gate)",
            "bug_patterns": ["Phantom Zero-Trade: JSON ghi PnL > 0 nhung n_trades = 0"],
            "recorded": {"pnl": rec_pnl, "win_rate": rec_wr, "n_trades": rec_n},
            "audited":  {"pnl": 0, "win_rate": 0, "n_trades": 0, "max_dd": 0, "max_l_streak": 0},
            "diff_pct": {"pnl": 100.0, "win_rate": 0.0, "n_trades": 0.0},
            "max_diff_pct": 100.0,
            "gene": {
                "thr_pct": gene.get("thr_pct"),
                "kelly":   round(gene.get("kelly_fraction", 0), 4),
                "max_dd_limit": round(gene.get("max_dd_limit", 0), 3),
            },
        }


    # --- Neu khong co daily_results, bao SKIP ---
    if not daily_results:
        return {
            "model": name, "region": region, "stream": stream,
            "status": "SKIP",
            "reason": "Khong co oos_audit.jsonl hoac equity_curve.json hop le",
            "recorded": {"pnl": rec_pnl, "win_rate": rec_wr, "n_trades": rec_n}
        }


    # --- Chay Sandbox ---
    audited = evaluate_gene_sandbox(daily_results, gene, stream, win_payout, cost)
    aud_pnl = audited["kelly_pnl"]
    aud_wr  = audited["win_rate"]
    aud_n   = audited["n_trades"]

    # --- Tinh Diff ---
    def diff_pct(rec, aud):
        if rec == 0 and aud == 0: return 0.0
        base = max(abs(rec), abs(aud), 1)
        return abs(rec - aud) / base * 100

    pnl_diff = diff_pct(rec_pnl, aud_pnl)
    wr_diff  = diff_pct(rec_wr, aud_wr)
    n_diff   = diff_pct(rec_n, aud_n)
    max_diff = max(pnl_diff, wr_diff)

    # --- Xac dinh Status ---
    if max_diff <= DIFF_WARN_PCT:
        status = "PASS"
    elif max_diff <= DIFF_FAIL_PCT:
        status = "WARN"
    else:
        status = "FAIL"

    # --- Nhan dien Bug Pattern ---
    bug_pattern = []
    if rec_wr >= 99.9 and rec_n > 100:
        bug_pattern.append("WinRate=100% Suspect (Evaluator count bug?)")
    if gene.get("kelly_fraction", 0) == 0 and rec_pnl > 0:
        bug_pattern.append("Kelly=0 Phantom (Gate da cat Kelly truoc khi luu)")
    if pnl_diff > 50:
        bug_pattern.append("PnL Diff > 50% (OOS Data Leak hoac Logic Mismatch)")
    if rec_n == 0 and aud_n > 0:
        bug_pattern.append("n_trades=0 in JSON (Loi filter allocated khi ghi JSON)")

    return {
        "model":    name,
        "region":   region,
        "stream":   stream,
        "status":   status,
        "recorded": {"pnl": rec_pnl, "win_rate": rec_wr, "n_trades": rec_n},
        "audited":  {"pnl": round(aud_pnl, 0), "win_rate": aud_wr, "n_trades": aud_n,
                     "max_dd": audited["max_dd"], "max_l_streak": audited["max_l_streak"]},
        "diff_pct": {"pnl": round(pnl_diff, 1), "win_rate": round(wr_diff, 1), "n_trades": round(n_diff, 1)},
        "max_diff_pct": round(max_diff, 1),
        "bug_patterns": bug_pattern,
        "gene": {
            "thr_pct": gene.get("thr_pct"),
            "kelly":   round(gene.get("kelly_fraction", 0), 4),
            "max_dd_limit": round(gene.get("max_dd_limit", 0), 3),
        },
    }


# -----------------------------------------------------------------------
# Report Generator
# -----------------------------------------------------------------------
def print_audit_table(results: list):
    """In bang Audit dep len Terminal."""
    PASS_n = sum(1 for r in results if r.get("status") == "PASS")
    WARN_n = sum(1 for r in results if r.get("status") == "WARN")
    FAIL_n = sum(1 for r in results if r.get("status") == "FAIL")
    SKIP_n = sum(1 for r in results if r.get("status") in ("SKIP", "NOT_FOUND"))

    print(f"\n{'='*100}")
    print(f"  CHAMPION GENE AUDIT REPORT — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*100}")
    print(f"  Total: {len(results)} | PASS: {PASS_n} | WARN: {WARN_n} | FAIL: {FAIL_n} | SKIP: {SKIP_n}")
    print(f"{'='*100}\n")

    # Bang chi tiet
    hdr = f"{'Status':<6} {'Model':<45} {'Rec_PnL':>10} {'Aud_PnL':>10} {'PnL_Diff':>9} {'Rec_WR':>7} {'Aud_WR':>7} {'WR_Diff':>8}"
    print(hdr)
    print("-" * 105)

    for r in results:
        if r["status"] in ("SKIP", "NOT_FOUND"):
            print(f"  ⏭️   {r['model']:<45}  [SKIP: {r.get('reason', r.get('error', ''))}]")
            continue

        icon = {"PASS": "✅", "WARN": "⚠️ ", "FAIL": "❌"}.get(r["status"], "?")
        rec = r["recorded"]
        aud = r["audited"]
        dif = r["diff_pct"]
        row = (
            f"{icon} {r['status']:<4} {r['model']:<45} "
            f"{rec['pnl']:>10,.0f} {aud['pnl']:>10,.0f} "
            f"{dif['pnl']:>8.1f}% "
            f"{rec['win_rate']:>7.1f}% {aud['win_rate']:>7.1f}% "
            f"{dif['win_rate']:>7.1f}%"
        )
        print(row)

        if r["bug_patterns"]:
            for bp in r["bug_patterns"]:
                print(f"{'':>9}  -> BUG: {bp}")

    print(f"\n{'='*100}")

    # Chi tiet FAIL
    fails = [r for r in results if r["status"] == "FAIL"]
    if fails:
        print("\n[ACTION REQUIRED] Cac model can xu ly NGAY:")
        for r in fails:
            print(f"  - {r['model']}")
            print(f"    Recorded: PnL={r['recorded']['pnl']:,} | WinRate={r['recorded']['win_rate']}%")
            print(f"    Audited:  PnL={r['audited']['pnl']:,} | WinRate={r['audited']['win_rate']}%")
            print(f"    Bug: {', '.join(r['bug_patterns']) if r['bug_patterns'] else 'Unknown'}")
            print(f"    De xuat:  /debug -> Kiem tra ham Evaluator cua stream '{r['stream']}'")
            print()


def save_audit_results(results: list):
    """Luu ket qua audit vao JSON per-model va report tong hop."""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now().strftime("%Y-%m-%d")

    # Ghi per-model audit JSON
    for r in results:
        if r["status"] in ("SKIP", "NOT_FOUND"):
            continue
        audit_file = CHAMPION_DIR / f"{r['model']}_audit.json"
        audit_data = {
            "audit_date": datetime.now().isoformat(),
            "status": r["status"],
            "max_diff_pct": r["max_diff_pct"],
            "recorded": r["recorded"],
            "audited":  r["audited"],
            "diff_pct": r["diff_pct"],
            "bug_patterns": r["bug_patterns"],
            "production_safe": r["status"] == "PASS",
        }
        with open(audit_file, "w", encoding="utf-8") as f:
            json.dump(audit_data, f, indent=2, ensure_ascii=False)

    # Ghi report tong hop Markdown
    report_path = REPORT_DIR / f"champion_audit_{date_str}.md"
    lines = [
        f"# Champion Gene Audit Report — {date_str}\n",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n",
        f"**Total audited:** {len(results)}\n\n",
        "| Status | Model | Rec PnL | Aud PnL | PnL Diff | Rec WR | Aud WR | Bug |\n",
        "|--------|-------|---------|---------|----------|--------|--------|-----|\n",
    ]
    for r in results:
        if r["status"] in ("SKIP", "NOT_FOUND"):
            continue
        rec = r["recorded"]
        aud = r["audited"]
        dif = r["diff_pct"]
        bugs = "; ".join(r["bug_patterns"]) if r["bug_patterns"] else "-"
        lines.append(
            f"| {r['status']} | `{r['model']}` | {rec['pnl']:,} | {aud['pnl']:,} | "
            f"{dif['pnl']:.1f}% | {rec['win_rate']:.1f}% | {aud['win_rate']:.1f}% | {bugs} |\n"
        )

    with open(report_path, "w", encoding="utf-8") as f:
        f.writelines(lines)

    print(f"\n[OK] Bao cao da luu: {report_path}")


# -----------------------------------------------------------------------
# Main Entry Point
# -----------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Audit Champion Gene — DinhSo ML Auditor")
    parser.add_argument("--model",   type=str, help="Ten model can audit (khong can duoi .json)")
    parser.add_argument("--recent",  type=int, help="Audit N models moi nhat")
    parser.add_argument("--anomaly", action="store_true", help="Chi audit models co WinRate >= 99% hoac PnL nghi ngo")
    parser.add_argument("--stream",  type=str, help="Audit theo stream: match2 / top2 / combo2 / center_match3")
    parser.add_argument("--all",     action="store_true", help="Audit tat ca Champions (co the cham)")
    parser.add_argument("--save",    action="store_true", default=True, help="Luu ket qua audit ra file JSON/MD")
    args = parser.parse_args()

    # Lay danh sach models can audit
    all_thresh_files = sorted(
        CHAMPION_DIR.glob("*_threshold.json"),
        key=lambda x: x.stat().st_mtime, reverse=True
    )

    target_files = []

    if args.model:
        target_files = [f for f in all_thresh_files if args.model in f.name]
        if not target_files:
            print(f"[ERROR] Khong tim thay model '{args.model}'")
            sys.exit(1)

    elif args.recent:
        target_files = all_thresh_files[:args.recent]

    elif args.anomaly:
        # Chi audit model co WinRate=100% hoac kelly=0
        for f in all_thresh_files:
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                wr = d.get("win_rate", 0)
                kelly = d.get("best_gene", {}).get("kelly_fraction", 1)
                rec_pnl = d.get("oos_pnl", 0)
                if wr >= 99.9 or (kelly == 0 and rec_pnl > 0):
                    target_files.append(f)
            except Exception:
                pass

    elif args.stream:
        target_files = [f for f in all_thresh_files if args.stream in f.name]

    else:  # --all hoac default
        target_files = all_thresh_files

    if not target_files:
        print("[WARN] Khong co model nao duoc chon de audit.")
        sys.exit(0)

    print(f"[INFO] Bat dau audit {len(target_files)} Champion models...")

    # Chay Audit
    results = []
    for f in target_files:
        model_name = f.name.replace("_threshold.json", "")
        print(f"  Auditing: {model_name}...", end=" ", flush=True)
        try:
            result = audit_one_champion(model_name)
            status = result.get("status", "?")
            icon = {"PASS": "OK", "WARN": "WARN", "FAIL": "FAIL!", "SKIP": "SKIP"}.get(status, "?")
            print(f"[{icon}]")
            results.append(result)
        except Exception as e:
            print(f"[ERROR: {e}]")
            results.append({"model": model_name, "status": "NOT_FOUND", "error": str(e)})

    # In bao cao
    print_audit_table(results)

    # Luu ket qua
    if args.save:
        save_audit_results(results)


if __name__ == "__main__":
    main()
