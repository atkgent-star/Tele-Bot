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
  Clock,
  AlertTriangle,
  ShieldAlert,
  Scale,
  Shield,
  XCircle
} from 'lucide-react';
import { getLeaderboard, getPortfolioSummary, togglePortfolioKillSwitch } from '../services/api';
import Plot from 'react-plotly.js';
import PrudexRadarChart from './PrudexRadarChart';
import XAIReport from './XAIReport';
import { useChampions } from '../contexts/ChampionContext';
import ChampionSelector from './ChampionSelector';

// --- Formatters & Utilities ---
const formatVND = (amount) => {
  return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(amount);
};

const getStreamBadge = (name) => {
  if (!name) return null;
  const lower = name.toLowerCase();
  if (lower.includes('a_allocator')) return { label: 'A_Allocator', color: 'bg-yellow-500/20 text-yellow-300 border-yellow-500/40' };
  if (lower.includes('m8_consensus')) return { label: 'M8 Consensus', color: 'bg-purple-500/20 text-purple-300 border-purple-500/40' };
  if (lower.includes('m1_combo3')) return { label: 'M1 Combo 3', color: 'bg-violet-500/20 text-violet-300 border-violet-500/40' };
  if (lower.includes('m2_combo3')) return { label: 'M2 Combo 3', color: 'bg-fuchsia-500/20 text-fuchsia-300 border-fuchsia-500/40' };
  if (lower.includes('m3_combo3')) return { label: 'M3 Combo 3', color: 'bg-pink-500/20 text-pink-300 border-pink-500/40' };
  if (lower.includes('combo3') || lower.includes('cb3')) return { label: 'Combo 3', color: 'bg-purple-500/20 text-purple-300 border-purple-500/40' };
  if (lower.includes('m1_combo2')) return { label: 'M1 Combo 2', color: 'bg-blue-500/20 text-blue-300 border-blue-500/40' };
  if (lower.includes('m2_combo2')) return { label: 'M2 Combo 2', color: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40' };
  if (lower.includes('m3_combo2')) return { label: 'M3 Combo 2', color: 'bg-indigo-500/20 text-indigo-300 border-indigo-500/40' };
  if (lower.includes('combo2') || lower.includes('cb2')) return { label: 'Combo 2', color: 'bg-blue-500/20 text-blue-300 border-blue-500/40' };
  if (lower.includes('m1_match2')) return { label: 'M1 Match 2', color: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40' };
  if (lower.includes('m2_match2')) return { label: 'M2 Match 2', color: 'bg-teal-500/20 text-teal-300 border-teal-500/40' };
  if (lower.includes('m3_match2')) return { label: 'M3 Match 2', color: 'bg-green-500/20 text-green-300 border-green-500/40' };
  if (lower.includes('match2')) return { label: 'Match 2', color: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40' };
  if (lower.includes('m4_top2') || lower.includes('sniper')) return { label: '🎯 Top 2 Sniper', color: 'bg-red-500/20 text-red-300 border-red-500/40' };
  if (lower.includes('top2')) return { label: 'Top 2', color: 'bg-amber-500/20 text-amber-300 border-amber-500/40' };
  if (lower.includes('top3')) return { label: 'Top 3', color: 'bg-rose-500/20 text-rose-300 border-rose-500/40' };
  if (lower.includes('match3')) return { label: 'Match 3', color: 'bg-fuchsia-500/20 text-fuchsia-300 border-fuchsia-500/40' };
  return null;
};

const formatModelDisplayName = (name) => {
  return name || '—';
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

// Hàm format tiền tệ thông minh (VNĐ / M / Tỷ)
export const formatPnLDisplay = (val, showSign = true) => {
  if (val === undefined || val === null) return '—';
  const num = Number(val);
  if (isNaN(num)) return '—';
  const sign = showSign ? (num > 0 ? '+' : (num < 0 ? '-' : '')) : (num < 0 ? '-' : '');
  const abs = Math.abs(num);
  
  if (abs >= 1_000_000_000) {
    return `${sign}${(abs / 1_000_000_000).toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} Tỷ ₫`;
  }
  if (abs >= 1_000_000) {
    return `${sign}${(abs / 1_000_000).toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}M ₫`;
  }
  return `${sign}${Math.round(abs).toLocaleString('vi-VN')} ₫`;
};

// Chuẩn hóa màu sắc Drawdown theo % rủi ro khoa học
const getDrawdownRiskInfo = (champ) => {
  const rawDd = champ.threshold_meta?.max_dd ?? champ.max_dd;
  let maxDdVal = Number(champ.max_drawdown_vnd || champ.max_drawdown || 0);
  
  const baseCapital = Number(champ.initial_bankroll || 10000000);
  let ddPct = 0;
  if (champ.max_drawdown_pct !== undefined && champ.max_drawdown_pct !== null) {
    ddPct = Math.min(100.0, Math.max(0.0, Number(champ.max_drawdown_pct)));
  } else if (rawDd !== undefined && rawDd > 0 && rawDd <= 1.0) {
    ddPct = rawDd * 100.0;
  } else if (maxDdVal > 0) {
    ddPct = Math.min(100.0, (maxDdVal / baseCapital) * 100.0);
  }
  
  let ddLabel = '';
  if (maxDdVal >= 1_000_000_000) {
    ddLabel = `${(maxDdVal / 1_000_000_000).toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} Tỷ ₫`;
  } else if (maxDdVal >= 1_000_000) {
    ddLabel = `${(maxDdVal / 1_000_000).toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}M ₫`;
  } else if (maxDdVal >= 1_000) {
    ddLabel = `${(maxDdVal / 1_000).toLocaleString('vi-VN', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}K ₫`;
  } else {
    ddLabel = `${maxDdVal.toLocaleString('vi-VN')} ₫`;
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
  const rank = idx + 1;
  const pnlPositive = (champ.net_pnl || 0) >= 0;
  const isLive = Boolean(champ.is_live_active || (champ.live_trade_15d && (champ.live_trade_15d.n_bets > 0 || champ.live_trade_15d.n_days > 0)));
  const liveDisplayDays = champ.live_trade_15d?.n_days > 0 ? champ.live_trade_15d.n_days : 30;
  const ddInfo = getDrawdownRiskInfo(champ);
  const audit = champ.audit || {};
  const isAuditFail = audit.status === 'FAIL' || audit.production_safe === false;
  const isAuditPass = audit.status === 'PASS' && audit.production_safe;
  const regimeDecay = champ.regime_decay_90d || {};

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
        } ${isAuditFail ? 'opacity-85' : ''}`}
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
              <span className="font-bold text-gray-100 text-sm tracking-wide font-mono select-all">
                {champ.name}
              </span>
              {(() => {
                const badge = getStreamBadge(champ.name);
                return badge ? (
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${badge.color}`}>
                    {badge.label}
                  </span>
                ) : null;
              })()}

              {/* Active Stream Champion Badge */}
              {champ.is_active_stream_champion && (
                <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-500/20 border border-amber-500/50 text-amber-300 shadow-sm" title="Active Champion số 1 của stream — Được phân bổ vốn thực thi">
                  👑 Active
                </span>
              )}

              {/* 1. Audit Shield Badge */}
              {isAuditPass && (
                <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-bold bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 shadow-sm" title="Đã qua kiểm toán độc lập /ml-audit (Sai số ≤ 5%) — An toàn phát lệnh 100%">
                  <ShieldCheck size={10} className="text-emerald-400" />
                  Certified
                </span>
              )}
              {isAuditFail && (
                <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-bold bg-rose-500/20 border border-rose-500/40 text-rose-300 shadow-sm" title={`⚠️ Cảnh báo kiểm toán: Lệch PnL ${audit.pnl_diff_pct ?? '?'}% so với Sandbox Backtest — Đã tự động cách ly`}>
                  <AlertTriangle size={10} className="text-rose-400" />
                  Quarantined {audit.pnl_diff_pct != null && `(${audit.pnl_diff_pct}%)`}
                </span>
              )}
              {(!audit.has_audit || audit.status === 'UNCHECKED') && (
                <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-medium bg-amber-500/10 border border-amber-500/30 text-amber-300" title="Chưa chạy Sandbox Backtest độc lập">
                  <Clock size={10} className="text-amber-400" />
                  Unverified
                </span>
              )}

              {/* 2. Regime Decay Badge */}
              {regimeDecay.regime_decay_warning && (
                <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[9px] font-bold bg-orange-500/15 border border-orange-500/30 text-orange-300" title={`Cảnh báo suy thoái phong độ 90 ngày gần nhất: ${formatPnLDisplay(regimeDecay.recent_pnl)}`}>
                  <TrendingDown size={10} className="text-orange-400" />
                  Decay 90D
                </span>
              )}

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
                  Live {liveDisplayDays} ngày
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
              Win {champ.win_rate != null ? `${Number(champ.win_rate).toFixed(1)}%` : '—'}
            </span>
          </div>
        </td>

        {/* Cột 4: Thực Chiến (Live Trade 30d) */}
        <td className="px-4 py-3.5 text-right">
          {isLive && (champ.live_trade_30d || champ.live_trade_15d) ? (
            <div className="flex flex-col items-end">
              <span className={`font-mono font-bold text-xs ${
                (champ.live_trade_30d?.pnl ?? champ.live_trade_15d?.pnl ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
              }`}>
                {(champ.live_trade_30d?.n_bets ?? champ.live_trade_15d?.n_bets) > 0 
                  ? formatPnLDisplay(champ.live_trade_30d?.pnl ?? champ.live_trade_15d?.pnl) 
                  : '+0 ₫'}
              </span>
              <span className="text-[11px] text-emerald-500/80 font-mono">
                {(champ.live_trade_30d?.n_bets ?? champ.live_trade_15d?.n_bets) > 0 
                  ? `Hit ${(champ.live_trade_30d?.win_rate ?? champ.live_trade_15d?.win_rate)}% (${champ.live_trade_30d?.n_wins ?? champ.live_trade_15d?.n_wins}/${champ.live_trade_30d?.n_bets ?? champ.live_trade_15d?.n_bets})`
                  : 'Sẵn sàng phiên tối nay'}
              </span>
            </div>
          ) : (
            <span className="text-gray-600 text-xs italic">Chưa kích hoạt</span>
          )}
        </td>


        {/* Cột 5: Tổng Net PnL (pnl_vnd kèm nhãn pnl_basis) */}
        <td className="px-4 py-3.5 text-right">
          <div className="flex flex-col items-end">
            <div className="flex items-center justify-end gap-1.5">
              {pnlPositive ? (
                <TrendingUp size={16} className="text-emerald-400" />
              ) : (
                <TrendingDown size={16} className="text-rose-400" />
              )}
              <span className={`font-mono font-extrabold text-sm ${
                pnlPositive ? 'text-emerald-400' : 'text-rose-400'
              }`}>
                {formatPnLDisplay(champ.pnl_vnd ?? champ.net_pnl)}
              </span>
            </div>
            {champ.pnl_basis && (
              <span className={`text-[10px] font-mono tracking-wider font-semibold ${
                champ.pnl_basis === 'SANDBOX_90D' ? 'text-emerald-400/80' : 'text-purple-400/80'
              }`}>
                {champ.pnl_basis === 'SANDBOX_90D' ? 'Sandbox 90D' : (champ.pnl_basis === 'HOLDOUT_10Y' ? 'Holdout 10Y' : champ.pnl_basis)}
              </span>
            )}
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
            const isReserve = !champ.is_active_stream_champion || champ.status === 'RESERVE' || champ.today_status === 'RESERVE';
            const todayReason = champ.today_reason || '';
            const todayStatus = isReserve 
              ? 'RESERVE' 
              : (champ.today_status || (nums.length > 0 && champ.signal_fresh ? 'TRADE' : 'WAITING'));

            if (isReserve) {
              return (
                <div className="flex justify-center">
                  <span
                    className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-[#1a1a24] border border-amber-500/30 text-amber-300/80 text-[11px] font-medium cursor-default select-none"
                    title={todayReason || 'Mô hình dự bị (Chỉ Active Champion được phân bổ vốn hôm nay)'}
                  >
                    <span className="text-xs">🔄</span>
                    Dự bị (Reserve)
                  </span>
                </div>
              );
            }

            if (todayStatus === 'NO_TRADE') {
              return (
                <div className="flex justify-center">
                  <span
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-indigo-900/40 border border-indigo-500/40 text-indigo-300 text-xs font-semibold cursor-default select-none hover:bg-indigo-900/60 transition-all"
                    title={todayReason || 'Model chủ động đứng ngoài bảo vệ vốn — Kỷ luật gene'}
                  >
                    <span className="text-sm">🛡️</span>
                    Đứng ngoài (Pass)
                  </span>
                </div>
              );
            }

            if (nums.length === 0 || !champ.signal_fresh || todayStatus !== 'TRADE') {
              return (
                <div className="flex justify-center">
                  <span className="text-gray-600 text-xs italic">Đang chờ...</span>
                </div>
              );
            }
            
            const nameLower = (champ.name || '').toLowerCase();
            const streamLower = (champ.stream_key || champ.stream || champ.stream_type || '').toLowerCase();
            const isCombo2 = nameLower.includes('combo2') || nameLower.includes('cb2') || streamLower.includes('combo2') || streamLower.includes('cb2');
            const isCombo3 = nameLower.includes('combo3') || nameLower.includes('cb3') || streamLower.includes('combo3') || streamLower.includes('cb3');

            if (isCombo2) {
              const pairs = [];
              if (nums.some(n => String(n).includes('-'))) {
                nums.forEach(n => pairs.push(String(n).replace(/[\[\]]/g, '')));
              } else {
                for (let i = 0; i < nums.length; i++) {
                  for (let j = i + 1; j < nums.length; j++) {
                    pairs.push(`${String(nums[i]).padStart(2, '0')}-${String(nums[j]).padStart(2, '0')}`);
                  }
                }
              }
              return (
                <div className="flex flex-wrap gap-1 justify-center items-center max-w-[260px] mx-auto py-1">
                  {pairs.map((pair, i) => (
                    <span
                      key={i}
                      className="px-2 py-0.5 min-w-[2.75rem] h-7 flex items-center justify-center rounded-md bg-[#14141c] border border-amber-500/50 text-amber-300 font-bold text-xs shadow-sm font-mono tracking-tight hover:border-amber-400 hover:scale-105 transition-all cursor-default"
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
              if (nums.some(n => String(n).includes('-'))) {
                nums.forEach(n => triplets.push(String(n).replace(/[\[\]]/g, '')));
              } else {
                for (let i = 0; i < nums.length; i++) {
                  for (let j = i + 1; j < nums.length; j++) {
                    for (let k = j + 1; k < nums.length; k++) {
                      triplets.push(`${String(nums[i]).padStart(2, '0')}-${String(nums[j]).padStart(2, '0')}-${String(nums[k]).padStart(2, '0')}`);
                    }
                  }
                }
              }
              return (
                <div className="flex flex-wrap gap-1 justify-center items-center max-w-[260px] mx-auto py-1">
                  {triplets.map((trip, i) => (
                    <span
                      key={i}
                      className="px-2 py-0.5 min-w-[3.5rem] h-7 flex items-center justify-center rounded-md bg-[#14141c] border border-amber-500/50 text-amber-300 font-bold text-xs shadow-sm font-mono tracking-tight hover:border-amber-400 hover:scale-105 transition-all cursor-default"
                      title={`Bộ Combo 3 #${i + 1}: ${trip}`}
                    >
                      {trip}
                    </span>
                  ))}
                </div>
              );
            }

            const is3D = nameLower.includes('top3') || nameLower.includes('match3') || nameLower.includes('center_top3') || nameLower.includes('center_match3') || streamLower.includes('top3') || streamLower.includes('match3');
            return (
              <div className="flex flex-wrap gap-1 justify-center items-center max-w-[260px] mx-auto py-1">
                {nums.map((n, i) => {
                  const s = String(n).replace(/[\[\]]/g, '');
                  const hasHyphen = s.includes('-');
                  return (
                    <span
                      key={i}
                      className={`flex items-center justify-center rounded-lg bg-[#14141c] border shadow-sm font-mono font-bold ${
                        hasHyphen
                          ? 'px-2 py-0.5 min-w-[2.75rem] h-7 border-purple-500/50 text-purple-300 text-xs tracking-tight'
                          : is3D 
                            ? 'px-2 py-1 min-w-[2.2rem] h-7 border-sky-500/40 text-sky-300 text-xs' 
                            : 'w-7 h-7 border-amber-500/40 text-amber-300 text-xs'
                      }`}
                    >
                      {hasHyphen ? s : s.padStart(is3D ? 3 : 2, '0')}
                    </span>
                  );
                })}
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
                    <div className="flex items-center gap-2">
                      <h4 className="text-base font-bold text-gray-100">{champ.name}</h4>
                      {isAuditPass && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                          ✓ PRODUCTION CERTIFIED
                        </span>
                      )}
                      {isAuditFail && (
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-rose-500/20 text-rose-300 border border-rose-500/40">
                          ⚠ QUARANTINED (PnL Mismatch)
                        </span>
                      )}
                    </div>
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

              {/* Cảnh báo kiểm toán nếu Audit FAIL */}
              {isAuditFail && (
                <div className="p-3 bg-rose-500/10 rounded-xl border border-rose-500/30 flex items-center gap-3 text-xs text-rose-300">
                  <AlertTriangle size={20} className="text-rose-400 shrink-0" />
                  <div>
                    <span className="font-bold uppercase tracking-wider text-[11px] text-rose-400 block mb-0.5">
                      ⚠️ Cảnh Báo Viện Kiểm Sát (/ml-audit): Phát hiện sai lệch PnL {audit.pnl_diff_pct}%
                    </span>
                    <span>
                      PnL ghi nhận ({formatPnLDisplay(audit.recorded_pnl ?? champ.net_pnl)}) bị lệch lớn so với kết quả Sandbox Backtest độc lập ({formatPnLDisplay(audit.audited_pnl)}). Model này đã được tự động gắn cờ <strong className="text-rose-200">QUARANTINED</strong> để bảo vệ an toàn vốn và không được phát lệnh Live.
                    </span>
                  </div>
                </div>
              )}

              {/* Banner Chi Tiết Toàn Bộ Cặp Combo / Số Chốt Hôm Nay */}
              {champ.numbers && champ.numbers.length > 0 && (
                <div className="p-3 bg-[#171720] rounded-xl border border-amber-500/30 flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded bg-amber-500/20 text-amber-300 border border-amber-500/40">
                      {(() => {
                        const n = (champ.name || '').toLowerCase();
                        const s = (champ.stream_key || champ.stream || champ.stream_type || '').toLowerCase();
                        if (n.includes('combo3') || s.includes('combo3') || n.includes('cb3') || s.includes('cb3')) return 'Chi Tiết Bộ Combo 3 Hôm Nay';
                        if (n.includes('combo2') || s.includes('combo2') || n.includes('cb2') || s.includes('cb2')) return 'Chi Tiết Cặp Combo 2 Hôm Nay';
                        return 'Dàn Số Chốt Hôm Nay';
                      })()}
                    </span>
                    <span className="text-xs text-gray-400 font-mono">
                      (Dàn số hạt nhân: {champ.numbers.join(', ')})
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5 items-center">
                    {(() => {
                      const nums = champ.numbers;
                      const n = (champ.name || '').toLowerCase();
                      const s = (champ.stream_key || champ.stream || champ.stream_type || '').toLowerCase();
                      const isCb3 = n.includes('combo3') || s.includes('combo3') || n.includes('cb3') || s.includes('cb3');
                      const isCb2 = n.includes('combo2') || s.includes('combo2') || n.includes('cb2') || s.includes('cb2');

                      if (isCb3) {
                        const alreadyTriplets = nums.some(num => String(num).includes('-'));
                        const triplets = alreadyTriplets
                          ? nums.map(num => String(num))
                          : (() => {
                              const t = [];
                              for (let i = 0; i < nums.length; i++) {
                                for (let j = i + 1; j < nums.length; j++) {
                                  for (let k = j + 1; k < nums.length; k++) {
                                    t.push(`${String(nums[i]).padStart(2, '0')}-${String(nums[j]).padStart(2, '0')}-${String(nums[k]).padStart(2, '0')}`);
                                  }
                                }
                              }
                              return t;
                            })();
                        return triplets.map((trip, idx) => (
                          <span key={idx} className="px-2.5 py-1 bg-[#121217] border border-amber-500/40 text-amber-300 text-xs font-bold font-mono rounded-lg shadow-sm">
                            #{idx + 1}: [{trip}]
                          </span>
                        ));
                      }

                      if (isCb2) {
                        const alreadyPairs = nums.some(num => String(num).includes('-'));
                        const pairs = alreadyPairs 
                          ? nums.map(num => String(num))
                          : (() => {
                              const p = [];
                              for (let i = 0; i < nums.length; i++) {
                                for (let j = i + 1; j < nums.length; j++) {
                                  p.push(`${String(nums[i]).padStart(2, '0')}-${String(nums[j]).padStart(2, '0')}`);
                                }
                              }
                              return p;
                            })();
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

                {/* Khối 2: Viện Kiểm Sát & 8 Chỉ Số (/ml-audit) */}
                <div className="col-span-1 bg-[#171720] p-4 rounded-xl border border-[#262633]">
                  <div className="flex items-center justify-between mb-3">
                    <h5 className="text-xs font-bold text-emerald-400 uppercase tracking-wider flex items-center gap-1.5">
                      <Scale size={14} />
                      Viện Kiểm Sát (/ml-audit)
                    </h5>
                    {isAuditPass ? (
                      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">
                        PASS (≤5%)
                      </span>
                    ) : isAuditFail ? (
                      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-rose-500/20 text-rose-300 border border-rose-500/30">
                        FAIL ({audit.pnl_diff_pct}%)
                      </span>
                    ) : (
                      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30">
                        UNVERIFIED
                      </span>
                    )}
                  </div>

                  <div className="space-y-2 text-xs text-gray-300">
                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">PnL Kiểm Toán Thực:</span>
                      <span className={`font-mono font-bold ${(audit.audited_pnl ?? champ.net_pnl ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {formatPnLDisplay(audit.audited_pnl ?? champ.net_pnl)}
                      </span>
                    </div>

                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">PnL Ghi Nhận JSON:</span>
                      <span className="font-mono text-gray-400">
                        {formatPnLDisplay(audit.recorded_pnl ?? champ.net_pnl)}
                      </span>
                    </div>

                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">Vốn Thực Bỏ Cần:</span>
                      <span className="font-mono text-rose-400 font-semibold">
                        {audit.audited_metrics?.actual_invested_capital ? formatVND(audit.audited_metrics.actual_invested_capital) : (champ.actual_capital_required ? formatVND(champ.actual_capital_required) : 'N/A')}
                      </span>
                    </div>

                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">Tỷ Suất ROE Thực:</span>
                      <span className="font-mono font-bold text-purple-300">
                        {audit.audited_metrics?.roi_on_required_capital_pct ? `${audit.audited_metrics.roi_on_required_capital_pct}%` : `${champ.roe || 0}%`}
                      </span>
                    </div>

                    {/* Regime Decay 90D */}
                    <div className="flex justify-between py-1 border-b border-[#252530]">
                      <span className="text-gray-400">Phong Độ 90D Gần Nhất:</span>
                      <span className={`font-mono font-semibold ${regimeDecay.recent_pnl >= 0 ? 'text-emerald-400' : 'text-orange-400'}`}>
                        {formatPnLDisplay(regimeDecay.recent_pnl)} {regimeDecay.regime_decay_warning && '(Decay ⚠)'}
                      </span>
                    </div>

                    <div className="flex justify-between py-1">
                      <span className="text-gray-400">Trạng Thái Cấp Vốn:</span>
                      <span className={`font-mono font-bold ${isAuditPass ? 'text-emerald-400' : isAuditFail ? 'text-rose-400' : 'text-amber-400'}`}>
                        {isAuditPass ? '🟢 Cấp Vốn Live' : isAuditFail ? '🔴 Bị Cách Ly' : '🟡 Cần Audit'}
                      </span>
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
  const [showChampionSelector, setShowChampionSelector] = useState(false);
  const [portfolios, setPortfolios] = useState([]);
  const [portfolioLoading, setPortfolioLoading] = useState(false);

  // Champion visibility context
  const { setAllChampions, isVisible } = useChampions();

  const fetchPortfolios = async () => {
    try {
      setPortfolioLoading(true);
      const res = await getPortfolioSummary();
      if (res.data?.portfolios) {
        setPortfolios(res.data.portfolios);
      }
    } catch (err) {
      console.warn('[Leaderboard] Lỗi nạp portfolio summary:', err);
    } finally {
      setPortfolioLoading(false);
    }
  };

  const handleToggleKillSwitch = async (portfolio_id, current_active) => {
    try {
      const next_active = !current_active;
      await togglePortfolioKillSwitch(
        portfolio_id, 
        next_active, 
        next_active ? 'Người dùng kích hoạt dừng khẩn cấp' : 'Người dùng mở lại Live Trade'
      );
      fetchPortfolios();
    } catch (err) {
      alert('Không thể cập nhật trạng thái Kill-Switch: ' + err.message);
    }
  };

  useEffect(() => {
    const fetchLeaderboard = async (isBackground = false) => {
      try {
        if (!isBackground) {
          setLoading(true);
        }
        const res = await getLeaderboard(true);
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
    fetchPortfolios();
    const handleRefresh = () => {
      fetchLeaderboard(true);
      fetchPortfolios();
    };
    window.addEventListener('dashboard_refresh', handleRefresh);
    return () => {
      window.removeEventListener('dashboard_refresh', handleRefresh);
    };
  }, []);


  const allChampions = data.champions || [];

  // Filtered & Sorted Champions
  const processedChampions = useMemo(() => {
    return allChampions
      .filter(c => isVisible(c.name)) // Ẩn/Hiện theo cấu hình từ ChampionSelector
      .filter(c => {
        // Stream Filter — Bao phủ toàn diện name, stream_key, stream, stream_type và PORTFOLIO tab
        if (selectedStream === 'ALL') return true;
        const name = (c.name || '').toLowerCase();
        const stream = (c.stream_key || c.stream || c.stream_type || '').toLowerCase();
        if (selectedStream === 'PORTFOLIO') {
          return name.includes('m1_combo2') || name.includes('m2_combo2') || name.includes('m3_combo2') ||
                 name.includes('m4_top2') || name.includes('m1_top3') || name.includes('portfolio') || name.includes('pf_');
        }
        if (selectedStream === 'MATCH2') return name.includes('match2') || stream.includes('match2');
        if (selectedStream === 'TOP2') return name.includes('top2') || stream.includes('top2');
        if (selectedStream === 'COMBO2') return name.includes('combo2') || name.includes('cb2') || stream.includes('combo2') || stream.includes('cb2');
        if (selectedStream === 'COMBO3') return name.includes('combo3') || name.includes('cb3') || stream.includes('combo3') || stream.includes('cb3');
        if (selectedStream === 'TOP3_MATCH3') return name.includes('top3') || name.includes('match3') || stream.includes('top3') || stream.includes('match3');
        if (selectedStream === 'ALLOCATOR') return name.includes('allocator') || stream.includes('allocator');
        return true;
      })
      .filter(c => {
        // Status Filter — Tích hợp /ml-audit & /ml-analyze
        if (statusFilter === 'ALL') return true;
        const isLive = Boolean(c.is_live_active || (c.live_trade_15d && c.live_trade_15d.n_days > 0));
        const isCertified = c.audit?.status === 'PASS' && c.audit?.production_safe;
        const isQuarantined = c.audit?.status === 'FAIL' || c.audit?.production_safe === false;
        if (statusFilter === 'CERTIFIED') return isCertified;
        if (statusFilter === 'QUARANTINED') return isQuarantined;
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
        // SAFETY GATE: Đẩy các model Quarantined / Fail Audit xuống dưới các model Certified / Safe
        const aQuarantined = a.audit?.status === 'FAIL' || a.audit?.production_safe === false;
        const bQuarantined = b.audit?.status === 'FAIL' || b.audit?.production_safe === false;
        if (aQuarantined !== bQuarantined) {
          return aQuarantined ? 1 : -1;
        }

        // Sort Rules
        if (sortBy === 'NET_PNL') return (b.net_pnl || 0) - (a.net_pnl || 0);
        if (sortBy === 'PRUDEX') return (b.prudex_score || 0) - (a.prudex_score || 0);
        if (sortBy === 'WIN_RATE') return (b.win_rate || 0) - (a.win_rate || 0);
        if (sortBy === 'MIN_DD') {
          const aDd = (a.max_drawdown != null && !isNaN(a.max_drawdown)) ? Number(a.max_drawdown) : 999999;
          const bDd = (b.max_drawdown != null && !isNaN(b.max_drawdown)) ? Number(b.max_drawdown) : 999999;
          return aDd - bDd;
        }
        return 0;
      });
  }, [allChampions, isVisible, selectedStream, statusFilter, sortBy, searchQuery]);

  // Overall KPI Metrics
  const kpis = useMemo(() => {
    const totalChamps = allChampions.length;
    const certifiedChamps = allChampions.filter(c => c.audit?.status === 'PASS' && c.audit?.production_safe);
    const quarantinedChamps = allChampions.filter(c => c.audit?.status === 'FAIL' || c.audit?.production_safe === false);
    const liveChamps = allChampions.filter(c => c.is_live_active || (c.live_trade_15d && c.live_trade_15d.n_days > 0));
    const totalLivePnl = liveChamps.reduce((sum, c) => sum + (c.live_trade_15d?.pnl || 0), 0);
    const topChamp = processedChampions[0] || allChampions[0] || null;
    const maxReqCapital = Math.max(...allChampions.map(c => c.actual_capital_required || 0), 0);

    return {
      totalChamps,
      certifiedCount: certifiedChamps.length,
      quarantinedCount: quarantinedChamps.length,
      liveCount: liveChamps.length,
      totalLivePnl,
      topChamp,
      maxReqCapital
    };
  }, [allChampions, processedChampions]);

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
              <p className="text-xs text-gray-400">Kho vũ khí định lượng • Tích hợp Khiên Kiểm Toán Độc Lập /ml-audit & Radar Regime Decay</p>
            </div>
          </div>

          <div className="flex items-center gap-3 flex-wrap">
            <button
              onClick={() => setShowChampionSelector(true)}
              className="flex items-center gap-2 px-3.5 py-1.5 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white rounded-xl text-xs font-bold shadow-md shadow-purple-600/20 transition-all border border-purple-400/30"
              title="Mở trung tâm quản lý hiển thị và kích hoạt Live Trade cho từng Champion"
            >
              <SlidersHorizontal size={14} />
              <span>Quản Lý Champions</span>
              <span className="bg-purple-900/70 px-2 py-0.5 rounded-full text-[11px] border border-purple-400/30 font-mono">
                {allChampions.filter(c => isVisible(c.name)).length}/{allChampions.length}
              </span>
            </button>

            {data.date && (
              <div className="flex items-center gap-2 text-xs text-gray-400 bg-[#171720] border border-[#2a2a38] px-3.5 py-1.5 rounded-full">
                <Calendar size={13} className="text-purple-400" />
                <span>Kỳ đối soát: <strong className="text-gray-200">{data.date}</strong></span>
              </div>
            )}
          </div>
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
              <ShieldCheck size={20} />
            </div>
            <div>
              <p className="text-[11px] text-gray-400 font-medium">Khiên Kiểm Toán (/ml-audit)</p>
              <p className="text-base font-extrabold text-emerald-400 font-mono">
                {kpis.certifiedCount} <span className="text-xs font-normal text-gray-400">Certified</span>
              </p>
              <p className="text-xs text-rose-400/90 font-mono mt-0.5">
                {kpis.quarantinedCount} models bị cách ly
              </p>
            </div>
          </div>

          <div className="bg-[#171720] p-4 rounded-xl border border-[#252533] flex items-center gap-3.5">
            <div className="p-3 rounded-lg bg-blue-500/15 text-blue-400 border border-blue-500/30">
              <Flame size={20} />
            </div>
            <div>
              <p className="text-[11px] text-gray-400 font-medium">Thực Chiến Live</p>
              <p className="text-base font-extrabold text-blue-400 font-mono">
                {kpis.liveCount} <span className="text-xs font-normal text-gray-400">mô hình</span>
              </p>
              <p className={`text-xs font-mono font-semibold mt-0.5 ${kpis.totalLivePnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                Net: {formatPnLDisplay(kpis.totalLivePnl)}
              </p>
            </div>
          </div>

          <div className="bg-[#171720] p-4 rounded-xl border border-[#252533] flex items-center gap-3.5">
            <div className="p-3 rounded-lg bg-purple-500/15 text-purple-400 border border-purple-500/30">
              <Layers size={20} />
            </div>
            <div>
              <p className="text-[11px] text-gray-400 font-medium">Kho Khảo Thí Tổng Hợp</p>
              <p className="text-base font-extrabold text-purple-300 font-mono">
                {kpis.totalChamps} <span className="text-xs font-normal text-gray-400">Champions</span>
              </p>
              <p className="text-xs text-purple-400/80 mt-0.5">
                Vốn max: {formatVND(kpis.maxReqCapital)}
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
              { id: 'PORTFOLIO', label: '🛡️ Portfolio Champions (PA X7 / X2 / PA3)' },
              { id: 'MATCH2', label: 'Match 2 (2D Density)' },
              { id: 'TOP2', label: 'Top 2 (Tail 2D)' },
              { id: 'COMBO2', label: 'Combo 2 (Pair Trading)' },
              { id: 'COMBO3', label: 'Combo 3 (Triplet 3D)' },
              { id: 'TOP3_MATCH3', label: 'Top 3 / Match 3 (3D Pool)' },
              { id: 'ALLOCATOR', label: '⚡ A_Allocator' }  // BUG-4 FIX: Tab riêng cho Allocator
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

        {/* Hàng 2: Trạng thái Live/Holdout/Certified/Quarantined + Sắp Xếp */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#22222d] text-xs">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-gray-500 mr-1">Bộ lọc:</span>
            {[
              { id: 'ALL', label: 'Tất Cả' },
              { id: 'CERTIFIED', label: '🛡️ Đạt Chuẩn Live (PASS)' },
              { id: 'LIVE', label: '🟢 Đang Live' },
              { id: 'QUARANTINED', label: '⚠️ Bị Cách Ly (Audit Fail)' },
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

      {/* 2.5. SPRINT 59: Multi-Asset Portfolio Champions Section */}
      {(selectedStream === 'PORTFOLIO' || selectedStream === 'ALL') && portfolios && portfolios.length > 0 && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Shield className="text-amber-400" size={18} />
              <h3 className="text-base font-extrabold text-gray-100 tracking-tight">
                Danh Mục Portfolio Champions (Composed Architecture)
              </h3>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-amber-500/10 text-amber-300 border border-amber-500/30">
                Sprint 59
              </span>
            </div>
            <span className="text-xs text-gray-400">
              Kiểm toán đa tài sản: Match 2 • Top 2 Sniper • Combo 2 Song Thủ
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {portfolios.map(p => {
              const isKill = p.kill_switch_active || p.effective_mode === 'NO_TRADE';
              const m4Comp = p.components?.m4_top2;
              const isM4Shadow = m4Comp?.mode === 'SHADOW';
              return (
                <div 
                  key={p.portfolio_id} 
                  className={`p-4 rounded-xl border transition-all ${
                    isKill 
                      ? 'bg-rose-950/20 border-rose-500/40' 
                      : 'bg-[#171720] border-[#252533] hover:border-purple-500/40'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2 mb-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-extrabold text-sm text-gray-100">{p.name || p.portfolio_id}</span>
                        {isKill ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold bg-rose-500/20 text-rose-300 border border-rose-500/40">
                            <ShieldAlert size={12} />
                            🛡️ NO_TRADE
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                            <CheckCircle2 size={12} />
                            LIVE TRADE
                          </span>
                        )}
                      </div>
                      <span className="text-[11px] font-mono text-gray-400">{p.portfolio_id}</span>
                    </div>

                    <button
                      onClick={() => handleToggleKillSwitch(p.portfolio_id, p.kill_switch_active)}
                      className={`px-2 py-1 rounded text-[10px] font-bold border transition-colors ${
                        p.kill_switch_active
                          ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30 hover:bg-emerald-500/20'
                          : 'bg-rose-500/10 text-rose-400 border-rose-500/30 hover:bg-rose-500/20'
                      }`}
                      title={p.kill_switch_active ? "Gỡ bỏ khóa, chuyển về LIVE" : "Kích hoạt dừng khẩn cấp về NO_TRADE"}
                    >
                      {p.kill_switch_active ? 'Mở Lại Live' : 'Dừng Khẩn Cấp'}
                    </button>
                  </div>

                  {/* Hiệu suất & Đối Chuẩn */}
                  <div className="grid grid-cols-2 gap-2 p-2.5 rounded-lg bg-[#121217] border border-[#20202a] mb-3 text-xs">
                    <div>
                      <span className="text-[10px] text-gray-500 uppercase block">OOS 90d Net PnL</span>
                      <span className="font-mono font-bold text-emerald-400">{formatVND(p.oos_pnl_90d || p.oos_90d_pnl || 0)}</span>
                    </div>
                    <div>
                      <span className="text-[10px] text-gray-500 uppercase block">True ROI / Đối Chuẩn</span>
                      <span className="font-mono font-bold text-amber-300">
                        {p.true_roi?.toFixed(1) || '—'}%
                        <span className="text-[10px] text-gray-400 ml-1 font-normal">(vs PA3)</span>
                      </span>
                    </div>
                  </div>

                  {/* Multi-Target Breakdown */}
                  <div className="space-y-1.5 text-[11px]">
                    <div className="text-gray-400 font-semibold mb-1">Phân Bổ Multi-Target:</div>
                    
                    <div className="flex items-center justify-between p-1.5 rounded bg-[#13131a] border border-[#22222e]">
                      <span className="text-gray-300 font-medium">🎯 Match 2 (Union VLTK):</span>
                      <span className="text-amber-300 font-mono font-bold">23K/HĐ • Ăn 80K</span>
                    </div>

                    <div className="flex items-center justify-between p-1.5 rounded bg-[#13131a] border border-[#22222e]">
                      <div className="flex items-center gap-1.5">
                        <span className="text-gray-300 font-medium">🎯 Top 2 Sniper (M4):</span>
                        {isM4Shadow && (
                          <span className="px-1.5 py-0.2 rounded text-[9px] font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">
                            SHADOW (0₫ Stake)
                          </span>
                        )}
                      </div>
                      <span className="text-gray-400 font-mono">
                        {isM4Shadow ? '0 ₫' : '5,000 ₫'}
                      </span>
                    </div>

                    <div className="flex items-center justify-between p-1.5 rounded bg-[#13131a] border border-[#22222e]">
                      <span className="text-gray-300 font-medium">🎯 Combo 2 Song Thủ (M1∩M2):</span>
                      <span className="text-blue-300 font-mono font-bold">23,000 ₫ • ×10</span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* 3. Bảng Dữ Liệu Leaderboard */}
      <div className="bg-[#171720] rounded-xl border border-[#252533] overflow-hidden shadow-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="border-b border-[#252533] bg-[#14141c] text-gray-400 text-[11px] uppercase tracking-wider font-semibold">
                <th className="px-4 py-3.5 w-16">Hạng</th>
                <th className="px-4 py-3.5">Mô Hình / Phân Hệ</th>
                <th className="px-4 py-3.5 text-right">Khảo Thí (WFO)</th>
                <th className="px-4 py-3.5 text-right">Thực Chiến (Live 30d)</th>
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

      {/* 5. Modal Quản Lý & Lựa Chọn Champions */}
      {showChampionSelector && (
        <ChampionSelector onClose={() => setShowChampionSelector(false)} />
      )}
    </div>
  );
}
