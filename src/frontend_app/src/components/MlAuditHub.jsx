import React, { useState, useEffect, useRef } from 'react';
import { getAuditStatus } from '../utils/auditStatus';
import { 
  Scale, ShieldAlert, CheckCircle2, AlertTriangle, XCircle, RefreshCw, Play, 
  FileText, Activity, Zap, CheckSquare, Layers, HelpCircle, ArrowRight, Eye, Trash2, Send,
  Sliders, Database, Info, X
} from 'lucide-react';
import {
  getMlopsPipelineStatus, triggerRunAudit, getStagingCandidates, promoteCandidate,
  rejectCandidate, triggerEvaluateRealityGap, triggerAutonomousCycle, triggerInstantHarvest,
  getAutoTrainConfig, getTop2SniperDriftReport, getPortfolioAuditReport, getPortfolioSensitivity
} from '../services/api';

const formatVND = (val, showSign = false) => {
  if (val === null || val === undefined || isNaN(val)) return '—';
  let num = Number(val);
  const prefix = showSign ? (num > 0 ? '+' : (num < 0 ? '-' : '')) : (num < 0 ? '-' : '');
  const abs = Math.abs(num);
  if (abs >= 100_000_000_000) {
    return `${prefix}> 100 Tỷ ₫ (Tràn số)`;
  }
  if (abs >= 1_000_000_000) {
    return `${prefix}${(abs / 1_000_000_000).toLocaleString('vi-VN', { minimumFractionDigits: 1, maximumFractionDigits: 2 })} Tỷ ₫`;
  }
  if (abs >= 1_000_000) {
    return `${prefix}${(abs / 1_000_000).toLocaleString('vi-VN', { minimumFractionDigits: 1, maximumFractionDigits: 2 })}M ₫`;
  }
  if (abs >= 1_000) {
    return `${prefix}${(abs / 1_000).toLocaleString('vi-VN', { minimumFractionDigits: 0, maximumFractionDigits: 1 })}K ₫`;
  }
  return `${prefix}${Math.round(abs).toLocaleString('vi-VN')} ₫`;
};

const isSyntheticMode = (mode) => mode === 'SYNTHETIC_FALLBACK' || mode === 'SYNTHESIZED_PLACEHOLDER';

