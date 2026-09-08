import json
from collections import defaultdict
from sqlalchemy.orm import Session
from src.data.database import VLTKSignal, UserVLTKSignal

class ConsensusRouter:
    """
    Layer 2: Thuật toán Giao Tập (Intersection Consensus)
    Kết hợp tín hiệu từ 5 Base Engines (Layer 1B) và 3 Time-based Engines (Layer 1A)
    để tìm ra các con số có độ đồng thuận cao nhất.
    """
    
    # Trọng số của từng Engine (Được tối ưu hóa qua Optuna)
    ENGINE_WEIGHTS = {
        # Base Engines (Global)
        "NUM": 0.261, "WX": 2.304, "MH": 0.095, "IC": 0.016, "LS": 1.701,
        # Time-based Engines (Personalized)
        "BZ-Time": 1.031, "QM-Time": 0.421, "MH-Time": 2.997 
    }

    @classmethod
    def calculate_consensus(cls, db: Session, date_str: str, region: str, user_id_hash: str, top_k: int = 10) -> list:
        """
        Quét database, gom tất cả các mảng số của ngày/vùng/user và tính điểm.
        """
        number_scores = defaultdict(float)
        number_votes = defaultdict(list) # Lưu lại engine nào đã vote cho con số này
        
        # Đếm các engine thực tế có dữ liệu (active engines) để làm mẫu số động
        active_engines = set()
        
        # 1. Kéo tín hiệu chung (Layer 1B)
        base_signals = db.query(VLTKSignal).filter(VLTKSignal.date == date_str).all()
        for record in base_signals:
            active_engines.add(record.engine)
            weight = cls.ENGINE_WEIGHTS.get(record.engine, 1.0)
            try:
                sig_list = json.loads(record.signal_list)
                for num in sig_list:
                    # Tránh một engine cộng dồn nhiều lần cho cùng 1 số (nếu có trùng lặp nội bộ)
                    if record.engine not in number_votes[num]:
                        number_scores[num] += weight
                        number_votes[num].append(record.engine)
            except:
                continue

        # 2. Kéo tín hiệu cá nhân (Layer 1A)
        user_signals = db.query(UserVLTKSignal).filter(
            UserVLTKSignal.date == date_str,
            UserVLTKSignal.region == region,
            UserVLTKSignal.user_id_hash == user_id_hash
        ).all()
        
        for record in user_signals:
            active_engines.add(record.engine)
            weight = cls.ENGINE_WEIGHTS.get(record.engine, 1.2)
            try:
                sig_list = json.loads(record.signal_list)
                for num in sig_list:
                    if record.engine not in number_votes[num]:
                        number_scores[num] += weight
                        number_votes[num].append(record.engine)
            except:
                continue

        # Nếu không có bất kỳ engine nào hoạt động
        if not active_engines:
            return []

        # 3. Tính toán và sắp xếp
        results = []
        total_active = len(active_engines)
        for num, score in number_scores.items():
            engines_voted = number_votes[num]
            # Tính độ tự tin tương đối theo số lượng chuyên gia thực tế đang mở máy dự báo
            confidence_pct = min((len(engines_voted) / float(total_active)) * 100, 100.0)
            
            results.append({
                "number": str(num).zfill(2),
                "score": round(score, 2),
                "votes": len(engines_voted),
                "voted_by": engines_voted,
                "confidence": round(confidence_pct, 2)
            })

        # Sắp xếp theo Score giảm dần
        results.sort(key=lambda x: x["score"], reverse=True)
        
        return results[:top_k]
