import React, { useState, useEffect } from 'react';
import { Brain, Clock, Cpu, Save, RefreshCw, CheckSquare, Square, Play, StopCircle, CloudLightning } from 'lucide-react';
import { getAutoTrainConfig, saveAutoTrainConfig, triggerTrain, triggerCloudTrain, stopPipeline, getCloudStatus } from '../services/api';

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
  { id: 'm8_consensus',      label: 'M8 Consensus',      tier: 2, default: true },
  { id: 'a_allocator', label: 'A Allocator', tier: 2, default: true },
  // Tier 3 — Legacy (mặc định OFF)
  { id: 'vip_ensemble', label: 'VIP Ensemble', tier: 3, default: false },
  { id: 'de',           label: 'Top 2 (Legacy)', tier: 3, default: false },
  { id: 'xien',         label: 'Combo (Legacy)', tier: 3, default: false },
  { id: 'l2_khung3',    label: 'Match 2 Khung-3', tier: 3, default: false },
  { id: 'l2_intraday',  label: 'Match 2 Intraday', tier: 3, default: false },
  { id: 'l3_cang',      label: 'Match 3 Digit', tier: 3, default: false },
  { id: '3_cang',       label: 'Top 3 Digit', tier: 3, default: false },
];

const TIER_LABELS = { 1: 'Core ML (M1·M2·M3)', 2: 'Meta Layer', 3: 'Legacy (Optional)' };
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
    enabled: false,  // Mặc định TẮT (Default OFF)
    cpu_limit_pct: 20,
    priority_class: 'IDLE',
    max_ram_mb: 2048,
  },
  models: ALL_MODELS.filter(m => m.default).map(m => m.id),
};

