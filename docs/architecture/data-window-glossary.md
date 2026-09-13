# Data Window Glossary & Temporal Boundaries

> **Metadata**  
> - **Mục tiêu cốt lõi:** Định nghĩa và chuẩn hóa thống nhất ranh giới dữ liệu và các cửa sổ thời gian (Data Windows) trong hệ thống MLOps Dinh So.  
> - **Phiên bản:** v1.0.0 (Sprint 55 Closed-Loop MLOps v3.4)  
> - **Trạng thái:** Bắt buộc áp dụng từ Sprint 55 trở đi  
> - **Tài liệu liên quan:** [`sprint55-ml-audit-hub-master-plan.md`](file:///e:/GrowMindset/Dinh%20so/docs/stories/sprint55-ml-audit-hub-master-plan.md), [`rolling-vault-and-regime-vector-architecture.md`](file:///e:/GrowMindset/Dinh%20so/docs/architecture/rolling-vault-and-regime-vector-architecture.md)

---

## 1. Bảng Khái Niệm Cốt Lõi (Core Definitions)

| Thuật Ngữ (Term) | Định Nghĩa Nghiệp Vụ (Business Definition) | Công Thức / Ranh Giới (Formula / Boundary) | Phạm Vi Áp Dụng (Scope) |
|---|---|---|---|
| **Active Pool** | Toàn bộ dữ liệu lịch sử được phép dùng cho Feature Engineering và Cross-Validation, sau khi đã loại trừ The Vault. | `date < vault_cutoff_date` | Mọi tác vụ Training, WFO, Optuna tuning |
| **The Vault (Tier 2)** | Kho dữ liệu tuyệt mật 120 ngày cố định dùng làm bài kiểm tra cuối cùng trước khi promote. Không model nào được train trên Vault. | `[vault_cutoff - 120d, vault_cutoff)` | Chỉ dùng cho Tier 2 Outer Gate, Bootstrap CI. TUYỆT ĐỐI KHÔNG dùng để chọn model |
| **Sandbox (Live Forward)** | Cửa sổ thời gian thực tế tính từ thời điểm candidate được promote đến hiện tại, hoặc 90 ngày gần nhất đối với live draws. | `[promoted_at, now)` hoặc `last_90_days` | Reality Gap Evaluator, Viện Kiểm Sát MLOps (`/ml-audit`) |
| **Holdout (Full Backtest)** | Toàn bộ chuỗi dữ liệu 5–10 năm Walk-Forward Optimization độc lập dùng để đo lường năng lực trường kỳ. | Toàn bộ lịch sử trừ Vault | Horizon Alignment, Leaderboard dài hạn |

---

## 2. Các Quy Tắc Nghiêm Cấm (Strict Invariants)

1. **Zero Vault Leakage:** Không bao giờ fit PCA, Scaler, Imputer hoặc Target Encoder trên dữ liệu có chứa The Vault.
2. **Fit-on-Train Exclusivity:** Mọi phép biến đổi dữ liệu phải được `fit()` riêng trên tập Train của từng Fold và `transform()` trên tập Test/Val.
3. **Audit Truth Single-Source:** Tất cả các chỉ số tài chính (PnL, WinRate, Drawdown, ROI, ROE) trong Sandbox phải được tính toán trực tiếp từ `signal_replay.py` dựa trên bảng `table_model_signals` và `daily_draws` thật của SQLite `dinhso.db`.
