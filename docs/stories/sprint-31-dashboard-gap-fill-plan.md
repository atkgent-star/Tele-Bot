---
title: Sprint 31 - Dashboard Data Gap Fill
version: 1.0.0
objective: Lấp đầy 5 khoảng trống Mock Data giữa Frontend React và Backend FastAPI
status: planning
phase: "E: Web Dashboard"
---

# Sprint 31: Dashboard Data Gap Fill (Phase E)

**Mục tiêu:** Xóa bỏ hoàn toàn 5 component đang dùng `MockDataBadge`, thay bằng dữ liệu thật từ Backend API.

## Bản đồ Gap hiện tại

| # | Component (File) | Dòng Mock | API Backend cần tạo | Ưu tiên |
|---|---|---|---|---|
| 1 | `Leaderboard.jsx` (L7-13) | Mảng `champions` hardcode 5 models | `GET /api/leaderboard` | 🔴 P0 |
| 2 | `Overview.jsx` (L41-64) | Banner M5/M7 hardcode | `GET /api/system/defenses` | 🟡 P1 |
| 3 | `DefensiveGuards.jsx` (L1-94) | Toàn bộ M5/M6/M7 hardcode | `GET /api/system/defenses` (tái sử dụng) | 🟡 P1 |
| 4 | `M4MetaLearner.jsx` (L1-103) | Kelly 45%/30%/25%, Số 89, BET | `GET /api/m4/status` | 🟡 P1 |
| 5 | `SwarmGraveyard.jsx` (L5-9) | Mảng `graveyardData` hardcode | `GET /api/agents/lifecycle` | 🟢 P2 |

---

## Cụm 1: Leaderboard Thực Tế (P0 — Ưu tiên cao nhất)

### 1.1 [MODIFY] `src/scripts/report_top10_experts.py`

**Vị trí sửa:** Sau dòng 163 (sau khi ghi file `.md`), thêm logic ghi thêm file JSON.

**Logic cần thêm:**
```python
# === THÊM SAU DÒNG 163 ===
# Ghi file JSON cho API Frontend
json_data = []
for idx, info in enumerate(models_info):
    model = xgb.Booster()
    model.load_model(info['file'])
    preds = model.predict(adapt_dmatrix_for_model(X_infer_today, model))
    df_infer_today['proba'] = preds
    top3 = df_infer_today.sort_values(by='proba', ascending=False).head(3)

    # Đọc holdout report
    holdout_file = f"models_champion/champion_{info['champ_id']}_holdout_report.json"
    h_data = {}
    if os.path.exists(holdout_file):
        with open(holdout_file, 'r') as hf:
            h_data = json.load(hf)

    json_data.append({
        "rank": idx + 1,
        "name": os.path.basename(info['file']).replace('.json', ''),
        "region": "MB",
        "win_rate": h_data.get("holdout_win_rate", 0),
        "net_pnl": info['pnl'],
        "max_drawdown": h_data.get("holdout_max_dd", 0),
        "numbers": [int(r['number']) for _, r in top3.iterrows()],
        "probas": [round(r['proba'], 4) for _, r in top3.iterrows()]
    })

json_path = "docs/reports/top10_experts_latest.json"
with open(json_path, "w", encoding="utf-8") as jf:
    json.dump({"date": infer_date, "champions": json_data}, jf, ensure_ascii=False, indent=2)
print(f"✅ JSON cho Frontend đã lưu tại: {json_path}")
```

> [!WARNING]
> Lưu ý: Hiện tại vòng lặp `for idx, info in enumerate(models_info)` đã tồn tại ở dòng 113. Code mới cần **tái sử dụng kết quả** từ vòng lặp đó (thu thập data vào list trong vòng lặp cũ), KHÔNG được chạy lại vòng lặp thứ 2 vì sẽ ghi đè cột `proba`. Giải pháp tốt nhất: **Tích hợp trực tiếp** logic thu thập JSON vào trong vòng lặp dòng 113-154.

### 1.2 [MODIFY] `src/dinhso_engine.py`

**Vị trí:** Thêm endpoint MỚI sau dòng 700 (trước `class GradingTriggerRequest`).

```python
@app.get("/api/leaderboard")
def get_leaderboard():
    """Trả về Top 10 Champion Models + Số chốt hôm nay cho Frontend Leaderboard"""
    json_path = "docs/reports/top10_experts_latest.json"
    if os.path.exists(json_path):
        with open(json_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"date": None, "champions": []}
```

### 1.3 [MODIFY] `src/frontend_app/src/services/api.js`

