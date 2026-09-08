import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import asyncio
import logging
from datetime import datetime
from src.backtest.sequence_backtester import SequenceBacktester
from src.data.database import init_db, SessionLocal, DailyDraw, SimulatedUser
from src.strategy.statistical_strategy import StatisticalStrategy
from src.astro.astro_synthesis import AstroSynthesisLite
from src.strategy.gene_schema import GlobalGene

logging.basicConfig(level=logging.INFO, format="%(message)s")

# Mapping Ngũ Hành sang con số (Hà Đồ / Lạc Thư cơ bản)
ELEMENT_DIGITS = {
    "Thủy": [1, 6],
    "Hỏa": [2, 7],
    "Mộc": [3, 8],
    "Kim": [4, 9],
    "Thổ": [0, 5]
}

async def main():
    print("="*60)
    print("🚀 KHỞI ĐỘNG FULL 5-YEAR HISTORICAL SIMULATION (3-TIER A/B/C TESTING)")
    print("="*60)
    
    init_db()
    db = SessionLocal()
    
    # Lấy champion gene
    champion_gene = GlobalGene.load_champion()
    print(f"🧬 [Gene] Loaded champion gene: gan_threshold={champion_gene.gan_threshold}, w_stat={champion_gene.weight_stat}")
    
    try:
        users = db.query(SimulatedUser).all()
        if not users:
            print("❌ Chưa có User. Hãy chạy setup_user_encryption.py trước.")
            return
            
        draws = db.query(DailyDraw).order_by(DailyDraw.date.asc()).all()
        if not draws:
            print("❌ Không có dữ liệu trong DB. Hãy chạy Crawler trước.")
            return
            
        print(f"📦 Đã tải {len(draws)} ngày draw_result và {len(users)} Users. Bắt đầu Walk-Forward...")
        
        history_l1_baseline = [] # Luồng 1: Chỉ Thống kê (Không Bát tự)
        history_l2_general = []  # Luồng 2: Có Bát tự Chung (General Vanly)
        history_l3_personal = {u.user_id_hash: [] for u in users} # Luồng 3: Cá nhân hóa (Lọc ngày Xấu)
        
        for i, draw in enumerate(draws):
            date_str = draw.date
            results = draw.get_all_prizes()
            
            # Chỉ mô phỏng từ ngày thứ 90 trở đi (để lấy đà tính Thống kê Gan/Nhịp)
            if i < 90:
                continue
                
            # Log tiến độ mỗi 100 ngày
            if i % 100 == 0:
                print(f"⏳ Đang xử lý mốc thời gian: {date_str}...")
            
            # 1. TẦNG 1: Chiến lược Thống Kê
            strategy = StatisticalStrategy(history_days=90)
            analysis = strategy.analyze(
                target_date=date_str, 
                gan_threshold=champion_gene.gan_threshold,
                hot_window=champion_gene.hot_window,
                w_freq=champion_gene.w_freq,
                w_hot=champion_gene.w_hot,
                w_gan=champion_gene.w_gan,
                w_pairs=champion_gene.w_pairs,
                w_headtail=champion_gene.w_headtail,
                w_streak=champion_gene.w_streak
            )
            top_candidates = analysis.get("top_candidates", [])
            
            # 2. TẦNG 2: Huyền Học
            target_dt = datetime.strptime(date_str, "%Y-%m-%d")
            target_dt = target_dt.replace(hour=18, minute=15)
            
            astro_res = await AstroSynthesisLite.calculate(target_dt)
            boost_map = astro_res.get("boost_map", {})
            
            # 3. TẦNG 3: Ensemble Scorer
            WEIGHT_STAT = champion_gene.weight_stat
            WEIGHT_ASTRO = 1.0 - champion_gene.weight_stat
            
            for candidate in top_candidates:
                num = candidate["number"]
                last_digit = int(num[-1])
                astro_boost = boost_map.get(last_digit, 0)
                
                astro_score = 50 + (astro_boost * 2)
                final_score = candidate["stat_score"] * WEIGHT_STAT + astro_score * WEIGHT_ASTRO
                candidate["final_score"] = final_score
            
            # TẦNG 4: A/B TESTING - CHIA 2 LUỒNG
            
            # --- LUỒNG 1: BASELINE (CHỈ THỐNG KÊ, KHÔNG BÁT TỰ) ---
            sorted_baseline = sorted(top_candidates, key=lambda x: x.get("stat_score", 0), reverse=True)
            baseline_top_nums = [c["number"] for c in sorted_baseline]
            if len(baseline_top_nums) < 5:
                baseline_top_nums = ["12", "45", "89", "06", "34"]
                
            base_broad = baseline_top_nums[:5]
            base_exact = baseline_top_nums[:2]
            
            base_triple = []
            base_quad = []
            # Thống kê không có Vanly, dùng 2 số ngẫu nhiên mặc định (0, 5) để tạo 3 Center Digit
            for de in base_exact:
                base_triple.extend([f"0{de}", f"5{de}"])
                base_quad.extend([f"00{de}", f"55{de}"])
                
            base_cross2 = [[base_broad[0], base_broad[1]], [base_broad[2], base_broad[3]]] if len(base_broad)>=4 else []
            base_cross3 = [[base_broad[0], base_broad[1], base_broad[2]]] if len(base_broad)>=3 else []
            base_cross4 = [[base_broad[0], base_broad[1], base_broad[2], base_broad[3]]] if len(base_broad)>=4 else []
            
            history_l1_baseline.append({
                "date": date_str, "results": results,
                "broad_matches": base_broad, "exact_matches": base_exact,
                "triple_matches": base_triple, "quad_matches": base_quad,
                "cross_matches_2": base_cross2, "cross_matches_3": base_cross3, "cross_matches_4": base_cross4
            })
            
            # --- LUỒNG 2: GENERAL ASTRO-QUANT (VẬN LÝ CHUNG) ---
            sorted_astro = sorted(top_candidates, key=lambda x: x.get("final_score", 0), reverse=True)
            astro_top_nums = [c["number"] for c in sorted_astro]
            if len(astro_top_nums) < 5:
                astro_top_nums = ["12", "45", "89", "06", "34"]
                
            astro_broad = astro_top_nums[:5]
            astro_exact = astro_top_nums[:2]
            
            best_digits = sorted([d for d, v in boost_map.items()], key=lambda d: boost_map[d], reverse=True)[:2]
            if not best_digits: best_digits = [4, 9]
            
            astro_triple = []
            astro_quad = []
            for de in astro_exact:
                for d1 in best_digits:
                    astro_triple.append(f"{d1}{de}")
                    for d2 in best_digits:
                        astro_quad.append(f"{d2}{d1}{de}")
                        
            astro_cross2 = [[astro_broad[0], astro_broad[1]], [astro_broad[2], astro_broad[3]]] if len(astro_broad)>=4 else []
            astro_cross3 = [[astro_broad[0], astro_broad[1], astro_broad[2]]] if len(astro_broad)>=3 else []
            astro_cross4 = [[astro_broad[0], astro_broad[1], astro_broad[2], astro_broad[3]]] if len(astro_broad)>=4 else []
            
            history_l2_general.append({
                "date": date_str, "results": results,
                "broad_matches": astro_broad, "exact_matches": astro_exact,
                "triple_matches": astro_triple, "quad_matches": astro_quad,
                "cross_matches_2": astro_cross2, "cross_matches_3": astro_cross3, "cross_matches_4": astro_cross4
            })
            
            # --- LUỒNG 3: PERSONAL ASTRO-QUANT (CÁ NHÂN HÓA QUA BÁT TỰ NGƯỜI CHƠI) ---
            for user in users:
                # Đánh giá Năng lượng ngày hôm nay có hợp với Ngũ Hành của User không
                u_digits = ELEMENT_DIGITS.get(user.element, [0, 5])
                day_energy_score = sum([boost_map.get(d, 0) for d in u_digits])
                
                # Luật Bộ lọc Thiên Nga Đen (Black Swan Filter):
                # Nếu ngày hãm (năng lượng ngũ hành của user bị âm), KIÊN QUYẾT NGHỈ Allocate BẢO TOÀN VỐN.
                if day_energy_score < 0:
                    history_l3_personal[user.user_id_hash].append({
                        "date": date_str, "results": results,
                        "broad_matches": [], "exact_matches": [],
                        "triple_matches": [], "quad_matches": [],
                        "cross_matches_2": [], "cross_matches_3": [], "cross_matches_4": []
                    })
                else:
                    # Ngày Đẹp -> Allocate theo Luồng 2
                    history_l3_personal[user.user_id_hash].append({
                        "date": date_str, "results": results,
                        "broad_matches": astro_broad, "exact_matches": astro_exact,
                        "triple_matches": astro_triple, "quad_matches": astro_quad,
                        "cross_matches_2": astro_cross2, "cross_matches_3": astro_cross3, "cross_matches_4": astro_cross4
                    })
            
        print("\n[2] Đang chấm điểm PnL bằng Sequence Backtester...")
        report_l1 = SequenceBacktester.run_backtest_series(history_l1_baseline)
        report_l2 = SequenceBacktester.run_backtest_series(history_l2_general)
        
        l3_pnls = []
        for uid, hist in history_l3_personal.items():
            rep = SequenceBacktester.run_backtest_series(hist)
            l3_pnls.append(rep["total_pnl_all_strategies"])
        
        avg_l3_pnl = sum(l3_pnls) / len(l3_pnls)
        
        print("="*60)
        print("📊 BÁO CÁO A/B/C TESTING: 3 LUỒNG KIẾN TRÚC")
        print("="*60)
        
        total_pnl_l1 = report_l1["total_pnl_all_strategies"]
        total_pnl_l2 = report_l2["total_pnl_all_strategies"]
        
        c1 = "🟢" if total_pnl_l1 > 0 else ("🔴" if total_pnl_l1 < 0 else "⚪")
        c2 = "🟢" if total_pnl_l2 > 0 else ("🔴" if total_pnl_l2 < 0 else "⚪")
        c3 = "🟢" if avg_l3_pnl > 0 else ("🔴" if avg_l3_pnl < 0 else "⚪")
        
        print(f"💸 LUỒNG 1 (THỐNG KÊ - KHÔNG VANLY)      :  {total_pnl_l1:,.0f} Units {c1}")
        print(f"💸 LUỒNG 2 (VANLY CHUNG TOÀN CỤC)        :  {total_pnl_l2:,.0f} Units {c2}")
        print(f"💸 LUỒNG 3 (TRUNG BÌNH CÁ NHÂN - 5 NGƯỜI):  {avg_l3_pnl:,.0f} Units {c3}")
        
        diff_1_2 = total_pnl_l2 - total_pnl_l1
        diff_2_3 = avg_l3_pnl - total_pnl_l2
        
        print("\n📈 PHÂN TÍCH TIẾN HÓA:")
        print(f"  -> Thêm Vanly Cục Diện (L1 -> L2) giúp PnL thay đổi: {diff_1_2:,.0f} Units")
        print(f"  -> Thêm Bát Tự Cá Nhân (L2 -> L3) giúp PnL thay đổi: {diff_2_3:,.0f} Units")
        print("="*60)
        
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(main())
