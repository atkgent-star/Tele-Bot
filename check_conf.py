from src.data.database import SessionLocal, ModelSignal
db = SessionLocal()
s = db.query(ModelSignal).filter(ModelSignal.date == '2026-07-01', ModelSignal.model_name == 'm1_top3').first()
print("m1_top3 confidence:", s.confidence_score)
s_m3 = db.query(ModelSignal).filter(ModelSignal.date == '2026-07-01', ModelSignal.model_name == 'm3_top3').first()
if s_m3:
    print("m3_top3 confidence:", s_m3.confidence_score)
else:
    print("m3_top3 not found")
