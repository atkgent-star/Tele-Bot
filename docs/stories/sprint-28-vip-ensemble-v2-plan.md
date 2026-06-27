---
title: Sprint 28 - VIP Ensemble V2 Integration
date: 2026-06-17
status: Planned
author: Antigravity
description: Triển khai mô hình VIPEnsembleTrainerV2 sử dụng PurgedTimeSeriesSplit để đồng bộ với luồng xử lý ML chung chống look-ahead bias, trong khi giữ nguyên mô hình VIPEnsembleTrainer sản xuất 60/20/20.
---

# Sprint 28: VIP Ensemble V2 Integration & Validation

## 🎯 Mục Tiêu Lõi (Sprint Goals)
1. **Bảo toàn sản xuất (Preserve Production):** Giữ nguyên class `VIPEnsembleTrainer` trong [trainer_vip_ensemble.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_vip_ensemble.py) sử dụng phương pháp phân bổ cố định `60/20/20` để duy trì sự ổn định của môi trường production hiện tại.
2. **Triển khai mô hình nghiên cứu mới (Cloned Research Model):** Tạo ra class `VIPEnsembleTrainerV2` kế thừa từ cấu trúc VIP Ensemble nhưng thay đổi cơ chế validation sang **PurgedTimeSeriesSplit** để loại bỏ rò rỉ dữ liệu.
3. **Đồng bộ Search Space & Metrics:** Đảm bảo search space của Optuna và các metrics sinh ra (PnL, Max Drawdown, Daily Transaction Journal) đồng nhất giữa 2 phiên bản để hỗ trợ việc benchmark và promote model sau này trong `ModelRegistry`.
4. **Tích hợp vào Engine Orchestrator:** Refactor [dinhso_engine.py](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py) để hỗ trợ cả hai chế độ huấn luyện (v1 và v2) qua CLI/API tham số.

## 📋 Hạng Mục Công Việc (Tasks)
- [ ] **Task 1:** Tạo file trainer mới [trainer_vip_ensemble_v2.py](file:///e:/GrowMindset/Dinh%20so/src/strategy/trainers/trainer_vip_ensemble_v2.py) với cấu trúc `VIPEnsembleTrainerV2` sử dụng `PurgedTimeSeriesSplit`.
- [ ] **Task 2:** Đồng bộ hóa search space của Optuna cho siêu tham số XGBoost và ba cấp độ (3-Tier) phân bổ vốn tương tự như V1.
- [ ] **Task 3:** Hỗ trợ xuất file kết quả Model JSON, Allocation Rules JSON và Daily PnL Report JSON đồng nhất định dạng với V1 để `ModelRegistry` dễ dàng benchmark.
- [ ] **Task 4:** Đấu nối tùy chọn chạy Trainer V2 vào [dinhso_engine.py](file:///e:/GrowMindset/Dinh%20so/src/dinhso_engine.py) hoặc các scripts điều phối liên quan.
- [ ] **Task 5:** Chạy thử nghiệm và so sánh kết quả (Dry Run & Verification).
