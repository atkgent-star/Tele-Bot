"""
report_ml_analyze.py — ML & WFO Deep Intelligence Engine (v2.0)
===============================================================
Báo cáo và phân tích chuyên sâu hệ thống Machine Learning & Optimization:
1. Trạng thái Train song song (Local Scheduler + Cloud GPU Hub 5 Shards)
2. Log Intelligence (Outer Gate Rejection, Time Budget Timeout, Swarm Fallback)
3. Champion Leaderboard & Production Safety Audit (Phát hiện PnL ảo, Audit FAIL)
4. OOS Trade History & Regime Decay (Mẫu 90 ngày gần nhất)
5. Trade Quality Metrics (Sharpe Ratio, Calmar Ratio, Profit Factor, DSR)
6. Optuna DB Convergence & Trial Distribution (SQLite Reader)
7. Gene Anatomy & Cross-Stream Comparison (M1 vs M2 vs M3)
8. XAI Feature Importance & Drift Detection
9. Action Tag Recommendation & Auto-Audit Trigger Hook
"""

import os
import sys
import glob
import json
import math
import re
import sqlite3
import argparse
import subprocess
from datetime import datetime
from collections import defaultdict, deque
from pathlib import Path

# --- Constants & Paths ---
ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

CHAMPION_DIR = ROOT / "models_champion"
MODELS_DIR = ROOT / "models"
LOGS_DIR = ROOT / "logs"
TRAINER_LOG = LOGS_DIR / "trainer_error.log"
CLOUD_STATE_FILE = ROOT / "cloud_job_state.json"
AUTOTRAIN_CONFIG_FILE = ROOT / "autotrain_config.json"
CGH_ROOT = ROOT.parent / "Cloud GPU Hub"
CGH_STATE_DB = CGH_ROOT / "hub_state.db"
CGH_LOG_GLOB = str(CGH_ROOT / "registry" / "temp" / "*" / "dinh-so-xgboost-optuna-wfo-v1.log")


def safe_print(*args, **kwargs):
    """In ra stdout an toan tren Windows/Linux ma khong gay crash encoding."""
    try:
        print(*args, **kwargs)
    except UnicodeEncodeError:
        text = " ".join(str(a) for a in args)
        clean_text = text.encode("ascii", "replace").decode("ascii")
        print(clean_text, **kwargs)


def _has_live_trainer_process() -> bool:
    """Check if any local ML trainer process is currently alive (Kiểm tra tiến trình trainer thật đang chạy)."""
    try:
        import psutil
        trainer_markers = ("base_stream_trainer", "master_dispatcher_job", "run_wfo", "trainer_")
        for proc in psutil.process_iter(["name", "cmdline"]):
            pname = str(proc.info.get("name") or "").lower()
            if "python" not in pname:
                continue
            cmd = " ".join(str(c) for c in (proc.info.get("cmdline") or [])).lower()
            if any(marker in cmd for marker in trainer_markers):
                return True
    except Exception:
        return False
    return False


