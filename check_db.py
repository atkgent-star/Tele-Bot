from src.data.database import SessionLocal, ModelSignal
from datetime import datetime

db = SessionLocal()
today = datetime.now().strftime('%Y-%m-%d')
signals = db.query(ModelSignal).filter(ModelSignal.date == today).all()
print("=== KET QUA SO BO ===")
for s in signals:
    if 'match2' in s.model_name or 'top2' in s.model_name or 'alloc' in s.model_name:
        print(f"{s.model_name}: {s.predicted_numbers}")
