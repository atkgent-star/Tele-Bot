---
title: "CGH ML Hub Integration Plan — Master Sprint Plan v2.1 (Expert Council Reviewed)"
status: "Cần chốt 2 điểm trước khi bắt đầu Sprint CGH-2 và CGH-3"
created_at: "2026-08-15"
project: "GrowMindset AI Trading × Cloud GPU Hub"
supersedes: "Master Sprint Plan v2.0 — đối chiếu với gap-b-train-20d-model-v2.md và story-008 series (CGH)"
---

# 🎯 Tóm Tắt Hội Đồng

Plan tổng thể rất mạch lạc — kiến trúc đúng hướng, tái sử dụng đúng những fix đã chốt ở CGH trước đó (Kaggle Dataset cho bulk data thay vì Neon — G11; `template_id` + review gate — G13; hash API key — G14; `download-artifact` qua Kernel Output — G10). Hội đồng tìm thấy **9 gap (GB12-GB20)**, trong đó có **2 gap khá nghiêm trọng liên quan trực tiếp tới chính project này** (không phải lỗi mới, mà là 2 bug/quyết định đã biết trước đó — GAP B leakage và CGH auto_trainer's dummy-metrics bug — nếu không cẩn thận sẽ **lặp lại đúng những lỗi vừa fix** ở 2 review trước, chỉ khác chỗ xảy ra.

---

## 0. Bảng Gap

| # | Gap | Mức độ |
|:--|:---|:---|
| **GB12** | Sprint CGH-2 hardcode **"185D → 20D"** cho Autoencoder trong đặc tả notebook — mâu thuẫn trực tiếp với phát hiện đã xác nhận ở GAP B review (input_dim thực tế = **30D**, vì OpenBB chưa cài, không phải 185D) | 🔴 Cao |
| **GB13** | Artifact bundle từ Kaggle chỉ liệt kê `trained_model.pkl` + `metrics.json` — **thiếu autoencoder weights (+ scaler)**, dù notebook có train autoencoder trên cloud. Không có encoder weights, hệ thống live local không thể tái tạo đúng latent space để inference | 🔴 Cao |
| **GB14** | Thứ tự bước trong notebook: **Autoencoder (bước 3) đặt trước Walk-Forward Split (bước 4)** — nguy cơ lặp lại đúng bug leakage (GB1) đã tìm thấy ở GAP B, lần này trên cloud | 🔴 Cao |
| **GB15** | Hybrid Fallback (Direct Dispatcher, Sprint CGH-3) gọi thẳng `hub/dispatcher.py` khi CGH REST server offline — nếu guard (auth, quota, concurrency cap) chỉ nằm ở tầng API route, fallback này **bypass toàn bộ an toàn** đã thiết kế ở các round trước | 🔴 Cao |
| **GB16** | Không rõ Direct Dispatcher fallback có ghi job vào `hub_state.db` hay không — nếu không, lặp lại đúng lớp bug **G31** (job "mồ côi", `auto_trainer.py` không bao giờ thấy để poll/promote) | 🟡 Trung bình |
| **GB17** | Không rõ phân chia trách nhiệm promote: `auto_trainer.py` phía CGH (đã biết có bug **G33** — dummy metrics) có tự promote hộ AI_Trading không, hay chỉ `MLResultValidationGate` (3 tầng, có vẻ chặt hơn) mới quyết định? Nếu cả 2 cùng chạy, có thể xung đột | 🟡 Trung bình |
| **GB18** | Polling interval của `CloudExecutor.download_and_deploy()` chưa được nêu rõ | 🟢 Thấp |
| **GB19** | Sprint CGH-6 test suite chưa có test case riêng cho đường Hybrid Fallback (chỉ test REST path) | 🟢 Thấp |
| **GB20** | 6.0 ngày công cho toàn bộ 6 sprint (SSE, 4-tab frontend, hybrid fallback, 3-tier gate, E2E test) khá gấp — nên coi là ước lượng thô | 🟢 Ghi chú |

---

## 1. GB12 — Xác Minh input_dim Thật Trước Khi Hardcode Vào Notebook

GAP B review (`gap-b-train-20d-model-v2.md`) đã xác nhận: `input_dim` thực tế của `FeatureFactory` (pandas fallback) là **30**, không phải 185 — vì OpenBB chưa được cài. Đó chính là lý do plan GAP B phải sửa lại giả định. Sprint CGH-2 của tài liệu này (viết sau GAP B gần 1 tháng) vẫn ghi "**nén 185D features → 20D**" như thể chưa biết tới phát hiện đó.

Có 2 khả năng, cần xác nhận trước khi build notebook:
1. **Nếu môi trường Kaggle sẽ cài OpenBB** (khác với môi trường local hiện tại) → 185D có thể đúng *trên cloud*, nhưng khi đó `sentinel_data_loop.py` (chạy local, không có OpenBB) sẽ sinh feature 30D — encoder train trên cloud (185D input) và encoder chạy inference ở local (30D input) sẽ **không tương thích hoàn toàn** — đây là kịch bản nguy hiểm nhất, vì cả training lẫn serving tưởng chừng dùng "cùng 1 model" nhưng thực ra input space khác nhau ngay từ đầu.
2. **Nếu môi trường Kaggle cũng không có OpenBB** (nhiều khả năng hơn, vì `requirements_cloud.txt` — theo thiết kế CGH trước đó — cố tình tối giản, không cài thêm package không cần thiết) → input thật trên cloud cũng là 30D, và "185D" trong đặc tả chỉ là sao chép nhầm từ tài liệu cũ trước GAP B.

**Khuyến nghị:** trước khi viết Task CGH2-01, chạy 1 lần `FeatureFactory().generate_all_features()` **ngay trên Kaggle** (probe giống cách đã làm ở GAP B cho local) để lấy con số thật, và dùng `feature_set_version` tường minh (đã đề xuất ở GAP B, mục GB3) thay vì con số cố định trong docstring/spec — để notebook và local code luôn tham chiếu cùng 1 nguồn sự thật, không phải 2 con số hardcode ở 2 nơi khác nhau.

---

## 2. GB13 — Bổ Sung Autoencoder Weights Vào Artifact Bundle

Đặc tả Bước 6 (Đóng Gói Artifacts) hiện chỉ có:
```json
{"job_type": "...", "oos_auc": 0.612, "oos_winrate": 0.548, "wfo_certified": true, ...}
```
kèm `trained_model.pkl` (LightGBM). **Thiếu hẳn file weights của Autoencoder** — mà theo chính Bước 3 của Sprint CGH-2, autoencoder được train mới hoàn toàn trên Kaggle mỗi lần chạy job (`use_autoencoder=True`). Nếu không đóng gói lại encoder này, `LightGBM` model tải về sẽ **vô dụng ở local**: nó được train trên 1 latent space (20D) sinh ra bởi 1 encoder cụ thể, nhưng local (`sentinel_data_loop.py`) không có cách nào tái tạo lại đúng phép biến đổi đó để encode dữ liệu live.

**Fix — mở rộng Artifact Bundle Contract của Sprint CGH-2:**
```
artifact.zip
├── trained_model.pkl        # LightGBM (đã có)
├── metrics.json             # đã có
├── feature_autoencoder.pkl  # 🔧 MỚI — bắt buộc nếu use_autoencoder=True
├── feature_scaler.pkl       # 🔧 MỚI — StandardScaler đã fit (theo đúng GB1: fit CHỈ trên train split)
└── artifact_meta.json       # 🔧 MỚI — {input_dim, feature_set_version, ae_version, depends_on_ae_version}
```
`CloudExecutor.download_and_deploy()` (Sprint CGH-3, Task CGH3-02) phải copy `feature_autoencoder.pkl`/`feature_scaler.pkl` vào đúng path mà `sentinel_data_loop.py` load (`models/feature_autoencoder.pkl`), và — kế thừa **GB2** — validate `input_dim`/`feature_set_version` trong `artifact_meta.json` khớp với môi trường local hiện tại **trước khi** deploy đè lên weights đang chạy, không chỉ tin tưởng "tải về thành công = dùng được".

---

## 3. GB14 — Thứ Tự Autoencoder vs WFO Split Trong Notebook

Đặc tả liệt kê:
```
3. Autoencoder PyTorch: nén 185D → 20D
4. Walk-Forward Cross Validation: chia 5 folds với gap 16 ngày
```
Thứ tự này gợi ý autoencoder được fit **trước khi** dữ liệu được chia fold — đúng loại lỗi leakage đã tìm thấy ở GAP B (GB1), giờ có nguy cơ tái diễn trên cloud. Với 5-fold WFO, cách đúng nhất là:
- **Fit autoencoder + scaler riêng cho từng fold**, chỉ trên phần train của fold đó (tốn thêm GPU time nhưng đúng), **hoặc**
- Nếu chấp nhận đánh đổi (tiết kiệm thời gian train trên Kaggle): fit 1 lần trên phần dữ liệu **trước** fold-test sớm nhất (tương đương "outer train" cố định), rồi dùng chung cho mọi fold — chấp nhận được nếu ghi rõ đây là đánh đổi có chủ đích, không phải sơ suất.

Cần chọn 1 trong 2 và ghi rõ vào spec notebook, không để ngầm hiểu như hiện tại.

---

## 4. GB15 + GB16 — Hybrid Fallback Không Được Là "Cửa Sau"

Task CGH3-03 thiết kế: khi CGH REST server offline, `CloudExecutor` tự gọi thẳng `hub/dispatcher.py` (bỏ qua toàn bộ tầng API). Đây là ý tưởng resilience hợp lý, nhưng nếu implement không cẩn thận, nó sẽ **vô tình trở thành đường tắt bỏ qua mọi guard** đã build ở các round CGH trước:
- Auth (per-project API key) — chỉ có ý nghĩa ở tầng API route, gọi thẳng module Python thì không "auth" gì cả (đúng, vì cùng máy, cùng process — nhưng quota/concurrency thì vẫn cần).
- Quota pre-flight check (G4).
- Concurrency cap toàn Hub + theo project (G18/G27/G39).

**Khuyến nghị:** các hàm guard này (`check_submit_allowed`, `select_best_account` với quota check) nên là **hàm dùng chung**, được cả API route lẫn Direct Dispatcher gọi tới — không viết 2 bản logic riêng (1 bản đầy đủ cho API, 1 bản tối giản cho fallback). Và quan trọng nhất: **Direct Dispatcher vẫn phải INSERT job vào đúng bảng `hub_jobs` trong `hub_state.db`** trước khi push Kaggle — nếu không, `auto_trainer.py` sẽ không bao giờ biết job này tồn tại để poll/fetch/promote, lặp lại đúng bug **G31** đã tìm thấy và fix ở round trước (khi đó là do 2 file dùng 2 nguồn state khác nhau; ở đây là do 1 đường code hoàn toàn bỏ qua việc ghi state).

Acceptance Criteria nên thêm: *"AC3: Khi chạy qua Direct Dispatcher fallback, job vẫn xuất hiện trong `hub_state.db` và được `auto_trainer.py` nhặt lên đúng như job submit qua REST API."*

---

## 5. GB17 — Ai Là Người Quyết Định Promote?

Kiến trúc hiện có **2 nơi có thể promote model**:
1. CGH's `auto_trainer.py` (server-side, tự động, sau khi fetch artifact) — nơi này **đã biết có bug G33** (metrics giả cố định khi gọi `promote_model()`).
2. AI_Trading's `MLResultValidationGate` (client-side, 3 tầng: WFO Cert + Backtest Replay + Champion/Challenger) — thiết kế có vẻ chặt chẽ hơn nhiều.

Nếu cả 2 cùng chạy độc lập cho cùng 1 job, có 2 rủi ro: (a) CGH-side promote (với bug G33) có thể "phong Champion" 1 model chưa qua `MLResultValidationGate` thật sự kiểm định; (b) 2 hệ thống ghi 2 trạng thái "đã promote" khác nhau, gây nhầm lẫn cái nào là sự thật.

**Khuyến nghị:** với các project có validation gate riêng đủ mạnh (như AI_Trading), nên **tắt hẳn bước `promote_model()` ở phía CGH server-side** cho project này — CGH chỉ có nhiệm vụ fetch + deliver artifact (đúng đúng tinh thần "CGH là nhà thầu phụ", không nên tự quyết định chất lượng model thay cho project sở hữu domain logic). Việc gate/promote nên luôn là trách nhiệm của **client**, vì mỗi project có tiêu chí khác nhau (Dinh So dùng AUC/Sharpe đơn giản, AI_Trading dùng 3-tầng phức tạp hơn) — Hub không nên "một size fits all". Đây cũng là cách tốt để tránh phải sửa lại bug G33 cho *từng* project sau này — sửa 1 lần bằng cách bỏ hẳn trách nhiệm đó khỏi Hub.

---

## 6. Definition of Done — Bổ Sung Trước Khi Bắt Đầu Sprint CGH-2/CGH-3

- [ ] Xác nhận input_dim thật trên môi trường Kaggle (probe trực tiếp), không dùng số 185D hardcode từ tài liệu cũ (GB12)
- [ ] `feature_set_version` tường minh dùng chung giữa notebook cloud và code local, không phải 2 con số độc lập (GB12, kế thừa GB3)
- [ ] Artifact bundle mở rộng thêm `feature_autoencoder.pkl`, `feature_scaler.pkl`, `artifact_meta.json` (GB13)
- [ ] `CloudExecutor.download_and_deploy()` validate `input_dim`/`feature_set_version` trước khi deploy đè weights (GB13, kế thừa GB2)
- [ ] Notebook spec ghi rõ ràng thứ tự fit Autoencoder/Scaler so với WFO fold split — chọn 1 trong 2 phương án ở mục 3, không để ngầm hiểu (GB14)
- [ ] Guard logic (quota, concurrency) dùng chung giữa API route và Direct Dispatcher, không viết 2 bản (GB15)
- [ ] Direct Dispatcher fallback vẫn ghi job vào `hub_state.db`, test case xác nhận `auto_trainer.py` nhặt được job đó (GB15, GB16, GB19)
- [ ] Quyết định rõ: promote chỉ ở client-side (`MLResultValidationGate`), tắt `promote_model()` ở CGH server-side cho project AI_Trading (GB17)
- [ ] Polling interval của `CloudExecutor` được định nghĩa rõ trong code, không để mặc định ngầm (GB18)

---
*Kế thừa: [gap-b-train-20d-model-v2.md](gap-b-train-20d-model-v2.md) (GB1-GB11), [story-008-code-review-round5-v1.md](story-008-code-review-round5-v1.md) (G1-G42) | Reviewed by ABI Council 2026-08-15*
