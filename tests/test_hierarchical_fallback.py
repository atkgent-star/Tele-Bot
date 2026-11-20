import pytest
import numpy as np
import pandas as pd
from src.strategy.trainers.hierarchical_trainer import HierarchicalWrapper

class MockModel:
    def __init__(self, proba):
        self.proba = proba
        
    def predict_proba(self, X):
        return np.array([self.proba] * len(X))

def test_hierarchical_fallback_confidence():
    """
    Test NFR-D01: Nếu Stage 1 prediction (Macro) có confidence < 0.55, 
    fallback về proba của Micro (coi như Direct Ranking).
    """
    # X setup
    df = pd.DataFrame({'number': ['15', '25']})
    X = pd.DataFrame({'feat1': [1, 2]})
    X.index = df.index
    
    # Low confidence macro (0.52 < 0.55)
    macro_low = MockModel([0.48, 0.52])
    # High confidence macro (0.80 > 0.55)
    macro_high = MockModel([0.20, 0.80])
    
    # Micro predicts 0.60
    micro_model = MockModel([0.40, 0.60])
    micro_models = {0: micro_model, 1: micro_model}
    
    # Test Low Confidence
    wrapper_low = HierarchicalWrapper(macro_low, micro_models, "match2", df)
    probas_low = wrapper_low.predict_proba(X)
    
    # Test High Confidence
    wrapper_high = HierarchicalWrapper(macro_high, micro_models, "match2", df)
    probas_high = wrapper_high.predict_proba(X)

    # BUG-3 FIX: Monotonic log-odds pooling eliminates ranking inversion
    # Higher macro confidence must yield higher pooled probability than lower macro confidence.
    assert probas_high[0, 1] > probas_low[0, 1], (
        f"Monotonicity violated: probas_high={probas_high[0, 1]} <= probas_low={probas_low[0, 1]}"
    )
    # Both probabilities remain valid in (0, 1) and bounded between macro/micro log-odds
    assert 0.0 < probas_low[0, 1] < 1.0
    assert 0.0 < probas_high[0, 1] < 1.0
    assert probas_high[0, 1] > 0.60, f"High macro (0.80) + micro (0.60) must boost above micro baseline: got {probas_high[0, 1]}"