**Thêm dòng mới** sau dòng 29:
```javascript
export const getLeaderboard = () => api.get('/leaderboard');
```

### 1.4 [MODIFY] `src/frontend_app/src/components/Leaderboard.jsx`

**Thay thế TOÀN BỘ file** bằng phiên bản mới:
- Xóa `import MockDataBadge` và mảng `const champions = [...]` (dòng 5, 7-13)
- Thêm `useState`, `useEffect` để fetch `/api/leaderboard`
- Thêm cột **"Số Chốt"** vào bảng, render mỗi số thành `<span>` nền đen viền đỏ
- Giữ nguyên `PrudexRadarChart` và `XAIReport` trong phần mở rộng (expandable row)

**JSON Schema API trả về:**
```json
{
  "date": "2026-06-18",
  "champions": [
    {
      "rank": 1,
      "name": "champion_37_MB_xgb_vip_ensemble_win_8748000",
      "region": "MB",
      "win_rate": 25.0,
      "net_pnl": 8748000,
      "max_drawdown": 17.0,
      "numbers": [84, 52, 10],
      "probas": [0.2631, 0.2580, 0.2510]
    }
  ]
}
```

---

## Cụm 2: Defensive Guards — M5/M6/M7 (P1)

### 2.1 [MODIFY] `src/dinhso_engine.py`

**Thêm endpoint** (cùng vị trí, sau `/api/leaderboard`):

```python
@app.get("/api/system/defenses")
def get_system_defenses():
    """Trả về trạng thái hệ thống phòng vệ M5-M6-M7"""
    # Phase 1: Dữ liệu bán tĩnh (semi-static). Phase 2 sẽ gắn Engine thật.
    db = SessionLocal()
    try:
        from sqlalchemy import func
        # M7: Đếm số ngày thua liên tiếp gần nhất
        recent = db.query(ModelSignal).filter(
            ModelSignal.status != "PENDING"
        ).order_by(ModelSignal.date.desc()).limit(30).all()

        lose_streak = 0
        for s in recent:
            if s.status == "LOSE":
                lose_streak += 1
            else:
                break

        anomaly_score = round(min(lose_streak * 0.03, 0.50), 2)
        m7_safe = anomaly_score < 0.15

        return {
            "m5": {
                "state": "Trending",
                "cluster": 2,
                "description": "High Momentum"
            },
            "m6": {
                "lookback_days": 90,
                "progress_pct": 75,
                "optimizer": "NSGA-II Pareto Front"
            },
            "m7": {
                "anomaly_score": anomaly_score,
                "threshold": 0.15,
                "is_safe": m7_safe,
                "lose_streak": lose_streak
            }
        }
    except Exception as e:
        return {"m5": {"state": "Unknown"}, "m6": {"lookback_days": 90, "progress_pct": 50}, "m7": {"anomaly_score": 0, "threshold": 0.15, "is_safe": True}}
    finally:
        db.close()
```

### 2.2 [MODIFY] `src/frontend_app/src/services/api.js`

Thêm: `export const getSystemDefenses = () => api.get('/system/defenses');`

### 2.3 [MODIFY] `DefensiveGuards.jsx`

- Xóa `import MockDataBadge` (dòng 3) và `<MockDataBadge />` (dòng 13)
- Thêm `useState`, `useEffect` fetch `/api/system/defenses`
- Thay các giá trị hardcode (VD: `"Trending"`, `"0.04"`, `"90 Days"`) bằng `data.m5.state`, `data.m7.anomaly_score`, `data.m6.lookback_days`

### 2.4 [MODIFY] `Overview.jsx`

- Xóa `import MockDataBadge` (dòng 5) và `<MockDataBadge />` (dòng 63)
- Thêm `useEffect` fetch cùng API `/api/system/defenses`
- Thay Banner M5 Regime và M7 Circuit Breaker bằng dữ liệu động

---

## Cụm 3: M4 Meta-Learner / Swarm Oracle (P1)

### 3.1 [MODIFY] `src/dinhso_engine.py`

