import os
import sys
import logging
import joblib
import pandas as pd
import numpy as np
from sqlalchemy import func
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from src.data.database import SessionLocal, ModelSignal
from src.strategy.module4_meta_evolution import MetaEvolutionLearner

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("Train-M4-Meta")

def train_m4_meta():
    logger.info("🚀 Bắt đầu huấn luyện M4 Meta-Evolution từ Database (MLOps V2)...")
    
    db = SessionLocal()
    try:
        # Lấy lịch sử 90 ngày gần nhất
        from datetime import datetime, timedelta
        cutoff_date = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
        
        # Chỉ lấy các bản ghi có trạng thái WIN hoặc LOSE
        records = db.query(ModelSignal).filter(
            ModelSignal.date >= cutoff_date,
            ModelSignal.status.in_(["WIN", "LOSE"])
        ).all()
        
        if not records:
            logger.warning("⚠️ Không có đủ dữ liệu lịch sử trong bảng ModelSignal để train M4.")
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
        
        # Phân rã model_name thành module và stream. Ví dụ: m1_match2 -> m1, match2
        df[['module', 'stream']] = df['model_name'].str.split('_', n=1, expand=True)
        
        # Lọc chỉ lấy các module m1, m2, m3
        df = df[df['module'].isin(['m1', 'm2', 'm3'])]
        
        m4_learner = MetaEvolutionLearner()
        
        streams = df['stream'].unique()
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
            
            # Label (chỉ cần lấy status_m1 hoặc m2 vì cùng 1 stream 1 ngày thì status như nhau, 
            # nhưng do prediction khác nhau có thể win/lose khác nhau.
            # Để an toàn, lấy max status (Nếu bất kỳ M nào WIN thì là WIN))
            status_cols = [c for c in pivot_df.columns if c.startswith('status_')]
            if not status_cols:
                continue
                
            y = pivot_df[status_cols].max(axis=1).values
            X = pivot_df[['confidence_score_m1', 'confidence_score_m2', 'confidence_score_m3']].fillna(0.0).values
            
            if len(np.unique(y)) > 1:
                logger.info(f"Đang train Meta Model cho stream: {stream} với {len(X)} mẫu...")
                # Train Meta Model sử dụng logic đã có trong module4
                m4_learner.train_meta_model(stream, X[:, 0], X[:, 1], X[:, 2], y)
            else:
                logger.warning(f"⚠️ Bỏ qua stream {stream} do dữ liệu status chỉ có 1 class ({np.unique(y)}).")
                
        # Save model
        os.makedirs("cache/models", exist_ok=True)
        model_path = "cache/models/m4_meta_evolution.pkl"
        joblib.dump(m4_learner, model_path)
        logger.info(f"✅ Đã lưu M4 Meta-Evolution model tại {model_path}")

    except Exception as e:
        logger.error(f"❌ Lỗi khi train M4 Meta: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    train_m4_meta()
