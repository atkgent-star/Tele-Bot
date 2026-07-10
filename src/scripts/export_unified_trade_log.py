"""
Sprint 42 — Task DS-2: Unified Trade Log Exporter
===================================================
Mục đích: Gộp các file audit của từng stream thành một file Parquet chuẩn
để DS/Quant có thể load nhanh vào Jupyter/Polars phân tích.

Output: cache/trade_log/unified_trades_MB_latest.parquet
"""
import os
import json
import glob
import pandas as pd
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

def export_unified_trade_log():
    os.makedirs("cache/trade_log", exist_ok=True)
    audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
    
    if not audit_files:
        logger.warning("Không tìm thấy file *_oos_audit.jsonl nào.")
        return False
        
    records = []
    logger.info("Đang đọc và parse các file OOS Audit...")
    for audit_path in audit_files:
        basename = os.path.basename(audit_path)
        parts = basename.split("_")
        if len(parts) < 4:
            continue
        module = parts[1]
        stream = parts[2]
        
        with open(audit_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    t = json.loads(line)
                except Exception:
                    continue
                
                if t.get("_type") == "AUDIT_HEADER":
                    continue
                
                if t.get("allocated"):
                    records.append({
                        "date": t.get("date", ""),
                        "stream": f"{module}_{stream}",
                        "number": t.get("number", -1),
                        "proba": float(t.get("proba", 0.0)),
                        "threshold": float(t.get("threshold", 0.0)),
                        "allocated": bool(t.get("allocated", False)),
                        "hit": bool(t.get("hit", False)),
                        "pnl": float(t.get("pnl", 0.0)),
                        "bankroll_before": float(t.get("bankroll_before", 0.0)),
                        "bankroll_after": float(t.get("bankroll_after", 0.0)),
                        "drawdown_pct": float(t.get("drawdown_pct", 0.0)),
                        "kelly_fraction": float(t.get("kelly_fraction", 0.0)),
                        "bet_amount_vnd": float(t.get("bet_amount_vnd", 0.0)),
                        "regime": t.get("regime", "unknown"),
                        "source": "oos_audit"
                    })
                    
    if not records:
        logger.warning("Không có bản ghi trade hợp lệ (allocated=True) nào.")
        return False
        
    logger.info(f"Đã gộp thành công {len(records)} records. Tiến hành lưu Parquet...")
    df = pd.DataFrame(records)
    
    # Sort theo thời gian để dễ time-series analysis
    df = df.sort_values(by=["date", "stream"]).reset_index(drop=True)
    
    out_path = "cache/trade_log/unified_trades_MB_latest.parquet"
    df.to_parquet(out_path, engine="pyarrow", index=False)
    
    logger.info(f"✅ Đã lưu Parquet File: {out_path} (Dung lượng: {os.path.getsize(out_path) / 1024 / 1024:.2f} MB)")
    return True

if __name__ == "__main__":
    export_unified_trade_log()
