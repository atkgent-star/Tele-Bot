# src/strategy/swarm_subchampion_extractor.py
"""
Swarm Sub-Champion Extractor (Sprint 50).
Tự động quét các cơ sở dữ liệu SQLite Optuna WFO, áp dụng thuật toán
Euclidean Parameter Diversity Clustering để chọn ra 500 Elite Sub-Champions
cho M8 Consensus và A_Allocator Meta-ML Evolution.
Tăng tốc toàn diện bằng Polars v1.43+ và nén ZSTD.
"""
from __future__ import annotations
import os
import json
import sqlite3
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

import numpy as np
import polars as pl

logger = logging.getLogger(__name__)

# Default paths
DEFAULT_MODELS_DIR = "models"
DEFAULT_OUTPUT_DIR = "cache"
REGISTRY_FILENAME = "swarm_subchampions_registry.json"
PREDICTIONS_PARQUET_FILENAME = "swarm_predictions.parquet"


def calculate_normalized_distance_matrix(params_list: List[Dict[str, float]]) -> np.ndarray:
    """
    Tính ma trận khoảng cách Euclidean chuẩn hóa [0, 1] giữa các bộ tham số.
    
    Args:
        params_list: Danh sách các dictionary tham số (ví dụ: [{'max_depth': 3, 'lr': 0.05}, ...])
        
    Returns:
        np.ndarray shape (N, N): Ma trận khoảng cách Euclidean chuẩn hóa.
    """
    if not params_list:
        return np.zeros((0, 0))
        
    n = len(params_list)
    if n == 1:
        return np.zeros((1, 1))

    # 1. Trích xuất danh sách tất cả các param keys chung
    all_keys = sorted(list({k for p in params_list for k in p.keys()}))
    
    # 2. Xây dựng ma trận tham số (N, P)
    param_matrix = np.zeros((n, len(all_keys)), dtype=np.float64)
    for i, p in enumerate(params_list):
        for j, k in enumerate(all_keys):
            param_matrix[i, j] = float(p.get(k, 0.0))
            
    # 3. Chuẩn hóa Min-Max từng feature về [0, 1]
    col_mins = param_matrix.min(axis=0)
    col_maxs = param_matrix.max(axis=0)
    ranges = col_maxs - col_mins
    # Tránh chia cho 0 nếu một tham số có giá trị hằng số
    ranges[ranges == 0.0] = 1.0
    
    normalized_matrix = (param_matrix - col_mins) / ranges
    
    # 4. Tính ma trận khoảng cách Euclidean (N, N)
    diff = normalized_matrix[:, np.newaxis, :] - normalized_matrix[np.newaxis, :, :]
    dist_matrix = np.sqrt(np.sum(diff ** 2, axis=-1))
    
    return dist_matrix


def euclidean_diversity_filter(
    candidates: List[Dict[str, Any]],
    top_k: int = 5
) -> List[Dict[str, Any]]:
    """
    Lọc lấy Top-K candidates có tính đa dạng tối đa trong không gian tham số
    bằng thuật toán Greedy Max-Min Diversity Selection.
    
    Args:
        candidates: Danh sách candidate trial dict có chứa 'params' và 'pnl'
        top_k: Số lượng candidate tối đa cần lấy
        
    Returns:
        List[Dict[str, Any]]: Danh sách Top-K candidates đa dạng nhất.
    """
    if not candidates:
        return []
        
    if len(candidates) <= top_k:
        # Nếu số lượng ít hơn hoặc bằng top_k, sắp xếp theo PnL giảm dần
        return sorted(candidates, key=lambda x: x.get("pnl", 0.0), reverse=True)
        
    # 1. Sắp xếp sơ bộ theo PnL giảm dần
    sorted_candidates = sorted(candidates, key=lambda x: x.get("pnl", 0.0), reverse=True)
    
    # 2. Candidate đầu tiên luôn là trial có PnL cao nhất (Best Fitness Anchor)
    selected_indices = [0]
    selected_candidates = [sorted_candidates[0]]
    
    # 3. Tính ma trận khoảng cách cho toàn bộ pool
    params_list = [c["params"] for c in sorted_candidates]
    dist_matrix = calculate_normalized_distance_matrix(params_list)
    
    # 4. Thuật toán Greedy Max-Min: Lần lượt chọn candidate có khoảng cách
    # tới tập đã chọn là lớn nhất (Max-Min Distance)
    remaining_indices = list(range(1, len(sorted_candidates)))
    
    while len(selected_indices) < top_k and remaining_indices:
        best_candidate_idx = -1
        max_min_dist = -1.0
        
        for cand_idx in remaining_indices:
            # Khoảng cách nhỏ nhất từ candidate hiện tại đến bất kỳ gene nào đã được chọn
            min_dist_to_selected = min(dist_matrix[cand_idx, sel_idx] for sel_idx in selected_indices)
            
            # Tie-breaking bằng PnL nếu min_dist bằng nhau
            if min_dist_to_selected > max_min_dist:
                max_min_dist = min_dist_to_selected
                best_candidate_idx = cand_idx
                
        if best_candidate_idx != -1:
            selected_indices.append(best_candidate_idx)
            selected_candidates.append(sorted_candidates[best_candidate_idx])
            remaining_indices.remove(best_candidate_idx)
        else:
            break
            
    return selected_candidates


