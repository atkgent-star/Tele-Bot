---
title: Epic 5 — Debate Swarm & XAI (Judge Agent)
version: v1.0
date: 2026-07-03
status: UNLOCKED — Ready to Implement
author: ABI Council
---

# PRD: Epic 5 — Debate Swarm & XAI

## 1. Feature Overview
**Feature Name**: Debate Swarm & Explainable AI (XAI)
**Goal**: Integrate an LLM-based Judge Agent to provide human-readable logic and debate signals when Divergence is high. Ensure "Zero-Hallucination" by strictly grounding AI responses to actual dataset feature values via Pydantic output schemas.

## 2. Mô Tả Tính Năng (Vietnamese)
**Tên tính năng**: Trí tuệ Nhân tạo Biện luận & Trích xuất XAI

Hệ thống sẽ lấy kết quả xác suất từ Quant Models (XGBoost) và các kết quả tính toán Huyền học (Bazi/Mai Hoa nếu pass Epic 0).
- Khi **Divergence Score cao** (sự bất đồng giữa các models > 0.3, từ Epic 2): Judge Agent (LLM) sẽ nhảy vào để đánh giá, đóng vai trò như một CIO/Hội đồng để tìm kiếm lý do tại sao hệ thống lại bất đồng.
- Thay vì chỉ bắn tin nhắn "%", Bot Telegram sẽ phát ra một **bản báo cáo Explainable AI (XAI)** chỉ rõ: "Mô hình M1 dự đoán số X vì Feature Gan = Y và Freq_7 = Z. Mô hình M2 bất đồng vì lý do...".
- **Grounding Rate Control**: LLM KHÔNG được phép sửa Xác Suất Gốc của mô hình định lượng. Nó chỉ được phép Explain (giải thích). Mọi output của LLM phải được bọc trong cấu trúc **Strict Pydantic** để xác thực (validate) tính đúng đắn trước khi gửi đi.

## 3. Technical Requirements
**REQ-F-001**: Xây dựng `JudgeAgent` trong `src/pipeline/debate_swarm.py` nhận đầu vào là (Quant Probas, Features).
**REQ-F-002**: Tích hợp Pydantic Schema `DebateResultSchema` để Validate output của LLM.
**REQ-F-003**: Nếu LLM Hallucinate (Bịa ra xác suất khác), `DataContractValidator` sẽ bắn lỗi và Fallback về bản tin gốc.
**REQ-F-004**: Hàm đo lường `GroundingRate`: Kiểm tra các con số có trong text của LLM có khớp 100% với giá trị Features ở Input không.
**REQ-F-005**: Unit Test chứng minh LLM được mock trả về Pydantic hợp lệ.

## 4. Bite-Sized Tasks

| Task ID | Description | Target File | Status |
|---|---|---|---|
| **V5-5.1** | Khai báo `DebateResultSchema` với Pydantic Strict Validation. | `src/pipeline/debate_swarm.py` | ✅ DONE |
| **V5-5.2** | Viết `JudgeAgent` mock call LLM & tính toán Grounding Score. | `src/pipeline/debate_swarm.py` | ✅ DONE |
| **V5-5.3** | Viết Unit Test cho LLM Parsing & Grounding Validation. | `tests/test_debate_swarm.py` | ✅ DONE |
