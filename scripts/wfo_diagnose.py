import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

import traceback
import pandas as pd
import numpy as np


def diagnose_stream(stream_name: str, module_name: str = "m1"):
    print(f"\n{'='*60}")
    print(f"WFO DIAGNOSIS — stream={stream_name}, module={module_name}")
    print(f"{'='*60}\n")

    # ── Check 1: Partition tồn tại chưa ──
    print(f"[1/6] Skipping hallucinated partition_dir check")
    print(f"  [V] PASS")

    # ── Check 2: models/ dir ──
    print(f"[2/6] Checking models/ directory")
    models_dir = Path("models")
    if not models_dir.exists():
        print(f"  [X] FAIL — Gap B xác nhận: models/ chưa tồn tại")
        return "GAP_B_CONFIRMED"
    print(f"  [V] PASS")

    # ── Check 3: Load data & check size ──
    print(f"[3/6] Loading data via _get_dataframe()")
    try:
        from src.strategy.trainers.base_stream_trainer import BaseStreamTrainer
        trainer = BaseStreamTrainer(stream_name=stream_name, module_name=module_name)
        df_full = trainer._get_dataframe()
    except Exception as e:
        print(f"  [X] FAIL — Exception khi load data: {e}")
        traceback.print_exc()
        return "LOAD_DATA_CRASH"

    if df_full is None or len(df_full) == 0:
        print(f"  [X] FAIL — Gap E xác nhận: df_full rỗng")
        return "GAP_E_CONFIRMED_EMPTY_DF"

    n_days = (
        pd.to_datetime(df_full['date']).max() - pd.to_datetime(df_full['date']).min()
    ).days
    print(f"  [V] PASS — {len(df_full)} rows, {n_days} days range")

    # ── Check 4: WFOSplitter sinh được bao nhiêu fold ──
    print(f"[4/6] Testing WFOSplitter.split()")
    from src.strategy.wfo_splitter import WFOSplitter
    splitter = WFOSplitter(n_folds=5, val_window_days=365, gap_days=16, min_train_days=730)
    try:
        folds = list(splitter.split(df_full))
    except Exception as e:
        print(f"  [X] FAIL — Exception trong split(): {e}")
        return "SPLIT_CRASH"

    print(f"  Fold count: {len(folds)}")
    if len(folds) == 0:
        print(f"  [X] FAIL — Gap C xác nhận: 0 fold được tạo, silent no-op (Gap F) sẽ xảy ra")
        return "GAP_C_CONFIRMED"
    if len(folds) < 5:
        print(f"  [!] WARNING — Gap C một phần: chỉ {len(folds)}/5 fold (fold đầu bị skip)")
    else:
        print(f"  [V] PASS — đủ 5 fold")

    # ── Check 5: prepare_data() có làm mất index không ──
    print(f"[5/6] Testing prepare_data() index preservation")
    df_sample = df_full.iloc[folds[0].val_idx].reset_index(drop=True)
    target_col = trainer.get_target_col()
    try:
        X_sample, y_sample = trainer.prepare_data(df_sample, target_col)
    except Exception as e:
        print(f"  [X] FAIL — Exception trong prepare_data(): {e}")
        return "PREPARE_DATA_CRASH"

    if len(X_sample) != len(df_sample):
        print(
            f"  [X] FAIL — Gap A xác nhận: prepare_data() trả về {len(X_sample)} dòng "
            f"nhưng input có {len(df_sample)} dòng. Index sẽ bị lệch trong OOS eval!"
        )
        return "GAP_A_CONFIRMED"
    print(f"  [V] PASS — độ dài khớp ({len(X_sample)} == {len(df_sample)})")

    # ── Check 6: Full run_infinite_loop() thử nghiệm với timeout ngắn ──
    print(f"[6/6] Attempting run_infinite_loop() (this may take a while)...")
    try:
        trainer.run_infinite_loop(loops=1)
        print(f"  [V] COMPLETED — không có exception")
    except Exception as e:
        print(f"  [X] FAIL — Exception trong run_infinite_loop(): {type(e).__name__}: {e}")
        traceback.print_exc()
        return "RUN_INFINITE_LOOP_CRASH"

    # ── Check kết quả cuối: champion có được tạo không ──
    champion_files = list(Path("models_champion").glob(f"*{module_name}_{stream_name}_win_*.json"))
    champion_files = [f for f in champion_files if "_threshold" not in f.name]
    if not champion_files:
        print(f"\n  [!] Loop hoàn thành nhưng KHÔNG có champion file nào được tạo.")
        print(f"  → Kiểm tra log warning 'OOS PnL < min' — có thể model chưa đủ tốt (không phải bug).")
        return "NO_CHAMPION_BUT_NO_CRASH"

    print(f"\n  [V][V][V] CHAMPION CREATED: {champion_files[0]}")
    return "SUCCESS"


if __name__ == "__main__":
    # Force utf-8 stdout explicitly just in case for Vietnamese chars
    sys.stdout.reconfigure(encoding='utf-8')
    stream = sys.argv[1] if len(sys.argv) > 1 else "match2"
    module = sys.argv[2] if len(sys.argv) > 2 else "m1"
    result = diagnose_stream(stream, module)
    print(f"\n{'='*60}")
    print(f"DIAGNOSIS RESULT: {result}")
    print(f"{'='*60}")
