import asyncio
import sys
from datetime import date
from pydantic_graph import Graph

# Fix UnicodeEncodeError for emojis on Windows terminal
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding='utf-8')

from src.pipeline.v5_state import InferenceState
from src.pipeline.v5_nodes import (
    FetchDataNode,
    ValidateDataNode,
    InferenceNode,
    StoreResultNode,
    AlertNode,
    Deps
)

# Define the Agentic Core Graph
agentic_graph = Graph(
    nodes=[
        FetchDataNode,
        ValidateDataNode,
        InferenceNode,
        StoreResultNode,
        AlertNode
    ]
)

async def run_pipeline_for_stream(target_date: date, stream_name: str) -> InferenceState:
    """
    Kích hoạt Agentic Graph cho một stream cụ thể.
    """
    print(f"\n🚀 [V5 Graph Runner] Khởi động pipeline cho {stream_name} ngày {target_date}...")
    
    initial_state = InferenceState(
        target_date=target_date,
        stream_name=stream_name
    )
    
    # Chạy graph từ FetchDataNode
    # await agentic_graph.run returns a GraphRunResult object
    run_result = await agentic_graph.run(
        FetchDataNode(),
        state=initial_state,
        deps=Deps()
    )
    final_state = run_result.state
    
    if final_state.is_valid:
        print(f"✅ [V5 Graph Runner] Pipeline hoàn tất thành công cho {stream_name}!")
    else:
        print(f"❌ [V5 Graph Runner] Pipeline THẤT BẠI cho {stream_name}. Errors: {final_state.validation_errors}")
        
    return final_state

def run_all_streams(target_date: date):
    """
    Entrypoint để chạy tất cả các streams.
    Sẽ thay thế hoàn toàn legacy ml_inference_runner.py.
    """
    streams = ["m1_match2", "m1_match3", "m1_top2", "m1_top3"]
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
