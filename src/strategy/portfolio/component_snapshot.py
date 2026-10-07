# -*- coding: utf-8 -*-
"""
component_snapshot.py — Daily Component Snapshot Engine (Sprint 59 Task 59.2a)
==============================================================================
Lưu trữ và trích xuất ảnh chụp phân bổ xác suất (ranked gene-output) của từng
component champion theo từng ngày. Giải quyết triệt để mất mát xếp hạng Top-K
và phân mảnh cấu trúc giữa table_model_signals và portfolio replay.
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional
from pydantic import BaseModel, Field


class ComponentPrediction(BaseModel):
    """Một dự đoán số kèm xác suất sau khi qua bộ lọc Gene."""
    number: str
    proba: float = 0.0


class ComponentSnapshotRecord(BaseModel):
    """Thông tin ảnh chụp cho 1 model component trong ngày."""
    candidate_id: str
    stream: str
    mode: str = "LIVE"  # LIVE hoặc SHADOW
    bundle_hash: Optional[str] = None
    predictions: List[ComponentPrediction] = Field(default_factory=list)

    def get_top_k(self, k: int) -> List[str]:
        """Lấy K số đầu tiên sắp xếp theo proba giảm dần."""
        sorted_preds = sorted(self.predictions, key=lambda x: x.proba, reverse=True)
        return [p.number.zfill(2) for p in sorted_preds[:k]]


class DailyPortfolioSnapshot(BaseModel):
    """Toàn bộ ảnh chụp các components cho một ngày giao dịch."""
    date: str
    components: Dict[str, ComponentSnapshotRecord] = Field(default_factory=dict)

    def get_component_top_k(self, role: str, k: int) -> List[str]:
        """Trích xuất Top-K số của một component theo vai trò."""
        comp = self.components.get(role)
        if not comp:
            return []
        return comp.get_top_k(k)


class ComponentSnapshotStore:
    """Quản lý đọc/ghi snapshot xuống đĩa cứng (cache/portfolio/snapshots/)."""

    def __init__(self, base_dir: Optional[str] = None):
        if base_dir is None:
            self.base_dir = Path("cache/portfolio/snapshots")
        else:
            self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def get_snapshot_path(self, date_str: str) -> Path:
        return self.base_dir / f"{date_str}.json"

    def save(self, snapshot: DailyPortfolioSnapshot) -> Path:
        """Ghi snapshot xuống file JSON nguyên tử."""
        path = self.get_snapshot_path(snapshot.date)
        temp_path = path.with_suffix(".json.tmp")
        data = snapshot.model_dump()
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(temp_path, path)
        return path

    def load(self, date_str: str) -> Optional[DailyPortfolioSnapshot]:
        """Tải snapshot từ đĩa cứng nếu tồn tại."""
        path = self.get_snapshot_path(date_str)
        if not path.exists():
            return None
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return DailyPortfolioSnapshot.model_validate(data)
