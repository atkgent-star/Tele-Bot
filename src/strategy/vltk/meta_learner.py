import os
import sys
import pandas as pd
import numpy as np
import pickle
import logging
import xgboost as xgb
from datetime import datetime, timedelta
from sklearn.model_selection import train_test_split, TimeSeriesSplit
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.base import clone

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../')))
from src.data.database import SessionLocal, VLTKSignal

# Bảng multiplier (Hệ số khuếch đại) theo M5 Regime (Khắc phục Gap 1)
REGIME_MULTIPLIERS = {
    ('NUM', 'trending'): 0.8,   # M1 kém khi trending rõ
    ('NUM', 'ranging'):  1.2,   # M1 tốt nhất trong ranging
    ('NUM', 'chaos'):    0.5,
    ('WX', 'trending'): 1.0,    # Huyền học (M2) ổn định qua các regime
    ('WX', 'ranging'):  1.0,
    ('WX', 'chaos'):    0.7,
    ('LS', 'trending'): 1.0,
    ('LS', 'ranging'):  1.0,
    ('LS', 'chaos'):    0.7,
    ('MH', 'trending'): 1.0,
    ('MH', 'ranging'):  1.0,
    ('MH', 'chaos'):    0.7,
    ('IC', 'trending'): 1.0,
    ('IC', 'ranging'):  1.0,
    ('IC', 'chaos'):    0.7,
}
from src.strategy.vltk.numerology_engine import NumerologyEngine
from src.strategy.vltk.wuxing_engine import WuxingEngine
from src.strategy.vltk.luoshu_engine import LuoshuEngine
from src.strategy.vltk.meihua_engine import MeihuaEngine
from src.strategy.vltk.iching_engine import IchingEngine

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MetaLearner:
    def __init__(self, model_path='models/vltk_meta_learner.xgb'):
        self.model_path = model_path
        self.model = None
        self.encoders = {} # Lưu map label encoding
        
        # Đảm bảo thư mục models tồn tại
        os.makedirs('models', exist_ok=True)
        
    def _extract_data(self) -> pd.DataFrame:
        """Task 1.1: Kéo toàn bộ lịch sử từ SQLite lên Pandas DataFrame."""
        db = SessionLocal()
        try:
            # Chỉ lấy các dòng đã được gán nhãn hit_count >= 0
            records = db.query(VLTKSignal).filter(VLTKSignal.hit_count >= 0).all()
            data = []
            for r in records:
                data.append({
                    'date': pd.to_datetime(r.date),
                    'engine': r.engine,
                    'variant': r.variant,
                    'hit_count': r.hit_count
                })
            df = pd.DataFrame(data)
            return df.sort_values('date')
        finally:
            db.close()
            
    def _feature_engineering(self, df: pd.DataFrame, is_training=True) -> pd.DataFrame:
        """Task 1.2: Kỹ thuật đặc trưng (Feature Engineering)"""
        df = df.copy()
        
        # Target Label (Y)
        df['is_hit'] = (df['hit_count'] > 0).astype(int)
        
        # Temporal Features
        df['day_of_week'] = df['date'].dt.dayofweek
        df['month'] = df['date'].dt.month
        
        # Categorical Encoding (Label Encoding for Engine and Variant)
        if is_training:
            self.encoders['engine'] = {val: i for i, val in enumerate(df['engine'].unique())}
            self.encoders['variant'] = {val: i for i, val in enumerate(df['variant'].unique())}
            
        # Ánh xạ, nếu gặp label mới lúc inference thì gán -1 (Unknown)
        df['engine_encoded'] = df['engine'].map(self.encoders.get('engine', {})).fillna(-1).astype(int)
        df['variant_encoded'] = df['variant'].map(self.encoders.get('variant', {})).fillna(-1).astype(int)
        
        # Tính Rolling Win-Rate (Tỷ lệ thắng 30 ngày gần nhất theo từng Engine)
        # Để tránh Time-Leakage, ta phải shift(1)
        # Tuy nhiên vì Data sắp xếp theo ngày, việc tính rolling group theo engine có thể hơi phức tạp.
        # Ở version V1, ta dùng target encoding đơn giản kết hợp time features.
        
        # Mô phỏng historical regime nếu thiếu (Dùng để huấn luyện M4)
        if 'regime' not in df.columns:
            # Fake logic: tháng chia hết cho 3 là trending, chia 3 dư 1 là chaos, còn lại ranging
            df['regime'] = df['month'].apply(lambda x: 'trending' if x % 3 == 0 else ('chaos' if x % 3 == 1 else 'ranging'))
            
        # Thêm Regime làm 1 feature độc lập để M4 tự học Context (Khắc phục Gap 1)
        df['regime_encoded'] = df['regime'].map({'trending': 0, 'ranging': 1, 'chaos': 2}).fillna(1).astype(int)
        
        # Lọc các cột cần thiết cho mô hình
        features = ['engine_encoded', 'variant_encoded', 'day_of_week', 'month', 'regime_encoded']
        return df, features

    def build_meta_features_oof(self, X: pd.DataFrame, y: pd.Series, base_models: list, n_splits=5) -> np.ndarray:
        """
        OOF Stacking (Time-Series Split) để loại bỏ rò rỉ dữ liệu (Level-1 Leakage).
        Giúp M4 Meta-Learner không bị học vẹt trên dữ liệu Tương lai.
        """
        tscv = TimeSeriesSplit(n_splits=n_splits)
        meta_features = np.zeros((len(X), len(base_models)))
        
        for train_idx, val_idx in tscv.split(X):
            X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
            y_train = y.iloc[train_idx]
            
            for i, model in enumerate(base_models):
                clone_mdl = clone(model)
                clone_mdl.fit(X_train, y_train)
                # OOF Prediction
                if hasattr(clone_mdl, "predict_proba"):
                    meta_features[val_idx, i] = clone_mdl.predict_proba(X_val)[:, 1]
                else:
                    meta_features[val_idx, i] = clone_mdl.predict(X_val)
                    
        return meta_features
        
    def train(self):
        """Task 2.1 & 2.2: Huấn luyện và Đánh giá XGBoost Classifier"""
        logger.info("🚀 Bắt đầu khai thác dữ liệu cho Meta-Learner...")
        df = self._extract_data()
        if len(df) == 0:
            logger.error("Không có dữ liệu trong table_vltk_signals.")
            return
            
        logger.info(f"📊 Đã tải {len(df)} records. Bắt đầu Feature Engineering...")
        df_processed, feature_cols = self._feature_engineering(df, is_training=True)
        
        X = df_processed[feature_cols]
        y = df_processed['is_hit']
        
        # M4 Stacked Meta-Learner: Dùng TimeSeriesSplit để đánh giá và tách tập Test
        tscv = TimeSeriesSplit(n_splits=5)
        # Sử dụng fold cuối cùng làm Holdout Test
        train_idx, test_idx = list(tscv.split(X))[-1]
        
        X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
        y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
        
        logger.info(f"Đang huấn luyện XGBoost (Train: {len(X_train)}, Test: {len(X_test)})...")
        self.model = xgb.XGBClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.1,
            random_state=42,
            eval_metric='auc'
        )
        
        self.model.fit(X_train, y_train)
        
        # Đánh giá
        y_pred = self.model.predict(X_test)
        y_prob = self.model.predict_proba(X_test)[:, 1]
        
        acc = accuracy_score(y_test, y_pred)
        auc = roc_auc_score(y_test, y_prob)
        
        logger.info(f"🎯 Model Đánh Giá | Accuracy: {acc:.4f} | ROC-AUC: {auc:.4f}")
        
        # Lưu model và encoders
        with open(self.model_path.replace('.xgb', '_encoders.pkl'), 'wb') as f:
            pickle.dump(self.encoders, f)
        self.model.save_model(self.model_path)
        logger.info(f"💾 Đã lưu Meta-Learner tại {self.model_path}")
        
    def load_model(self):
        if os.path.exists(self.model_path):
            self.model = xgb.XGBClassifier()
            self.model.load_model(self.model_path)
            with open(self.model_path.replace('.xgb', '_encoders.pkl'), 'rb') as f:
                self.encoders = pickle.load(f)
            return True
        return False
        
    def predict_today(self, prev_special: str, today_date: datetime, regime: str = 'ranging'):
        """Task 3.1 & 3.2: Sinh tín hiệu hôm nay và chấm điểm Confidence"""
        has_model = True
        if not self.model:
            if not self.load_model():
                logger.warning("Chưa có model Meta-Learner (XGBoost)! Hệ thống sẽ chạy VLTK Oracle thuần túy và bỏ qua AI Scoring.")
                has_model = False
                
        engines = [
            ("NUM", NumerologyEngine),
            ("WX", WuxingEngine),
            ("LS", LuoshuEngine),
            ("MH", MeihuaEngine),
            ("IC", IchingEngine)
        ]
        
        predictions = []
        for name, cls in engines:
            res = cls.generate_signals(prev_special)
            signals = res.get("signals", [])
            variant = res.get("variant", "unknown")
            
            if has_model:
                # Prepare feature vector
                day_of_week = today_date.weekday()
                month = today_date.month
                eng_enc = self.encoders.get('engine', {}).get(name, -1)
                var_enc = self.encoders.get('variant', {}).get(variant, -1)
                regime_enc = {'trending': 0, 'ranging': 1, 'chaos': 2}.get(regime, 1)
                
                x = pd.DataFrame([{
                    'engine_encoded': eng_enc,
                    'variant_encoded': var_enc,
                    'day_of_week': day_of_week,
                    'month': month,
                    'regime_encoded': regime_enc
                }])
                
                # Predict Probability (Tỷ lệ dự kiến trúng)
                raw_prob = self.model.predict_proba(x)[0][1]
                
                # Nhân Multiplier dựa trên Regime (Khắc phục Gap 1)
                multiplier = REGIME_MULTIPLIERS.get((name, regime), 1.0)
                scaled_prob = min(float(raw_prob) * multiplier, 0.99)
                
                confidence = round(scaled_prob * 100, 2)
            else:
                # Nếu không có mô hình AI để chấm điểm, gán mặc định 50%
                multiplier = 1.0
                confidence = 50.0
            
            pred = {
                "engine": name,
                "variant": variant,
                "signals": signals,
                "confidence": confidence,
                "regime": regime,
                "multiplier_applied": multiplier
            }
            predictions.append(pred)
            logger.info(f"🔮 {name} ({variant}) dự báo: {signals} -> Độ tín nhiệm: {confidence}%")
            
        return predictions

if __name__ == "__main__":
    learner = MetaLearner()
    learner.train()
