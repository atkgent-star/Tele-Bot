import { useState, useEffect } from 'react';
import { Cpu, BarChart2, Target, DollarSign, Loader2, AlertCircle } from 'lucide-react';
import { getAllocatorStatus } from '../services/api';

export default function AllocatorWidget() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    const fetch = async () => {
      try {
        setLoading(true);
        const res = await getAllocatorStatus();
        if (res.data) setData(res.data);
      } catch (err) {
        setError('Không thể kết nối /api/allocator/status');
        console.error('[AllocatorWidget]', err);
      } finally {
        setLoading(false);
      }
    };
    fetch();
    window.addEventListener('dashboard_refresh', fetch);
    return () => {
      window.removeEventListener('dashboard_refresh', fetch);
    };
  }, []);

  if (loading) return (
    <div className="flex items-center gap-3 justify-center h-40 text-gray-500">
      <Loader2 size={18} className="animate-spin text-yellow-400" />
      <span className="text-sm">Đang tải A_Allocator...</span>
    </div>
  );

  if (error) return (
    <div className="flex items-center gap-2 p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm">
      <AlertCircle size={16} /> {error}
    </div>
  );

  const allocations = data?.allocations || [];
  const final = data?.final_decision || null;
  const drawdown = data?.drawdown_pct ?? 100;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Cpu className="text-yellow-400" size={22} />
        <div>
          <h2 className="text-xl font-bold text-gray-100">A_Allocator / M8</h2>
          <p className="text-xs text-gray-500">Swarm Oracle — Phân bổ vốn Kelly</p>
        </div>
      </div>

      {/* Kelly Allocation Bars */}
      {allocations.length > 0 ? (
        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-5 space-y-4">
          <div className="flex items-center gap-2 mb-2">
            <BarChart2 size={14} className="text-gray-400" />
            <span className="text-sm font-semibold text-gray-300">Phân Bổ Vốn Kelly</span>
          </div>
          {allocations.map((a, i) => (
            <div key={i} className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-gray-400 font-mono truncate max-w-[200px]" title={a.model}>
                  {a.model?.replace(/^champion_\d+_/, '').replace(/_win_\d+$/, '') || `Model #${i+1}`}
                </span>
                <span className={`font-bold ${i === 0 ? 'text-yellow-400' : i === 1 ? 'text-blue-400' : 'text-gray-300'}`}>
                  {a.pct}%
                </span>
              </div>
              <div className="w-full h-1.5 bg-[#2e2e36] rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-700 ${i === 0 ? 'bg-yellow-400' : i === 1 ? 'bg-blue-400' : 'bg-gray-500'}`}
                  style={{ width: `${a.pct}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-5 text-center text-gray-600 text-sm">
          Chưa có lệnh phân bổ nào trong ngày hôm nay.
        </div>
      )}

      {/* Final Decision */}
      {final && (
        <div className={`bg-[#1a1a1f] border rounded-xl p-5 ${
          final.action === 'BET' ? 'border-yellow-500/30' : 'border-gray-600/30'
        }`}>
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Target size={16} className="text-yellow-400" />
              <span className="text-sm font-semibold text-gray-300">Quyết Định Chốt Hôm Nay</span>
            </div>
            <span className={`text-xs font-bold px-3 py-1 rounded-full ${
              final.action === 'BET'
                ? 'bg-yellow-500/20 text-yellow-300 border border-yellow-500/30'
                : 'bg-gray-600/20 text-gray-400 border border-gray-600/30'
            }`}>
              {final.action === 'BET' ? '⚡ BET' : '👀 OBSERVE'}
            </span>
          </div>

          <div className="flex items-center gap-6">
            {/* Target Number */}
            <div className="text-center">
              <div className="text-4xl font-black text-red-400 bg-[#121214] border border-red-500/50 w-16 h-16 flex items-center justify-center rounded-xl">
                {String(final.number).padStart(2, '0')}
              </div>
              <div className="text-xs text-gray-500 mt-1">Tín hiệu phân bổ</div>
            </div>

            {/* Details */}
            <div className="flex flex-col gap-1 text-xs">
              <div className="flex gap-2 items-center">
                <span className="text-gray-500">Vùng:</span>
                <span className="text-gray-200 font-semibold">{final.region || 'MB'}</span>
              </div>
              <div className="flex gap-2 items-center">
                <span className="text-gray-500">Độ tin:</span>
                <span className="text-purple-400 font-bold">{final.confidence?.toFixed(1)}%</span>
              </div>
              <div className="flex gap-2 items-center">
                <DollarSign size={12} className="text-gray-500" />
                <span className="text-gray-500">Drawdown còn lại:</span>
                <span className={`font-bold ${drawdown > 50 ? 'text-green-400' : drawdown > 20 ? 'text-yellow-400' : 'text-red-400'}`}>
                  {drawdown}%
                </span>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
