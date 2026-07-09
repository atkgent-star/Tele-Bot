import { useState, useEffect } from 'react';
import { Activity, Database, Zap, TrendingUp, Sparkles, ShieldAlert } from 'lucide-react';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { getLatestPredictions, getGradingHistory, getSystemDefenses, getSystemStats } from '../services/api';


export default function Overview() {
  const [predictions, setPredictions] = useState([]);
  const [inferDate, setInferDate] = useState(null);
  const [chartData, setChartData] = useState([]);
  const [defenses, setDefenses] = useState({});
  const [stats, setStats] = useState({
    active_streams: '--',
    champion_count: '--',
    total_pnl_mb: null,
    total_records: '--'
  });

  useEffect(() => {
    const fetchPredictions = async () => {
      try {
        const res = await getLatestPredictions();
        if (res.data && res.data.success) {
          setInferDate(res.data.date);
          setPredictions(res.data.data);
        }
      } catch (err) {
        console.error("Lỗi khi tải dự báo:", err);
      }
    };
    const fetchChartData = async () => {
      try {
        const res = await getGradingHistory();
        if (res.data && res.data.success) {
          setChartData(res.data.data);
        }
      } catch (err) {
        console.error("Lỗi tải lịch sử PnL:", err);
      }
    }
    const fetchDefenses = async () => {
      try {
        const res = await getSystemDefenses();
        if (res.data) {
          setDefenses(res.data);
        }
      } catch (err) {
        console.error("Lỗi tải System Defenses:", err);
      }
    };
    const fetchStats = async () => {
      try {
        const res = await getSystemStats();
        if (res.data && res.data.success) {
          setStats(res.data);
        }
      } catch (err) {
        console.error("Lỗi tải System Stats:", err);
      }
    };
    fetchPredictions();
    fetchChartData();
    fetchDefenses();
    fetchStats();
  }, []);

  return (
    <div className="space-y-6">
      {/* Defensive Guards Mini Banner */}
      <div className="bg-gradient-to-r from-[#1a1a1f] to-[#25252b] border border-[#2e2e36] rounded-xl p-4 flex flex-col md:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-3">
            <div className={`p-2 rounded-lg ${defenses.m5?.state === 'Trending' ? 'bg-green-500/10' : 'bg-yellow-500/10'}`}>
              <Activity size={18} className={defenses.m5?.state === 'Trending' ? 'text-green-500' : 'text-yellow-500'} />
            </div>
            <div>
              <div className="text-xs text-gray-400">B1 Regime Radar</div>
              <div className={`text-sm font-bold flex items-center gap-2 ${defenses.b1?.state === 'Trending' ? 'text-green-400' : 'text-yellow-400'}`}>
                {defenses.b1?.state || 'Loading...'} <span className={`w-2 h-2 rounded-full animate-pulse ${defenses.b1?.state === 'Trending' ? 'bg-green-500' : 'bg-yellow-500'}`}></span>
              </div>
            </div>
          </div>
          <div className="w-px h-8 bg-[#2e2e36]"></div>
          <div className="flex items-center gap-3">
            <div className={`p-2 rounded-lg ${defenses.b2?.status === 'active' ? 'bg-blue-500/10' : 'bg-gray-500/20'}`}>
              <Zap size={18} className={defenses.b2?.status === 'active' ? 'text-blue-500' : 'text-gray-500'} />
            </div>
            <div>
              <div className="text-xs text-gray-400">B2 Calibrator</div>
              <div className={`text-sm font-bold ${defenses.b2?.status === 'active' ? 'text-blue-400' : 'text-gray-500'}`}>
                {defenses.b2?.status === 'active' ? 'Active' : 'Waiting'} 
                <span className="text-xs ml-1 font-normal opacity-80">
                  ({defenses.b2?.method === 'isotonic_regression' ? 'Isotonic' : 'Platt'})
                </span>
              </div>
            </div>
          </div>
          <div className="w-px h-8 bg-[#2e2e36]"></div>
          <div className="flex items-center gap-3">
            <div className={`p-2 rounded-lg ${defenses.b3?.is_safe ? 'bg-purple-500/10' : 'bg-red-500/20'}`}>
              <ShieldAlert size={18} className={defenses.b3?.is_safe ? 'text-purple-500' : 'text-red-500'} />
            </div>
            <div>
              <div className="text-xs text-gray-400">B3 Circuit Breaker</div>
              <div className={`text-sm font-bold ${defenses.b3?.is_safe ? 'text-purple-400' : 'text-red-500'}`}>
                {defenses.b3?.is_safe ? 'System Safe' : 'Lockdown'} ({defenses.b3?.anomaly_score?.toFixed(2) || '...'})
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <StatCard title="Active Streams" value={stats.active_streams} icon={<Activity className="text-blue-400" />} />
        <StatCard title="Champion Models" value={stats.champion_count} icon={<Zap className="text-yellow-400" />} />
        <StatCard
          title="Total MB PnL"
          value={stats.total_pnl_mb !== null
            ? (stats.total_pnl_mb >= 0 ? '+' : '') + (stats.total_pnl_mb / 1_000_000).toFixed(2) + 'M'
            : '--'
          }
          icon={<TrendingUp className="text-green-400" />}
        />
        <StatCard title="DB Records" value={stats.total_records !== '--' ? stats.total_records.toLocaleString('vi-VN') : '--'} icon={<Database className="text-purple-400" />} />
      </div>

      {/* Top Predictions Section */}
      {inferDate && predictions.length > 0 && (
        <div className="bg-[#1a1a1f] p-6 rounded-xl border border-[#2e2e36]">
          <div className="flex items-center gap-2 mb-6">
            <Sparkles className="text-yellow-400" />
            <h3 className="text-lg font-bold text-gray-100">Dự Báo Chốt Số (Ngày {inferDate})</h3>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {predictions.map((p, idx) => {
              const displayName = p.model_name.includes('a_allocator') ? 'A_Allocator (Vanguard)' :
                                  p.model_name.includes('meta_evolution') ? 'M4 Meta-Evolution' :
                                  p.model_name.includes('m1') ? `Module 1: ${p.model_name.replace('m1_', '')}` :
                                  p.model_name.includes('m2') ? `Module 2: ${p.model_name.replace('m2_', '')}` : p.model_name;
              const colorClass = (p.model_name.includes('a_allocator') || p.model_name.includes('meta_evolution')) ? 'border-yellow-500/30 bg-yellow-500/5' :
                                 p.model_name.includes('m1') ? 'border-blue-500/30 bg-blue-500/5' :
                                 'border-red-500/30 bg-red-500/5';
              const textClass = (p.model_name.includes('a_allocator') || p.model_name.includes('meta_evolution')) ? 'text-yellow-400' :
                                p.model_name.includes('m1') ? 'text-blue-400' :
                                'text-red-400';
              return (
                <div key={idx} className={`p-4 rounded-lg border ${colorClass} flex flex-col gap-3`}>
                  <div className="flex justify-between items-start">
                    <span className="text-sm font-semibold text-gray-300">{displayName}</span>
                    <span className={`text-xs font-bold px-2 py-1 rounded bg-[#121214] ${textClass}`} title="Độ tự tin của Model (confidence_score), KHÔNG phải tỷ lệ thắng thực tế">
                      {Math.min((p.confidence_score || 0) * 100, 99.9).toFixed(1)}% Conf.
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2 mt-2">
                    {p.numbers && Array.isArray(p.numbers) && p.numbers.map((num, i) => {
                      const displayNum = typeof num === 'object' ? (num.numbers ? num.numbers.join(', ') : JSON.stringify(num)) : num;
                      return (
                        <span key={i} className={`text-xl font-bold ${textClass} bg-[#121214] px-3 py-1.5 rounded-md border border-[#2e2e36] shadow-sm`}>
                          {displayNum}
                        </span>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Main Chart */}
      <div className="bg-[#1a1a1f] p-6 rounded-xl border border-[#2e2e36]">
        <h3 className="text-lg font-medium mb-6">PnL Growth (Real DB)</h3>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="colorPnL" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#a855f7" stopOpacity={0.3}/>
                  <stop offset="95%" stopColor="#a855f7" stopOpacity={0}/>
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#2e2e36" vertical={false} />
              <XAxis dataKey="name" stroke="#6b7280" tick={{fill: '#6b7280'}} tickLine={false} axisLine={false} />
              <YAxis stroke="#6b7280" tick={{fill: '#6b7280'}} tickLine={false} axisLine={false} />
              <Tooltip 
                contentStyle={{ backgroundColor: '#1a1a1f', borderColor: '#2e2e36', color: '#fff' }}
                itemStyle={{ color: '#a855f7' }}
              />
              <Area type="monotone" dataKey="pnl" stroke="#a855f7" strokeWidth={3} fillOpacity={1} fill="url(#colorPnL)" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}

function StatCard({ title, value, icon, trend }) {
  return (
    <div className="bg-[#1a1a1f] p-6 rounded-xl border border-[#2e2e36] flex flex-col gap-3">
      <div className="flex justify-between items-start">
        <span className="text-gray-400 text-sm">{title}</span>
        {icon}
      </div>
      <div className="flex items-end justify-between">
        <span className="text-2xl font-bold text-gray-100">{value}</span>
        {trend && <span className="text-xs font-medium text-green-400">{trend}</span>}
      </div>
    </div>
  );
}