export default function MlAuditHub() {
  const [pipelineData, setPipelineData] = useState(null);
  const [candidates, setCandidates] = useState([]);
  const [realityGapData, setRealityGapData] = useState([]);
  const [loading, setLoading] = useState(false);
  const [actionStatus, setActionStatus] = useState('');
  const [selectedCandidate, setSelectedCandidate] = useState(null);
  const [cycleMode, setCycleMode] = useState(null);
  const [driftReport, setDriftReport] = useState(null);
  const [selectedPortfolio, setSelectedPortfolio] = useState('PF_MB_x7');
  const selectedPortfolioRef = useRef(selectedPortfolio);
  useEffect(() => {
    selectedPortfolioRef.current = selectedPortfolio;
  }, [selectedPortfolio]);
  const [portfolioAudit, setPortfolioAudit] = useState(null);
  const [portfolioSens, setPortfolioSens] = useState(null);

  const fetchPortfolioData = async (pid) => {
    try {
      const [auditRes, sensRes] = await Promise.all([
        getPortfolioAuditReport(pid).catch(() => ({ data: null })),
        getPortfolioSensitivity(pid).catch(() => ({ data: null }))
      ]);
      if (auditRes?.data) setPortfolioAudit(auditRes.data);
      if (sensRes?.data?.sensitivity) setPortfolioSens(sensRes.data.sensitivity);
    } catch (e) {
      console.warn("Lỗi nạp portfolio audit data:", e);
    }
  };

  const fetchData = async () => {
    setLoading(true);
    try {
      const [pipeRes, candRes, driftRes] = await Promise.all([
        getMlopsPipelineStatus().catch(() => ({ data: {} })),
        getStagingCandidates().catch(() => ({ data: { candidates: [] } })),
        getTop2SniperDriftReport().catch(() => ({ data: null }))
      ]);

      if (pipeRes.data) {
        setPipelineData(pipeRes.data);
        if (pipeRes.data.reality_gap_results && pipeRes.data.reality_gap_results.length > 0) {
          setRealityGapData(pipeRes.data.reality_gap_results);
        }
      }
      if (candRes.data && candRes.data.candidates) setCandidates(candRes.data.candidates);
      if (driftRes?.data) setDriftReport(driftRes.data);
      fetchPortfolioData(selectedPortfolioRef.current);
    } catch (err) {
      console.error("Lỗi nạp dữ liệu MlAuditHub:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    getAutoTrainConfig().then(res => {
      const autoGreen = res.data?.cloud_train?.auto_promote_green;
      if (autoGreen !== undefined) {
        // Chỉ set cycleMode khi fetch thành công và có giá trị xác định
        setCycleMode(autoGreen ? 'auto' : 'review');
      }
      // Nếu autoGreen === undefined: giữ cycleMode = null (“Chưa tải”), KHÔNG fallback sang 'auto'
    }).catch(err => {
      console.warn("Không lấy được config auto_promote_green:", err);
      // fetch lỗi: giữ cycleMode = null, user phải chọn thủ công
    });
    const interval = setInterval(fetchData, 8000);
    return () => clearInterval(interval);
  }, []);

  const handleRunAudit = async () => {
    setActionStatus('⏳ Đang chạy kiểm toán tài chính 8 chỉ số...');
    try {
      const res = await triggerRunAudit();
      if (res.data?.success) {
        setActionStatus('✅ Đã hoàn thành kiểm toán tài chính.');
        fetchData();
      } else {
        setActionStatus('❌ Lỗi: ' + (res.data?.error || 'Không xác định'));
      }
    } catch (err) {
      setActionStatus('❌ ' + err.message);
    }
  };

  const handleEvaluateRealityGap = async (candId) => {
    setActionStatus(`⏳ Đang chạy mô phỏng Sandbox 90 ngày cho ${candId || 'tất cả'}...`);
    try {
      const res = await triggerEvaluateRealityGap(candId, 90);
      if (res.data?.success) {
        setActionStatus('✅ Đã đánh giá xong Reality Gap.');
        if (res.data.evaluation) {
          setRealityGapData(prev => [res.data.evaluation, ...prev.filter(x => x.model_name !== candId)]);
        } else if (res.data.evaluations) {
          setRealityGapData(res.data.evaluations);
        }
      }
    } catch (err) {
      setActionStatus('❌ ' + err.message);
    }
  };

  const [isHarvesting, setIsHarvesting] = useState(false);

  const handleInstantHarvest = async () => {
    setIsHarvesting(true);
    setActionStatus('🌾 Đang quét các file Optuna DBs từ Local và Cloud Hub để gặt Gene...');
    try {
      const res = await triggerInstantHarvest();
      const count = res.data?.harvested_count || 0;
      setActionStatus(`✅ ${res.data?.message || `Đã gặt thành công ${count} ứng viên mới!`}`);
      fetchData();
    } catch (err) {
      setActionStatus('❌ Lỗi gặt Gene: ' + (err.response?.data?.message || err.message));
    } finally {
      setIsHarvesting(false);
    }
  };

  const handlePromote = async (candId) => {
    setActionStatus(`⏳ Đang thăng hạng ${candId}...`);
    try {
      const res = await promoteCandidate(candId);
      if (res.data?.success) {
        setActionStatus(`🏆 Đã thăng hạng thành công: ${candId} vào models_champion/. Đang rebuild cache holdout_results.json...`);
        // Lập tức loại bỏ khỏi Staging UI
        setCandidates(prev => prev.filter(c => c.candidate_id !== candId));
        setSelectedCandidate(null);
        fetchData();
        setTimeout(() => fetchData(), 1500);
      } else {
        setActionStatus('❌ ' + (res.data?.message || 'Lỗi thăng hạng'));
      }
    } catch (err) {
      const msg = err.response?.data?.message || err.message;
      setActionStatus('❌ ' + msg);
      if (err.response?.status === 409 || err.response?.data?.error === "DUPLICATE_GENE") {
        alert(`⚠️ CHẶN TRÙNG LẶP GENE (DUPLICATE_GENE):\n\n${msg}`);
      }
    }
  };

  const handleReject = async (candId) => {
    const reason = window.prompt(`Nhập lý do từ chối model [${candId}]:`, "Dị tật PnL / Không đạt chuẩn Sandbox 90 ngày");
    if (reason === null) return;
    setActionStatus(`⏳ Đang từ chối ${candId}...`);
    try {
      const res = await rejectCandidate(candId, reason);
      if (res.data?.success) {
        setActionStatus(`⚰️ Đã từ chối và đưa ${candId} vào Nghĩa trang Gene.`);
        setCandidates(prev => prev.filter(c => c.candidate_id !== candId));
        setSelectedCandidate(null);
        fetchData();
      } else {
        setActionStatus('❌ ' + res.data?.message);
      }
    } catch (err) {
      setActionStatus('❌ ' + err.message);
    }
  };

  const handleRunAutonomousCycle = async () => {
    // Khi cycleMode còn null (chưa load policy): ngăn user chạy cycle
    if (!cycleMode) {
      setActionStatus('⚠️ Chính sách policy chưa tải. Hãy chờ hoặc chọn chế độ thủ công.');
      return;
    }
    setActionStatus(`🚀 Đang kích hoạt chu trình 8 chặng khép kín (Mode: ${cycleMode.toUpperCase()})...`);
    try {
      const res = await triggerAutonomousCycle(cycleMode);
      if (res.data?.success) {
        setActionStatus(`✅ ${res.data.message}`);
        fetchData();
      }
    } catch (err) {
      setActionStatus('❌ ' + err.message);
    }
  };

  const recentState = pipelineData?.pipeline_states?.[0] || {};
  const auditReports = pipelineData?.audit_reports || [];
  const quarantined = pipelineData?.quarantined || [];

  return (
    <div className="space-y-6">

      {/* HEADER */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-gradient-to-br from-emerald-500/20 to-blue-500/20 rounded-xl border border-emerald-500/30">
            <Scale className="text-emerald-400" size={22} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="font-bold text-gray-100 text-lg">ML Audit & Backtest Hub</h3>
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                Viện Kiểm Sát Độc Lập
              </span>
            </div>
            <p className="text-xs text-gray-400 mt-0.5">
              Thẩm định độc lập 8 chỉ số tài chính, cô lập ứng viên trong Staging, đối soát sai lệch Sandbox 90 ngày
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleRunAudit}
            className="flex items-center gap-2 px-3 py-1.5 bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/30 text-emerald-300 rounded-lg text-xs font-semibold transition-colors"
          >
            <Activity size={14} />
            Kiểm Toán Ngay
          </button>
          <button
            onClick={fetchData}
            className="p-2 bg-[#1a1a1f] hover:bg-[#25252e] border border-[#2e2e36] text-gray-300 rounded-lg transition-colors"
            title="Làm mới"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          </button>
        </div>
      </div>

      {/* ACTION BANNER */}
      {actionStatus && (
        <div className="p-3 bg-[#1e1e24] border border-emerald-500/30 rounded-xl text-xs font-medium text-emerald-200 flex items-center justify-between animate-fadeIn">
          <span>{actionStatus}</span>
          <button onClick={() => setActionStatus('')} className="text-gray-500 hover:text-gray-300">✕</button>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 🚀 1-CLICK AUTONOMOUS CLOSED-LOOP 8-STAGE STEPPER */}
      {/* ========================================================================= */}
      <div className="bg-gradient-to-b from-[#181820] to-[#121216] p-5 rounded-2xl border border-emerald-500/30 shadow-xl shadow-emerald-500/5" id="autonomous-stepper-container">
        <div className="flex items-center justify-between mb-4 border-b border-[#2a2a34] pb-3">
          <div className="flex items-center gap-2">
            <Zap className="text-emerald-400" size={18} />
            <div>
              <h4 className="font-bold text-gray-100 text-sm">Chu Trình Tự Động Khép Kín 8 Chặng (Closed-Loop MLOps v3.0)</h4>
              <p className="text-[11px] text-gray-400">Điều phối toàn diện từ Huấn luyện ➔ Staging ➔ Sandbox ➔ Kiểm toán ➔ Báo cáo ➔ Duyệt ➔ Live Signals</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <select
              value={cycleMode ?? ''}
              onChange={e => setCycleMode(e.target.value)}
              className="bg-[#15151a] border border-[#2e2e36] text-xs text-gray-200 rounded-lg px-2.5 py-1.5 font-medium"
            >
              {/* Tuỳ chọn placeholder khi policy chưa tải được */}
              {cycleMode === null && (
                <option value="" disabled>⏳ Đang tải policy...</option>
              )}
              <option value="auto">Chế độ: AUTO (Tự động Duyệt Green)</option>
              <option value="review">Chế độ: REVIEW (Dừng chờ Human duyệt)</option>
            </select>
            <button
              id="btn-run-autonomous-cycle"
              onClick={handleRunAutonomousCycle}
              disabled={cycleMode === null}
              title={cycleMode === null ? 'Đang tải policy — vui lòng chờ hoặc chọn chế độ thủ công' : undefined}
              className={`flex items-center gap-2 px-4 py-1.5 text-white rounded-lg text-xs font-bold transition-all shadow-lg ${
                cycleMode === null
                  ? 'bg-gray-600 cursor-not-allowed opacity-50'
                  : 'bg-gradient-to-r from-emerald-600 to-blue-600 hover:from-emerald-500 hover:to-blue-500 shadow-emerald-600/20'
              }`}
            >
              <Play size={13} fill="currentColor" />
              {cycleMode === null ? 'Chờ policy...' : 'Run Full Autonomous Loop'}
            </button>
          </div>
        </div>

        {/* 8-Stage Stepper */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
          {[
            { step: '1', name: 'Train Check', desc: 'Local/Cloud Hub', icon: '⚡', status: recentState.stages?.train || 'pending' },
            { step: '2', name: 'Staging Ingest', desc: 'models_staging/', icon: '📂', status: recentState.stages?.staging_ingestion || 'pending' },
            { step: '3', name: 'Reality Gap', desc: '90d Sandbox', icon: '🧪', status: recentState.stages?.reality_gap_sandbox || 'pending' },
            { step: '4', name: '8-Metric Audit', desc: 'Kiểm toán PnL', icon: '🛡️', status: recentState.stages?.financial_audit || 'pending' },
            { step: '5', name: 'Unified Report', desc: 'Markdown JSON', icon: '📊', status: recentState.stages?.unified_report || 'pending' },
            { step: '6', name: 'Telegram Alert', desc: 'Broadcast', icon: '📢', status: recentState.stages?.telegram_alert || 'pending' },
            { step: '7', name: 'Promotion Gate', desc: 'Human / Auto', icon: '🏆', status: recentState.stages?.promotion_gate || 'pending' },
            { step: '8', name: 'Live Inference', desc: 'Regen Signals', icon: '🎯', status: recentState.stages?.live_inference || 'pending' },
          ].map((st, i) => {
            const isDone = st.status === 'done';
            const isRun = st.status === 'running';
            const isFail = st.status === 'failed';
            const isWait = st.status === 'waiting_approval' || st.status === 'blocked' || st.status === 'skipped_low_ram' || st.status === 'blocked_ghost' || st.status === 'no_eligible' || st.status === 'pending_verification' || st.status === 'skipped' || st.status === 'reconciliation';
            return (
              <div 
                key={i} 
                className={`p-2.5 rounded-xl border flex flex-col items-center text-center transition-all ${
                  isDone ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300' :
                  isRun ? 'bg-blue-500/10 border-blue-500/40 text-blue-300 animate-pulse' :
                  isFail ? 'bg-red-500/10 border-red-500/30 text-red-400' :
                  isWait ? 'bg-amber-500/10 border-amber-500/30 text-amber-300' :
                  'bg-[#15151a] border-[#25252e] text-gray-500'
                }`}
              >
                <div className="text-base mb-1">{st.icon}</div>
                <span className="text-[10px] font-bold uppercase tracking-wider">{st.step}. {st.name}</span>
                <span className="text-[9px] truncate w-full">
                  {st.status === 'waiting_approval' ? '⏳ Chờ duyệt' :
                   st.status === 'pending_verification' ? '⏳ Chờ xác minh' :
                   st.status === 'skipped' ? '⏭️ Bỏ qua' :
                   st.status === 'reconciliation' ? '⚠️ Cần đối soát' :
                   st.status === 'skipped_low_ram' ? '⚠️ Thiếu RAM' :
                   st.status === 'blocked_ghost' ? '🚫 Thiếu Weights' :
                   st.status === 'no_eligible' ? '⚪ Chưa đạt' :
                   st.desc}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* ========================================================================= */}
      {/* 🎯 SPRINT 58: TOP2 SNIPER DRIFT SENTINEL MONITOR */}
      {/* ========================================================================= */}
      {driftReport && (
        <div className="bg-[#1a1a1f] p-5 rounded-2xl border border-[#2e2e36]" id="top2-sniper-drift-monitor">
          <div className="flex items-center justify-between mb-4 border-b border-[#2e2e36] pb-3">
            <div className="flex items-center gap-2">
              <Activity className="text-red-400" size={18} />
              <h3 className="text-sm font-bold text-white uppercase tracking-wider">
                Top2 Sniper Drift Sentinel (Sprint 58)
              </h3>
              <span className={`text-[11px] font-mono px-2.5 py-0.5 rounded-full font-bold border ${
                driftReport.drift_status === 'STABLE' ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40' :
                driftReport.drift_status === 'WARNING' ? 'bg-yellow-500/20 text-yellow-300 border-yellow-500/40' :
                driftReport.drift_status === 'AUTO_PAUSED' ? 'bg-amber-500/20 text-amber-300 border-amber-500/40' :
                'bg-red-500/20 text-red-300 border-red-500/40'
              }`}>
                {driftReport.drift_status}
              </span>
              <span className="bg-purple-500/20 text-purple-300 text-[11px] font-mono px-2 py-0.5 rounded-full font-bold border border-purple-500/30">
                Mode: {driftReport.mode || 'SHADOW'}
              </span>
            </div>
            <div className="text-[11px] text-gray-400 font-mono">
              Model: <span className="text-gray-200 font-bold">{driftReport.model}</span>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <div className="bg-[#15151a] p-3 rounded-xl border border-[#2e2e36]/60">
              <div className="text-[10px] text-gray-400 uppercase font-semibold">Tỷ lệ Hit thực tế</div>
              <div className="text-base font-bold text-gray-100 mt-1">
                {(driftReport.hitrate_observed * 100).toFixed(2)}%
              </div>
              <div className="text-[10px] text-gray-500 mt-0.5">Mục tiêu: {(driftReport.hitrate_oos_baseline * 100).toFixed(2)}%</div>
            </div>

            <div className="bg-[#15151a] p-3 rounded-xl border border-[#2e2e36]/60">
              <div className="text-[10px] text-gray-400 uppercase font-semibold">Ngưỡng hòa vốn</div>
              <div className="text-base font-bold text-amber-400 mt-1">
                {(driftReport.breakeven_hitrate * 100).toFixed(2)}%
              </div>
              <div className="text-[10px] text-gray-500 mt-0.5">{driftReport?.payout_label || 'Top2 (1 ăn 80 — Miền Bắc)'}</div>
            </div>

            <div className="bg-[#15151a] p-3 rounded-xl border border-[#2e2e36]/60">
              <div className="text-[10px] text-gray-400 uppercase font-semibold">SPRT LLR</div>
              <div className={`text-base font-bold mt-1 ${driftReport.sprt_llr >= 1.5 ? 'text-red-400' : 'text-emerald-400'}`}>
                {driftReport.sprt_llr}
              </div>
              <div className="text-[10px] text-gray-500 mt-0.5">Ngưỡng: 1.5</div>
            </div>

            <div className="bg-[#15151a] p-3 rounded-xl border border-[#2e2e36]/60">
              <div className="text-[10px] text-gray-400 uppercase font-semibold">Binomial p-value</div>
              <div className={`text-base font-bold mt-1 ${driftReport.binom_p_value < 0.10 ? 'text-red-400' : 'text-emerald-400'}`}>
                {driftReport.binom_p_value}
              </div>
              <div className="text-[10px] text-gray-500 mt-0.5">Pause: &lt; 0.10</div>
            </div>

            <div className="bg-[#15151a] p-3 rounded-xl border border-[#2e2e36]/60">
              <div className="text-[10px] text-gray-400 uppercase font-semibold">PSI Proba (30d)</div>
              <div className="text-base font-bold text-cyan-400 mt-1">
                {driftReport.psi_proba_30d}
              </div>
              <div className="text-[10px] text-gray-500 mt-0.5">Trôi dạt: &gt; 0.25</div>
            </div>

            <div className="bg-[#15151a] p-3 rounded-xl border border-[#2e2e36]/60">
              <div className="text-[10px] text-gray-400 uppercase font-semibold">Cooldown Retrain</div>
              <div className="text-base font-bold text-gray-200 mt-1">
                {driftReport.cooldown_days_remaining} ngày
              </div>
              <div className="text-[10px] text-gray-500 mt-0.5">
                {driftReport.retrain_triggered ? '🚨 Kích hoạt Retrain' : 'Bình thường'}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* 🛡️ SPRINT 59: PORTFOLIO REALITY GAP DUAL-WINDOW & SENSITIVITY HEATMAP */}
      {/* ========================================================================= */}
      <div className="bg-[#1a1a1f] p-5 rounded-2xl border border-[#2e2e36] space-y-4" id="portfolio-audit-section">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#2e2e36] pb-3">
          <div className="flex items-center gap-2">
            <Scale className="text-amber-400" size={18} />
            <h3 className="text-sm font-bold text-white uppercase tracking-wider">
              Portfolio Reality Gap Dual-Window Audit & Sensitivity Grid (Sprint 59)
            </h3>
            <span className="bg-amber-500/20 text-amber-300 text-[11px] font-mono px-2 py-0.5 rounded-full font-bold">
              8 Chặng Audit Hub
            </span>
          </div>

          <div className="flex items-center gap-2">
            {['PF_MB_x7', 'PF_MB_x2', 'PF_MB_pa3'].map(pid => (
              <button
                key={pid}
                onClick={() => {
                  setSelectedPortfolio(pid);
                  fetchPortfolioData(pid);
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold font-mono transition-all ${
                  selectedPortfolio === pid
                    ? 'bg-amber-500 text-black shadow-md shadow-amber-500/20'
                    : 'bg-[#25252e] text-gray-300 hover:bg-[#2d2d38]'
                }`}
              >
                {pid}
              </button>
            ))}
          </div>
        </div>

        {portfolioAudit ? (
          <div className="space-y-4">
            {/* 1. Dual-Window Comparison (AC-5) */}
            <div className="p-4 rounded-xl bg-[#141419] border border-[#262633] space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-gray-200 uppercase tracking-wide">
                  1. Reality Gap Dual-Window Audit (OOS 90d vs Forward Window)
                </span>
                <span className={`px-2.5 py-0.5 rounded-full text-xs font-bold font-mono ${
                  portfolioAudit.production_safe 
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40' 
                    : 'bg-rose-500/20 text-rose-300 border border-rose-500/40'
                }`}>
                  {portfolioAudit.verdict || (portfolioAudit.production_safe ? 'PROMOTED' : 'REJECTED')}
                </span>
              </div>

              {/* Dual window charts rendered container */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3" id="dual-window-charts-container">
                {/* OOS 90d Window */}
                <div className="p-3.5 rounded-lg bg-[#181822] border border-[#2a2a3a]">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-bold text-blue-300">
                      Cửa Sổ OOS 90d Cuối ({portfolioAudit.oos_window || portfolioAudit.oos_metrics?.date_range || 'Rolling 90d OOS'})
                    </span>
                    <span className="text-[10px] text-gray-400 font-mono">90 Ngày</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div>
                      <span className="text-[10px] text-gray-500">Net PnL:</span>
                      <p className="font-mono font-bold text-emerald-400">{formatVND(portfolioAudit.oos_metrics?.net_pnl || 0)}</p>
                    </div>
                    <div>
                      <span className="text-[10px] text-gray-500">True ROI:</span>
                      <p className="font-mono font-bold text-amber-300">{portfolioAudit.oos_metrics?.true_roi || 0}%</p>
                    </div>
                    <div>
                      <span className="text-[10px] text-gray-500">Max Drawdown:</span>
                      <p className="font-mono font-semibold text-rose-400">{formatVND(portfolioAudit.oos_metrics?.max_dd || 0)}</p>
                    </div>
                    <div>
                      <span className="text-[10px] text-gray-500">Sharpe Ratio:</span>
                      <p className="font-mono font-semibold text-purple-300">{portfolioAudit.oos_metrics?.sharpe || 0}</p>
                    </div>
                  </div>
                </div>

                {/* Forward Window */}
                <div className="p-3.5 rounded-lg bg-[#181822] border border-[#2a2a3a]">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-bold text-purple-300">Cửa Sổ Forward (train_end → Hiện Tại)</span>
                    <span className="text-[10px] text-gray-400 font-mono">Real-world Signals</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div>
                      <span className="text-[10px] text-gray-500">Net PnL:</span>
                      <p className="font-mono font-bold text-emerald-400">{formatVND(portfolioAudit.forward_metrics?.net_pnl || 0)}</p>
                    </div>
                    <div>
                      <span className="text-[10px] text-gray-500">Số Ngày Quan Sát:</span>
                      <p className="font-mono font-bold text-gray-200">{portfolioAudit.forward_metrics?.active_days || 0} ngày</p>
                    </div>
                    <div>
                      <span className="text-[10px] text-gray-500">Max Drawdown:</span>
                      <p className="font-mono font-semibold text-rose-400">{formatVND(portfolioAudit.forward_metrics?.max_dd || 0)}</p>
                    </div>
                    <div>
                      <span className="text-[10px] text-gray-500">Trạng Thái Khảo Thí:</span>
                      <p className="font-mono font-semibold text-emerald-400">Đang Giám Sát</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* 2. Sensitivity Grid Heatmap (AC-6) */}
            <div className="p-4 rounded-xl bg-[#141419] border border-[#262633] space-y-3" id="sensitivity-heatmap-container">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-gray-200 uppercase tracking-wide">
                    2. Sensitivity Grid 3×3×3 Heatmap (Kiểm Định Độ Nhạy Tham Số)
                  </span>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-blue-500/10 text-blue-300 border border-blue-500/30">
                    27 Ô Thử Nghiệm
                  </span>
                </div>
                {portfolioSens && (
                  <span className={`text-xs font-mono font-bold ${portfolioSens.pass ? 'text-emerald-400' : 'text-rose-400'}`}>
                    Pass: {portfolioSens.positive_cells}/27 ({(portfolioSens.pass_ratio * 100).toFixed(1)}% ≥ 70%)
                  </span>
                )}
              </div>

              {portfolioSens ? (
                <div className="space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                    <div className="p-2.5 rounded bg-[#191924] border border-[#282838]">
                      <span className="text-[10px] text-gray-500 block">Số ô có Net PnL &gt; 0</span>
                      <span className="font-mono font-bold text-emerald-400 text-sm">
                        {portfolioSens.positive_cells} / {portfolioSens.total_cells}
                      </span>
                    </div>
                    <div className="p-2.5 rounded bg-[#191924] border border-[#282838]">
                      <span className="text-[10px] text-gray-500 block">Median Lưới Tham Số</span>
                      <span className="font-mono font-bold text-amber-300 text-sm">
                        {formatVND(portfolioSens.median_pnl)}
                      </span>
                    </div>
                    <div className="p-2.5 rounded bg-[#191924] border border-[#282838]">
                      <span className="text-[10px] text-gray-500 block">PnL Cấu Hình Chọn / Ngưỡng ≤ 2× Median</span>
                      <span className="font-mono font-bold text-blue-300 text-sm">
                        {formatVND(portfolioSens.candidate_pnl)}
                      </span>
                    </div>
                  </div>

                  {/* Grid visualization 27 ô */}
                  <div className="p-3 rounded-lg bg-[#101016] border border-[#222230]">
                    <span className="text-[10px] text-gray-400 mb-2 block font-mono">
                      Lưới Phân Bố (K_m2: [3,4,5] × Multiplier: [2,3,4] × Top2 Stake: [0, 5K, 10K]):
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {Array.from({ length: portfolioSens.total_cells ?? 27 }).map((_, idx) => {
                        const isPos = Array.isArray(portfolioSens.cells) && portfolioSens.cells[idx]
                          ? (portfolioSens.cells[idx]?.net_pnl ?? 0) > 0
                          : idx < (portfolioSens.positive_cells ?? 0);
                        return (
                          <div
                            key={idx}
                            className={`w-7 h-7 rounded flex items-center justify-center font-mono text-[10px] font-bold border transition-transform hover:scale-110 cursor-pointer ${
                              isPos
                                ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                                : 'bg-rose-500/20 border-rose-500/40 text-rose-300'
                            }`}
                            title={`Ô #${idx + 1}: ${isPos ? 'Net PnL > 0 (PASS)' : 'Net PnL <= 0'}`}
                          >
                            {idx + 1}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              ) : (
                <div className="p-4 text-center text-gray-500 text-xs">Đang tải dữ liệu Sensitivity Grid...</div>
              )}
            </div>
          </div>
        ) : (
          <div className="p-6 text-center text-gray-500 text-xs">Đang nạp báo cáo kiểm toán {selectedPortfolio}...</div>
        )}
      </div>

      {/* ========================================================================= */}
      {/* 📥 1. STAGING CANDIDATES POOL */}
      {/* ========================================================================= */}
      <div className="bg-[#1a1a1f] p-5 rounded-2xl border border-[#2e2e36]" id="staging-candidates-pool">
        <div className="flex items-center justify-between mb-4 border-b border-[#2e2e36] pb-3">
          <div className="flex items-center gap-2">
            <Layers className="text-blue-400" size={18} />
            <h3 className="text-sm font-bold text-white uppercase tracking-wider">
              Ứng Viên Chờ Kiểm Định (Staging Pool)
            </h3>
            <span className="bg-blue-500/20 text-blue-300 text-[11px] font-mono px-2 py-0.5 rounded-full font-bold">
              {candidates.length} models
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleInstantHarvest}
              disabled={isHarvesting}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-amber-600/20 hover:bg-amber-600/30 text-amber-300 border border-amber-500/40 rounded-lg text-xs font-semibold transition-all disabled:opacity-50"
              title="Quét toàn bộ Optuna DBs từ Local và Cloud Hub để gặt Gene mới"
            >
              <RefreshCw size={13} className={isHarvesting ? "animate-spin" : ""} />
              {isHarvesting ? 'Đang quét gặt...' : '🌾 Quét & Gặt Gene Mới'}
            </button>
            <button
              onClick={() => handleEvaluateRealityGap()}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-600/20 hover:bg-blue-600/30 text-blue-300 border border-blue-500/40 rounded-lg text-xs font-semibold transition-all"
            >
              <Activity size={13} />
              Chạy Sandbox 90d Toàn Bộ Staging
            </button>
          </div>
        </div>

        {candidates.length === 0 ? (
          <div className="p-8 text-center border border-dashed border-[#2e2e36] rounded-xl text-gray-500 text-xs">
            Hiện không có ứng viên nào đang chờ trong <code className="text-gray-400">models_staging/</code>.
            Mô hình mới tải từ Cloud sẽ xuất hiện tại đây để thẩm định trước khi thăng hạng.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#2e2e36] text-gray-400 text-[11px] uppercase font-semibold">
                  <th className="py-2.5 px-3">Candidate / Model Name</th>
                  <th className="py-2.5 px-3">OOS PnL (Lab)</th>
                  <th className="py-2.5 px-3">Sandbox 90d PnL</th>
                  <th className="py-2.5 px-3">Audit Status</th>
                  <th className="py-2.5 px-3">P_abs</th>
                  <th className="py-2.5 px-3">Tải về lúc</th>
                  <th className="py-2.5 px-3 text-right">Thao Tác Duyệt</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#25252e]">
                {candidates.map((cand, idx) => {
                  const isPositive = cand.pnl >= 0;
                  const auditStatus = cand.audit_status || 'UNCHECKED';
                  const isAuditSafe = auditStatus === 'PASS' || auditStatus === 'WARN';

                  return (
                    <tr 
                      key={idx} 
                      className="hover:bg-[#22222c] transition-colors cursor-pointer group"
                      onClick={() => setSelectedCandidate(cand)}
                    >
                      <td className="py-3 px-3 font-semibold text-gray-200">
                        <div className="flex items-center gap-2">
                          <span className={`w-2 h-2 rounded-full ${isPositive ? 'bg-emerald-400' : 'bg-red-400'}`} />
                          <span className="group-hover:text-blue-300 transition-colors font-mono">{cand.model_name}</span>
                          <span className="text-[10px] font-mono text-gray-500 bg-gray-800 px-1.5 py-0.5 rounded">
                            {cand.gene_hash}
                          </span>
                        </div>
                      </td>
                      <td 
                        className={`py-3 px-3 font-mono font-bold ${isPositive ? 'text-emerald-400' : 'text-red-400'}`}
                        title={cand.pnl !== null && cand.pnl !== undefined ? `Lab OOS PnL: ${Number(cand.pnl).toLocaleString('vi-VN')} ₫` : ''}
                      >
                        {formatVND(cand.pnl, true)}
                      </td>
                      <td 
                        className="py-3 px-3 font-mono font-bold"
                        title={cand.sandbox_pnl !== null && cand.sandbox_pnl !== undefined ? `Sandbox 90d PnL: ${Number(cand.sandbox_pnl).toLocaleString('vi-VN')} ₫` : ''}
                      >
                        {cand.sandbox_pnl !== null && cand.sandbox_pnl !== undefined ? (
                          <span className={cand.sandbox_pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                            {formatVND(cand.sandbox_pnl, true)}
                          </span>
                        ) : (
                          <span className="text-gray-500">—</span>
                        )}
                      </td>
                      <td className="py-3 px-3">
                        <div className="flex flex-col gap-1 items-start">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold ${
                            auditStatus === 'PASS' ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30' :
                            auditStatus === 'WARN' ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30' :
                            auditStatus === 'FAIL' ? 'bg-red-500/20 text-red-400 border border-red-500/30' :
                            'bg-gray-800 text-gray-400 border border-gray-700'
                          }`}>
                            {auditStatus}
                          </span>
                          {isSyntheticMode(cand.inference_mode) && (
                            <span className="text-[9px] font-semibold px-1.5 py-0.5 rounded bg-yellow-500/20 text-yellow-300 border border-yellow-500/40">
                              ⚠️ Dữ liệu tổng hợp — chưa audit thật
                            </span>
                          )}
                          {cand.has_weights === false && !isSyntheticMode(cand.inference_mode) && (
                            <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20">
                              Chưa có weights
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-3 px-3 font-mono text-purple-400">
                        {cand.p_abs}
                      </td>
                      <td className="py-3 px-3 text-gray-400 text-[11px]">
                        {cand.downloaded_at ? new Date(cand.downloaded_at).toLocaleString('vi-VN') : 'Mới nạp'}
                      </td>
                      <td className="py-3 px-3 text-right" onClick={e => e.stopPropagation()}>
                        <div className="flex items-center justify-end gap-2">
                          <button
                            onClick={() => setSelectedCandidate(cand)}
                            title="Xem chi tiết Gene & Kỹ thuật"
                            className="p-1.5 bg-gray-800 hover:bg-gray-700 text-gray-300 rounded border border-gray-700 text-[11px] flex items-center gap-1"
                          >
                            <Eye size={12} />
                            <span className="text-[10px]">Gene</span>
                          </button>
                          <button
                            onClick={() => handleEvaluateRealityGap(cand.candidate_id)}
                            title="Chạy mô phỏng Sandbox 90 ngày"
                            className="p-1.5 bg-blue-500/10 hover:bg-blue-500/20 text-blue-300 rounded border border-blue-500/30 text-[11px]"
                          >
                            <Activity size={12} />
                          </button>
                          {cand.is_quarantined || cand.staging_status === 'quarantined' ? (
                            <span 
                              className="flex items-center gap-1 px-2.5 py-1 bg-red-500/10 text-red-400 rounded border border-red-500/30 text-[11px] font-semibold cursor-default" 
                              title="Mô hình này đã bị CÁCH LY (QUARANTINED) do không đạt chuẩn kiểm toán an toàn"
                            >
                              🛑 Đã Cách Ly
                            </span>
                          ) : cand.already_promoted || cand.staging_status === 'promoted' ? (
                            <span 
                              className="flex items-center gap-1 px-2.5 py-1 bg-amber-500/10 text-amber-300 rounded border border-amber-500/30 text-[11px] font-semibold cursor-default" 
                              title="Model này hiện đã là Champion đang hoạt động trong models_champion/"
                            >
                              🏆 Đang là Champion
                            </span>
                          ) : (
                            <button
                              id="btn-promote-candidate"
                              disabled={!isAuditSafe || cand.has_weights === false || isSyntheticMode(cand.inference_mode)}
                              onClick={() => handlePromote(cand.candidate_id)}
                              title={
                                isSyntheticMode(cand.inference_mode)
                                  ? "Chặn cứng: Dữ liệu tổng hợp — chưa audit thật!"
                                  : (!isAuditSafe ? "Chưa thể duyệt: Model chưa đạt chuẩn kiểm toán (FAIL/UNCHECKED)" : (!cand.has_weights ? "Chưa có file weights model" : "Phê duyệt thăng hạng"))
                              }
                              className={`flex items-center gap-1 px-2.5 py-1 rounded border font-semibold text-[11px] transition-all ${
                                isAuditSafe && cand.has_weights !== false && !isSyntheticMode(cand.inference_mode)
                                  ? 'bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border-emerald-500/40 cursor-pointer' 
                                  : 'bg-gray-800/40 text-gray-600 border-gray-800 cursor-not-allowed'
                              }`}
                            >
                              <CheckCircle2 size={12} />
                              Duyệt
                            </button>
                          )}
                          <button
                            onClick={() => handleReject(cand.candidate_id)}
                            className="flex items-center gap-1 px-2.5 py-1 bg-red-500/10 hover:bg-red-500/20 text-red-400 rounded border border-red-500/30 font-semibold text-[11px]"
                          >
                            <XCircle size={12} />
                            Từ Chối
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ========================================================================= */}
      {/* 🧪 2. REALITY GAP SANDBOX SCORECARD */}
      {/* ========================================================================= */}
      <div className="bg-[#1a1a1f] p-5 rounded-2xl border border-[#2e2e36]" id="reality-gap-scorecard">
        <div className="flex items-center gap-2 mb-4 border-b border-[#2e2e36] pb-3">
          <Activity className="text-purple-400" size={17} />
          <h4 className="font-bold text-gray-100 text-sm">
            Reality Gap Sandbox (Đối Soát Sai Lệch Thực Chiến 90 Ngày)
          </h4>
        </div>

        {realityGapData.length === 0 ? (
          <div className="p-6 text-center border border-dashed border-[#2e2e36] rounded-xl text-gray-500 text-xs">
            Chưa có dữ liệu Sandbox gần nhất. Bấm <strong>"Chạy Sandbox 90d"</strong> trên bảng Staging hoặc kích hoạt <strong>"Run Full Autonomous Loop"</strong> để đối soát.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {realityGapData.map((rg, idx) => (
              <div key={idx} className="p-4 rounded-xl bg-[#15151a] border border-[#2e2e36] space-y-3">
                <div className="flex items-center justify-between border-b border-[#25252e] pb-2">
                  <span className="font-bold text-xs text-gray-200">{rg.model_name}</span>
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                    rg.status === 'PASS' ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' :
                    rg.status === 'WARN' ? 'bg-amber-500/10 text-amber-400 border-amber-500/30' :
                    'bg-red-500/10 text-red-400 border-red-500/30'
                  }`}>
                    {rg.status}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div>
                    <span className="text-[10px] text-gray-500 block">Kỳ vọng ML (OOS)</span>
                    <span className="font-mono text-gray-300">WR: {rg.lab_metrics?.win_rate}%</span>
                    <span className="font-mono text-emerald-400 block">{formatVND(rg.lab_metrics?.pnl, true)}</span>
                  </div>
                  <div>
                    <span className="text-[10px] text-gray-500 block">Sandbox 90d Thực Chiến</span>
                    <span className="font-mono text-gray-300">WR: {rg.sandbox_simulated?.win_rate}%</span>
                    <span className="font-mono text-emerald-400 block">{formatVND(rg.sandbox_simulated?.pnl, true)}</span>
                  </div>
                </div>

                <div className="p-2 bg-[#1b1b22] rounded-lg text-[11px] space-y-1 font-mono">
                  <div className="flex justify-between">
                    <span className="text-gray-400">Δ WinRate Drift:</span>
                    <span className={rg.reality_gap?.delta_win_rate_pct > 15 ? 'text-amber-400' : 'text-emerald-400'}>
                      {rg.reality_gap?.delta_win_rate_pct}%
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-gray-400">Δ PnL Divergence:</span>
                    <span className={rg.reality_gap?.delta_pnl_pct > 35 ? 'text-amber-400' : 'text-emerald-400'}>
                      {rg.reality_gap?.delta_pnl_pct}%
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ========================================================================= */}
      {/* 🛡️ 3. BẢNG KIỂM TOÁN TÀI CHÍNH 8 CHỈ SỐ */}
      {/* ========================================================================= */}
      <div className="bg-[#1a1a1f] p-5 rounded-2xl border border-[#2e2e36]">
        <div className="flex items-center justify-between mb-4 border-b border-[#2e2e36] pb-3">
          <div className="flex items-center gap-2">
            <Scale className="text-emerald-400" size={17} />
            <h4 className="font-bold text-gray-100 text-sm">
              Bảng Kiểm Toán 8 Chỉ Số Tài Chính ({auditReports.length} Champions)
            </h4>
          </div>
        </div>

        {auditReports.length === 0 ? (
          <div className="p-6 text-center text-gray-500 text-xs">Chưa có bản ghi kiểm toán tài chính nào. Bấm "Kiểm Toán Ngay" để chạy.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#2e2e36] text-gray-400 text-[11px] uppercase font-semibold">
                  <th className="py-2.5 px-3">Champion / Model Name</th>
                  <th className="py-2.5 px-3">OOS PnL (Lab)</th>
                  <th className="py-2.5 px-3">Sandbox 90d PnL</th>
                  <th className="py-2.5 px-3">Audit Status</th>
                  <th className="py-2.5 px-3">P_abs</th>
                  <th className="py-2.5 px-3">WinRate</th>
                  <th className="py-2.5 px-3">Max DD</th>
                  <th className="py-2.5 px-3">Vốn Thực Bỏ</th>
                  <th className="py-2.5 px-3">ROI</th>
                  <th className="py-2.5 px-3">ROE</th>
                  <th className="py-2.5 px-3">Kiểm Toán Lúc</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#25252e]">
                {auditReports.map((item, idx) => {
                  const m = item.financial_metrics || item.audited || {};
                  // OOS PnL từ lab_metrics (tương tự cand.pnl trong Staging)
                  const labPnl = item.lab_metrics?.pnl_flatbet_vnd ?? item.lab_metrics?.pnl ?? item.recorded?.pnl ?? null;
                  // Sandbox 90d PnL (tương tự cand.sandbox_pnl)
                  const sandboxPnl = m.net_pnl_vnd ?? item.sandbox_simulated?.pnl ?? item.sandbox_pnl ?? null;
                  const wr = m.win_rate ?? item.sandbox_simulated?.win_rate ?? item.win_rate;
                  const maxdd = m.max_dd_vnd ?? item.sandbox_simulated?.max_drawdown_vnd ?? item.max_drawdown_vnd;
                  const pAbs = item.threshold_meta?.p_abs ?? item.p_abs ?? null;
                  // ROI/ROE/Capital → tooltip
                  const roi = m.roi_pct ?? item.sandbox_simulated?.turnover_roi_pct;
                  const roe = m.roe_pct ?? item.sandbox_simulated?.capital_roe_pct;
                  const capital = m.actual_capital_vnd ?? item.sandbox_simulated?.required_capital;
                  const auditBadge = getAuditStatus(item);
                  const auditDate = item.audit_date ? new Date(item.audit_date).toLocaleString('vi-VN') : '—';
                  const tooltipPnl = [
                    capital != null ? `Vốn thực bỏ: ${formatVND(capital)}` : null,
                    roi != null ? `ROI (Turnover): ${roi}%` : null,
                    roe != null ? `ROE (Capital): ${roe}%` : null,
                  ].filter(Boolean).join('\n');

                  return (
                    <tr key={idx} className="hover:bg-[#22222c] transition-colors group">
                      {/* Model Name — giống Staging */}
                      <td className="py-3 px-3 font-semibold text-gray-200">
                        <div className="flex items-center gap-2">
                          <span className={`w-2 h-2 rounded-full flex-shrink-0 ${auditBadge.dotClass}`} />
                          <span className="group-hover:text-blue-300 transition-colors font-mono text-[11px]">{item.model_name}</span>
                        </div>
                      </td>
                      {/* OOS PnL Lab — giống cột đầu tiên Staging */}
                      <td
                        className={`py-3 px-3 font-mono font-bold ${labPnl == null ? 'text-gray-500' : labPnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}
                        title={labPnl != null ? `Lab OOS PnL: ${Number(labPnl).toLocaleString('vi-VN')} ₫` : ''}
                      >
                        {labPnl != null ? formatVND(labPnl, true) : '—'}
                      </td>
                      {/* Sandbox 90d PnL — giống cột thứ 2 Staging */}
                      <td
                        className="py-3 px-3 font-mono font-bold"
                        title={[`Sandbox 90d PnL`, tooltipPnl].filter(Boolean).join('\n')}
                      >
                        {sandboxPnl != null ? (
                          <span className={sandboxPnl >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                            {formatVND(sandboxPnl, true)}
                          </span>
                        ) : <span className="text-gray-500">—</span>}
                      </td>
                      {/* Audit Status — giống Staging */}
                      <td className="py-3 px-3">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${auditBadge.badgeClass}`}>
                          {auditBadge.label}
                        </span>
                      </td>
                      {/* P_abs — giống Staging */}
                      <td className="py-3 px-3 font-mono text-purple-400">
                        {pAbs != null ? pAbs : '—'}
                      </td>
                      {/* WinRate */}
                      <td className="py-3 px-3 font-mono text-gray-300">
                        {wr != null ? `${Number(wr).toFixed(1)}%` : 'N/A'}
                      </td>
                      {/* Max DD */}
                      <td className="py-3 px-3 font-mono text-red-400">
                        {maxdd != null ? formatVND(maxdd) : 'N/A'}
                      </td>
                      {/* Vốn Thực Bỏ */}
                      <td className="py-3 px-3 font-mono text-gray-300">
                        {capital != null ? formatVND(capital) : 'N/A'}
                      </td>
                      {/* ROI */}
                      <td className={`py-3 px-3 font-mono ${roi != null && roi >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                        {roi != null ? `${Number(roi).toFixed(2)}%` : 'N/A'}
                      </td>
                      {/* ROE */}
                      <td className={`py-3 px-3 font-mono ${roe != null && roe >= 0 ? 'text-blue-400' : 'text-red-400'}`}>
                        {roe != null ? `${Number(roe).toFixed(2)}%` : 'N/A'}
                      </td>
                      {/* Audit Date — giống cột "Tải về lúc" Staging */}
                      <td className="py-3 px-3 text-gray-400 text-[11px]">{auditDate}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ========================================================================= */}
      {/* 🔍 GENE INSPECTOR MODAL (XEM CHI TIẾT GENE & THÔNG SỐ KỸ THUẬT) */}
      {/* ========================================================================= */}
      {selectedCandidate && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4 animate-fadeIn">
          <div className="bg-[#181820] border border-[#2e2e36] rounded-2xl w-full max-w-2xl max-h-[90vh] overflow-hidden flex flex-col shadow-2xl">
            {/* Modal Header */}
            <div className="p-5 border-b border-[#2a2a34] flex items-center justify-between bg-[#14141a]">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-blue-500/20 rounded-xl border border-blue-500/30">
                  <Sliders className="text-blue-400" size={20} />
                </div>
                <div>
                  <h3 className="font-bold text-gray-100 text-sm font-mono flex items-center gap-2">
                    {selectedCandidate.model_name}
                    <span className="text-[10px] bg-gray-800 text-gray-400 px-2 py-0.5 rounded border border-gray-700">
                      {selectedCandidate.gene_hash}
                    </span>
                  </h3>
                  <p className="text-[11px] text-gray-400">Chi tiết thông số di truyền (Gene) & Kiểm định tài chính</p>
                </div>
              </div>
              <button
                onClick={() => setSelectedCandidate(null)}
                className="p-1.5 bg-gray-800 hover:bg-gray-700 text-gray-400 hover:text-white rounded-lg transition-colors"
              >
                <X size={16} />
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-5 space-y-5 overflow-y-auto">
              {/* Metric Overview Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="bg-[#121216] p-3 rounded-xl border border-[#262630]">
                  <span className="text-[10px] text-gray-500 uppercase block">OOS PnL (Lab)</span>
                  <span className={`text-base font-bold font-mono ${selectedCandidate.pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {formatVND(selectedCandidate.pnl, true)}
                  </span>
                </div>
                <div className="bg-[#121216] p-3 rounded-xl border border-[#262630]">
                  <span className="text-[10px] text-gray-500 uppercase block">OOS WinRate</span>
                  <span className="text-base font-bold font-mono text-gray-200">{selectedCandidate.win_rate}%</span>
                </div>
                <div className="bg-[#121216] p-3 rounded-xl border border-[#262630]">
                  <span className="text-[10px] text-gray-500 uppercase block">Số Lệnh (Trades)</span>
                  <span className="text-base font-bold font-mono text-purple-400">{selectedCandidate.trades}</span>
                </div>
                <div className="bg-[#121216] p-3 rounded-xl border border-[#262630]">
                  <span className="text-[10px] text-gray-500 uppercase block">P_abs Threshold</span>
                  <span className="text-base font-bold font-mono text-blue-400">{selectedCandidate.p_abs}</span>
                </div>
              </div>

              {/* Gene Parameters Table */}
              <div>
                <h4 className="text-xs font-bold text-gray-300 uppercase tracking-wider mb-2 flex items-center gap-2">
                  <Database size={13} className="text-blue-400" />
                  Bảng Tham Số Di Truyền (Gene Parameters)
                </h4>
                {selectedCandidate.gene && Object.keys(selectedCandidate.gene).length > 0 ? (
                  <div className="bg-[#121216] rounded-xl border border-[#262630] overflow-hidden">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="bg-[#17171e] text-gray-400 text-[10px] uppercase border-b border-[#262630]">
                          <th className="py-2 px-3">Tên Gene (Parameter)</th>
                          <th className="py-2 px-3">Giá Trị Cấu Hình</th>
                          <th className="py-2 px-3">Ý Nghĩa Kỹ Thuật</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#202028] font-mono">
                        {Object.entries(selectedCandidate.gene).map(([gk, gv], i) => {
                          let meaning = "Tham số tối ưu hoá Optuna";
                          if (gk === 'max_depth') meaning = "Độ sâu cây quyết định (Shallow tree < 4 chống Overfit)";
                          else if (gk === 'col' || gk === 'colsample_bytree') meaning = "Tỷ lệ lấy mẫu đặc trưng ngẫu nhiên";
                          else if (gk === 'lr' || gk === 'learning_rate') meaning = "Tốc độ học (Learning Rate)";
                          else if (gk === 'lambda') meaning = "Hệ số phạt L2 Regularization chống nhiễu";
                          else if (gk === 'kelly_fraction') meaning = "Tỷ lệ Allocate Kelly phân bổ vốn (An toàn < 0.15)";
                          else if (gk === 'base_kelly_fraction') meaning = "Tỷ lệ phân bổ vốn cơ sở Kelly (Base Kelly fraction)";
                          else if (gk === 'anti_sniper_gate') meaning = "Ngưỡng chốt chặn Anti-Sniper chống Allocate dồn khi bất ổn";
                          else if (gk === 'divergence_gate') meaning = "Ngưỡng chốt chặn phân kỳ giữa Live vs Backtest";
                          else if (gk === 'regime_gate') meaning = "Ngưỡng lọc chế độ thị trường (Regime Gate)";
                          else if (gk === 'synergy_boost_weight') meaning = "Trọng số cộng hưởng đa mô hình (Synergy Boost)";
                          else if (gk === 'entropy_gate') meaning = "Ngưỡng lọc độ hỗn loạn Entropy";
                          else if (gk === 'dd_penalty_mult') meaning = "Hệ số phạt sụt giảm vốn (Drawdown Penalty)";
                          else if (gk === 'max_l_streak_limit') meaning = "Giới hạn chuỗi thua liên tiếp cho phép";
                          else if (gk === 'threshold_pct') meaning = "Ngưỡng lọc phần trăm xác suất";
                          else if (gk === 'leverage_cap') meaning = "Trần đòn bẩy tối đa cho Sniper";

                          return (
                            <tr key={i} className="hover:bg-[#1a1a24]">
                              <td className="py-2 px-3 text-blue-300 font-semibold">{gk}</td>
                              <td className="py-2 px-3 text-amber-300 font-bold">
                                {typeof gv === 'number' ? (gv % 1 !== 0 ? gv.toFixed(5) : gv) : String(gv)}
                              </td>
                              <td className="py-2 px-3 text-gray-400 text-[11px] font-sans">{meaning}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="p-4 bg-[#121216] rounded-xl border border-[#262630] text-gray-500 text-xs text-center font-mono">
                    Không có cấu hình Gene chi tiết hoặc Gene dạng Single Allocator.
                  </div>
                )}
              </div>

              {/* Council Assessment */}
              <div className="p-3.5 rounded-xl bg-[#15151e] border border-blue-500/20 text-xs space-y-1">
                <div className="flex items-center gap-2 font-bold text-gray-200">
                  <Info size={14} className="text-blue-400" />
                  Nhận Định Của Viện Kiểm Sát:
                </div>
                <p className="text-gray-400 text-[11px] leading-relaxed">
                  {selectedCandidate.is_quarantined || selectedCandidate.staging_status === 'quarantined'
                    ? `Ứng viên [${selectedCandidate.model_name}] thuộc danh sách CÁCH LY do rủi ro tài chính cao. Khuyên từ chối và đưa vào Nghĩa trang Gene.`
                    : selectedCandidate.audit_status === 'FAIL'
                    ? `Ứng viên [${selectedCandidate.model_name}] KHÔNG ĐẠT chuẩn kiểm toán an toàn tài chính (FAIL). Không được phép thăng hạng.`
                    : (selectedCandidate.sandbox_pnl || selectedCandidate.pnl) > 0 
                    ? `Ứng viên [${selectedCandidate.model_name}] đạt điểm kiểm toán an toàn với PnL dương. Đủ điều kiện thăng hạng vào models_champion/.`
                    : `Ứng viên [${selectedCandidate.model_name}] có PnL âm hoặc cây quá sâu. Khuyên từ chối và đưa vào Nghĩa trang Gene để tránh làm loãng danh mục.`
                  }
                </p>
              </div>
            </div>

            {/* Modal Footer */}
            <div className="p-4 border-t border-[#2a2a34] bg-[#14141a] flex items-center justify-between">
              <span className="text-[11px] text-gray-500">
                Tải về lúc: {selectedCandidate.downloaded_at ? new Date(selectedCandidate.downloaded_at).toLocaleString('vi-VN') : 'Mới nạp'}
              </span>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => handleReject(selectedCandidate.candidate_id)}
                  className="flex items-center gap-1.5 px-3 py-1.5 bg-red-500/10 hover:bg-red-500/20 text-red-400 rounded-xl border border-red-500/30 text-xs font-semibold transition-colors"
                >
                  <XCircle size={14} />
                  Từ Chối Vào Nghĩa Trang
                </button>
                <button
                  disabled={
                    selectedCandidate.audit_status === 'FAIL' ||
                    selectedCandidate.is_quarantined ||
                    selectedCandidate.staging_status === 'quarantined' ||
                    selectedCandidate.has_weights === false ||
                    isSyntheticMode(selectedCandidate.inference_mode)
                  }
                  onClick={() => handlePromote(selectedCandidate.candidate_id)}
                  className={`flex items-center gap-1.5 px-4 py-1.5 rounded-xl text-xs font-bold transition-all shadow-lg ${
                    selectedCandidate.audit_status !== 'FAIL' &&
                    !selectedCandidate.is_quarantined &&
                    selectedCandidate.staging_status !== 'quarantined' &&
                    selectedCandidate.has_weights !== false &&
                    !isSyntheticMode(selectedCandidate.inference_mode)
                      ? 'bg-gradient-to-r from-emerald-600 to-blue-600 hover:from-emerald-500 hover:to-blue-500 text-white shadow-emerald-500/20 cursor-pointer'
                      : 'bg-gray-800 text-gray-500 border border-gray-700 cursor-not-allowed shadow-none'
                  }`}
                  title={
                    selectedCandidate.is_quarantined || selectedCandidate.staging_status === 'quarantined'
                      ? 'Mô hình đã bị cách ly, không thể thăng hạng'
                      : selectedCandidate.audit_status === 'FAIL'
                      ? 'Kiểm toán FAIL: Không đủ an toàn để thăng hạng'
                      : !selectedCandidate.has_weights
                      ? 'Chưa có file weights model'
                      : 'Phê duyệt thăng hạng'
                  }
                >
                  <CheckCircle2 size={14} />
                  Phê Duyệt Thăng Hạng
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
