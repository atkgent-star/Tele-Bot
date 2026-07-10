# Product Brief: V5 Agentic Trading Architecture & Algorithmic Upgrade

## 1. Tóm Tắt Điều Hành (Executive Summary)
Dự án Định Số chuẩn bị bước vào kỷ nguyên V5. Bản brief trước tập trung quá nhiều vào System Ops (OOM, Crash) mà bỏ qua giá trị cốt lõi: **Thuật toán Trading và Hiệu suất Sinh lời**. 
Bản phân tích chuyên sâu này kết hợp sức mạnh kiến trúc của **PydanticAI**, tư duy tạo lập thị trường của **Polymarket LP**, và logic HFT của **CloddsBot**. V5 không chỉ dọn dẹp "rác hệ thống" (Spaghetti code, RAM leaks), mà còn đại tu toàn diện **Thuật toán Phân bổ vốn (Allocation)** và **Kiểm định Tín hiệu (Signal Validation)**, biến Định Số từ một cỗ máy XGBoost thuần túy thành một Mạng lưới Agent (Debate Swarm) có khả năng tự nhận thức rủi ro thị trường.

## 2. Phân Tích Hiện Trạng vs. Tương Lai Nâng Cấp (As-Is vs. To-Be)

### 2.1. Về Kiến Trúc Hệ Thống (System Architecture)
| Khía cạnh | Hiện trạng (V4.x) | Nâng cấp V5 (Agentic Framework) |
|---|---|---|
| **Orchestrator** | Các script Python chạy nối tiếp (`ml_inference_runner.py`), crash 1 dòng là chết toàn bộ tiến trình. | **Pydantic Graph State Machine**: Tiến trình chia thành các Node độc lập. Hỗ trợ **Durable Execution** (tự động khôi phục nếu sập server). |
| **Quản lý RAM** | Optuna TPE sinh rác XGBoost liên tục, tràn RAM > 4GB phải bọc hàm `os._exit(1)` tự sát. | **Subagent Context Manager**: Mỗi model train trong một Sub-process cô lập. Hủy Context ngay sau khi train $\rightarrow$ 0% Memory Leak. |
| **Data Engine** | SQLite bị Merge Lock, Parquet ngốn quá nhiều RAM khi backtest Walk-Forward. | **ClickHouse DB**: Truy vấn Time-series siêu tốc (học từ Polybot), giải quyết nghẽn cổ chai Data I/O. |

### 2.2. Về Thuật Toán AI & Trading (ML & Trading Algorithms)
| Khía cạnh | Hiện trạng (V4.x) | Nâng cấp V5 (Trading Algorithms) |
|---|---|---|
| **Xử lý Xung đột** | Các model (Thống kê, Huyền học) dự báo độc lập. Meta-Learner (Brier) cộng trung bình trọng số một cách máy móc. | **Expert Divergence Scanner (Học từ CloddsBot HFT)**: Quét độ "Phân kỳ". Nếu Model Quant báo 90% Win nhưng Model Huyền học báo 5%, hệ thống sẽ kích hoạt Risk Gate để hạ tỷ trọng (Downgrade) hoặc Veto lệnh Allocate. |
| **Phân bổ vốn** | Fractional Kelly tĩnh dựa trên Win-rate/Brier Score toàn thời gian. Bị động trước chuỗi thua (Drawdown). | **Dynamic Repricing & Anti-Sniper (Học từ Polymarket LP)**: Tự động phòng vệ. Nếu một chuyên gia bị lệch pha (concept drift) 3 ngày liên tiếp, hệ thống cắt vốn tàn nhẫn (Cut-off) ngay lập tức thay vì chờ Brier Score tụt dần. |
| **Kiểm duyệt Tín hiệu**| Đầu ra là các mảng xác suất số thực (Float probabilities) khó giải thích. | **Debate Swarm (PydanticAI)**: Đưa các tín hiệu mâu thuẫn vào một "Tòa án AI". LLM Agent (Judge) sẽ đọc Feature Matrix + Metaphysics và xuất ra Giải thích (Explainable AI - XAI) trước khi chốt lệnh. |
| **Không Gian Tìm Kiếm** | AI phải mò mẫm tìm 1 số Hit trong 100 số, dễ sinh nhiễu và overfit. | **Hierarchical 2-Stage Model**: Dự báo Cụm (Macro) trước, Dự báo Số (Micro) sau. Bóp nghẹt không gian mẫu từ 100 xuống 15 số, tăng mạnh xác suất Hit. |
| **Hiệu Chuẩn Xác Suất** | Xác suất từ XGBoost bị lệch so với thực tế (VD báo 80% Win nhưng thực tế 30%). | **Probability Calibration**: Cấy Isotonic Regression ép xác suất XGBoost về đúng xác suất thực tế, chống ảo giác cho Kelly Criterion. |
| **Pha Thị Trường** | Dùng 1 bộ mô hình quanh năm bất chấp thị trường đang repeat hay Dormant Match. | **Markov Regime-Switching**: Tự động nhận diện Đảo Pha. Mùa Gan thì ưu tiên chuyên gia bắt Đáy, mùa repeat thì dồn tiền cho chuyên gia bắt Trend. |

