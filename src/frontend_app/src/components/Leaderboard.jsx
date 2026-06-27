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
              <th className="py-3 px-6">Region</th>
              <th className="py-3 px-6">Dự Báo Chốt Số</th>
              <th className="py-3 px-6">Win Rate</th>
              <th className="py-3 px-6">Net PnL (VND)</th>
              <th className="py-3 px-6">Max Drawdown</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#2e2e36]">
            {champions.length === 0 && !loading && (
              <tr>
                <td colSpan="7" className="py-8 text-center text-gray-500">
                  Chưa có dữ liệu Leaderboard. Vui lòng chạy lại tiến trình Inference.
                </td>
              </tr>
            )}
            
            {champions.map((champ) => (
              <React.Fragment key={champ.name}>
                <tr 
                  className={`hover:bg-[#25252b]/50 transition-colors cursor-pointer ${expandedRow === champ.name ? 'bg-[#25252b]/30' : ''}`}
                  onClick={() => toggleRow(champ.name)}
                >
                  <td className="py-4 px-6">
                    {champ.rank === 1 ? <Medal size={20} className="text-yellow-400" /> :
                     champ.rank === 2 ? <Medal size={20} className="text-gray-300" /> :
                     champ.rank === 3 ? <Medal size={20} className="text-orange-400" /> :
                     <span className="text-gray-500 font-mono pl-1">{champ.rank}</span>}
                  </td>
                  <td className="py-4 px-6 font-mono text-sm text-purple-300 flex items-center gap-2">
                    {champ.name}
                    {expandedRow === champ.name ? <ChevronUp size={16} className="text-gray-500" /> : <ChevronDown size={16} className="text-gray-500" />}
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
                  <td className="py-4 px-6 text-green-400">{typeof champ.win_rate === 'number' ? (champ.win_rate > 1 ? champ.win_rate.toFixed(1) : (champ.win_rate * 100).toFixed(1)) : '0.0'}%</td>
                  <td className={`py-4 px-6 font-semibold ${champ.net_pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                    {champ.net_pnl > 0 ? '+' : ''}{formatVND(champ.net_pnl)}
                  </td>
                  <td className="py-4 px-6 text-red-400">{typeof champ.max_drawdown === 'number' ? (champ.max_drawdown > 1 ? champ.max_drawdown.toFixed(1) : (champ.max_drawdown * 100).toFixed(1)) : '0.0'}%</td>
                </tr>
                
                {expandedRow === champ.name && (
                  <tr className="bg-[#1a1a1f] border-b border-[#2e2e36]">
                    <td colSpan="7" className="p-0">
                      <div className="p-6 bg-[#1a1a1f] border-x-4 border-l-purple-500 border-r-transparent grid grid-cols-1 md:grid-cols-2 gap-8 shadow-inner">
                        <div>
                          <h3 className="text-sm font-semibold text-purple-400 mb-2">PRUDEX Compass</h3>
                          <PrudexRadarChart />
                        </div>
                        <div>
                          <XAIReport />
                        </div>
                      </div>
                    </td>
                  </tr>
                )}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
