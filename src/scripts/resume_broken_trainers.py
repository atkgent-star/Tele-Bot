import sys
import os
import glob
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

import json
from src.strategy.trainers.trainer_match2 import Match2Trainer
from src.strategy.trainers.trainer_match3 import TrainerMatch3
from src.strategy.trainers.trainer_top2 import Top2Trainer
from src.strategy.trainers.trainer_top3 import TrainerTop3
from src.strategy.trainers.trainer_m8_consensus import TrainerM8Consensus

def main():
    print("🚀 Bắt đầu Force-Resume các model bị đứt gãy...")
    try:
        with open("autotrain_config.json", "r", encoding="utf-8") as f:
            config = json.load(f)
        active_models = config.get("models", [])
    except Exception as e:
        print(f"Lỗi đọc config: {e}")
        return

    for model_id in active_models:
        print(f"\n{'='*50}\n🔍 Đang kiểm tra & Resume model: {model_id}\n{'='*50}")
        parts = model_id.split("_")
        module_name = parts[0]
        stream_name = parts[1]

        trainer = None
        if stream_name == "match2":
            trainer = Match2Trainer(module_name=module_name)
        elif stream_name == "match3":
            trainer = TrainerMatch3(module_name=module_name)
        elif stream_name == "top2":
            trainer = Top2Trainer(module_name=module_name)
        elif stream_name == "top3":
            trainer = TrainerTop3(module_name=module_name)
        elif "m8" in model_id:
            trainer = TrainerM8Consensus()
        
        if trainer is None:
            print(f"Bỏ qua {model_id} (chưa hỗ trợ Resume Force)")
            continue

        # Gọi run_infinite_loop với budget=0 (Không bị Time-Slicer cắt ngang)
        print(f"🔄 Đang resume WFO cho {model_id}...")
        try:
            # Đối với M8, args hơi khác một chút
            if "m8" in model_id:
                trainer.run_infinite_loop(loops=1)
            else:
                trainer.run_infinite_loop(loops=1, time_budget_seconds=0)
            print(f"✅ {model_id} đã hoàn thành WFO!")
        except Exception as e:
            print(f"❌ Lỗi khi chạy {model_id}: {e}")

    print("\n🎉 Toàn bộ quá trình Resume hoàn tất! Các Champion mới đã sẵn sàng cho Inference Hot-swap.")

if __name__ == "__main__":
    main()
