"""
Script: train_m3_match2_revival.py
Purpose: Huấn luyện WFO sạch rò rỉ và xuất Champion mới cho Module M3 Match2 (TASK-M3-16).
Đảm bảo sinh kèm _pca_encoder.pkl và sử dụng các đặc trưng M3/VLTK với trọng số x15.
"""
import os
import sys
import logging
import argparse

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("m3_match2_revival")


def main():
    parser = argparse.ArgumentParser(description="Train M3 Match2 Revival Champion")
    parser.add_argument("--loops", type=int, default=0, help="Số loop tối ưu (0 = extract-only từ DB có sẵn và retrain)")
    parser.add_argument("--budget", type=float, default=0, help="Thời gian tối đa (giây)")
    args = parser.parse_args()

    from src.strategy.trainers.trainer_match2 import Match2Trainer
    logger.info(f"Khởi tạo Match2Trainer(module_name='m3') với loops={args.loops}...")
    trainer = Match2Trainer(module_name="m3")
    trainer.run_infinite_loop(loops=args.loops, time_budget_seconds=args.budget)
    logger.info("Hoàn tất tiến trình train_m3_match2_revival.")


if __name__ == "__main__":
    main()

