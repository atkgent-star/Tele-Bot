import { useState, useEffect } from 'react';
import { Eye, EyeOff, CheckSquare, Square, X, SlidersHorizontal, Users } from 'lucide-react';
import { useChampions } from '../contexts/ChampionContext';
import { getLeaderboard } from '../services/api';

/**
 * ChampionSelector — Panel chọn champion hiển thị
 * Được nhúng vào App.jsx dạng modal/overlay slide-in từ phải
 */
export default function ChampionSelector({ onClose }) {
  const { allChampions, setAllChampions, visibleChampions, toggleChampion, showAll, hideAll } = useChampions();
  const [search, setSearch] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  useEffect(() => {
    if (allChampions.length === 0) {
      setIsLoading(true);
      getLeaderboard()
        .then(res => {
          if (res.data && res.data.champions) {
            setAllChampions(res.data.champions);
          }
        })
        .catch(err => console.error("[ChampionSelector] Lỗi tải danh sách champion:", err))
        .finally(() => setIsLoading(false));
    }
  }, [allChampions.length, setAllChampions]);

  const filtered = allChampions.filter(c =>
    c.name?.toLowerCase().includes(search.toLowerCase())
  );

  const visibleCount = visibleChampions ? visibleChampions.size : allChampions.length;
  const totalCount = allChampions.length;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      onClick={onClose}
    >
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" />

      {/* Panel */}
      <div
        className="relative w-[360px] h-full bg-[#1a1a1f] border-l border-[#2e2e36] flex flex-col shadow-2xl animate-slide-in"
        onClick={e => e.stopPropagation()}
      >
        {/* Header */}
        <div className="p-5 border-b border-[#2e2e36] flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-purple-500/10">
              <SlidersHorizontal size={18} className="text-purple-400" />
            </div>
            <div>
              <h2 className="font-bold text-gray-100 text-sm">Champion Visibility</h2>
              <p className="text-xs text-gray-500 mt-0.5">
                {visibleCount}/{totalCount} đang hiển thị
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg text-gray-500 hover:text-gray-300 hover:bg-[#2e2e36] transition-colors"
          >
            <X size={18} />
          </button>
        </div>

        {/* Search */}
        <div className="px-4 pt-4 pb-2">
          <input
            type="text"
            placeholder="Tìm champion..."
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-2 text-sm text-gray-200 placeholder-gray-600 focus:outline-none focus:border-purple-500/60 transition-colors"
          />
        </div>

        {/* Quick Actions */}
        <div className="px-4 pb-3 flex gap-2">
          <button
            onClick={showAll}
            className="flex-1 flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-xs font-semibold bg-green-500/10 text-green-400 hover:bg-green-500/20 border border-green-500/20 transition-colors"
          >
            <Eye size={13} /> Hiện tất cả
          </button>
          <button
            onClick={hideAll}
            className="flex-1 flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-xs font-semibold bg-red-500/10 text-red-400 hover:bg-red-500/20 border border-red-500/20 transition-colors"
          >
            <EyeOff size={13} /> Ẩn tất cả
          </button>
        </div>

        {/* Champion List */}
        <div className="flex-1 overflow-y-auto px-4 pb-4 space-y-2">
          {filtered.length === 0 && (
            <div className="text-center py-12 text-gray-600 text-sm flex flex-col items-center gap-3">
              <Users size={32} className="opacity-30" />
              {isLoading
                ? 'Đang tải danh sách champion...'
                : allChampions.length === 0
                ? 'Chưa có champion nào. Vui lòng kiểm tra lại dữ liệu.'
                : 'Không tìm thấy champion khớp.'}
            </div>
          )}

          {filtered.map((champ, idx) => {
            const isOn = visibleChampions ? visibleChampions.has(champ.name) : true;
            const rank = champ.rank || idx + 1;

            return (
              <button
                key={champ.name}
                onClick={() => toggleChampion(champ.name)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg border transition-all duration-200 text-left group ${
                  isOn
                    ? 'bg-purple-500/5 border-purple-500/20 hover:bg-purple-500/10'
                    : 'bg-[#121214] border-[#2e2e36] hover:border-[#3a3a42] opacity-50 hover:opacity-70'
                }`}
              >
                {/* Toggle Icon */}
                <span className={`shrink-0 ${isOn ? 'text-purple-400' : 'text-gray-600'}`}>
                  {isOn ? <CheckSquare size={16} /> : <Square size={16} />}
                </span>

                {/* Rank Badge */}
                <span className={`shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-bold ${
                  rank === 1 ? 'bg-yellow-500/20 text-yellow-400' :
                  rank === 2 ? 'bg-gray-400/20 text-gray-300' :
                  rank === 3 ? 'bg-orange-600/20 text-orange-400' :
                  'bg-[#2e2e36] text-gray-400'
                }`}>
                  {rank}
                </span>

                {/* Name & Stats */}
                <div className="flex-1 min-w-0">
                  <div className="text-sm font-semibold text-gray-200 truncate">{champ.name}</div>
                  {(champ.win_rate !== undefined || champ.net_pnl !== undefined) && (
                    <div className="flex items-center gap-3 mt-0.5">
                      {champ.win_rate !== undefined && (
                        <span className="text-[10px] text-green-400">
                          WR {(champ.win_rate * 100).toFixed(1)}%
                        </span>
                      )}
                      {champ.net_pnl !== undefined && (
                        <span className={`text-[10px] font-mono ${champ.net_pnl >= 0 ? 'text-blue-400' : 'text-red-400'}`}>
                          {(() => {
                            const abs = Math.abs(champ.net_pnl);
                            const sign = champ.net_pnl >= 0 ? '+' : '-';
                            if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(2)}M ₫`;
                            if (abs >= 100_000) return `${sign}${(abs / 1_000).toFixed(0)}K ₫`;
                            return `${sign}${abs.toFixed(0)}K ₫`;
                          })()}
                        </span>
                      )}

                    </div>
                  )}
                </div>

                {/* Eye indicator */}
                <span className={`shrink-0 transition-opacity ${isOn ? 'text-purple-400 opacity-80' : 'text-gray-700 opacity-0 group-hover:opacity-40'}`}>
                  {isOn ? <Eye size={14} /> : <EyeOff size={14} />}
                </span>
              </button>
            );
          })}
        </div>

        {/* Footer info */}
        <div className="p-4 border-t border-[#2e2e36]">
          <p className="text-[10px] text-gray-600 text-center leading-relaxed">
            Cài đặt được lưu tự động vào localStorage.
            <br />Áp dụng cho Overview · Leaderboard · Grading & Analytics
          </p>
        </div>
      </div>
    </div>
  );
}
