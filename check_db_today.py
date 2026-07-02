from src.data.database import SessionLocal, ModelSignal
import json
db = SessionLocal()
signals = db.query(ModelSignal).filter(ModelSignal.date == '2026-07-02').all()
print(f"Total signals for 2026-07-02: {len(signals)}")
for s in signals:
    print(f"- {s.model_name}: {s.predicted_numbers} (Conf: {s.confidence_score:.3f})")
