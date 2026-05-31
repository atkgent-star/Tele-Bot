---
title: Insight - claude-code-telegram
description: Phân tích kiến trúc của RichardAtCT/claude-code-telegram
---

# 🧠 Repo Insight: claude-code-telegram

## 1. Thông tin chung
- **Repository:** [RichardAtCT/claude-code-telegram](https://github.com/RichardAtCT/claude-code-telegram)
- **Ngôn ngữ/Stack:** Python, SQLite
- **Mục đích:** Cấp quyền truy cập từ xa cho Claude Code thông qua Telegram, cho phép code dự án trực tiếp từ điện thoại.

## 2. Các điểm sáng kiến trúc có thể học hỏi (The "Good")
- **Sandboxing & Auth (Bảo mật xuất sắc):**
  - Sử dụng Whitelist ID (`ALLOWED_USERS`).
  - *Áp dụng:* Module Bot của chúng ta cực kỳ cần Whitelist/RBAC (Role-Based Access Control) để chặn các ID lạ phá hoại AI Trading.
- **Session Persistence per Project:**
  - Nhớ ngữ cảnh theo từng Project (Thư mục).
  - *Áp dụng:* Cơ chế lưu trạng thái hội thoại vào Redis theo `chat_id` là điều bắt buộc cho module của ta để làm "Bộ nhớ ngắn hạn" cho Bot.
- **Job Scheduler & Webhook API (Decoupling):**
  - Có Event Bus và Scheduler chạy ngầm để gửi thông báo CI/CD, Cron Job.
  - *Áp dụng:* Hệ thống AI Trading đang dùng APScheduler (luồng E-025). Việc module Telegram cho phép bắn tin nhắn thụ động (Push Notification) từ Scheduler vào các Room cụ thể đã được minh chứng là cực kỳ hiệu quả.
- **Persistent Typing Indicator:**
  - Luôn hiện trạng thái `Typing...` (hoặc *Working... (8s)*) trong lúc AI xử lý.
  - *Áp dụng:* Phải có cơ chế Background Task liên tục gửi Action `typing` đến Telegram mỗi 5s để user biết Bot chưa bị sập khi chạy luồng tranh luận dài.

## 3. Hạn chế & Bài học (The "Bad" / Limitations)
- Repo này dùng terminal CLI dưới dạng backend (thông qua Claude Code), điều này nguy hiểm và khó scale cho End-Users bình thường. Tuy nhiên, kiến trúc bảo mật và luồng giao tiếp 2 chiều của nó rất đáng học hỏi.
