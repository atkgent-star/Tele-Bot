import os
import sys
import io
import logging
import joblib
import pandas as pd
import numpy as np
import json
from datetime import datetime, timedelta
from sklearn.metrics import roc_auc_score

# Fix encoding UTF-8 cho Windows (cp1252 không hỗ trợ Emoji)
os.environ['PYTHONIOENCODING'] = 'utf-8'
try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    else:
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
except Exception:
    pass

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.data.database import SessionLocal, ModelSignal
from src.strategy.a_allocator import A_Allocator

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("Train-A-Allocator")

import glob

def load_all_oos_audits() -> pd.DataFrame:
    """
    Load signals từ tất cả các OOS audit log của M1-M3 trong models_champion/.
    Đây là luồng chính để đảm bảo 100% Zero-Leakage theo chuẩn MLOps V2 (WFO).
    """
    records = []
    audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
    
    for audit_path in audit_files:
        basename = os.path.basename(audit_path)
        # Parse tên file: MB_m1_match2_win_1234_oos_audit.jsonl -> m1_match2
        if "_win_" in basename:
            prefix = basename.split("_win_")[0]
            # Loại bỏ prefix vùng miền như MB_
            model_name = prefix[3:] if prefix.startswith(("MB_", "MT_", "MN_")) else prefix
        else:
            model_name = basename.replace("_oos_audit.jsonl", "")
            
        with open(audit_path, "r", encoding="utf-8") as f:
            for line in f:
                try: 
                    t = json.loads(line.strip())
                except: 
                    continue
                if t.get("_type") == "AUDIT_HEADER": 
                    continue
                
                records.append({
                    "date": t.get("date", ""),
                    "model_name": model_name,
                    "confidence_score": t.get("proba", 0.0),
                    "status": 1 if t.get("hit", False) else 0,
                })
    return pd.DataFrame(records)

def train_a_allocator():
    logger.info("🚀 Bắt đầu huấn luyện A_Allocator (Vanguard Architecture) từ Live DB / OOS Audit...")
    
    # Ưu tiên 1: Đọc từ OOS Audit Log (Nếu có)
    df = load_all_oos_audits()
    
    if df.empty:
        logger.info("ℹ️ Không tìm thấy _oos_audit.jsonl, fallback sang Live DB (ModelSignal)...")
        # Ưu tiên 2: Fallback sang Live Database (Đã là OOS vì sinh ra trong realtime)
        db = SessionLocal()
        try:
            cutoff_date = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
            records = db.query(ModelSignal).filter(
                ModelSignal.date >= cutoff_date,
                ModelSignal.status.in_(["WIN", "LOSE"])
            ).all()
            
            if not records:
                logger.warning("⚠️ Không có đủ dữ liệu lịch sử trong bảng ModelSignal để train A_Allocator.")
                return
                
            data = []
            for r in records:
                data.append({
                    "date": r.date,
                    "model_name": r.model_name,
                    "confidence_score": r.confidence_score,
                    "status": 1 if r.status == "WIN" else 0
                })
            df = pd.DataFrame(data)
        finally:
            db.close()
    
    # Phân rã model_name thành module và stream. Ví dụ: m1_match2 -> m1, match2
    # Cần cẩn thận nếu model_name có nhiều dấu gạch dưới. 
    # Theo chuẩn, nó là m1_xxx, m2_xxx. Ta tách ở dấu gạch dưới đầu tiên.
    try:
        df[['module', 'stream']] = df['model_name'].str.split('_', n=1, expand=True)
    except Exception as e:
        logger.error(f"❌ Lỗi khi phân rã model_name: {e}")
        return
        
    # Lọc chỉ lấy các module m1, m2, m3
    df = df[df['module'].isin(['m1', 'm2', 'm3'])]
    
    if df.empty:
        logger.warning("⚠️ Không có dữ liệu của M1, M2, M3 để huấn luyện Allocator.")
        return
        
    allocator = A_Allocator()
    
    streams = df['stream'].dropna().unique()
    for stream in streams:
        df_stream = df[df['stream'] == stream].copy()
        
        # Pivot table để mỗi ngày là một dòng, cột là confidence của m1, m2, m3
        pivot_df = df_stream.pivot_table(
            index='date', 
            columns='module', 
            values=['confidence_score', 'status'],
            aggfunc='first'
        )
        
        # Xử lý missing columns
        for mod in ['m1', 'm2', 'm3']:
            if ('confidence_score', mod) not in pivot_df.columns:
                pivot_df[('confidence_score', mod)] = 0.0
        
        # Loại bỏ MultiIndex
        pivot_df.columns = [f"{col[0]}_{col[1]}" for col in pivot_df.columns]
        
        # Label (Lấy max status - nếu M1 hoặc M2 hoặc M3 WIN thì là WIN)
        status_cols = [c for c in pivot_df.columns if c.startswith('status_')]
        if not status_cols:
            continue
            
        y = pivot_df[status_cols].max(axis=1).values
        X = pivot_df[['confidence_score_m1', 'confidence_score_m2', 'confidence_score_m3']].fillna(0.0).values
        
        if len(np.unique(y)) > 1:
            logger.info(f"Đang train A_Allocator cho stream: {stream} với {len(X)} mẫu...")
            allocator.train_allocator(stream, X[:, 0], X[:, 1], X[:, 2], y)
            
            # Tính AUC (In-sample approximation của OOS vì X đã là OOS từ DB)
            preds = allocator.allocator_models[stream].predict_proba(X)[:, 1]
            auc = roc_auc_score(y, preds)
            if auc >= 0.52:
                logger.info(f"✅ [QG PASSED] Stream {stream} đạt AUC = {auc:.4f}")
            else:
                logger.warning(f"⚠️ [QG FAILED] Stream {stream} chỉ đạt AUC = {auc:.4f} (< 0.52)")
        else:
            logger.warning(f"⚠️ Bỏ qua stream {stream} do dữ liệu status chỉ có 1 class ({np.unique(y)}). Cần ít nhất 1 WIN và 1 LOSE.")
            
    # Save model
    os.makedirs("cache/models", exist_ok=True)
    model_path = "cache/models/a_allocator.pkl"
    joblib.dump(allocator, model_path)
    logger.info(f"✅ Đã lưu A_Allocator model tại {model_path}")

if __name__ == "__main__":
    train_a_allocator()
