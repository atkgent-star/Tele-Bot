from __future__ import annotations
import logging
from dataclasses import dataclass, field
from datetime import date as Date
from typing import Optional, Union
from pydantic_graph import BaseNode, End, GraphRunContext

from src.pipeline.v5_state import InferenceState, FetchResult
from src.features.interaction_features import InteractionFeatureGenerator
from src.pipeline.anomaly_sentinel import AnomalySentinel
from src.data.clickhouse_adapter import ClickHouseAdapter
from src.data.feature_cache import FeatureCacheManager

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Dependency Container
# ---------------------------------------------------------------------------

@dataclass
class Deps:
    """
    Dependency Injection container cho Pydantic Graph.
    Truyền cấu hình runtime và side-channel data (df) giữa các Nodes.
    Không được dùng để thay thế InferenceState.
    """
    # Cấu hình Sentinel
    baseline_cols: int = 249

    # Side-channel: DataFrame sau khi được fetch (không serialize vào State)
    current_df: Optional[object] = field(default=None, repr=False)


# ---------------------------------------------------------------------------
# Nodes (định nghĩa theo thứ tự từ cuối → đầu để tránh forward reference)
# ---------------------------------------------------------------------------

class AlertNode(BaseNode[InferenceState, Deps, End]):
    """Node 5: Alert — Kết thúc pipeline với trạng thái FAILED."""
    async def run(self, ctx: GraphRunContext) -> End:
        state = ctx.state
        logger.warning(f"[AlertNode] Pipeline FAILED. Errors: {state.validation_errors}")
        state.is_valid = False
        return End(state)


class StoreResultNode(BaseNode[InferenceState, Deps, End]):
    """Node 4: Store Result — Persist kết quả inference vào DB."""
    async def run(self, ctx: GraphRunContext) -> End:
        state = ctx.state
        logger.info("[StoreResultNode] Đang lưu kết quả vào Database...")

        # [GAP-N4 FIXED] Gọi db_persistence.save_all_signals_to_db()
        try:
            from src.pipeline.db_persistence import save_all_signals_to_db

            # Chuyển đổi state sang format proba_dict mà db_persistence mong đợi
            # Format: { model_name: { number: probability } }
            proba_dict = {
                state.stream_name: {
                    num: state.confidence_scores.get(num, 0.0)
                    for num in state.predicted_numbers
                }
            }
            infer_date = state.target_date.strftime("%Y-%m-%d")

            save_all_signals_to_db(proba_dict, m3_allocation=None, infer_date=infer_date)
            logger.info("[StoreResultNode] Lưu thành công.")
        except Exception as e:
            # Không để lỗi DB làm crash pipeline — vẫn trả về state hợp lệ
            logger.error(f"[StoreResultNode] Lỗi khi lưu DB, bỏ qua: {e}")

        return End(state)


class InferenceNode(BaseNode[InferenceState, Deps, StoreResultNode]):
    """Node 3: Inference — Chạy ML suy luận thông qua SubagentContextManager."""
    async def run(self, ctx: GraphRunContext) -> StoreResultNode:
        state = ctx.state
        logger.info(f"[InferenceNode] Đang chạy suy luận cho stream={state.stream_name}...")

        # [GAP-N3 FIXED] Gọi SubagentContextManager (isolated process)
        try:
            from src.pipeline.subagent import SubagentContextManager
            manager = SubagentContextManager()
            config = {
                "stream_name": state.stream_name,
                "target_date": str(state.target_date),
                "region": state.region,
            }
            result = manager.run_with_isolation(config, timeout_sec=300)

            if result.get("status") == "success":
                data = result["data"]
                state.predicted_numbers = data.get("predicted_numbers", [])
                state.confidence_scores = data.get("confidence_scores", {})
            else:
                err = result.get("error", "Unknown subagent error")
                logger.error(f"[InferenceNode] Subagent trả về lỗi: {err}")
                state.validation_errors.append(f"Inference error: {err}")

            # Ghi lại OS telemetry
            state.subagent_pid = result.get("subagent_pid")
            state.subagent_exit_code = result.get("subagent_exit_code")

        except Exception as e:
            logger.error(f"[InferenceNode] Lỗi khi chạy SubagentContextManager: {e}")
            state.validation_errors.append(f"Subagent launch error: {e}")

        return StoreResultNode()


