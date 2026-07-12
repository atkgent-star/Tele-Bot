import React, { useState, useEffect } from 'react';
import { Medal, Download, ChevronDown, ChevronUp, RefreshCw } from 'lucide-react';
import PrudexRadarChart from './PrudexRadarChart';
import XAIReport from './XAIReport';
import { getLeaderboard } from '../services/api';

export default function Leaderboard() {
  const [expandedRow, setExpandedRow] = useState(null);
  const [champions, setChampions] = useState([]);
  const [reportDate, setReportDate] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sortBy, setSortBy] = useState('prudex');

  const sortedChampions = [...champions].sort((a, b) => {
    if (sortBy === 'prudex') {
      return (b.prudex_score || 0) - (a.prudex_score || 0);
    }
    return (b.net_pnl || 0) - (a.net_pnl || 0);
  });

  const handleDownloadCSV = (champ) => {
    if (!champ.daily_pnl_series || champ.daily_pnl_series.length === 0) {
      alert("Kh├┤ng c├│ dß╗» liß╗çu PnL series cho model n├áy.");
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

  const fetchLeaderboard = async () => {
    setLoading(true);
    try {
      const res = await getLeaderboard();
      if (res.data && res.data.champions) {
        setChampions(res.data.champions);
        setReportDate(res.data.date);
      }
    } catch (err) {
      console.error('Failed to fetch leaderboard', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLeaderboard();
  }, []);

  const toggleRow = (name) => {
    if (expandedRow === name) {
      setExpandedRow(null);
    } else {
      setExpandedRow(name);
    }
  };

  const formatVND = (amount) => {
    return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(amount);
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-xl font-bold flex items-center gap-3">Champion Leaderboard</h2>
          <p className="text-sm text-gray-400 mt-1">
            Top performing models post Holdout Validation. 
            {reportDate && <span className="ml-2 px-2 py-0.5 bg-purple-500/10 text-purple-400 rounded border border-purple-500/20 text-xs">Date: {reportDate}</span>}
          </p>
        </div>
        <div className="flex gap-2">
          <select 
            value={sortBy} 
            onChange={(e) => setSortBy(e.target.value)}
            className="bg-[#1a1a1f] hover:bg-[#25252b] border border-[#2e2e36] text-white px-3 py-2 rounded-lg text-sm transition-colors outline-none cursor-pointer"
          >
            <option value="prudex">Xß║┐p hß║íng: PRUDEX Score</option>
            <option value="pnl">Xß║┐p hß║íng: Net PnL</option>
          </select>
          <button 
            onClick={fetchLeaderboard}
            disabled={loading}
            className="bg-[#1a1a1f] hover:bg-[#25252b] border border-[#2e2e36] text-white px-4 py-2 rounded-lg font-medium transition-colors flex items-center gap-2 text-sm"
          >
            <RefreshCw size={16} className={loading ? "animate-spin" : ""} /> Refresh
          </button>
          <button className="bg-[#1a1a1f] hover:bg-[#25252b] border border-[#2e2e36] text-white px-4 py-2 rounded-lg font-medium transition-colors flex items-center gap-2 text-sm">
            <Download size={16} /> Export JSON
          </button>
        </div>
      </div>

      <div className="bg-[#1a1a1f] rounded-xl border border-[#2e2e36] overflow-hidden">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="bg-[#25252b] text-gray-400 text-xs uppercase font-semibold">
              <th className="py-3 px-6">Rank</th>
              <th className="py-3 px-6">Model ID</th>
              <th className="py-3 px-6">Chß╗®ng nhß║¡n</th>
              <th className="py-3 px-6">Kiß║┐p OOS</th>
              <th className="py-3 px-6">Sharpe</th>
              <th className="py-3 px-6">Region</th>
              <th className="py-3 px-6">Dß╗▒ B├ío Chß╗æt Sß╗æ</th>
              <th className="py-3 px-6">PRUDEX</th>
              <th className="py-3 px-6">Win Rate</th>
              <th className="py-3 px-6">Net PnL (VND)</th>
              <th className="py-3 px-6">Max Drawdown</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#2e2e36]">
            {champions.length === 0 && !loading && (
              <tr>
                <td colSpan="11" className="py-8 text-center text-gray-500">
                  Chã░a c├│ dß╗» liß╗çu Leaderboard. Vui l├▓ng chß║íy lß║íi tiß║┐n tr├¼nh Inference.
                </td>
              </tr>
            )}
            
            {sortedChampions.map((champ, index) => {
              const displayRank = index + 1;
              return (
              <React.Fragment key={champ.name}>
                <tr 
                  className={`hover:bg-[#25252b]/50 transition-colors cursor-pointer ${expandedRow === champ.name ? 'bg-[#25252b]/30' : ''}`}
                  onClick={() => toggleRow(champ.name)}
                >
                  <td className="py-4 px-6">
                    {displayRank === 1 ? <Medal size={20} className="text-yellow-400" /> :
                     displayRank === 2 ? <Medal size={20} className="text-gray-300" /> :
                     displayRank === 3 ? <Medal size={20} className="text-orange-400" /> :
                     <span className="text-gray-500 font-mono pl-1">{displayRank}</span>}
                  </td>
                  <td className="py-4 px-6 font-mono text-sm text-purple-300 flex items-center gap-2">
                    {champ.name}
                    {expandedRow === champ.name ? <ChevronUp size={16} className="text-gray-500" /> : <ChevronDown size={16} className="text-gray-500" />}
                  </td>
                  <td className="py-4 px-6">
                    {champ.wfo_certified ? (
                      <span className="px-2 py-1 bg-green-500/20 text-green-400 rounded-full text-xs font-semibold">­ƒƒó WFO Certified</span>
                    ) : (
                      <span className="px-2 py-1 bg-orange-500/20 text-orange-400 rounded-full text-xs font-semibold">ÔÜá´©Å Legacy</span>
                    )}
                  </td>
                  <td className="py-4 px-6">
                    {champ.wfo_certified ? <span className="font-mono">{champ.n_folds} kiß║┐p</span> : <span className="text-gray-600">ÔÇö</span>}
                  </td>
                  <td className="py-4 px-6">
                    {champ.wfo_certified ? (
                      <span className={`font-mono font-semibold ${champ.sharpe_ratio > 0.5 ? 'text-green-400' : 'text-red-400'}`}>
                        {champ.sharpe_ratio}
                      </span>
                    ) : <span className="text-gray-600">ÔÇö</span>}
                  </td>
                  <td className="py-4 px-6">
                    <span className="bg-gray-800 text-gray-300 text-xs px-2 py-1 rounded">{champ.region}</span>
                  </td>
                  <td className="py-4 px-6">
                    <div className="flex gap-1.5">
                      {champ.numbers && champ.numbers.map((num, i) => (
                        <span key={i} className="px-2 py-0.5 bg-black rounded-md text-red-500 border border-red-500/30 font-mono font-bold text-sm">
                          {num.toString().padStart(2, '0')}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="py-4 px-6 text-purple-400 font-bold">{champ.prudex_score || 'N/A'}</td>
                  <td className="py-4 px-6 text-green-400">{typeof champ.win_rate === 'number' ? (champ.win_rate > 1 ? champ.win_rate.toFixed(1) : (champ.win_rate * 100).toFixed(1)) : '0.0'}%</td>
                  <td className={`py-4 px-6 font-semibold ${champ.net_pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                    {champ.net_pnl > 0 ? '+' : ''}{formatVND(champ.net_pnl)}
                  </td>
                  <td className="py-4 px-6 text-red-400">{typeof champ.max_drawdown === 'number' ? (champ.max_drawdown > 1 ? champ.max_drawdown.toFixed(1) : (champ.max_drawdown * 100).toFixed(1)) : '0.0'}%</td>
                </tr>
                
                {expandedRow === champ.name && (
                  <tr className="bg-[#1a1a1f] border-b border-[#2e2e36]">
                    <td colSpan="11" className="p-0">
                      <div className="p-6 bg-[#1a1a1f] border-x-4 border-l-purple-500 border-r-transparent grid grid-cols-1 md:grid-cols-3 gap-8 shadow-inner">
                        <div className="col-span-1">
                          <h3 className="text-sm font-semibold text-purple-400 mb-2">PRUDEX Compass</h3>
                          <PrudexRadarChart data={champ.prudex_details} />
                        </div>
                        <div className="col-span-1">
                          <h3 className="text-sm font-semibold text-blue-400 mb-4">Chi Tiß║┐t Holdout 5-N─âm</h3>
                          <div className="space-y-3 text-sm text-gray-300">
                             <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                               <span>Vß╗æn thß╗▒c tß║┐ cß║ºn:</span> 
                               <span className="font-mono text-red-400">{champ.actual_capital_required ? formatVND(champ.actual_capital_required) : 'N/A'}</span>
                             </div>
                             <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                               <span>Lß╗çnh TB / Ng├áy:</span> 
                               <span className="font-mono">{champ.avg_bets_per_day || 'N/A'}</span>
                             </div>
                             <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                               <span>Lß╗çnh ─æ├ính / Sß╗æ tr├║ng:</span> 
                               <span className="font-mono">{champ.n_bets || 0} / {champ.n_wins || 0}</span>
                             </div>
                             <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                               <span>Chuß╗ùi thß║»ng Max:</span> 
                               <div className="text-right">
                                 <span className="font-mono text-green-400">{champ.max_win_streak || 0} ng├áy</span>
                                 {champ.max_win_period && champ.max_win_period.start !== "N/A" && (
                                   <div className="text-[10px] text-gray-500 mt-0.5">
                                     ({champ.max_win_period.start} Ô×ö {champ.max_win_period.end})
                                   </div>
                                 )}
                               </div>
                             </div>
                             <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                               <span>Chuß╗ùi thua Max:</span> 
                               <div className="text-right">
                                 <span className="font-mono text-red-400">{champ.max_lose_streak || 0} ng├áy</span>
                                 {champ.max_lose_period && champ.max_lose_period.start !== "N/A" && (
                                   <div className="text-[10px] text-gray-500 mt-0.5">
                                     ({champ.max_lose_period.start} Ô×ö {champ.max_lose_period.end})
                                   </div>
                                 )}
                               </div>
                             </div>
                             <div className="flex justify-between border-b border-[#2e2e36] pb-1">
                               <span>Lß║ºn Win Gß║ºn Nhß║Ñt:</span> 
                               <span className="font-mono text-green-400">{champ.last_win_date || 'N/A'}</span>
                             </div>
                          </div>
                          
                          <button 
                            onClick={(e) => { e.stopPropagation(); handleDownloadCSV(champ); }}
                            className="mt-4 w-full bg-blue-600 hover:bg-blue-500 text-white py-1.5 rounded text-xs font-semibold transition-colors flex items-center justify-center gap-2"
                          >
                            <Download size={14} />
                            Tß║úi B├ío C├ío PnL Lß╗ïch Sß╗¡ (CSV)
                          </button>
                        </div>
                        <div className="col-span-1">
                          <XAIReport features={champ.xai_features} />
                        </div>
                      </div>
                    </td>
                  </tr>
                )}
              </React.Fragment>
            )})}
          </tbody>
        </table>
      </div>
    </div>
  );
}
