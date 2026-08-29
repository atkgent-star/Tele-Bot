from __future__ import annotations
import os
import json
import logging
import numpy as np
from dataclasses import dataclass, field
from datetime import date as Date
from typing import Optional, Union
from pydantic_graph import BaseNode, End, GraphRunContext

from src.pipeline.v5_state import InferenceState, FetchResult
from src.features.interaction_features import InteractionFeatureGenerator
from src.pipeline.anomaly_sentinel import AnomalySentinel
from src.data.clickhouse_adapter import ClickHouseAdapter
from src.data.feature_cache import FeatureCacheManager
from src.strategy.vector_gene_encoder import amplify_scores_with_vector_affinity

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
    
    # Side-channel: Tensor matrix trong ngày cho Vector Amplifier
    tensor_matrix: Optional[np.ndarray] = field(default=None, repr=False)


# ---------------------------------------------------------------------------
# Nodes (định nghĩa theo thứ tự từ cuối → đầu để tránh forward reference)
# ---------------------------------------------------------------------------

class AlertNode(BaseNode[InferenceState, Deps, End]):
    """Node 6: Alert — Kết thúc pipeline với trạng thái FAILED."""
    async def run(self, ctx: GraphRunContext) -> End:
        state = ctx.state
        logger.warning(f"[AlertNode] Pipeline FAILED. Errors: {state.validation_errors}")
        state.is_valid = False
        return End(state)


class StoreResultNode(BaseNode[InferenceState, Deps, End]):
    """Node 5: Store Result — Persist kết quả inference vào DB."""
    async def run(self, ctx: GraphRunContext) -> End:
        state = ctx.state
        logger.info("[StoreResultNode] Đang lưu kết quả vào Database...")

        # Gọi db_persistence.save_all_signals_to_db()
        try:
            from src.pipeline.db_persistence import save_all_signals_to_db

            # Chuyển đổi state sang format proba_dict mà db_persistence mong đợi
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
            logger.error(f"[StoreResultNode] Lỗi khi lưu DB, bỏ qua: {e}")

        return End(state)


class VectorAmplifyNode(BaseNode[InferenceState, Deps, StoreResultNode]):
    """
    Node 4 (Sprint 52 NEW): Vector Amplify — Khuếch đại điểm số bằng Cosine Affinity 
    và điều chỉnh theo Chế độ Thị trường (Regime State).
    """
    async def run(self, ctx: GraphRunContext) -> StoreResultNode:
        state = ctx.state
        deps = ctx.deps
        logger.info(f"[VectorAmplifyNode] Đang tối ưu điểm số theo Regime ({state.regime_label})...")

        if state.confidence_scores:
            try:
                tensor_mat = deps.tensor_matrix
                if tensor_mat is None:
                    # Thử đọc ma trận npy từ cache
                    past_matrix_path = "cache/last_swarm_matrix.npy"
                    if os.path.exists(past_matrix_path):
                        tensor_mat = np.load(past_matrix_path)

                amplified = amplify_scores_with_vector_affinity(
                    raw_scores=state.confidence_scores,
                    tensor_matrix=tensor_mat,
                    top_k_leaders=state.pca_cluster_leaders,
                    regime_label=state.regime_label or "NORMAL_REGIME"
                )

                state.confidence_scores = amplified
                # Re-sort predicted numbers theo điểm số mới
                sorted_preds = sorted(amplified.items(), key=lambda x: x[1], reverse=True)
                top_k = len(state.predicted_numbers) if state.predicted_numbers else 10
                state.predicted_numbers = [k for k, v in sorted_preds[:top_k]]

                logger.info(f"[VectorAmplifyNode] Đã khuếch đại điểm số thành công cho {len(amplified)} ứng viên.")
            except Exception as e:
                logger.warning(f"[VectorAmplifyNode] Lỗi khuếch đại vector, giữ nguyên điểm gốc: {e}")

        return StoreResultNode()


