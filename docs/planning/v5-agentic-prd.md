# Product Requirements Document: V5 Agentic Trading (Remaining Epics)

> **Lưu ý**: Tài liệu này là phần mở rộng (Extension) của PRD chính `docs/planning/prd.md`, tập trung riêng cho phần nâng cấp V5 Agentic Trading (Epic 2, 3, 4, 5, 8, 9, 10).

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: V5 Agentic Trading Core - Advanced ML & Data Modules
**Goal**: Implement advanced algorithmic modules (Hierarchical modeling, CMA-ES Evolution, XAI Debate) and data infrastructure to transition the Dinh So pipeline from a static runner to a durable, self-healing, and dynamically self-optimizing Quant system.
**Target Users**: Data Scientist, System Operator, System Admin (CIO Agent).

### User Stories (English)
- As a Data Scientist, I want to use a Divergence Scanner to detect conflicting signals between models, so that we can appropriately discount predictions lacking consensus.
- As an AI Architect, I want to deploy Hierarchical 2-Stage models, so that the macro-prediction can condition the micro-level outcome effectively.
- As a Quant Engineer, I want an Evolutionary Gym (CMA-ES) to optimize risk parameters (like Kelly fraction) over time, so that the system adapts to market regime shifts.
- As a System Operator, I want a Debate Swarm using an LLM Judge to reconcile conflicting ML and Metaphysics signals, so that I receive Explainable AI (XAI) insights on Telegram.
- As a System Admin, I want a CIO Strategic Brain to monitor system health and automatically issue instructions (Bench, Tune, Retrain), so that portfolio exposure is dynamically managed.

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: V5 Agentic Trading - Các Module Kỹ thuật Nâng cao
**Mục tiêu**: Xây dựng các module học máy phức tạp (Tiến hóa CMA-ES, Mô hình phân cấp, Tranh biện XAI) dựa trên nền tảng Graph Durable (Epic 1) để tối đa hóa Win Rate và kiểm soát rủi ro.
**Đối tượng sử dụng**: Nhà nghiên cứu dữ liệu, Kỹ sư hệ thống, và AI đóng vai trò Giám đốc đầu tư (CIO).

### User Stories (Vietnamese)
- Là nhà nghiên cứu dữ liệu, tôi muốn có một bộ Quét Phân Kỳ (Divergence Scanner) để phát hiện xung đột giữa các mô hình, từ đó phạt trọng số của các tín hiệu rủi ro.
- Là kỹ sư AI, tôi muốn áp dụng Mô hình 2 Bước Phân Cấp (Hierarchical 2-Stage), để xác suất vĩ mô dẫn dắt kết quả vi mô.
- Là kỹ sư định lượng, tôi muốn dùng CMA-ES Gym để tự động tối ưu hóa các tham số rủi ro (Kelly, Cutloss), giúp hệ thống thích nghi với các chu kỳ thị trường mới.
- Là người vận hành, tôi muốn AI (LLM) tranh biện giữa tín hiệu Quant và Huyền học, để nhận được giải thích logic minh bạch thay vì chỉ là con số xác suất vô hồn.
- Là quản trị hệ thống, tôi muốn Agent "Giám đốc đầu tư" (CIO Brain) tự động phân tích lỗ hổng và phát lệnh quản trị vốn, đảm bảo an toàn tối đa.

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL calculate the divergence score across M1, M2, M3 streams and apply Dynamic Anti-Sniper Repricing.
**REQ-F-002**: System SHALL implement a Hierarchical probability framework where `P(Micro) = P(Macro) × P(Micro|Macro)`.
**REQ-F-003**: System SHALL use `cma` library to run an Evolutionary Gym for parameter optimization within a Nested Walk-Forward Optimization (WFO) structure.
**REQ-F-004**: System SHALL utilize an LLM via PydanticAI to generate explainable text without mutating the core Quantitative probability.
**REQ-F-005**: System SHALL enforce Isotonic Regression for probability calibration to ensure Brier score < 0.05 before allowing Kelly criterion sizing.

### Data Validation Rules
- **Divergence Score**: Must be a normalized float [0.0, 1.0].
- **CMA-ES Genes**: Must bounded within predefined min-max constraints (e.g., `kelly_fraction` between 0.05 and 0.25).
- **LLM Judge Output**: Must strictly conform to a Pydantic schema enforcing Read-Only on prediction probabilities.

