import os
import sys
import subprocess
import logging
import shutil
import requests
from datetime import datetime
import json
from src.notifications.telegram_notifier import send_telegram_alert

logger = logging.getLogger("DinhSo-Orchestrator")

# Trạng thái In-memory của Pipeline
PIPELINE_STATUS = {
    "current_stage": "idle",
    "progress_pct": 0,
    "last_pnl_report": None,
    "last_run_time": None
}


def check_disk_space():
    """Disk Guard: Từ chối chạy nếu dung lượng trống < 2GB"""
    import os
    total, used, free = shutil.disk_usage(os.path.abspath(os.sep))
    free_gb = free // (2**30)
    if free_gb < 2:
        msg = f"Ổ cứng chỉ còn {free_gb}GB trống! Hủy bỏ Pipeline để tránh Data Corruption."
        send_telegram_alert(msg)
        raise Exception(msg)
    return free_gb

def run_subprocess(cmd: str, stage_name: str, process_tracker=None):
    """Chạy lệnh đồng bộ (Sequential) và kiểm tra lỗi, hỗ trợ theo dõi tiến trình để Stop"""
    logger.info(f"▶️ Bắt đầu {stage_name}: {cmd}")
    PIPELINE_STATUS["current_stage"] = stage_name
    
    try:
        # Sử dụng Popen để có thể expose PID ra ngoài cho cơ chế Stop
        p = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        if process_tracker is not None:
            process_tracker.append(p)
            
        stdout, stderr = p.communicate()
        
        if process_tracker is not None and p in process_tracker:
            process_tracker.remove(p)
            
        # Kiểm tra xem có bị user kill không
        if PIPELINE_STATUS.get("current_stage") == "idle":
            logger.warning(f"⚠️ Tiến trình {stage_name} đã bị ép dừng bởi User.")
            return stdout
            
        if p.returncode != 0:
            raise subprocess.CalledProcessError(p.returncode, cmd, output=stdout, stderr=stderr)
            
        logger.info(f"✅ Hoàn tất {stage_name}.")
        return stdout
    except subprocess.CalledProcessError as e:
        # Exit code 3 là tín hiệu B3 HARD STOP (không phải lỗi thật) — không gửi Telegram lỗi
        if e.returncode == 3:
            raise
        error_msg = f"❌ LỖI tại {stage_name}!\nCommand: {cmd}\nExit Code: {e.returncode}\nLý do: {e.stderr[-500:]}"
        logger.error(error_msg)
        send_telegram_alert(error_msg)
        raise

