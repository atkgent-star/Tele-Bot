import React, { useState, useEffect, Suspense } from 'react';
import { 
  Brain, Clock, Cpu, Save, RefreshCw, CheckSquare, Square, Play, StopCircle, CloudLightning,
  Activity, CheckCircle2, AlertTriangle, XCircle, Zap, Layers, Lock, Server, Timer, Shield, Scale
} from 'lucide-react';
import { 
  getAutoTrainConfig, saveAutoTrainConfig, triggerTrain, triggerCloudTrain, stopPipeline, getCloudStatus,
  getCloudShardsDetail, resetCloudTrainLock
} from '../services/api';

const MlAuditHub = React.lazy(() => import('./MlAuditHub'));

const AuditFallback = () => (
  <div className="flex flex-col items-center justify-center p-12 text-gray-400 gap-3 bg-[#181820] rounded-2xl border border-[#2e2e36]">
    <div className="animate-spin w-8 h-8 border-2 border-purple-500 border-t-transparent rounded-full" />
    <span className="text-sm font-medium">Đang tải ML Audit & Backtest Hub...</span>
  </div>
);

// Danh sách toàn bộ models có thể train (Sprint 34 — Lean Ops v3.0)
const ALL_MODELS = [
  // Tier 1 — Core ML (mặc định ON)
  { id: 'm1_match2', label: 'M1 Match-2', tier: 1, default: true },
  { id: 'm1_match3', label: 'M1 Match-3', tier: 1, default: true },
  { id: 'm1_top2',   label: 'M1 Top-2',   tier: 1, default: true },
  { id: 'm1_top3',   label: 'M1 Top-3',   tier: 1, default: true },
  { id: 'm1_combo2', label: 'M1 Combo-2', tier: 1, default: true },
  { id: 'm1_combo3', label: 'M1 Combo-3', tier: 1, default: true },
  { id: 'm2_match2', label: 'M2 Match-2', tier: 1, default: true },
  { id: 'm2_match3', label: 'M2 Match-3', tier: 1, default: true },
  { id: 'm2_top2',   label: 'M2 Top-2',   tier: 1, default: true },
  { id: 'm2_top3',   label: 'M2 Top-3',   tier: 1, default: true },
  { id: 'm2_combo2', label: 'M2 Combo-2', tier: 1, default: true },
  { id: 'm2_combo3', label: 'M2 Combo-3', tier: 1, default: true },
  { id: 'm3_match2', label: 'M3 Match-2', tier: 1, default: true },
  { id: 'm3_match3', label: 'M3 Match-3', tier: 1, default: true },
  { id: 'm3_top2',   label: 'M3 Top-2',   tier: 1, default: true },
  { id: 'm3_top3',   label: 'M3 Top-3',   tier: 1, default: true },
  { id: 'm3_combo2', label: 'M3 Combo-2', tier: 1, default: true },
  { id: 'm3_combo3', label: 'M3 Combo-3', tier: 1, default: true },
  // Tier 2 — Meta (mặc định ON)
  { id: 'm8_consensus', label: 'M8 Consensus', tier: 2, default: true },
  { id: 'a_allocator',  label: 'A Allocator',  tier: 2, default: true },
  // Tier 3 — Special / Khung
  { id: 'l2_khung3',    label: 'Match 2 Khung-3', tier: 3, default: false },
  { id: 'l2_intraday',  label: 'Match 2 Intraday', tier: 3, default: false },
];

const DEFAULT_CLOUD_MODELS = ['m1_match2', 'm2_match2', 'm3_match2'];
const TIER_LABELS = { 1: 'Core ML (M1·M2·M3)', 2: 'Meta Layer', 3: 'Special / Khung' };
const TIER_CLASSES = {
  1: {
    header: 'text-purple-400',
    btnActive: 'border-purple-500/30 bg-purple-500/10 text-purple-300',
    itemActive: 'border-purple-500/30 bg-purple-500/10 text-purple-300',
    icon: 'text-purple-400',
  },
  2: {
    header: 'text-blue-400',
    btnActive: 'border-blue-500/30 bg-blue-500/10 text-blue-300',
    itemActive: 'border-blue-500/30 bg-blue-500/10 text-blue-300',
    icon: 'text-blue-400',
  },
  3: {
    header: 'text-gray-400',
    btnActive: 'border-gray-500/30 bg-gray-500/10 text-gray-300',
    itemActive: 'border-gray-500/30 bg-gray-500/10 text-gray-300',
    icon: 'text-gray-400',
  }
};

const DEFAULT_CONFIG = {
  full_train: {
    enabled: true,
    start_hour: 3,
    start_minute: 2,
    end_hour: 7,
    end_minute: 30,
    cpu_limit_pct: 70,
    priority_class: 'BELOW_NORMAL',
    max_ram_mb: 4096,
  },
  background_train: {
    enabled: false,
    cpu_limit_pct: 20,
    priority_class: 'IDLE',
    max_ram_mb: 2048,
  },
  cloud_train: {
    enabled: false,
    schedule_time: "00:00",
    cadence_days: 14,
    drift_triggered: true,
    drift_cooldown_days: 7,
    n_trials: 300,
    max_hours: 3.0,
    auto_promote_green: null, // Không mặc định Auto khi chưa tải cấu hình
    selected_models: DEFAULT_CLOUD_MODELS
  },
  models: ALL_MODELS.filter(m => m.default).map(m => m.id),
};