export default function AutoTrainManager() {
  const [config, setConfig]       = useState(DEFAULT_CONFIG);
  const [selected, setSelected]   = useState(new Set(DEFAULT_CONFIG.models));
  const [saving, setSaving]       = useState(false);
  const [status, setStatus]       = useState('');
  const [timePerModel, setTimePerModel] = useState(null);

  // Cloud Train State
  const [cloudConfig, setCloudConfig] = useState({ n_trials: '', hours: '' });
  const [cloudStatus, setCloudStatus] = useState(null);
  const [isCloudLoading, setIsCloudLoading] = useState(false);

  // Polling Cloud Status
  useEffect(() => {
    let intervalId;
    const fetchStatus = async () => {
      try {
        const res = await getCloudStatus();
        if (res.data) setCloudStatus(res.data);
      } catch (err) {
        console.error("Lỗi polling cloud_status", err);
      }
    };
    fetchStatus();
    intervalId = setInterval(() => {
      if (!cloudStatus || !["COMPLETED", "FAILED", "DEAD_LETTER", "NOT_FOUND", "REJECTED"].includes(cloudStatus.status)) {
        fetchStatus();
      }
    }, 10000);
    return () => clearInterval(intervalId);
  }, [cloudStatus?.status]);

  // Tính adaptive time-per-model (preview)
  useEffect(() => {
    const ft = config.full_train;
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
        }
      })
      .catch(() => {/* dùng default nếu lỗi */});
  }, []);

  const toggleModel = (id) => {
    setSelected(prev => {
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

  const handleSave = async () => {
    setSaving(true);
    setStatus('');
    try {
      const payload = {
        ...config,
        models: Array.from(selected),
      };
      await saveAutoTrainConfig(payload);
      setStatus('✅ Đã lưu cấu hình AutoTrain thành công!');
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

  const handleCloudTrain = async () => {
    // GAP 1: Lọc bỏ các model không hợp lệ (Tier 3)
    const cloudModels = Array.from(selected).filter(id => {
      const model = ALL_MODELS.find(m => m.id === id);
      return model && model.tier <= 2;
    });

    if (cloudModels.length === 0) {
      setStatus('❌ Vui lòng chọn ít nhất 1 model hợp lệ (Tier 1 hoặc Tier 2) để train trên Cloud. Nhóm Legacy không được hỗ trợ.');
      return;
    }
    const n_trials = cloudConfig.n_trials === '' ? null : parseInt(cloudConfig.n_trials);
    const hours = cloudConfig.hours === '' ? null : parseFloat(cloudConfig.hours);
    
    if (n_trials !== null && (isNaN(n_trials) || n_trials <= 0)) {
      setStatus('❌ Số vòng Optuna (n_trials) nếu nhập phải > 0');
      return;
    }
    
    if (hours !== null && (isNaN(hours) || hours <= 0)) {
      setStatus('❌ Số giờ tối đa nếu nhập phải > 0');
      return;
    }

    if (n_trials === null && hours === null) {
      setStatus('❌ Vui lòng nhập Số vòng Optuna HOẶC Số giờ tối đa');
      return;
    }

    let timeout_seconds = null;
    if (hours !== null) {
      timeout_seconds = Math.floor(hours * 3600);
    }

    setIsCloudLoading(true);
    setStatus('');
    try {
      const payload = {
        n_trials,
        timeout_seconds,
        selected_models: cloudModels
      };
      const res = await triggerCloudTrain(payload);
      if (res.data && res.data.success) {
        setStatus('☁️ Đã bắn lệnh huấn luyện lên Cloud GPU Hub! Job ID: ' + res.data.job_id);
        const statusRes = await getCloudStatus();
        if (statusRes.data) setCloudStatus(statusRes.data);
      } else {
        setStatus('❌ ' + (res.data?.message || 'Lỗi không xác định'));
      }
    } catch (err) {
      setStatus('❌ Lỗi Cloud Hub: ' + (err.response?.data?.message || err.message));
    } finally {
      setIsCloudLoading(false);
    }
  };

  const tierGroups = [1, 2, 3].map(tier => ({
    tier,
    models: ALL_MODELS.filter(m => m.tier === tier),
  }));

  const ft = config.full_train;
  const bg = config.background_train;

  return (
    <div className="space-y-6">

      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-purple-500/10 rounded-lg">
            <Brain className="text-purple-400" size={20} />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-semibold text-gray-100">AutoTrain Manager</h3>
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-500/20 text-purple-300 border border-purple-500/40">
                10Y CPCV (12 Groups / 7d Purge)
              </span>
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                Two-Tier Gate (0.80 Strictness)
              </span>
            </div>
            <p className="text-xs text-gray-400">Lean Ops v3.0 — Combinatorial Purged Cross-Validation & The Vault 180d Holdout</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleCloudTrain}
            disabled={selected.size === 0 || isCloudLoading || (cloudStatus && !["COMPLETED", "FAILED", "DEAD_LETTER", "NOT_FOUND"].includes(cloudStatus.status))}
            className="flex items-center gap-2 px-3 py-1.5 bg-blue-500/10 hover:bg-blue-500/20 disabled:opacity-50 disabled:cursor-not-allowed border border-blue-500/20 text-blue-400 rounded-lg text-sm transition-colors"
          >
            <CloudLightning size={14} />
            Push to Cloud GPU
          </button>
          <button
            onClick={handleStop}
            className="flex items-center gap-2 px-3 py-1.5 bg-red-500/10 hover:bg-red-500/20 border border-red-500/20 text-red-400 rounded-lg text-sm transition-colors"
          >
            <StopCircle size={14} />
            Stop All
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">

        {/* LEFT — Schedule + CPU */}
        <div className="lg:col-span-1 space-y-4">

          {/* Full Train Window */}
          <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36]">
            <div className="flex items-center gap-2 mb-4">
              <Clock className="text-purple-400" size={15} />
              <span className="text-sm font-semibold text-gray-200">Full Train Window</span>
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

              {/* CPU Slider Full */}
              <div>
                <div className="flex justify-between text-[10px] text-gray-500 mb-1">
                  <span className="uppercase">CPU Limit (Full)</span>
                  <span className="text-purple-400 font-bold">≤ {ft.cpu_limit_pct}%</span>
                </div>
                <input
                  type="range" min="50" max="100" step="5"
                  value={ft.cpu_limit_pct}
                  onChange={e => updateFullTrain('cpu_limit_pct', Number(e.target.value))}
                  className="w-full accent-purple-500"
                />
              </div>

              {/* Adaptive preview */}
              {timePerModel && selected.size > 0 && (
                <div className="bg-purple-500/5 border border-purple-500/20 rounded-lg p-2 text-center">
                  <span className="text-[10px] text-gray-400">Adaptive: </span>
                  <span className="text-xs text-purple-300 font-bold">{timePerModel} phút/model</span>
                  <span className="text-[10px] text-gray-400"> × {selected.size} models</span>
                </div>
              )}
            </div>
          </div>

          {/* Background Train */}
          <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36]">
            <div className="flex items-center gap-2 mb-4">
              <Cpu className="text-blue-400" size={15} />
              <span className="text-sm font-semibold text-gray-200">Background Train</span>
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

            {/* Cảnh báo khi bật Background Train */}
            {bg.enabled && (
              <div className="mb-3 px-3 py-2 bg-amber-500/10 border border-amber-500/30 rounded-lg">
                <p className="text-[10px] text-amber-400 leading-relaxed">
                  ⚠️ <strong>Cảnh báo:</strong> Background Train hoạt động ngoài khung giờ đêm.
                  Đảm bảo máy có RAM trống ≥ ngưỡng bên dưới trước khi bật.
                </p>
              </div>
            )}

            <div className="space-y-3 opacity-[var(--op)] transition-opacity" style={{ '--op': bg.enabled ? 1 : 0.4 }}>
              {/* CPU Limit Slider */}
              <div>
                <div className="flex justify-between text-[10px] text-gray-500 mb-1">
                  <span className="uppercase">CPU Limit (Background)</span>
                  <span className="text-blue-400 font-bold">≤ {bg.cpu_limit_pct}%</span>
                </div>
                <input
                  type="range" min="10" max="50" step="5"
                  value={bg.cpu_limit_pct}
                  onChange={e => updateBackground('cpu_limit_pct', Number(e.target.value))}
                  className="w-full accent-blue-500"
                />
              </div>

              {/* RAM Guard Slider */}
              <div>
                <div className="flex justify-between text-[10px] text-gray-500 mb-1">
                  <span className="uppercase">RAM tối thiểu cần còn trống</span>
                  <span className="text-teal-400 font-bold">≥ {(bg.max_ram_mb || 2048)} MB</span>
                </div>
                <input
                  type="range" min="512" max="8192" step="512"
                  value={bg.max_ram_mb || 2048}
                  onChange={e => updateBackground('max_ram_mb', Number(e.target.value))}
                  className="w-full accent-teal-500"
                />
                <div className="flex justify-between text-[10px] text-gray-600 mt-0.5">
                  <span>512 MB</span>
                  <span>8 GB</span>
                </div>
              </div>

              <p className="text-[10px] text-gray-500">
                Ngoài Full Train Window — chạy IDLE priority. Nếu RAM còn trống &lt; ngưỡng, trainer sẽ tự động bỏ qua và thử lại phút sau.
              </p>
            </div>
          </div>

          {/* Cloud AutoTrain Widget */}
          <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36]">
            <div className="flex items-center gap-2 mb-4">
              <CloudLightning className="text-blue-400" size={15} />
              <span className="text-sm font-semibold text-gray-200">Cloud AutoTrain Settings</span>
            </div>
            
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[10px] uppercase text-gray-500 mb-1">Số vòng (n_trials)</label>
                  <input
                    type="number" min="1"
                    value={cloudConfig.n_trials}
                    onChange={e => setCloudConfig(prev => ({...prev, n_trials: e.target.value}))}
                    className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-2 py-1.5 text-sm text-white focus:outline-none focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-[10px] uppercase text-gray-500 mb-1">Tối đa (Giờ) (Tùy chọn)</label>
                  <input
                    type="number" min="0" step="0.5"
                    value={cloudConfig.hours}
                    onChange={e => setCloudConfig(prev => ({...prev, hours: e.target.value}))}
                    placeholder="Không giới hạn"
                    className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-2 py-1.5 text-sm text-white focus:outline-none focus:border-blue-500"
                  />
                </div>
              </div>
              
              {/* Status Tracking */}
              <div className="mt-3 p-3 bg-[#121214] border border-[#2e2e36] rounded-lg flex items-center justify-between">
                <div>
                  <div className="text-[10px] text-gray-500 uppercase">Trạng thái Hub</div>
                  <div className={`text-sm font-bold mt-1 ${
                    !cloudStatus || cloudStatus.status === 'NOT_FOUND' ? 'text-gray-400' :
                    cloudStatus.status === 'COMPLETED' ? 'text-green-400' :
                    ['FAILED', 'DEAD_LETTER', 'REJECTED', 'CANCELED', 'CANCELLED'].includes(cloudStatus.status) ? 'text-red-400' :
                    'text-blue-400'
                  }`}>
                    {(() => {
                      if (!cloudStatus || cloudStatus.status === 'NOT_FOUND') return 'KHÔNG CÓ JOB NÀO';
                      const s = cloudStatus.status;
                      if (s === 'PENDING') return 'ĐANG CHỜ WORKER (PENDING)';
                      if (s === 'RUNNING') return 'ĐANG TRAIN TRÊN KAGGLE (RUNNING)';
                      if (s === 'COMPLETED') return 'ĐÃ HOÀN TẤT (COMPLETED)';
                      if (s === 'FAILED') return 'LỖI (FAILED)';
                      if (s === 'DEAD_LETTER') return 'CẦN KIỂM TRA THỦ CÔNG (DEAD_LETTER)';
                      if (s === 'REJECTED') return 'BỊ TỪ CHỐI BỞI OUTER GATE (REJECTED)';
                      if (s === 'CANCELED' || s === 'CANCELLED') return 'ĐÃ HỦY (CANCELED)';
                      return s;
                    })()}
                  </div>
                  {cloudStatus && cloudStatus.error && (
                    <div className="text-xs text-red-400 mt-1 line-clamp-2" title={cloudStatus.error}>Lỗi: {cloudStatus.error}</div>
                  )}
                </div>
                {cloudStatus && !["COMPLETED", "FAILED", "DEAD_LETTER", "NOT_FOUND", "REJECTED", "CANCELED", "CANCELLED"].includes(cloudStatus.status) && (
                  <RefreshCw size={16} className="text-blue-400 animate-spin" />
                )}
              </div>

              {/* Push to Cloud Button */}
              <button
                onClick={handleCloudTrain}
                disabled={isCloudLoading}
                className="w-full flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white py-2.5 rounded-xl font-medium text-sm transition-colors mt-2"
              >
                {isCloudLoading ? <RefreshCw size={14} className="animate-spin" /> : <CloudLightning size={14} />}
                {isCloudLoading ? 'Đang gửi lệnh...' : 'Push To Cloud GPU'}
              </button>
            </div>
          </div>

          {/* Save button */}
          <button
            onClick={handleSave}
            disabled={saving}
            className="w-full flex items-center justify-center gap-2 bg-purple-600 hover:bg-purple-700 disabled:opacity-50 text-white py-2.5 rounded-xl font-medium text-sm transition-colors"
          >
            {saving ? <RefreshCw size={14} className="animate-spin" /> : <Save size={14} />}
            {saving ? 'Đang lưu...' : 'Lưu Cấu Hình'}
          </button>

          {status && (
            <p className={`text-xs text-center ${status.startsWith('✅') ? 'text-green-400' : 'text-red-400'}`}>
              {status}
            </p>
          )}
        </div>

        {/* RIGHT — Model Checkboxes */}
        <div className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <span className="text-sm font-semibold text-gray-200">
              Models được train
              <span className="ml-2 text-xs text-gray-500">({selected.size} đang bật)</span>
            </span>
          </div>

          {tierGroups.map(({ tier, models }) => {
            const cls = TIER_CLASSES[tier];
            const allTierOn = models.every(m => selected.has(m.id));
            return (
              <div key={tier} className="bg-[#1a1a1f] p-4 rounded-xl border border-[#2e2e36]">
                {/* Tier Header */}
                <div className="flex items-center justify-between mb-3">
                  <span className={`text-xs font-bold uppercase ${cls.header}`}>
                    Tier {tier} — {TIER_LABELS[tier]}
                  </span>
                  <button
                    onClick={() => toggleAll(tier)}
                    className={`text-[10px] px-2 py-0.5 rounded border transition-colors ${
                      allTierOn
                        ? cls.btnActive
                        : 'border-[#2e2e36] text-gray-500 hover:text-gray-300'
                    }`}
                  >
                    {allTierOn ? 'Bỏ tất cả' : 'Chọn tất cả'}
                  </button>
                </div>

                {/* Model grid */}
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {models.map(m => {
                    const on = selected.has(m.id);
                    return (
                      <div
                        key={m.id}
                        onClick={() => toggleModel(m.id)}
                        className={`group flex items-center gap-2 p-2.5 rounded-lg border cursor-pointer transition-all ${
                          on
                            ? cls.itemActive
                            : 'border-[#2e2e36] text-gray-500 hover:border-gray-600 hover:text-gray-400'
                        }`}
                      >
                        {on
                          ? <CheckSquare size={13} className={`${cls.icon} shrink-0`} />
                          : <Square size={13} className="shrink-0" />
                        }
                        <div className="min-w-0">
                          <p className="text-xs font-medium text-gray-200 truncate">{m.label}</p>
                          <p className={`text-[10px] truncate ${on ? 'text-gray-400' : 'text-gray-600'}`}>
                            {m.id}
                            {m.tier === 3 && (
                              <span className="ml-1 text-amber-500/70" title="Không hỗ trợ train trên Cloud">(No Cloud)</span>
                            )}
                          </p>
                        </div>
                        {/* Quick train button */}
                        {on && (
                          <button
                            onClick={e => { e.stopPropagation(); handleTrainOne(m.id); }}
                            title="Train thử 1 loop"
                            className="ml-auto shrink-0 opacity-0 group-hover:opacity-100 hover:opacity-100 text-gray-600 hover:text-purple-400 transition-opacity"
                          >
                            <Play size={10} />
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
