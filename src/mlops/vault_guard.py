"""
vault_guard.py — Assertion runtime chặn mọi module Stage 2/3 vô tình chạm Vault.
Nền tảng bảo vệ chống rò rỉ dữ liệu The Vault (đóng C4).
"""
import pandas as pd
from datetime import date, datetime
from typing import Union, Sequence, Any


def assert_active_pool_only(
    dates: Union[pd.Series, Sequence[Any], Any],
    vault_cutoff_date: Union[date, str] = None,
    context: str = "",
) -> None:
    """
    Chặn cứng khi dữ liệu chạm vào Vault (date >= vault_cutoff_date).
    vault_cutoff_date mặc định load từ partition_manifest.json (nguồn sự thật duy nhất).
    """
    if vault_cutoff_date is None:
        try:
            from src.data.data_loader import get_vault_cutoff_date
            cutoff_val = get_vault_cutoff_date()
        except Exception:
            cutoff_val = "2026-04-18"  # Fallback default nếu manifest không load được
        vault_cutoff_date = cutoff_val

    # Normalize vault_cutoff_date to date object
    if isinstance(vault_cutoff_date, str):
        vault_cutoff_date = date.fromisoformat(vault_cutoff_date[:10])
    elif isinstance(vault_cutoff_date, datetime):
        vault_cutoff_date = vault_cutoff_date.date()

    if dates is None:
        return

    # Extract max date
    max_date = None
    if isinstance(dates, (pd.Series, pd.Index)):
        if len(dates) == 0:
            return
        max_date = dates.max()
    elif isinstance(dates, (list, tuple, set)):
        seq = list(dates)
        if not seq:
            return
        max_date = max(seq)
    else:
        max_date = dates

    if max_date is None or (isinstance(max_date, float) and pd.isna(max_date)):
        return

    # Normalize max_date to date object
    if hasattr(max_date, "date") and callable(getattr(max_date, "date")):
        max_date_obj = max_date.date()
    elif isinstance(max_date, datetime):
        max_date_obj = max_date.date()
    elif isinstance(max_date, date):
        max_date_obj = max_date
    elif isinstance(max_date, str):
        max_date_obj = date.fromisoformat(str(max_date)[:10])
    else:
        try:
            max_date_obj = pd.to_datetime(max_date).date()
        except Exception:
            return

    if max_date_obj >= vault_cutoff_date:
        raise ValueError(
            f"[VAULT BREACH] tại '{context}': "
            f"dữ liệu chạm tới {max_date_obj} >= vault_cutoff {vault_cutoff_date}. "
            f"Chỉ được dùng Active Pool. Kiểm tra caller và loại bỏ dữ liệu The Vault."
        )
