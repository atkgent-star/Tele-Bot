import asyncio
import sys
import logging
from datetime import date
from pydantic_graph import End, GraphRunContext

# Fix UnicodeEncodeError for emojis on Windows terminal
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

from src.pipeline.v5_state import InferenceState
from src.pipeline.v5_nodes import (
    FetchDataNode,
    RegimeReadNode,
    ValidateDataNode,
    InferenceNode,
    VectorAmplifyNode,
    StoreResultNode,
    AlertNode,
    Deps
)

logger = logging.getLogger(__name__)


async def run_pipeline_for_stream(target_date: date, stream_name: str) -> InferenceState:
    """
    Kích hoạt Agentic Graph (Sprint 52 - 7 Nodes) cho một stream cụ thể.
    """
    print(f"\n🚀 [V5 Graph Runner] Khởi động pipeline cho {stream_name} ngày {target_date}...")
    
    initial_state = InferenceState(
        target_date=target_date,
        stream_name=stream_name
    )
    deps = Deps()
    ctx = GraphRunContext(state=initial_state, deps=deps)
    
    current_node = FetchDataNode()
    while not isinstance(current_node, End) and current_node is not None:
        try:
            current_node = await current_node.run(ctx)
        except Exception as e:
            logger.error(f"[V5 Graph] Lỗi tại {current_node}: {e}")
            initial_state.validation_errors.append(str(e))
            initial_state.is_valid = False
            break
    
    if initial_state.is_valid:
        print(f"✅ [V5 Graph Runner] Pipeline hoàn tất thành công cho {stream_name} (Regime: {initial_state.regime_label})!")
    else:
        print(f"❌ [V5 Graph Runner] Pipeline THẤT BẠI cho {stream_name}. Errors: {initial_state.validation_errors}")
        
    return initial_state


def run_all_streams(target_date: date):
    """
    Entrypoint để chạy tất cả các active streams.
    Match3 đã được cách ly khỏi danh sách trade hàng ngày theo quy định Sprint 52.
    """
    streams = ["m1_match2", "m1_top2", "m1_top3"]
    results = {}
    
    for stream in streams:
        final_state = asyncio.run(run_pipeline_for_stream(target_date, stream))
        results[stream] = final_state.is_valid
        
    print("\n📊 [V5 Graph Runner] TỔNG KẾT:")
    for stream, success in results.items():
        status = "✅ SUCCESS" if success else "❌ FAILED"
        print(f" - {stream}: {status}")


if __name__ == "__main__":
    import datetime
    today = datetime.date.today()
    run_all_streams(today)
