import { useState, useEffect } from 'react';
import { Cpu, BarChart2, Target, DollarSign, Loader2, AlertCircle, ShieldAlert, Zap, Award, Layers } from 'lucide-react';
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
      <span className="text-sm">Đang tải A_Allocator 2.0...</span>
    </div>
  );

  if (error) return (
    <div className="flex items-center gap-2 p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm">
      <AlertCircle size={16} /> {error}
    </div>
  );

  const stance = data?.stance || { mode: 'BALANCED', leverage_multiplier: 1.0 };
  const mode = stance.mode || 'BALANCED';
  const leverage = stance.leverage_multiplier ?? 1.0;
  const targets = data?.targets || {};
  const totalCost = data?.total_portfolio_cost ?? 0;
  const budgetCeiling = data?.budget_ceiling_vnd ?? 1500000;
  const expectedRoi = data?.portfolio_roi ?? 0;

  const isNoTrade = mode === 'NO_TRADE';
  const isOverdrive = mode === 'SNIPER_OVERDRIVE';

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Cpu className="text-yellow-400" size={22} />
          <div>
            <h2 className="text-xl font-bold text-gray-100 flex items-center gap-2">
              A_Allocator 2.0
              <span className="text-[10px] px-2 py-0.5 rounded bg-yellow-400/10 text-yellow-400 border border-yellow-400/20 font-mono">
                AUTONOMOUS
              </span>
            </h2>
            <p className="text-xs text-gray-500">Portfolio Commander — 6-Target Combinatorial Solver</p>
          </div>
        </div>

        {/* Stance Badge */}
        <div className={`px-3 py-1 rounded-full text-xs font-bold flex items-center gap-1.5 border ${
          isNoTrade
            ? 'bg-red-500/10 text-red-400 border-red-500/30'
            : isOverdrive
            ? 'bg-yellow-400/10 text-yellow-400 border-yellow-400/30 animate-pulse'
            : 'bg-blue-500/10 text-blue-400 border-blue-500/30'
        }`}>
          {isNoTrade ? <ShieldAlert size={14} /> : isOverdrive ? <Zap size={14} /> : <Target size={14} />}
          <span>{mode} ({leverage.toFixed(1)}x)</span>
        </div>
      </div>

      {/* Portfolio Overview Summary Card */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-3.5">
          <div className="text-[11px] text-gray-400 font-medium">Tổng Vốn Phân Bổ</div>
          <div className="text-base font-bold text-gray-100 mt-1 font-mono">
            {totalCost.toLocaleString('vi-VN')} ₫
          </div>
        </div>

        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-3.5">
          <div className="text-[11px] text-gray-400 font-medium">Trần An Toàn (15% Cap)</div>
          <div className="text-base font-bold text-yellow-400 mt-1 font-mono">
            {budgetCeiling.toLocaleString('vi-VN')} ₫
          </div>
        </div>

        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-3.5">
          <div className="text-[11px] text-gray-400 font-medium">Lợi Nhuận Kỳ Vọng</div>
          <div className={`text-base font-bold mt-1 font-mono ${expectedRoi >= 0 ? 'text-green-400' : 'text-red-400'}`}>
            {expectedRoi >= 0 ? `+${expectedRoi.toFixed(1)}%` : `${expectedRoi.toFixed(1)}%`}
          </div>
        </div>

        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-3.5">
          <div className="text-[11px] text-gray-400 font-medium">Số Targets Kích Hoạt</div>
          <div className="text-base font-bold text-blue-400 mt-1 font-mono">
            {isNoTrade ? '0 / 6' : `${Object.keys(targets).length} / 6`}
          </div>
        </div>
      </div>

      {/* 6 Targets Grid */}
      {isNoTrade ? (
        <div className="bg-[#1a1a1f] border border-red-500/20 rounded-xl p-6 text-center space-y-2">
          <ShieldAlert size={32} className="text-red-400 mx-auto" />
          <div className="text-sm font-bold text-red-300">TRẠNG THÁI: ĐỨNG NGOÀI BẢO TOÀN VỐN (NO_TRADE)</div>
          <div className="text-xs text-gray-400 max-w-md mx-auto">
            Hệ thống kích hoạt cơ chế Cash Defense do phát hiện độ phân kỳ cao hoặc điều kiện thị trường không thuận lợi.
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
          {/* Target: Top2 */}
          <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-4 space-y-2.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-yellow-400 flex items-center gap-1.5">
                <Award size={14} /> Top2
              </span>
              <span className="text-gray-500 font-mono">1:70</span>
            </div>
            <div className="text-xs text-gray-300 font-mono space-y-1">
              {targets.top2?.orders?.slice(0, 3).map((o, idx) => (
                <div key={idx} className="flex justify-between">
                  <span className="text-yellow-300 font-bold">{o.selection}</span>
                  <span className="text-gray-400">{o.cost_vnd?.toLocaleString('vi-VN')} ₫</span>
                </div>
              )) || <div className="text-gray-500 text-[11px]">Không có lệnh</div>}
            </div>
          </div>

          {/* Target: Top3 */}
          <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-4 space-y-2.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-purple-400 flex items-center gap-1.5">
                <Target size={14} /> Top3
              </span>
              <span className="text-gray-500 font-mono">1:400</span>
            </div>
            <div className="text-xs text-gray-300 font-mono">
              {targets.top3?.orders?.length > 0 ? (
                <div className="space-y-1">
                  <div className="text-purple-300 font-semibold">{targets.top3.orders.length} Vé (10 Tâm Số)</div>
                  <div className="text-gray-400 text-[11px] truncate">
                    {targets.top3.orders.slice(0, 4).map(o => o.selection).join(', ')}...
                  </div>
                </div>
              ) : <div className="text-gray-500 text-[11px]">Không có lệnh</div>}
            </div>
          </div>

          {/* Target: Match2 */}
          <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-4 space-y-2.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-blue-400 flex items-center gap-1.5">
                <Layers size={14} /> Match2
              </span>
              <span className="text-gray-500 font-mono">23:80</span>
            </div>
            <div className="text-xs text-gray-300 font-mono space-y-1">
              {targets.match2?.orders?.slice(0, 3).map((o, idx) => (
                <div key={idx} className="flex justify-between">
                  <span className="text-blue-300 font-bold">{o.selection} ({o.contracts} HĐ)</span>
                  <span className="text-gray-400">{o.cost_vnd?.toLocaleString('vi-VN')} ₫</span>
                </div>
              )) || <div className="text-gray-500 text-[11px]">Không có lệnh</div>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
