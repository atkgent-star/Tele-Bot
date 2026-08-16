import { useState, useEffect, useMemo } from 'react';
import { 
  Trophy, 
  TrendingUp, 
  TrendingDown, 
  AlertCircle, 
  Loader2, 
  Download, 
  EyeOff, 
  Activity, 
  ShieldCheck, 
  Layers, 
  Search, 
  SlidersHorizontal, 
  Sparkles, 
  ChevronDown, 
  ChevronUp, 
  Zap, 
  Calendar, 
  DollarSign, 
  Flame,
  CheckCircle2,
  Clock
} from 'lucide-react';
import { getLeaderboard } from '../services/api';
import Plot from 'react-plotly.js';
import PrudexRadarChart from './PrudexRadarChart';
import XAIReport from './XAIReport';
import { useChampions } from '../contexts/ChampionContext';

// --- Formatters & Utilities ---
const formatVND = (amount) => {
  return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(amount);
};

const formatModelDisplayName = (name) => {
  if (!name) return '—';
  let cleaned = name.replace(/^champion_\d+_/, '').replace(/_win_-?\d+(_[a-f0-9]+)?$/, '');
  // Human readable stream names
  if (cleaned.includes('m1_match2')) return 'Match 2 (M1)';
  if (cleaned.includes('m2_match2')) return 'Match 2 (M2)';
  if (cleaned.includes('m3_match2')) return 'Match 2 (M3)';
  if (cleaned.includes('m1_combo2')) return 'Combo 2 (M1)';
  if (cleaned.includes('m2_combo2')) return 'Combo 2 (M2)';
  if (cleaned.includes('m2_top2')) return 'Top 2 (M2)';
  if (cleaned.includes('m1_top2')) return 'Top 2 (M1)';
  if (cleaned.includes('m3_top2')) return 'Top 2 (M3)';
  if (cleaned.includes('m1_top3')) return 'Top 3 (M1)';
  if (cleaned.includes('m1_match3')) return 'Match 3 (M1)';
  if (cleaned.includes('vip_ensemble')) return 'VIP Ensemble Meta';

  return cleaned;
};