# -----------------------------------------------------------------------------
# MODULE 1: Check Train State (Local & Cloud)
# -----------------------------------------------------------------------------
def check_train_state(cloud_file=CLOUD_STATE_FILE, autotrain_file=AUTOTRAIN_CONFIG_FILE) -> dict:
    """Kiem tra dong thoi trang thai Cloud Train (Kaggle Shards) va Local Train."""
    result = {
        "cloud": {"status": "UNKNOWN", "master_job_id": None, "shards": {}, "shards_summary": "N/A"},
        "local": {"full_train": False, "background_train": False, "cpu_limit": 0, "active_models": [], "recent_db_mtime": None, "is_training_active": False}
    }
    
    # 1. Cloud Train State (Local JSON cache)
    if os.path.exists(cloud_file):
        try:
            with open(cloud_file, "r", encoding="utf-8") as fp:
                c_data = json.load(fp)
            result["cloud"]["status"] = c_data.get("status", "UNKNOWN")
            result["cloud"]["master_job_id"] = c_data.get("master_job_id")
            shards = c_data.get("shards", {})
            result["cloud"]["shards"] = shards
            
            # Count shard status
            counts = defaultdict(int)
            for _, st in shards.items():
                counts[st] += 1
            summary_parts = [f"{st}: {cnt}" for st, cnt in counts.items()]
            result["cloud"]["shards_summary"] = ", ".join(summary_parts) if summary_parts else "None"

            # Reconcile AUDIT_PENDING against autonomous_pipeline_queue.json (Đối soát trạng thái audit thực tế)
            queued_sids = [sid for sid, st in shards.items() if st == "AUDIT_QUEUED"]
            if queued_sids and result["cloud"]["status"] == "AUDIT_PENDING":
                q_path = os.path.join("cache", "autonomous_pipeline_queue.json")
                if os.path.exists(q_path):
                    try:
                        with open(q_path, "r", encoding="utf-8") as qf:
                            q_list = json.load(qf)
                        q_map = {
                            item["job_id"]: item.get("status", "UNKNOWN")
                            for item in (q_list if isinstance(q_list, list) else [])
                            if isinstance(item, dict) and item.get("job_id")
                        }
                        if any(q_map.get(sid) == "FAILED" for sid in queued_sids):
                            result["cloud"]["status"] = "AUDIT_FAILED"
                        elif all(q_map.get(sid) == "DONE" for sid in queued_sids):
                            result["cloud"]["status"] = "AUDIT_COMPLETED"
                    except Exception:
                        pass
        except Exception as e:
            result["cloud"]["error"] = str(e)

    # 1b. Hub State DB cross-check (CGH real-time state)
    if CGH_STATE_DB.exists():
        try:
            conn = sqlite3.connect(f"file:{CGH_STATE_DB}?mode=ro", uri=True)
            cur = conn.cursor()
            master_id = result["cloud"].get("master_job_id")
            if master_id:
                cur.execute(
                    "SELECT job_id, status, error, updated_at FROM hub_jobs WHERE parent_job_id = ? ORDER BY created_at ASC",
                    (master_id,)
                )
            else:
                cur.execute(
                    "SELECT job_id, status, error, updated_at FROM hub_jobs WHERE project_name = 'Dinh_SO' ORDER BY created_at DESC LIMIT 5"
                )
            rows = cur.fetchall()
            if rows:
                cgh_shards = {}
                counts = defaultdict(int)
                for j_id, st, err, upd in rows:
                    cgh_shards[j_id] = st
                    counts[st] += 1
                result["cloud"]["shards_cgh"] = cgh_shards
                summary_parts = [f"{st}: {cnt}" for st, cnt in counts.items()]
                result["cloud"]["cgh_summary"] = ", ".join(summary_parts)
            conn.close()
        except Exception as e:
            result["cloud"]["cgh_error"] = str(e)
            
    # 2. Local Train Config & Activity
    if os.path.exists(autotrain_file):
        try:
            with open(autotrain_file, "r", encoding="utf-8") as fp:
                a_data = json.load(fp)
            ft = a_data.get("full_train", {})
            bt = a_data.get("background_train", {})
            result["local"]["full_train"] = ft.get("enabled", False)
            result["local"]["background_train"] = bt.get("enabled", False)
            result["local"]["cpu_limit"] = ft.get("cpu_limit_pct", 55) if ft.get("enabled") else bt.get("cpu_limit_pct", 20)
            result["local"]["active_models"] = a_data.get("models", [])
        except Exception as e:
            result["local"]["error"] = str(e)

    # Check Optuna DB recent modified time + live trainer config/process verification
    db_files = list(MODELS_DIR.glob("optuna_wfo_*.db"))
    live_proc_active = _has_live_trainer_process()
    local_cfg_enabled = bool(result["local"]["full_train"] or result["local"]["background_train"])
    if db_files:
        latest_db = max(db_files, key=os.path.getmtime)
        mtime = datetime.fromtimestamp(os.path.getmtime(latest_db))
        result["local"]["recent_db_mtime"] = mtime.strftime("%Y-%m-%d %H:%M:%S")
        # Chỉ đánh dấu active khi có tiến trình trainer thật hoặc config local đang bật kèm DB vừa ghi
        if live_proc_active or (local_cfg_enabled and (datetime.now() - mtime).total_seconds() < 900):
            result["local"]["is_training_active"] = True
    elif live_proc_active:
        result["local"]["is_training_active"] = True

    return result


# -----------------------------------------------------------------------------
# MODULE 2: Log Intelligence (Outer Gate, Timeout, Swarm Fallback)
# -----------------------------------------------------------------------------
def get_latest_cgh_log() -> str | None:
    """Tim file log Cloud GPU Hub gan nhat neu co."""
    if not CGH_ROOT.exists():
        return None
    matches = glob.glob(CGH_LOG_GLOB)
    if not matches:
        return None
    return max(matches, key=os.path.getmtime)


