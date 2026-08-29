# SOP & Technical Architecture: Match 2 (5-D PCA Fit-on-Train) & A_Allocator 2.0 (Risk Governor)

> **Document Type**: Architecture & Standard Operating Procedure (SOP)  
> **Version**: 2.14.0  
> **Status**: Production-Ready / Approved  
> **Author**: ABI Architecture & Quant Council  
> **Scope**: `src/strategy/vector_gene_encoder.py`, `src/strategy/trainers/base_stream_trainer.py`, `src/strategy/trainers/trainer_a_allocator.py`, `src/strategy/dynamic_leverage_policy.py`

---

## 🎯 1. Executive Summary & Metadata

Tài liệu này hệ thống hóa toàn bộ kiến trúc kỹ thuật và quy trình vận hành chuẩn (SOP) cho 2 phân hệ cốt lõi vừa được nâng cấp:
1. **Phân hệ Match 2**: Tích hợp không gian Vector 5-D qua PCA theo chuẩn **Fit-on-Train** độc quyền trên Train Fold nhằm triệt tiêu hoàn toàn rò rỉ phân phối tương lai (Lookahead Bias) và bảo vệ 120 ngày The Vault.
2. **Phân hệ A_Allocator 2.0 (Autonomous Swarm Commander)**: Tối ưu hóa 7 tham số `PolicyGene` qua CPCV 10 năm, kiểm soát trần rủi ro vốn **MAX_EFFECTIVE_EXPOSURE = 15%**, hỗ trợ chế độ phòng vệ **0.0x NO_TRADE** và cơ chế DB Fallback tự động cách ly The Vault khi huấn luyện trên Kaggle Cloud.

---

## 🏗️ 2. Detailed Technical Architecture

### 2.1. 5-D PCA Fit-on-Train Architecture

```mermaid
flowchart TD
    A[Raw Training Matrix 100-D] -->|fit_encoders=True| B[VectorGeneEncoder.fit_transform]
    B --> C[X_train with 5-D PCA]
    B -->|Saved PCA State| D[Frozen PCA Model]
    E[X_val Validation Fold] -->|fit_encoders=False| F[VectorGeneEncoder.transform]
    D -.-> F
    F --> G[X_val with Projected 5-D PCA]
    H[The Vault 120d Holdout] -->|fit_encoders=False| I[VectorGeneEncoder.transform]
    D -.-> I
    I --> J[X_vault Clean Zero-Leakage]
```

- **Nguyên lý Fit-on-Train**:
  - `VectorGeneEncoder` chỉ gọi `fit_transform()` khi `fit_encoders=True` (chỉ trên $X_{\text{train}}$ của từng fold).
  - Tập $X_{\text{val}}$ và $X_{\text{vault}}$ tuyệt đối chỉ nhận lệnh `transform()`, tái sử dụng phân phối đã fit từ tập train.
  - Tự động kiểm tra `min(n_samples, n_features)` và **Auto-pad 0.0** an toàn nếu số chiều thô $< 5$, loại bỏ hoàn toàn nguy cơ sập luồng huấn luyện.

### 2.2. Capital Risk Governor (Exposure 15% Cap & NO_TRADE)

```python
# Sàn và Trần Kiểm Soát Rủi Ro Vốn (Sprint 51)
MAX_EFFECTIVE_EXPOSURE = 0.15  # Trần an toàn tuyệt đối 15% bankroll/ngày
BASE_KELLY_RANGE = (0.02, 0.10) # Biên độ phân bổ gốc
LEVERAGE_RANGE = (0.0, 3.0)     # Hỗ trợ 0.0x (Cash Defense) đến 3.0x (Sniper)
```

- **Công thức tính tỷ lệ vốn thực tế**:
  $$\text{effective\_stake} = \min\left(\text{base\_kelly} \times \text{leverage} \times \text{stance}, \; 0.15\right)$$
- **Chế độ phòng vệ Cash Defense**:
  - Khi $\text{stance} == 0.0$ hoặc tín hiệu thuộc `TradingMode.NO_TRADE`, hệ thống giải phóng $100\%$ tiền mặt, tỷ lệ Allocate $= 0.0\%$.

