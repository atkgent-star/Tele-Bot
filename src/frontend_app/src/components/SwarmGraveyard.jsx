import { useState, useEffect } from 'react';
import { Skull, RefreshCw, Loader2, AlertCircle, TrendingDown } from 'lucide-react';
import { getAgentsLifecycle } from '../services/api';

const STATUS_CONFIG = {
  Dead:      { color: 'text-red-400',    bg: 'bg-red-500/10',    border: 'border-red-500/20',    icon: '💀', label: 'Đã Chết' },
  Probation: { color: 'text-yellow-400', bg: 'bg-yellow-500/10', border: 'border-yellow-500/20', icon: '⚠️', label: 'Theo Dõi' },
  Hibernate: { color: 'text-blue-400',   bg: 'bg-blue-500/10',   border: 'border-blue-500/20',   icon: '❄️', label: 'Ngủ Đông' },
};

export default function SwarmGraveyard() {
  const [data, setData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await getAgentsLifecycle();
      if (res.data && res.data.success) {
        setData(res.data.data || []);
        setLastUpdated(new Date().toLocaleTimeString('vi-VN'));
      }
    } catch (err) {
      setError('Không thể tải dữ liệu vòng đời Agent.');
      console.error('[SwarmGraveyard]', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    fetchData();
    window.addEventListener('dashboard_refresh', fetchData);
    return () => {
      window.removeEventListener('dashboard_refresh', fetchData);
    };
  }, []);

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Skull className="text-red-400" size={22} />
          <div>
            <h2 className="text-xl font-bold text-gray-100">Swarm Graveyard</h2>
            <p className="text-xs text-gray-500">Agent bị xử lý trong 7 ngày qua (PnL âm)</p>
          </div>
        </div>
        <button
          onClick={fetchData}
          disabled={loading}
          className="flex items-center gap-2 text-xs text-gray-400 hover:text-gray-200 bg-[#1a1a1f] border border-[#2e2e36] px-3 py-1.5 rounded-lg transition-colors"
        >
          <RefreshCw size={12} className={loading ? 'animate-spin' : ''} />
          {lastUpdated ? `Lúc ${lastUpdated}` : 'Tải'}
        </button>
      </div>

      {/* States */}
      {loading && data.length === 0 ? (
        <div className="flex items-center gap-3 justify-center h-40 text-gray-500">
          <Loader2 size={18} className="animate-spin text-red-400" />
          <span className="text-sm">Đang quét danh sách Agent...</span>
        </div>
      ) : error ? (
        <div className="flex items-center gap-2 p-4 rounded-xl bg-red-500/10 border border-red-500/20 text-red-400 text-sm">
          <AlertCircle size={16} /> {error}
        </div>
      ) : data.length === 0 ? (
        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-10 text-center">
          <div className="text-4xl mb-3">🎉</div>
          <div className="text-green-400 font-semibold">Không có Agent nào bị xử lý!</div>
          <div className="text-gray-500 text-xs mt-1">Toàn bộ Swarm đang hoạt động tốt trong 7 ngày qua.</div>
        </div>
      ) : (
        <div className="space-y-3">
          {/* Summary badges */}
          <div className="flex gap-3 flex-wrap">
            {['Dead', 'Probation', 'Hibernate'].map(status => {
              const count = data.filter(d => d.status === status).length;
              if (count === 0) return null;
              const cfg = STATUS_CONFIG[status];
              return (
                <span key={status} className={`text-xs font-bold px-3 py-1 rounded-full border ${cfg.bg} ${cfg.color} ${cfg.border}`}>
                  {cfg.icon} {count} {cfg.label}
                </span>
              );
            })}
          </div>

          {/* Agent List */}
          <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#2e2e36] text-gray-500 text-xs uppercase">
                  <th className="px-4 py-3 text-left">Trạng thái</th>
                  <th className="px-4 py-3 text-left">Model ID</th>
                  <th className="px-4 py-3 text-right">PnL (7 ngày)</th>
                  <th className="px-4 py-3 text-left">Lý do</th>
                </tr>
              </thead>
              <tbody>
                {data.map((agent, idx) => {
                  const cfg = STATUS_CONFIG[agent.status] || STATUS_CONFIG['Probation'];
                  return (
                    <tr key={idx} className="border-b border-[#2e2e36] last:border-0 hover:bg-[#25252b] transition-colors">
                      <td className="px-4 py-3">
                        <span className={`inline-flex items-center gap-1 text-xs font-bold px-2 py-0.5 rounded-full border ${cfg.bg} ${cfg.color} ${cfg.border}`}>
                          {cfg.icon} {cfg.label}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-gray-300 max-w-[200px] truncate" title={agent.id}>
                        {agent.id?.replace(/^champion_\d+_/, '').replace(/_win_\d+$/, '') || agent.id}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <span className="flex items-center justify-end gap-1 text-red-400 font-bold">
                          <TrendingDown size={12} />
                          {(agent.pnl || 0).toLocaleString('vi-VN')}đ
                        </span>
                      </td>
                      <td className="px-4 py-3 text-xs text-gray-500">{agent.reason || '—'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