def analyze_trainer_log(log_path=TRAINER_LOG, max_lines=500, prefer_latest=True) -> dict:
    """Doc va phan tich log loi tu trainer de tim nguyen nhan that bai.
    Ho tro ca Local trainer_error.log va Cloud GPU Hub log.
    """
    summary = {
        "log_exists": False,
        "log_source": "None",
        "total_analyzed_lines": 0,
        "time_budget_timeouts": 0,
        "detected_timeout_seconds": None,
        "outer_gate_rejections": 0,
        "swarm_fallbacks": 0,
        "recent_streams_run": [],
        "sample_warnings": []
    }
    
    chosen_log = log_path
    is_cgh_json = False

    # Neu uu tien log moi nhat hoac local log khong ton tai
    if prefer_latest and CGH_ROOT.exists():
        cgh_log = get_latest_cgh_log()
        if cgh_log and os.path.exists(cgh_log):
            local_exists = os.path.exists(log_path) and os.path.getsize(log_path) > 0
            if not local_exists or os.path.getmtime(cgh_log) > os.path.getmtime(log_path):
                chosen_log = Path(cgh_log)
                is_cgh_json = True

    if not os.path.exists(chosen_log):
        return summary
        
    summary["log_exists"] = True
    if is_cgh_json:
        summary["log_source"] = f"Cloud GPU Hub ({chosen_log.parent.name})"
    else:
        summary["log_source"] = f"Local ({chosen_log.name})"

    lines = deque(maxlen=max_lines)
    try:
        with open(chosen_log, "r", encoding="utf-8", errors="replace") as fp:
            for raw_line in fp:
                line_s = raw_line.strip()
                if is_cgh_json:
                    if line_s.startswith(","):
                        line_s = line_s[1:].strip()
                    if line_s.startswith("{") and line_s.endswith("}"):
                        try:
                            obj = json.loads(line_s)
                            data = obj.get("data", "")
                            for sub_line in data.splitlines():
                                if sub_line.strip():
                                    lines.append(sub_line.strip())
                        except Exception:
                            lines.append(line_s)
                    elif line_s:
                        lines.append(line_s)
                else:
                    lines.append(line_s)
        summary["total_analyzed_lines"] = len(lines)
    except Exception as e:
        summary["error"] = str(e)
        return summary

    for line in lines:
        if "Hết Time Budget" in line or "Time Budget" in line:
            summary["time_budget_timeouts"] += 1
            if not summary["detected_timeout_seconds"]:
                t_match = re.search(r"Time Budget \((\d+\.?\d*)s\)", line)
                if t_match:
                    try:
                        summary["detected_timeout_seconds"] = float(t_match.group(1))
                    except Exception:
                        pass
        if "Outer Gate" in line and ("thất bại" in line or "failed" in line or "Không có Champion nào" in line):
            summary["outer_gate_rejections"] += 1
        if "Swarm" in line and ("fallback" in line or "Không có gene nào" in line):
            summary["swarm_fallbacks"] += 1
        if "BẮT ĐẦU MODEL:" in line:
            parts = line.split("BẮT ĐẦU MODEL:")
            if len(parts) > 1:
                model_tag = parts[1].split("LÚC")[0].strip()
                if model_tag not in summary["recent_streams_run"]:
                    summary["recent_streams_run"].append(model_tag)
        elif "Bắt đầu train nhánh [" in line:
            parts = line.split("Bắt đầu train nhánh [")
            if len(parts) > 1:
                model_tag = parts[1].split("]")[0].strip()
                if model_tag not in summary["recent_streams_run"]:
                    summary["recent_streams_run"].append(model_tag)
        if any(keyword in line for keyword in ["[WARNING]", "[ERROR]", "Cảnh báo"]) and len(summary["sample_warnings"]) < 6:
            clean_l = line.replace("[WARNING]", "").replace("[ERROR]", "").strip()
            if clean_l and clean_l not in summary["sample_warnings"]:
                summary["sample_warnings"].append(clean_l[:120])

    return summary