## 3. Đối Tượng Người Dùng (Target Users)
- **Data Scientist/AI Architect:** Cần một framework nghiên cứu không bị OOM, dễ dàng bóc tách hiệu suất của từng Expert.
- **Hệ Thống Live Trading (Bot):** Cần nhận lệnh có giải thích rõ ràng (XAI) và tự động ngắt cầu dao khi thị trường có dấu hiệu "Dormant" (Dormant Match dài ngày) hoặc "Sniper" (Bẻ cầu).

## 4. Mục Tiêu & Metrics (Goals & Success Metrics)
### Chỉ số Hệ thống (System Metrics)
- **0% OOM:** Chấm dứt hoàn toàn hiện tượng tràn RAM phải tự sát bằng `os._exit()`.
- **Durable Recovery:** 100% tự khôi phục luồng Inference khi bị gián đoạn.

### Chỉ số Trading & ML (Alpha Metrics)
- **Tăng Mạnh Win Rate:** Cải thiện tỷ lệ thắng ít nhất 15% nhờ kết hợp bóp nghẹt không gian mẫu (Hierarchical) và đảo pha thị trường (Regime-Switching).
- **Sharpe Ratio Cải thiện:** Tăng thêm +0.2 do loại bỏ được các lệnh Allocate có độ phân kỳ cao (High Divergence).
- **Max Drawdown Giảm:** Giảm 30% Max Drawdown nhờ cơ chế Anti-Sniper cắt vốn chuyên gia lệch pha.
- **Xác Suất Hiệu Chuẩn:** Hệ số Brier Calibration Loss giảm < 0.05.
- **Zero Hallucination Validation:** Các quyết định của Debate Swarm phải được Pydantic Model validate 100%, không bị lỗi parse JSON.

## 5. Phạm Vi Dự Án (Scope & Roadmap)

### Epic 1: Lõi Kiến Trúc (Agentic Core) - P0
- [ ] Tích hợp `pydantic_graph` để rã cấu trúc `ml_inference_runner.py`.
- [ ] Triển khai Subagent Context Manager cho Optuna Training (cô lập RAM).
- [ ] Thay thế global config bằng Dependency Injection (`RunContext`).

### Epic 2: Nâng cấp Thuật toán Phân bổ vốn (Trading Core) - P0
- [ ] Viết module `expert_divergence_scanner.py` (Tính toán độ lệch chuẩn/spread giữa các model M1, M2, M3).
- [ ] Nâng cấp Meta-Learner Brier bằng thuật toán **Dynamic Anti-Sniper Repricing** (Phạt trọng số theo cấp số nhân nếu thua chuỗi ngắn hạn).

### Epic 3: Đột Phá Win Rate (Alpha Generation) - P0
- [ ] **Hierarchical 2-Stage Model**: Xây dựng mô hình phân Cụm (Macro) làm màng lọc trước khi dự báo Số (Micro) để bóp nghẹt không gian mẫu.
- [ ] **Probability Calibration**: Cấy lớp Isotonic Regression ở cuối pipeline XGBoost để ép xác suất model về đúng xác suất thực tế.
- [ ] **Markov Regime-Switching**: Bổ sung bộ phân tích chu kỳ ẩn (HMM) để tự động đảo pha cấp vốn cho chuyên gia bắt Trend hoặc chuyên gia bắt Đáy (Gan).

