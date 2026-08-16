import { useState, useEffect } from 'react';
import { Activity, Zap, ShieldAlert, RefreshCw, Loader2, RotateCcw } from 'lucide-react';
import { getSystemDefenses, resetB3Defense } from '../services/api';

// Widget card chung cho từng Defender
function DefenderCard({ icon, label, statusText, statusColor, detail, badge, action }) {
  return (
    <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-5 flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className={`p-2 rounded-lg ${statusColor.bg}`}>
            {icon}
          </div>
          <div>
            <div className="text-xs text-gray-500 uppercase tracking-wider">{label}</div>
            <div className={`text-base font-bold mt-0.5 ${statusColor.text}`}>{statusText}</div>
          </div>
        </div>
        {badge && (
          <span className={`text-xs font-bold px-2.5 py-1 rounded-full ${badge.color}`}>
            {badge.label}
          </span>
        )}
      </div>
      {detail && (
        <div className="text-xs text-gray-500 border-t border-[#2e2e36] pt-3">{detail}</div>
      )}
      {action && (
        <div className="pt-2">{action}</div>
      )}
    </div>
  );
}

export default function DefensiveGuards() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [resetting, setResetting] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const fetchData = async () => {
    try {
      setLoading(true);
      const res = await getSystemDefenses();
      if (res.data) {
        setData(res.data);
        setLastUpdated(new Date().toLocaleTimeString('vi-VN'));
      }
    } catch (err) {
      console.error('[DefensiveGuards] Lỗi:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleResetB3 = async () => {
    if (!window.confirm("Bạn có chắc chắn muốn Reset B3 Circuit Breaker để mở khóa hệ thống?")) return;
    try {
      setResetting(true);
      const res = await resetB3Defense();
      alert(res.data?.message || "Đã reset B3 Circuit Breaker thành công.");
      await fetchData();
    } catch (err) {
      alert("Lỗi khi reset B3: " + (err.response?.data?.detail || err.message));
    } finally {
      setResetting(false);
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

  // Tính toán trạng thái cho từng Module từ data
  const b1 = data?.b1 || data?.m5 || {};
  const b2 = data?.b2 || data?.m6 || {};
  const b3 = data?.b3 || data?.m7 || {};

  const b1State = b1.state || 'Loading...';
  const b1Color = b1State === 'Trending'
    ? { bg: 'bg-green-500/10', text: 'text-green-400' }
    : b1State === 'Ranging'
    ? { bg: 'bg-blue-500/10', text: 'text-blue-400' }
    : { bg: 'bg-yellow-500/10', text: 'text-yellow-400' };

  const b2Progress = b2.progress_pct || 0;
  const b2Color = b2Progress >= 70
    ? { bg: 'bg-blue-500/10', text: 'text-blue-400' }
    : { bg: 'bg-gray-500/10', text: 'text-gray-400' };

  const b3Safe = b3.is_safe !== false;
  const b3Score = b3.anomaly_score ?? 0;
  const b3Color = b3Safe
    ? { bg: 'bg-purple-500/10', text: 'text-purple-400' }
    : { bg: 'bg-red-500/20', text: 'text-red-400' };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-100 flex items-center gap-2">
            <ShieldAlert className="text-purple-400" size={22} />
            Defensive Guards
          </h2>
          <p className="text-xs text-gray-500 mt-1">
            Bộ ba phòng thủ: B1 Regime Radar · B2 Calibrator · B3 Circuit Breaker
          </p>
        </div>
        <div className="flex items-center gap-2">
          {!b3Safe && (
            <button
              onClick={handleResetB3}
              disabled={resetting}
              className="flex items-center gap-1.5 text-xs text-red-300 hover:text-white bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 px-3 py-1.5 rounded-lg transition-colors font-bold"
            >
              <RotateCcw size={13} className={resetting ? 'animate-spin' : ''} />
              Reset B3 Lockdown
            </button>
          )}
          <button
            onClick={fetchData}
            disabled={loading}
            className="flex items-center gap-2 text-xs text-gray-400 hover:text-gray-200 bg-[#1a1a1f] border border-[#2e2e36] px-3 py-1.5 rounded-lg transition-colors"
          >
            <RefreshCw size={12} className={loading ? 'animate-spin' : ''} />
            {lastUpdated ? `Lúc ${lastUpdated}` : 'Tải'}
          </button>
        </div>
      </div>

      {loading && !data ? (
        <div className="flex items-center justify-center h-40 text-gray-500 gap-3">
          <Loader2 size={20} className="animate-spin text-purple-400" />
          <span>Đang kiểm tra hệ thống phòng thủ...</span>
        </div>
      ) : (
        <>
          {/* Defender Cards */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* B1: Regime Radar (M5) */}
            <DefenderCard
              icon={<Activity size={18} className={b1Color.text} />}
              label="B1 — Regime Radar (M5)"
              statusText={b1State}
              statusColor={b1Color}
              badge={{
                label: b1State === 'Trending' ? '📈 Xu hướng' : b1State === 'Ranging' ? '↔️ Tích lũy' : '⚠️ Hỗn loạn',
                color: b1State === 'Trending' ? 'bg-green-500/20 text-green-300' : b1State === 'Ranging' ? 'bg-blue-500/20 text-blue-300' : 'bg-yellow-500/20 text-yellow-300'
              }}
              detail={`Cluster: ${b1.cluster ?? '—'} · ${b1.description || 'Entropy HMM 14 ngày'}`}
            />

            {/* B2: Calibrator (M6) */}
            <DefenderCard
              icon={<Zap size={18} className={b2Color.text} />}
              label="B2 — Calibrator (M6)"
              statusText={b2Progress >= 70 ? 'Calibrated' : 'Warming Up'}
              statusColor={b2Color}
              badge={{
                label: `${b2Progress}%`,
                color: b2Progress >= 70 ? 'bg-blue-500/20 text-blue-300' : 'bg-gray-500/20 text-gray-400'
              }}
              detail={`Phương pháp: ${b2.optimizer || b2.method || 'Isotonic Regression'} · Lookback: ${b2.lookback_days || 90} ngày`}
            />

            {/* B3: Circuit Breaker (M7) */}
            <DefenderCard
              icon={<ShieldAlert size={18} className={b3Color.text} />}
              label="B3 — Circuit Breaker (M7)"
              statusText={b3Safe ? 'System Safe' : '🔴 LOCKDOWN'}
              statusColor={b3Color}
              badge={{
                label: `Dị thường: ${(b3Score * 100).toFixed(1)}%`,
                color: b3Safe ? 'bg-purple-500/20 text-purple-300' : 'bg-red-500/20 text-red-300'
              }}
              detail={`Chuỗi thua: ${b3.lose_streak ?? 0} ngày · Ngưỡng kích hoạt: ${((b3.threshold ?? 0.15) * 100).toFixed(0)}%`}
              action={!b3Safe ? (
                <button
                  onClick={handleResetB3}
                  disabled={resetting}
                  className="w-full mt-2 text-xs font-bold text-red-300 bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 py-1.5 rounded-lg transition-colors flex items-center justify-center gap-1"
                >
                  <RotateCcw size={12} /> Mở Khóa Khẩn Cấp B3
                </button>
              ) : null}
            />
          </div>

          {/* Anomaly Score Bar */}
          <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-5">
            <div className="flex justify-between text-xs text-gray-400 mb-2">
              <span>B3 Anomaly Score</span>
              <span className={b3Safe ? 'text-green-400' : 'text-red-400'}>
                {(b3Score * 100).toFixed(1)}% / {((b3.threshold || 0.15) * 100).toFixed(0)}% Threshold
              </span>
            </div>
            <div className="w-full h-2 bg-[#2e2e36] rounded-full overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-700 ${b3Safe ? 'bg-gradient-to-r from-purple-600 to-blue-500' : 'bg-gradient-to-r from-red-600 to-red-400'}`}
                style={{ width: `${Math.min(b3Score * 100 / (b3.threshold || 0.15), 100)}%` }}
              />
            </div>
            <p className="text-xs text-gray-600 mt-2">
              {b3Safe
                ? 'Hệ thống đang hoạt động bình thường. Tất cả lệnh được cho phép.'
                : 'CẢNH BÁO: Anomaly vượt ngưỡng! Mọi lệnh AMPLIFY bị phong tỏa, chỉ BENCH được auto-execute.'}
            </p>
          </div>
        </>
      )}
    </div>
  );
}
