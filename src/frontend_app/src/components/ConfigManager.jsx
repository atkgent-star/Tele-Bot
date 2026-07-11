import React, { useState, useEffect, useRef } from 'react';
import { ShieldAlert, Terminal, Clock, DollarSign, Plus, X } from 'lucide-react';
import { saveBotConfig, saveCronSchedule, getScheduleSettings, saveScheduleSettings, getPayoutSettings, savePayoutSettings, getBotConfig, testBotConnection } from '../services/api';

export default function ConfigManager() {
  const [token, setToken] = useState('123456789:ABCDEF****************************');
  const [chatIds, setChatIds] = useState(['-100123456789', '-100987654321']);
  const [newChatId, setNewChatId] = useState('');
  
  // Full Pipeline & Miner Settings
  const [fullPipelineTime, setFullPipelineTime] = useState('19:55');
  const [topK, setTopK] = useState(3);
  const [silentTrainAllDay, setSilentTrainAllDay] = useState(false);
  // Payout Config State
  const [activeRegion, setActiveRegion] = useState('MB');
  const [payouts, setPayouts] = useState({
    MB: { top2_cost: 1, top2_payout: 80, top3_cost: 1, top3_payout: 400, match2_cost: 27, match2_payout: 80, match3_cost: 23, match3_payout: 400, combo2_cost: 1, combo2_payout: 15, combo3_cost: 1, combo3_payout: 50 },
    MT: { top2_cost: 1, top2_payout: 80, top3_cost: 1, top3_payout: 400, match2_cost: 18, match2_payout: 80, match3_cost: 17, match3_payout: 400, combo2_cost: 1, combo2_payout: 15, combo3_cost: 1, combo3_payout: 50 },
    MN: { top2_cost: 1, top2_payout: 80, top3_cost: 1, top3_payout: 400, match2_cost: 18, match2_payout: 80, match3_cost: 17, match3_payout: 400, combo2_cost: 1, combo2_payout: 15, combo3_cost: 1, combo3_payout: 50 },
  });

  const [logs, setLogs] = useState([]);
  const logsEndRef = useRef(null);

  useEffect(() => {
    // Fetch initial bot config
    getBotConfig().then((res) => {
      if (res.data) {
        if (res.data.TELEGRAM_BOT_TOKENS) setToken(res.data.TELEGRAM_BOT_TOKENS);
        if (res.data.TELEGRAM_CHAT_IDS) setChatIds(res.data.TELEGRAM_CHAT_IDS);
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

  const handleAddChatId = (e) => {
    e.preventDefault();
    if (newChatId.trim() && !chatIds.includes(newChatId.trim())) {
      setChatIds([...chatIds, newChatId.trim()]);
      setNewChatId('');
    }
  };

  const handleRemoveChatId = (id) => {
    setChatIds(chatIds.filter(item => item !== id));
  };

  const maskChatId = (id) => {
    if (id.length > 4) {
      return id.substring(0, id.length - 3).replace(/./g, '*') + id.substring(id.length - 3);
    }
    return id;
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
      await saveBotConfig({ token, chat_ids: chatIds });
      alert("Đã lưu cấu hình Bot và khởi động lại luồng Telegram!");
    } catch (err) {
      alert("Lỗi khi lưu cấu hình Bot: " + (err.response?.data?.message || err.message));
    }
  };

  const onTestConnection = async () => {
    try {
      await testBotConnection();
      alert("Đã gửi tin nhắn test thành công tới Telegram!");
    } catch (err) {
      alert("Lỗi khi gửi test: " + (err.response?.data?.message || err.message));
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
                <label className="block text-xs font-medium text-gray-400 mb-1">Bot Token</label>
                <input 
                  type="password" 
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-4 py-2 text-gray-200 focus:outline-none focus:border-purple-500 focus:ring-1 focus:ring-purple-500 transition-all font-mono text-sm"
                />
              </div>

              {/* Chat IDs manager */}
              <div>
                <label className="block text-xs font-medium text-gray-400 mb-1">Broadcast Chat IDs</label>
                <div className="flex gap-2 mb-2">
                  <input 
                    type="text" 
                    placeholder="Enter Chat ID (e.g. -1001234)" 
                    value={newChatId}
                    onChange={(e) => setNewChatId(e.target.value)}
                    className="flex-1 bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-purple-500 font-mono"
                  />
                  <button 
                    onClick={handleAddChatId}
                    className="bg-purple-600 hover:bg-purple-700 p-2 rounded-lg text-white transition-colors"
                  >
                    <Plus size={16} />
                  </button>
                </div>
                
                {/* Chat ID tags list */}
                <div className="flex flex-wrap gap-1.5 max-h-24 overflow-y-auto bg-[#121214] border border-[#2e2e36] p-2 rounded-lg">
                  {chatIds.length === 0 ? (
                    <span className="text-xs text-gray-500 italic">No chat IDs added. Click plus to add.</span>
                  ) : (
                    chatIds.map(id => (
                      <span key={id} className="inline-flex items-center gap-1 bg-purple-500/10 text-purple-300 font-mono text-xs px-2 py-1 rounded border border-purple-500/20">
                        {maskChatId(id)}
                        <button onClick={() => handleRemoveChatId(id)} className="text-purple-400 hover:text-red-400 transition-colors">
                          <X size={12} />
                        </button>
                      </span>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>

          <div className="flex gap-3 mt-6">
            <button 
              onClick={onSaveBotConfig}
              className="flex-1 bg-purple-600 hover:bg-purple-700 text-white py-2 rounded-lg font-medium transition-colors text-sm"
            >
              Save & Restart Polling
            </button>
            <button 
              onClick={onTestConnection}
              className="flex-1 bg-[#25252b] hover:bg-[#2e2e36] text-gray-200 py-2 rounded-lg font-medium transition-colors text-sm"
            >
              Test Connection (Broadcast)
            </button>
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
