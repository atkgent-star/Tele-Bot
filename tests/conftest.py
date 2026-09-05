"""
tests/conftest.py — Global test fixtures and environment configuration.
"""
import os
import sys

_real_mkdir = os.mkdir

def _safe_mkdir(path, mode=0o777, *args, **kwargs):
    """
    On Windows Python 3.13 with C-extensions (XGBoost/OpenMP), calling os.mkdir
    with a WindowsPath object and mode=0o700 (448) triggers a fatal access violation
    in the CRT / Windows API layer during pytest's tmpdir/tmp_path initialization.
    Normalizing the path to str and mode to 0o777 (which Windows NTFS ignores anyway)
    prevents this access violation completely.
    """
    return _real_mkdir(str(path), 0o777, *args, **kwargs)

os.mkdir = _safe_mkdir
