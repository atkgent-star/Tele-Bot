# Release Notes - v5.0.0-rc1 (V5 Agentic Pipeline)

**Date:** 2026-07-03
**Type:** Major Release (Release Candidate 1)

## 🎯 Tổng quan (Overview)
Phiên bản `v5.0.0-rc1` đánh dấu bước chuyển mình quan trọng từ kiến trúc MLOps script-based v2.5.0 sang hệ thống **V5 Agentic Pipeline** dựa trên state-machine (Pydantic Graph). Phiên bản này đưa vào các Agent AI tự trị, tích hợp Taxonomy Guard và chuẩn hóa quy trình phân bổ rủi ro.

## ✨ Tính năng mới (New Features)
- **Kiến trúc V5 Graph Runner:** Tích hợp `src/pipeline/v5_graph_runner.py` để điều phối Data Ingestion, Model Inference, Allocation, Validation và Notification.
- **Hierarchical 2-Stage Model (M3):** Dự báo Tâm Center Digit (Center Digit) kết hợp mô hình Top 2, xử lý fallbacks an toàn nếu confidence < 0.55.
- **Anomaly Sentinel Agent:** Phát hiện Regime Shift và Outliers trong ma trận Feature Parquet.
- **Debate Swarm & CIO Agent:** Tích hợp logic Tranh biện đa đại lý (Multi-Agent Debate) và báo cáo minh bạch (XAI) thông qua Telegram.
- **Taxonomy Shield:** Kiểm duyệt tự động các từ khóa nhạy cảm pháp lý (`Match`, `Top`, `Combo`) chống SystemExit.

## 🐛 Bug Fixes
- Khắc phục lỗi Crash đứt gánh của C++ XGBoost trên Windows khi chạy đa luồng.
- Vá triệt để Data Leakage trên tập Validation Holdout bằng WFOSplitter.
- Xóa bỏ tình trạng ngốn RAM 100% nhờ giải thuật Streaming (pyarrow.iter_batches).
- Sửa lỗi SystemExit(1) do Taxonomy Guard chặn khởi chạy backend.

## 🛡️ Cảnh báo (Breaking Changes)
- Cấu trúc thư mục mô hình đã chuyển sang `/models_champion/MB_m1_match2...` thay vì `_top_` cũ.
- Tên các chỉ số đã đổi hoàn toàn sang hệ sinh thái định lượng (Match 2, Combo 2, Center 3). Backend UI cũ cần update theo.

## 📦 Deployment Instructions
- Kích hoạt backend: `.\.venv\Scripts\python.exe -m src.dinhso_engine`
- Cấu hình Telegram Token qua Dashboard ở cổng `5174`.