# -----------------------------------------------------------------------------
# MODULE 3: Production Safety Audit Check
# -----------------------------------------------------------------------------
def read_audit_check(threshold_file_path: str) -> dict:
    """Doc file _audit.json tuong ung de xac nhan tinh an toan va do tin cay PnL."""
    audit_path = threshold_file_path.replace("_threshold.json", "_audit.json")
    if not os.path.exists(audit_path):
        return {
            "has_audit": False,
            "status": "UNCHECKED",
            "pnl_diff_pct": None,
            "audited_pnl": None,
            "production_safe": None,
            "audit_version": None,
            "settlement_version": None,
            "unit": "points",
            "bug_patterns": ["Chưa được kiểm toán độc lập (/ml-audit)"]
        }
    
    try:
        with open(audit_path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
            
        status = data.get("status", "UNKNOWN")
        prod_safe = data.get("production_safe", False)
        from src.data.prize_contract import settlement_version_for_stream
        expected_sv = settlement_version_for_stream(threshold_file_path)
        audit_version = data.get("audit_version", "v1")
        settlement_version = data.get("settlement_version", "legacy")
        bug_patterns = list(data.get("bug_patterns", []))
        
        # P1.3 Guard: Audit STALE khong mang PASS
        is_stale = (audit_version != "v2") or (settlement_version != expected_sv)
        if is_stale:
            if status == "PASS":
                status = "STALE"
            prod_safe = False
            bug_patterns.append(f"Audit cũ (chưa xác thực theo schema v2 {expected_sv})")

        return {
            "has_audit": True,
            "status": status,
            "pnl_diff_pct": data.get("diff_pct", {}).get("pnl", data.get("max_diff_pct")),
            "audited_pnl": data.get("audited", {}).get("pnl"),
            "production_safe": prod_safe,
            "audit_version": audit_version,
            "settlement_version": settlement_version,
            "unit": data.get("units", "VND" if "sandbox_simulated" in data else "points"),
            "bug_patterns": bug_patterns,
            "audit_date": data.get("audit_date")
        }
    except Exception as e:
        return {
            "has_audit": True,
            "status": "ERROR",
            "error": str(e),
            "production_safe": False,
            "audit_version": None,
            "settlement_version": None,
            "unit": "points",
            "bug_patterns": [f"Lỗi đọc file audit: {e}"]
        }


# -----------------------------------------------------------------------------
# MODULE 4: OOS Trade History & Regime Decay Analysis
# -----------------------------------------------------------------------------
def parse_oos_jsonl_sample(threshold_file_path: str, sample_days=90) -> dict:
    """Doc an toan bo nho 90 dong cuoi cua file _oos_audit.jsonl de do Regime Decay."""
    jsonl_path = threshold_file_path.replace("_threshold.json", "_oos_audit.jsonl")
    result = {
        "has_oos_log": False,
        "sample_days": 0,
        "recent_pnl": 0.0,
        "recent_win_rate": 0.0,
        "recent_trades": 0,
        "regime_decay_warning": False
    }
    
    if not os.path.exists(jsonl_path):
        return result

    result["has_oos_log"] = True
    tail_lines = deque(maxlen=sample_days)
    try:
        with open(jsonl_path, "r", encoding="utf-8", errors="replace") as fp:
            for line in fp:
                l_str = line.strip()
                if l_str:
                    tail_lines.append(l_str)
    except Exception:
        return result

    if not tail_lines:
        return result

    result["sample_days"] = len(tail_lines)
    total_bets = 0
    total_hits = 0
    recent_pnl = 0.0

    for l_str in tail_lines:
        try:
            row = json.loads(l_str)
            pnl = float(row.get("pnl", row.get("daily_pnl", 0.0)))
            bets = int(row.get("bets", row.get("n_bets", row.get("allocated", 0))))
            hits = int(row.get("hit", row.get("hits", row.get("n_hits", 0))))
            recent_pnl += pnl
            total_bets += bets
            total_hits += hits
        except Exception:
            continue

    result["recent_pnl"] = round(recent_pnl, 2)
    result["recent_trades"] = total_bets
    result["recent_win_rate"] = round((total_hits / total_bets * 100.0), 2) if total_bets > 0 else 0.0
    
    # Canh bao Regime Decay neu gan day am PnL
    if recent_pnl < 0:
        result["regime_decay_warning"] = True

    return result


# -----------------------------------------------------------------------------
# MODULE 5: Trade Quality Metrics (Sharpe, Calmar, Profit Factor)
# -----------------------------------------------------------------------------
def compute_trade_quality_score(eq_data: list, n_trades: int, oos_pnl: float) -> dict:
    """Tinh toan Sharpe Ratio, Calmar Ratio, Profit Factor tu Equity Curve."""
    metrics = {
        "sharpe_ratio": 0.0,
        "calmar_ratio": 0.0,
        "profit_factor": 0.0,
        "max_drawdown_vnd": 0.0,
        "max_lose_streak": 0,
        "total_cost": 0.0
    }
    if not eq_data or not isinstance(eq_data, list):
        return metrics

    daily_pnls = []
    prev_pnl = 0.0
    gross_profit = 0.0
    gross_loss = 0.0
    m_pnl = 0.0
    m_dd = 0.0
    cur_lose_streak = 0
    max_lose_streak = 0
    total_cost = 0.0

    for row in eq_data:
        cum_pnl = float(row.get("cumulative_pnl", 0.0))
        cost = row.get("cumulative_cost", None)
        if cost is not None and cost > total_cost:
            total_cost = cost
            
        pnl_diff = cum_pnl - prev_pnl
        prev_pnl = cum_pnl
        daily_pnls.append(pnl_diff)

        if pnl_diff > 0:
            gross_profit += pnl_diff
            cur_lose_streak = 0
        elif pnl_diff < 0:
            gross_loss += abs(pnl_diff)
            cur_lose_streak += 1
            if cur_lose_streak > max_lose_streak:
                max_lose_streak = cur_lose_streak

        if cum_pnl > m_pnl:
            m_pnl = cum_pnl
        dd = m_pnl - cum_pnl
        if dd > m_dd:
            m_dd = dd

    metrics["max_drawdown_vnd"] = round(m_dd, 2)
    metrics["max_lose_streak"] = max_lose_streak
    metrics["total_cost"] = round(total_cost, 2)

    # Profit factor
    if gross_loss > 0:
        metrics["profit_factor"] = round(gross_profit / gross_loss, 2)
    elif gross_profit > 0:
        metrics["profit_factor"] = 99.0

    # Calmar ratio
    if m_dd > 0 and oos_pnl > 0:
        metrics["calmar_ratio"] = round(oos_pnl / m_dd, 2)

    # Annualized Sharpe (gia dinh 365 ngay)
    if len(daily_pnls) > 5:
        mean_pnl = sum(daily_pnls) / len(daily_pnls)
        variance = sum((x - mean_pnl) ** 2 for x in daily_pnls) / (len(daily_pnls) - 1)
        std_pnl = math.sqrt(variance) if variance > 0 else 0.0
        if std_pnl > 0:
            metrics["sharpe_ratio"] = round((mean_pnl / std_pnl) * math.sqrt(365), 2)

    return metrics


# -----------------------------------------------------------------------------
# MODULE 6: Optuna DB Convergence & Trial Distribution
# -----------------------------------------------------------------------------
def analyze_optuna_dbs(models_dir=MODELS_DIR) -> list:
    """Truy van SQLite Optuna DB de kiem tra tien do va toc do hoi tu (v3+ varchar state compatible)."""
    results = []
    # Quét tất cả optuna DBs bao gồm cả WFO streams và A_Allocator
    db_paths = sorted(
        glob.glob(str(models_dir / "optuna_wfo_*.db")) +
        glob.glob(str(models_dir / "optuna_a_allocator*.db")),
        key=lambda p: os.path.getmtime(p),
        reverse=True
    )
    
    for db_path in db_paths:
        db_name = os.path.basename(db_path)
        item = {
            "db_name": db_name,
            "total_trials": 0,
            "complete_trials": 0,
            "pruned_trials": 0,
            "fail_trials": 0,
            "best_value": None,
            "convergence_ratio": 0.0,
            "converged": False
        }
        
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cursor = conn.cursor()
            
            # Check direction từ study_directions (hỗ trợ cả string Optuna v3+ lẫn int v2: 1=MINIMIZE, 2=MAXIMIZE; mặc định maximize cho DinhSo)
            direction = "maximize"
            try:
                dir_row = cursor.execute("SELECT direction FROM study_directions LIMIT 1").fetchone()
                if dir_row and dir_row[0] is not None:
                    raw_dir = dir_row[0]
                    if raw_dir == 2 or str(raw_dir).strip() == "2" or "maximize" in str(raw_dir).lower():
                        direction = "maximize"
                    else:
                        direction = str(raw_dir).lower()
            except Exception:
                pass

            # Check trial states (Hỗ trợ cả varchar Optuna v3+ lẫn integer v2)
            cursor.execute("SELECT state, COUNT(*) FROM trials GROUP BY state")
            for state_val, cnt in cursor.fetchall():
                item["total_trials"] += cnt
                s_str = str(state_val).upper()
                if state_val == 1 or "COMPLETE" in s_str:
                    item["complete_trials"] += cnt
                elif state_val == 2 or "PRUNED" in s_str:
                    item["pruned_trials"] += cnt
                elif state_val == 3 or "FAIL" in s_str:
                    item["fail_trials"] += cnt

            # Get best value
            agg_fn = "MAX" if "maximize" in direction else "MIN"
            try:
                cursor.execute(f"SELECT {agg_fn}(value) FROM trial_values")
                best_row = cursor.fetchone()
                if best_row and best_row[0] is not None:
                    item["best_value"] = round(float(best_row[0]), 2)
            except Exception:
                pass

            # Check convergence (last 50 trials vs overall best)
            try:
                cursor.execute(f"""
                    SELECT {agg_fn}(tv.value) 
                    FROM trial_values tv 
                    JOIN trials t ON tv.trial_id = t.trial_id 
                    WHERE t.trial_id >= (SELECT MAX(trial_id) - 50 FROM trials)
                """)
                last50_row = cursor.fetchone()
                if last50_row and last50_row[0] is not None and item["best_value"] is not None:
                    last50_best = float(last50_row[0])
                    if abs(item["best_value"]) > 1e50:
                        item["convergence_ratio"] = 0.0
                        item["converged"] = False
                    elif item["best_value"] != 0:
                        ratio = abs(last50_best / item["best_value"])
                        item["convergence_ratio"] = round(min(ratio, 1.0), 3)
                        if ratio >= 0.95:
                            item["converged"] = True
            except Exception:
                pass

            conn.close()
            results.append(item)
        except Exception as e:
            item["error"] = str(e)
            results.append(item)
            
    return results


# -----------------------------------------------------------------------------
# MODULE 7: Gene Cross-Comparison Across Regions
# -----------------------------------------------------------------------------
def cross_compare_genes(champions: list) -> dict:
    """So sanh phan phoi Gene theo tung Stream qua cac phan he M1, M2, M3."""
    streams = defaultdict(list)
    for c in champions:
        name = c["name"].lower()
        stream_type = "unknown"
        for st in ["combo2", "match2", "top2", "match3", "top3", "center_match3", "a_allocator"]:
            if st in name:
                stream_type = st
                break
        streams[stream_type].append(c)

    summary = {}
    for st, group in streams.items():
        if not group:
            continue
        valid_genes = [c["gene"] for c in group if c.get("gene")]
        if not valid_genes:
            continue
            
        thr_list = [g.get("thr_pct", 0) for g in valid_genes if isinstance(g.get("thr_pct"), (int, float))]
        kelly_list = [g.get("kelly_fraction", 0) for g in valid_genes if isinstance(g.get("kelly_fraction"), (int, float))]
        depth_list = [g.get("max_depth", 0) for g in valid_genes if isinstance(g.get("max_depth"), (int, float))]
        lr_list = [g.get("lr", 0) for g in valid_genes if isinstance(g.get("lr"), (int, float))]

        summary[st] = {
            "model_count": len(group),
            "avg_thr_pct": round(sum(thr_list) / len(thr_list), 1) if thr_list else "N/A",
            "avg_kelly": round(sum(kelly_list) / len(kelly_list), 4) if kelly_list else "N/A",
            "avg_depth": round(sum(depth_list) / len(depth_list), 1) if depth_list else "N/A",
            "avg_lr": round(sum(lr_list) / len(lr_list), 4) if lr_list else "N/A",
            "models": [c["name"] for c in group]
        }
    return summary


# -----------------------------------------------------------------------------
# MODULE 8: Action Tag System & Auto-Audit Hook
# -----------------------------------------------------------------------------
def generate_action_tags(champion: dict) -> list:
    """Gan the hanh dong (Action Tags) de huong dan ky su va he thong xu ly."""
    tags = []
    audit = champion.get("audit", {})
    oos = champion.get("oos_sample", {})
    pnl = champion.get("oos_pnl", 0)
    gene = champion.get("gene", {})

    # 1. Audit Check
    if audit.get("status") == "FAIL":
        tags.append("🔴 ACTION_QUARANTINE_AUDIT_FAIL")
    elif audit.get("status") == "UNCHECKED":
        tags.append("🟡 ACTION_NEEDS_AUDIT")

    # 2. PnL Check
    if pnl and pnl > 0:
        if audit.get("status") == "PASS" and champion.get("wfo_certified"):
            tags.append("🟢 ACTION_PRODUCTION_CERTIFIED")
        elif audit.get("status") != "FAIL":
            tags.append("🟢 ACTION_CANDIDATE_LEADER")
    else:
        tags.append("❌ ACTION_NEGATIVE_PNL")

    # 3. Regime Decay Check (Cảnh báo suy thoái phân phối gần đây)
    if oos.get("regime_decay_warning"):
        tags.append("⚠️ ACTION_REGIME_DECAY")

    # 4. Excessive Breadth Drag Check (Cảnh báo Allocate quá rộng gây bào mòn vốn)
    anomalies = audit.get("anomalies", []) or []
    bug_patterns = audit.get("bug_patterns", []) or []
    sample_days = oos.get("sample_days", 90) or 90
    recent_trades = oos.get("recent_trades", 0) or 0
    if "EXCESSIVE_BREADTH_DRAG" in anomalies or "EXCESSIVE_BREADTH_DRAG" in bug_patterns:
        tags.append("⚠️ ACTION_EXCESSIVE_BREADTH")
    elif sample_days > 0 and recent_trades > sample_days * 20:
        tags.append("⚠️ ACTION_EXCESSIVE_BREADTH")

    # 5. Sniper / Penalty Syndrome
    thr = gene.get("thr_pct", gene.get("threshold_pct", 0))
    kelly = gene.get("kelly_fraction", gene.get("base_kelly_fraction", 0))
    if isinstance(thr, (int, float)) and thr >= 97 and isinstance(kelly, (int, float)) and kelly < 0.003:
        tags.append("🟡 ACTION_SNIPER_MICRO_STAKE")

    return tags


def run_auto_audit_for_champions(champions: list, limit=3) -> list:
    """Kich hoat script audit_champion_gene tu dong cho cac model chua audit hoac bi nghi van."""
    audit_targets = []
    for c in champions:
        audit = c.get("audit", {})
        if audit.get("status") in ["UNCHECKED", "FAIL"] or not audit.get("has_audit"):
            audit_targets.append(c["name"])

    executed = []
    for target in audit_targets[:limit]:
        safe_print(f"🔬 [AUTO-AUDIT TRIGGER] Đang kích hoạt kiểm toán cho: {target}...")
        try:
            cmd = [sys.executable, "-m", "src.scripts.audit_champion_gene", "--model", target]
            proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
            executed.append({
                "model": target,
                "exit_code": proc.returncode,
                "output_preview": proc.stdout[-300:] if proc.stdout else proc.stderr[-300:]
            })
        except Exception as e:
            executed.append({"model": target, "error": str(e)})

    return executed


# -----------------------------------------------------------------------------
# MAIN PIPELINE
# -----------------------------------------------------------------------------
def load_all_champions_intelligence() -> list:
    """Quet toan bo thu muc models_champion va nap day du thong tin da chieu."""
    threshold_files = glob.glob(str(CHAMPION_DIR / "*_threshold.json"))
    champions = []

    for f_path in threshold_files:
        try:
            with open(f_path, "r", encoding="utf-8") as fp:
                d = json.load(fp)
            name = os.path.basename(f_path).replace("_threshold.json", "")
            gene = d.get("best_gene", d.get("gene", {}))
            oos_pnl = float(d.get("pnl") or d.get("oos_pnl") or d.get("audited_pnl") or d.get("sandbox_pnl") or 0.0)
            n_trades = int(d.get("n_trades") or d.get("trades") or d.get("oos_trades") or 0)
            win_rate = float(d.get("win_rate") or d.get("oos_win_rate") or 0.0)

            # Audit check
            audit_info = read_audit_check(f_path)

            # OOS Tail sample (90 days)
            oos_sample = parse_oos_jsonl_sample(f_path, sample_days=90)

            # Equity Curve & Quality Metrics
            eq_path = f_path.replace("_threshold.json", "_equity_curve.json")
            eq_data = []
            if os.path.exists(eq_path):
                try:
                    with open(eq_path, "r", encoding="utf-8") as eq_fp:
                        eq_data = json.load(eq_fp)
                except Exception:
                    pass
            else:
                # Equity curve missing (e.g. MB_m1_match2_win_7) — graceful fallback, quality metrics return 0.0 (not model error)
                pass
            quality_metrics = compute_trade_quality_score(eq_data, n_trades, oos_pnl)

            # XAI Top Features
            top_xai = "N/A"
            xai_path = f_path.replace("_threshold.json", "_xai_importance.json")
            if os.path.exists(xai_path):
                try:
                    with open(xai_path, "r", encoding="utf-8") as xai_fp:
                        xai_data = json.load(xai_fp)
                    if xai_data and isinstance(xai_data, dict):
                        sorted_xai = sorted(xai_data.items(), key=lambda item: item[1], reverse=True)
                        top_xai = ", ".join([k for k, _ in sorted_xai[:2]])
                except Exception:
                    pass

            champ_dict = {
                "name": name,
                "threshold_path": f_path,
                "oos_pnl": oos_pnl,
                "n_trades": n_trades,
                "win_rate": win_rate,
                "wfo_certified": d.get("wfo_certified", False),
                "cpcv_certified": d.get("cpcv_certified", False),
                "gene": gene,
                "audit": audit_info,
                "oos_sample": oos_sample,
                "quality": quality_metrics,
                "top_xai": top_xai,
                "lineage": d.get("lineage", {})
            }
            champ_dict["action_tags"] = generate_action_tags(champ_dict)
            champions.append(champ_dict)

        except Exception as e:
            safe_print(f"[ERROR] Lỗi nạp champion {f_path}: {e}")

    # Sort descending by OOS PnL
    champions.sort(key=lambda x: x["oos_pnl"] or 0, reverse=True)
    return champions


def main():
    parser = argparse.ArgumentParser(description="ML & WFO Intelligence Analyst (v2.0)")
    parser.add_argument("--mode", default="all", choices=["all", "champions", "train-state", "logs", "audit", "oos", "gene", "optuna"], help="Chế độ báo cáo")
    parser.add_argument("--top", type=int, default=10, help="Số lượng top models hiển thị")
    parser.add_argument("--auto-audit", action="store_true", help="Tự động kích hoạt /ml-audit cho các model chưa kiểm toán")
    parser.add_argument("--json", action="store_true", help="Xuất kết quả định dạng JSON")
    args = parser.parse_args()

    # 1. Load context & Champions
    champions = load_all_champions_intelligence()
    train_state = check_train_state()
    log_summary = analyze_trainer_log()
    optuna_summary = analyze_optuna_dbs()
    gene_summary = cross_compare_genes(champions)

    if args.auto_audit:
        auto_audit_results = run_auto_audit_for_champions(champions)
        # Reload champions after audit
        champions = load_all_champions_intelligence()

    if args.json:
        output_payload = {
            "timestamp": datetime.now().isoformat(),
            "train_state": train_state,
            "log_summary": log_summary,
            "optuna_summary": optuna_summary,
            "gene_summary": gene_summary,
            "champions": champions[:args.top]
        }
        safe_print(json.dumps(output_payload, indent=2, ensure_ascii=False))
        return

    # -------------------------------------------------------------------------
    # PRINT REPORT
    # -------------------------------------------------------------------------
    safe_print("\n" + "=" * 120)
    safe_print("🧠 ML & WFO DEEP INTELLIGENCE REPORT (v2.0) — DINH SO")
    safe_print("=" * 120)

    failed_audits = [c for c in champions if c["audit"]["status"] == "FAIL"]

    # 1. TRAIN STATE SECTION
    if args.mode in ["all", "train-state"]:
        safe_print("\n📌 [1] TRẠNG THÁI HUẤN LUYỆN (TRAINING ENVIRONMENT)")
        safe_print("-" * 120)
        c_st = train_state["cloud"]
        l_st = train_state["local"]
        safe_print(f"☁️  CLOUD GPU HUB : Status=[{c_st['status']}] | Job=[{c_st['master_job_id'] or 'None'}] | Shards: {c_st['shards_summary']}")
        if c_st.get("cgh_summary") and c_st.get("cgh_summary") != c_st.get("shards_summary"):
            safe_print(f"   ↳ [hub_state.db]: Shards thực tế: {c_st['cgh_summary']}")
        local_status_str = "🟢 Đang chạy (Active DB write)" if l_st["is_training_active"] else "⚪ Đang dừng (Idle)"
        safe_print(f"💻 LOCAL TRAIN    : Status=[{local_status_str}] | Full={l_st['full_train']} | Background={l_st['background_train']} | CPU Limit={l_st['cpu_limit']}% | DB Mtime={l_st['recent_db_mtime'] or 'N/A'}")

    # 2. LOG INTELLIGENCE SECTION
    if args.mode in ["all", "logs"]:
        safe_print(f"\n📌 [2] LOG INTELLIGENCE & REJECTION AUDIT ({log_summary.get('log_source', 'trainer_error.log')})")
        safe_print("-" * 120)
        if log_summary["log_exists"]:
            safe_print(f"📊 Quét {log_summary['total_analyzed_lines']} dòng log [{log_summary.get('log_source', '')}] | Time Budget Timeouts: {log_summary['time_budget_timeouts']} | Outer Gate Rejections: {log_summary['outer_gate_rejections']} | Swarm Fallbacks: {log_summary['swarm_fallbacks']}")
            if log_summary["recent_streams_run"]:
                safe_print(f"🔄 Các luồng vừa chạy gần nhất: {', '.join(log_summary['recent_streams_run'])}")
            if log_summary["sample_warnings"]:
                safe_print("⚠️  Mẫu cảnh báo từ Trainer:")
                for w in log_summary["sample_warnings"][:4]:
                    safe_print(f"   • {w}")
        else:
            safe_print("ℹ️  Không tìm thấy log phù hợp.")

    # 3. CHAMPIONS LEADERBOARD & AUDIT SAFETY
    if args.mode in ["all", "champions", "audit", "oos"]:
        safe_print(f"\n📌 [3] BẢNG XẾP HẠNG CHAMPIONS & KIỂM ĐỊNH AN TOÀN ({len(champions)} models)")
        safe_print("-" * 120)
        header = f"{'Model':<40} {'PnL (₫)':>12} {'Sharpe':>7} {'Win%':>7} {'90d PnL':>10} {'Audit Status':<15} {'Action Tag'}"
        safe_print(header)
        safe_print("-" * 120)

        positive_champs = [c for c in champions if c["oos_pnl"] and c["oos_pnl"] > 0]
        for c in positive_champs[:args.top]:
            pnl_str = f"+{c['oos_pnl']:,}"
            sharpe_str = f"{c['quality']['sharpe_ratio']:.2f}"
            win_str = f"{c['win_rate']:.1f}%"
            recent_pnl = c['oos_sample']['recent_pnl']
            recent_pnl_str = f"{recent_pnl:+,.0f}" if c['oos_sample']['has_oos_log'] else "N/A"
            
            # Audit status display
            audit_st = c['audit']['status']
            if audit_st == "PASS":
                audit_display = "✅ PASS"
            elif audit_st == "FAIL":
                audit_display = f"❌ FAIL ({c['audit']['pnl_diff_pct']}%)"
            elif audit_st == "UNCHECKED":
                audit_display = "🟡 UNCHECKED"
            else:
                audit_display = f"⚪ {audit_st}"

            # Hiển thị trực tiếp cảnh báo suy thoái (Regime Decay) và rủi ro vốn (Excessive Breadth)
            warning_tags = [t for t in c["action_tags"] if t.startswith("⚠️") or t.startswith("🔴")]
            if warning_tags:
                display_tag = " ".join(warning_tags)
            else:
                display_tag = c["action_tags"][0] if c["action_tags"] else "NONE"
            row = f"{c['name']:<40} {pnl_str:>12} {sharpe_str:>7} {win_str:>7} {recent_pnl_str:>10} {audit_display:<15} {display_tag}"
            safe_print(row)

        # Print Critical Audit Alerts
        failed_audits = [c for c in champions if c["audit"]["status"] == "FAIL"]
        if failed_audits:
            safe_print("\n🚨 CẢNH BÁO KIỂM ĐỊNH AN TOÀN (PRODUCTION AUDIT FAILURES):")
            for fa in failed_audits:
                rec_pnl_str = f"{fa['oos_pnl']:,}" if fa['oos_pnl'] is not None else "N/A"
                safe_print(f"   🔴 [{fa['name']}]: Recorded={rec_pnl_str} vs Audited={fa['audit']['audited_pnl']} (Lệch {fa['audit']['pnl_diff_pct']}%)")
                for bp in fa["audit"]["bug_patterns"]:
                    safe_print(f"      ↳ {bp}")

    # 4. GENE CROSS-COMPARISON
    if args.mode in ["all", "gene"]:
        safe_print("\n📌 [4] SO SÁNH PHÂN PHỐI GENE THEO LUỒNG (CROSS-STREAM GENE ANATOMY)")
        safe_print("-" * 120)
        safe_print(f"{'Stream':<16} {'Models':>7} {'Avg Thr%':>10} {'Avg Kelly':>11} {'Avg Depth':>10} {'Avg LR':>9}")
        safe_print("-" * 120)
        for st, g_data in gene_summary.items():
            safe_print(f"{st:<16} {g_data['model_count']:>7} {str(g_data['avg_thr_pct']):>10} {str(g_data['avg_kelly']):>11} {str(g_data['avg_depth']):>10} {str(g_data['avg_lr']):>9}")

    # 5. OPTUNA CONVERGENCE
    if args.mode in ["all", "optuna"]:
        safe_print("\n📌 [5] ĐỘ HỘI TỤ CƠ SỞ DỮ LIỆU OPTUNA (OPTUNA SQLITE CONVERGENCE)")
        safe_print("-" * 120)
        safe_print(f"{'Optuna DB':<35} {'Trials':>8} {'Complete':>9} {'Pruned':>8} {'Best Obj':>12} {'Convergence':>12}")
        safe_print("-" * 120)
        for op in optuna_summary[:8]:
            best_str = f"{op['best_value']:,}" if isinstance(op['best_value'], (int, float)) else "N/A"
            conv_str = f"{op['convergence_ratio'] * 100:.1f}% ({'✅' if op['converged'] else '⏳'})"
            safe_print(f"{op['db_name']:<35} {op['total_trials']:>8} {op['complete_trials']:>9} {op['pruned_trials']:>8} {best_str:>12} {conv_str:>12}")

    # 6. ACTION RECOMMENDATION PLAN
    safe_print("\n" + "=" * 120)
    safe_print("🎯 KẾ HOẠCH HÀNH ĐỘNG ĐỀ XUẤT (ACTION RECOMMENDATION PLAN)")
    safe_print("=" * 120)
    
    # Check unchecked models
    unchecked_models = [c['name'] for c in champions if c['audit']['status'] == 'UNCHECKED']
    if unchecked_models:
        safe_print(f"👉 1. Cần chạy kiểm toán /ml-audit cho {len(unchecked_models)} models chưa kiểm định:")
        safe_print(f"      Gõ lệnh: python -m src.scripts.audit_champion_gene --recent {min(len(unchecked_models), 5)}")
    
    # Check failed models
    if failed_audits:
        safe_print(f"👉 2. CÁCH LY KHẨN CẤP {len(failed_audits)} models bị FAIL audit (không cho phát lệnh live trade):")
        for fa in failed_audits:
            safe_print(f"      • {fa['name']}")

    # Check timeout/outer gate
    if log_summary.get("time_budget_timeouts", 0) > 0:
        sec = log_summary.get("detected_timeout_seconds")
        budget_str = f" ({sec:.0f}s ~ {sec/3600:.1f}h)" if sec else ""
        safe_print(f"👉 3. Time Budget của Trainer{budget_str} đã chạm trần khiến stream bị ngắt sớm. Đề xuất: Tăng tổng thời gian chạy (timeout_seconds / budget) hoặc giảm bớt số stream phân bổ cho mỗi Worker.")

    safe_print("=" * 120 + "\n")


if __name__ == "__main__":
    main()
