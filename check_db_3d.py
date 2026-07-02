from src.data.database import SessionLocal, ModelSignal

db = SessionLocal()
signals = db.query(ModelSignal).filter(ModelSignal.date == '2026-07-01').all()
for s in signals:
    if '3' in s.model_name:
        print(s.model_name, s.predicted_numbers)
