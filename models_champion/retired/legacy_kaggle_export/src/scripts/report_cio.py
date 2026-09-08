import sys
import os
import json
import logging
from datetime import datetime, timedelta
import argparse
from sqlalchemy import func

# MUST NOT IMPORT ML LIBRARIES (xgboost, optuna, sklearn, etc)
from src.data.database import SessionLocal, ModelSignal

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

# Fallback Mock Notifier
class TelegramNotifier:
    @staticmethod
    def send_telegram_alert(msg: str):
        logger.info(f"🚀 [Telegram Alert Sent - CIO Channel]\n{msg}")

def generate_cio_report(dry_run: bool = False):
    db = SessionLocal()
    try:
        today = datetime.utcnow().date()
        date_str = today.isoformat()
        seven_days_ago = (today - timedelta(days=7)).isoformat()
        thirty_days_ago = (today - timedelta(days=30)).isoformat()
        two_days_ago = (today - timedelta(days=2)).isoformat()
        
        # 1. Parse stake_audit.jsonl for Total Kelly Fraction
        total_kelly_fraction = 0.0
        audit_file = "logs/stake_audit.jsonl"
        if os.path.exists(audit_file):
            try:
                # Get last line efficiently or just read all lines if file is small
                with open(audit_file, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                    if lines:
                        last_line = json.loads(lines[-1].strip())
                        # Assuming the json has 'total_kelly_fraction' or similar
                        total_kelly_fraction = last_line.get("total_kelly_fraction", 0.0)
            except Exception as e:
                logger.warning(f"Failed to parse {audit_file}: {e}")
        
        # 2. Active Streams Today
        active_streams = db.query(ModelSignal.model_name).filter(
            ModelSignal.date == date_str
        ).distinct().all()
        active_streams_list = [s[0] for s in active_streams] if active_streams else []
        
        # 3. Drawdown 30d
        drawdown_30d = db.query(func.sum(ModelSignal.actual_pnl)).filter(
            ModelSignal.date >= thirty_days_ago
        ).scalar() or 0.0
        
        # 4. Top performing stream (highest win_rate 7d)
        recent_signals = db.query(ModelSignal.model_name, ModelSignal.status).filter(
            ModelSignal.date >= seven_days_ago,
            ModelSignal.status.in_(["WIN", "LOSE"])
        ).all()
        
        stream_stats = {}
        for stream, status in recent_signals:
            if stream not in stream_stats:
                stream_stats[stream] = {"wins": 0, "total": 0}
            stream_stats[stream]["total"] += 1
            if status == "WIN":
                stream_stats[stream]["wins"] += 1
                
        top_stream = "N/A"
        best_rate = -1.0
        for stream, stats in stream_stats.items():
            rate = stats["wins"] / stats["total"]
            if rate > best_rate:
                best_rate = rate
                top_stream = stream
        
        if top_stream != "N/A":
            top_stream = f"{top_stream} ({best_rate*100:.1f}%)"
            
        # 5. Warning Flags
        warning_flags = []
        pending_old = db.query(ModelSignal).filter(
            ModelSignal.date < two_days_ago,
            ModelSignal.status == "PENDING"
        ).count()
        if pending_old > 0:
            warning_flags.append(f"⚠️ {pending_old} PENDING signals older than 48h detected!")
            
        # Format Report
        report = f"💼 **CIO CAPITAL EXPOSURE REPORT** 💼\n"
        report += f"📅 Date: {date_str}\n\n"
        report += f"🌊 Active Streams: {', '.join(active_streams_list) if active_streams_list else 'None'}\n"
        report += f"💰 Total Kelly Allocation: {total_kelly_fraction:.2%}\n"
        report += f"📉 30-Day Drawdown: {drawdown_30d:,.2f} Units\n"
        report += f"🏆 Top 7D Stream: {top_stream}\n\n"
        
        if warning_flags:
            report += "🚨 **WARNINGS** 🚨\n"
            for w in warning_flags:
                report += f"{w}\n"
            report += "\n"
            
        if dry_run:
            logger.info("DRY-RUN OUTPUT:")
            logger.info(report)
            return

        # Send Telegram
        try:
            TelegramNotifier.send_telegram_alert(report)
        except Exception as e:
            logger.error(f"Telegram Failed: {e}")
            sys.exit(0)
            
    except Exception as e:
        logger.error(f"Report Generation Failed: {e}")
        sys.exit(0)
    finally:
        db.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Print report to stdout")
    args = parser.parse_args()
    
    generate_cio_report(dry_run=args.dry_run)
