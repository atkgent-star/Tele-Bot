from pydantic import BaseModel, Field
from typing import List, Dict, Optional
from datetime import date

class FetchResult(BaseModel):
    """
    Ánh xạ chính xác 6 giá trị trả về từ feature_building.build_inference_features().
    Không lưu DataFrame trực tiếp — lưu infer_date và để Subagent tự load lại.
    """
    infer_date: str = Field(description="Ngày suy luận, format YYYY-MM-DD")
    row_count: int = Field(default=0, description="Số dòng trong feature matrix")
    row_count_3d: int = Field(default=0, description="Số dòng trong 3D feature matrix")
    feature_columns: List[str] = Field(default_factory=list, description="Tên các cột feature")
    feature_columns_3d: List[str] = Field(default_factory=list, description="Tên các cột 3D feature")
    has_3d_data: bool = Field(default=False, description="True nếu df_infer_3d không rỗng")

class InferenceState(BaseModel):
    """State Machine Contract — dữ liệu luân chuyển giữa tất cả các Node."""

    # --- Phase 0: Identity ---
    target_date: date
    stream_name: str  # e.g. "match2", "top2", "cb2"
    region: str = "MB"

    # --- Phase 1: Fetch ---
    fetch_result: Optional[FetchResult] = None

    # --- Phase 2: Validation ---
    is_valid: bool = False
    validation_errors: List[str] = Field(default_factory=list)

    # --- Phase 3: Inference ---
    predicted_numbers: List[str] = Field(
        default_factory=list,
        description="Top N predicted numbers, e.g. ['07', '42', '13']"
    )
    confidence_scores: Dict[str, float] = Field(
        default_factory=dict,
        description="Mapping number -> probability, e.g. {'07': 0.23}"
    )

    # --- Phase 4: OS Telemetry ---
    ram_usage_mb: Optional[float] = None
    subagent_pid: Optional[int] = None
    subagent_exit_code: Optional[int] = None  # Phát hiện Zombie Process

    # --- Phase 5: Living Intelligence Regime (Sprint 52) ---
    regime_label: Optional[str] = Field(default="NORMAL_REGIME", description="Chế độ thị trường: NOISE, NORMAL, CLUSTERING")
    recommended_mode: Optional[str] = Field(default="BALANCED", description="Chế độ giao dịch đề xuất: DEFENSIVE, BALANCED, SNIPER_OVERDRIVE")
    expert_weights: Dict[str, float] = Field(default_factory=dict, description="Trọng số Bayes động cho các mô hình AI")
    pca_cluster_leaders: List[str] = Field(default_factory=list, description="Top số dẫn dắt Alpha Cluster")
    cosine_top_pairs_cb2: List[List[str]] = Field(default_factory=list, description="Top cặp ghép Combo tối ưu qua Cosine Similarity")