export default function AutoTrainManager() {
  const [activeSubTab, setActiveSubTab] = useState('training'); // 'training' | 'audit'
  const [config, setConfig]       = useState(DEFAULT_CONFIG);
  const [selected, setSelected]   = useState(new Set(DEFAULT_CONFIG.models));
  const [cloudSelected, setCloudSelected] = useState(new Set(DEFAULT_CLOUD_MODELS));
  const [configLoaded, setConfigLoaded] = useState(false);
  const [configError, setConfigError]   = useState(null);
  const [saving, setSaving]       = useState(false);
  const [status, setStatus]       = useState('');
  const [timePerModel, setTimePerModel] = useState(null);

  // Cloud Train State
  const [cloudStatus, setCloudStatus] = useState(null);
  const [cloudShards, setCloudShards] = useState(null);
  const [isCloudLoading, setIsCloudLoading] = useState(false);

  // Polling Cloud Status & Shards
  useEffect(() => {
    let intervalId;
    const fetchStatus = async () => {
      try {
        const res = await getCloudStatus();
        if (res.data) setCloudStatus(res.data);
      } catch (err) {
        console.error("Lỗi polling cloud_status", err);
        setCloudStatus(null); // Không cho Push khi không xác minh được trạng thái backend.
      }
      try {
        const shardsRes = await getCloudShardsDetail();
        if (shardsRes.data && shardsRes.data.success) {
          setCloudShards(shardsRes.data);
        }
      } catch (err) {
        console.error("Lỗi polling cloud_shards", err);
      }
    };
    fetchStatus();
    intervalId = setInterval(fetchStatus, 5000);
    return () => clearInterval(intervalId);
  }, []);

  // Tính adaptive time-per-model (preview)
  useEffect(() => {
    const ft = config.full_train || DEFAULT_CONFIG.full_train;
    const startMins = ft.start_hour * 60 + ft.start_minute;
    const endMins   = ft.end_hour   * 60 + ft.end_minute;
    const window    = startMins > endMins
      ? (24 * 60 - startMins + endMins)
      : (endMins - startMins);
    const n = Math.max(selected.size, 1);
    setTimePerModel(Math.max(Math.floor(window / n), 5));
  }, [config.full_train, selected]);

  // Load config từ API khi mount
  useEffect(() => {
    getAutoTrainConfig()
      .then(res => {
        if (res.data && res.data.full_train) {
          setConfig(res.data);
          setSelected(new Set(res.data.models || []));
          const rawCloudModels = res.data.cloud_train?.selected_models;
          setCloudSelected(new Set(Array.isArray(rawCloudModels) ? rawCloudModels : DEFAULT_CLOUD_MODELS));
          setConfigLoaded(true);
          setConfigError(null);
        }
      })
      .catch((err) => {
        console.error("Lỗi khi tải cấu hình AutoTrain:", err);
        const errDetail = err?.response?.data?.message || err?.message || 'Unknown error';
        setConfigError(`Không thể tải cấu hình từ máy chủ (${errDetail}). Vui lòng tải lại trước khi lưu để tránh ghi đè cấu hình mặc định.`);
      });
  }, []);

  const toggleModel = (id) => {
    setSelected(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const toggleCloudModel = (id) => {
    setCloudSelected(prev => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const toggleAll = (tier) => {
    const tierModels = ALL_MODELS.filter(m => m.tier === tier).map(m => m.id);
    const allOn = tierModels.every(id => selected.has(id));
    setSelected(prev => {
      const next = new Set(prev);
      tierModels.forEach(id => allOn ? next.delete(id) : next.add(id));
      return next;
    });
  };

  const toggleAllCloud = (tier) => {
    const tierModels = ALL_MODELS.filter(m => m.tier === tier).map(m => m.id);
    const allOn = tierModels.every(id => cloudSelected.has(id));
    setCloudSelected(prev => {
      const next = new Set(prev);
      tierModels.forEach(id => allOn ? next.delete(id) : next.add(id));
      return next;
    });
  };

  const updateFullTrain = (key, val) => {
    setConfig(prev => ({
      ...prev,
      full_train: { ...prev.full_train, [key]: val }
    }));
  };

  const updateBackground = (key, val) => {
    setConfig(prev => ({
      ...prev,
      background_train: { ...prev.background_train, [key]: val }
    }));
  };

  const updateCloudScheduler = (key, val) => {
    setConfig(prev => ({
      ...prev,
      cloud_train: { ...(prev.cloud_train || DEFAULT_CONFIG.cloud_train), [key]: val }
    }));
  };

  const handleSave = async () => {
    if (!configLoaded) {
      setStatus('❌ Chưa tải được cấu hình từ máy chủ. Không thể lưu cấu hình mặc định để bảo vệ an toàn hệ thống.');
      return;
    }
    setSaving(true);
    setStatus('');
    try {
      const payload = {
        ...config,
        models: Array.from(selected),
        cloud_train: {
          ...(config.cloud_train || DEFAULT_CONFIG.cloud_train),
          selected_models: Array.from(cloudSelected),
        },
      };
      await saveAutoTrainConfig(payload);
      setStatus('✅ Đã lưu cấu hình AutoTrain & Cloud Scheduler thành công!');
    } catch (err) {
      setStatus('❌ Lỗi khi lưu: ' + (err.response?.data?.message || err.message));
    } finally {
      setSaving(false);
    }
  };

  const handleTrainOne = async (modelId) => {
    try {
      await triggerTrain({ stream: modelId, optuna_loops: 1 });
      setStatus(`🚀 Đã kích hoạt train thử: ${modelId} (1 loop)`);
    } catch (err) {
      setStatus('❌ ' + (err.response?.data?.message || err.message));
    }
  };

  const handleStop = async () => {
    try {
      await stopPipeline();
      setStatus('🛑 Đã kill tất cả trainer processes.');
    } catch (err) {
      setStatus('❌ ' + err.message);
    }
  };

  const handleResetCloudLock = async () => {
    if (!window.confirm('Xác nhận giải phóng Cloud Dispatch Lock bị kẹt? Chỉ thực hiện khi chắc chắn không còn shard đang chạy ngầm.')) {
      return;
    }
    try {
      const res = await resetCloudTrainLock();
      setStatus(`🔓 ${res?.data?.message || 'Đã giải phóng Cloud Dispatch Lock thành công.'}`);
      try {
        const statusRes = await getCloudStatus();
        setCloudStatus(statusRes?.data || null);
      } catch {
        setCloudStatus(null);
      }
    } catch (err) {
      setStatus('❌ Lỗi Reset Cloud Lock: ' + (err.response?.data?.message || err.message));
    }
  };

  const handleCloudTrain = async () => {
    if (cloudPushBlocked) {
      setStatus(`⏳ Chưa thể Push Cloud: ${cloudPushReason}`);
      return;
    }
    const cloudModels = Array.from(cloudSelected).filter(id => ALL_MODELS.some(m => m.id === id));

    if (cloudModels.length === 0) {
      setStatus('❌ Chưa chọn model Cloud nào để huấn luyện.');
      return;
    }

    let n_trials = null;
    if (ct.n_trials !== null && ct.n_trials !== undefined && ct.n_trials !== '') {
      n_trials = parseInt(ct.n_trials);
    }

    let hours = 10.5;
    if (ct.max_hours !== null && ct.max_hours !== undefined && ct.max_hours !== '') {
      hours = parseFloat(ct.max_hours);
    }
    
    if (n_trials !== null && (isNaN(n_trials) || n_trials <= 0)) {
      setStatus('❌ Số vòng Optuna (n_trials) nếu nhập phải > 0');
      return;
    }
    
    if (hours !== null && (isNaN(hours) || hours <= 0)) {
      setStatus('❌ Số giờ tối đa nếu nhập phải > 0');
      return;
    }

    let timeout_seconds = null;
    if (hours !== null) {
      timeout_seconds = Math.floor(hours * 3600);
    }

    setIsCloudLoading(true);
    setStatus('🚀 Đang đóng gói dữ liệu và gửi 5 Shards lên Cloud GPU Hub...');
    try {
      const payload = {
        n_trials,
        timeout_seconds,
        selected_models: cloudModels,
        promotion_mode: ct.auto_promote_green === true ? 'auto' : 'review'
      };
      const res = await triggerCloudTrain(payload);
      if (res.data && res.data.success) {
        setStatus('☁️ Đã bắn lệnh huấn luyện lên Cloud GPU Hub thành công! Master Job ID: ' + (res.data.master_job_id || res.data.job_id));
        const statusRes = await getCloudStatus();
        if (statusRes.data) setCloudStatus(statusRes.data);
      } else {
        setStatus('❌ ' + (res.data?.message || 'Lỗi không xác định'));
      }
    } catch (err) {
      setStatus('❌ Lỗi Cloud Hub: ' + (err.response?.data?.message || err.message));
      try {
        const statusRes = await getCloudStatus();
        setCloudStatus(statusRes.data || null);
      } catch {
        setCloudStatus(null);
      }
    } finally {
      setIsCloudLoading(false);
    }
  };

  const activeDispatchStatuses = new Set([
    'RESERVED', 'SUBMITTING', 'SUBMIT_UNKNOWN', 'PENDING', 'RUNNING',
    'DOWNLOADING', 'NEEDS_RECONCILIATION'
  ]);
  const dispatchStatus = cloudStatus?.dispatch_status;
  const cloudPushBlocked = !configLoaded || !dispatchStatus || activeDispatchStatuses.has(dispatchStatus);
  const cloudPushReason = !configLoaded
    ? 'chưa tải xong cấu hình Auto/Review từ backend'
    : !dispatchStatus
    ? 'chưa tải được trạng thái điều phối từ backend'
    : dispatchStatus === 'SUBMIT_UNKNOWN'
      ? 'trạng thái submit chưa rõ; cần reconcile với Hub'
      : cloudStatus?.reason || `dispatch đang ở trạng thái ${dispatchStatus}`;

  const overlapModels = Array.from(selected).filter(id => cloudSelected.has(id));
  const tierGroups = [1, 2, 3].map(tier => ({
    tier,
    models: ALL_MODELS.filter(m => m.tier === tier),
  }));

  const ft = config.full_train || DEFAULT_CONFIG.full_train;
  const bg = config.background_train || DEFAULT_CONFIG.background_train;
  const ct = config.cloud_train || DEFAULT_CONFIG.cloud_train;

  return (
    <div className="space-y-6">

      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-gradient-to-br from-purple-500/20 to-blue-500/20 rounded-xl border border-purple-500/30">
            <Brain className="text-purple-400" size={22} />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-bold text-gray-100 text-lg">AutoTrain Manager</h3>
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-500/20 text-blue-300 border border-blue-500/40">
                Cloud & Local Scheduler
              </span>
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-500/20 text-purple-300 border border-purple-500/40">
                WFO Rolling + Blind Vault 60d
              </span>
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                v5.3/60.1 • {ALL_MODELS.length} models
              </span>
            </div>
            <p className="text-xs text-gray-400 mt-0.5">Trung tâm điều khiển huấn luyện mô hình tự động: Lập lịch Local CPU & Phân tán Shards Kaggle GPU</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleCloudTrain}
            disabled={cloudSelected.size === 0 || isCloudLoading || cloudPushBlocked}
            className="flex items-center gap-2 px-4 py-2 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 disabled:opacity-50 text-white rounded-xl text-xs font-bold shadow-lg shadow-blue-500/20 transition-all border border-blue-400/30 active:scale-[0.98]"
            title={cloudSelected.size === 0 ? 'Chưa chọn model Cloud nào' : (cloudPushBlocked ? cloudPushReason : "Kích hoạt phân tán Cloud GPU ngay lập tức")}
          >
            <CloudLightning size={15} className={isCloudLoading ? 'animate-bounce text-yellow-300' : 'text-yellow-300'} />
            {isCloudLoading ? 'Đang gửi...' : 'Push To Cloud GPU'}
          </button>
          <button
            type="button"
            onClick={handleResetCloudLock}
            className="flex items-center gap-1.5 px-3 py-2 bg-amber-500/10 hover:bg-amber-500/20 border border-amber-500/30 text-amber-300 rounded-xl text-xs font-semibold transition-colors"
            title="Giải phóng khóa Cloud Dispatch khi state bị kẹt"
          >
            <Lock size={13} />
            Reset Cloud Lock
          </button>
          <button
            onClick={handleStop}
            className="flex items-center gap-2 px-3 py-2 bg-red-500/10 hover:bg-red-500/20 border border-red-500/20 text-red-400 rounded-xl text-xs font-semibold transition-colors"
          >
            <StopCircle size={14} />
            Stop All
          </button>
        </div>
      </div>

      {/* CONFIG & CLOUD ERROR BANNERS */}
      {configError && (
        <div className="p-3 bg-red-500/10 border border-red-500/40 rounded-xl text-xs font-medium text-red-300 flex items-center gap-2">
          <AlertTriangle size={14} className="shrink-0" />
          <span>{configError}</span>
        </div>
      )}
      {cloudStatus?.error && (
        <div className="p-3 bg-rose-500/10 border border-rose-500/40 rounded-xl text-xs font-medium text-rose-300 flex items-center gap-2">
          <XCircle size={14} className="shrink-0" />
          <span>Lỗi Cloud Job ({cloudStatus.status || 'ERROR'}): {cloudStatus.error}</span>
        </div>
      )}

      {/* STATUS BANNER */}
      {status && (
        <div className="p-3 bg-[#1e1e24] border border-purple-500/30 rounded-xl text-xs font-medium text-purple-200 flex items-center justify-between animate-fadeIn">
          <span>{status}</span>
          <button onClick={() => setStatus('')} className="text-gray-500 hover:text-gray-300">✕</button>
        </div>
      )}

      {/* SUB-TABS NAVIGATION */}
      <div className="flex items-center gap-3 border-b border-[#262630] pb-3">
        <button
          onClick={() => setActiveSubTab('training')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all ${
            activeSubTab === 'training'
              ? 'bg-blue-600/20 border border-blue-500/50 text-blue-300 shadow-md shadow-blue-500/10'
              : 'text-gray-400 hover:text-gray-200 hover:bg-[#1c1c24] border border-transparent'
          }`}
        >
          <CloudLightning size={16} className={activeSubTab === 'training' ? 'text-blue-400' : 'text-gray-500'} />
          Huấn Luyện & Điều Phối (Training & Schedulers)
        </button>

        <button
          onClick={() => setActiveSubTab('audit')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold transition-all ${
            activeSubTab === 'audit'
              ? 'bg-purple-600/20 border border-purple-500/50 text-purple-300 shadow-md shadow-purple-500/10'
              : 'text-gray-400 hover:text-gray-200 hover:bg-[#1c1c24] border border-transparent'
          }`}
        >
          <Scale size={16} className={activeSubTab === 'audit' ? 'text-purple-400' : 'text-gray-500'} />
          ML Audit & Backtest Hub
        </button>
      </div>

      {activeSubTab === 'audit' ? (
        <Suspense fallback={<AuditFallback />}>
          <MlAuditHub />
        </Suspense>
      ) : (
        <>
          {/* ========================================================================= */}
          {/* 🚀 MULTI-SHARD KAGGLE LIVE MONITOR (5 SHARDS) */}
          {/* ========================================================================= */}
          <div className="bg-gradient-to-b from-[#181820] to-[#121216] p-5 rounded-2xl border border-blue-500/30 shadow-xl shadow-blue-500/5 relative overflow-hidden" id="multi-shard-monitor-grid">
            <div className="flex items-center justify-between mb-4 border-b border-[#2a2a34] pb-3">
              <div className="flex items-center gap-2">
                <Server className="text-blue-400" size={18} />
                <div>
                  <h4 className="text-sm font-bold text-gray-100 flex items-center gap-2">
                    Multi-Shard Cloud Monitor (5 Kaggle Shards)
                    {cloudStatus && (
                      <span className={`text-[10px] px-2 py-0.5 rounded-full font-bold uppercase border ${
                        cloudStatus.status === 'COMPLETED_NEW_CHAMP' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' :
                        cloudStatus.status === 'COMPLETED_NO_CHAMP'  ? 'bg-blue-500/10 text-blue-400 border-blue-500/30' :
                        cloudStatus.status === 'REVIEW_PENDING' || cloudStatus.status === 'AUDIT_PENDING' ? 'bg-amber-500/10 text-amber-300 border-amber-500/30' :
                        cloudStatus.status === 'AUDIT_FAILED' ? 'bg-red-500/10 text-red-400 border-red-500/30' :
                        cloudStatus.status === 'AUDIT_COMPLETED' ? 'bg-blue-500/10 text-blue-300 border-blue-500/30' :
                        cloudStatus.status === 'COMPLETED'            ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' :
                        cloudStatus.status === 'PARTIAL_COMPLETED'    ? 'bg-yellow-500/10 text-yellow-400 border-yellow-500/30' :
                        cloudStatus.status === 'RUNNING'              ? 'bg-blue-500/10 text-blue-400 border-blue-500/30 animate-pulse' :
                        cloudStatus.status === 'FAILED'               ? 'bg-red-500/10 text-red-400 border-red-500/30' :
                                                                        'bg-gray-800 text-gray-400 border-gray-700'
                      }`}>
                        {cloudStatus.status === 'COMPLETED_NEW_CHAMP' ? '🏆 Có Champion Mới' :
                         cloudStatus.status === 'COMPLETED_NO_CHAMP'  ? '🛡️ Giữ Champion Cũ' :
                         cloudStatus.status === 'REVIEW_PENDING' ? '⏳ Audit xong • chờ duyệt' :
                         cloudStatus.status === 'AUDIT_COMPLETED' ? '✅ Audit hoàn tất' :
                         cloudStatus.status === 'AUDIT_FAILED' ? '❌ Audit thất bại' :
                         cloudStatus.status === 'AUDIT_PENDING' ? '🧪 Đang thẩm định' :
                         cloudStatus.status === 'PARTIAL_COMPLETED'   ? '⚡ Một Phần Hoàn Tất' :
                         `Master: ${cloudStatus.status}`}
                      </span>
                    )}
                  </h4>
                  <p className="text-[11px] text-gray-400">
                    Phân bổ cân bằng tải {cloudSelected.size}/{ALL_MODELS.length} models trên Shards song song. Đồng bộ Genetic Memory về local khi hoàn tất.
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-3">
                <button
                  onClick={handleSave}
                  disabled={saving || !configLoaded}
                  className="flex items-center gap-2 px-4 py-2 bg-gradient-to-r from-purple-600 to-blue-600 hover:from-purple-500 hover:to-blue-500 text-white rounded-xl text-xs font-bold shadow-lg shadow-purple-500/20 transition-all disabled:opacity-50"
                  title={!configLoaded ? "Chưa tải xong cấu hình từ máy chủ" : "Lưu cấu hình"}
                >
                  <Save size={14} />
                  {saving ? 'Đang lưu...' : !configLoaded ? '⏳ Đang tải...' : 'Lưu Cấu Hình'}
                </button>
              </div>
            </div>

            {/* Shard Grid Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
              {(cloudShards?.shards || Array.from({ length: 5 }).map((_, i) => ({
                shard_id: `shard_${i + 1}`,
                status: 'IDLE',
                progress_pct: 0
              }))).map((shard, idx) => {
                const isNewChamp = shard.status === 'COMPLETED_NEW_CHAMP';
                const isNoChamp  = shard.status === 'COMPLETED_NO_CHAMP';
                const isDone     = isNewChamp || isNoChamp || shard.status === 'COMPLETED' || shard.status === 'DONE' || (shard.status === 'AUDIT_QUEUED' && shard.audit_status === 'DONE');
                const isRun      = shard.status === 'RUNNING' || (shard.status === 'AUDIT_QUEUED' && ['QUEUED', 'RUNNING'].includes(shard.audit_status));
                const isFail     = shard.status === 'FAILED' || shard.status === 'DEAD_LETTER' || shard.status === 'TIMEOUT' || shard.audit_status === 'FAILED';
                const isPartial  = shard.status === 'PARTIAL_COMPLETED';

                // Helper: text label cho badge
                const shardStatusLabel = (
                  shard.status === 'COMPLETED_NEW_CHAMP' ? '🏆 New Champ' :
                  shard.status === 'COMPLETED_NO_CHAMP'  ? '🛡️ No Champ' :
                  shard.status === 'AUDIT_QUEUED' && shard.audit_status === 'DONE' && shard.promotion_status === 'WAITING_APPROVAL' ? '⏳ Chờ duyệt' :
                  shard.status === 'AUDIT_QUEUED' && shard.audit_status === 'DONE' ? '✅ Audit xong' :
                  shard.status === 'AUDIT_QUEUED' && shard.audit_status === 'FAILED' ? '❌ Audit lỗi' :
                  shard.status === 'AUDIT_QUEUED' ? '🧪 Đang audit' :
                  shard.status === 'ARTIFACT_PENDING' || shard.status === 'ARTIFACT_RETRY' ? '📥 Artifact chờ xử lý' :
                  shard.status === 'PARTIAL_COMPLETED'   ? '⚡ Partial' :
                  shard.status
                );

                return (
                  <div 
                    key={idx} 
                    id={`shard-progress-card-${idx + 1}`}
                    data-testid="shard-progress-card"
                    className={`p-3 rounded-xl border transition-all ${
                      isRun     ? 'bg-blue-500/5 border-blue-500/40 shadow-lg shadow-blue-500/5' :
                      isNewChamp ? 'bg-emerald-500/5 border-emerald-500/40 shadow-lg shadow-emerald-500/5' :
                      isNoChamp  ? 'bg-blue-500/5 border-blue-500/30' :
                      isDone    ? 'bg-emerald-500/5 border-emerald-500/30' :
                      isPartial ? 'bg-yellow-500/5 border-yellow-500/30' :
                      isFail    ? 'bg-red-500/5 border-red-500/30' : 'bg-[#15151a] border-[#25252e]'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400">
                        Shard 0{idx + 1}
                      </span>
                      <span className={`text-[9px] font-bold px-1.5 py-0.5 rounded-full border ${
                        isNewChamp ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/40' :
                        isNoChamp  ? 'bg-blue-500/10 text-blue-300 border-blue-500/30' :
                        isDone    ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' :
                        isRun     ? 'bg-blue-500/10 text-blue-300 border-blue-500/30 animate-pulse' :
                        isPartial ? 'bg-yellow-500/10 text-yellow-300 border-yellow-500/30' :
                        isFail    ? 'bg-red-500/10 text-red-400 border-red-500/30' : 'bg-gray-800 text-gray-500 border-gray-700'
                      }`}>
                        {shardStatusLabel}
                      </span>
                    </div>
                    <div className="font-mono text-xs font-semibold text-gray-200 truncate mb-2">
                      {shard.shard_id}
                    </div>
                    {/* Progress bar */}
                    <div className="w-full bg-gray-800 h-1.5 rounded-full overflow-hidden">
                      <div 
                        className={`h-full transition-all duration-500 ${
                          isNewChamp ? 'bg-emerald-400' :
                          isNoChamp  ? 'bg-blue-400' :
                          isDone     ? 'bg-emerald-400' :
                          isRun      ? 'bg-blue-400' :
                          isPartial  ? 'bg-yellow-400' : 'bg-gray-600'
                        }`}
                        style={{ width: `${shard.progress_pct || (isDone ? 100 : isRun ? 50 : 0)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* ========================================================================= */}
          {/* 2-COLUMN MAIN CONTROLS: SCHEDULERS & MODEL SELECTION */}
          {/* ========================================================================= */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

            {/* LEFT — Local & Cloud Schedulers */}
            <div className="lg:col-span-1 space-y-4">

              {/* 1. Cloud AutoTrain Scheduler Box */}
              <div className="bg-[#1a1a1f] p-5 rounded-xl border border-blue-500/30 shadow-sm shadow-blue-500/5" id="cloud-autotrain-scheduler">
                <div className="flex items-center gap-2 mb-3">
                  <CloudLightning className="text-blue-400" size={16} />
                  <span className="text-sm font-bold text-gray-200">Cloud AutoTrain Scheduler</span>
                  <label className="ml-auto relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      className="sr-only peer"
                      checked={ct.enabled}
                      onChange={e => updateCloudScheduler('enabled', e.target.checked)}
                    />
                    <div className="w-9 h-5 bg-gray-700 rounded-full peer peer-checked:after:translate-x-full after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-blue-600" />
                  </label>
                </div>

                <div className="space-y-3 opacity-[var(--op)] transition-opacity" style={{ '--op': ct.enabled ? 1 : 0.4 }}>
                  <div>
                    <label className="block text-[10px] uppercase text-gray-500 mb-1">Giờ Hẹn Huấn Luyện (Kaggle)</label>
                    <input
                      id="cloud-schedule-time-input"
                      type="time"
                      value={ct.schedule_time || "00:00"}
                      onChange={e => updateCloudScheduler('schedule_time', e.target.value)}
                      className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-2 py-1.5 text-sm text-white focus:outline-none focus:border-blue-500 font-mono"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="block text-[10px] uppercase text-gray-500 mb-1">Số Vòng (N_TRIALS)</label>
                      <input
                        type="number"
                        placeholder="Không giới hạn"
                        value={ct.n_trials === null || ct.n_trials === undefined ? '' : ct.n_trials}
                        onChange={e => updateCloudScheduler('n_trials', e.target.value === '' ? null : Number(e.target.value))}
                        className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-2 py-1.5 text-xs text-white focus:outline-none focus:border-blue-500 font-mono placeholder:text-gray-600"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] uppercase text-gray-500 mb-1">Tối Đa (Giờ)</label>
                      <input
                        type="number"
                        step="0.5"
                        min="0.5"
                        max="12.0"
                        placeholder="10.5"
                        value={ct.max_hours === null || ct.max_hours === undefined ? '' : ct.max_hours}
                        onChange={e => updateCloudScheduler('max_hours', e.target.value === '' ? null : Number(e.target.value))}
                        className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-2 py-1.5 text-xs text-white focus:outline-none focus:border-blue-500 font-mono placeholder:text-gray-600"
                      />
                    </div>
                  </div>

                  <div className="flex items-center justify-between p-2 rounded-lg bg-[#121216] border border-[#262630] text-[11px]">
                    <span className="text-gray-300">Tự động Thăng Hạng nếu đạt Green:</span>
                    <input
                      type="checkbox"
                      checked={ct.auto_promote_green === true}
                      onChange={e => updateCloudScheduler('auto_promote_green', e.target.checked)}
                      className="rounded accent-blue-500"
                    />
                  </div>

                  <div>
                    <label className="block text-[10px] uppercase text-gray-500 mb-1">
                      Chu kỳ Retrain định kỳ — ngày
                    </label>
                    <input
                      id="cloud-cadence-days-input"
                      type="number"
                      min="1"
                      max="90"
                      value={ct.cadence_days ?? 14}
                      onChange={e => updateCloudScheduler('cadence_days', Math.max(1, Number(e.target.value || 14)))}
                      className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-2 py-1.5 text-xs text-white focus:outline-none focus:border-blue-500 font-mono"
                    />
                  </div>

                  <div className="space-y-2 p-2 rounded-lg bg-[#121216] border border-[#262630] text-[11px]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-gray-300">Tự động Retrain khi Drift RED</span>
                      <input
                        id="cloud-drift-triggered-input"
                        type="checkbox"
                        checked={ct.drift_triggered !== false}
                        onChange={e => updateCloudScheduler('drift_triggered', e.target.checked)}
                        className="rounded accent-blue-500"
                      />
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <label htmlFor="cloud-drift-cooldown-input" className="text-[10px] uppercase text-gray-500">
                        Cooldown Drift (ngày)
                      </label>
                      <input
                        id="cloud-drift-cooldown-input"
                        type="number"
                        min="1"
                        max="90"
                        value={ct.drift_cooldown_days ?? 7}
                        onChange={e => updateCloudScheduler('drift_cooldown_days', Math.max(1, Number(e.target.value || 7)))}
                        className="w-20 bg-[#121214] border border-[#2e2e36] rounded-lg px-2 py-1 text-xs text-amber-300 focus:outline-none focus:border-blue-500 font-mono text-right"
                      />
                    </div>
                  </div>

                  {/* NÚT BẮN LỆNH TRAIN THỦ CÔNG NGAY LẬP TỨC */}
                  <button
                    type="button"
                    onClick={handleCloudTrain}
                    disabled={isCloudLoading || cloudSelected.size === 0 || cloudPushBlocked}
                    title={cloudSelected.size === 0 ? 'Chưa chọn model Cloud nào' : (cloudPushBlocked ? cloudPushReason : "Gửi Cloud Train")}
                    className="w-full mt-2 py-2.5 px-4 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 disabled:opacity-50 text-white text-xs font-bold rounded-xl shadow-lg shadow-blue-500/20 transition-all flex items-center justify-center gap-2 border border-blue-400/30 active:scale-[0.98]"
                  >
                    <CloudLightning size={16} className={isCloudLoading ? 'animate-bounce' : 'text-yellow-300'} />
                    {isCloudLoading ? 'Đang gửi lệnh lên Cloud...' : '⚡ Bắn Lệnh Train Lên Cloud Ngay'}
                  </button>
                </div>
              </div>

              {/* 2. Full Train Window (Local) */}
              <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36]">
                <div className="flex items-center gap-2 mb-4">
                  <Clock className="text-purple-400" size={15} />
                  <span className="text-sm font-semibold text-gray-200">Local Full Train Window</span>
                  <label className="ml-auto relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      className="sr-only peer"
                      checked={ft.enabled}
                      onChange={e => updateFullTrain('enabled', e.target.checked)}
                    />
                    <div className="w-9 h-5 bg-gray-700 rounded-full peer peer-checked:after:translate-x-full after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-purple-600" />
                  </label>
                </div>

                <div className="space-y-3 opacity-[var(--op)] transition-opacity" style={{ '--op': ft.enabled ? 1 : 0.4 }}>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="block text-[10px] uppercase text-gray-500 mb-1">Bắt đầu</label>
                      <input
                        type="time"
                        value={`${String(ft.start_hour).padStart(2,'0')}:${String(ft.start_minute).padStart(2,'0')}`}
                        onChange={e => {
                          const [h, m] = e.target.value.split(':').map(Number);
                          updateFullTrain('start_hour', h);
                          updateFullTrain('start_minute', m);
                        }}
                        className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-2 py-1.5 text-sm text-white focus:outline-none focus:border-purple-500 font-mono"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] uppercase text-gray-500 mb-1">Kết thúc</label>
                      <input
                        type="time"
                        value={`${String(ft.end_hour).padStart(2,'0')}:${String(ft.end_minute).padStart(2,'0')}`}
                        onChange={e => {
                          const [h, m] = e.target.value.split(':').map(Number);
                          updateFullTrain('end_hour', h);
                          updateFullTrain('end_minute', m);
                        }}
                        className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-2 py-1.5 text-sm text-white focus:outline-none focus:border-purple-500 font-mono"
                      />
                    </div>
                  </div>

                  <div>
                    <div className="flex justify-between text-xs text-gray-400 mb-1">
                      <span>CPU Limit (Full)</span>
                      <span className="font-mono text-purple-400">≤ {ft.cpu_limit_pct}%</span>
                    </div>
                    <input
                      type="range"
                      min="20"
                      max="90"
                      step="5"
                      value={ft.cpu_limit_pct}
                      onChange={e => updateFullTrain('cpu_limit_pct', Number(e.target.value))}
                      className="w-full accent-purple-500"
                    />
                  </div>
                </div>
              </div>

              {/* 3. Background Train (Local) */}
              <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36]">
                <div className="flex items-center gap-2 mb-4">
                  <Cpu className="text-blue-400" size={15} />
                  <span className="text-sm font-semibold text-gray-200">Local Background Train</span>
                  <label className="ml-auto relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      className="sr-only peer"
                      checked={bg.enabled}
                      onChange={e => updateBackground('enabled', e.target.checked)}
                    />
                    <div className="w-9 h-5 bg-gray-700 rounded-full peer peer-checked:after:translate-x-full after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-blue-600" />
                  </label>
                </div>

                <div className="space-y-3 opacity-[var(--op)] transition-opacity" style={{ '--op': bg.enabled ? 1 : 0.4 }}>
                  <div>
                    <div className="flex justify-between text-xs text-gray-400 mb-1">
                      <span>CPU Limit (Background)</span>
                      <span className="font-mono text-blue-400">≤ {bg.cpu_limit_pct}%</span>
                    </div>
                    <input
                      type="range"
                      min="10"
                      max="50"
                      step="5"
                      value={bg.cpu_limit_pct}
                      onChange={e => updateBackground('cpu_limit_pct', Number(e.target.value))}
                      className="w-full accent-blue-500"
                    />
                  </div>
                </div>
              </div>

              {/* Save Button */}
              <button
                onClick={handleSave}
                disabled={saving || !configLoaded}
                className="w-full py-2.5 bg-gradient-to-r from-purple-600 to-blue-600 hover:from-purple-500 hover:to-blue-500 disabled:opacity-50 text-white text-xs font-bold rounded-xl transition-all flex items-center justify-center gap-2 shadow-lg shadow-purple-600/20"
                title={!configLoaded ? "Chưa tải xong cấu hình từ máy chủ" : "Lưu cấu hình"}
              >
                <Save size={14} />
                {saving ? 'Đang lưu...' : !configLoaded ? '⏳ Đang tải cấu hình...' : 'Lưu Cấu Hình AutoTrain & Schedulers'}
              </button>
            </div>

            {/* RIGHT — Model Selection by Tier (Independent Local & Cloud) */}
            <div className="lg:col-span-2 space-y-4">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <span className="text-xs font-semibold text-gray-300">
                  Danh Sách Models Huấn Luyện{' '}
                  <span className="text-purple-400 font-mono">({selected.size} Local</span>
                  <span className="text-gray-500"> • </span>
                  <span className="text-blue-400 font-mono">{cloudSelected.size} Cloud)</span>
                </span>
                {timePerModel !== null && (
                  <span className="text-[11px] font-mono text-gray-400 flex items-center gap-1">
                    <Timer size={12} className="text-purple-400" /> ~{timePerModel}m/model
                  </span>
                )}
              </div>

              {overlapModels.length > 0 && (
                <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-[11px] text-amber-300 flex items-center gap-2">
                  <AlertTriangle size={13} className="shrink-0" />
                  <span>
                    Trùng {overlapModels.length} model ở cả Local &amp; Cloud ({overlapModels.join(', ')}) — có thể gây cạnh tranh Champion nếu chạy song song.
                  </span>
                </div>
              )}

              {tierGroups.map(({ tier, models }) => {
                const cls = TIER_CLASSES[tier];
                const allTierLocalOn = models.every(m => selected.has(m.id));
                const allTierCloudOn = models.every(m => cloudSelected.has(m.id));
                return (
                  <div key={tier} className="bg-[#1a1a1f] p-4 rounded-xl border border-[#2e2e36]">
                    {/* Tier Header */}
                    <div className="flex items-center justify-between mb-3 gap-2 flex-wrap">
                      <span className={`text-xs font-bold uppercase ${cls.header}`}>
                        Tier {tier} — {TIER_LABELS[tier]}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => toggleAll(tier)}
                          className={`text-[10px] px-2 py-0.5 rounded border transition-colors ${
                            allTierLocalOn
                              ? cls.btnActive
                              : 'border-[#2e2e36] text-gray-500 hover:text-gray-300'
                          }`}
                        >
                          {allTierLocalOn ? 'Bỏ Local' : 'Chọn Local'}
                        </button>
                        <button
                          type="button"
                          onClick={() => toggleAllCloud(tier)}
                          className={`text-[10px] px-2 py-0.5 rounded border transition-colors ${
                            allTierCloudOn
                              ? 'border-blue-500/40 bg-blue-500/15 text-blue-300'
                              : 'border-[#2e2e36] text-gray-500 hover:text-blue-300'
                          }`}
                        >
                          {allTierCloudOn ? 'Bỏ Cloud' : 'Chọn Cloud'}
                        </button>
                      </div>
                    </div>

                    {/* Model grid */}
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                      {models.map(m => {
                        const localOn = selected.has(m.id);
                        const cloudOn = cloudSelected.has(m.id);
                        const anyOn = localOn || cloudOn;
                        return (
                          <div
                            key={m.id}
                            className={`group flex flex-col gap-2 p-2.5 rounded-lg border transition-all ${
                              anyOn
                                ? cls.itemActive
                                : 'border-[#2e2e36] text-gray-500 hover:border-gray-600 hover:text-gray-400'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-1.5">
                              <div className="min-w-0">
                                <p className="text-xs font-medium text-gray-200 truncate">{m.label}</p>
                                <p className={`text-[10px] font-mono truncate ${anyOn ? 'text-gray-400' : 'text-gray-600'}`}>
                                  {m.id}
                                </p>
                              </div>
                              {/* Quick train button */}
                              {localOn && (
                                <button
                                  type="button"
                                  onClick={e => { e.stopPropagation(); handleTrainOne(m.id); }}
                                  title="Train thử 1 loop"
                                  className="shrink-0 opacity-60 hover:opacity-100 text-gray-400 hover:text-purple-400 transition-opacity"
                                >
                                  <Play size={10} />
                                </button>
                              )}
                            </div>
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                data-testid={`local-toggle-${m.id}`}
                                onClick={() => toggleModel(m.id)}
                                className={`flex-1 flex items-center justify-center gap-1 text-[10px] py-0.5 rounded border transition-colors ${
                                  localOn
                                    ? 'bg-purple-500/20 border-purple-500/40 text-purple-200 font-semibold'
                                    : 'bg-[#121216] border-[#262630] text-gray-500 hover:text-gray-300'
                                }`}
                              >
                                {localOn ? <CheckSquare size={10} /> : <Square size={10} />}
                                Local
                              </button>
                              <button
                                type="button"
                                data-testid={`cloud-toggle-${m.id}`}
                                onClick={() => toggleCloudModel(m.id)}
                                className={`flex-1 flex items-center justify-center gap-1 text-[10px] py-0.5 rounded border transition-colors ${
                                  cloudOn
                                    ? 'bg-blue-500/20 border-blue-500/40 text-blue-200 font-semibold'
                                    : 'bg-[#121216] border-[#262630] text-gray-500 hover:text-blue-300'
                                }`}
                              >
                                {cloudOn ? <CheckSquare size={10} /> : <Square size={10} />}
                                Cloud
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