### Epic 4: Tiến Hóa Tham Số (Evolutionary RL Gym) - P0
- [ ] Giải phóng toàn bộ Hardcoded Parameters vào một config `Gene` duy nhất:
  - `kelly_fraction=0.25` (module1_allocator.py)
  - `max_stream_cap=0.08` (module1_allocator.py)
  - `cutloss_threshold=-0.2` (apply_drawdown_protection)
  - `gan_threshold=15` (dinhso_risk_gate.py)
  - `decay_factor=0.9` (meta_learner_brier_deb.py)
  - `lookback_window_30` và `lookback_window_7` (**mới phát hiện** — feature_engineer.py dòng 235-248)
- [ ] Triển khai thuật toán **CMA-ES** cho phép AI tự mô phỏng hàng triệu giao dịch quá khứ.
- [ ] Bọc CMA-ES trong **Nested WFO**: Gene chỉ được học 2020-2023, thi 2024, chốt PnL 2025 — tái dùng WFOSplitter v2.5 hiện có.

### Epic 5: Hội đồng AI (Debate Swarm) & XAI - P1
- [ ] Xây dựng Node **Judge Agent** dùng LLM để tranh biện tín hiệu từ Quant và Metaphysics khi độ phân kỳ cao.
- [ ] Trả về giải thích XAI qua Telegram Bot thay vì chỉ báo tỷ lệ %.

### Epic 6: Autonomous Lifecycle (Quản trị mô hình tự trị) - P1
- [ ] **Auto-Retrain Trigger (CT)**: Khi một Model bị Anti-Sniper cắt vốn > 7 ngày → tự động bật Optuna train "Tướng trẻ" mới thế chỗ.
- [ ] **Pydantic Data Contracts**: Trạm kiểm soát chất lượng dữ liệu trước khi ghi vào DB — nếu thiếu giải/rỗng/sai định dạng → Drop và báo động Telegram.
- [ ] **Slippage Penalty**: Giới hạn Max Cap theo thanh khoản thực tế, chống PnL ảo khi Kelly tính với số vốn quá lớn.

### Epic 7: Feature Intelligence (Nâng cấp bộ não Feature) - P1
- [ ] **Interaction Features**: Tạo các Feature tương tác bậc 2 (`gan × freq_7`, `bazi_energy × tail_group`) để nhận diện pattern phi tuyến mà XGBoost đơn thuần bỏ lỡ.
- [ ] **Adaptive Lookback Window**: Đưa các cửa sổ `30 ngày` và `7 ngày` (feature_engineer.py) vào dàn tham số tiến hóa của CMA-ES Gym.
- [ ] **Anomaly Detection Sentinel**: Phát hiện tự động khi nhà cái đổi luật/format lottery draw gây rã Feature Matrix, ngăn AI học dữ liệu rác.

### Epic 8: Hạ tầng Dữ liệu (ClickHouse) - P2
- [ ] Đẩy Feature Matrix sang ClickHouse để tăng tốc backtest Walk-Forward gấp 10 lần.

### Epic 9: Cross-Stream Portfolio Optimizer (Tối ưu danh mục chéo) - P0
- [ ] **Signal Amplifier**: Tự động khuếch đại Kelly (×1.5) nếu cùng 1 con số được >= 3 luồng (VD: Match2, Top2, M3) đồng thuận.
- [ ] **Insurance Leg (Cài bảo hiểm)**: Tự động trích một phần nhỏ lãi kỳ vọng của Match2 để mua vị thế Top2 (bảo hiểm/jackpot) cho cùng một số.
- [ ] **Multi-Asset Kelly**: Tính ma trận hiệp phương sai giữa các luồng để phân bổ vốn đa dạng hóa, tránh dồn toàn bộ tiền vào các luồng có độ tương quan cao.

