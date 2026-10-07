"""
CIO Confidence Advisor Engine (Sprint 47 v2.0 - Task S47-4)
Tự động phân tích OOS Audit Logs và xác định ngưỡng xác suất tối thiểu P_abs
cho từng stream bằng thuật toán Percentile Scan & Breakeven Auto-Inference.
"""

import json
import glob
import logging
import os
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)


class CIOConfidenceAdvisor:
    """
    CIO Agent tự động phân tích OOS audit logs và quyết định P_abs
    cho từng stream. Không fix cứng — học từ dữ liệu thực tế.
    """

    def __init__(self, cache_path: str = "cache/cio_confidence_thresholds.json"):
        self.cache_path = cache_path

    def _load_oos_trades(self, stream: str, lookback_months: int = 3) -> list:
        """Đọc toàn bộ trade đã allocated trong OOS audit log của stream."""
        patterns = [
            f"models_champion/*{stream}*_oos_audit.jsonl",
            f"models_champion/*_{stream}_*_oos_audit.jsonl",
        ]
        audit_files = []
        for p in patterns:
            audit_files.extend(glob.glob(p))
        audit_files = list(set(audit_files))

        if not audit_files:
            return []

        # Lùi lại lookback_months tháng
        cutoff_date = datetime.now() - timedelta(days=lookback_months * 30)
        cutoff_str = cutoff_date.strftime("%Y-%m-%d")

        trades = []
        is_combo_stream = "combo" in stream.lower() or "cb" in stream.lower()
        for f in audit_files:
            try:
                # ── PRODUCTION-SAFE GATE ──────────────────────────────────────
                # Chỉ đọc OOS từ model đã PASS audit (production_safe=True, status=PASS).
                # Nếu đọc từ model FAIL, p_abs sẽ bị tính sai → ngưỡng ảo cao → NO_TRADE.
                _audit_json = f.replace("_oos_audit.jsonl", "_audit.json")
                if os.path.exists(_audit_json):
                    try:
                        with open(_audit_json, "r", encoding="utf-8") as _af:
                            _audit_meta = json.load(_af)
                        _prod_safe = _audit_meta.get("production_safe", False)
                        _status = _audit_meta.get("status", "UNKNOWN")
                        if not _prod_safe or _status == "FAIL":
                            logger.warning(
                                f"[CIO-ADVISOR] Bỏ qua {Path(f).name}: "
                                f"model không production-safe (production_safe={_prod_safe}, status={_status}). "
                                f"Tránh nhiễm OOS data từ model lỗi vào calibration."
                            )
                            continue
                    except Exception as _ae:
                        logger.warning(f"[CIO-ADVISOR] Không đọc được audit json {_audit_json}: {_ae} — bỏ qua file OOS này.")
                        continue
                # ── END PRODUCTION-SAFE GATE ─────────────────────────────────
                lines = Path(f).read_text(encoding="utf-8").splitlines()
                # ── P1.2 STREAM-SPECIFIC VERSION GATE ─────────────────────────
                # Với Combo2: Bắt buộc AUDIT_HEADER settlement_version='ONCE_PER_DAY'.
                # Tuyệt đối loại bỏ file legacy không header khỏi hiệu chuẩn Combo2 mới.
                # Với Non-Combo (Match2, v.v.): Giữ contract tương ứng, không ép ONCE_PER_DAY.
                _has_any_header = any("_type" in ln for ln in lines)
                if is_combo_stream and not _has_any_header:
                    logger.warning(
                        f"[CIO-ADVISOR] Bỏ qua file {Path(f).name}: "
                        f"Combo2 bắt buộc có AUDIT_HEADER settlement_version='ONCE_PER_DAY' (loại bỏ legacy không header)."
                    )
                    continue

                _header_ok = False
                _file_trades = []
                for line in lines:
                    if not line.strip():
                        continue
                    t = json.loads(line)
                    if t.get("_type") == "AUDIT_HEADER":
                        if is_combo_stream:
                            _sv = t.get("settlement_version")
                            _sv_ok = (_sv == "ONCE_PER_DAY")
                            if not _sv_ok:
                                logger.warning(
                                    f"[CIO-ADVISOR] Bỏ qua file {Path(f).name}: "
                                    f"Combo2 settlement_version='{_sv}' (cần ONCE_PER_DAY) — audit cũ pre-retrain."
                                )
                                break  # Bỏ qua toàn bộ file này
                        _header_ok = True
                        continue

                    if is_combo_stream and not _header_ok:
                        continue

                    if not is_combo_stream and not _has_any_header:
                        # Non-combo legacy format without header
                        pass
                    elif not _header_ok:
                        continue

                    if t.get("allocated") and t.get("date", "") >= cutoff_str:
                        _file_trades.append(t)

                if _header_ok:
                    trades.extend(_file_trades)
                elif not is_combo_stream and not _has_any_header:
                    logger.info(f"[CIO-ADVISOR] File non-combo {Path(f).name} không có AUDIT_HEADER (legacy format) — đọc với cảnh báo")
                    trades.extend(_file_trades)
                # ── END VERSION GATE ──────────────────────────────────────────
            except Exception as e:
                logger.warning(f"[CIO-ADVISOR] Lỗi đọc file {f}: {e}")

        return trades

    def _infer_breakeven(self, trades: list) -> float:
        """
        Suy breakeven win-rate từ chính tỷ lệ payout/cost quan sát được
        trong data (dùng trade có hit=True để suy ra payout ratio thực tế).
        breakeven: win_rate * avg_win = (1-win_rate) * avg_loss
        → win_rate = avg_loss / (avg_win + avg_loss)
        """
        hit_trades = [t for t in trades if t.get("hit") and t.get("pnl", 0) > 0]
        miss_trades = [t for t in trades if not t.get("hit") and t.get("pnl", 0) < 0]
        if not hit_trades or not miss_trades:
            return 0.30  # Fallback thận trọng nếu không đủ dữ liệu suy luận

        avg_win = float(np.mean([t["pnl"] for t in hit_trades]))
        avg_loss = float(abs(np.mean([t["pnl"] for t in miss_trades])))
        if avg_win + avg_loss == 0:
            return 0.30
        return avg_loss / (avg_win + avg_loss)

    def compute_p_abs(
        self,
        stream: str,
        lookback_months: int = 3,
        breakeven_win_rate: float = None,
        min_sample_size: int = 30,
    ) -> dict:
        """
        Tìm P_abs thấp nhất mà tại đó win-rate của các trade có prob >= P_abs
        vẫn vượt breakeven_win_rate. Dùng percentile scan (đơn giản, ổn định
        hơn binary search vì hàm win-rate-theo-threshold không đơn điệu tuyệt đối).
        """
        trades = self._load_oos_trades(stream, lookback_months)

        if len(trades) < min_sample_size:
            return {
                "p_abs": 1.0,  # Chưa đủ dữ liệu → mặc định chặn (nhất quán Vấn đề 4)
                "method": "insufficient_sample_default_block",
                "n_trades": len(trades),
                "lookback_months": lookback_months,
            }

        if breakeven_win_rate is None:
            breakeven_win_rate = self._infer_breakeven(trades)

        probs = np.array([float(t.get("proba", t.get("prob", t.get("score", 0.0)))) for t in trades])
        hits = np.array([1 if t.get("hit") else 0 for t in trades])

        # Scan qua các percentile từ thấp đến cao (5% -> 95%), tìm điểm THẤP NHẤT
        # mà tại đó win-rate của {trade có prob >= ngưỡng} vượt breakeven.
        candidate_percentiles = np.arange(5, 100, 5)
        best_p_abs = 1.0  # Mặc định an toàn nếu không tìm được điểm nào đạt

        for pct in candidate_percentiles:
            threshold = float(np.percentile(probs, pct))
            mask = probs >= threshold
            if mask.sum() < max(5, min_sample_size // 3):
                continue  # Không đủ mẫu ở ngưỡng này để tin cậy
            win_rate_at_threshold = float(hits[mask].mean())
            if win_rate_at_threshold >= breakeven_win_rate:
                best_p_abs = round(threshold, 4)
                break  # Percentile scan từ thấp lên — điểm đầu tiên đạt là điểm THẤP NHẤT hợp lệ

        # S47-Hotfix: Áp sàn an toàn tối thiểu theo stream type, triệt tiêu lỗi p_abs = 0.0
        min_safe_floor = 0.20 if ("combo" in stream.lower() or "cb" in stream.lower()) else 0.05
        if best_p_abs < min_safe_floor:
            best_p_abs = min_safe_floor

        return {
            "p_abs": best_p_abs,
            "method": "oos_audit_win_rate_scan",
            "breakeven_win_rate_used": round(breakeven_win_rate, 4),
            "n_trades": len(trades),
            "lookback_months": lookback_months,
        }

    def run_full_advisory(self, streams: list = None) -> dict:
        """
        Chạy quy trình phân tích và cập nhật toàn bộ P_abs cho các stream.
        Lưu kết quả vào cache_path phục vụ model_inference.py.
        """
        if streams is None:
            # Tự động quét các stream có file audit
            audit_files = glob.glob("models_champion/*_oos_audit.jsonl")
            discovered_streams = set()
            for f in audit_files:
                basename = Path(f).stem.replace("_oos_audit", "")
                parts = basename.split("_")
                for i in range(len(parts) - 1):
                    if parts[i] in ["m1", "m2", "m3"]:
                        discovered_streams.add(f"{parts[i]}_{parts[i+1]}")
            streams = sorted(list(discovered_streams)) or ["m1_match2", "m2_match2", "m1_combo2", "m1_top2"]

        results = {}
        for stream in streams:
            result = self.compute_p_abs(stream)
            result["computed_at"] = datetime.now().isoformat()
            results[stream] = result

        Path(self.cache_path).parent.mkdir(parents=True, exist_ok=True)
        with open(self.cache_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

        logger.info(f"🏆 [CIO-ADVISOR] Đã hoàn tất phân tích P_abs cho {len(streams)} streams -> {self.cache_path}")
        return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    advisor = CIOConfidenceAdvisor()
    res = advisor.run_full_advisory()
    print(json.dumps(res, indent=2, ensure_ascii=False))