### 2.3. A_Allocator 2.0 WFO Meta-Evolution & DB Fallback

- **Search Space (7 Chiều PolicyGene)**:
  - `threshold_pct` $\in [0, 99]$
  - `base_kelly_fraction` $\in [0.02, 0.10]$
  - `leverage_cap` $\in [0.0, 3.0]$
  - `divergence_gate` $\in [0.05, 0.40]$
  - `regime_gate` $\in [0.40, 0.90]$
  - `synergy_boost_weight` $\in [0.0, 0.30]$
  - `anti_sniper_gate` $\in [0.10, 0.80]$
- **Two-Tier Soft-Gate**:
  - **Tier 1 (CPCV 10-Year Val)**: Mean PnL $> 0$ và Sharpe $> 0$.
  - **Tier 2 (The Vault 120d Bootstrap)**: $P(\text{PnL} > 0) \ge 60\%$ qua 1,000 lần lấy mẫu lại (Resamples).
- **Tuyến 2 DB Fallback**:
  - Tự động fallback sang đọc bảng `DailyDraw` từ `dinhso.db` khi không tìm thấy tệp JSONL OOS audit trên Cloud.
  - Tự động gắn bộ lọc `date < vault_cutoff` (~18/04/2026) để bảo vệ $100\%$ tính toàn vẹn của The Vault.

---

## 📋 3. Standard Operating Procedures (SOP)

### 3.1. Huấn Luyện Cục Bộ (Local Training & Testing)

```powershell
# 1. Huấn luyện A_Allocator V2 (PolicyGene Meta-Evolution)
python -m src.strategy.trainers.trainer_a_allocator --stream unified_v2 --loops 500

# 2. Huấn luyện Match 2 với 5-D PCA Fit-on-Train
python -m src.strategy.trainers.trainer_m1_match2 --loops 200
python -m src.strategy.trainers.trainer_m2_match2 --loops 200

# 3. Kiểm tra toàn bộ test suites
python -m unittest tests/unit/test_dynamic_leverage.py tests/unit/test_vector_gene_encoder.py tests/unit/test_trainer_a_allocator_v2.py
```

### 3.2. Đóng Gói & Kích Hoạt Cloud Train (Kaggle GPU Hub)

1. **Kiểm tra Payload An Toàn ($< 500\text{MB}$)**:
   ```powershell
   Get-ChildItem -Path models_champion/MB_a_allocator_v2_threshold.json | Select-Object Name, Length
   # Đảm bảo file < 50MB (thực tế ~1KB)
   ```
2. **Kích hoạt Master Retrain Dispatcher**:
   ```powershell
   python -m src.scripts.train_all_streams --mode cloud
   ```

### 3.3. Kiểm Tra File Champion Xuất Bản

File đích: [`models_champion/MB_a_allocator_v2_threshold.json`](file:///e:/GrowMindset/Dinh%20so/models_champion/MB_a_allocator_v2_threshold.json)
Cấu trúc chuẩn:
```json
{
  "champion_id": "MB_a_allocator_v2",
  "stream": "unified_allocator",
  "region": "MB",
  "version": "2.0.0",
  "best_gene": {
    "threshold_pct": 51,
    "base_kelly_fraction": 0.031,
    "leverage_cap": 2.59,
    "divergence_gate": 0.161,
    "regime_gate": 0.605,
    "synergy_boost_weight": 0.056,
    "anti_sniper_gate": 0.470
  },
  "wfo_certified": true,
  "cpcv_certified": true,
  "two_tier_passed": true
}
```

---

## 🔗 4. Cross References & Internal Links

- [Sprint 51 Master Blueprint: A_Allocator 2.0](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint51-a-allocator-evolution-plan.md)
- [Sprint 52 Master Blueprint: ML Efficiency & Living Intelligence](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint52-ml-efficiency-upgrade-plan.md)
- [Master System Architecture v2.0](file:///e:/GrowMindset/Dinh%20so/docs/architecture/system-architecture-v2.md)
- [QA Pro Certification Report](file:///C:/Users/newss/.gemini/antigravity-ide/brain/71193e98-3e00-40bd-a7a3-095672f63a1e/qa_pro_report.md)
