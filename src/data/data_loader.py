"""
Data Loader Gateway (Sprint 53 - Task S53-6).
Export Single-Source-of-Truth Vault Cutoff và Partition Guarded Loader.
"""
from src.data.partition_loader import PartitionGuardedLoader, get_vault_cutoff_date, PartitionViolationError

__all__ = ["PartitionGuardedLoader", "get_vault_cutoff_date", "PartitionViolationError"]
