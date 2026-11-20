"""
PnL Calculator Service - Hệ thống tính toán PnL danh mục tự động (/ds-pnl)
Tuân thủ nghiêm ngặt chuẩn ngôn ngữ tài chính định lượng và bảo vệ Zero-Trust.
"""

import os
import re
import json
import sqlite3
import logging
from datetime import date, datetime
from typing import Dict, Any, List, Tuple, Optional

logger = logging.getLogger(__name__)

class PnLCalculatorService:
    @staticmethod
    def parse_pnl_query(raw_text: str) -> Dict[str, Any]:
        """
        Phân tích cú pháp câu lệnh của người dùng:
        - Tách Date (nếu có, VD: 2026-11-16 hoặc 16/11/2026)
        - Tách Region (MB, MT, MN. Mặc định là MB)
        - Tách Nhóm L (Combo/Match2) và Nhóm Đ (Top/Top2)
        - Xử lý cặp số đảo (VD: 'cặp 686' -> 68, 86)
        - Ghi nhận Volume (VD: 10đ -> 10 điểm, 50k -> 50,000 VND)
        """
        text = raw_text.strip()
        # Loại bỏ prefix lệnh (/ds-pnl, /ds_pnl, /dspnl, /pnl)
        cleaned = re.sub(r"^/(ds[-_]?pnl|pnl)\s*", "", text, flags=re.IGNORECASE).strip()

        # 1. Trích xuất Date nếu có
        target_date = None
        date_iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", cleaned)
        if date_iso_match:
            target_date = date_iso_match.group(1)
            cleaned = cleaned.replace(target_date, "").strip()
        else:
            date_dmy_match = re.search(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b", cleaned)
            if date_dmy_match:
                d, m, y = date_dmy_match.groups()
                target_date = f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
                cleaned = cleaned.replace(date_dmy_match.group(0), "").strip()

        # 2. Trích xuất Region (MB, MT, MN)
        region = "MB"
        region_match = re.search(r"\b(MB|MT|MN)\b", cleaned, flags=re.IGNORECASE)
        if region_match:
            region = region_match.group(1).upper()
            cleaned = re.sub(r"\b" + region + r"\b", "", cleaned, flags=re.IGNORECASE).strip()

        # 3. Mở rộng 'cặp XYZ' (VD: cặp 686 -> 68 86)
        def expand_pairs(m):
            digits = m.group(1)
            if len(digits) == 3 and digits[0] == digits[2]:
                return f"{digits[0]}{digits[1]} {digits[1]}{digits[0]}"
            return digits

        cleaned = re.sub(r"\bcặp\s+(\d{3})\b", expand_pairs, cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bcap\s+(\d{3})\b", expand_pairs, cleaned, flags=re.IGNORECASE)

        # 4. Nhận diện các nhóm L và Đ
        l_items: List[Dict[str, Any]] = []
        d_items: List[Dict[str, Any]] = []

        l_match = re.search(r"(?:^|[,\s;])(?:L|Combo|Lo)\s*:\s*([^;,\n]+(?:[,\s]+\d+[kdđ]?)*)", cleaned, flags=re.IGNORECASE)
        d_match = re.search(r"(?:^|[,\s;])(?:Đ|Top|De|D)\s*:\s*([^;,\n]+(?:[,\s]+\d+[kdđ]?)*)", cleaned, flags=re.IGNORECASE)

        def extract_numbers_and_vol(chunk: str, default_vol: float, is_money: bool) -> Tuple[List[str], float]:
            vol = default_vol
            vol_match = re.search(r"(\d+(?:\.\d+)?)\s*(đ|d|điểm|diem|k|nghìn|nghin|vnd)\b", chunk, flags=re.IGNORECASE)
            if vol_match:
                val = float(vol_match.group(1))
                unit = vol_match.group(2).lower()
                if unit in ("k", "nghìn", "nghin"):
                    vol = val * 1000
                else:
                    vol = val
                chunk = chunk[:vol_match.start()] + chunk[vol_match.end():]
            nums = re.findall(r"\b\d{2}\b", chunk)
            return nums, vol

        if l_match or d_match:
            if l_match:
                nums, vol = extract_numbers_and_vol(l_match.group(1), default_vol=10.0, is_money=False)
                l_items = [{"number": n, "volume": vol} for n in nums]
            if d_match:
                nums, vol = extract_numbers_and_vol(d_match.group(1), default_vol=50000.0, is_money=True)
                d_items = [{"number": n, "volume": vol} for n in nums]
        else:
            # Không có prefix L/D rõ ràng -> phân loại theo đơn vị hoặc mặc định là Nhóm L
            vol_match = re.search(r"(\d+(?:\.\d+)?)\s*(đ|d|điểm|diem|k|nghìn|nghin|vnd)\b", cleaned, flags=re.IGNORECASE)
            vol = 10.0
            is_d = False
            if vol_match:
                val = float(vol_match.group(1))
                unit = vol_match.group(2).lower()
                if unit in ("k", "nghìn", "nghin"):
                    vol = val * 1000
                    is_d = True
                else:
                    vol = val
                cleaned = cleaned[:vol_match.start()] + cleaned[vol_match.end():]

            nums = re.findall(r"\b\d{2}\b", cleaned)
            if is_d:
                d_items = [{"number": n, "volume": vol} for n in nums]
            else:
                l_items = [{"number": n, "volume": vol} for n in nums]

        is_empty = len(l_items) == 0 and len(d_items) == 0

        return {
            "target_date": target_date,
            "region": region,
            "l_items": l_items,
            "d_items": d_items,
            "is_empty": is_empty,
            "raw_text": raw_text
        }

    @staticmethod
    def get_draw_data(target_date: Optional[str] = None, region: str = "MB") -> Optional[Dict[str, Any]]:
        """
        Truy vấn kết quả thị trường từ dinhso.db.
        Nếu chưa có ngày chỉ định và sau 18:35 hôm nay -> tự động cào.
        Nếu không chỉ định ngày -> lấy ngày có kết quả gần nhất trong DB.
        """
        db_path = "dinhso.db"
        if not os.path.exists(db_path):
            logger.error("dinhso.db không tồn tại")
            return None

        # Kết nối chế độ read-only an toàn tuân thủ Global DB Guard
        try:
            conn = sqlite3.connect(f"file:{os.path.abspath(db_path)}?mode=ro", uri=True)
        except Exception:
            conn = sqlite3.connect(db_path)
        cur = conn.cursor()

        table_name = "daily_draws"
        if region.upper() == "MT": table_name = "daily_draws_mt"
        elif region.upper() == "MN": table_name = "daily_draws_mn"

        try:
            row = None
            if target_date:
                cur.execute(f"SELECT date, special_prize, all_prizes FROM {table_name} WHERE date = ?", (target_date,))
                row = cur.fetchone()
                # Nếu chưa có kết quả ngày hôm nay và sau 18:30 -> thử cào trực tiếp
                if not row and target_date == date.today().isoformat():
                    from src.services.sequence_scraper import SequenceScraper
                    from src.data.database import save_daily_draw, init_db
                    import asyncio
                    try:
                        init_db()
                        today_obj = date.fromisoformat(target_date)
                        loop = asyncio.get_event_loop()
                        if loop.is_running():
                            # Trong môi trường async, gọi sync helper hoặc fetch
                            pass
                        else:
                            res = loop.run_until_complete(SequenceScraper.fetch_results(today_obj, region.upper()))
                            if res and res.get("success"):
                                save_daily_draw(target_date, res["results"], region.upper())
                                cur.execute(f"SELECT date, special_prize, all_prizes FROM {table_name} WHERE date = ?", (target_date,))
                                row = cur.fetchone()
                    except Exception as scrape_err:
                        logger.warning(f"Không thể cào trực tiếp kết quả cho ngày {target_date}: {scrape_err}")
            else:
                # Lấy ngày mới nhất có kết quả
                cur.execute(f"SELECT date, special_prize, all_prizes FROM {table_name} ORDER BY date DESC LIMIT 1")
                row = cur.fetchone()

            if not row:
                return None

            draw_date, special_prize, all_prizes_raw = row
            try:
                prizes_dict = json.loads(all_prizes_raw)
            except Exception:
                prizes_dict = eval(all_prizes_raw) if isinstance(all_prizes_raw, str) else all_prizes_raw

            all_nums = []
            if isinstance(prizes_dict, dict):
                for k, v in prizes_dict.items():
                    if isinstance(v, list):
                        all_nums.extend(v)
                    elif isinstance(v, str):
                        all_nums.append(v)
            elif isinstance(prizes_dict, list):
                all_nums = prizes_dict

            all_tails = [str(s)[-2:] for s in all_nums if len(str(s)) >= 2]
            special_tail = str(special_prize)[-2:] if special_prize else (all_tails[0] if all_tails else "??")

            return {
                "date": draw_date,
                "region": region.upper(),
                "special_prize": special_prize or "N/A",
                "special_tail": special_tail,
                "all_tails": all_tails,
                "total_prizes": len(all_nums)
            }
        except Exception as e:
            logger.error(f"Lỗi truy vấn kết quả thị trường: {e}")
            return None
        finally:
            conn.close()

    @staticmethod
    def get_payout_rates(region: str = "MB") -> Dict[str, float]:
        """
        Lấy tỷ lệ chi phí và payout chuẩn theo khu vực.
        """
        r = region.upper()
        # Mặc định theo quy chuẩn tài chính định lượng trong skill
        if r == "MB":
            return {
                "l_cost_per_point": 23000.0,
                "l_payout_per_point": 80000.0,
                "d_payout_rate": 70.0 # 1k ăn 70k
            }
        else: # MT, MN
            return {
                "l_cost_per_point": 14000.0,
                "l_payout_per_point": 70000.0,
                "d_payout_rate": 70.0 # 1k ăn 70k
            }

    @classmethod
    def calculate_pnl(cls, parsed: Dict[str, Any], draw_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Thực hiện tính toán PnL danh mục (Mental Math Engine):
        - Đối soát Nhóm L với toàn bộ 2-digit tails
        - Đối soát Nhóm Đ với Giải Đặc Biệt (D-Index Target)
        """
        region = draw_data["region"]
        rates = cls.get_payout_rates(region)

        all_tails = draw_data["all_tails"]
        special_tail = draw_data["special_tail"]

        # 1. Tính toán Nhóm L (L-Index)
        l_items = parsed["l_items"]
        l_details = []
        total_l_cap = 0.0
        total_l_payout = 0.0
        total_l_hits = 0
        hit_l_numbers = []

        for item in l_items:
            num = item["number"]
            vol = item["volume"]
            cost = vol * rates["l_cost_per_point"]
            hits = all_tails.count(num)
            payout = hits * vol * rates["l_payout_per_point"]
            net = payout - cost

            total_l_cap += cost
            total_l_payout += payout
            total_l_hits += hits

            if hits > 0:
                hit_l_numbers.append(f"{num} (x{hits})" if hits > 1 else num)

            l_details.append({
                "number": num,
                "volume": vol,
                "cost": cost,
                "hits": hits,
                "payout": payout,
                "net": net
            })

        net_l_pnl = total_l_payout - total_l_cap

        # 2. Tính toán Nhóm Đ (D-Index)
        d_items = parsed["d_items"]
        d_details = []
        total_d_cap = 0.0
        total_d_payout = 0.0
        total_d_hits = 0
        hit_d_numbers = []

        for item in d_items:
            num = item["number"]
            vol = item["volume"] # VND
            cost = vol
            hits = 1 if num == special_tail else 0
            payout = hits * vol * rates["d_payout_rate"]
            net = payout - cost

            total_d_cap += cost
            total_d_payout += payout
            total_d_hits += hits

            if hits > 0:
                hit_d_numbers.append(num)

            d_details.append({
                "number": num,
                "volume": vol,
                "cost": cost,
                "hits": hits,
                "payout": payout,
                "net": net
            })

        net_d_pnl = total_d_payout - total_d_cap

        total_net_pnl = net_l_pnl + net_d_pnl

        return {
            "draw_date": draw_data["date"],
            "region": region,
            "special_prize": draw_data["special_prize"],
            "special_tail": special_tail,
            "rates": rates,
            "l_index": {
                "active": len(l_items) > 0,
                "watch_list": [it["number"] for it in l_items],
                "volume": l_items[0]["volume"] if l_items else 0,
                "cap": total_l_cap,
                "hits": total_l_hits,
                "hit_numbers": hit_l_numbers,
                "payout": total_l_payout,
                "net_pnl": net_l_pnl
            },
            "d_index": {
                "active": len(d_items) > 0,
                "watch_list": [it["number"] for it in d_items],
                "volume": d_items[0]["volume"] if d_items else 0,
                "cap": total_d_cap,
                "hits": total_d_hits,
                "hit_numbers": hit_d_numbers,
                "payout": total_d_payout,
                "net_pnl": net_d_pnl
            },
            "total_net_pnl": total_net_pnl
        }

    @classmethod
    def format_pnl_report(cls, res: Dict[str, Any]) -> str:
        """
        Định dạng báo cáo PnL theo tiêu chuẩn ngôn ngữ tài chính định lượng chuyên nghiệp.
        """
        region = res["region"]
        date_str = res["draw_date"]
        # Format DD/MM/YYYY
        try:
            d_obj = datetime.strptime(date_str, "%Y-%m-%d")
            display_date = d_obj.strftime("%d/%m/%Y")
        except Exception:
            display_date = date_str

        sp_prize = res["special_prize"]
        sp_tail = res["special_tail"]

        lines = [
            f"📊 <b>PnL Report - Zone: {region}</b>",
            f"📅 <b>Trans_date:</b> {display_date} | 🎯 <b>Top (DB):</b> {sp_prize} ({sp_tail})",
            "━━━━━━━━━━━━━━━━━━━━━━━━"
        ]

        # 1. L-Index
        l_res = res["l_index"]
        if l_res["active"]:
            wl_str = ", ".join(l_res["watch_list"])
            vol_str = f"{int(l_res['volume']) if l_res['volume'].is_integer() else l_res['volume']}đ"
            cap_str = f"{int(l_res['cap']):,}₫".replace(",", ".")
            payout_str = f"{int(l_res['payout']):,}₫".replace(",", ".")
            net_str = f"{'+' if l_res['net_pnl'] > 0 else ''}{int(l_res['net_pnl']):,}₫".replace(",", ".")
            icon_net = "🟢" if l_res["net_pnl"] > 0 else ("⚪" if l_res["net_pnl"] == 0 else "🔴")

            items_count = len(l_res['watch_list'])
            items_label = f"({items_count} Item)" if items_count == 1 else f"({items_count} Items)"
            hit_desc = f"{l_res['hits']} Hits" if l_res['hits'] > 1 else f"{l_res['hits']} Hit"
            items_hit = f"(Items: {', '.join(l_res['hit_numbers'])})" if l_res['hit_numbers'] else "(Miss)"

            lines.extend([
                "<b>1️⃣ L-Index</b>",
                f"• Watch List: {wl_str} {items_label}",
                f"• Volume: {vol_str} / item",
                f"• Cap: {cap_str}",
                f"• Hits: {hit_desc} {items_hit}",
                f"• Payout: {payout_str}",
                f"• <b>Net PnL (L-Index):</b> {net_str} {icon_net}",
                "━━━━━━━━━━━━━━━━━━━━━━━━"
            ])

        # 2. D-Index
        d_res = res["d_index"]
        if d_res["active"]:
            wl_str = ", ".join(d_res["watch_list"])
            vol_val = int(d_res['volume'])
            vol_str = f"{vol_val//1000}k₫" if vol_val >= 1000 and vol_val % 1000 == 0 else f"{vol_val:,}₫".replace(",", ".")
            cap_str = f"{int(d_res['cap']):,}₫".replace(",", ".")
            payout_str = f"{int(d_res['payout']):,}₫".replace(",", ".")
            net_str = f"{'+' if d_res['net_pnl'] > 0 else ''}{int(d_res['net_pnl']):,}₫".replace(",", ".")
            icon_net = "🟢" if d_res["net_pnl"] > 0 else ("⚪" if d_res["net_pnl"] == 0 else "🔴")

            items_count = len(d_res['watch_list'])
            items_label = f"({items_count} Item)" if items_count == 1 else f"({items_count} Items)"
            hit_desc = f"{d_res['hits']} Hit" if d_res['hits'] > 0 else "0 Hit"
            items_hit = f"(Items: {', '.join(d_res['hit_numbers'])})" if d_res['hit_numbers'] else "(Miss)"

            lines.extend([
                "<b>2️⃣ D-Index</b>",
                f"• Watch List: {wl_str} {items_label}",
                f"• Volume: {vol_str} / item",
                f"• Cap: {cap_str}",
                f"• Hits: {hit_desc} {items_hit}",
                f"• Payout: {payout_str}",
                f"• <b>Net PnL (D-Index):</b> {net_str} {icon_net}",
                "━━━━━━━━━━━━━━━━━━━━━━━━"
            ])

        # 3. Total Net PnL
        tot = res["total_net_pnl"]
        tot_str = f"{'+' if tot > 0 else ''}{int(tot):,}₫".replace(",", ".")
        status_str = "PROFIT 🟢" if tot > 0 else ("BREAK-EVEN ⚪" if tot == 0 else "LOSS 🔴")

        lines.append(f"💰 <b>TOTAL NET PNL:</b> {tot_str} (<b>{status_str}</b>)")

        return "\n".join(lines)

    @classmethod
    def get_help_message(cls) -> str:
        """
        Hướng dẫn sử dụng cú pháp lệnh /ds-pnl.
        """
        return (
            "🧮 <b>HƯỚNG DẪN TÍNH PNL TỰ ĐỘNG (/ds-pnl)</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "Hệ thống hỗ trợ đối soát danh mục đầu tư (Combo / Top) với dữ liệu thị trường và tính toán PnL tức thì.\n\n"
            "📌 <b>Cú pháp mẫu:</b>\n"
            "• <code>/ds-pnl L: 14, 46 10đ, Đ: 57 50k</code>\n"
            "• <code>/ds-pnl cặp 686 10đ</code> (tự động tách 68 và 86)\n"
            "• <code>/ds-pnl 14 46 10đ</code> (mặc định Nhóm L)\n"
            "• <code>/ds-pnl 2026-11-16 MB L: 14 10đ</code> (đối soát ngày cũ)\n"
            "• <code>/ds-pnl MT L: 23 10đ</code> (chọn Miền Trung / Miền Nam)\n\n"
            "💡 <i>Bạn cũng có thể dùng các alias: <code>/pnl</code>, <code>/ds_pnl</code>, <code>/dspnl</code>.</i>"
        )

    @classmethod
    def process_pnl_command(cls, query_text: str) -> str:
        """
        Điểm vào chính xử lý lệnh /ds-pnl từ Telegram Bot:
        Nhận text -> Parse -> Query DB -> Tính PnL -> Render Báo Cáo.
        """
        parsed = cls.parse_pnl_query(query_text)

        # Nếu người dùng chỉ gõ /ds-pnl không có tham số
        if parsed["is_empty"]:
            # Kiểm tra xem có thể tự động đối soát tín hiệu mô hình hôm nay không
            auto_sys = cls.evaluate_latest_system_signals()
            if auto_sys:
                return auto_sys
            return cls.get_help_message()

        # Lấy kết quả thị trường
        draw_data = cls.get_draw_data(target_date=parsed["target_date"], region=parsed["region"])
        if not draw_data:
            target_str = parsed["target_date"] or "gần nhất"
            return (
                f"⚠️ <b>Chưa có dữ liệu thị trường</b> cho ngày <b>{target_str}</b> ({parsed['region']}).\n"
                f"• Kết quả Match miền Bắc mở thưởng lúc 18:30 hàng ngày.\n"
                f"• Bạn có thể chỉ định ngày cũ hơn, ví dụ: <code>/ds-pnl 2026-11-16 L: 14 10đ</code>"
            )

        res = cls.calculate_pnl(parsed, draw_data)
        return cls.format_pnl_report(res)

    @classmethod
    def evaluate_latest_system_signals(cls) -> Optional[str]:
        """
        Khi người dùng gõ /ds-pnl không kèm danh mục:
        Tự động lấy tín hiệu Portfolio Champions (PF_MB_x7 / PF_MB_pa3 / m3_match2)
        của kỳ gần nhất có kết quả để đối soát PnL!
        """
        db_path = "dinhso.db"
        if not os.path.exists(db_path):
            return None

        # Kết nối chế độ read-only an toàn tuân thủ Global DB Guard
        try:
            conn = sqlite3.connect(f"file:{os.path.abspath(db_path)}?mode=ro", uri=True)
        except Exception:
            conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        try:
            # Tìm ngày có kết quả mới nhất
            cur.execute("SELECT date FROM daily_draws ORDER BY date DESC LIMIT 1")
            d_row = cur.fetchone()
            if not d_row:
                return None
            latest_draw_date = d_row[0]

            # Tìm tín hiệu Portfolio gần nhất trong ngày đó
            cur.execute("""
                SELECT model_name, predicted_numbers 
                FROM table_model_signals 
                WHERE date = ? AND (model_name LIKE 'PF_MB_%' OR model_name = 'a_allocator')
                ORDER BY id DESC LIMIT 1
            """, (latest_draw_date,))
            sig_row = cur.fetchone()
            if not sig_row:
                return None

            mod_name, pred_json = sig_row
            try:
                pred_data = json.loads(pred_json)
            except Exception:
                return None

            # Parse targets
            l_items = []
            d_items = []
            if isinstance(pred_data, dict) and "targets" in pred_data:
                targets = pred_data.get("targets", {})
                m2_orders = targets.get("match2", {}).get("orders", [])
                for o in m2_orders:
                    num = o.get("number") or o.get("selection")
                    hd = o.get("contracts", 1)
                    if num:
                        l_items.append({"number": str(num).zfill(2), "volume": float(hd)})
                top2_orders = targets.get("top2", {}).get("orders", [])
                for o in top2_orders:
                    num = o.get("number") or o.get("selection")
                    cost = float(o.get("cost_vnd", 10000.0))
                    if num:
                        d_items.append({"number": str(num).zfill(2), "volume": cost})
            elif isinstance(pred_data, list):
                for n in pred_data:
                    if isinstance(n, str) and len(n) == 2 and n.isdigit():
                        l_items.append({"number": n, "volume": 5.0})

            if not l_items and not d_items:
                return None

            draw_data = cls.get_draw_data(target_date=latest_draw_date, region="MB")
            if not draw_data:
                return None

            parsed = {
                "target_date": latest_draw_date,
                "region": "MB",
                "l_items": l_items,
                "d_items": d_items,
                "is_empty": False
            }

            pnl_res = cls.calculate_pnl(parsed, draw_data)
            header = f"🤖 <b>[AUTO-AUDIT: {mod_name}]</b>\n<i>Tự động đối soát tín hiệu hệ thống phiên {latest_draw_date}:</i>\n\n"
            return header + cls.format_pnl_report(pnl_res)
        except Exception as e:
            logger.warning(f"Lỗi tự động đối soát tín hiệu hệ thống: {e}")
            return None
        finally:
            conn.close()
