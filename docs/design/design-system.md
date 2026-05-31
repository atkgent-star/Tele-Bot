---
title: Design System
description: Đặc tả kiến trúc phần mềm và các thành phần cốt lõi của hệ thống Định Số.
tags: [architecture, design, system]
---

# Design System

## Design Philosophy
Hệ thống chạy background tự động, UI nếu có sẽ được giao tiếp qua Telegram Bot, kết hợp API backend để xử lý dữ liệu Huyền Học.

## Components
- Scraper: `kqxs_crawler`
- Core: `astro_synthesis`, `meihua_oracle`
- Engine: `backtest_engine`, `vectorized_backtester`
- API Client: `vanly_client`
