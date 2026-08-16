# Test Plan: V5 Agentic Core & Polars Cache Optimization

## 1. Mục tiêu Kiểm thử (Scope)
Kiểm tra tính đúng đắn và hiệu năng của các tính năng vừa phát triển trong **Epic 1 (Agentic Core)** và các tối ưu hóa caching mới (Polars Cache):
- `v5_graph_runner.py` và `v5_nodes.py`: Core logic điều phối agentic graph.
- `v5_state.py`: Quản lý trạng thái chia sẻ (Shared State) cho LangGraph.
- `feature_cache.py` (Polars Upgrade): Tính toàn vẹn dữ liệu khi chuyển đổi sang engine đọc/ghi Parquet bằng Polars (thay cho Pandas).

## 2. Tiêu chí Chấp nhận (Acceptance Criteria)
- **Tất cả các Test Case (102 tests) phải vượt qua 100%.**
- Caching data round-trip (ghi xong đọc lại) không được làm thay đổi cấu trúc, dtype, và không bị rò rỉ Null cho cả số liệu, chuỗi (Bazi styles), dates.
- V5 Nodes: `AlertNode` phải bắt được exception và nối tới được Webhook (Telegram).
- Không có lỗi `Temporal Leakage` (rò rỉ dữ liệu tương lai vào tập huấn luyện).

## 3. Các Lớp Kiểm thử (Test Layers)
| Layer | Thành phần | Mô tả |
|---|---|---|
| **L1: Unit Test** | `test_polars_cache.py` | Kiểm tra write_parquet_fast/read_parquet_fast bảo toàn dữ liệu. |
| **L2: Agentic State** | `test_v5_state.py` | Đảm bảo Pydantic schemas của State quản lý đúng kiểu dữ liệu. |
| **L3: Graph Control** | `test_v5_graph_runner.py` | Xác thực flow (Edge Transitions) của StateMachine. |
| **L4: Integration** | `tests/unit/` & `tests/` | Chạy bộ test hệ thống gồm cả AI/Macro/Divergence modules. |

## 4. Coverage Target
- Core Agentic & Cache Modules: `>90%`
- Pass Rate: `100%`

*File được tạo tự động bởi ABI QA-Engineer.*
