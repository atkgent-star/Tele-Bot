import pytest
import numpy as np
from src.strategy.a_allocator import A_Allocator

def test_a_allocator_initialization():
    allocator = A_Allocator(n_splits=3)
    assert allocator.n_splits == 3
    assert isinstance(allocator.allocator_models, dict)

def test_a_allocator_training_and_allocation():
    allocator = A_Allocator(n_splits=2)
    stream_name = "test_stream"
    
    # Mock data (OOF predictions for 3 models, length 15 to trigger IsotonicRegression fallback or skip)
    # We use random probabilities
    np.random.seed(42)
    oof_m1 = np.random.rand(20)
    oof_m2 = np.random.rand(20)
    oof_m3 = np.random.rand(20)
    
    # y_true (binary labels)
    y_true = np.random.randint(0, 2, 20)
    
    # This should internally call B2 Calibrator (fallback mode if DB not available)
    # and fit the XGBClassifier
    allocator.train_allocator(stream_name, oof_m1, oof_m2, oof_m3, y_true)
    
    assert stream_name in allocator.allocator_models
    
    # Test allocate_capital
    p_m1 = {"12": 0.8, "34": 0.2}
    p_m2 = {"12": 0.7, "56": 0.9}
    p_m3 = {"34": 0.6, "78": 0.1}
    
    final_allocation = allocator.allocate_capital(stream_name, p_m1, p_m2, p_m3)
    
    assert isinstance(final_allocation, dict)
    assert len(final_allocation) <= 3
    for num, prob in final_allocation.items():
        assert isinstance(num, str)
        assert 0.0 <= prob <= 1.0

if __name__ == "__main__":
    test_a_allocator_initialization()
    test_a_allocator_training_and_allocation()
    print("✅ All A_Allocator tests passed.")