const handleDownloadCSV = (champ) => {
  if (!champ.daily_pnl_series || champ.daily_pnl_series.length === 0) {
    alert("Không có dữ liệu PnL series cho model này.");
    return;
  }
  
  const headers = ["Date", "PnL(VND)"];
  const rows = champ.daily_pnl_series.map(row => `${row.date},${row.pnl}`);
  const csvContent = "data:text/csv;charset=utf-8," + [headers.join(","), ...rows].join("\n");
  
  const encodedUri = encodeURI(csvContent);
  const link = document.createElement("a");
  link.setAttribute("href", encodedUri);
  link.setAttribute("download", `${champ.name}_pnl_report.csv`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
};

const getRankBadge = (rank) => {
  if (rank === 1) {
    return (
      <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-yellow-300 via-amber-500 to-yellow-600 text-black font-black text-sm flex items-center justify-center shadow-lg shadow-amber-500/20 border border-yellow-200">
        🥇
      </div>
    );
  }
  if (rank === 2) {
    return (
      <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-slate-200 via-gray-400 to-slate-500 text-black font-black text-sm flex items-center justify-center shadow-md shadow-gray-400/20 border border-slate-200">
        🥈
      </div>
    );
  }
  if (rank === 3) {
    return (
      <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-amber-600 via-orange-700 to-amber-800 text-white font-black text-sm flex items-center justify-center shadow-md shadow-orange-700/20 border border-amber-500">
        🥉
      </div>
    );
  }
  return (
    <div className="w-7 h-7 rounded-lg bg-[#24242d] text-gray-400 font-bold text-xs flex items-center justify-center border border-[#33333f]">
      #{rank}
    </div>
  );
};

// Hàm format tiền tệ thông minh (VNĐ / K / M / Tỷ)
export const formatPnLDisplay = (val, showSign = true) => {
  if (val === undefined || val === null) return '—';
  const num = Number(val);
  if (isNaN(num)) return '—';
  const sign = showSign ? (num > 0 ? '+' : (num < 0 ? '-' : '')) : (num < 0 ? '-' : '');
  const abs = Math.abs(num);
  
  if (abs >= 1_000_000_000) {
    return `${sign}${(abs / 1_000_000_000).toFixed(2)} Tỷ ₫`;
  }
  if (abs >= 1_000_000) {
    return `${sign}${(abs / 1_000_000).toFixed(2)}M ₫`;
  }
  if (abs >= 100_000) {
    return `${sign}${(abs / 1_000).toFixed(0)}K ₫`;
  }
  if (abs >= 1_000) {
    return `${sign}${(abs / 1_000).toFixed(1)}K ₫`;
  }
  return `${sign}${abs.toFixed(0)}K ₫`;
};

// Chuẩn hóa màu sắc Drawdown theo % rủi ro khoa học
const getDrawdownRiskInfo = (champ) => {
  const rawDd = champ.threshold_meta?.max_dd ?? champ.max_dd;
  const maxDdVal = Number(champ.max_drawdown || 0);
  const capital = Number(champ.actual_capital_required || 20000000);
  
  let ddPct = 0;
  if (rawDd !== undefined && rawDd > 0) {
    ddPct = rawDd > 1.0 ? rawDd : rawDd * 100.0;
  } else if (maxDdVal > 0 && capital > 0) {
    ddPct = (maxDdVal / capital) * 100.0;
    if (ddPct > 100) ddPct = (maxDdVal / 10000.0);
  }
  
  let ddLabel = '';
  if (maxDdVal >= 1_000_000) {
    ddLabel = `${(maxDdVal / 1_000_000).toFixed(1)}M ₫`;
  } else if (maxDdVal >= 1_000) {
    ddLabel = `${(maxDdVal / 1_000).toFixed(0)}K ₫`;
  } else {
    ddLabel = `${maxDdVal} ₫`;
  }
  
  const displayLabel = `${ddLabel} (-${ddPct.toFixed(1)}%)`;

  if (ddPct < 15) {
    return {
      label: displayLabel,
      badgeClass: 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 font-medium',
      riskLevel: 'Thấp (An toàn)',
      dotColor: 'bg-emerald-400'
    };
  }
  if (ddPct < 35) {
    return {
      label: displayLabel,
      badgeClass: 'bg-amber-500/10 text-amber-400 border border-amber-500/30 font-medium',
      riskLevel: 'Trung bình',
      dotColor: 'bg-amber-400'
    };
  }
  return {
    label: displayLabel,
    badgeClass: 'bg-rose-500/10 text-rose-400 border border-rose-500/30 font-semibold',
    riskLevel: 'Cao (Cần vốn lớn)',
    dotColor: 'bg-rose-400'
  };
};


// --- Sub-Components ---
function ChampionRow({ champ, idx, isExpanded, onToggleExpand }) {
  const rank = champ.rank || (idx + 1);
  const pnlPositive = (champ.net_pnl || 0) >= 0;
  const isLive = Boolean(champ.is_live_active || (champ.live_trade_15d && champ.live_trade_15d.n_days > 0));
  const ddInfo = getDrawdownRiskInfo(champ);

  // Memoize equity curve data
  const equityData = useMemo(() => {
    if (!champ.daily_pnl_series || champ.daily_pnl_series.length === 0) return null;
    let currentEquity = 0;
    const x = [];
    const y = [];
    for (const d of champ.daily_pnl_series) {
      x.push(d.date);
      currentEquity += d.pnl;
      y.push(currentEquity);
    }
    return { x, y };
  }, [champ.daily_pnl_series]);

  return (
    <>
      <tr
        onClick={onToggleExpand}
        className={`border-b border-[#252530] transition-all duration-200 cursor-pointer ${
          isExpanded ? 'bg-[#1e1e27]' : 'hover:bg-[#1a1a23]'
        }`}
      >
        {/* Cột 1: Hạng */}
        <td className="px-4 py-3.5">
          <div className="flex items-center gap-2">
            {getRankBadge(rank)}
          </div>
        </td>

        {/* Cột 2: Mô Hình & Trạng Thái */}
        <td className="px-4 py-3.5">
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-semibold text-gray-100 text-sm tracking-wide">
                {formatModelDisplayName(champ.name)}
              </span>
              {(champ.cpcv_certified || champ.threshold_meta?.cpcv_certified) && (
                <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-purple-500/15 border border-purple-500/40 text-purple-300">
                  CPCV 10Y
                </span>
              )}
            </div>

            <div className="flex items-center gap-2 text-xs">
              <span className="text-gray-500 font-mono text-[11px]">{champ.region || 'MB'}</span>
              <span className="text-gray-700">•</span>
              
              {isLive ? (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                  Live {champ.live_trade_15d?.n_days || 28} ngày
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-blue-500/10 text-blue-400 border border-blue-500/20">
                  <span className="w-1.5 h-1.5 rounded-full bg-blue-400"></span>
                  Khảo Thí 5Y (Lab)
                </span>
              )}
            </div>
          </div>
        </td>

        {/* Cột 3: Khảo Thí (WFO Holdout) */}
        <td className="px-4 py-3.5 text-right">
          <div className="flex flex-col items-end">
            <span className={`font-mono font-bold text-xs ${
              (champ.wfo_holdout_pnl ?? champ.net_pnl ?? 0) >= 0 ? 'text-purple-300' : 'text-rose-400'
            }`}>
              {formatPnLDisplay(champ.wfo_holdout_pnl ?? champ.net_pnl)}
            </span>
            <span className="text-[11px] text-gray-500 font-mono">
              Win {champ.win_rate !== undefined ? `${champ.win_rate.toFixed(1)}%` : '—'}
            </span>
          </div>
        </td>

        {/* Cột 4: Thực Chiến (Live Trade) */}
        <td className="px-4 py-3.5 text-right">
          {isLive && champ.live_trade_15d ? (
            <div className="flex flex-col items-end">
              <span className={`font-mono font-bold text-xs ${
                champ.live_trade_15d.pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'
              }`}>
                {champ.live_trade_15d.n_bets > 0 
                  ? formatPnLDisplay(champ.live_trade_15d.pnl) 
                  : '+0K ₫'}
              </span>
              <span className="text-[11px] text-emerald-500/80 font-mono">
                {champ.live_trade_15d.n_bets > 0 
                  ? `Hit ${champ.live_trade_15d.win_rate}% (${champ.live_trade_15d.n_wins}/${champ.live_trade_15d.n_bets})`
                  : 'Sẵn sàng phiên tối nay'}
              </span>
            </div>
          ) : (
            <span className="text-gray-600 text-xs italic">Chưa kích hoạt</span>
          )}
        </td>


        {/* Cột 5: Tổng Net PnL */}
        <td className="px-4 py-3.5 text-right">
          <div className="flex items-center justify-end gap-1.5">
            {pnlPositive ? (
              <TrendingUp size={16} className="text-emerald-400" />
            ) : (
              <TrendingDown size={16} className="text-rose-400" />
            )}
            <span className={`font-mono font-extrabold text-sm ${
              pnlPositive ? 'text-emerald-400' : 'text-rose-400'
            }`}>
              {formatPnLDisplay(champ.net_pnl)}
            </span>
          </div>
        </td>


        {/* Cột 6: Quản Trị Rủi Ro (Max Drawdown) */}
        <td className="px-4 py-3.5 text-center">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-mono" title={`Mức độ rủi ro: ${ddInfo.riskLevel}`}>
            <span className={`w-1.5 h-1.5 rounded-full ${ddInfo.dotColor}`}></span>
            <span className={ddInfo.badgeClass}>{ddInfo.label}</span>
          </div>
        </td>

        {/* Cột 7: Điểm PRUDEX */}
        <td className="px-4 py-3.5 text-center">
          <span className="px-2.5 py-1 rounded-lg bg-purple-500/10 border border-purple-500/20 text-purple-300 font-bold font-mono text-xs">
            {champ.prudex_score !== undefined ? champ.prudex_score.toFixed(2) : '—'}
          </span>
        </td>

        {/* Cột 8: Số Chốt Dự Báo / Cặp Combo */}
        <td className="px-4 py-3.5">
          {(() => {
            const nums = champ.numbers || [];
            if (nums.length === 0) {
              return (
                <div className="flex justify-center">
                  <span className="text-gray-600 text-xs italic">Đang cập nhật</span>
                </div>
              );
            }
            
            const nameLower = (champ.name || '').toLowerCase();
            const streamLower = (champ.stream_type || '').toLowerCase();
            const isCombo2 = nameLower.includes('combo2') || nameLower.includes('cb2') || streamLower.includes('combo2') || streamLower.includes('cb2');
            const isCombo3 = nameLower.includes('combo3') || nameLower.includes('cb3') || streamLower.includes('combo3') || streamLower.includes('cb3');

            if (isCombo2) {
              const pairs = [];
              for (let i = 0; i < nums.length; i++) {
                for (let j = i + 1; j < nums.length; j++) {
                  pairs.push(`${String(nums[i]).padStart(2, '0')}-${String(nums[j]).padStart(2, '0')}`);
                }
              }
              return (
                <div className="flex flex-wrap gap-1 justify-center items-center max-w-[260px] mx-auto py-1">
                  {pairs.map((pair, i) => (
                    <span
                      key={i}
                      className="px-1.5 py-0.5 flex items-center justify-center rounded-md bg-[#14141c] border border-amber-500/50 text-amber-300 font-bold text-[11px] shadow-sm font-mono tracking-tight hover:border-amber-400 hover:scale-105 transition-all cursor-default"
                      title={`Cặp Combo 2 #${i + 1}: ${pair}`}
                    >
                      {pair}
                    </span>
                  ))}
                </div>
              );
            }

            if (isCombo3) {
              const triplets = [];
              for (let i = 0; i < nums.length; i++) {
                for (let j = i + 1; j < nums.length; j++) {
                  for (let k = j + 1; k < nums.length; k++) {
                    triplets.push(`${nums[i]}-${nums[j]}-${nums[k]}`);
                  }
                }
              }
              return (
                <div className="flex flex-wrap gap-1 justify-center items-center max-w-[260px] mx-auto py-1">
                  {triplets.map((trip, i) => (
                    <span
                      key={i}
                      className="px-1.5 py-0.5 flex items-center justify-center rounded-md bg-[#14141c] border border-amber-500/50 text-amber-300 font-bold text-[10px] shadow-sm font-mono tracking-tight hover:border-amber-400 hover:scale-105 transition-all cursor-default"
                      title={`Bộ Combo 3 #${i + 1}: ${trip}`}
                    >
                      {trip}
                    </span>
                  ))}
                </div>
              );
            }

            const is3D = nameLower.includes('3') || streamLower.includes('3');
            return (
              <div className="flex flex-wrap gap-1 justify-center items-center max-w-[260px] mx-auto py-1">
                {nums.map((n, i) => (
                  <span
                    key={i}
                    className={`flex items-center justify-center rounded-lg bg-[#14141c] border shadow-sm font-mono font-bold ${
                      is3D 
                        ? 'px-2 py-1 border-sky-500/40 text-sky-300 text-xs' 
                        : 'w-7 h-7 border-amber-500/40 text-amber-300 text-xs'
                    }`}
                  >
                    {String(n).padStart(is3D ? 3 : 2, '0')}
                  </span>
                ))}
              </div>
            );
          })()}
        </td>



        {/* Cột 9: Nút mở rộng */}
        <td className="px-2 py-3.5 text-center text-gray-500">
          {isExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </td>
      </tr>

      {/* Expanded Row: Bento Grid Chi Tiết */}
      {isExpanded && (
        <tr className="bg-[#121217]">
          <td colSpan={9} className="px-6 py-6 border-b border-[#2e2e3a]">
            <div className="flex flex-col gap-6 animate-fadeIn">
              {/* Header chi tiết */}
              <div className="flex flex-wrap items-center justify-between gap-4 pb-3 border-b border-[#252530]">
                <div className="flex items-center gap-3">
                  <div className="p-2 rounded-lg bg-purple-500/10 text-purple-400 border border-purple-500/20">
                    <Sparkles size={18} />
                  </div>
                  <div>
                    <h4 className="text-base font-bold text-gray-100">{champ.name}</h4>
                    <p className="text-xs text-gray-400">Kiến trúc: {champ.model_type || 'WFO Machine Learning'} • Khung thời gian: {champ.date_range || '5 Năm Lịch Sử'}</p>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <button 
                    onClick={(e) => { e.stopPropagation(); handleDownloadCSV(champ); }}
                    className="px-3 py-1.5 bg-[#252530] hover:bg-[#303040] border border-[#3e3e50] text-gray-200 rounded-lg text-xs font-medium transition-colors flex items-center gap-1.5"
                  >
                    <Download size={14} />
                    Xuất CSV Lịch Sử
                  </button>
                </div>
              </div>

              {/* Banner Chi Tiết Toàn Bộ Cặp Combo / Số Chốt Hôm Nay */}
              {champ.numbers && champ.numbers.length > 0 && (
                <div className="p-3 bg-[#171720] rounded-xl border border-amber-500/30 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                      {(champ.name || '').toLowerCase().includes('combo2') || (champ.stream_type || '').toLowerCase().includes('combo2') ? 'Chi Tiết 10 Cặp Combo 2 Hôm Nay' : 'Dàn Số Chốt Hôm Nay'}
                    </span>
                    <span className="text-xs text-gray-400 font-mono">
                      (Dàn số hạt nhân: {champ.numbers.join(', ')})
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5 items-center">
                    {(() => {
                      const nums = champ.numbers;
                      const isCb2 = (champ.name || '').toLowerCase().includes('combo2') || (champ.stream_type || '').toLowerCase().includes('combo2');
                      if (isCb2) {
                        const pairs = [];
                        for (let i = 0; i < nums.length; i++) {
                          for (let j = i + 1; j < nums.length; j++) {
                            pairs.push(`${String(nums[i]).padStart(2, '0')}-${String(nums[j]).padStart(2, '0')}`);
                          }
                        }
                        return pairs.map((pair, idx) => (
                          <span key={idx} className="px-2 py-1 bg-[#121217] border border-amber-500/40 text-amber-300 text-xs font-bold font-mono rounded-lg shadow-sm">
                            #{idx + 1}: [{pair}]
                          </span>
                        ));
                      }
                      return nums.map((num, idx) => (
                        <span key={idx} className="w-8 h-8 flex items-center justify-center bg-[#121217] border border-amber-500/40 text-amber-300 text-sm font-bold font-mono rounded-lg shadow-sm">
                          {num}
                        </span>
                      ));
                    })()}
                  </div>
                </div>
              )}


              {/* Bento Grid 4 Khối */}
              <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
                {/* Khối 1: PRUDEX Compass */}
                <div className="col-span-1 bg-[#171720] p-4 rounded-xl border border-[#262633] flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between mb-3">
                      <h5 className="text-xs font-bold text-purple-400 uppercase tracking-wider flex items-center gap-1.5">
                        <Activity size={14} />
                        PRUDEX Compass
                      </h5>
                      <span className="text-xs font-bold text-purple-300 bg-purple-500/20 px-2 py-0.5 rounded-full border border-purple-500/30 font-mono">
                        {champ.prudex_score?.toFixed(2)}/100
                      </span>
                    </div>
                    <div className="h-44 flex items-center justify-center">
                      <PrudexRadarChart data={champ.prudex_details} />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2 mt-2 pt-2 border-t border-[#252530] text-[11px] font-mono">
                    <div className="text-gray-400">Sinh lời: <span className="text-purple-300 font-bold">{champ.prudex_details?.profitability ?? 0}/30</span></div>
                    <div className="text-gray-400">Quản trị: <span className="text-purple-300 font-bold">{champ.prudex_details?.risk_control ?? 0}/20</span></div>
                    <div className="text-gray-400">Nhất quán: <span className="text-purple-300 font-bold">{champ.prudex_details?.consistency ?? 0}/20</span></div>
                    <div className="text-gray-400">Hồi phục: <span className="text-purple-300 font-bold">{champ.prudex_details?.recovery ?? 0}/20</span></div>
                  </div>
                </div>

                {/* Khối 2: Khảo Thí 10 Năm (Holdout / CPCV) */}
                <div className="col-span-1 bg-[#171720] p-4 rounded-xl border border-[#262633]">
                  <div className="flex items-center justify-between mb-3">
                    <h5 className="text-xs font-bold text-blue-400 uppercase tracking-wider flex items-center gap-1.5">
                      <ShieldCheck size={14} />
                      Khảo Thí Lịch Sử (Holdout)
                    </h5>
                    {(champ.cpcv_certified || champ.threshold_meta?.cpcv_certified) && (
                      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-blue-500/20 text-blue-300 border border-blue-500/30">
                        Two-Tier Gate
                      </span>
                    )}
                  </div>

                  <div className="space-y-2.5 text-xs text-gray-300">
                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">PnL Lịch Sử:</span>
                      <span className="font-mono font-bold text-purple-300">
                        {formatPnLDisplay(champ.wfo_holdout_pnl ?? champ.net_pnl)}
                      </span>

                    </div>
                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">Vốn Thực Tế Cần:</span>
                      <span className="font-mono text-rose-400 font-semibold">
                        {champ.actual_capital_required ? formatVND(champ.actual_capital_required) : 'N/A'}
                      </span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">Lệnh Phân Bổ / Số Hit:</span>
                      <span className="font-mono font-semibold text-gray-200">
                        {champ.n_bets || 0} / {champ.n_wins || 0} ({champ.win_rate || 0}%)
                      </span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">Lệnh TB / Ngày:</span>
                      <span className="font-mono text-gray-300">{champ.avg_bets_per_day || '—'}</span>
                    </div>
                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">Chuỗi Thắng / Thua Max:</span>
                      <span className="font-mono">
                        <span className="text-emerald-400 font-bold">{champ.max_win_streak || 0}W</span>
                        <span className="text-gray-600 mx-1">/</span>
                        <span className="text-rose-400 font-bold">{champ.max_lose_streak || 0}L</span>
                      </span>
                    </div>
                    <div className="flex justify-between py-1">
                      <span className="text-gray-400">Lần Thắng Gần Nhất:</span>
                      <span className="font-mono text-emerald-400 font-medium">{champ.last_win_date || 'N/A'}</span>
                    </div>
                  </div>
                </div>

                {/* Khối 3: Giao Dịch Thực Chiến (Live Production) */}
                <div className="col-span-1 bg-[#171720] p-4 rounded-xl border border-[#262633]">
                  <div className="flex items-center justify-between mb-3">
                    <h5 className="text-xs font-bold text-amber-400 uppercase tracking-wider flex items-center gap-1.5">
                      <Flame size={14} />
                      Thực Chiến (Live Trading)
                    </h5>
                    {isLive && (
                      <span className="text-[9px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                        Đang Chạy Live
                      </span>
                    )}
                  </div>

                  {isLive && champ.live_trade_15d ? (
                    <div className="space-y-2.5 text-xs text-gray-300">
                      <div className="flex justify-between py-1 border-b border-[#252530]">
                        <span className="text-gray-400">Net PnL Thực Tế:</span>
                        <span className={`font-mono font-extrabold ${champ.live_trade_15d.pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {formatPnLDisplay(champ.live_trade_15d.pnl)}
                        </span>
                      </div>

                      <div className="flex justify-between py-1 border-b border-[#252530]">
                        <span className="text-gray-400">Lệnh Phân Bổ / Hit:</span>
                        <span className="font-mono font-semibold text-gray-200">
                          {champ.live_trade_15d.n_bets} / {champ.live_trade_15d.n_wins} lệnh
                        </span>
                      </div>
                      <div className="flex justify-between py-1 border-b border-[#252530]">
                        <span className="text-gray-400">Tỷ Lệ Khớp (Hit Rate):</span>
                        <span className="font-mono font-bold text-emerald-400">
                          {champ.live_trade_15d.win_rate}%
                        </span>
                      </div>
                      <div className="flex justify-between py-1 border-b border-[#252530]">
                        <span className="text-gray-400">Ngày Trade / Thắng:</span>
                        <span className="font-mono text-gray-300">
                          {champ.live_trade_15d.n_days} / {champ.live_trade_15d.n_win_days} ngày ({champ.live_trade_15d.win_days_rate}%)
                        </span>
                      </div>
                      <div className="flex justify-between py-1 border-b border-[#252530]">
                        <span className="text-gray-400">Chu kỳ Live:</span>
                        <span className="font-mono text-[10px] text-gray-400">{champ.live_trade_15d.date_range}</span>
                      </div>
                      <div className="mt-2 p-2 bg-emerald-500/10 border border-emerald-500/20 rounded-lg text-[11px] text-emerald-300/80 leading-relaxed">
                        ✓ Số liệu giao dịch thực tế lấy trực tiếp từ hệ thống Live Grading DB.
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-col items-center justify-center h-48 text-center p-4 bg-[#14141c] rounded-lg border border-[#252530]">
                      <Clock size={28} className="text-gray-600 mb-2" />
                      <p className="text-xs font-semibold text-gray-300">Chưa Kích Hoạt Thực Chiến</p>
                      <p className="text-[11px] text-gray-500 mt-1 leading-relaxed">
                        Mô hình này đang được lưu giữ trong kho Khảo Thí (Holdout 5Y-10Y) để nghiên cứu và dự phòng.
                      </p>
                    </div>
                  )}
                </div>

                {/* Khối 4: XAI Feature Importance */}
                <div className="col-span-1 bg-[#171720] p-4 rounded-xl border border-[#262633]">
                  <XAIReport features={champ.xai_features} />
                </div>
              </div>

              {/* Biểu đồ Equity Curve */}
              {equityData && (
                <div className="bg-[#171720] p-4 rounded-xl border border-[#262633]">
                  <div className="flex items-center justify-between mb-2">
                    <h5 className="text-xs font-bold text-gray-300 uppercase tracking-wider flex items-center gap-1.5">
                      <TrendingUp size={14} className="text-purple-400" />
                      Đường Cong Tăng Trưởng Vốn (Cumulative Equity Curve)
                    </h5>
                    <span className="text-xs text-gray-500 font-mono">
                      Chuỗi {champ.daily_pnl_series?.length || 0} điểm giao dịch
                    </span>
                  </div>
                  
                  <div className="w-full h-52 rounded-lg overflow-hidden bg-[#121217]">
                    <Plot
                      data={[
                        {
                          x: equityData.x,
                          y: equityData.y,
                          type: 'scatter',
                          mode: 'lines',
                          fill: 'tozeroy',
                          marker: { color: '#8b5cf6' },
                          line: { color: '#a78bfa', width: 2 }
                        }
                      ]}
                      layout={{
                        autosize: true,
                        margin: { l: 45, r: 20, t: 10, b: 30 },
                        paper_bgcolor: 'rgba(0,0,0,0)',
                        plot_bgcolor: 'rgba(0,0,0,0)',
                        xaxis: { showgrid: false, zeroline: false, tickfont: { color: '#6b7280', size: 10 } },
                        yaxis: { showgrid: true, gridcolor: '#252532', zeroline: true, zerolinecolor: '#3e3e50', tickfont: { color: '#6b7280', size: 10 } },
                        hovermode: 'x unified'
                      }}
                      useResizeHandler={true}
                      style={{ width: '100%', height: '100%' }}
                      config={{ displayModeBar: false }}
                    />
                  </div>
                </div>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

// --- Main Component ---
export default function Leaderboard() {
  const [data, setData] = useState({ date: null, champions: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [expanded, setExpanded] = useState(null);
  
  // Filters & Controls
  const [selectedStream, setSelectedStream] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL'); // ALL, LIVE, HOLDOUT
  const [sortBy, setSortBy] = useState('NET_PNL'); // NET_PNL, PRUDEX, WIN_RATE, MIN_DD
  const [searchQuery, setSearchQuery] = useState('');

  // Champion visibility context
  const { setAllChampions, isVisible } = useChampions();

  useEffect(() => {
    const fetchLeaderboard = async (isBackground = false) => {
      try {
        if (!isBackground) {
          setLoading(true);
        }
        const res = await getLeaderboard();
        if (res.data) {
          setData(res.data);
          if (res.data.champions && res.data.champions.length > 0) {
            setAllChampions(res.data.champions);
          }
        }
      } catch (err) {
        if (!isBackground) {
          setError('Không thể tải dữ liệu Leaderboard. Kiểm tra Backend đang chạy.');
        }
        console.error('[Leaderboard] Lỗi:', err);
      } finally {
        if (!isBackground) {
          setLoading(false);
        }
      }
    };
    
    fetchLeaderboard(false);
    const handleRefresh = () => fetchLeaderboard(true);
    window.addEventListener('dashboard_refresh', handleRefresh);
    return () => {
      window.removeEventListener('dashboard_refresh', handleRefresh);
    };
  }, []);


  const allChampions = data.champions || [];

  // Filtered & Sorted Champions
  const processedChampions = useMemo(() => {
    return allChampions
      .filter(c => {
        // Stream Filter

        if (selectedStream === 'ALL') return true;
        const name = (c.name || '').toLowerCase();
        if (selectedStream === 'MATCH2') return name.includes('match2');
        if (selectedStream === 'TOP2') return name.includes('top2');
        if (selectedStream === 'COMBO2') return name.includes('combo2') || name.includes('combo');
        if (selectedStream === 'TOP3_MATCH3') return name.includes('top3') || name.includes('match3');
        return true;
      })
      .filter(c => {
        // Status Filter
        if (statusFilter === 'ALL') return true;
        const isLive = Boolean(c.is_live_active || (c.live_trade_15d && c.live_trade_15d.n_days > 0));
        if (statusFilter === 'LIVE') return isLive;
        if (statusFilter === 'HOLDOUT') return !isLive;
        return true;
      })
      .filter(c => {
        // Search Query
        if (!searchQuery.trim()) return true;
        const q = searchQuery.toLowerCase();
        return (
          (c.name && c.name.toLowerCase().includes(q)) ||
          (c.model_type && c.model_type.toLowerCase().includes(q)) ||
          (c.stream_type && c.stream_type.toLowerCase().includes(q))
        );
      })
      .sort((a, b) => {
        // Sort Rules
        if (sortBy === 'NET_PNL') return (b.net_pnl || 0) - (a.net_pnl || 0);
        if (sortBy === 'PRUDEX') return (b.prudex_score || 0) - (a.prudex_score || 0);
        if (sortBy === 'WIN_RATE') return (b.win_rate || 0) - (a.win_rate || 0);
        if (sortBy === 'MIN_DD') return (a.max_drawdown || 999999) - (b.max_drawdown || 999999);
        return 0;
      });
  }, [allChampions, isVisible, selectedStream, statusFilter, sortBy, searchQuery]);

  // Overall KPI Metrics
  const kpis = useMemo(() => {
    const totalChamps = allChampions.length;
    const liveChamps = allChampions.filter(c => c.is_live_active || (c.live_trade_15d && c.live_trade_15d.n_days > 0));
    const totalLivePnl = liveChamps.reduce((sum, c) => sum + (c.live_trade_15d?.pnl || 0), 0);
    const topChamp = allChampions[0] || null;
    const maxReqCapital = Math.max(...allChampions.map(c => c.actual_capital_required || 0), 0);

    return {
      totalChamps,
      liveCount: liveChamps.length,
      totalLivePnl,
      topChamp,
      maxReqCapital
    };
  }, [allChampions]);

  if (loading) return (
    <div className="flex flex-col items-center justify-center h-72 text-gray-400 gap-3">
      <Loader2 size={32} className="animate-spin text-purple-400" />
      <span className="text-sm font-medium">Đang đồng bộ dữ liệu Leaderboard & Kho Chiến Thuật...</span>
    </div>
  );

  if (error) return (
    <div className="flex items-center gap-3 p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400">
      <AlertCircle size={20} />
      <span>{error}</span>
    </div>
  );

  const hiddenCount = allChampions.length - allChampions.filter(c => isVisible(c.name)).length;

  return (
    <div className="space-y-6">
      {/* 1. Header & KPI Ribbon */}
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-amber-500/15 text-amber-400 border border-amber-500/30">
              <Trophy size={24} />
            </div>
            <div>
              <h2 className="text-xl font-extrabold text-gray-100 tracking-tight">Bảng Xếp Hạng AI Champions</h2>
              <p className="text-xs text-gray-400">Kho vũ khí định lượng • Chuẩn hóa Khảo Thí 10 Năm CPCV & Giao Dịch Thực Chiến</p>
            </div>
          </div>

          {data.date && (
            <div className="flex items-center gap-2 text-xs text-gray-400 bg-[#171720] border border-[#2a2a38] px-3.5 py-1.5 rounded-full">
              <Calendar size={13} className="text-purple-400" />
              <span>Kỳ đối soát: <strong className="text-gray-200">{data.date}</strong></span>
            </div>
          )}
        </div>

        {/* 4 Thẻ KPI Tóm Tắt */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-[#171720] p-4 rounded-xl border border-[#252533] flex items-center gap-3.5">
            <div className="p-3 rounded-lg bg-amber-500/15 text-amber-400 border border-amber-500/30">
              <Trophy size={20} />
            </div>
            <div>
              <p className="text-[11px] text-gray-400 font-medium">Quán Quân Dẫn Đầu</p>
              <p className="text-sm font-bold text-gray-100 truncate max-w-[150px]">
                {kpis.topChamp ? formatModelDisplayName(kpis.topChamp.name) : '—'}
              </p>
              <p className="text-xs text-amber-400 font-mono font-semibold mt-0.5">
                PRUDEX: {kpis.topChamp?.prudex_score?.toFixed(2) || '—'}
              </p>
            </div>
          </div>

          <div className="bg-[#171720] p-4 rounded-xl border border-[#252533] flex items-center gap-3.5">
            <div className="p-3 rounded-lg bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
              <Flame size={20} />
            </div>
            <div>
              <p className="text-[11px] text-gray-400 font-medium">Thực Chiến Live</p>
              <p className="text-base font-extrabold text-emerald-400 font-mono">
                {kpis.liveCount} <span className="text-xs font-normal text-gray-400">mô hình</span>
              </p>
              <p className={`text-xs font-mono font-semibold mt-0.5 ${kpis.totalLivePnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                Net: {kpis.totalLivePnl >= 0 ? '+' : ''}{kpis.totalLivePnl}K
              </p>
            </div>
          </div>

          <div className="bg-[#171720] p-4 rounded-xl border border-[#252533] flex items-center gap-3.5">
            <div className="p-3 rounded-lg bg-blue-500/15 text-blue-400 border border-blue-500/30">
              <Layers size={20} />
            </div>
            <div>
              <p className="text-[11px] text-gray-400 font-medium">Kho Khảo Thí (Holdout)</p>
              <p className="text-base font-extrabold text-blue-400 font-mono">
                {kpis.totalChamps} <span className="text-xs font-normal text-gray-400">Champions</span>
              </p>
              <p className="text-xs text-blue-300/80 font-mono mt-0.5">
                Chuẩn hóa WFO 5Y - 10Y
              </p>
            </div>
          </div>

          <div className="bg-[#171720] p-4 rounded-xl border border-[#252533] flex items-center gap-3.5">
            <div className="p-3 rounded-lg bg-purple-500/15 text-purple-400 border border-purple-500/30">
              <ShieldCheck size={20} />
            </div>
            <div>
              <p className="text-[11px] text-gray-400 font-medium">Vốn An Toàn Tối Đa</p>
              <p className="text-base font-extrabold text-purple-300 font-mono">
                {formatVND(kpis.maxReqCapital)}
              </p>
              <p className="text-xs text-purple-400/80 mt-0.5">
                Bảo vệ Drawdown 99%
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* 2. Bộ Lọc & Điều Khiển Bảng */}
      <div className="bg-[#171720] p-4 rounded-xl border border-[#252533] space-y-3">
        {/* Hàng 1: Stream Tabs + Search */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            {[
              { id: 'ALL', label: 'Tất Cả Phân Hệ' },
              { id: 'MATCH2', label: 'Match 2 (2D Density)' },
              { id: 'TOP2', label: 'Top 2 (Tail 2D)' },
              { id: 'COMBO2', label: 'Combo 2 (Pair Trading)' },
              { id: 'TOP3_MATCH3', label: 'Top 3 / Match 3 (3D Pool)' }
            ].map(tab => (

              <button
                key={tab.id}
                onClick={() => setSelectedStream(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                  selectedStream === tab.id
                    ? 'bg-purple-600 text-white shadow-md shadow-purple-600/30'
                    : 'bg-[#1e1e28] text-gray-400 hover:text-gray-200 hover:bg-[#262633]'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="relative min-w-[220px]">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" />
            <input
              type="text"
              placeholder="Tìm theo tên mô hình..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 bg-[#121217] border border-[#2a2a38] rounded-lg text-xs text-gray-200 placeholder-gray-500 focus:outline-none focus:border-purple-500 transition-colors"
            />
          </div>
        </div>

        {/* Hàng 2: Trạng thái Live/Holdout + Sắp Xếp */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#22222d] text-xs">
          <div className="flex items-center gap-2">
            <span className="text-gray-500">Trạng thái:</span>
            {[
              { id: 'ALL', label: 'Tất Cả' },
              { id: 'LIVE', label: '🟢 Đang Live' },
              { id: 'HOLDOUT', label: '🧪 Nghiên Cứu (Holdout)' }
            ].map(s => (
              <button
                key={s.id}
                onClick={() => setStatusFilter(s.id)}
                className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors ${
                  statusFilter === s.id
                    ? 'bg-[#2a2a3a] text-purple-300 border border-purple-500/40 font-semibold'
                    : 'text-gray-400 hover:text-gray-200'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <SlidersHorizontal size={13} className="text-gray-500" />
            <span className="text-gray-500">Sắp xếp:</span>
            {[
              { id: 'NET_PNL', label: 'Net PnL' },
              { id: 'PRUDEX', label: 'Điểm PRUDEX' },
              { id: 'WIN_RATE', label: 'Win Rate' },
              { id: 'MIN_DD', label: 'Rủi Ro Thấp Nhất' }
            ].map(sort => (
              <button
                key={sort.id}
                onClick={() => setSortBy(sort.id)}
                className={`px-2.5 py-1 rounded-md text-[11px] transition-colors ${
                  sortBy === sort.id
                    ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40 font-bold'
                    : 'text-gray-400 hover:text-gray-200'
                }`}
              >
                {sort.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* 3. Bảng Dữ Liệu Leaderboard */}
      <div className="bg-[#171720] rounded-xl border border-[#252533] overflow-hidden shadow-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="border-b border-[#252533] bg-[#14141c] text-gray-400 text-[11px] uppercase tracking-wider font-semibold">
                <th className="px-4 py-3.5 w-16">Hạng</th>
                <th className="px-4 py-3.5">Mô Hình / Phân Hệ</th>
                <th className="px-4 py-3.5 text-right">Khảo Thí (WFO)</th>
                <th className="px-4 py-3.5 text-right">Thực Chiến (Live)</th>
                <th className="px-4 py-3.5 text-right">Tổng Net PnL</th>
                <th className="px-4 py-3.5 text-center">Quản Trị Rủi Ro (Max DD)</th>
                <th className="px-4 py-3.5 text-center">PRUDEX</th>
                <th className="px-4 py-3.5 text-center">Số Chốt Hôm Nay</th>
                <th className="px-2 py-3.5 w-8"></th>
              </tr>
            </thead>
            <tbody>
              {allChampions.length === 0 ? (
                <tr>
                  <td colSpan={9} className="text-center py-16 text-gray-500">
                    Chưa có dữ liệu Champion. Hãy chạy huấn luyện hoặc tái tạo báo cáo.
                  </td>
                </tr>
              ) : processedChampions.length === 0 ? (
                <tr>
                  <td colSpan={9} className="text-center py-16">
                    <div className="flex flex-col items-center gap-3 text-gray-500">
                      <EyeOff size={36} className="opacity-40 text-purple-400" />
                      <span className="text-sm font-medium">Không tìm thấy Champion phù hợp với bộ lọc hiện tại.</span>
                      <button 
                        onClick={() => { setSelectedStream('ALL'); setStatusFilter('ALL'); setSearchQuery(''); }}
                        className="text-xs text-purple-400 hover:underline"
                      >
                        Đặt lại tất cả bộ lọc
                      </button>
                    </div>
                  </td>
                </tr>
              ) : (
                processedChampions.map((champ, idx) => (
                  <ChampionRow 
                    key={champ.name || idx}
                    champ={champ}
                    idx={idx}
                    isExpanded={expanded === (champ.name || idx)}
                    onToggleExpand={() => setExpanded(expanded === (champ.name || idx) ? null : (champ.name || idx))}
                  />
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* 4. Footer & Hướng Dẫn */}
      <div className="flex flex-wrap items-center justify-between text-xs text-gray-500 px-2">
        <p className="flex items-center gap-1.5">
          <CheckCircle2 size={13} className="text-emerald-400" />
          <span>Nhấn vào từng hàng để mở rộng phân tích chuyên sâu (Bento Grid, PRUDEX Compass, Equity Curve).</span>
        </p>

        {hiddenCount > 0 && (
          <p className="text-amber-400/90 font-medium">
            ⚠ Đang ẩn {hiddenCount} champion theo cấu hình cá nhân.
          </p>
        )}
      </div>
    </div>
  );
}