class SwarmSubchampionExtractor:
    """
    Bộ trích xuất và quản lý 500 Elite Sub-Champions từ hệ thống Optuna WFO.
    Hỗ trợ Polars acceleration và chuẩn nén ZSTD cho Parquet.
    """
    
    def __init__(
        self,
        models_dir: str = DEFAULT_MODELS_DIR,
        output_dir: str = DEFAULT_OUTPUT_DIR,
        top_k_per_fold: int = 5,
        min_pnl: float = 0.0
    ):
        self.models_dir = Path(models_dir)
        self.output_dir = Path(output_dir)
        self.top_k_per_fold = top_k_per_fold
        self.min_pnl = min_pnl
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
    def scan_all_databases(self) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
        """
        Quét song song tất cả các SQLite DB trong thư mục models_dir.
        
        Returns:
            Dict: {stream_name: {fold_name: [trial_dict, ...]}}
        """
        results: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}
        
        if not self.models_dir.exists():
            logger.warning(f"[SWARM EXTRACTOR] Models dir not found: {self.models_dir}")
            return results
            
        db_files = list(self.models_dir.glob("optuna_wfo_*.db"))
        logger.info(f"[SWARM EXTRACTOR] Found {len(db_files)} Optuna SQLite databases in {self.models_dir}")
        
        for db_file in db_files:
            stream_name = self._parse_stream_name_from_db(db_file.name)
            if not stream_name:
                continue
                
            stream_folds = self._extract_subchampions_from_db(db_file, stream_name)
            if stream_folds:
                results[stream_name] = stream_folds
                
        return results
        
    def _parse_stream_name_from_db(self, filename: str) -> Optional[str]:
        """Trích xuất stream_name từ tên file optuna_wfo_{stream_name}.db"""
        name = filename.replace(".db", "")
        if name.startswith("optuna_wfo_"):
            return name[len("optuna_wfo_"):]
        return None
        
    def _extract_subchampions_from_db(
        self,
        db_path: Path,
        stream_name: str
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Đọc và trích xuất sub-champions từ 1 SQLite DB bằng Polars / SQLite connector.
        """
        folds_result: Dict[str, List[Dict[str, Any]]] = {}
        
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        except Exception as e:
            logger.warning(f"[SWARM EXTRACTOR] Cannot open DB {db_path}: {e}")
            return folds_result
            
        try:
            # 1. Đọc danh sách studies (mỗi study là 1 fold)
            studies_df = pl.read_database(
                query="SELECT study_id, study_name FROM studies",
                connection=conn
            )
            
            for row in studies_df.iter_rows(named=True):
                study_id = row["study_id"]
                study_name = row["study_name"]
                fold_key = self._parse_fold_key(study_name)
                
                # 2. Đọc trials hoàn thành có PnL >= min_pnl
                trials_query = f"""
                    SELECT t.trial_id, t.number, tv.value as pnl
                    FROM trials t
                    JOIN trial_values tv ON t.trial_id = tv.trial_id
                    WHERE t.study_id = {study_id}
                      AND t.state = 'COMPLETE'
                      AND tv.value >= {self.min_pnl}
                    ORDER BY tv.value DESC
                """
                trials_df = pl.read_database(query=trials_query, connection=conn)
                
                if trials_df.is_empty():
                    continue
                    
                trial_ids = trials_df["trial_id"].to_list()
                trial_ids_str = ",".join(map(str, trial_ids))
                
                # 3. Đọc params cho các trials này
                params_query = f"""
                    SELECT trial_id, param_name, param_value
                    FROM trial_params
                    WHERE trial_id IN ({trial_ids_str})
                """
                params_df = pl.read_database(query=params_query, connection=conn)
                
                # 4. Đọc user attributes (metrics như sharpe, win_rate nếu có)
                attrs_query = f"""
                    SELECT trial_id, key, value_json
                    FROM trial_user_attributes
                    WHERE trial_id IN ({trial_ids_str})
                """
                attrs_df = pl.read_database(query=attrs_query, connection=conn)
                
                # 5. Ghép dữ liệu thành candidates
                candidates = self._build_candidate_objects(
                    trials_df, params_df, attrs_df, stream_name, fold_key
                )
                
                # 6. Áp dụng Euclidean Diversity Filtering để chọn Top K
                selected = euclidean_diversity_filter(candidates, top_k=self.top_k_per_fold)
                if selected:
                    folds_result[fold_key] = selected
                    
        except Exception as e:
            logger.error(f"[SWARM EXTRACTOR] Error processing DB {db_path}: {e}")
        finally:
            conn.close()
            
        return folds_result
        
    def _parse_fold_key(self, study_name: str) -> str:
        """Trích xuất fold_id/fold_key từ study_name."""
        if "fold" in study_name.lower():
            parts = study_name.lower().split("fold")
            return f"fold{parts[-1]}"
        return study_name
        
    def _build_candidate_objects(
        self,
        trials_df: pl.DataFrame,
        params_df: pl.DataFrame,
        attrs_df: pl.DataFrame,
        stream_name: str,
        fold_key: str
    ) -> List[Dict[str, Any]]:
        """Gom nhóm Polars DataFrames thành danh sách Candidate Objects."""
        candidates = []
        
        # Nhóm params theo trial_id
        params_by_trial: Dict[int, Dict[str, float]] = {}
        for row in params_df.iter_rows(named=True):
            tid = row["trial_id"]
            if tid not in params_by_trial:
                params_by_trial[tid] = {}
            params_by_trial[tid][row["param_name"]] = float(row["param_value"])
            
        # Nhóm attrs theo trial_id
        attrs_by_trial: Dict[int, Dict[str, Any]] = {}
        for row in attrs_df.iter_rows(named=True):
            tid = row["trial_id"]
            if tid not in attrs_by_trial:
                attrs_by_trial[tid] = {}
            try:
                attrs_by_trial[tid][row["key"]] = json.loads(row["value_json"])
            except:
                attrs_by_trial[tid][row["key"]] = row["value_json"]
                
        for row in trials_df.iter_rows(named=True):
            tid = row["trial_id"]
            cand = {
                "trial_id": tid,
                "trial_number": row["number"],
                "stream_name": stream_name,
                "fold": fold_key,
                "pnl": float(row["pnl"]),
                "params": params_by_trial.get(tid, {}),
                "metrics": attrs_by_trial.get(tid, {}),
            }
            candidates.append(cand)
            
        return candidates

    def extract_and_save(self) -> Dict[str, Any]:
        """
        Quét tất cả DBs, lọc Top Sub-Champions, và lưu registry JSON + Parquet table.
        
        Returns:
            Dict: Summary registry metadata
        """
        raw_results = self.scan_all_databases()
        
        all_agents = []
        stream_counts: Dict[str, int] = {}
        
        agent_counter = 1
        for stream_name, folds in raw_results.items():
            stream_counts[stream_name] = 0
            for fold_name, trials in folds.items():
                for trial in trials:
                    agent_id = f"subchamp_{stream_name}_{fold_name}_g{agent_counter:04d}"
                    agent_record = {
                        "agent_id": agent_id,
                        "stream_name": stream_name,
                        "fold": fold_name,
                        "trial_id": trial["trial_id"],
                        "pnl": trial["pnl"],
                        "params": trial["params"],
                        "metrics": trial["metrics"],
                    }
                    all_agents.append(agent_record)
                    agent_counter += 1
                    stream_counts[stream_name] += 1
                    
        registry_data = {
            "schema_version": "v1.0_swarm_subchampions",
            "total_agents": len(all_agents),
            "stream_counts": stream_counts,
            "agents": all_agents,
        }
        
        # 1. Ghi Registry JSON
        registry_path = self.output_dir / REGISTRY_FILENAME
        with open(registry_path, "w", encoding="utf-8") as f:
            json.dump(registry_data, f, indent=2, ensure_ascii=False)
            
        logger.info(
            f"[SWARM EXTRACTOR] Extracted {len(all_agents)} Elite Sub-Champions "
            f"across {len(stream_counts)} streams. Saved to {registry_path}"
        )

        # 2. Ghi Swarm Predictions Parquet Table (Sprint 50 Polars ZSTD)
        parquet_path = self.output_dir / PREDICTIONS_PARQUET_FILENAME
        parquet_records = []
        for a in all_agents:
            parquet_records.append({
                "agent_id": str(a["agent_id"]),
                "stream_name": str(a["stream_name"]),
                "fold": str(a["fold"]),
                "trial_id": int(a["trial_id"]),
                "pnl": float(a["pnl"]),
                "params_json": json.dumps(a["params"]),
                "metrics_json": json.dumps(a["metrics"]),
            })

        if parquet_records:
            pl_df = pl.DataFrame(parquet_records)
            pl_df.write_parquet(parquet_path, compression="zstd")
            logger.info(f"[SWARM EXTRACTOR] Saved {len(parquet_records)} records to {parquet_path} (ZSTD)")
        else:
            empty_schema = {
                "agent_id": pl.Utf8,
                "stream_name": pl.Utf8,
                "fold": pl.Utf8,
                "trial_id": pl.Int64,
                "pnl": pl.Float64,
                "params_json": pl.Utf8,
                "metrics_json": pl.Utf8,
            }
            pl.DataFrame(schema=empty_schema).write_parquet(parquet_path, compression="zstd")
        
        return registry_data


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    extractor = SwarmSubchampionExtractor()
    summary = extractor.extract_and_save()
    logger.info(f"[DONE] Extracted {summary['total_agents']} Sub-Champions across {len(summary['stream_counts'])} streams.")
