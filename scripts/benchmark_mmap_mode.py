#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Benchmark script đo lường hiệu năng load model với/không dùng mmap_mode (AC-S56-022 / FEAT-S56-007).
Benchmark script evaluating model loading performance with and without mmap_mode='r'.
"""

import os
import sys
import time
import json
import argparse
import logging
from pathlib import Path

# Setup logging / Cấu hình log
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("benchmark_mmap_mode")


def find_target_pkl_file(target_path: str = None) -> str:
    """
    Tìm file .pkl phù hợp để benchmark trong models_champion, models hoặc cache.
    Find suitable .pkl file for benchmark in models_champion, models or cache.
    """
    if target_path and os.path.exists(target_path):
        return target_path

    search_dirs = ["models_champion", "models", ".abi_cache/tmp", "cache"]
    candidate_files = []

    for d in search_dirs:
        if os.path.exists(d):
            for root, _, files in os.walk(d):
                for f in files:
                    if f.endswith(".pkl"):
                        full_path = os.path.join(root, f)
                        try:
                            size = os.path.getsize(full_path)
                            candidate_files.append((full_path, size))
                        except OSError:
                            continue

    if candidate_files:
        # Sort by size descending (chọn file lớn nhất để thấy rõ hiệu quả mmap)
        candidate_files.sort(key=lambda x: x[1], reverse=True)
        return candidate_files[0][0]

    return None


def create_dummy_bundle(dest_path: str, num_records: int = 20000):
    """
    Tạo dummy bundle dạng dict tương thích HierarchicalWrapper/joblib để benchmark.
    Create a dummy bundle compatible with HierarchicalWrapper/joblib for benchmarking.
    """
    import joblib
    import numpy as np

    logger.info(f"Tạo dummy bundle tại {dest_path} để benchmark...")
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    dummy_data = {
        "macro_model": np.random.randn(num_records, 64),
        "micro_models": {
            f"sub_{i}": np.random.randn(num_records // 4, 32)
            for i in range(4)
        },
        "stream_name": "benchmark_dummy",
    }
    joblib.dump(dummy_data, dest_path, compress=0)
    file_size_mb = os.path.getsize(dest_path) / (1024 * 1024)
    logger.info(f"Đã tạo dummy bundle ({file_size_mb:.2f} MB)")
    return dest_path


def run_load_benchmark(file_path: str, iterations: int = 3):
    """
    Đo thời gian load file qua joblib với mmap_mode=None và mmap_mode='r'.
    Measure load times using joblib with mmap_mode=None vs mmap_mode='r'.
    """
    import joblib
    import psutil

    process = psutil.Process(os.getpid())
    results = {
        "file_path": file_path,
        "file_size_mb": round(os.path.getsize(file_path) / (1024 * 1024), 2),
        "iterations": iterations,
        "standard_load_times_sec": [],
        "mmap_load_times_sec": [],
    }

    logger.info(f"Bắt đầu benchmark file: {file_path} ({results['file_size_mb']} MB)")

    # 1. Benchmark Standard Load (mmap_mode=None)
    for i in range(iterations):
        t0 = time.perf_counter()
        _obj = joblib.load(file_path, mmap_mode=None)
        t_elapsed = time.perf_counter() - t0
        results["standard_load_times_sec"].append(t_elapsed)
        del _obj

    # 2. Benchmark Memory Mapped Load (mmap_mode='r')
    for i in range(iterations):
        t0 = time.perf_counter()
        _obj = joblib.load(file_path, mmap_mode='r')
        t_elapsed = time.perf_counter() - t0
        results["mmap_load_times_sec"].append(t_elapsed)
        del _obj

    avg_std = sum(results["standard_load_times_sec"]) / iterations
    avg_mmap = sum(results["mmap_load_times_sec"]) / iterations

    results["avg_standard_sec"] = round(avg_std, 5)
    results["avg_mmap_sec"] = round(avg_mmap, 5)
    results["speedup_factor"] = round(avg_std / avg_mmap, 2) if avg_mmap > 0 else 0.0

    return results


def main():
    parser = argparse.ArgumentParser(description="Benchmark joblib mmap_mode load speed and memory.")
    parser.add_argument("--file", type=str, default=None, help="Đường dẫn file .pkl cụ thể")
    parser.add_argument("--dry-run", action="store_true", help="Chạy kiểm thử nhanh với dummy data")
    parser.add_argument("--iterations", type=int, default=3, help="Số lần lặp đo thời gian")
    parser.add_argument("--output", type=str, default="cache/benchmark_mmap_results.json", help="File JSON lưu kết quả")
    args = parser.parse_args()

    target_file = None
    is_temp_file = False

    if args.dry_run:
        logger.info("Chế độ DRY-RUN: Sử dụng dummy bundle tối thiểu")
        dummy_path = ".abi_cache/tmp/dryrun_benchmark_bundle.pkl"
        target_file = create_dummy_bundle(dummy_path, num_records=5000)
        is_temp_file = True
    else:
        target_file = find_target_pkl_file(args.file)
        if not target_file:
            logger.warning("Không tìm thấy file .pkl thực tế nào. Tự động sinh dummy bundle...")
            dummy_path = ".abi_cache/tmp/auto_benchmark_bundle.pkl"
            target_file = create_dummy_bundle(dummy_path, num_records=25000)
            is_temp_file = True

    try:
        benchmark_results = run_load_benchmark(target_file, iterations=args.iterations)

        # In bảng kết quả / Print summary table
        print("\n" + "=" * 60)
        print(" MMAP_MODE BENCHMARK RESULTS (AC-S56-022)")
        print("=" * 60)
        print(f" Target File       : {benchmark_results['file_path']}")
        print(f" File Size         : {benchmark_results['file_size_mb']} MB")
        print(f" Iterations        : {benchmark_results['iterations']}")
        print(f" Avg Standard Load : {benchmark_results['avg_standard_sec']:.5f} s")
        print(f" Avg mmap_mode='r' : {benchmark_results['avg_mmap_sec']:.5f} s")
        print(f" Speedup Factor    : {benchmark_results['speedup_factor']}x")
        print("=" * 60)

        # Lưu kết quả vào cache
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(benchmark_results, f, indent=2, ensure_ascii=False)
        logger.info(f"Đã lưu kết quả benchmark vào: {out_path}")

    finally:
        if is_temp_file and os.path.exists(target_file):
            try:
                os.remove(target_file)
                logger.info(f"Đã dọn dẹp file tạm: {target_file}")
            except OSError:
                pass


if __name__ == "__main__":
    main()
