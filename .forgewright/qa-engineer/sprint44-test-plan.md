# QA Pro: Test Plan cho V5 Swarm WFO (Sprint 44)

## 1. Mục Tiêu Kiểm Thử
- Đảm bảo hệ thống WFO có khả năng sinh trưởng bầy đàn (Swarm) thay vì chỉ chọn 1 gene duy nhất (Winner-takes-all).
- Chặn triệt để Data Leakage từ Categorical Encoder Mapping trong các Fold CV.
- Xác minh tính toàn vẹn của dữ liệu trong A_Allocator (Layer 2) khi tiêu thụ các swarm champions.
- Đảm bảo cơ chế PRUDEX Ranking được áp dụng chính xác cho M8 Consensus.

## 2. Phạm Vi Kiểm Thử (Scope)
- Lớp `BaseStreamTrainer` (`src/strategy/trainers/base_stream_trainer.py`)
- Lớp `AllocatorTrainer` (`src/strategy/trainers/trainer_a_allocator.py`)
- Lớp `M8_Consensus` (`src/strategy/m8_consensus_engineer.py`)

## 3. The 6-Layer Quality Gate
- **Layer 1 - Environment:** Cấu trúc file audit, database SQLite `optuna_wfo`, đường dẫn lưu model.
- **Layer 2 - Security:** Không lưu đè các gene cũ đang backtest (Chống phá hủy lịch sử).
- **Layer 3 - Validation:** Schema đầu ra artifact DS (`_xai_importance.json`, v.v) đúng chuẩn.
- **Layer 4 - Execution:** Code Python chạy mượt, không lỗi cú pháp. Pearson Correlation Filter loại đúng gene thừa.
- **Layer 5 - Quality Metrics:** Đảm bảo Memory Cleanup (`gc.collect`) sau mỗi cụm fold.
- **Layer 6 - Alignment Check:** So sánh trực tiếp với `sprint44-v5-swarm-wfo-plan.md` để phát hiện gap.