### API Endpoints
*Internal Function Calls within Pydantic Graph Pipeline*
- `expert_divergence_scanner(predictions: List[Dict]) -> RepriceFactor`
- `cma_es_optimizer(gene_bounds: Dict, objective_fn: Callable) -> OptimizedGenes`
- `debate_swarm_judge(quant_signal: Dict, metaphysics_signal: Dict) -> XAI_Report`

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Quy Tắc Validate
- **Hệ số Phạt (Reprice Penalty)**: Không bao giờ được phép làm tăng xác suất gốc (chỉ được giảm `penalty <= 1.0`).
- **Pydantic Validation cho LLM**: LLM Judge bắt buộc phải trả về JSON đúng format. Nếu LLM tự ý thay đổi `win_probability` do Quant tính ra, validator phải reject và raise exception.
- **Quy tắc Duyệt Lệnh (CIO Agent)**: Mọi lệnh `AMPLIFY` (tăng vốn) BẮT BUỘC phải qua cơ chế duyệt của con người (Human-in-the-loop). Lệnh `BENCH` (cắt vốn) được auto-execute.

### Luồng Nghiệp Vụ
1. **Quét Phân Kỳ (Epic 2)**: Sau khi inference xong, kiểm tra độ lệch giữa các stream. Nếu lệch > threshold, kích hoạt hệ số phạt.
2. **Tiến Hóa (Epic 4)**: Định kỳ (cuối tháng/quý), chạy CMA-ES trên tập dữ liệu Nested WFO để tìm ra bộ `Gene` tham số tốt nhất cho tháng tiếp theo.
3. **Tranh Biện XAI (Epic 5)**: Nếu Model Quant và Model Huyền học cho ra 2 kết quả trái ngược, gọi PydanticAI LLM đọc dữ liệu đặc trưng (feature data) để viết báo cáo giải thích nguyên nhân.

### Lưu Ý Đặc Biệt
- **Epic 0 Blocking**: Các Epic 2, 3, 4, 5, 9, 10 bị khóa (LOCKED) và chỉ được phép code khi `epic0_validation_report.json` trả về `SIGNAL_DETECTED`. Không được bypass quy tắc này.
- **Tránh Meta-Overfitting (Epic 4)**: CMA-ES rất dễ overfit, bắt buộc phải chia data theo Nested WFO.

---

## 5. Goals & Success Metrics
Ref: [../analysis/features/v5-pb-master.md](../analysis/features/v5-pb-master.md)

- **Brier Calibration Loss**: < 0.05 sau khi calibrate bằng Isotonic Regression.
- **Schema Validation Rate**: 100% output của LLM Judge parse đúng schema.
- **Grounding Rate**: > 90% logic giải thích của LLM có thể trace ngược về đúng dữ liệu.

## 6. User Personas
- **Data Scientist**: Thành thạo Python, ML. Cần môi trường an toàn để test giả định mà không sợ OOM hay data leakage.
- **CIO Agent**: Hệ thống tự động, ra quyết định lạnh lùng dựa trên dữ liệu, ưu tiên bảo toàn vốn (Risk-off).
- **System Operator**: Con người theo dõi báo cáo Telegram hàng ngày, không muốn bị spam tin rác, chỉ cần XAI giải thích khi có biến động lạ.

## 7. Feature Breakdown

### Epic 2: Divergence Scanner
**Priority**: P2 (LOCKED)
**Goal**: Tính spread và phạt trọng số khi các expert models không đồng thuận.

#### User Stories
- **US-201**: Tính Divergence Score
  - **Story**: As a System, I want to calculate the variance between predictions across streams, so that I can quantify uncertainty.
  - **Acceptance Criteria**:
    - [ ] AC1: Calculate spread across M1, M2, M3 predictions.
    - [ ] AC2: Weight divergence score inversely by PR-AUC validation history.
  - **Estimation**: S (2 days)

### Epic 3: Hierarchical 2-Stage Model
**Priority**: P2 (LOCKED)
**Goal**: Áp dụng mô hình dự đoán phân cấp.

#### User Stories
- **US-301**: Build Hierarchical Predictor
  - **Story**: As a Data Scientist, I want to predict macro-categories before micro-outcomes, so that the model learns conditional structures.
  - **Acceptance Criteria**:
    - [ ] AC1: Calculate `P(Micro) = P(Macro) × P(Micro|Macro)`.
    - [ ] AC2: Prove via A/B test that the hierarchical output is not miscalibrated compared to Direct Ranking.
  - **Estimation**: M (4 days)

### Epic 4: CMA-ES Evolutionary Gym
**Priority**: P1 (LOCKED)
**Goal**: Tối ưu hóa các siêu tham số chiến lược (kelly, thresholds) tự động.

