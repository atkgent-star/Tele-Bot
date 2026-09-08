import sys
import io

# Ép stdout xuất ra UTF-8 để hiển thị được Emoji trên cmd/powershell
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import asyncio
import logging
from datetime import date, timedelta, datetime
from src.services.sequence_scraper import SequenceScraper
from src.backtest.sequence_backtester import SequenceBacktester
from src.data.database import init_db, save_daily_draw
from src.strategy.statistical_strategy import StatisticalStrategy
from src.astro.astro_synthesis import AstroSynthesisLite
from src.strategy.gene_schema import GlobalGene

logging.basicConfig(level=logging.INFO, format="%(message)s")

async def main():
    print("="*60)
    print("🚀 KHỞI ĐỘNG DATA PIPELINE & BACKTEST ENGINE (MVP)")
    print("="*60)
    
    init_db() # Khởi tạo các bảng nếu chưa có
    
    # Lấy champion gene
    champion_gene = GlobalGene.load_champion()
    print(f"🧬 [Gene] Loaded champion gene: gan_threshold={champion_gene.gan_threshold}, w_stat={champion_gene.weight_stat}")
    
    # 1. Cào dữ liệu 7 ngày qua
    history_data = []
    end_date = date.today() - timedelta(days=1)
    
    print(f"\n[1] Đang thu thập dữ liệu (Scraping) 7 ngày gần nhất...")
    # Sửa lỗi Data Leakage: Chạy từ ngày CŨ đến ngày MỚI
    for i in range(6, -1, -1):
        target = end_date - timedelta(days=i)
        res = await SequenceScraper.fetch_results(target)
        
        if res.get("success"):
            date_str = target.isoformat()
            
            # 2. XÂY DỰNG CHIẾN LƯỢC: Tầng 1 (Thống Kê)
            # Lấy data TRƯỚC ngày target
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
            
            # 3. TẦNG 2: Huyền Học (Astro Synthesis)
            target_dt = datetime.fromisoformat(date_str)
            target_dt = target_dt.replace(hour=18, minute=15)
            astro_res = await AstroSynthesisLite.calculate(target_dt)
            boost_map = astro_res["boost_map"]
            
            # 4. TẦNG 3: Hội Đồng Chấm Điểm (Ensemble Scorer)
            WEIGHT_STAT = champion_gene.weight_stat
            WEIGHT_ASTRO = 1.0 - champion_gene.weight_stat
            
            for candidate in top_candidates:
                num = candidate["number"]
                last_digit = int(num[-1])
                astro_boost = boost_map.get(last_digit, 0)
                
                # Sửa lỗi Scoring Formula: Chuẩn hóa Astro Score về thang điểm 100
                # Boost: +20 -> 90, +10 -> 70, 0 -> 50, -10 -> 30
                astro_score = 50 + (astro_boost * 2)
                
                final_score = candidate["stat_score"] * WEIGHT_STAT + astro_score * WEIGHT_ASTRO
                candidate["final_score"] = final_score
                candidate["astro_boost"] = astro_boost
                
            # LƯU VÀO DATABASE (Chỉ lưu SAU KHI đã dự đoán xong để tránh data leakage tuyệt đối)
            save_daily_draw(date_str, res["results"])
                
            # Sắp xếp lại theo final_score
            sorted_candidates = sorted(top_candidates, key=lambda x: x.get("final_score", 0), reverse=True)
            top_numbers = [c["number"] for c in sorted_candidates]
            
            # Nếu chưa có đủ dữ liệu, dùng fallback
            if len(top_numbers) < 5:
                top_numbers = ["12", "45", "89", "06", "34"]
                
            # Lấy Top 5 cho Match (Broad)
            broad_preds = top_numbers[:5]
            # Lấy Top 2 cho Top 2 (Exact)
            exact_preds = top_numbers[:2]
            
            # Tự động tạo 3 Center Digit (Triple) và 4 Center Digit (Quad) bằng cách ghép số Ngũ Hành Vượng
            # Tìm các chữ số (0-9) được boost mạnh nhất từ Huyền Học
            best_digits = sorted([d for d, v in boost_map.items()], key=lambda d: boost_map[d], reverse=True)[:2]
            if not best_digits: best_digits = [4, 9] # Fallback Kim
            
            triple_preds = []
            quad_preds = []
            for de in exact_preds:
                for d1 in best_digits:
                    triple_preds.append(f"{d1}{de}")
                    for d2 in best_digits:
                        quad_preds.append(f"{d2}{d1}{de}")
                        
            # Tạo Combo 2, 3, 4
            cross_2 = []
            cross_3 = []
            cross_4 = []
            if len(broad_preds) >= 5:
                cross_2 = [[broad_preds[0], broad_preds[1]], [broad_preds[2], broad_preds[3]], [broad_preds[0], broad_preds[4]]]
                cross_3 = [[broad_preds[0], broad_preds[1], broad_preds[2]], [broad_preds[2], broad_preds[3], broad_preds[4]]]
                cross_4 = [[broad_preds[0], broad_preds[1], broad_preds[2], broad_preds[3]]]
            
            day_data = {
                "date": date_str,
                "results": res["results"],
                
                # AI dự đoán (Sử dụng Dual-Scoring)
                "broad_matches": broad_preds,
                "exact_matches": exact_preds,
                "triple_matches": triple_preds,
                "quad_matches": quad_preds,
                "cross_matches_2": cross_2,
                "cross_matches_3": cross_3,
                "cross_matches_4": cross_4
            }
            history_data.append(day_data)
        else:
            print(f"  - Lỗi lấy dữ liệu ngày: {target.isoformat()}")
            
    # 3. Chạy Backtest
    print("\n[2] Đang chạy Sequence Backtester...")
    report = SequenceBacktester.run_backtest_series(history_data)
    
    print("="*60)
    print("📊 BÁO CÁO KẾT QUẢ BACKTEST CHI TIẾT THEO MODE")
    print("="*60)
    
    summary = report["summary"]
    
    mode_names = {
        "broad": "Match (Broad)",
        "exact": "Top 2 (Exact)",
        "triple": "3 Center Digit",
        "quad": "4 Center Digit",
        "cross_2": "Combo 2",
        "cross_3": "Combo 3",
        "cross_4": "Combo 4"
    }
    
    for mode_key, mode_title in mode_names.items():
        s = summary.get(mode_key)
        if s and s["trades"] > 0:
            color = "🟢" if s["pnl"] > 0 else ("🔴" if s["pnl"] < 0 else "⚪")
            print(f"- {mode_title}:")
            print(f"  + Win Rate: {s['win_rate']}% ({s['wins']}/{s['trades']} ngày)")
            print(f"  + Đầu tư  : {s['total_bet']:,} Units")
            print(f"  + Doanh thu: {s['total_revenue']:,} Units")
            print(f"  + PnL     : {s['pnl']:,} Units {color}")
            print("-" * 40)
            
    total_pnl = report["total_pnl_all_strategies"]
    color = "🟢" if total_pnl > 0 else ("🔴" if total_pnl < 0 else "⚪")
    print("="*60)
    print(f"💰 TỔNG LỢI NHUẬN (TOTAL PnL): {total_pnl:,} Units {color}")
    print("="*60)

if __name__ == "__main__":
    asyncio.run(main())
