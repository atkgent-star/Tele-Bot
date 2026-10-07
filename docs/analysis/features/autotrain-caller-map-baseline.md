# Caller Map & Baseline Snapshot — AutoTrain Manager & ML Audit Hub

> **Hồ sơ:** Phân tích kỹ thuật & Lưu vết Baseline phục vụ PR0a (Tasks T0.1 & T0.2)
> **Kế hoạch gốc:** [docs/stories/autotrain-ml-audit-hub-hardening-plan.md](file:///h:/Other%20computers/My%20PC/Dinh%20so/docs/stories/autotrain-ml-audit-hub-hardening-plan.md)
> **Ngày lập:** 2026-10-01
> **Mục tiêu:** Khóa hợp đồng luồng gọi (Caller Map) và ghi nhận nguyên trạng (Baseline) trước khi thay đổi bất kỳ hành vi runtime nào.

---

## 1. Caller Map Toàn Diện (T0.1)

| Hàng | Cổng gọi / Caller | Đầu vào (Input) | Cổng kiểm định (Gate) hiện tại | Tác dụng phụ (Side Effect) hiện tại | Đầu ra / Trạng thái (Output/State) | Rủi ro / Điểm gãy |
|---|---|---|---|---|---|---|
| **1** | `POST /api/pipeline/train_cloud` (`dinhso_engine.py:2703`) | Request body (n_trials, max_hours, models) | RAM flag `CLOUD_DISPATCH_IN_PROGRESS` | Submit job lên CGH Hub, ghi `cloud_job_state.json` | JSON success/fail | Race condition với scheduler; RAM flag mất khi reload worker |
| **2** | Scheduler `_check_cloud_train_schedule` (`dinhso_engine.py:2848`) | Thời gian hệ thống (Asia/Ho_Chi_Minh), `autotrain_config.json` | So sánh giờ phút `schedule_time` ("21:35") | Tự động submit job lên CGH Hub, ghi `cloud_job_state.json` | Log output | Trùng dispatch khi reload server cùng phút; không kiểm tra slot đã dispatch |
| **3** | Webhook / Poller `GET /api/pipeline/cloud_status` (`dinhso_engine.py:2792`) | Query params / timer | Không có gate | Đọc CGH Hub API, trigger `download_and_promote` khi status DONE | Trả JSON status | Poller và Webhook tải đè cùng lúc; GET request sinh side-effect mutation |
| **4** | `download_and_promote` (`hub_client.py:599`) | `job_id` | `evaluate_champion_candidate` (nhưng chạy SAU khi copy) | **Copy ngay** vào `models_champion/`, kích hoạt `run_post_promote_hook` | Trả bool success | **F9 (P0):** Champion rác/chưa audit bị copy vào Live; double promote |
| **5** | Autonomous Pipeline Stage 7 (`autonomous_pipeline.py:463`) | `report`, danh sách candidate PASS Stage 3–6 | Kiểm tra `sandbox_passed`, dedup PnL | `synthesize_booster_weights()`, copy sang `models_champion/`, xóa staging | Report JSON | **F14 (P1):** Synthesize bypass gate; **F15 (P2):** Xóa staging vi phạm Immutable Pool |
| **6** | Autonomous Pipeline Stage 8 (`autonomous_pipeline.py:580`) | `champion_hash`, `draw_date` | Không có gate độc lập | Spawn subprocess `ml_inference_runner` | Report JSON | **F10 (P1):** Double inference (hook đã chạy inference, Stage 8 chạy lại) |
| **7** | `POST /api/pipeline/promote-candidate` (`dinhso_engine.py:2415`) | `CandidateActionRequest(candidate_id)` | Audit status != FAIL trong staging audit | Move Champion cũ sang `retired/`, copy staging sang `models_champion/`, chạy hook ngầm | Trả JSON success | **F11 (P1):** Move Champion cũ trước khi xác nhận candidate mới sẵn sàng; prefix glob |
| **8** | `POST /api/pipeline/reject-candidate` (`dinhso_engine.py:2613`) | `CandidateActionRequest(candidate_id)` | Không có gate | Ghi `cache/evolution_cemetery.jsonl`, `os.remove` prefix glob | Trả JSON success | Prefix glob xóa nhầm candidate cùng tiền tố; path traversal |
| **9** | Model Registry `is_model_audit_safe` (`model_registry.py:17`) | `model_path`, `stream` | `audit_version == 'v2'`, `as_of <= 60d`, `production_safe == True`, PnL > 0 | Đọc `*_audit.json`, loại trừ model khỏi Live nếu vi phạm | Boolean True/False | Tốt, nhưng serving loader vẫn có đường fallback nạp file chưa qua gate |
| **10** | `run_audit_for_model` (`daily_champion_auditor.py:69`) | `model_name` | Subprocess return code 0 | Chạy `audit_champion_gene.py --save`, ghi `*_audit.json` | Dict status, output | **F6 (P2):** Exit code 0 không chứng minh output mới; không có lock chống ghi đè |

---

## 2. Baseline Snapshot Hiện Trạng (T0.2)

### 2.1. Cấu hình tự động thăng hạng (`autotrain_config.json`)
* **Dòng 18-35:**
  ```json
  "cloud_train": {
      "enabled": true,
      "schedule_time": "21:35",
      "n_trials": null,
      "max_hours": 10,
      "auto_promote_green": true,
      "selected_models": [
          "m1_match2", "m1_top2", "m1_combo2",
          "m2_match2", "m2_top2", "m2_combo2",
          "m3_match2", "m3_top2", "m3_combo2"
      ]
  }
  ```
* **Nhận xét:** `auto_promote_green` hiện đang là `true`, cần cơ chế khóa an toàn cấp Server-side để ngăn chặn tự động promote bừa bãi khi chưa thẩm định đầy đủ 8 chặng.

### 2.2. Tập tin lưu vết Cloud Train State (`cloud_job_state.json`)
* **Phiên bản cấu trúc hiện tại (v1):**
  * Sử dụng trường `"shards"` là Dictionary mapping `{shard_job_id: status}`.
  * Sử dụng `"processed_jobs"` là List các string job ID.
  * Ghi trực tiếp không dùng atomic replace hoặc lock đa tiến trình.
* **Yêu cầu tương thích PR3a/T3.1:** Phải hỗ trợ migration transparent từ format v1 sang format v2, bảo toàn 100% lịch sử các jobs đã xử lý trong `processed_jobs`.

### 2.3. Hậu xử lý sau promote (`post_promote_hook.py`)
* **Dòng 291-352:**
  * Hàm `run_post_promote_hook_locked` chứa Stage 7 (Live Signal Inference) trực tiếp bên trong hook.
  * Khi các stage con gặp lỗi, lệnh `break` hoặc `return None` nuốt chửng lỗi quan trọng, caller chỉ nhận warning thay vì exception/error status.
* **Autonomous Pipeline Stage 8:**
  * Tiếp tục gọi `ml_inference_runner` lần thứ 2, gây lãng phí tài nguyên và rủi ro ghi đè tín hiệu.

### 2.4. Hiện trạng Kiểm thử Đơn vị (`tests/test_ml_audit_hub_integration.py`)
* **Dòng 181-187 (`test_promote_endpoint_rejects_failed_audit`):**
  ```python
  def test_promote_endpoint_rejects_failed_audit():
      """Test 7: Promote endpoint an toàn chặn candidate có audit status FAIL."""
      from src.dinhso_engine import promote_candidate_endpoint, CandidateActionRequest
      req = CandidateActionRequest(candidate_id="non_existent_fake_cand_xyz")
      res = promote_candidate_endpoint(req)
      assert res.get("success") is False
  ```
* **Nhận xét:** Test case này hiện chỉ kiểm tra candidate **không tồn tại** (404), hoàn toàn **chưa chứng minh** được Promotion Gate có thực sự chặn candidate tồn tại nhưng có file audit báo `FAIL` hay không.

---

## 3. Kết Luận Khóa Contract PR0a
* Không thay đổi bất kỳ hành vi runtime nào trong PR0a.
* Bộ Caller Map và Baseline Snapshot này làm căn cứ so sánh (diff benchmark) cho toàn bộ 16 PR tiếp theo (PR0b → PR6b).
