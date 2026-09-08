import pandas as pd
import glob
import json
import os

def export_unified_signals(stream: str = "match2"):
    records = []
    for audit_path in glob.glob(f"models_champion/MB_*_{stream}_win_*_oos_audit.jsonl"):
        champ_name = os.path.basename(audit_path).replace("_oos_audit.jsonl", "")
        with open(audit_path, encoding="utf-8") as f:
            for line in f:
                if not line.strip(): continue
                t = json.loads(line.strip())
                if t.get("_type") == "AUDIT_HEADER": continue
                
                records.append({
                    "date": t["date"], "stream": stream,
                    "signal_source": "oos_backtest",
                    "proba": t.get("proba", 0.0),
                    "hit": t.get("hit", False),
                    "pnl_units": int(t.get("pnl", 0)),
                    "champion_name": champ_name
                })
    
    if records:
        df = pd.DataFrame(records)
        df["year"] = pd.to_datetime(df["date"]).dt.year.astype("int16")
        os.makedirs(f"exports/signals_unified/stream={stream}", exist_ok=True)
        df.to_parquet(
            f"exports/signals_unified/stream={stream}",
            partition_cols=["year"], engine="pyarrow", index=False
        )
        print(f"✅ Exported {len(df)} signals for {stream}")
    else:
        print(f"⚠️ Không tìm thấy OOS audit log nào cho stream {stream}")

if __name__ == "__main__":
    import sys
    stream_type = sys.argv[1] if len(sys.argv) > 1 else "match2"
    export_unified_signals(stream_type)
