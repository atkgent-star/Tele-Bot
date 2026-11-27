import { useState, useEffect } from 'react';
import { Activity, Database, Zap, TrendingUp, Sparkles, ShieldAlert, AlertTriangle } from 'lucide-react';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { getLatestPredictions, getGradingHistory, getSystemDefenses, getSystemStats, getConfidenceStatus } from '../services/api';
import { useChampions } from '../contexts/ChampionContext';
import AllocatorWidget from './AllocatorWidget';

export default function Overview() {
  const [predictions, setPredictions] = useState([]);
  const [inferDate, setInferDate] = useState(null);
  const [chartData, setChartData] = useState([]);
  const [defenses, setDefenses] = useState({});
  const [confidenceData, setConfidenceData] = useState({
    today_gate_status: {},
    pass_models_count: 0,
    active_models_count: 0
  });
  const [stats, setStats] = useState({
    active_streams: '--',
    champion_count: '--',
    total_pnl_mb: null,
    total_records: '--'
  });

  // Champion visibility filter
  const { isVisible } = useChampions();

  const fetchConfidence = async () => {
    try {
      const res = await getConfidenceStatus();
      if (res.data && res.data.status === 'success') {
        setConfidenceData(res.data);
      }
    } catch (err) {
      console.error("Lỗi tải Confidence Status:", err);
    }
  };

  useEffect(() => {
    const fetchPredictions = async () => {
      try {
        const res = await getLatestPredictions();
        if (res.data && res.data.success) {
          setInferDate(res.data.date);
          setPredictions(res.data.data || []);
        }
      } catch (err) {
        console.error("Lỗi khi tải dự báo:", err);
      }
    };
    const fetchChartData = async () => {
      try {
        const res = await getGradingHistory();
        if (res.data && res.data.success) {
          setChartData(res.data.data || []);
        }
      } catch (err) {
        console.error("Lỗi tải lịch sử PnL:", err);
      }
    };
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
    fetchConfidence();

    const handleRefresh = () => {
      fetchPredictions();
      fetchChartData();
      fetchDefenses();
      fetchStats();
      fetchConfidence();
    };

    window.addEventListener('dashboard_refresh', handleRefresh);
    return () => window.removeEventListener('dashboard_refresh', handleRefresh);
  }, []);

  const passModels = Object.entries(confidenceData.today_gate_status || {})
    .filter(([_, v]) => v.status === 'PASS');

  // Graduated Throttle & Unified Drift Telemetry (v5.3)
  const throttle = defenses?.graduated_throttle || confidenceData?.graduated_throttle || {};
  const throttleLevel = String(throttle.level || 'GREEN').toUpperCase();
  const throttleMultiplier = throttle.multiplier !== undefined
    ? Number(throttle.multiplier)
    : (throttleLevel === 'RED' ? 0 : throttleLevel === 'YELLOW' ? 0.5 : 1.0);
  const throttleLabel = throttleLevel === 'RED'
    ? 'RED 0x SHADOW'
    : throttleLevel === 'YELLOW'
      ? `YELLOW ${throttleMultiplier}x`
      : `GREEN ${throttleMultiplier.toFixed(1)}x`;
  const payoutMode = String(defenses?.payout_mode || confidenceData?.payout_mode || 'offline').toUpperCase();
  const primaryVehicle = defenses?.primary_vehicle || confidenceData?.primary_vehicle || 'PF_MB_pa3';
  const unifiedDrift = defenses?.unified_drift || confidenceData?.unified_drift || {};
  const driftZLive = unifiedDrift.z_live !== undefined && unifiedDrift.z_live !== null
    ? Number(unifiedDrift.z_live).toFixed(2)
    : '--';
  const driftSamples = unifiedDrift.n_samples ?? 0;
  const regimeSummary = unifiedDrift.regime_state || defenses?.b1?.state || 'Nominal';

  // Helper để lấy cấu hình hiển thị phân hệ đẹp và nhất quán
  const getModelCardStyle = (modelName = '') => {
    const name = modelName.toLowerCase();
    if (name.includes('a_allocator') || name.includes('allocator')) {
      return {
        displayName: 'A_Allocator 2.0 (Swarm Commander)',
        borderBg: 'border-amber-500/30 bg-amber-500/5',
        textColor: 'text-amber-400',
        badgeBg: 'bg-amber-500/10 text-amber-300'
      };
    }
    if (name.includes('meta_evolution')) {
      return {
        displayName: 'M4 Meta-Evolution',
        borderBg: 'border-yellow-500/30 bg-yellow-500/5',
        textColor: 'text-yellow-400',
        badgeBg: 'bg-yellow-500/10 text-yellow-300'
      };
    }
    if (name.includes('m8')) {
      return {
        displayName: 'M8 Swarm Consensus',
        borderBg: 'border-violet-500/30 bg-violet-500/5',
        textColor: 'text-violet-400',
        badgeBg: 'bg-violet-500/10 text-violet-300'
      };
    }
    if (name.includes('m1')) {
      return {
        displayName: `Module 1: ${modelName.replace(/^m1_/i, '')}`,
        borderBg: 'border-cyan-500/30 bg-cyan-500/5',
        textColor: 'text-cyan-400',
        badgeBg: 'bg-cyan-500/10 text-cyan-300'
      };
    }
    if (name.includes('m2')) {
      return {
        displayName: `Module 2: ${modelName.replace(/^m2_/i, '')}`,
        borderBg: 'border-purple-500/30 bg-purple-500/5',
        textColor: 'text-purple-400',
        badgeBg: 'bg-purple-500/10 text-purple-300'
      };
    }
    if (name.includes('m3')) {
      return {
        displayName: `Module 3: ${modelName.replace(/^m3_/i, '')}`,
        borderBg: 'border-emerald-500/30 bg-emerald-500/5',
        textColor: 'text-emerald-400',
        badgeBg: 'bg-emerald-500/10 text-emerald-300'
      };
    }
    return {
      displayName: modelName,
      borderBg: 'border-blue-500/30 bg-blue-500/5',
      textColor: 'text-blue-400',
      badgeBg: 'bg-blue-500/10 text-blue-300'
    };
  };

  return (
    <div className="space-y-6">
      {/* S47-5: Confidence Gate Alert Banner */}
      {passModels.length > 0 && (
        <div className="bg-gradient-to-r from-amber-950/40 via-yellow-900/30 to-amber-950/40 border border-yellow-600/40 rounded-xl p-4 flex flex-col gap-2">
          <div className="flex items-center gap-2 text-yellow-400 font-semibold text-sm">
            <AlertTriangle size={18} className="text-yellow-400 animate-pulse" />
            <span>CIO Confidence Gate — Chế Độ Bảo Toàn Vốn (Agent PASS Hôm Nay)</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2 mt-1">
            {passModels.map(([key, v]) => (
              <div key={key} className="bg-black/40 border border-yellow-700/30 rounded-lg p-2.5 text-xs text-gray-300 flex items-center justify-between">
                <span className="font-mono font-bold text-yellow-300">[{key.toUpperCase()}]</span>
                <span className="text-gray-400">P_max: <b className="text-gray-200">{(v.p_max || 0).toFixed(4)}</b> &lt; P_abs: <b className="text-yellow-400">{(v.p_abs || 0).toFixed(4)}</b></span>
                <span className="px-2 py-0.5 rounded bg-yellow-500/20 text-yellow-300 font-medium">PASS (0 lệnh)</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Defensive Guards Mini Banner */}
      <div className="bg-gradient-to-r from-[#1a1a1f] to-[#25252b] border border-[#2e2e36] rounded-xl p-4 flex flex-col md:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-6">
          {/* B1 Regime Radar */}
          <div className="flex items-center gap-3">
            <div className={`p-2 rounded-lg ${defenses.b1?.state === 'Trending' ? 'bg-green-500/10' : 'bg-yellow-500/10'}`}>
              <Activity size={18} className={defenses.b1?.state === 'Trending' ? 'text-green-500' : 'text-yellow-500'} />
            </div>
            <div>
              <div className="text-xs text-gray-400">B1 Regime Radar</div>
              <div className={`text-sm font-bold flex items-center gap-2 ${defenses.b1?.state === 'Trending' ? 'text-green-400' : 'text-yellow-400'}`}>
                {defenses.b1?.state || 'Loading...'} <span className={`w-2 h-2 rounded-full animate-pulse ${defenses.b1?.state === 'Trending' ? 'bg-green-500' : 'bg-yellow-500'}`}></span>
              </div>
            </div>
          </div>

          <div className="w-px h-8 bg-[#2e2e36]"></div>

          {/* B2 Calibrator */}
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

          {/* B3 Circuit Breaker */}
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

      {/* Graduated Throttle & Unified Drift Status Bar */}
      <div className="bg-[#18181f] border border-[#2e2e36] rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="text-xs font-semibold text-gray-400 uppercase tracking-wider">Graduated Throttle</span>
          <span className={`px-2.5 py-1 rounded-full text-xs font-bold border ${
            throttleLevel === 'RED'
              ? 'bg-red-500/15 text-red-400 border-red-500/40'
              : throttleLevel === 'YELLOW'
                ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                : 'bg-emerald-500/15 text-emerald-400 border-emerald-500/40'
          }`}>
            {throttleLabel}
          </span>
          <span className="px-2 py-0.5 rounded bg-blue-500/10 text-blue-300 border border-blue-500/30 text-xs font-mono font-semibold">
            {payoutMode}
          </span>
          <span className="px-2 py-0.5 rounded bg-purple-500/10 text-purple-300 border border-purple-500/30 text-xs font-mono font-semibold">
            {primaryVehicle}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs text-gray-400">
          <span>
            Drift z_live: <strong className="font-mono text-gray-200">{driftZLive}</strong>
          </span>
          <span>
            Mẫu: <strong className="font-mono text-gray-200">{driftSamples}</strong>
          </span>
          <span>
            Regime: <strong className="text-gray-200">{regimeSummary}</strong>
          </span>
          {throttle.reason && (
            <span className="hidden xl:inline text-[11px] text-gray-500 truncate max-w-xs" title={throttle.reason}>
              {throttle.reason}
            </span>
          )}
        </div>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <StatCard title="Active Streams" value={stats.active_streams} icon={<Activity className="text-blue-400" />} />
        <StatCard title="Champion Models" value={stats.champion_count} icon={<Zap className="text-yellow-400" />} />
        <StatCard
          title="Total MB Net PnL"
          value={stats.total_pnl_mb !== null
            ? (stats.total_pnl_mb >= 0 ? '+' : '') + (stats.total_pnl_mb / 1000).toLocaleString('vi-VN', { maximumFractionDigits: 1 }) + 'M'
            : '--'
          }
          trend={stats.total_pnl_mb !== null ? (stats.total_pnl_mb >= 0 ? 'Thực Chiến (+)' : 'Thực Chiến (-)') : undefined}
          trendColor={stats.total_pnl_mb >= 0 ? 'text-green-400' : 'text-rose-400'}
          icon={<TrendingUp className={stats.total_pnl_mb >= 0 ? 'text-green-400' : 'text-rose-400'} />}
        />
        <StatCard title="DB Records" value={stats.total_records !== '--' ? Number(stats.total_records).toLocaleString('vi-VN') : '--'} icon={<Database className="text-purple-400" />} />
      </div>

      {/* Top Predictions Section */}
      {inferDate && predictions.length > 0 && (() => {
        const visiblePredictions = predictions.filter(p => isVisible(p.model_name));
        const hiddenCount = predictions.length - visiblePredictions.length;
        return (
          <div className="bg-[#1a1a1f] p-6 rounded-xl border border-[#2e2e36]">
            <div className="flex items-center justify-between mb-6">
              <div className="flex items-center gap-2">
                <Sparkles className="text-yellow-400" />
                <h3 className="text-lg font-bold text-gray-100">Dự Báo Tín Hiệu (Ngày {inferDate})</h3>
              </div>
              {hiddenCount > 0 && (
                <span className="text-xs text-yellow-600/80 bg-yellow-500/5 border border-yellow-500/15 px-2 py-1 rounded-full">
                  {hiddenCount} champion đang ẩn
                </span>
              )}
            </div>
            {visiblePredictions.length === 0 ? (
              <div className="text-center py-8 text-gray-600 text-sm">
                Tất cả champion đang bị ẩn. Nhấn <strong className="text-purple-400">Chọn Champions</strong> để bật lại.
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {visiblePredictions.map((p, idx) => {
                  const style = getModelCardStyle(p.model_name);
                  const numbers = p.numbers && Array.isArray(p.numbers) ? p.numbers : [];
                  return (
                    <div key={idx} className={`p-4 rounded-lg border ${style.borderBg} flex flex-col justify-between gap-3 shadow-sm hover:border-opacity-60 transition-all`}>
                      <div className="flex justify-between items-start">
                        <span className="text-sm font-semibold text-gray-200">{style.displayName}</span>
                        <span className={`text-xs font-bold px-2 py-1 rounded bg-[#121214] ${style.textColor}`} title="Độ tự tin của Model (confidence_score)">
                          {Math.min((p.confidence_score || 0) * 100, 99.9).toFixed(1)}% Conf.
                        </span>
                      </div>
                      
                      <div className="mt-1">
                        <div className="flex items-center justify-between mb-1.5 text-xs text-gray-400">
                          <span>
                            {(p.model_name || '').toLowerCase().includes('combo2') || (p.model_name || '').toLowerCase().includes('cb2')
                              ? 'Cặp Combo 2 Ra Đòn:' 
                              : (p.model_name || '').toLowerCase().includes('allocator')
                              ? `Dàn Phân Bổ (${numbers.length}):`
                              : `Dàn số (${numbers.length}):`}
                          </span>
                        </div>
                        <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto pr-1">
                          {(() => {
                            const isCb2 = (p.model_name || '').toLowerCase().includes('combo2') || (p.model_name || '').toLowerCase().includes('cb2');
                            if (isCb2 && numbers.length >= 1) {
                              // Nếu numbers đã là chuỗi cặp dạng "34-94"
                              if (numbers.some(n => typeof n === 'string' && n.includes('-'))) {
                                return numbers.map((pair, i) => (
                                  <span key={i} className={`text-xs font-bold ${style.textColor} bg-[#121214] px-2 py-1 rounded border border-[#2e2e36] shadow-sm font-mono`}>
                                    [{pair}]
                                  </span>
                                ));
                              }
                              // Nếu là danh sách số thô, sinh cặp
                              if (numbers.length >= 2) {
                                const pairs = [];
                                for (let i = 0; i < numbers.length; i++) {
                                  for (let j = i + 1; j < numbers.length; j++) {
                                    pairs.push(`${String(numbers[i]).padStart(2, '0')}-${String(numbers[j]).padStart(2, '0')}`);
                                  }
                                }
                                return pairs.map((pair, i) => (
                                  <span key={i} className={`text-xs font-bold ${style.textColor} bg-[#121214] px-2 py-1 rounded border border-[#2e2e36] shadow-sm font-mono`}>
                                    [{pair}]
                                  </span>
                                ));
                              }
                            }
                            return numbers.map((num, i) => {
                              const displayNum = typeof num === 'object' ? (num.numbers ? num.numbers.join(', ') : JSON.stringify(num)) : num;
                              return (
                                <span key={i} className={`text-base font-bold ${style.textColor} bg-[#121214] px-2.5 py-1 rounded border border-[#2e2e36] shadow-sm font-mono`}>
                                  {displayNum}
                                </span>
                              );
                            });
                          })()}
                        </div>
                      </div>

                    </div>
                  );
                })}
              </div>
            )}
          </div>
        );
      })()}

      {/* A_Allocator 2.0 Portfolio & Capital Allocation Master Plan */}
      <div className="bg-[#1a1a1f] p-6 rounded-xl border border-[#2e2e36] shadow-sm">
        <AllocatorWidget />
      </div>

      {/* Main Chart */}
      <div className="bg-[#1a1a1f] p-6 rounded-xl border border-[#2e2e36]">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h3 className="text-lg font-medium text-gray-100">Lịch Sử PnL Thực Tế (Real DB)</h3>
            <p className="text-xs text-gray-400 mt-0.5">Biến động PnL các ngày giao dịch gần nhất</p>
          </div>
        </div>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="colorPnL" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#a855f7" stopOpacity={0.35}/>
                  <stop offset="95%" stopColor="#a855f7" stopOpacity={0}/>
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#2e2e36" vertical={false} />
              <XAxis dataKey="name" stroke="#6b7280" tick={{fill: '#6b7280', fontSize: 12}} tickLine={false} axisLine={false} />
              <YAxis stroke="#6b7280" tick={{fill: '#6b7280', fontSize: 12}} tickLine={false} axisLine={false} tickFormatter={(val) => `${val.toLocaleString('vi-VN')}K`} />
              <Tooltip 
                contentStyle={{ backgroundColor: '#1a1a1f', borderColor: '#3b3b44', borderRadius: '8px', color: '#fff' }}
                formatter={(value) => [`${value >= 0 ? '+' : ''}${Number(value).toLocaleString('vi-VN')}K VNĐ`, 'PnL Ngày']}
                labelFormatter={(label) => `Ngày: ${label}`}
              />
              <Area type="monotone" dataKey="pnl" stroke="#a855f7" strokeWidth={3} fillOpacity={1} fill="url(#colorPnL)" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}

function StatCard({ title, value, icon, trend, trendColor = 'text-green-400' }) {
  return (
    <div className="bg-[#1a1a1f] p-6 rounded-xl border border-[#2e2e36] flex flex-col justify-between gap-3 hover:border-gray-700 transition-all">
      <div className="flex justify-between items-start">
        <span className="text-gray-400 text-sm font-medium">{title}</span>
        {icon}
      </div>
      <div className="flex items-end justify-between mt-1">
        <span className="text-2xl font-bold text-gray-100">{value}</span>
        {trend && <span className={`text-xs font-semibold px-2 py-0.5 rounded bg-white/5 border border-white/10 ${trendColor}`}>{trend}</span>}
      </div>
    </div>
  );
}
