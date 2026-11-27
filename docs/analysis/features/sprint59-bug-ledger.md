---
title: "Sprint 59 — Sổ Đối Soát Bug M1/M2/M3 (Bug Ledger Reconciliation)"
description: "Đối soát trạng thái thực tế (FIXED / OPEN / OBSOLETE) toàn bộ bug/gap từ báo cáo pháp y 11/2026 và kiểm toán 2026-11-24 trước khi sửa code Phase 1."
created_at: "2026-11-24T23:36:00+07:00"
task_id: "T-59-D0"
related_docs:
  - docs/stories/sprint59-ml-root-cause-remediation-plan.md
  - docs/analysis/features/m1-end-to-end-bugs-forensic-report.md
  - docs/analysis/features/m2-end-to-end-bugs-forensic-report.md
  - docs/analysis/features/m3-end-to-end-bugs-forensic-report.md
---

# Sprint 59 — Sổ Đối Soát Bug M1 / M2 / M3 (`T-59-D0`)

## 1. Mục Tiêu & Nguyên Tắc
- Không sửa lại những lỗi đã `FIXED` từ các sprint trước.
- Chỉ đưa vào `T-59-D1`, `T-59-D2`, `T-59-D3` những hạng mục xác nhận đang `OPEN` trực tiếp trên mã nguồn và dữ liệu ngày `2026-11-24`.

## 2. Bảng Đối Soát Chi Tiết

| Mã | Phân hệ | Mô tả lỗi / khoảng trống | Trạng thái | Bằng chứng xác minh (2026-11-24) | Xử lý tại |
|---|---|---|---|---|---|
| **BUG-M3-DATA** | M3 | Dữ liệu `table_vltk_signals` dừng ở 15/06/2026 (đứt 145 ngày) | **FIXED** | `table_vltk_signals.parquet` có `18,830` dòng tới `2026-11-24` (`5` dòng chưa đối soát đúng cho ngày `2026-11-24`) | Không cần sửa lại |
| **BUG-M2-DATA** | M2 | `table_user_vltk_signals` kẹt `hit_count = -1` từ 17/06/2026 | **FIXED** | `table_user_vltk_signals.parquet` MB (`<=2026-11-24`): `92,955` dòng, chỉ `25` dòng `-1` đúng ngày `2026-11-24` | Không cần sửa lại |
| **BUG-M1-MNMT-PROV** | M1 | Nghi ngờ `daily_draws_mn/mt` ghi đè tỉnh trong ngày | **OBSOLETE** | DB `daily_draws_mn` (`3,697` dòng / `3,696` ngày) và `daily_draws_mt` (`3,801` / `3,799`) lưu sẵn `province='ALL'` (đã gộp) | Bỏ hạng mục |
| **BUG-M3-01** | M3 | `WuxingEngine.ELEMENT_MAP` sai chuẩn Hà Đồ (`1-2 Mộc` thay vì `1-6 Thủy`) mâu thuẫn `bz_time_engine.py` | **OPEN** | `src/strategy/vltk/wuxing_engine.py:7-13` vs dòng 16; `Bong_Dominant` (`0.2644`) kéo tụt `WX_BongDuong` | `T-59-D1` |
| **BUG-M3-02** | M3 | `MeihuaEngine` thiếu Quẻ Biến / Quẻ Hỗ; `TRIGRAM_NUMBERS` trùng 8 số & bỏ sót 78/100 số | **OPEN** | `src/strategy/vltk/meihua_engine.py:13-64` không lật `moving_line` thành Quẻ Biến | `T-59-D1` |
| **BUG-M3-03** | M3 | `IchingEngine` không bao giờ sinh 16 số (`66..69, 76..79, 86..89, 96..99`) | **OPEN** | Kiểm chứng python: `reachable = 84`, `blind = 16` số (`src/strategy/vltk/iching_engine.py:29-51`) | `T-59-D1` |
| **BUG-M3-04** | M3 | `FeatureEngineer` xóa sạch sub-role M3, không tính `m3_confluence_count`, không đọc `hit_count` M3 (thiếu rolling WR 7d/30d) | **OPEN** | `src/strategy/feature_engineer.py:539-554, 1305-1361` chỉ lấy `sorted(raw.keys())` thành 1 bit `0/1` | `T-59-D1` |
| **BUG-M2-01** | M2 | Lỗi camelCase `major_stars` vs `majorStars` làm mất sạch 100% 14 Chính Tinh Tử Vi | **OPEN** | DB `ziwei_features` `9.5KB/ngày` dùng `majorStars`; `v2.6_causal` có đúng `0` cột `ziwei_*` | `T-59-D2` |
| **BUG-M2-02** | M2 | `FeatureEngineer` vứt `rel` từng số (`Sinh/Khắc`) thành 53 cột date-constant; 5 user mô phỏng 5 hành tự triệt tiêu lẫn nhau; `bz_personal_engine.py` ghi đè `rel`; `qm_personal_engine.py` trượt key `'0'` | **OPEN** | Đo thực nghiệm: `BZ-Personal` 4 nhãn `Sinh/Khac` y hệt nhau `n=79,152, m2=0.2694`; `m2_only` có `53/105` cột date-constant | `T-59-D2` |
| **BUG-M2-03** | M2 | Kỳ Môn 12.6KB/ngày chỉ dùng 2 trường `zhiShiMen`/`zhiFuXing`, bỏ rơi `zhiFuGong`, `zhiShiGong`, `kongWangGong`, `maStar`, `dunType` | **OPEN** | `src/strategy/vltk/qm_time_engine.py:36-70`, `bazi_qimen_builder.py:94-103` | `T-59-D2` |
| **BUG-M1-01** | M1 | 40 cột MN/MT bleed-over là date-constant; không có đặc trưng ánh xạ trực tiếp theo từng số `00..99` | **OPEN** | `lottery_tech_builder.py:65-80`, `v2.6_causal` có `60/78` cột M1 là date-constant (giữ nguyên 40 cột legacy cho 3 Champion cũ, bổ sung 6 cột additive) | `T-59-D3` |
| **BUG-M1-02** | M1 | Thiếu hoàn toàn nhóm Nhịp về (`nhip_*`), động lượng đa khung (`freq_14/60/ratio`), Cầu rơi G1; cột `is_in_news` chết 100% | **OPEN** | `M1_BASE` chỉ có `18` cột cross-sectional; `0` cột `nhip_*`; `is_in_news` `std=0` trên 376,700 dòng | `T-59-D3` |
| **BUG-M1-03** | M1 | `regime_dim_8` nổ biên độ `3.24e+14` (`std=5.64e+12`) & `regime_dim_11` (`1.77e+05`) phá hủy hoàn toàn PCA 5D không chuẩn hóa | **OPEN** | `market_regime_builder.py:244` chia `low_energy + 1e-12`; `vector_gene_encoder.py:38` thiếu `StandardScaler` | `T-59-D3` & `T-59-04` |
| **BUG-ML-01..05** | Pipeline | `HierarchicalStreamTrainer` 50/50 noise, hardcode `5x/10x` & hạt giống `thr`, Inner-CV early-stop leakage, Cemetery mù `objective_mode`/`rule_version`, thiếu `promotion_evidence` & `CUSUM` | **OPEN** | Xác minh trực tiếp tại `base_stream_trainer.py`, `hierarchical_trainer.py`, `reality_gap_evaluator.py`, `promotion_gate.py` | Phase 3 (`T-59-01..14`) |

## 3. Lệnh Kiểm Chứng Tự Động
```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_sprint59_root_cause_remediation.py -k bug_ledger_freeze
```