class ValidateDataNode(BaseNode[InferenceState, Deps, Union[InferenceNode, AlertNode]]):
    """Node 2: Validate & Enrich — Sentinel + Feature Interaction."""
    async def run(self, ctx: GraphRunContext) -> Union[InferenceNode, AlertNode]:
        state = ctx.state
        deps = ctx.deps
        logger.info("[ValidateDataNode] Đang kiểm tra dữ liệu...")

        # [BUG-N1 FIXED] Logic kiểm tra đúng (không double-negative)
        if not state.fetch_result or deps.current_df is None:
            state.validation_errors.append("Thiếu dữ liệu: fetch_result hoặc current_df rỗng.")
            return AlertNode()

        df = deps.current_df

        # Enrich Features
        try:
            generator = InteractionFeatureGenerator()
            df = generator.generate_interactions(df)
        except Exception as e:
            logger.warning(f"[ValidateDataNode] InteractionFeatureGenerator lỗi, bỏ qua: {e}")

        # [GAP-M2 FIXED] Sentinel dùng baseline từ Deps, không dùng len(df.columns)
        sentinel = AnomalySentinel(baseline_cols_count=deps.baseline_cols)

        if sentinel.detect_anomalies(df):
            logger.error("[ValidateDataNode] Sentinel phát hiện Anomaly — chặn Inference.")
            state.validation_errors.append("Data Anomaly Detected by Sentinel.")
            return AlertNode()

        state.is_valid = True
        return InferenceNode()


class FetchDataNode(BaseNode[InferenceState, Deps, ValidateDataNode]):
    """Node 1: Fetch Data — ClickHouse (primary) → Parquet (fallback)."""
    async def run(self, ctx: GraphRunContext) -> ValidateDataNode:
        state = ctx.state
        deps = ctx.deps
        logger.info(f"[FetchDataNode] stream={state.stream_name} date={state.target_date}")

        # [GAP-N2 FIXED] Dùng FeatureCacheManager.generate_cache_key() để tạo cache key nhất quán
        parquet_manager = FeatureCacheManager()
        date_str = state.target_date.strftime("%Y-%m-%d")
        cache_key = parquet_manager.generate_cache_key(
            start_date=date_str,
            end_date=date_str,
            region_code=state.region,
            mode=f"inference_{state.stream_name}",  # Phân biệt theo stream
        )

        df = None

        # 1. Thử ClickHouse trước (primary backend)
        # [GAP-N1 FIXED] Truyền stream_name và target_date để WHERE clause chính xác
        ch_adapter = ClickHouseAdapter(
            stream_name=state.stream_name,
            target_date=state.target_date,
        )
        df = ch_adapter.get_cache(cache_key)

        if df is not None:
            logger.info("[FetchDataNode] ClickHouse HIT.")

        # 2. Fallback về Parquet nếu ClickHouse fail
        if df is None or df.empty:
            logger.warning("[FetchDataNode] ClickHouse MISS — fallback Parquet.")
            df = parquet_manager.get_cache(cache_key)

        # 3. Xử lý kết quả (hoặc generate nếu thiếu)
        if df is None or df.empty:
            logger.warning("[FetchDataNode] Cả ClickHouse và Parquet đều MISS. Bắt đầu generate data (cold start)...")
            try:
                from src.strategy.feature_engineer import FeatureEngineer
                fe = FeatureEngineer()
                df = fe.build_dataset(region_code=state.region, mode="inference")
                
                if not df.empty:
                    # Save to Parquet cache for next time
                    parquet_manager.save_cache(
                        cache_key=cache_key,
                        df=df,
                        start_date=date_str,
                        end_date=date_str,
                        region_code=state.region,
                        mode=f"inference_{state.stream_name}"
                    )
                    logger.info("[FetchDataNode] Đã generate và lưu cache Parquet thành công.")
            except Exception as e:
                logger.error(f"[FetchDataNode] Lỗi khi tự động generate data: {e}")
        
        if df is not None and not df.empty:
            logger.info(f"[FetchDataNode] Fetch thành công. Shape: {df.shape}")
            state.fetch_result = FetchResult(
                infer_date=date_str,
                row_count=len(df),
                feature_columns=list(df.columns),
            )
            deps.current_df = df
        else:
            logger.error("[FetchDataNode] Không có dữ liệu từ cả ClickHouse lẫn Parquet, và cold start thất bại.")
            state.validation_errors.append("Không có dữ liệu: cả ClickHouse lẫn Parquet đều trống và không thể tự generate.")

        return ValidateDataNode()