def run_full_pipeline(mode: str = "daily", process_tracker=None):
    """
    Kịch bản 5 Bước SOP chạy tuần tự (Sequential)
    Chống cháy RAM và chống SQLite Database Lock
    """
    if PIPELINE_STATUS["current_stage"] != "idle":
        logger.warning("Pipeline đang bận, từ chối chạy đè (Race Condition Protection).")
        return
        
    try:
        # 1. Disk Guard
        free_gb = check_disk_space()
        logger.info(f"Disk check passed: {free_gb}GB free.")
        
        PIPELINE_STATUS["progress_pct"] = 0
        output = None
        
        # BƯỚC 1: DATA INGESTION
        run_subprocess(f'"{sys.executable}" -m src.scripts.bulk_scrape --days 7 --region ALL', "scraping_lottery", process_tracker)
        PIPELINE_STATUS["progress_pct"] = 20
        
        run_subprocess(f'"{sys.executable}" -m src.scripts.astro_aggregator --days 7', "scraping_astro", process_tracker)
        PIPELINE_STATUS["progress_pct"] = 40
        
        if PIPELINE_STATUS.get("current_stage") != "idle":
            # BƯỚC 1.5: VLTK SETTLEMENT UPDATER (BUG-FIX 62-B1 & 62-B2)
            # Đối soát tín hiệu VLTK với kết quả quay thưởng trước khi xuất Parquet
            run_subprocess(f'"{sys.executable}" -m src.scripts.settle_vltk_signals --days 30', "settle_vltk_signals", process_tracker)
            # BƯỚC 1.6: DAILY VLTK GENERATOR (M3 AUTOREGRESSIVE)
            # Tự động sinh tín hiệu M3 từ Giải Đặc Biệt T-1 cho 5 Base Engines
            run_subprocess(f'"{sys.executable}" -m src.scripts.generate_daily_vltk --days 7 --region MB', "generate_daily_vltk", process_tracker)
            PIPELINE_STATUS["progress_pct"] = 55

            run_subprocess(f'"{sys.executable}" -m src.scripts.export_to_parquet', "export_to_parquet", process_tracker)
            PIPELINE_STATUS["progress_pct"] = 60
            # BƯỚC 2.5 (F3-01): Đã gỡ script cache M3 legacy vì BaseStreamTrainer/WFO dùng FeatureEngineer V2
            PIPELINE_STATUS["progress_pct"] = 65

        if PIPELINE_STATUS.get("current_stage") != "idle":
            # BƯỚC 3: HOLDOUT VALIDATOR (chỉ chạy nếu có model trong models/ để validate)
            import glob as _glob
            _legacy_models = _glob.glob("models/xgb_ensemble_v2_win_*.json") + \
                             _glob.glob("models/MB_xgb_vip_ensemble*.json") + \
                             _glob.glob("models/MB_xgb_ensemble_v2_win_*.json")
            if _legacy_models:
                run_subprocess(f'"{sys.executable}" -m src.strategy.holdout_validator --region MB --top 150', "holdout_validation", process_tracker)
            else:
                logger.info("⏭️  [HOLDOUT SKIP] models/ rỗng — không có model Legacy cần validate. Bỏ qua để tiết kiệm RAM.")
            PIPELINE_STATUS["progress_pct"] = 75

        if PIPELINE_STATUS.get("current_stage") != "idle":
            # BƯỚC 4.0: Bỏ qua daily_top_k_updater đã deprecate (giữ nguyên Champion qua Vault/Audit Gate)
            # (Skip deprecated daily_top_k_updater so daily pipeline proceeds safely to Step 5 inference)
            logger.info("⏭️  [DAILY UPDATE SKIP] Bỏ qua daily_top_k_updater (DEPRECATED_LEGACY_UPDATER=True — giữ nguyên Champion).")
            PIPELINE_STATUS["progress_pct"] = 80

        if PIPELINE_STATUS.get("current_stage") != "idle":
            # BƯỚC 4.5: Train A_Allocator (Vanguard WFO PolicyGene V2)
            run_subprocess(f'"{sys.executable}" -m src.strategy.trainers.trainer_a_allocator --stream unified_v2 --loops 50', "a_allocator_train", process_tracker)
            PIPELINE_STATUS["progress_pct"] = 85

        if PIPELINE_STATUS.get("current_stage") != "idle":
            # BƯỚC 4.7: Sinh Holdout Report 5 năm → cập nhật /api/leaderboard (Chạy hàng ngày để update HTML và Dashboard)
            run_subprocess(f'"{sys.executable}" -m src.scripts.report_mlops_v2_top10', "holdout_report", process_tracker)
            run_subprocess(f'"{sys.executable}" -m src.scripts.generate_html_report', "generate_html", process_tracker)
            
            # BƯỚC 4.72: Daily Champion Auditor (REC-02 / W4-05)
            run_subprocess(f'"{sys.executable}" -m src.pipeline.daily_champion_auditor --daily', "daily_champion_auditor", process_tracker)
            PIPELINE_STATUS["progress_pct"] = 90
            
        if PIPELINE_STATUS.get("current_stage") != "idle":
            # BƯỚC 4.75: Cập nhật Regime Stats Cache (16-D Market Regime Vectors)
            # BUG-FIX 62-B3: Đảm bảo cache/regime_stats_12d_MB.parquet luôn có dữ liệu mới nhất
            run_subprocess(f'"{sys.executable}" -m src.scripts.build_regime_stats_cache', "build_regime_stats_cache", process_tracker)

            # BƯỚC 4.8: B1 Regime Radar (Phân tích bối cảnh vĩ mô HMM)
            run_subprocess(f'"{sys.executable}" -m src.scripts.run_b1_radar', "b1_regime_radar", process_tracker)
            
            # BƯỚC 4.9: B3 Circuit Breaker (Cầu dao tổng)
            try:
                run_subprocess(f'"{sys.executable}" -m src.scripts.run_b3_circuit_breaker', "b3_circuit_breaker", process_tracker)
            except subprocess.CalledProcessError as e:
                if e.returncode == 3:
                    logger.warning("🛑 Pipeline đã bị ngắt tự động bởi B3 Circuit Breaker. Hủy bỏ Inference.")
                    PIPELINE_STATUS["current_stage"] = "idle"
                    return
                else:
                    raise
            
            # BƯỚC 5: INFERENCE VÀ CHỐT PNL
            output = run_subprocess(f'"{sys.executable}" -m src.scripts.ml_inference_runner', "inference", process_tracker)
            PIPELINE_STATUS["progress_pct"] = 95

            # BƯỚC 5.5: LIVE VS BACKTEST DIVERGENCE MONITOR (Sprint 53 - Task S53-10)
            try:
                run_subprocess(f'"{sys.executable}" -m src.scripts.live_backtest_divergence_monitor', "divergence_monitor", process_tracker)
            except Exception as _div_err:
                logger.warning(f"Divergence Monitor gặp sự cố (không chặn pipeline): {_div_err}")
            
        if PIPELINE_STATUS.get("current_stage") != "idle":
            # BƯỚC 6: CLEANUP TRASH MODELS (Chỉ dọn rác sau khi đã sinh báo cáo HTML)
            run_subprocess(f'"{sys.executable}" scripts/cleanup_models.py', "cleanup_trash", process_tracker)
            PIPELINE_STATUS["progress_pct"] = 100
        
        # Bóc tách báo cáo từ output (Optional)
        if output:
            lines = output.split('\n')
            report = "\n".join(lines[-15:])
            PIPELINE_STATUS["last_pnl_report"] = report
            
            # Tích hợp bắn Telegram khi Inference chạy xong
            if "[RAM GUARD]" in output:
                logger.warning(f"⚠️ [RAM GUARD] Inference bị tạm hoãn do bộ nhớ khả dụng thấp. Đã có cảnh báo tự động từ runner.")
            else:
                send_telegram_alert(f"✅ PIPELINE HOÀN TẤT ({mode.upper()})\n\n<pre>{report}</pre>")
                logger.info("🎉 HOÀN TẤT TOÀN BỘ PIPELINE")
        
    except Exception as e:
        logger.error(f"Pipeline sụp đổ: {e}")
    finally:
        # Luôn luôn trả hệ thống về idle để cho phép chạy lại lần sau (Tự động phục hồi sau lỗi)
        PIPELINE_STATUS["current_stage"] = "idle"
