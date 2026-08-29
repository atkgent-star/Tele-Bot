"""
MAP-Elites Grid Archive cho DinhSo Champion Management.
Vá toàn diện 100%:
  - H1 FIX: archive_type = "grid" (không phải CVT), n_cells = 5^3 = 125
  - C2 FIX: atomic_write + file_lock từ state_utils
  - H2 FIX: age-aware discount (miễn giảm cho Elite < 14 ngày)
  - C1 FIX: feature_mask_hash là hash 8 ký tự, không phải float pca_ev_ratio
"""
import numpy as np
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
import logging
from typing import Tuple, Dict, Any, Union

from src.mlops.state_utils import atomic_write, file_lock, load_json_safe

logger = logging.getLogger(__name__)

MAP_ELITES_CONFIG = {
    "archive_type": "grid",   # H1 FIX: Grid Archive 3D thực sự
    "n_bins": 5,
    "n_cells": 125,            # H1 FIX: = 5^3, dùng trong get_coverage()
    "discount_alpha": 0.95,
    "elite_replacement_policy": "improvement_only",
}

ARCHIVE_PATH = Path("cache/map_elites_archive.json")


@dataclass
class BehavioralDescriptor:
    trade_frequency: float   # lệnh/ngày [0, 10]
    max_drawdown: float      # Max DD % [0, 0.5]
    temporal_corr: float     # corr với pool [0, 1]


@dataclass
class EliteEntry:
    champion_hash: str
    stream: str
    dsr: float
    pnl_vault: float
    behavioral_descriptor: BehavioralDescriptor
    feature_mask_hash: str   # C1 FIX: hash 8 ký tự, KHÔNG phải pca_ev_ratio
    promoted_at: str
    discount_weight: float = 1.0


class MapElitesArchive:
    """
    Lưu trữ Elite Champions theo Behavioral Niche (Grid 3D 125 ô).
    An toàn concurrency đa tiến trình nhờ state_utils (C2 FIX).
    """

    def __init__(self, archive_path: Union[Path, str] = ARCHIVE_PATH):
        self.archive_path = Path(archive_path)
        self.lock_path = self.archive_path.with_suffix(".lock")
        self.n_bins = MAP_ELITES_CONFIG["n_bins"]
        self.n_cells = MAP_ELITES_CONFIG["n_cells"]
        self.cells: Dict[int, EliteEntry] = {}
        self._load()

    def _load(self) -> None:
        data = load_json_safe(str(self.archive_path), {})
        self.cells = {}
        for cell_id_str, entry_dict in data.get("cells", {}).items():
            try:
                bd_dict = entry_dict.pop("behavioral_descriptor", {})
                bd = BehavioralDescriptor(**bd_dict)
                self.cells[int(cell_id_str)] = EliteEntry(behavioral_descriptor=bd, **entry_dict)
            except Exception as _e:
                logger.warning(f"[MAP-Elites] Bỏ qua entry lỗi: {_e}")

    def _save(self) -> None:
        """C2 FIX: atomic_write từ state_utils, không json.dump trực tiếp."""
        data = {
            "cells": {
                str(cid): {
                    **{k: v for k, v in asdict(e).items() if k != "behavioral_descriptor"},
                    "behavioral_descriptor": asdict(e.behavioral_descriptor),
                }
                for cid, e in self.cells.items()
            },
            "config": MAP_ELITES_CONFIG,
            "last_updated": datetime.now().isoformat(),
        }
        atomic_write(str(self.archive_path), data)

    def _compute_cell_id(self, bd: BehavioralDescriptor) -> int:
        """H1 FIX: Grid 3D thực sự — cell_id max = 4*25+4*5+4 = 124, đúng n_cells=125."""
        freq_bin = min(int(bd.trade_frequency / 2.0), self.n_bins - 1)
        freq_bin = max(0, freq_bin)

        dd_bin = min(int(bd.max_drawdown / 0.1), self.n_bins - 1)
        dd_bin = max(0, dd_bin)

        corr_bin = min(int(bd.temporal_corr / 0.2), self.n_bins - 1)
        corr_bin = max(0, corr_bin)

        return int(freq_bin * (self.n_bins ** 2) + dd_bin * self.n_bins + corr_bin)

    def try_add(self, candidate: EliteEntry) -> Tuple[bool, str]:
        """C2 FIX: file_lock bao quanh toàn bộ read-modify-write."""
        with file_lock(str(self.lock_path)):
            self._load()  # re-load sau khi acquire lock để lấy state mới nhất
            cell_id = self._compute_cell_id(candidate.behavioral_descriptor)
            if cell_id not in self.cells:
                self.cells[cell_id] = candidate
                self._save()
                return True, f"new_niche_discovered (cell={cell_id})"
            existing = self.cells[cell_id]
            if candidate.dsr > existing.dsr:
                self.cells[cell_id] = candidate
                self._save()
                return True, f"improvement_in_niche (cell={cell_id}, delta_dsr={candidate.dsr - existing.dsr:.4f})"
            return False, f"niche_occupied (cell={cell_id}, incumbent_dsr={existing.dsr:.4f})"

    def apply_regime_discount(self, regime_shift_detected: bool) -> None:
        """H2 FIX: Age-aware decay — Elite mới (< 14 ngày) gần như miễn phạt."""
        if not regime_shift_detected:
            return
        now = datetime.now()
        decay = MAP_ELITES_CONFIG["discount_alpha"]
        with file_lock(str(self.lock_path)):
            self._load()
            for elite in self.cells.values():
                try:
                    age_days = (now - datetime.fromisoformat(elite.promoted_at)).days
                except (ValueError, TypeError):
                    age_days = 90
                # Elite < 14 ngày: gần như không bị phạt; Elite > 90 ngày: phạt full
                age_factor = min(max(age_days - 14, 0) / 76.0, 1.0)
                elite.discount_weight *= (1 - (1 - decay) * age_factor)
            self._save()

    def get_coverage(self) -> float:
        """H1 FIX: chia cho n_cells=125, nhất quán với thực tế grid 5^3."""
        return len(self.cells) / self.n_cells

    def get_qd_score(self) -> float:
        if not self.cells:
            return 0.0
        return float(np.mean([e.dsr * e.discount_weight for e in self.cells.values()]))

    def get_empty_niches_count(self) -> int:
        return self.n_cells - len(self.cells)

    def as_dataframe(self):
        import pandas as pd
        if not self.cells:
            return pd.DataFrame()
        rows = []
        for cid, e in self.cells.items():
            rows.append({
                "cell_id": cid,
                "champion_hash": e.champion_hash,
                "stream": e.stream,
                "dsr": e.dsr,
                "pnl_vault": e.pnl_vault,
                "trade_frequency": e.behavioral_descriptor.trade_frequency,
                "max_drawdown": e.behavioral_descriptor.max_drawdown,
                "temporal_corr": e.behavioral_descriptor.temporal_corr,
                "feature_mask_hash": e.feature_mask_hash,
                "discount_weight": e.discount_weight,
                "promoted_at": e.promoted_at,
            })
        return pd.DataFrame(rows)
