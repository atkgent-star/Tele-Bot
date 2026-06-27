import json
from src.data.database import SessionLocal, ModelSignal
from src.strategy.grading_engine import get_actual_lo_results

db = SessionLocal()
s = db.query(ModelSignal).filter(ModelSignal.id == 28).first()
print("raw:", repr(s.predicted_numbers))
preds = json.loads(s.predicted_numbers)
print("loads:", repr(preds))
if not isinstance(preds, list):
    preds = [str(preds)]

actuals = get_actual_lo_results(db, s.date, "MB")
hits = [p for p in preds if p in actuals]
print("hits:", hits)
actual_str = ", ".join(actuals[:10]) + ("..." if len(actuals)>10 else "") if actuals else "Chưa có KQXS"
print("actual_str:", actual_str)
