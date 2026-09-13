import os
import threading
import multiprocessing
import queue as queue_module
import time

# Module-level semaphore — threading.Semaphore an toàn hơn multiprocessing.Semaphore
# cho pattern blocking call này (spawn là synchronous từ góc nhìn caller)
_MAX_CONCURRENT_SUBAGENTS = int(os.environ.get("SUBAGENT_MAX_CONCURRENT", "2"))
_SUBAGENT_SEMAPHORE = threading.Semaphore(_MAX_CONCURRENT_SUBAGENTS)

def _isolated_ml_run(config: dict, result_queue: multiprocessing.Queue):
    """
    Hàm này chạy hoàn toàn trên OS Process độc lập.
    Khi Process chết, RAM C++ của XGBoost được HĐH thu hồi ngay lập tức.
    QUAN TRỌNG: Tự load data từ DB bên trong hàm này — không nhận DataFrame qua Queue.
    """
    try:
        stream_name = config.get("stream_name")
        target_date = config.get("target_date")
        if not stream_name:
            raise ValueError("stream_name is required in config")

        # 1. Tự load lại data trong Process cách ly để tránh IPC overhead
        from src.pipeline.feature_building import build_inference_features
        results = build_inference_features(target_date_str=target_date)
        if results[0] is None:
            raise ValueError("build_inference_features returned None")
            
        df_infer, infer_date, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d = results
        
        # 2. Parse stream_name (ví dụ: m1_match2)
        parts = stream_name.split("_", 1)
        if len(parts) != 2:
            raise ValueError(f"Invalid stream_name format: {stream_name}")
            
        module_name, stream_type = parts[0], parts[1]
        
        # 3. Load đúng model tương ứng từ Registry
        from src.mlops.model_registry import ModelRegistry
        registry = ModelRegistry()
        model = registry.load_latest_model(module_name, stream_type)
        if not model:
            if stream_name == "m1_match2":
                from src.pipeline.model_inference import load_best_model
                model = load_best_model("xgb_vip_ensemble")
                if not model:
                    raise ValueError(f"Model not found for {stream_name}")
            else:
                raise ValueError(f"Model not found for {stream_name}")
            
        loaded_models = {stream_name: model}
        
        # 4. Chạy suy luận
        from src.pipeline.model_inference import run_m1_m2_inference
        proba_dict = run_m1_m2_inference(loaded_models, day_data_X, day_data_numbers, day_data_X_3d, day_data_numbers_3d)
        
        stream_proba = proba_dict.get(stream_name)
        if not stream_proba:
            raise ValueError(f"No probabilities generated for {stream_name}")
            
        # 5. Lấy top 2 số
        sorted_items = sorted(stream_proba.items(), key=lambda x: x[1], reverse=True)
        top_2_items = sorted_items[:2]
        
        predicted_numbers = [num for num, prob in top_2_items]
        confidence_scores = {num: prob for num, prob in top_2_items}
        
        result = {
            "predicted_numbers": predicted_numbers, 
            "confidence_scores": confidence_scores
        }
        result_queue.put({"status": "success", "data": result})
    except Exception as e:
        result_queue.put({"status": "error", "error": str(e)})


class SubagentContextManager:
    """
    Quản lý việc chạy ML suy luận trong một tiến trình hoàn toàn cách ly (OS Process).
    Bảo vệ tiến trình chính khỏi rò rỉ bộ nhớ (OOM) của XGBoost/Optuna.
    """
    
    def run_with_isolation(self, config: dict, timeout_sec: int = 300) -> dict:
        with _SUBAGENT_SEMAPHORE:
            # Dùng spawn context để tránh fork issues và Windows Queue size limit
            ctx = multiprocessing.get_context("spawn")
            q = ctx.Queue()
            p = ctx.Process(target=_isolated_ml_run, args=(config, q))
            p.start()

            try:
                # [EPIC 6] Fail-Fast Polling
                # Thay vì q.get(timeout=300) chặn 300s, ta sẽ poll 1 giây.
                # Nếu child process crash (segfault, v.v.), p.is_alive() sẽ False ngay, không phải chờ.
                start_time = time.time()
                result = None
                while p.is_alive():
                    if time.time() - start_time > timeout_sec:
                        p.terminate()
                        p.join(timeout=2)
                        if p.is_alive():
                            p.kill()
                        raise TimeoutError(f"Subagent hang/OOM after {timeout_sec}s — Killed (PID={p.pid})")
                    
                    try:
                        result = q.get(timeout=1)
                        break
                    except queue_module.Empty:
                        continue
                
                # Xử lý trường hợp process chết mà queue vẫn rỗng (crash)
                if result is None:
                    # Cố gắng vét queue lần cuối (có thể tiến trình đã ghi queue xong nhưng chết ngay)
                    try:
                        result = q.get(timeout=1)
                    except queue_module.Empty:
                        raise RuntimeError("Subagent crashed (segfault or abruptly terminated)")
                        
            except TimeoutError:
                raise

            # [Council Fix] join có timeout để phát hiện Zombie
            p.join(timeout=10)
            exit_code = p.exitcode  # None = still alive, 0 = success, -N = signal
            
            return {**result, "subagent_pid": p.pid, "subagent_exit_code": exit_code}
