---
module: M8 - Top-K Consensus (Meta-Ensemble)
type: Architectural & Implementation Plan (Code-Ready)
status: Approved for Implementation
version: 2.0
author: System Architect & AI Engineering Council
---

# Kế Hoạch Kiến Trúc & Triển Khai: M8 - Top-K Consensus

Tài liệu này được biên soạn bởi **Hội đồng Kiến trúc sư (Architecture Council)** nhằm chuẩn hóa quy trình phát triển cho module **M8 (Top-K Meta-Ensemble)**. 
*Lưu ý: Để tránh xung đột với M5 (Regime Detector) hiện có trong hệ thống, module này chính thức được định danh là **M8**.*

Module M8 đóng vai trò là "Trí tuệ đám đông" (Wisdom of the Crowd), có khả năng tự động bóc tách các dự báo từ Top Champions của luồng M2 và T2, từ đó sinh ra tổ hợp lệnh M2 nhồi Volume và dàn Combo đa chiều.

---

## 1. SOP (Standard Operating Procedure) - Luồng Vận Hành Hệ Thống

### 1.1 Khởi tạo và Cập nhật (Auto-Pipeline Integration)
1. **Cronjob Trigger:** Script `trainer_m8_consensus.py` được đăng ký vào chu trình Auto-Train của `nightly_maintenance.py` (hoặc `APScheduler` trong `dinhso_engine.py`).
2. **Feature Extraction:** Đọc tệp `cache/holdout_results.json` để xác định danh sách **Top K** (Champions) của M2 và T2.
3. **Consensus Matrix Generation:** Triển khai hàm `predict_proba` của các Champions này trên dữ liệu lịch sử 5 năm để tạo Ma trận Đồng thuận (Consensus Matrix).
4. **Anti-Leakage Training (Random Block 50/50):** 
   - Không sử dụng Time-Series Split 80/20 tuần tự.
   - Sử dụng **5 năm cho Machine Learning (Train)** và **5 năm để Allocate thật (Holdout/Test)**.
   - Cả 2 tập này được chia bằng kỹ thuật **Random Block Subsampling** (VD: Nhóm dữ liệu thành các Block 90 ngày, bốc ngẫu nhiên 50% block cho Train, 50% block cho Holdout). Việc này ép mô hình học được tính bất biến vượt thời gian (Time-invariant) thay vì học vẹt theo một chu kỳ liền mạch.
5. **Quality Gate & Darwinian Evolution:** 
   - M8 sẽ bị đẩy vào máy quét `report_mlops_v2_top10.py` để thi đấu **Monte Carlo (30 block random 90-ngày)**.
   - Chỉ khi vượt qua vòng Holdout và lọt Top Leaderboard, M8 mới được cấp vốn hoạt động.

### 1.2 Thực thi và Lưu trữ (Real-time Inference)
1. **Trigger:** `ml_inference_runner.py` chạy lúc 18h10.
2. **Validation:** Kiểm tra thứ hạng của `m8_consensus_latest.pkl` trên Leaderboard. Nếu không nằm trong Top, M8 sẽ bị tước quyền phát tín hiệu (Capital Allocation = 0).
3. **Inference:** Sinh Final Meta Proba từ các dự báo M2/T2 trong ngày.
4. **Dynamic Combo Generation:** Hệ thống ML tự động sinh các tổ hợp Combo (Độ dài từ 2 đến N) nếu thỏa mãn ngưỡng xác suất sinh lời tối ưu.
5. **Data Persistence (Tiến hóa khép kín):**
   - Insert bản ghi vào SQLite (`table_model_signals` với `model_name="m8_consensus"`, `stream_name="combo_X"`).
   - Hệ thống **Real-World Grading** sẽ đánh giá hiệu suất của M8 vào ngày hôm sau để phản hồi về `ModelRegistry`, quyết định việc duy trì hay cắt vốn.
