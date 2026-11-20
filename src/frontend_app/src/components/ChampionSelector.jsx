import React, { useState, useEffect, useMemo } from 'react';
import { 
  Eye, EyeOff, CheckSquare, Square, X, SlidersHorizontal, Users, 
  ShieldCheck, AlertTriangle, Zap, Save, RefreshCw, Filter, Sparkles,
  TrendingUp, Activity, Check, CheckCircle2, Trash2, AlertOctagon, Flame
} from 'lucide-react';
import { useChampions } from '../contexts/ChampionContext';
import { getLeaderboard, getTradeChampions, saveTradeChampions, deleteChampion } from '../services/api';
import { formatPnLDisplay } from './Leaderboard';

/**
 * Format badge phân hệ phụ bên cạnh tên Champion gốc
 */
const getStreamBadge = (name) => {
  if (!name) return null;
  const lower = name.toLowerCase();
  if (lower.includes('a_allocator')) return { label: 'A_Allocator', color: 'bg-yellow-500/20 text-yellow-300 border-yellow-500/40' };
  if (lower.includes('m8_consensus')) return { label: 'M8 Consensus', color: 'bg-purple-500/20 text-purple-300 border-purple-500/40' };
  if (lower.includes('m1_combo2')) return { label: 'M1 Combo 2', color: 'bg-blue-500/20 text-blue-300 border-blue-500/40' };
  if (lower.includes('m2_combo2')) return { label: 'M2 Combo 2', color: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40' };
  if (lower.includes('m3_combo2')) return { label: 'M3 Combo 2', color: 'bg-indigo-500/20 text-indigo-300 border-indigo-500/40' };
  if (lower.includes('combo2')) return { label: 'Combo 2', color: 'bg-blue-500/20 text-blue-300 border-blue-500/40' };
  if (lower.includes('m1_match2')) return { label: 'M1 Match 2', color: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40' };
  if (lower.includes('m2_match2')) return { label: 'M2 Match 2', color: 'bg-teal-500/20 text-teal-300 border-teal-500/40' };
  if (lower.includes('m3_match2')) return { label: 'M3 Match 2', color: 'bg-green-500/20 text-green-300 border-green-500/40' };
  if (lower.includes('match2')) return { label: 'Match 2', color: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40' };
  if (lower.includes('top2')) return { label: 'Top 2', color: 'bg-amber-500/20 text-amber-300 border-amber-500/40' };
  if (lower.includes('top3')) return { label: 'Top 3', color: 'bg-rose-500/20 text-rose-300 border-rose-500/40' };
  return null;
};

/**
 * ChampionSelector — Bảng Quản Lý & Lựa Chọn Champions Toàn Diện
 * Bao gồm:
 * 1. Cột Hiện Leaderboard (Visibility)
 * 2. Cột Kích Hoạt Live Trade (Live Trading)
 * 3. Cột Thực Chiến (Live PnL 30D)
 * 4. Nút Xóa Model / Xóa Hàng Loạt Quarantined (Delete & Cemetery)
 */
export default function ChampionSelector({ onClose }) {
  const { allChampions, setAllChampions, visibleChampions, toggleChampion, showAll, hideAll } = useChampions();
  const [search, setSearch] = useState('');
  const [selectedStream, setSelectedStream] = useState('ALL'); // 'ALL' | 'COMBO2' | 'MATCH2' | 'TOP2' | 'META'
  const [tradeModels, setTradeModels] = useState(new Set());
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [saveStatus, setSaveStatus] = useState('');

  // 1. Fetch dữ liệu khi mở bảng
  const fetchData = async () => {
    setIsLoading(true);
    try {
      const [lbRes, tradeRes] = await Promise.all([
        getLeaderboard(true).catch(() => ({ data: { champions: [] } })),
        getTradeChampions().catch(() => ({ data: { selected_models: [] } }))
      ]);
      if (lbRes.data?.champions && lbRes.data.champions.length > 0) {
        setAllChampions(lbRes.data.champions);
      }
      if (tradeRes.data?.selected_models) {
        setTradeModels(new Set(tradeRes.data.selected_models));
      }
    } catch (e) {
      console.warn('Lỗi fetch ChampionSelector:', e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [setAllChampions]);

  // 2. Toggle Live Trade cho 1 model
  const toggleTradeModel = (modelName) => {
    setTradeModels(prev => {
      const next = new Set(prev);
      if (next.has(modelName)) {
        next.delete(modelName);
      } else {
        next.add(modelName);
      }
      return next;
    });
  };

  // 3. Xóa đơn lẻ 1 Champion
  const handleDeleteSingle = async (modelName) => {
    const ok = window.confirm(`Bạn có chắc chắn muốn xóa Champion [${modelName}] khỏi hệ thống và đưa vào Nghĩa trang Gene?`);
    if (!ok) return;

    setSaveStatus(`⏳ Đang xóa ${modelName}...`);
    try {
      const res = await deleteChampion(modelName, 'Deleted by User in Champion Manager');
      if (res.data?.success) {
        setSaveStatus(`⚰️ Đã xóa thành công ${modelName}`);
        // Cập nhật state local
        setAllChampions(allChampions.filter(c => c.name !== modelName));
        setTradeModels(prev => {
          const next = new Set(prev);
          next.delete(modelName);
          return next;
        });
        setTimeout(() => setSaveStatus(''), 2000);
      } else {
        setSaveStatus('❌ Lỗi xóa: ' + (res.data?.message || 'Thao tác thất bại'));
      }
    } catch (err) {
      setSaveStatus('❌ Lỗi kết nối: ' + (err.response?.data?.message || err.message));
    }
  };

  // 4. Xóa hàng loạt tất cả các model Quarantined
  const handleDeleteAllQuarantined = async () => {
    const quarantined = allChampions.filter(c => c.audit?.status === 'FAIL' || c.audit?.production_safe === false);
    if (quarantined.length === 0) {
      alert('Hiện không có model nào bị Quarantined.');
      return;
    }

    const ok = window.confirm(`Bạn có chắc chắn muốn XÓA TOÀN BỘ ${quarantined.length} models bị Quarantined / Audit Fail khỏi hệ thống?`);
    if (!ok) return;

    setSaveStatus(`⏳ Đang dọn dẹp ${quarantined.length} models Quarantined...`);
    let deletedCount = 0;
    for (const q of quarantined) {
      try {
        await deleteChampion(q.name, 'Batch Clean Quarantined Models');
        deletedCount++;
      } catch (err) {
        console.warn(`Lỗi xóa ${q.name}:`, err);
      }
    }

    setSaveStatus(`✅ Đã dọn dẹp xong ${deletedCount}/${quarantined.length} models Quarantined.`);
    // Fetch lại dữ liệu mới nhất
    await fetchData();
    setTimeout(() => setSaveStatus(''), 3000);
  };

  // 5. Batch Presets
  const applyOnlyCertified = () => {
    const certifiedNames = allChampions
      .filter(c => c.audit?.status === 'PASS' || c.audit?.production_safe === true)
      .map(c => c.name);
    
    certifiedNames.forEach(name => {
      if (visibleChampions && !visibleChampions.has(name)) toggleChampion(name);
    });
    setTradeModels(new Set(certifiedNames));
    setSaveStatus('🛡️ Đã chọn toàn bộ model Certified (Đạt chuẩn kiểm toán)!');
  };

  const applyTop10PnL = () => {
    const top10 = [...allChampions]
      .filter(c => (c.net_pnl || 0) > 0)
      .sort((a, b) => (b.net_pnl || 0) - (a.net_pnl || 0))
      .slice(0, 10)
      .map(c => c.name);

    setTradeModels(new Set(top10));
    setSaveStatus('🏆 Đã kích hoạt Live Trade cho Top 10 Champions!');
  };

  const enableAllTrade = () => {
    setTradeModels(new Set(allChampions.map(c => c.name)));
  };

  const disableAllTrade = () => {
    setTradeModels(new Set());
  };

  // 6. Lưu cấu hình Live Trade lên Backend
  const handleSaveConfig = async () => {
    setIsSaving(true);
    setSaveStatus('⏳ Đang lưu cấu hình lên máy chủ...');
    try {
      const payload = {
        selected_models: Array.from(tradeModels),
        default_untick_losing_champions: true
      };
      const res = await saveTradeChampions(payload);
      if (res.data?.success) {
        setSaveStatus('✅ Đã lưu cấu hình Live Trade & Visibility thành công!');
        setTimeout(() => {
          setSaveStatus('');
          if (onClose) onClose();
        }, 1000);
      } else {
        setSaveStatus('❌ Lỗi: ' + (res.data?.message || 'Không thể lưu'));
      }
    } catch (err) {
      setSaveStatus('❌ Lỗi kết nối: ' + (err.response?.data?.message || err.message));
    } finally {
      setIsSaving(false);
    }
  };

  // 7. Lọc danh sách theo Stream & Search
  const filtered = useMemo(() => {
    return allChampions.filter(c => {
      const name = (c.name || '').toLowerCase();
      // Stream Filter
      if (selectedStream === 'COMBO2' && !name.includes('combo2') && !name.includes('cb2')) return false;
      if (selectedStream === 'MATCH2' && !name.includes('match2')) return false;
      if (selectedStream === 'TOP2' && !name.includes('top2')) return false;
      if (selectedStream === 'META' && !name.includes('allocator') && !name.includes('consensus') && !name.includes('ensemble')) return false;

      // Search Query
      if (!search.trim()) return true;
      const q = search.toLowerCase();
      return name.includes(q) || (c.stream_type || '').toLowerCase().includes(q);
    });
  }, [allChampions, selectedStream, search]);

  const visibleCount = visibleChampions ? visibleChampions.size : allChampions.length;
  const liveCount = tradeModels.size;
  const totalCount = allChampions.length;
  const quarantinedCount = allChampions.filter(c => c.audit?.status === 'FAIL' || c.audit?.production_safe === false).length;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" onClick={onClose}>
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/80 backdrop-blur-md" />

      {/* Main Modal Panel */}
      <div
        className="relative w-full max-w-6xl max-h-[92vh] bg-[#14141c] border border-[#2d2d3d] rounded-2xl flex flex-col shadow-2xl overflow-hidden animate-scale-up"
        onClick={e => e.stopPropagation()}
      >
        {/* Header */}
        <div className="p-5 border-b border-[#252535] bg-[#181822] flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-purple-500/15 text-purple-400 border border-purple-500/30">
              <SlidersHorizontal size={22} />
            </div>
            <div>
              <h2 className="font-extrabold text-gray-100 text-base flex items-center gap-2">
                Trung Tâm Quản Lý & Lựa Chọn Champions
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-purple-500/10 text-purple-300 border border-purple-500/30 font-mono">
                  {totalCount} models
                </span>
              </h2>
              <p className="text-xs text-gray-400 mt-0.5">
                Quản lý <strong>Hiển thị</strong>, <strong>Thực chiến Live</strong> và <strong>Dọn dẹp xóa bỏ</strong> các Champion trong kho vũ khí.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden sm:flex items-center gap-2 text-xs font-mono bg-[#111116] px-3 py-1.5 rounded-lg border border-[#2a2a38]">
              <span className="text-emerald-400 flex items-center gap-1"><Eye size={13} /> {visibleCount}/{totalCount} Hiện</span>
              <span className="text-gray-600">|</span>
              <span className="text-amber-400 flex items-center gap-1"><Zap size={13} /> {liveCount}/{totalCount} Live</span>
            </div>

            <button
              onClick={onClose}
              className="p-2 rounded-xl text-gray-400 hover:text-gray-200 hover:bg-[#252535] transition-colors"
              title="Đóng bảng"
            >
              <X size={20} />
            </button>
          </div>
        </div>

        {/* Toolbar: Search, Stream Tabs & Quick Actions */}
        <div className="p-4 border-b border-[#252535] bg-[#121218] flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            {/* Search Input */}
            <div className="relative flex-1 min-w-[240px]">
              <input
                type="text"
                placeholder="Tìm kiếm theo tên Champion chính xác (ví dụ: MB_m3_combo2_win_81)..."
                value={search}
                onChange={e => setSearch(e.target.value)}
                className="w-full bg-[#181824] border border-[#2d2d3d] rounded-xl pl-3.5 pr-8 py-2 text-xs text-gray-200 placeholder-gray-500 focus:outline-none focus:border-purple-500/60 font-mono transition-colors"
              />
              {search && (
                <button onClick={() => setSearch('')} className="absolute right-2.5 top-2.5 text-gray-500 hover:text-gray-300">
                  <X size={14} />
                </button>
              )}
            </div>

            {/* Stream Filter Pills */}
            <div className="flex items-center gap-1.5 bg-[#181824] p-1 rounded-xl border border-[#2d2d3d] text-xs">
              {[
                { id: 'ALL', label: 'Tất Cả' },
                { id: 'COMBO2', label: 'Combo 2' },
                { id: 'MATCH2', label: 'Match 2' },
                { id: 'TOP2', label: 'Top 2' },
                { id: 'META', label: 'Meta Layer' },
              ].map(tab => (
                <button
                  key={tab.id}
                  onClick={() => setSelectedStream(tab.id)}
                  className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
                    selectedStream === tab.id
                      ? 'bg-purple-600 text-white font-bold shadow-md shadow-purple-600/20'
                      : 'text-gray-400 hover:text-gray-200 hover:bg-[#252535]'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          {/* Quick Presets & Cleanup Ribbon */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-[#1e1e2c]">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] text-gray-400 font-semibold flex items-center gap-1">
                <Sparkles size={12} className="text-amber-400" /> Thao tác nhanh:
              </span>
              <button
                onClick={applyOnlyCertified}
                className="px-2.5 py-1 rounded-lg text-xs font-semibold bg-emerald-500/15 text-emerald-300 hover:bg-emerald-500/25 border border-emerald-500/30 transition-all flex items-center gap-1.5"
                title="Tự động chọn các model đã vượt qua kiểm toán /ml-audit an toàn"
              >
                <ShieldCheck size={13} /> Chỉ Model Certified
              </button>
              <button
                onClick={applyTop10PnL}
                className="px-2.5 py-1 rounded-lg text-xs font-semibold bg-amber-500/15 text-amber-300 hover:bg-amber-500/25 border border-amber-500/30 transition-all flex items-center gap-1.5"
                title="Kích hoạt Live Trade cho Top 10 models có PnL cao nhất"
              >
                <TrendingUp size={13} /> Bật Live Top 10 PnL
              </button>
              {quarantinedCount > 0 && (
                <button
                  onClick={handleDeleteAllQuarantined}
                  className="px-2.5 py-1 rounded-lg text-xs font-semibold bg-rose-500/15 text-rose-300 hover:bg-rose-500/25 border border-rose-500/30 transition-all flex items-center gap-1.5"
                  title="Xóa tất cả các model bị Quarantined/Fail khỏi kho vũ khí"
                >
                  <Trash2 size={13} /> Dọn Sạch {quarantinedCount} Quarantined
                </button>
              )}
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={showAll}
                className="px-2.5 py-1 rounded-lg text-xs font-medium bg-[#1e1e2c] text-gray-300 hover:bg-[#28283a] border border-[#303042] transition-colors flex items-center gap-1"
              >
                <Eye size={12} /> Hiện Hết
              </button>
              <button
                onClick={enableAllTrade}
                className="px-2.5 py-1 rounded-lg text-xs font-medium bg-[#1e1e2c] text-amber-300 hover:bg-[#28283a] border border-[#303042] transition-colors flex items-center gap-1"
              >
                <Zap size={12} /> Live Hết
              </button>
              <button
                onClick={disableAllTrade}
                className="px-2.5 py-1 rounded-lg text-xs font-medium bg-[#1e1e2c] text-rose-300 hover:bg-[#28283a] border border-[#303042] transition-colors flex items-center gap-1"
              >
                Tắt Live Hết
              </button>
            </div>
          </div>
        </div>

        {/* Table Content */}
        <div className="flex-1 overflow-y-auto p-4">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#252535] text-[11px] font-bold text-gray-400 uppercase tracking-wider bg-[#14141c]/70 sticky top-0 z-10 backdrop-blur-md">
                <th className="pb-3 px-3 w-10 text-center">#</th>
                <th className="pb-3 px-3">Tên Champion Đầy Đủ (Chuẩn)</th>
                <th className="pb-3 px-3 text-right">PnL Khảo Thí</th>
                <th className="pb-3 px-3 text-right">
                  <div className="flex items-center justify-end gap-1 text-blue-400">
                    <Flame size={13} /> Thực Chiến (Live 30D)
                  </div>
                </th>
                <th className="pb-3 px-3 text-center">Win Rate</th>
                <th className="pb-3 px-3 text-center">Kiểm Toán</th>
                <th className="pb-3 px-3 text-center w-28">
                  <div className="flex items-center justify-center gap-1 text-emerald-400">
                    <Eye size={13} /> Hiện LeadB
                  </div>
                </th>
                <th className="pb-3 px-3 text-center w-28">
                  <div className="flex items-center justify-center gap-1 text-amber-400">
                    <Zap size={13} /> Kích Hoạt Live
                  </div>
                </th>
                <th className="pb-3 px-3 text-center w-16 text-rose-400">
                  <Trash2 size={13} className="mx-auto" />
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1e1e2c] text-xs font-mono">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-16 text-center text-gray-500">
                    <Users size={32} className="mx-auto mb-2 opacity-30" />
                    Không tìm thấy Champion nào khớp với bộ lọc.
                  </td>
                </tr>
              ) : (
                filtered.map((champ, idx) => {
                  const isVisibleOn = visibleChampions ? visibleChampions.has(champ.name) : true;
                  const isTradeOn = tradeModels.has(champ.name);
                  const isAuditPass = champ.audit?.status === 'PASS' || champ.audit?.production_safe === true;
                  const isAuditFail = champ.audit?.status === 'FAIL' || champ.audit?.production_safe === false;
                  const streamBadge = getStreamBadge(champ.name);
                  const pnl = champ.net_pnl || 0;
                  const liveBlock = champ.live_trade_15d || {};
                  const hasLiveStats = liveBlock.n_bets > 0 || liveBlock.n_days > 0;
                  const livePnl = Number(liveBlock.pnl ?? champ.live_trade_pnl ?? 0);

                  return (
                    <tr
                      key={champ.name}
                      className={`hover:bg-[#1c1c28] transition-colors ${
                        !isVisibleOn && !isTradeOn ? 'opacity-40' : ''
                      }`}
                    >
                      {/* Cột 1: Hạng */}
                      <td className="py-3 px-3 text-center text-gray-500 font-bold">
                        {idx + 1}
                      </td>

                      {/* Cột 2: Tên Champion Đầy Đủ & Badge */}
                      <td className="py-3 px-3">
                        <div className="flex flex-col gap-1">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-bold text-gray-100 font-mono select-all text-xs">
                              {champ.name}
                            </span>
                            {streamBadge && (
                              <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${streamBadge.color}`}>
                                {streamBadge.label}
                              </span>
                            )}
                          </div>
                          <span className="text-[10px] text-gray-500 font-sans">
                            {champ.region || 'MB'} • {champ.model_type || 'XGBoost WFO'}
                          </span>
                        </div>
                      </td>

                      {/* Cột 3: PnL Khảo Thí */}
                      <td className="py-3 px-3 text-right">
                        <span className={`font-bold ${pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {formatPnLDisplay(pnl)}
                        </span>
                      </td>

                      {/* Cột 4: Thực Chiến (Live PnL) */}
                      <td className="py-3 px-3 text-right">
                        {hasLiveStats ? (
                          <div className="flex flex-col items-end">
                            <span className={`font-bold ${livePnl >= 0 ? 'text-blue-400' : 'text-rose-400'}`}>
                              {formatPnLDisplay(livePnl)}
                            </span>
                            <span className="text-[10px] text-gray-400 font-sans">
                              Hit {liveBlock.n_wins}/{liveBlock.n_bets} ({liveBlock.n_days}d)
                            </span>
                          </div>
                        ) : (
                          <div className="flex flex-col items-end">
                            <span className="text-emerald-400 font-bold">+0 ₫</span>
                            <span className="text-[10px] text-emerald-400/80 font-sans">Sẵn sàng</span>
                          </div>
                        )}
                      </td>

                      {/* Cột 5: Win Rate */}
                      <td className="py-3 px-3 text-center">
                        <span className="text-gray-300 font-bold">
                          {champ.win_rate !== undefined ? `${champ.win_rate.toFixed(1)}%` : '—'}
                        </span>
                      </td>

                      {/* Cột 6: Trạng thái Kiểm Toán */}
                      <td className="py-3 px-3 text-center">
                        {isAuditPass && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 border border-emerald-500/40 text-emerald-300">
                            <ShieldCheck size={11} /> Certified
                          </span>
                        )}
                        {isAuditFail && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-500/20 border border-rose-500/40 text-rose-300" title={`Lệch PnL ${champ.audit?.pnl_diff_pct}%`}>
                            <AlertTriangle size={11} /> Quarantined
                          </span>
                        )}
                        {!isAuditPass && !isAuditFail && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-gray-800 text-gray-400 border border-gray-700">
                            Unchecked
                          </span>
                        )}
                      </td>

                      {/* Cột 7: Toggle Hiển Thị Leaderboard */}
                      <td className="py-3 px-3 text-center">
                        <button
                          type="button"
                          onClick={() => toggleChampion(champ.name)}
                          className={`inline-flex items-center justify-center p-1.5 rounded-lg border transition-all ${
                            isVisibleOn
                              ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/50 hover:bg-emerald-500/30 shadow-sm shadow-emerald-500/10'
                              : 'bg-[#181822] text-gray-600 border-[#2d2d3d] hover:text-gray-400 hover:border-gray-500'
                          }`}
                          title={isVisibleOn ? 'Đang hiển thị trên Leaderboard' : 'Đang ẩn khỏi Leaderboard'}
                        >
                          {isVisibleOn ? <CheckSquare size={16} /> : <Square size={16} />}
                        </button>
                      </td>

                      {/* Cột 8: Toggle Kích Hoạt Live Trade */}
                      <td className="py-3 px-3 text-center">
                        <button
                          type="button"
                          onClick={() => toggleTradeModel(champ.name)}
                          className={`inline-flex items-center justify-center p-1.5 rounded-lg border transition-all ${
                            isTradeOn
                              ? 'bg-amber-500/20 text-amber-300 border-amber-500/50 hover:bg-amber-500/30 shadow-sm shadow-amber-500/10 font-bold'
                              : 'bg-[#181822] text-gray-600 border-[#2d2d3d] hover:text-gray-400 hover:border-gray-500'
                          }`}
                          title={isTradeOn ? 'Được phép phát lệnh Live hôm nay' : 'Không phát lệnh Live'}
                        >
                          {isTradeOn ? <Zap size={16} className="fill-amber-400 text-amber-400" /> : <Square size={16} />}
                        </button>
                      </td>

                      {/* Cột 9: Nút Xóa Champion */}
                      <td className="py-3 px-3 text-center">
                        <button
                          type="button"
                          onClick={() => handleDeleteSingle(champ.name)}
                          className="inline-flex items-center justify-center p-1.5 rounded-lg text-rose-400 hover:text-rose-200 hover:bg-rose-500/20 border border-transparent hover:border-rose-500/30 transition-colors"
                          title={`Xóa ${champ.name} khỏi kho vũ khí`}
                        >
                          <Trash2 size={15} />
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Footer & Action Controls */}
        <div className="p-4 border-t border-[#252535] bg-[#181822] flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            {saveStatus && (
              <span className="text-xs font-semibold text-gray-200 flex items-center gap-1.5">
                {saveStatus}
              </span>
            )}
            {!saveStatus && (
              <span className="text-xs text-gray-400">
                Lưu ý: Chỉ những Champion được tick <strong>⚡ Live</strong> mới được Inference Engine phát lệnh chốt số thực chiến.
              </span>
            )}
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-gray-400 hover:text-gray-200 hover:bg-[#252535] transition-colors"
            >
              Hủy bỏ
            </button>
            <button
              onClick={handleSaveConfig}
              disabled={isSaving}
              className="flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-purple-600 to-blue-600 hover:from-purple-500 hover:to-blue-500 text-white rounded-xl text-xs font-bold shadow-lg shadow-purple-500/20 transition-all disabled:opacity-50"
            >
              {isSaving ? <RefreshCw size={14} className="animate-spin" /> : <Save size={14} />}
              {isSaving ? 'Đang lưu...' : 'Lưu Cấu Hình & Áp Dụng'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
