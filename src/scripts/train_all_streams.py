import subprocess
import sys
import os
import time
import glob

def main():
    print("==================================================")
    print("🚀 KHỞI ĐỘNG AUTO-TRAINER ĐA LUỒNG (DYNAMIC AUTO-DISCOVERY)")
    print("==================================================")
    
    # Tự động quét thư mục src/strategy/trainers/
    # Bất cứ khi nào bạn tạo thêm 1 file trainer_*.py mới, tool sẽ TỰ ĐỘNG nhận diện
    trainer_dir = os.path.join("src", "strategy", "trainers")
    trainer_files = glob.glob(os.path.join(trainer_dir, "trainer_*.py"))
    
    trainers = []
    for filepath in trainer_files:
        # Chuyển đổi đường dẫn file thành dạng module Python (VD: src.strategy.trainers.trainer_de)
        basename = os.path.basename(filepath)
        module_name = basename.replace(".py", "")
        # Tạm thời bỏ qua news nếu chưa có api data
        if module_name != "trainer_news": 
            trainers.append(f"src.strategy.trainers.{module_name}")
    
    print(f"🔍 Đã tìm thấy {len(trainers)} Luồng Trainer trong hệ thống:\n")
    for t in trainers:
        print(f"  - {t}")
    print("\n--------------------------------------------------")
        
    processes = []
    
    for module in trainers:
        print(f"Bật tiến trình ngầm: {module}")
        # Chạy từng module bằng tiến trình độc lập
        p = subprocess.Popen([sys.executable, "-m", module])
        processes.append(p)
        time.sleep(2) # Giãn cách 2 giây để tránh kẹt CPU
        
    print("\n✅ TẤT CẢ CÁC LUỒNG ĐÃ ĐƯỢC KÍCH HOẠT VÀ ĐANG CHẠY NGẦM!")
    print("Nhấn Ctrl+C để TẮT TOÀN BỘ các luồng.\n")
    
    try:
        for p in processes:
            p.wait()
    except KeyboardInterrupt:
        print("\n🛑 Đang tắt toàn bộ hệ thống Trainer...")
        for p in processes:
            p.terminate()
        print("Đã dọn dẹp xong tiến trình.")

if __name__ == "__main__":
    main()
