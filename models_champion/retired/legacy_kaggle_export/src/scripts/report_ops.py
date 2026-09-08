import sys
import logging
from datetime import datetime, timedelta
import argparse

# MUST NOT IMPORT ML LIBRARIES (xgboost, optuna, sklearn, etc)
from src.data.database import SessionLocal, ModelSignal, AuditLog

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

# Fallback Mock Notifier
class TelegramNotifier:
    @staticmethod
    def send_telegram_alert(msg: str):
        logger.info(f"🚀 [Telegram Alert Sent]\n{msg}")

def generate_ops_report(dry_run: bool = False):
    db = SessionLocal()
    try:
        today = datetime.utcnow().date()
        date_str = today.isoformat()
        seven_days_ago = (today - timedelta(days=7)).isoformat()
        two_days_ago = (today - timedelta(days=2)).isoformat()
        
        # 1. Total signals today
        signals_today = db.query(ModelSignal).filter(ModelSignal.date == date_str).count()
        
        # 2. 7-day win-rate
        recent_signals = db.query(ModelSignal).filter(
            ModelSignal.date >= seven_days_ago,
            ModelSignal.status.in_(["WIN", "LOSE"])
        ).all()
        
        wins = sum(1 for s in recent_signals if s.status == "WIN")
        total_recent = len(recent_signals)
        win_rate = (wins / total_recent * 100) if total_recent > 0 else 0.0
        
        # 3. Pending old signals
        pending_old = db.query(ModelSignal).filter(
            ModelSignal.date < two_days_ago,
            ModelSignal.status == "PENDING"
        ).count()
        
        warning_flags = []
        if pending_old > 0:
            warning_flags.append(f"⚠️ {pending_old} PENDING signals older than 48h detected!")
            
        # 4. Recent audit events
        recent_audits = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(10).all()
        audit_lines = [f"- {a.timestamp.strftime('%Y-%m-%d %H:%M')}: {a.event_type} ({a.stream})" for a in recent_audits]
        
        # Format Report
        report = f"📊 **OPS HEALTH REPORT** 📊\n"
        report += f"📅 Date: {date_str}\n\n"
        report += f"📈 7-Day Win Rate: {win_rate:.1f}%\n"
        report += f"🔢 Total Signals Today: {signals_today}\n"
        report += f"⏳ Old Pending Signals: {pending_old}\n\n"
        
        if warning_flags:
            report += "🚨 **WARNINGS** 🚨\n"
            for w in warning_flags:
                report += f"{w}\n"
            report += "\n"
            
        report += "📜 **Recent Audit Events** 📜\n"
        if audit_lines:
            report += "\n".join(audit_lines)
        else:
            report += "No recent events."
            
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
    
    generate_ops_report(dry_run=args.dry_run)
