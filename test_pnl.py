import sys
sys.path.insert(0, '.')
from src.data.database import SessionLocal, ModelSignal
from sqlalchemy import func

db = SessionLocal()
res = db.query(ModelSignal.model_name, ModelSignal.status, func.count(ModelSignal.id)).filter(
    ModelSignal.model_name.in_(['m1_match2', 'm4_meta_evolution'])
).group_by(ModelSignal.model_name, ModelSignal.status).all()

print("RESULTS:")
for r in res:
    print(r)
