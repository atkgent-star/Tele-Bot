import { useState, useEffect, useMemo } from 'react';
import { Trophy, TrendingUp, TrendingDown, AlertCircle, Loader2, Download } from 'lucide-react';
import { getLeaderboard } from '../services/api';
import Plot from 'react-plotly.js';
import PrudexRadarChart from './PrudexRadarChart';
import XAIReport from './XAIReport';

// --- Utility Functions ---
const formatVND = (amount) => {
  return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(amount);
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

const getRankBadgeColor = (rank) => {
  if (rank === 1) return 'bg-yellow-500/20 text-yellow-400';
  if (rank === 2) return 'bg-gray-400/20 text-gray-300';
  if (rank === 3) return 'bg-orange-600/20 text-orange-400';
  return 'bg-[#2e2e36] text-gray-400';
};

const getDrawdownBadgeClass = (dd) => {
  if (dd < 15) return 'bg-green-500/10 text-green-400';
  if (dd < 30) return 'bg-yellow-500/10 text-yellow-400';
  return 'bg-red-500/10 text-red-400';
};

// --- Sub-Components ---
function ChampionRow({ champ, idx, isExpanded, onToggleExpand }) {
  const rank = champ.rank || (idx + 1);
  const pnlPositive = (champ.net_pnl || 0) >= 0;

  // Memoize equity curve data to avoid recalculating on every re-render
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
        className="border-b border-[#2e2e36] hover:bg-[#25252b] transition-colors cursor-pointer"
      >
        {/* Hạng */}
        <td className="px-4 py-3">
          <span className={`w-7 h-7 rounded-full inline-flex items-center justify-center font-bold text-xs ${getRankBadgeColor(rank)}`}>
            {rank}
          </span>
        </td>

        {/* Model name */}
        <td className="px-4 py-3 font-mono text-xs text-gray-300 max-w-[180px] truncate" title={champ.name}>
          {champ.name ? champ.name.replace(/^champion_\d+_/, '').replace(/_win_\d+$/, '') : '—'}
          <div className="text-gray-600 text-[10px]">{champ.region || 'MB'}</div>
        </td>

        {/* Win Rate */}
        <td className="px-4 py-3 text-center">
          <span className="text-green-400 font-semibold">
            {champ.win_rate !== undefined ? `${champ.win_rate.toFixed(1)}%` : '—'}
          </span>
        </td>

        {/* Net PnL */}
        <td className="px-4 py-3 text-right">
          <span className={`font-bold flex items-center justify-end gap-1 ${pnlPositive ? 'text-green-400' : 'text-red-400'}`}>
            {pnlPositive ? <TrendingUp size={14} /> : <TrendingDown size={14} />}
            {champ.net_pnl !== undefined ? `${(champ.net_pnl / 1000).toFixed(0)}K` : '—'}
          </span>
        </td>

        <td className="px-4 py-3 text-center">
          <span className={`text-xs font-medium px-2 py-0.5 rounded ${getDrawdownBadgeClass(champ.max_drawdown || 0)}`}>
            {champ.max_drawdown !== undefined ? `${champ.max_drawdown.toFixed(0)}K` : '—'}
          </span>
        </td>

        {/* Số Chốt */}
        <td className="px-4 py-3">
          <div className="flex gap-1 justify-center">
            {(champ.numbers || []).slice(0, 3).map((n, i) => (
              <span
                key={i}
                className="w-8 h-8 flex items-center justify-center rounded-md bg-[#121214] border border-red-500/50 text-red-400 font-bold text-sm"
              >
                {String(n).padStart(2, '0')}
              </span>
            ))}
            {(!champ.numbers || champ.numbers.length === 0) && (
              <span className="text-gray-600 text-xs">Chưa có</span>
            )}
          </div>
        </td>
      </tr>

      {/* Expanded Row: Probas & Equity Curve */}
      {isExpanded && (
        <tr className="bg-[#121214]">
          <td colSpan={6} className="px-6 py-4">
            <div className="flex flex-col gap-4">
              {/* Stats Row */}
              <div className="flex flex-wrap items-center gap-4 text-xs">
                <span className="text-gray-500">Xác suất:</span>
                {(champ.probas || []).map((p, i) => (
                  <span key={i} className="flex items-center gap-1">
                    <span className="text-gray-300 font-mono">{String(champ.numbers?.[i]).padStart(2, '0')}</span>
                    <span className="text-purple-400 font-bold">{(p * 100).toFixed(1)}%</span>
                  </span>
                ))}
                
                {champ.prudex_score !== undefined && (
                  <span className="ml-auto text-gray-500">
                    PRUDEX: <span className="text-blue-400 font-bold">{champ.prudex_score?.toFixed(3)}</span>
                  </span>
                )}
                
                {champ.max_lose_streak !== undefined && (
                  <span className="text-gray-500 ml-4">
                    Max Lose Streak: <span className="text-red-400 font-bold">{champ.max_lose_streak} ngày</span>
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-4 gap-8 p-4 bg-[#1a1a1f] rounded-lg border border-[#2e2e36]">
                <div className="col-span-1">
                  <h3 className="text-sm font-semibold text-purple-400 mb-2">PRUDEX Compass</h3>
                  <PrudexRadarChart data={champ.prudex_details} />
                </div>
                <div className="col-span-1">
                  <h3 className="text-sm font-semibold text-blue-400 mb-4">Chi Tiết Holdout 5-Năm</h3>
                  <div className="space-y-3 text-sm text-gray-300">
                     <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                       <span>Vốn thực tế cần:</span> 
                       <span className="font-mono text-red-400">{champ.actual_capital_required ? formatVND(champ.actual_capital_required) : 'N/A'}</span>
                     </div>
                     <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                       <span>Lệnh TB / Ngày:</span> 
                       <span className="font-mono">{champ.avg_bets_per_day || 'N/A'}</span>
                     </div>
                     <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                       <span>Lệnh đánh / Số trúng:</span> 
                       <span className="font-mono">{champ.n_bets || 0} / {champ.n_wins || 0}</span>
                     </div>
                     <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                       <span>Chuỗi thắng Max:</span> 
                       <div className="text-right">
                         <span className="font-mono text-green-400">{champ.max_win_streak || 0} ngày</span>
                         {champ.max_win_period && champ.max_win_period.start !== "N/A" && (
                           <div className="text-[10px] text-gray-500 mt-0.5">
                             ({champ.max_win_period.start} → {champ.max_win_period.end})
                           </div>
                         )}
                       </div>
                     </div>
                     <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                       <span>Chuỗi thua Max:</span> 
                       <div className="text-right">
                         <span className="font-mono text-red-400">{champ.max_lose_streak || 0} ngày</span>
                         {champ.max_lose_period && champ.max_lose_period.start !== "N/A" && (
                           <div className="text-[10px] text-gray-500 mt-0.5">
                             ({champ.max_lose_period.start} → {champ.max_lose_period.end})
                           </div>
                         )}
                       </div>
                     </div>
                     <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                       <span>Lần Win Gần Nhất:</span> 
                       <span className="font-mono text-green-400">{champ.last_win_date || 'N/A'}</span>
                     </div>
                  </div>
                  
                  <button 
                    onClick={(e) => { e.stopPropagation(); handleDownloadCSV(champ); }}
                    className="mt-4 w-full bg-[#2e2e36] hover:bg-[#3f3f4a] border border-[#4a4a55] text-white py-1.5 rounded-lg text-xs font-semibold transition-colors flex items-center justify-center gap-2"
                  >
                    <Download size={14} />
                    Tải PnL Lịch Sử (CSV)
                  </button>
                </div>
                
                {/* 15 Days Live Trade */}
                <div className="col-span-1">
                  <h3 className="text-sm font-semibold text-yellow-400 mb-4 flex items-center gap-2">
                    <span className="relative flex h-2 w-2">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-yellow-400 opacity-75"></span>
                      <span className="relative inline-flex rounded-full h-2 w-2 bg-yellow-500"></span>
                    </span>
                    Live Trade (15 Ngày)
                  </h3>
                  {champ.live_trade_15d ? (
                    <div className="space-y-3 text-sm text-gray-300">
                      <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                        <span>Net PnL:</span> 
                        <span className={`font-mono font-bold ${champ.live_trade_15d.pnl > 0 ? 'text-green-400' : 'text-red-400'}`}>
                          {champ.live_trade_15d.pnl > 0 ? '+' : ''}{champ.live_trade_15d.pnl}K
                        </span>
                      </div>
                      <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                        <span>Lệnh đánh / Trúng:</span> 
                        <span className="font-mono">{champ.live_trade_15d.n_bets} / {champ.live_trade_15d.n_wins}</span>
                      </div>
                      <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                        <span>Win Rate:</span> 
                        <span className="font-mono text-blue-400">{champ.live_trade_15d.win_rate}%</span>
                      </div>
                      <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                        <span>Giai đoạn:</span> 
                        <span className="text-[10px] text-gray-500">{champ.live_trade_15d.date_range}</span>
                      </div>
                      
                      <div className="mt-4 p-2 bg-yellow-500/10 border border-yellow-500/20 rounded text-xs text-yellow-200/80">
                        15 ngày OOS cuối cùng (Blind Forward Test) - Chỉ test thực tế trên Champion.
                      </div>
                    </div>
                  ) : (
                    <span className="text-gray-500 text-xs">Chưa có dữ liệu</span>
                  )}
                </div>

                <div className="col-span-1">
                  <XAIReport features={champ.xai_features} />
                </div>
              </div>

              {/* Equity Curve Plotly */}
              {equityData && (
                <div className="w-full h-48 mt-2 rounded-lg overflow-hidden border border-[#2e2e36] bg-[#1a1a1f]">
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
                      margin: { l: 40, r: 20, t: 10, b: 30 },
                      paper_bgcolor: 'rgba(0,0,0,0)',
                      plot_bgcolor: 'rgba(0,0,0,0)',
                      xaxis: { showgrid: false, zeroline: false, tickfont: { color: '#6b7280' } },
                      yaxis: { showgrid: true, gridcolor: '#2e2e36', zeroline: true, zerolinecolor: '#2e2e36', tickfont: { color: '#6b7280' } },
                      hovermode: 'x unified'
                    }}
                    useResizeHandler={true}
                    style={{ width: '100%', height: '100%' }}
                    config={{ displayModeBar: false }}
                  />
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

  useEffect(() => {
    const fetchLeaderboard = async () => {
      try {
        setLoading(true);
        const res = await getLeaderboard();
        if (res.data) {
          setData(res.data);
        }
      } catch (err) {
        setError('Không thể tải dữ liệu Leaderboard. Kiểm tra Backend đang chạy.');
        console.error('[Leaderboard] Lỗi:', err);
      } finally {
        setLoading(false);
      }
    };
    
    fetchLeaderboard();

    window.addEventListener('dashboard_refresh', fetchLeaderboard);
    return () => {
      window.removeEventListener('dashboard_refresh', fetchLeaderboard);
    };
  }, []);

  if (loading) return (
    <div className="flex items-center justify-center h-64 text-gray-400 gap-3">
      <Loader2 size={24} className="animate-spin text-purple-400" />
      <span>Đang tải bảng xếp hạng Champion...</span>
    </div>
  );

  if (error) return (
    <div className="flex items-center gap-3 p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400">
      <AlertCircle size={20} />
      <span>{error}</span>
    </div>
  );

  const champions = data.champions || [];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Trophy className="text-yellow-400" size={22} />
          <h2 className="text-xl font-bold text-gray-100">Champion Leaderboard</h2>
        </div>
        {data.date && (
          <span className="text-xs text-gray-500 bg-[#1a1a1f] border border-[#2e2e36] px-3 py-1 rounded-full">
            Cập nhật: {data.date}
          </span>
        )}
      </div>

      {/* Table */}
      <div className="bg-[#1a1a1f] rounded-xl border border-[#2e2e36] overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[#2e2e36] text-gray-400 text-xs uppercase tracking-wider">
              <th className="px-4 py-3 text-left">Hạng</th>
              <th className="px-4 py-3 text-left">Model</th>
              <th className="px-4 py-3 text-center">Win Rate</th>
              <th className="px-4 py-3 text-right">Net PnL</th>
              <th className="px-4 py-3 text-center">Max DD</th>
              <th className="px-4 py-3 text-center">Số Chốt Hôm Nay</th>
            </tr>
          </thead>
          <tbody>
            {champions.length === 0 ? (
              <tr>
                <td colSpan={6} className="text-center py-12 text-gray-500">
                  Chưa có dữ liệu. Chạy <code className="text-purple-400">report_top10_experts.py</code> để tạo leaderboard.
                </td>
              </tr>
            ) : champions.map((champ, idx) => (
              <ChampionRow 
                key={idx}
                champ={champ}
                idx={idx}
                isExpanded={expanded === idx}
                onToggleExpand={() => setExpanded(expanded === idx ? null : idx)}
              />
            ))}
          </tbody>
        </table>
      </div>

      {/* Footer */}
      <p className="text-xs text-gray-600 text-center">
        Bấm vào từng hàng để xem xác suất chi tiết. Dữ liệu từ Holdout 5 năm OOS.
      </p>
    </div>
  );
}
