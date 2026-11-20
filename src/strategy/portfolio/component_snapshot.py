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


def save_daily_component_snapshot(
    infer_date: str,
    proba_dict: Optional[Dict[str, Dict[str, float]]] = None,
    db_path: str = "dinhso.db",
    snapshot_dir: Optional[str] = None
) -> Path:
    """
    Tự động xây dựng và lưu DailyPortfolioSnapshot từ proba_dict và table_model_signals.
    Đảm bảo Portfolio Allocator luôn có snapshot chuẩn xác thay vì fallback sang SQL.
    """
    import sqlite3

    components: Dict[str, ComponentSnapshotRecord] = {}

    # 1. Thêm components từ proba_dict nếu có
    if proba_dict:
        for model_name, probas in proba_dict.items():
            if not isinstance(probas, dict):
                continue
            preds = [
                ComponentPrediction(number=str(num).zfill(2), proba=float(p))
                for num, p in probas.items()
                if isinstance(p, (int, float))
            ]
            if preds:
                components[model_name] = ComponentSnapshotRecord(
                    candidate_id=model_name,
                    stream=model_name,
                    mode="LIVE",
                    predictions=preds
                )

    # 2. Bổ sung từ table_model_signals cho các model chưa có trong components (hoặc combo models)
    db_file = Path(db_path)
    if db_file.exists():
        try:
            conn = sqlite3.connect(f"file:{db_file.as_posix()}?mode=ro", uri=True)
            rows = conn.execute(
                "SELECT model_name, predicted_numbers, confidence_score FROM table_model_signals WHERE date = ? ORDER BY id ASC",
                (infer_date,)
            ).fetchall()
            conn.close()

            # Group rows by model_name
            db_models: Dict[str, List[Tuple[str, float]]] = {}
            for m_name, pred_json, conf in rows:
                if not pred_json:
                    continue
                try:
                    raw = json.loads(pred_json)
                    nums = []
                    if isinstance(raw, list):
                        for item in raw:
                            if isinstance(item, dict) and "numbers" in item:
                                nums.extend([str(n).zfill(2) for n in item["numbers"]])
                            elif not isinstance(item, dict):
                                nums.extend([str(item).zfill(2)])
                    for n in nums:
                        if m_name not in db_models:
                            db_models[m_name] = []
                        db_models[m_name].append((n, float(conf or 0.0)))
                except Exception:
                    continue

            for m_name, num_scores in db_models.items():
                # Nếu model chưa có trong components hoặc là combo stream
                if m_name not in components or "combo" in m_name:
                    # Giữ proba cao nhất cho mỗi số và bảo toàn thứ tự xuất hiện
                    best_scores: Dict[str, float] = {}
                    for num, sc in num_scores:
                        if num not in best_scores or sc > best_scores[num]:
                            best_scores[num] = sc
                    preds = [
                        ComponentPrediction(number=num, proba=sc)
                        for num, sc in best_scores.items()
                    ]
                    if preds:
                        components[m_name] = ComponentSnapshotRecord(
                            candidate_id=m_name,
                            stream=m_name,
                            mode="LIVE",
                            predictions=preds
                        )
        except Exception:
            pass

    snapshot = DailyPortfolioSnapshot(date=infer_date, components=components)
    store = ComponentSnapshotStore(base_dir=snapshot_dir)
    return store.save(snapshot)