6. **Reporting:** Gắn cờ `[M8 - TOP-K CONSENSUS]` và đẩy lên Telegram.

---

## 2. Code-Ready Implementation Plan

Dưới đây là đặc tả kỹ thuật chi tiết phục vụ cho kỹ sư lập trình (AI/Data Engineer).

### 2.1 Data Engineering: `src/strategy/m8_consensus_engineer.py`
Xây dựng Data Pipeline phục vụ bóc tách Feature từ các luồng cơ sở.

**Cấu trúc dữ liệu Output (X):**
- `m2_vote_count` (int): Số lượng mô hình M2 đồng thuận.
- `m2_avg_proba` (float): Tỷ trọng xác suất trung bình (M2).
- `t2_vote_count` (int): Số lượng mô hình T2 đồng thuận.
- `t2_avg_proba` (float): Tỷ trọng xác suất trung bình (T2).
- `cross_consensus_flag` (int 0/1): Tín hiệu bọc lót chéo (Cross-betting).

**Hàm cốt lõi:**
- `get_champions(K, stream_type) -> List[str]`
- `build_consensus_matrix(df_historical, K_list) -> Tuple[pd.DataFrame, pd.DataFrame]`

### 2.2 Machine Learning: `src/strategy/trainers/trainer_m8_consensus.py`
Kế thừa `BaseStreamTrainer` để đảm bảo chuẩn MLOps V2.

**Cấu trúc Thuật toán (Multi-Target XGBoost):**
```python
from sklearn.multioutput import MultiOutputClassifier
from xgboost import XGBClassifier

# Random Block Split 50/50
from sklearn.model_selection import GroupShuffleSplit
# Nhóm dữ liệu theo Block (VD: 90 ngày = 1 Group)
gss = GroupShuffleSplit(n_splits=1, train_size=0.5, random_state=42)
for train_idx, val_idx in gss.split(X, y, groups=X['time_block']):
    X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
    y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]

base_model = XGBClassifier(objective='binary:logistic', eval_metric='auc')
model = MultiOutputClassifier(base_model)
model.fit(X_train, y_train) # Target: ['match_2_hits', 'is_top_2']
```

**Quality Gate Handoff:**
Sử dụng `self.promote_if_qualified()` và tích hợp với Validator để ghi danh M8 vào `cache/models/m8_consensus_latest.pkl`.

### 2.3 System Orchestration: `src/scripts/ml_inference_runner.py`
Thêm `PHASE 4.8: M8 Consensus & Combo Generation` (Chạy sau khi tải xong các stream cơ sở).

**Kịch bản thực thi:**
```python
# 1. Quét Holdout JSON để xác minh quyền hoạt động
if is_m8_in_leaderboard():
    # 2. Sinh Meta Proba
    m8_probas = m8_model.predict_proba(current_consensus_features)
    
    # 3. Dynamic Combo Generator
    import itertools
    # Thuật toán cắt tỉa (Pruning) để chỉ tạo Combo từ các số > Threshold
    valid_numbers = [num for num, prob in m8_probas.items() if prob > ML_OPTIMIZED_THRESHOLD]
    
    # ML sinh độ dài Combo tự do (Combo 2, 3, 4) dựa trên PnL quá khứ
    combos = generate_dynamic_combos(valid_numbers)
    
    # 4. Insert Database để Real-World Grading
    insert_to_db(model_name="m8_consensus", signals=combos)
```

---

## 3. Checklist Bàn Giao (Sign-off)
- [ ] Khởi tạo `src/strategy/m8_consensus_engineer.py`
- [ ] Khởi tạo `src/strategy/trainers/trainer_m8_consensus.py`
- [ ] Tích hợp `ml_inference_runner.py` (Phase 4.8) và cấu hình DB.
- [ ] Validate Random Block 50/50 Split và Monte-Carlo Backtest.
- [ ] Nghiệm thu toàn hệ thống bằng Walkthrough artifact.
