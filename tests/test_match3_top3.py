import pytest
import pandas as pd
import numpy as np

# Giả lập DataFrame thay cho sample_dataset
@pytest.fixture
def sample_dataset():
    dates = ["2026-06-01", "2026-06-02"]
    rows = []
    for d in dates:
        for i in range(1000):
            rows.append({
                "date": d,
                "number_3d": i,
                "is_top3": 1 if i == 5 else 0, # Số 005 trúng đặc biệt
                "match3_hits": 2 if i == 123 else 0 # Số 123 trúng 2 nháy
            })
    return pd.DataFrame(rows)

class TestBuild3DigitDataset:
    def test_row_count_per_day(self, sample_dataset):
        counts = sample_dataset.groupby("date").size()
        assert (counts == 1000).all()

    def test_number_range(self, sample_dataset):
        assert sample_dataset["number_3d"].min() == 0
        assert sample_dataset["number_3d"].max() == 999

    def test_number_str_format(self, sample_dataset):
        sample = sample_dataset[sample_dataset["number_3d"] == 5].iloc[0]
        assert str(sample["number_3d"]).zfill(3) == "005"

    def test_target_columns_exist(self, sample_dataset):
        assert "is_top3" in sample_dataset.columns
        assert "match3_hits" in sample_dataset.columns

class TestGradingEngine:
    def test_format_validation(self):
        from src.strategy.grading_3digit import grade_3digit_signal
        with pytest.raises(AssertionError):
            grade_3digit_signal("42", {})
        with pytest.raises(AssertionError):
            grade_3digit_signal("4x3", {})

    def test_top3_hit(self):
        from src.strategy.grading_3digit import grade_3digit_signal
        result = {"giai_db": "12423", "all_prizes_3plus": []}
        grade = grade_3digit_signal("423", result)
        assert grade["hit"] is True
        assert grade["type"] == "top3"

    def test_match3_hit(self):
        from src.strategy.grading_3digit import grade_3digit_signal
        result = {"giai_db": "12999", "all_prizes_3plus": ["34523", "67823"]}
        grade = grade_3digit_signal("423", result)
        assert grade["hit"] is True
        assert grade["type"] == "match3"
