import pickle
import numpy as np

with open('cache/models/m1_top3_latest.pkl', 'rb') as f:
    model = pickle.load(f)

print(type(model))
if hasattr(model, 'predict_proba'):
    dummy_X = np.zeros((1, model.n_features_in_))
    preds = model.predict_proba(dummy_X)
    print("predict_proba:", preds)
else:
    print("No predict_proba")