#### User Stories
- **US-401**: Global Gene Optimization
  - **Story**: As a Quant Engineer, I want to use CMA-ES to evolve global strategy parameters, so that the system naturally adjusts to market shifts without manual hardcoding.
  - **Acceptance Criteria**:
    - [ ] AC1: Implement `cma` library optimization loop over a predefined `Gene` dictionary.
    - [ ] AC2: Evaluation function runs on Nested WFO strictly.
  - **Estimation**: L (7 days)

### Epic 5: Debate Swarm & XAI
**Priority**: P2 (LOCKED)
**Goal**: Sinh báo cáo Explainable AI.

#### User Stories
- **US-501**: LLM Judge Implementation
  - **Story**: As an Operator, I want an LLM to explain the model's logic, so that I can trust the black-box AI.
  - **Acceptance Criteria**:
    - [ ] AC1: PydanticAI Agent ingests feature importance and outputs text.
    - [ ] AC2: Pydantic schema guarantees probability variables remain immutable.
  - **Estimation**: M (3 days)

### Epic 8: ClickHouse Data Infrastructure
**Priority**: P2 (CONDITIONAL)
**Goal**: Nâng cấp DB sang ClickHouse (nếu cần).

#### User Stories
- **US-801**: ClickHouse Benchmark
  - **Story**: As a Data Engineer, I want to benchmark ClickHouse against Parquet, so that we only migrate if performance increases > 5x.
  - **Estimation**: S (2 days)

### Epic 9: Cross-Stream Portfolio Optimizer
**Priority**: P2 (LOCKED)
**Goal**: Phân bổ vốn qua lại giữa các luồng.

#### User Stories
- **US-901**: Signal Amplifier
  - **Story**: As a CIO, I want to amplify signals when uncorrelated streams agree, so that capital is concentrated on high-probability bets.
  - **Estimation**: M (4 days)

### Epic 10: CIO Strategic Brain
**Priority**: P2 (LOCKED)
**Goal**: Agent ra quyết định chiến lược cấp cao.

#### User Stories
- **US-1001**: Strategy Dispatcher
  - **Story**: As a System Admin, I want an agent to issue RETRAIN/BENCH/TUNE commands based on audit logs, so that portfolio management is autonomous.
  - **Acceptance Criteria**:
    - [ ] AC1: Auto-execute BENCH and RETRAIN.
    - [ ] AC2: Require human approval for AMPLIFY commands.
  - **Estimation**: L (5 days)

---

## 8. Use Cases

## Use Case: UC-V5-01 - Tối ưu hóa tham số với CMA-ES (Epic 4)

### Actors
- Primary: Hệ thống (Evolutionary Gym)

### Preconditions
- Kết quả `epic0_validation_report.json` là `SIGNAL_DETECTED`.
- Hệ thống đã tích lũy đủ dữ liệu WFO.

### Main Flow
1. Gym khởi tạo quần thể `Gene` (kelly_fraction, gan_threshold...).
2. Với mỗi thế hệ (Generation):
   a. Lấy mẫu các cá thể tham số.
   b. Chạy backtest trên tập Validation (Nested WFO).
   c. Tính toán hàm mục tiêu (Fitness): Sharpe Ratio + Brier Penalty.
3. CMA-ES cập nhật ma trận hiệp phương sai và mean cho thế hệ mới.
4. Lặp lại đến khi hội tụ hoặc đạt `max_iter`.
5. Lưu bộ Gene vô địch vào `config/strategy_genes_champion.json`.

### Business Rules
- Hàm Fitness phải phạt nặng (Penalty) nếu Win Rate < 10% để tránh thuật toán đốt vốn quá nhanh.

---

## 9. Non-Functional Requirements

### 9.1 Performance (English)
- **NFR-P01**: CMA-ES generation iteration SHALL complete within 5 minutes.
- **NFR-P02**: LLM Judge response SHALL return within 15 seconds.

### 9.2 Usability & Governance (Vietnamese)
- **NFR-G01**: Mọi quyết định thay đổi trọng số phân bổ rủi ro (CIO AMPLIFY) bắt buộc phải có log duyệt của con người.

## 10. Integration Requirements
- **INT-V5-01**: Tích hợp OpenAI/Gemini API qua PydanticAI (Epic 5).
- **INT-V5-02**: Tích hợp ClickHouse Cloud (nếu Epic 8 chứng minh cần thiết).

## 11. Approval Sign-Off
- [x] Product Manager: Dinh So ABI - Date: 2026-07-02
- [ ] Tech Lead: Architect Agent - Date: [...]

## 12. Next Steps
- [ ] Ensure Epic 0 v2 is executed to unlock these epics.
- [ ] Run `/architect` to define class schemas for CMA-ES and LLM Judge.