### Epic 10: CIO Strategic Brain (Não Bộ Chỉ Đạo Chiến Lược) - P0
- [ ] **Data Digestion**: Xây dựng Agent đọc `_oos_audit.jsonl` và phân tích 3 loại sức khỏe: Model Drift, Feature Death, và Regime Shift.
- [ ] **Strategy Dispatcher**: Rule Engine tự động phát hành 4 loại Chỉ thị (RETRAIN / BENCH / TUNE / AMPLIFY) dựa trên báo cáo sức khỏe.
- [ ] **Feedback Loop**: Agent tự động theo dõi kết quả của các Chỉ thị (sau 7 ngày) để tự sửa sai và tiến hóa logic ra quyết định.

### Epic 11: Unified Report Schema (Kiến trúc Báo Cáo 3 Tầng) - P1
- [ ] Xóa bỏ "Dumb Reporter" hiện tại.
- [ ] Xây dựng **Tầng Ops Report**: Báo cáo tình trạng vận hành hàng ngày cho Kỹ sư (Sức khỏe Model, Feature, Regime).
- [ ] Xây dựng **Tầng CIO Report**: Bảng tóm tắt các Chỉ thị chiến lược (Strategic Directives) và Cảnh báo sớm.

## 6. Rủi Ro & Mitigation
| Rủi Ro | Mức Độ | Khắc Phục |
|---|---|---|
| LLM Judge bịa lý do không có trong data | High | Validate output bằng Strict Pydantic BaseModel. LLM không được thay đổi xác suất Quant. |
| Repricing làm mất tính minh bạch WFO | Medium | Log đầy đủ hệ số Reprice Penalty vào `_oos_audit.jsonl`. |
| Meta-Overfitting khi CMA-ES học trên toàn bộ data | High | Bắt buộc Nested WFO: học 2020-2023, thi 2024, chốt 2025. |
| Bùng nổ chiều dữ liệu khi tạo Interaction Features | Medium | Chỉ giữ các tổ hợp có Mutual Information > 0.05. |
| Auto-Retrain bật không đúng lúc gây mất Champion tốt | Low | Giữ Champion cũ chạy song song (Shadow Mode) 3 ngày trước khi thay thế. |
| CIO Agent ra chỉ thị sai (VD: Retrain nhầm) | Medium | Áp dụng "Human-in-the-loop" trong 30 ngày đầu: Gửi Telegram chờ sếp bấm nút "Duyệt" trước khi thực thi. |

## 7. Mô Hình Tham Chiếu Quant (Reference Models)
> Các mô hình thực chiến từ Hedge Fund và Prediction Market để Định Số học hỏi:

| Mô hình | Phương pháp | Áp dụng cho Định Số |
|---|---|---|
| **Two-Sigma / DE Shaw** | CMA-ES tiến hóa tham số Kelly trên WFO | Nguồn gốc của Epic 4 |
| **Bridgewater Associates** | CIO Strategic Brain phân tích vĩ mô và chỉ đạo | Nguồn gốc của Epic 10 |
| **Renaissance Medallion** | Ensemble nhiều Regime Model tự chọn pha theo HMM | Nguồn gốc của Markov Regime-Switching |
| **Numerai Tournament** | Hierarchical: dự báo Meta Signal từ tập hợp chuyên gia | Nguồn gốc của Epic 3 Hierarchical |
| **Polymarket LP Bot** | Repricing cấp số nhân khi bị Sniper, Slippage Penalty | Nguồn gốc của Anti-Sniper (Epic 2) |
| **CloddsBot HFT** | Orderbook Divergence quét độ phân kỳ | Nguồn gốc của Expert Divergence Scanner |
| **Modern Portfolio Theory (Markowitz)** | Tối ưu hóa rổ tài sản dựa trên Hiệp phương sai | Nguồn gốc của Epic 9 (Cross-Stream) |
| **PydanticAI Graph** | Durable State Machine, Subagent cô lập RAM | Nguồn gốc của Epic 1 |

## 8. Bước Tiếp Theo (Next Steps)
- [ ] Chạy `/plan` để chia tất cả **11 Epic** thành Task Code cụ thể với thứ tự ưu tiên (P0 -> P2).
- [ ] Chạy `/architect` để vẽ sơ đồ System Design tổng thể V5 (Flowchart Mạng lưới các Agent).

