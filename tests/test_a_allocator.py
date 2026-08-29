import sys
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
sys.path.insert(0, ".")
import numpy as np
from src.strategy.a_allocator import A_Allocator, TradingMode


def test_a_allocator_initialization():
    """Kiểm tra khởi tạo Facade A_Allocator 2.0."""
    allocator = A_Allocator(region="MB", bankroll_vnd=10_000_000.0)
    assert allocator.region == "MB"
    assert allocator.bankroll_vnd == 10_000_000.0
    assert hasattr(allocator, "matrix_engine")
    assert hasattr(allocator, "combinatorial_engine")
    assert hasattr(allocator, "leverage_policy")


def test_a_allocator_allocation_flow():
    """Kiểm tra luồng phân bổ vốn và xuất báo cáo Telegram."""
    allocator = A_Allocator(region="MB", bankroll_vnd=10_000_000.0)
    
    # Giả lập dự đoán từ các mô hình
    np.random.seed(42)
    mock_preds = {
        "m1": np.random.uniform(0.01, 0.25, 100),
        "m2": np.random.uniform(0.01, 0.25, 100),
        "m3": np.random.uniform(0.01, 0.25, 100),
        "m8": np.random.uniform(0.01, 0.25, 100),
    }
    # Tăng điểm một số ứng viên
    mock_preds["m1"][23] = 0.85
    mock_preds["m2"][23] = 0.80
    mock_preds["m3"][47] = 0.75

    result = allocator.allocate(
        model_predictions=mock_preds,
        date="2026-08-24",
        bankroll_vnd=10_000_000.0,
        regime_score=0.80
    )

    assert "targets" in result
    assert "stance" in result
    assert "total_portfolio_cost" in result
    assert result["total_portfolio_cost"] <= 10_000_000.0 * 0.15  # Trần 15% Max

    report = allocator.format_telegram_report(result)
    assert "A_ALLOCATOR 2.0" in report
    assert "Thị trường:" in report
    assert "MB" in report


if __name__ == "__main__":
    test_a_allocator_initialization()
    test_a_allocator_allocation_flow()
    print("✅ All A_Allocator tests passed.")
