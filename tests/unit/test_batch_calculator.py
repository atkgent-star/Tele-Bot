import json
import os
import subprocess

import unittest

@unittest.skipIf(not os.path.exists(os.path.abspath(".abi_cache/tmp/calculate-qimen-batch.ts")), "Missing TS script")
def test_typescript_batch_calculator():
    # Chuẩn bị input thử nghiệm
    test_input = [
        {
            "date": "2026-06-08",
            "region": "MB",
            "datetimeStr": "2026-06-08T18:15:00+07:00"
        }
    ]
    
    # Ghi ra file JSON tạm thời
    os.makedirs(".abi_cache/tmp", exist_ok=True)
    temp_input_file = os.path.abspath(".abi_cache/tmp/test_unit_input.json")
    with open(temp_input_file, "w", encoding="utf-8") as f:
        json.dump(test_input, f)
        
    ts_script = os.path.abspath(".abi_cache/tmp/calculate-qimen-batch.ts")
    
    # Chạy script TypeScript bằng npx tsx
    cmd = ["npx", "tsx", ts_script, temp_input_file]
    
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, shell=True, encoding="utf-8")
        assert res.returncode == 0, f"Script failed with stderr: {res.stderr}"
        
        # Parse kết quả JSON
        results = json.loads(res.stdout)
        assert len(results) == 1
        item = results[0]
        assert item["success"] is True
        assert item["date"] == "2026-06-08"
        assert item["region"] == "MB"
        
        data = item["data"]
        # Phải chứa các trường đã dịch tiếng Việt cho Dinh So
        assert "zhiShi" in data
        assert "zhiFu" in data
        assert "siZhu" in data
        
        siZhu = data["siZhu"]
        assert "day_detail" in siZhu
        assert "hour_detail" in siZhu
        
        day_detail = siZhu["day_detail"]
        assert "stem" in day_detail
        assert "branch" in day_detail
        
        # In kết quả kiểm tra thành công
        print(f"✅ TS Batch Calculator Test Passed! Day stem: {day_detail['stem']}, branch: {day_detail['branch']}")
        
    finally:
        # Dọn dẹp file nháp
        if os.path.exists(temp_input_file):
            os.remove(temp_input_file)
