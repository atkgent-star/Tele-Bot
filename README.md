# 🎯 Định Số Engine (DestinyQuant)

> **Hệ thống Quant ML Engine** kết hợp Machine Learning, Walk-Forward Optimization (WFO) và Huyền Học (Mai Hoa, Bát Tự) để dự đoán KQXS Miền Bắc với kiến trúc production-grade.

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.136-green)](https://fastapi.tiangolo.com)
[![Phase](https://img.shields.io/badge/Phase-production--release--v2.13.2-brightgreen)](.brain)

---

## ⚡ Quick Start

### Khởi Động Nhanh (Máy Đã Setup)
```powershell
.\start-backend.ps1
```
→ Mở browser: http://localhost:8888

### Lần Đầu Trên Máy Mới (Sau Drive Sync)
```powershell
.\setup-new-machine.ps1   # ~5-15 phút (cài 90+ packages)
.\start-backend.ps1       # Khởi động engine
```

> 📖 Xem hướng dẫn chi tiết: [`docs/sop/sop-cross-machine-setup.md`](docs/sop/sop-cross-machine-setup.md)

---

## 🏗️ Kiến Trúc Tổng Quan

```
┌─────────────────────────────────────────────────────┐
│              DinhSo Engine (FastAPI :8888)           │
├──────────────┬──────────────┬───────────────────────┤
│  Live        │  MLOps       │  Telegram Bot          │
│  Inference   │  Pipeline    │  (aiogram)             │
│  (A_Alloc)   │  (Optuna)    │                        │
├──────────────┴──────────────┴───────────────────────┤
│              SQLite (dinhso.db) + Parquet Cache       │
├─────────────────────────────────────────────────────┤
│  React Frontend (Vite :5173)  │  Kaggle Cloud Train   │
└─────────────────────────────────────────────────────┘
```

**Tech Stack**: Python 3.13 · FastAPI · XGBoost · Optuna (WFO) · SQLAlchemy · aiogram · React/Vite · APScheduler

---

## 📁 Cấu Trúc Thư Mục

```
Dinh so/
├── src/
│   ├── dinhso_engine.py        # Entry point — FastAPI + Scheduler
│   ├── strategy/               # ML Models, WFO, Feature Engineering
│   ├── mlops/                  # Hub Client, Autonomous Pipeline
│   ├── telegram_bot/           # Telegram Bot subsystem
│   ├── data/                   # Data fetchers, DB layer
│   └── frontend_app/           # React Dashboard (Vite)
├── models_champion/            # Champion genes (JSON/joblib)
├── docs/                       # Tài liệu kỹ thuật đầy đủ
├── requirements.txt            # 90+ Python dependencies
├── setup-new-machine.ps1       # ⭐ Setup script cho máy mới
├── start-backend.ps1           # ⭐ Smart launcher
└── .brain                      # AI context memory
```

---

## 🔑 Lệnh Quan Trọng

| Lệnh | Mục Đích |
|------|---------|
| `.\start-backend.ps1` | Khởi động engine thông minh (auto-fix venv) |
| `.\setup-new-machine.ps1` | Setup môi trường trên máy mới |
| `.\setup-new-machine.ps1 -Force` | Rebuild `.venv` hoàn toàn |
| `python kill_zombie_8888.py` | Kill process trên port 8888 |
| `python tools/taxonomy_guard.py` | Chạy Taxonomy Shield check |

---

## ⚠️ Lưu Ý Quan Trọng (Google Drive)

Dự án được sync qua **Google Drive**. Vì Drive sync toàn bộ kể cả `.venv/`, khi mở trên máy mới:
- `.venv` chứa đường dẫn Python của máy gốc → **bị broken**
- Luôn chạy `.\setup-new-machine.ps1` hoặc `.\start-backend.ps1` (tự động fix)

---

## 📚 Tài Liệu

- 🗺️ [Sitemap đầy đủ](docs/sitemap.md) — Toàn bộ tài liệu kỹ thuật
- 🏛️ [Kiến trúc hệ thống](docs/architecture/system-architecture.md)
- 📋 [SOP vận hành](docs/sop/system-operations-sop.md)
- 🖥️ [Setup máy mới](docs/sop/sop-cross-machine-setup.md)
- 🌩️ [Cloud Train Hub](docs/sop/sop-cloud-train-hub.md)
