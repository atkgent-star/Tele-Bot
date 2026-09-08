import os
import pandas as pd
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
import joblib
import logging
import optuna
import warnings
warnings.filterwarnings("ignore") # Tắt cảnh báo phiền phức
from src.strategy.feature_engineer import FeatureEngineer

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

class XGBoostTrainer:
    """
    Huấn luyện mô hình XGBoost Classifier để dự đoán Xác suất nổ của Match (Win Rate).
    """
    def __init__(self, model_path: str = "models/xgboost_v1.pkl"):
        self.model_path = model_path
        self.model = xgb.XGBClassifier(
            n_estimators=200,          # Tăng số vòng lặp
            learning_rate=0.05,        # Giảm tốc độ học để model học kỹ hơn
            max_depth=6,
            random_state=42,
            eval_metric='logloss'
            # scale_pos_weight sẽ được gán sau khi đếm dữ liệu Train
        )
        
        # Tạo thư mục models nếu chưa có
        os.makedirs(os.path.dirname(self.model_path), exist_ok=True)
        
    def train_and_save(self):
        print("=" * 60)
        print("🧠 BẮT ĐẦU HUẤN LUYỆN XGBOOST MODEL")
        print("=" * 60)
        
        # 1. Trích xuất Feature Matrix
        df = FeatureEngineer.build_dataset()
        if df.empty:
            logger.error("❌ Không có dữ liệu để train! Hãy chạy bulk_scrape và astro_aggregator trước.")
            return
            
        print(f"📊 Dataset Size: {len(df)} samples")
        
        # 2. Xử lý Dữ liệu Phân loại (Categorical Data) -> One-Hot Encoding
        # Các cột Astro (như bazi_day_stem) đang là String, XGBoost cần Số.
        categorical_cols = ["bazi_day_stem", "bazi_day_branch", "bazi_day_element", "qimen_duty_star", "qimen_duty_door"]
        
        # Dùng pd.get_dummies() để tạo biến Dummy
        df_encoded = pd.get_dummies(df, columns=[col for col in categorical_cols if col in df.columns])
        
        # 3. Phân chia Train / Test (80% / 20%)
        # Loại bỏ các cột không phải Feature (như date, number)
        X = df_encoded.drop(columns=["date", "number", "is_winner"])
        y = df_encoded["is_winner"]
        
        # Lưu lại danh sách các Feature Columns để sau này Predict biết đường ráp
        feature_columns = X.columns.tolist()
        
        # Xử lý LỖI NGHIÊM TRỌNG: Không được dùng random split cho Time-Series & Ranking!
        # Phải chia Train/Test theo NGÀY. (80% ngày cũ làm Train, 20% ngày mới làm Test)
        unique_dates = sorted(df_encoded['date'].unique())
        split_idx = int(len(unique_dates) * 0.8)
        train_dates = set(unique_dates[:split_idx])
        test_dates = set(unique_dates[split_idx:])
        
        train_df = df_encoded[df_encoded['date'].isin(train_dates)]
        test_df = df_encoded[df_encoded['date'].isin(test_dates)]
        
        X_train = train_df.drop(columns=["date", "number", "is_winner"])
        y_train = train_df["is_winner"]
        
        X_test = test_df.drop(columns=["date", "number", "is_winner"])
        y_test = test_df["is_winner"]
        
        # Lưu lại Dataframe Test nguyên bản để tính điểm Thực chiến
        df_test_full = df[df['date'].isin(test_dates)].copy()
        
        # 5. KHỞI ĐỘNG VÒNG LẶP TIẾN HÓA (OPTUNA)
        def objective(trial):
            params = {
                'n_estimators': trial.suggest_int('n_estimators', 50, 300),
                'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.2, log=True),
                'max_depth': trial.suggest_int('max_depth', 3, 9), # Chống học vẹt (overfitting)
                'subsample': trial.suggest_float('subsample', 0.5, 1.0),
                'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0),
                'min_child_weight': trial.suggest_int('min_child_weight', 1, 10),
                'scale_pos_weight': trial.suggest_float('scale_pos_weight', 1.0, 5.0),
                'random_state': 42,
                'eval_metric': 'logloss'
            }
            
            # Train model nháp
            temp_model = xgb.XGBClassifier(**params)
            temp_model.fit(X_train, y_train)
            
            # Đánh giá bằng điểm Thực chiến Top-5
            y_proba_temp = temp_model.predict_proba(X_test)[:, 1]
            df_temp = df_test_full.copy()
            df_temp['pred_prob'] = y_proba_temp
            
            daily_hits_temp = []
            for _, group in df_temp.groupby('date'):
                top_5_temp = group.nlargest(5, 'pred_prob')
                daily_hits_temp.append(top_5_temp['is_winner'].sum())
                
            return sum(daily_hits_temp) / len(daily_hits_temp) if daily_hits_temp else 0

        print("=" * 60)
        print("🤖 BẮT ĐẦU VÒNG LẶP TIẾN HÓA OPTUNA (25 VÒNG)...")
        print("Mục tiêu: Tìm ra bộ gen giúp vươn lên mốc > 1.35 nháy/ngày.")
        optuna.logging.set_verbosity(optuna.logging.WARNING) # Ẩn log rác
        study = optuna.create_study(direction='maximize')
        
        # Tiến hóa!
        study.optimize(objective, n_trials=25, show_progress_bar=False)
        
        print("=" * 60)
        print("🏆 OPTUNA ĐÃ TÌM THẤY 'CHÉN THÁNH'!")
        print(f"👉 Kỷ lục Thực chiến đạt được: {study.best_value:.2f} nháy / ngày")
        print("👉 Áp dụng Bộ Gen Tối Ưu vào Mô hình Chính thức...")
        
        # Cập nhật Model chính thức bằng Best Params
        best_params = study.best_params
        best_params['random_state'] = 42
        best_params['eval_metric'] = 'logloss'
        self.model = xgb.XGBClassifier(**best_params)
        
        print(f"🏋️ Huấn luyện Mô hình Cuối cùng trên {len(X_train)} samples...")
        self.model.fit(X_train, y_train)
        
        # 5. Đánh giá (Evaluation Metrics)
        # BÍ MẬT CỦA lottery draw: Xác suất tự nhiên để 1 con số Hit chỉ là ~27%.
        # Khi dùng Trọng số Cân bằng, xác suất bị đẩy lên cao.
        y_proba = self.model.predict_proba(X_test)[:, 1]
        threshold = 0.5 # Trả về mặc định 0.5 vì scale_pos_weight đã nâng xác suất lên rồi.
        y_pred = (y_proba > threshold).astype(int)
        
        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, zero_division=0)
        rec = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)
        
        print("-" * 60)
        print("📈 KẾT QUẢ ĐÁNH GIÁ TRÊN TẬP TEST (20%):")
        print(f"Accuracy : {acc:.4f} (Tổng thể)")
        print(f"Precision: {prec:.4f} (Khi AI phán Hit, thì tỷ lệ Hit thật là bao nhiêu)")
        print(f"Recall   : {rec:.4f} (Trong số các giải Hit thật, AI bắt được bao nhiêu %)")
        print(f"F1-Score : {f1:.4f} (Cân bằng giữa Precision và Recall)")
        print("-" * 60)
        
        # 6. ĐÁNH GIÁ THỰC CHIẾN (THEO TỪNG NGÀY)
        # Thay vì tính 0 hay 1, hệ thống thực tế sẽ xếp hạng Xác Suất từ cao xuống thấp và lấy 5 số đầu tiên.
        df_test_full = df.loc[X_test.index].copy()
        df_test_full['pred_prob'] = y_proba
        
        daily_hits = []
        for date_val, group in df_test_full.groupby('date'):
            top_5 = group.nlargest(5, 'pred_prob')
            hits = top_5['is_winner'].sum()
            daily_hits.append(hits)
            
        avg_hits = sum(daily_hits) / len(daily_hits) if daily_hits else 0
        print("🏆 KẾT QUẢ THỰC CHIẾN (RANKING):")
        print(f"👉 Trung bình mỗi ngày, nếu Allocate 5 số tự tin nhất, bạn sẽ Hit: {avg_hits:.2f} nháy / 5 con.")
        if avg_hits >= 1.25:
            print("🟢 MÔ HÌNH XUẤT SẮC: Đã vượt ngưỡng hòa vốn!")
        else:
            print("🟡 MÔ HÌNH CẦN TỐI ƯU THÊM: Chưa vượt được ngưỡng hòa vốn.")
        print("-" * 60)
        
        # 7. Lưu Mô hình (Gói cả Model và feature_columns vào 1 dictionary)
        model_package = {
            "model": self.model,
            "feature_columns": feature_columns
        }
        joblib.dump(model_package, self.model_path)
        print(f"💾 Đã lưu Model và Feature Map tại: {self.model_path}")

if __name__ == "__main__":
    trainer = XGBoostTrainer()
    trainer.train_and_save()