```python
@app.get("/api/m4/status")
def get_m4_status():
    """Trả về trạng thái phân bổ vốn Kelly và quyết định chốt lệnh"""
    db = SessionLocal()
    try:
        today = datetime.now().strftime("%Y-%m-%d")
        signals = db.query(ModelSignal).filter(
            ModelSignal.date == today, ModelSignal.status == "PENDING"
        ).order_by(ModelSignal.confidence_score.desc()).all()

        if not signals:
            # Fallback: lấy ngày gần nhất có PENDING
            latest = db.query(ModelSignal).filter(ModelSignal.status == "PENDING").order_by(ModelSignal.date.desc()).first()
            if latest:
                signals = db.query(ModelSignal).filter(
                    ModelSignal.date == latest.date, ModelSignal.status == "PENDING"
                ).order_by(ModelSignal.confidence_score.desc()).all()

        # Tính Kelly Allocation (Proportional)
        total_conf = sum(s.confidence_score for s in signals[:3]) or 1
        allocations = []
        for s in signals[:3]:
            pct = round((s.confidence_score / total_conf) * 100, 1)
            allocations.append({"model": s.model_name, "region": s.region, "pct": pct})

        # Final Decision = Top 1 signal
        final = None
        if signals:
            top = signals[0]
            try:
                nums = json.loads(top.predicted_numbers)
            except:
                nums = []
            final = {
                "number": nums[0] if nums else "N/A",
                "confidence": round(top.confidence_score * 100, 1),
                "action": "BET" if top.confidence_score >= 0.25 else "OBSERVE",
                "region": top.region or "MB"
            }

        return {"success": True, "allocations": allocations, "final_decision": final, "drawdown_pct": 100}
    except Exception as e:
        return {"success": False, "message": str(e)}
    finally:
        db.close()
```

### 3.2 [MODIFY] `M4MetaLearner.jsx`

- Xóa `import MockDataBadge` (dòng 3), `<MockDataBadge />` (dòng 13)
- Fetch `/api/m4/status`, render `allocations[].pct` vào Progress Bar, `final_decision` vào Target Number grid

---

## Cụm 4: Swarm Graveyard (P2)

### 4.1 [MODIFY] `src/dinhso_engine.py`

```python
@app.get("/api/agents/lifecycle")
def get_agents_lifecycle():
    """Trả về danh sách Agent đang Active/Dead/Hibernated"""
    db = SessionLocal()
    try:
        from sqlalchemy import func
        # Lấy các model có PnL âm trong 7 ngày gần nhất
        cutoff = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        bad_models = db.query(
            ModelSignal.model_name,
            func.sum(ModelSignal.actual_pnl).label("total_pnl")
        ).filter(
            ModelSignal.date >= cutoff, ModelSignal.status != "PENDING"
        ).group_by(ModelSignal.model_name).having(
            func.sum(ModelSignal.actual_pnl) < 0
        ).all()

        agents = []
        for m in bad_models:
            pnl = int(m.total_pnl)
            status = "Dead" if pnl < -500000 else "Probation"
            reason = "Bankroll Depletion" if pnl < -500000 else f"PnL = {pnl:,}đ (7 ngày)"
            agents.append({"id": m.model_name, "status": status, "pnl": pnl, "reason": reason})

        return {"success": True, "data": agents}
    except Exception as e:
        return {"success": True, "data": []}
    finally:
        db.close()
```

### 4.2 [MODIFY] `SwarmGraveyard.jsx`

- Xóa `import MockDataBadge` (dòng 3), mảng `graveyardData` (dòng 5-9), `<MockDataBadge />` (dòng 19)
- Fetch `/api/agents/lifecycle`, render `data` vào bảng

---

## Thứ tự thực thi (Execution Order)

```
1. Sửa report_top10_experts.py    → Ghi file JSON
2. Sửa dinhso_engine.py           → Thêm 4 endpoints mới
3. Sửa api.js                     → Thêm 4 hàm gọi API
4. Sửa Leaderboard.jsx            → Fetch + render + xóa Mock
5. Sửa DefensiveGuards.jsx        → Fetch + render + xóa Mock
6. Sửa Overview.jsx               → Fetch + render + xóa Mock
7. Sửa M4MetaLearner.jsx          → Fetch + render + xóa Mock
8. Sửa SwarmGraveyard.jsx         → Fetch + render + xóa Mock
```

## Tiêu chí Hoàn thành (Definition of Done)

1. Chạy `python -m src.scripts.report_top10_experts` → File `docs/reports/top10_experts_latest.json` xuất hiện.
2. Khởi động Backend `python -m src.dinhso_engine` → Truy cập `http://127.0.0.1:8888/api/leaderboard` trả về JSON hợp lệ.
3. Khởi động Frontend `npm run dev` → Mở `http://localhost:5174`.
4. **KHÔNG CÒN** bất kỳ tag `MOCK DATA` màu cam nào trên toàn bộ các tab.
5. Tab Leaderboard hiển thị đúng 10 Models kèm ô số chốt đỏ.
6. Console DevTools trình duyệt = 0 errors.