class InferenceNode(BaseNode[InferenceState, Deps, VectorAmplifyNode]):
    """Node 3: Inference — Chạy ML suy luận thông qua SubagentContextManager."""
    async def run(self, ctx: GraphRunContext) -> VectorAmplifyNode:
        state = ctx.state
        logger.info(f"[InferenceNode] Đang chạy suy luận cho stream={state.stream_name}...")

        # Gọi SubagentContextManager (isolated process)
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

        return VectorAmplifyNode()


class ValidateDataNode(BaseNode[InferenceState, Deps, Union[InferenceNode, AlertNode]]):
    """Node 2: Validate & Enrich — Sentinel + Feature Interaction."""
    async def run(self, ctx: GraphRunContext) -> Union[InferenceNode, AlertNode]:
        state = ctx.state
        deps = ctx.deps
        logger.info("[ValidateDataNode] Đang kiểm tra dữ liệu...")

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

        sentinel = AnomalySentinel(baseline_cols_count=deps.baseline_cols)

        if sentinel.detect_anomalies(df):
            logger.error("[ValidateDataNode] Sentinel phát hiện Anomaly — chặn Inference.")
            state.validation_errors.append("Data Anomaly Detected by Sentinel.")
            return AlertNode()

        state.is_valid = True
        return InferenceNode()


class RegimeReadNode(BaseNode[InferenceState, Deps, ValidateDataNode]):
    """
    Node 1 (Sprint 52 NEW): Regime Read — Đọc file cache/regime_state_YYYYMMDD.json 
    để nạp ngữ cảnh thị trường cho ngày giao dịch.
    """
    async def run(self, ctx: GraphRunContext) -> ValidateDataNode:
        state = ctx.state
        logger.info(f"[RegimeReadNode] Đang nạp trạng thái thị trường ngày {state.target_date}...")

        date_str = state.target_date.strftime("%Y%m%d")
        regime_file = f"cache/regime_state_{date_str}.json"
        latest_file = "cache/regime_state_latest.json"

        target_file = regime_file if os.path.exists(regime_file) else (latest_file if os.path.exists(latest_file) else None)

        if target_file:
            try:
                with open(target_file, "r", encoding="utf-8") as f:
                    data = json.load(f)

                state.regime_label = data.get("regime_label", "NORMAL_REGIME")
                state.recommended_mode = data.get("recommended_mode", "BALANCED")
                state.expert_weights = data.get("expert_weights", {})
                state.pca_cluster_leaders = data.get("pca_cluster_leaders", [])
                state.cosine_top_pairs_cb2 = data.get("cosine_top_pairs_cb2", [])

                logger.info(
                    f"[RegimeReadNode] Nạp thành công Regime: {state.regime_label}, "
                    f"Mode: {state.recommended_mode}, Leaders: {state.pca_cluster_leaders}"
                )
            except Exception as e:
                logger.warning(f"[RegimeReadNode] Lỗi đọc {target_file}, dùng giá trị mặc định: {e}")
        else:
            logger.info("[RegimeReadNode] Chưa có file regime_state, sử dụng chế độ BALANCED mặc định.")

        return ValidateDataNode()


class FetchDataNode(BaseNode[InferenceState, Deps, RegimeReadNode]):
    """Node 0: Fetch Data — ClickHouse (primary) → Parquet (fallback)."""
    async def run(self, ctx: GraphRunContext) -> RegimeReadNode:
        state = ctx.state
        deps = ctx.deps
        logger.info(f"[FetchDataNode] stream={state.stream_name} date={state.target_date}")

        parquet_manager = FeatureCacheManager()
        date_str = state.target_date.strftime("%Y-%m-%d")
        cache_key = parquet_manager.generate_cache_key(
            start_date=date_str,
            end_date=date_str,
            region_code=state.region,
            mode=f"inference_{state.stream_name}",
        )

        df = None

        # 1. Thử ClickHouse trước (primary backend)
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

        return RegimeReadNode()
