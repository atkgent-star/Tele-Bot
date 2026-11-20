import React, { useState, useEffect, useRef } from 'react';
import { ShieldAlert, Terminal, Clock, DollarSign, Plus, X, Eye, EyeOff, Trash2, Send, CheckCircle2 } from 'lucide-react';
import { saveBotConfig, saveCronSchedule, getScheduleSettings, saveScheduleSettings, getPayoutSettings, savePayoutSettings, getBotConfig, testBotConnection } from '../services/api';

export default function ConfigManager() {
  const [token, setToken] = useState('86534***9803');
  const [showToken, setShowToken] = useState(false);
  const [chatGroups, setChatGroups] = useState([
    { id: 'cg_1', name: 'Kênh Khuyến Nghị Số Trade', chat_id: '-1003923551986', purpose: 'TRADE' }
  ]);
  const [newGroupName, setNewGroupName] = useState('');
  const [newGroupChatId, setNewGroupChatId] = useState('');
  const [newGroupPurpose, setNewGroupPurpose] = useState('TRADE');
  
  // Full Pipeline & Miner Settings
  const [fullPipelineTime, setFullPipelineTime] = useState('19:55');
  const [topK, setTopK] = useState(3);
  const [silentTrainAllDay, setSilentTrainAllDay] = useState(false);
  // Payout Config State
  const [activeRegion, setActiveRegion] = useState('MB');
  const [payouts, setPayouts] = useState({
    MB: { top2_cost: 1, top2_payout: 70, top3_cost: 1, top3_payout: 400, match2_cost: 23, match2_payout: 80, match3_cost: 23, match3_payout: 400, combo2_cost: 1, combo2_payout: 10, combo3_cost: 1, combo3_payout: 40 },
    MT: { top2_cost: 1, top2_payout: 70, top3_cost: 1, top3_payout: 400, match2_cost: 18, match2_payout: 80, match3_cost: 18, match3_payout: 400, combo2_cost: 1, combo2_payout: 10, combo3_cost: 1, combo3_payout: 40 },
    MN: { top2_cost: 1, top2_payout: 70, top3_cost: 1, top3_payout: 400, match2_cost: 16, match2_payout: 80, match3_cost: 16, match3_payout: 400, combo2_cost: 1, combo2_payout: 10, combo3_cost: 1, combo3_payout: 40 },
  });

  const [logs, setLogs] = useState([]);
  const logsEndRef = useRef(null);

  useEffect(() => {
    // Fetch initial bot config
    getBotConfig().then((res) => {
      if (res.data) {
        if (res.data.TELEGRAM_BOT_TOKENS) setToken(res.data.TELEGRAM_BOT_TOKENS);
        if (res.data.TELEGRAM_CHAT_GROUPS && res.data.TELEGRAM_CHAT_GROUPS.length > 0) {
          setChatGroups(res.data.TELEGRAM_CHAT_GROUPS);
        } else if (res.data.TELEGRAM_CHAT_IDS && res.data.TELEGRAM_CHAT_IDS.length > 0) {
          setChatGroups(res.data.TELEGRAM_CHAT_IDS.map((cid, i) => ({
            id: `cg_${i+1}`,
            name: `Kênh ${i+1}`,
            chat_id: cid,
            purpose: 'ALL'
          })));
        }
      }
    }).catch(err => console.error("Failed to fetch bot config", err));

    // Fetch initial schedule settings
    getScheduleSettings().then((res) => {
      if (res.data) {
        if (res.data.full_pipeline_time) setFullPipelineTime(res.data.full_pipeline_time);
        if (res.data.top_k) setTopK(res.data.top_k);
        if (res.data.silent_train_all_day !== undefined) setSilentTrainAllDay(res.data.silent_train_all_day);
      }
    }).catch(err => console.error("Failed to fetch schedule config", err));

    // Fetch initial payout settings
    getPayoutSettings().then((res) => {
      if (res.data && Object.keys(res.data).length > 0) {
        setPayouts(prev => {
          const next = { ...prev };
          Object.keys(res.data).forEach(region => {
            if (next[region]) {
              next[region] = { ...next[region], ...res.data[region] };
            }
          });
          return next;
        });
      }
    }).catch(err => console.error("Failed to fetch payouts", err));

    // Connect WebSocket for Live Logs
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${protocol}//${window.location.host}/ws/logs`);
    ws.onmessage = (event) => {
      setLogs((prev) => {
        const newLogs = [...prev, event.data];
        if (newLogs.length > 500) return newLogs.slice(-500);
        return newLogs;
      });
    };
    return () => ws.close();
  }, []);

  useEffect(() => {
    if (logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [logs]);

  const handleAddChatGroup = (e) => {
    e.preventDefault();
    const cleanId = newGroupChatId.trim();
    if (!cleanId) return;
    
    // Check trùng chat_id
    if (chatGroups.some(g => g.chat_id === cleanId)) {
      alert("Chat ID này đã tồn tại trong danh sách!");
      return;
    }

    const defaultLabel = newGroupPurpose === 'TRADE' 
      ? 'Kênh Khuyến Nghị Số Trade' 
      : (newGroupPurpose === 'SYS_LOG' ? 'Kênh Nhật Ký Hệ Thống' : 'Kênh Đa Năng');

    const newGroup = {
      id: `cg_${Date.now()}`,
      name: newGroupName.trim() || defaultLabel,
      chat_id: cleanId,
      purpose: newGroupPurpose
    };

    setChatGroups([...chatGroups, newGroup]);
    setNewGroupName('');
    setNewGroupChatId('');
    setNewGroupPurpose('TRADE');
  };

  const handleRemoveChatGroup = (id) => {
    setChatGroups(chatGroups.filter(g => g.id !== id));
  };

  const maskChatId = (id) => {
    if (!id) return '';
    const s = String(id).trim();
    if (s.startsWith('-100') && s.length > 7) {
      return `${s.substring(0, 5)}***${s.substring(s.length - 3)}`;
    }
    if (s.length > 5) {
      return `${s.substring(0, 3)}***${s.substring(s.length - 2)}`;
    }
    return '***';
  };

  const handlePayoutChange = (field, val) => {
    setPayouts({
      ...payouts,
      [activeRegion]: {
        ...payouts[activeRegion],
        [field]: Number(val)
      }
    });
  };

  const onSaveBotConfig = async () => {
    try {
      await saveBotConfig({
        token,
        chat_ids: chatGroups.map(g => g.chat_id),
        chat_groups: chatGroups
      });
      alert("✅ Đã lưu cấu hình Bot và phân loại kênh Telegram thành công!");
    } catch (err) {
      alert("❌ Lỗi khi lưu cấu hình Bot: " + (err.response?.data?.message || err.message));
    }
  };

  const onTestConnection = async (target = 'ALL') => {
    try {
      const res = await testBotConnection(target);
      alert(res.data?.message || `✅ Đã gửi tin nhắn test thành công tới kênh ${target}!`);
    } catch (err) {
      alert(`❌ Lỗi khi gửi test tới kênh ${target}: ` + (err.response?.data?.message || err.message));
    }
  };

  const onSaveSystemSettings = async () => {
    try {
      await saveScheduleSettings({
        full_pipeline_time: fullPipelineTime,
        top_k: Number(topK),
        silent_train_all_day: silentTrainAllDay
      });
      await savePayoutSettings({ region: activeRegion, ...payouts[activeRegion] });
      alert(`Đã lưu cấu hình Hệ thống và Payout cho miền ${activeRegion}!`);
    } catch (err) {
      alert("Lỗi khi lưu cấu hình Hệ thống: " + (err.response?.data?.message || err.message));
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        {/* Telegram Config (Zero-Trust) */}
        <div className="bg-[#1a1a1f] p-6 rounded-xl border border-[#2e2e36] flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3 mb-6">
              <div className="p-2 bg-blue-500/10 rounded-lg">
                <ShieldAlert className="text-blue-400" size={20} />
              </div>
              <div>
                <h3 className="font-semibold">Telegram Bot (Zero-Trust)</h3>
                <p className="text-xs text-gray-400">Manage your secure notification bot and chat distribution lists.</p>
              </div>
            </div>
            
            <div className="space-y-4">
              {/* Token field */}
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block text-xs font-medium text-gray-400">Bot Token</label>
                  <span className="text-[10px] text-emerald-400 flex items-center gap-1 font-mono">
                    <CheckCircle2 size={11} /> Zero-Trust Log Shield
                  </span>
                </div>
                <div className="relative flex items-center">
                  <input 
                    type={showToken ? "text" : "password"} 
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                    placeholder="8653429803:AAGYnF3u7..."
                    className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg pl-3 pr-10 py-2 text-gray-200 focus:outline-none focus:border-purple-500 focus:ring-1 focus:ring-purple-500 transition-all font-mono text-sm"
                  />
                  <button 
                    type="button"
                    onClick={() => setShowToken(!showToken)}
                    className="absolute right-3 text-gray-400 hover:text-gray-200 transition-colors"
                    title={showToken ? "Ẩn Token" : "Hiện Token"}
                  >
                    {showToken ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
                <p className="text-[10px] text-gray-500 mt-1">
                  Token được bảo vệ bởi bộ lọc log Zero-Trust (tuyệt đối không in ra log file hay console).
                </p>
              </div>

              {/* Multi-Channel Distribution Manager */}
              <div className="border-t border-[#2e2e36] pt-4 space-y-3">
                <div className="flex items-center justify-between">
                  <label className="block text-xs font-semibold text-gray-300">
                    Kênh Phân Phối Tin Nhắn (Distribution Groups)
                  </label>
                  <span className="text-[10px] text-purple-400 font-mono">
                    {chatGroups.length} nhóm cấu hình
                  </span>
                </div>

                {/* Form thêm kênh mới */}
                <div className="bg-[#121214] border border-[#2e2e36] p-3 rounded-lg space-y-2">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <input 
                      type="text" 
                      placeholder="Tên nhóm (vd: Nhóm Số Trade VIP)" 
                      value={newGroupName}
                      onChange={(e) => setNewGroupName(e.target.value)}
                      className="bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1.5 text-xs text-gray-200 focus:outline-none focus:border-purple-500"
                    />
                    <input 
                      type="text" 
                      placeholder="Chat ID (vd: -1003923551986)" 
                      value={newGroupChatId}
                      onChange={(e) => setNewGroupChatId(e.target.value)}
                      className="bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1.5 text-xs text-gray-200 focus:outline-none focus:border-purple-500 font-mono"
                    />
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    {/* Purpose selection */}
                    <div className="flex items-center gap-1.5 text-xs">
                      <span className="text-[11px] text-gray-400">Mục đích:</span>
                      <button
                        type="button"
                        onClick={() => setNewGroupPurpose('TRADE')}
                        className={`px-2 py-0.5 rounded text-[11px] font-medium transition-all ${
                          newGroupPurpose === 'TRADE'
                            ? 'bg-purple-600 text-white shadow-sm ring-1 ring-purple-400 font-semibold'
                            : 'bg-[#1a1a1f] text-gray-400 hover:text-gray-200 border border-[#2e2e36]'
                        }`}
                      >
                        🎯 Số Trade (Khuyến nghị)
                      </button>
                      <button
                        type="button"
                        onClick={() => setNewGroupPurpose('SYS_LOG')}
                        className={`px-2 py-0.5 rounded text-[11px] font-medium transition-all ${
                          newGroupPurpose === 'SYS_LOG'
                            ? 'bg-blue-600 text-white shadow-sm ring-1 ring-blue-400 font-semibold'
                            : 'bg-[#1a1a1f] text-gray-400 hover:text-gray-200 border border-[#2e2e36]'
                        }`}
                      >
                        🛠️ Sys_log
                      </button>
                      <button
                        type="button"
                        onClick={() => setNewGroupPurpose('ALL')}
                        className={`px-2 py-0.5 rounded text-[11px] font-medium transition-all ${
                          newGroupPurpose === 'ALL'
                            ? 'bg-emerald-600 text-white shadow-sm ring-1 ring-emerald-400 font-semibold'
                            : 'bg-[#1a1a1f] text-gray-400 hover:text-gray-200 border border-[#2e2e36]'
                        }`}
                      >
                        🌐 Tất cả
                      </button>
                    </div>

                    <button 
                      onClick={handleAddChatGroup}
                      className="bg-purple-600 hover:bg-purple-700 px-3 py-1 rounded-md text-white text-xs font-medium transition-colors flex items-center gap-1"
                    >
                      <Plus size={14} /> Thêm nhóm
                    </button>
                  </div>
                </div>

                {/* Danh sách Groups đã cấu hình */}
                <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
                  {chatGroups.length === 0 ? (
                    <div className="text-center py-4 bg-[#121214] rounded-lg border border-[#2e2e36] text-xs text-gray-500 italic">
                      Chưa có kênh nào. Hãy thêm kênh Khuyến nghị Số Trade hoặc Sys_log.
                    </div>
                  ) : (
                    chatGroups.map((g) => {
                      const isTrade = g.purpose === 'TRADE';
                      const isSysLog = g.purpose === 'SYS_LOG';
                      return (
                        <div 
                          key={g.id || g.chat_id}
                          className="flex items-center justify-between bg-[#121214] border border-[#2e2e36] px-3 py-2 rounded-lg text-xs"
                        >
                          <div className="flex items-center gap-2 overflow-hidden">
                            <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                              isTrade 
                                ? 'bg-purple-500/10 text-purple-300 border border-purple-500/20' 
                                : (isSysLog 
                                    ? 'bg-blue-500/10 text-blue-300 border border-blue-500/20' 
                                    : 'bg-emerald-500/10 text-emerald-300 border border-emerald-500/20')
                            }`}>
                              {isTrade ? '🎯 Số Trade' : (isSysLog ? '🛠️ Sys_log' : '🌐 Tất cả')}
                            </span>
                            <span className="font-medium text-gray-200 truncate">{g.name}</span>
                            <span className="font-mono text-gray-400 text-[11px] bg-[#1a1a1f] px-1.5 py-0.5 rounded border border-[#2e2e36]">
                              {maskChatId(g.chat_id)}
                            </span>
                          </div>

                          <div className="flex items-center gap-1.5 ml-2">
                            <button 
                              onClick={() => onTestConnection(g.chat_id)}
                              title="Gửi test tới nhóm này"
                              className="p-1 hover:bg-[#1a1a1f] rounded text-gray-400 hover:text-purple-400 transition-colors"
                            >
                              <Send size={13} />
                            </button>
                            <button 
                              onClick={() => handleRemoveChatGroup(g.id)}
                              title="Xóa nhóm"
                              className="p-1 hover:bg-[#1a1a1f] rounded text-gray-400 hover:text-red-400 transition-colors"
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            </div>
          </div>

          <div className="space-y-2 mt-4 pt-4 border-t border-[#2e2e36]">
            <button 
              onClick={onSaveBotConfig}
              className="w-full bg-purple-600 hover:bg-purple-700 text-white py-2 rounded-lg font-medium transition-colors text-sm shadow-md flex items-center justify-center gap-2"
            >
              <CheckCircle2 size={16} /> Lưu Cấu Hình & Khởi Động Bot
            </button>
            <div className="grid grid-cols-3 gap-2">
              <button 
                onClick={() => onTestConnection('TRADE')}
                className="bg-[#25252b] hover:bg-[#2e2e36] text-purple-300 border border-purple-500/20 py-1.5 rounded-lg text-xs font-medium transition-colors"
              >
                🎯 Test Số Trade
              </button>
              <button 
                onClick={() => onTestConnection('SYS_LOG')}
                className="bg-[#25252b] hover:bg-[#2e2e36] text-blue-300 border border-blue-500/20 py-1.5 rounded-lg text-xs font-medium transition-colors"
              >
                🛠️ Test Sys_log
              </button>
              <button 
                onClick={() => onTestConnection('ALL')}
                className="bg-[#25252b] hover:bg-[#2e2e36] text-gray-200 border border-[#2e2e36] py-1.5 rounded-lg text-xs font-medium transition-colors"
              >
                🌐 Test Tất Cả
              </button>
            </div>
          </div>
        </div>

        {/* Global Settings & Payout parameters */}
        <div className="bg-[#1a1a1f] p-6 rounded-xl border border-[#2e2e36] flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3 mb-6">
              <div className="p-2 bg-purple-500/10 rounded-lg">
                <Clock className="text-purple-400" size={20} />
              </div>
              <div>
                <h3 className="font-semibold">System Settings & Payout</h3>
                <p className="text-xs text-gray-400">Configure daily scrapers, evolution timing and dynamic payout weights.</p>
              </div>
            </div>

            <div className="space-y-5">
              {/* Pipeline Trigger & Top K */}
              <div className="bg-[#121214] p-3 rounded-lg border border-[#2e2e36] space-y-3">
                <div className="flex justify-between items-center">
                  <span className="text-sm text-gray-300">Full Pipeline Execution Time</span>
                  <input 
                    type="time" 
                    value={fullPipelineTime} 
                    onChange={(e) => setFullPipelineTime(e.target.value)}
                    className="bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm font-semibold text-white" 
                  />
                </div>
                
                <div className="flex justify-between items-center border-t border-[#2e2e36] pt-3">
                  <div>
                    <span className="text-sm text-gray-300 block">Top K Incremental Update</span>
                    <span className="text-[10px] text-gray-500">Số model lõi được chọn để Warm Start hàng ngày</span>
                  </div>
                  <input 
                    type="number" 
                    min="1" max="10"
                    value={topK} 
                    onChange={(e) => setTopK(e.target.value)}
                    className="bg-[#1a1a1f] border border-[#2e2e36] w-16 rounded-md px-3 py-1 text-center focus:outline-none focus:border-purple-500 text-sm font-semibold text-white" 
                  />
                </div>

                <div className="flex justify-between items-center border-t border-[#2e2e36] pt-3">
                  <div>
                    <span className="text-sm text-gray-300 block">Silent Train All Day</span>
                    <span className="text-[10px] text-gray-500">Cho phép hệ thống ngầm tự cày cuốc 24/7 tìm AI mới</span>
                  </div>
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input 
                      type="checkbox" 
                      className="sr-only peer"
                      checked={silentTrainAllDay}
                      onChange={(e) => setSilentTrainAllDay(e.target.checked)}
                    />
                    <div className="w-11 h-6 bg-gray-700 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-purple-600"></div>
                  </label>
                </div>
              </div>

              {/* Dynamic Payout Config */}
              <div>
                <div className="flex justify-between items-center mb-3">
                  <span className="text-xs font-semibold text-gray-400 uppercase">Payout Parameters</span>
                  {/* Region Tabs */}
                  <div className="flex gap-1 bg-[#121214] p-1 rounded-lg border border-[#2e2e36]">
                    {['MB', 'MT', 'MN'].map(reg => (
                      <button 
                        key={reg}
                        onClick={() => setActiveRegion(reg)}
                        className={`px-2 py-0.5 rounded text-[10px] font-bold transition-all ${
                          activeRegion === reg ? 'bg-purple-600 text-white shadow-sm' : 'text-gray-400 hover:text-gray-200'
                        }`}
                      >
                        {reg}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="bg-[#121214] p-4 rounded-lg border border-[#2e2e36] grid grid-cols-2 gap-x-4 gap-y-3">
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Top 2 Cost</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].top2_cost}
                      onChange={(e) => handlePayoutChange('top2_cost', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Top 2 Payout</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].top2_payout}
                      onChange={(e) => handlePayoutChange('top2_payout', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Top 3 Cost</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].top3_cost}
                      onChange={(e) => handlePayoutChange('top3_cost', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Top 3 Payout</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].top3_payout}
                      onChange={(e) => handlePayoutChange('top3_payout', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Match 2 Cost</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].match2_cost}
                      onChange={(e) => handlePayoutChange('match2_cost', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Match 2 Payout</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].match2_payout}
                      onChange={(e) => handlePayoutChange('match2_payout', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Match 3 Cost</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].match3_cost}
                      onChange={(e) => handlePayoutChange('match3_cost', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Match 3 Payout</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].match3_payout}
                      onChange={(e) => handlePayoutChange('match3_payout', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Combo 2 Cost</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].combo2_cost}
                      onChange={(e) => handlePayoutChange('combo2_cost', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Combo 2 Payout</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].combo2_payout}
                      onChange={(e) => handlePayoutChange('combo2_payout', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Combo 3 Cost</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].combo3_cost}
                      onChange={(e) => handlePayoutChange('combo3_cost', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Combo 3 Payout</label>
                    <input 
                      type="number" 
                      value={payouts[activeRegion].combo3_payout}
                      onChange={(e) => handlePayoutChange('combo3_payout', e.target.value)}
                      className="w-full bg-[#1a1a1f] border border-[#2e2e36] rounded-md px-3 py-1 text-right focus:outline-none focus:border-purple-500 text-sm"
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>

          <button 
            onClick={onSaveSystemSettings}
            className="w-full mt-6 bg-[#25252b] hover:bg-[#2e2e36] border border-[#2e2e36] text-gray-200 py-2 rounded-lg font-medium transition-colors text-sm"
          >
            Save System Settings & Payout Weights
          </button>
        </div>
      </div>

      {/* Live Terminal Logs */}
      <div className="bg-[#0c0c0e] rounded-xl border border-[#2e2e36] overflow-hidden flex flex-col h-80">
        <div className="bg-[#1a1a1f] px-4 py-2 border-b border-[#2e2e36] flex items-center gap-2">
          <Terminal size={14} className="text-gray-400" />
          <span className="text-xs text-gray-400 font-mono">Live Logs (WebSocket)</span>
          <div className="ml-auto flex gap-1.5">
            <div className="w-2.5 h-2.5 rounded-full bg-red-500/80"></div>
            <div className="w-2.5 h-2.5 rounded-full bg-yellow-500/80"></div>
            <div className="w-2.5 h-2.5 rounded-full bg-green-500/80"></div>
          </div>
        </div>
        <div className="p-4 font-mono text-xs text-gray-300 space-y-1.5 overflow-auto">
          {logs.length === 0 ? (
            <div className="animate-pulse text-gray-500">Waiting for logs stream...</div>
          ) : (
            logs.map((log, idx) => {
              // Basic color coding logic for logs
              let colorClass = "text-gray-300";
              if (log.includes("INFO:")) colorClass = "text-blue-300";
              if (log.includes("SUCCESS:") || log.includes("✅")) colorClass = "text-green-400";
              if (log.includes("WARNING:") || log.includes("⏰")) colorClass = "text-yellow-400";
              if (log.includes("ERROR:") || log.includes("Lỗi") || log.includes("🛑")) colorClass = "text-red-400";
              
              return (
                <div key={idx} className={colorClass}>
                  {log}
                </div>
              );
            })
          )}
          <div ref={logsEndRef} />
        </div>
      </div>
    </div>
  );
}
