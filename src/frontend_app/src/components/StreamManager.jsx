import { useState, useEffect } from 'react';
import { Play, Square, Settings2, Database, Brain, Send, CheckSquare, XSquare } from 'lucide-react';
import { triggerScrape, triggerTrain, triggerInference, getPipelineStatus, stopPipeline, getAutoTrainConfig, saveAutoTrainConfig } from '../services/api';

const initialStreams = [
  // M1
  { id: 'm1_match2',  name: 'M1 Thống Kê (Match 2)',     status: 'idle', payout: 'All' },
  { id: 'm1_match3',  name: 'M1 Thống Kê (Match 3)',     status: 'idle', payout: 'All' },
  { id: 'm1_top2',    name: 'M1 Thống Kê (Top 2)',       status: 'idle', payout: 'All' },
  { id: 'm1_top3',    name: 'M1 Thống Kê (Top 3)',       status: 'idle', payout: 'All' },
  { id: 'm1_combo2',  name: 'M1 Thống Kê (Combo 2)',     status: 'idle', payout: 'All' },
  { id: 'm1_combo3',  name: 'M1 Thống Kê (Combo 3)',     status: 'idle', payout: 'All' },
  // M2
  { id: 'm2_match2',  name: 'M2 VLTK Cá nhân (Match 2)', status: 'idle', payout: 'All' },
  { id: 'm2_match3',  name: 'M2 VLTK Cá nhân (Match 3)', status: 'idle', payout: 'All' },
  { id: 'm2_top2',    name: 'M2 VLTK Cá nhân (Top 2)',   status: 'idle', payout: 'All' },
  { id: 'm2_top3',    name: 'M2 VLTK Cá nhân (Top 3)',   status: 'idle', payout: 'All' },
  { id: 'm2_combo2',  name: 'M2 VLTK Cá nhân (Combo 2)', status: 'idle', payout: 'All' },
  { id: 'm2_combo3',  name: 'M2 VLTK Cá nhân (Combo 3)', status: 'idle', payout: 'All' },
  // M3
  { id: 'm3_match2',  name: 'M3 Autoregressive (Match 2)', status: 'idle', payout: 'All' },
  { id: 'm3_match3',  name: 'M3 Autoregressive (Match 3)', status: 'idle', payout: 'All' },
  { id: 'm3_top2',    name: 'M3 Autoregressive (Top 2)',   status: 'idle', payout: 'All' },
  { id: 'm3_top3',    name: 'M3 Autoregressive (Top 3)',   status: 'idle', payout: 'All' },
  { id: 'm3_combo2',  name: 'M3 Autoregressive (Combo 2)', status: 'idle', payout: 'All' },
  { id: 'm3_combo3',  name: 'M3 Autoregressive (Combo 3)', status: 'idle', payout: 'All' },
  // Meta
  { id: 'm8_consensus', name: 'M8 Consensus (Consensus Router)', status: 'idle', payout: 'All' },
  { id: 'a_allocator', name: 'A_Allocator (Kelly)',      status: 'idle', payout: 'All' },
  { id: 'vip_ensemble',name: 'VIP Ensemble V2',          status: 'idle', payout: 'All' },
];

export default function StreamManager() {
  const [streams, setStreams] = useState(initialStreams);

  // Task states
  const [scrapeDays, setScrapeDays] = useState(90);
  const [scrapeRegion, setScrapeRegion] = useState('ALL');
  const [smartMode, setSmartMode] = useState(true);
  

  const [mlTrials] = useState(300);
  const [holdoutRatio] = useState(15);
  
  const [startHour, setStartHour] = useState(3);
  const [endHour, setEndHour] = useState(7);
  const [autoTrainStreams, setAutoTrainStreams] = useState([]);

  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const res = await getPipelineStatus();
        const activeMap = res.data.active_trainers || {};
        
        setStreams(prevStreams => 
          prevStreams.map(s => ({
            ...s,
            status: activeMap[s.id] === 'running' ? 'running' : 'idle'
          }))
        );
      } catch (err) {
        console.error("Error fetching pipeline status:", err);
      }
    };

    fetchStatus();
    const interval = setInterval(fetchStatus, 3000);

    const fetchAutoTrainConfig = async () => {
      try {
        const res = await getAutoTrainConfig();
        if (res.data) {
          const full = res.data.full_train || {};
          setStartHour(full.start_hour ?? res.data.start_hour ?? 3);
          setEndHour(full.end_hour ?? res.data.end_hour ?? 7);
          setAutoTrainStreams(res.data.models || []);
        }
      } catch(err) {
        console.error("Error fetching autotrain config:", err);
      }
    };
    fetchAutoTrainConfig();

    return () => clearInterval(interval);
  }, []);

  const handleTriggerScraping = async (e) => {
    e.preventDefault();
    try {
      const res = await triggerScrape({ days: scrapeDays, region: scrapeRegion, smart_mode: smartMode });
      alert(res.data.message || `Đã kích hoạt cào số (Scraper) cho miền [${scrapeRegion}]`);
    } catch (err) {
      alert("Lỗi khi cào số: " + (err.response?.data?.message || err.message));
    }
  };


  const handleSaveAutoTrainConfig = async () => {
    try {
      const existing = await getAutoTrainConfig().then(r => r.data).catch(() => ({}));
      const res = await saveAutoTrainConfig({
        ...existing,
        full_train: {
          ...(existing.full_train || {}),
          start_hour: startHour,
          end_hour: endHour,
        },
        models: autoTrainStreams
      });
      alert(res.data.message || 'Đã lưu cấu hình Auto Train Scheduler');
    } catch(err) {
      alert("Lỗi khi lưu: " + (err.response?.data?.message || err.message));
    }
  };

  const handleToggleAutoTrainStream = (streamId) => {
    if (autoTrainStreams.includes(streamId)) {
      setAutoTrainStreams(autoTrainStreams.filter(id => id !== streamId));
    } else {
      setAutoTrainStreams([...autoTrainStreams, streamId]);
    }
  };

  const handleTriggerInferenceDaily = async () => {
    try {
      const res = await triggerInference();
      alert(res.data.message || 'Đã kích hoạt chạy Inference dự đoán kết quả và Broadcast tín hiệu lên Telegram!');
    } catch (err) {
      alert("Lỗi khi kích hoạt Inference: " + (err.response?.data?.detail || err.message));
    }
  };

  const handleStopPipeline = async () => {
    try {
      const res = await stopPipeline();
      alert(res.data.message || 'Đã gửi lệnh dừng Pipeline thành công!');
      // Gọi API refresh status ngay
      const statusRes = await getPipelineStatus();
      const activeMap = statusRes.data.active_trainers || {};
      setStreams(prevStreams => prevStreams.map(s => ({...s, status: activeMap[s.id] === 'running' ? 'running' : 'idle'})));
    } catch (err) {
      alert("Lỗi khi dừng Pipeline: " + (err.response?.data?.message || err.message));
    }
  };


  const handleTrainSingle = async (streamId) => {
    try {
      const res = await triggerTrain({ stream: streamId, optuna_loops: mlTrials, holdout_ratio: holdoutRatio / 100 });
      alert(res.data.message || `Đã kích hoạt huấn luyện cho luồng [${streamId}]`);
    } catch (err) {
      alert("Lỗi khi gọi huấn luyện: " + (err.response?.data?.message || err.message));
    }
  };

  return (
    <div className="space-y-6">
      
      {/* Task Runner & Control Board */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        
        {/* Scraper Control Box */}
        <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 text-blue-400 font-semibold mb-4">
              <Database size={18} />
              <span>Scrape Engine Control</span>
            </div>
            <div className="space-y-3">
              <div>
                <label className="block text-xs text-gray-400 mb-1">Time Horizon (Days)</label>
                <input 
                  type="number" 
                  value={scrapeDays}
                  onChange={(e) => setScrapeDays(Number(e.target.value))}
                  className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-purple-500"
                />
              </div>
              <div>
                <label className="block text-xs text-gray-400 mb-1">Target Region</label>
                <select 
                  value={scrapeRegion}
                  onChange={(e) => setScrapeRegion(e.target.value)}
                  className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-purple-500"
                >
                  <option value="ALL">ALL Regions (MB, MT, MN)</option>
                  <option value="MB">Miền Bắc (MB)</option>
                  <option value="MT">Miền Trung (MT)</option>
                  <option value="MN">Miền Nam (MN)</option>
                </select>
              </div>
              <div className="flex items-center gap-2 mt-3 pt-2 border-t border-[#2e2e36]/60">
                <input 
                  type="checkbox" 
                  id="smart-mode-toggle" 
                  checked={smartMode}
                  onChange={(e) => setSmartMode(e.target.checked)}
                  className="rounded text-green-500 w-3.5 h-3.5 bg-[#121214] border-[#2e2e36] focus:ring-0 cursor-pointer" 
                />
                <label htmlFor="smart-mode-toggle" className="text-xs text-gray-300 cursor-pointer select-none">
                  Incremental Mode <span className="text-green-400 font-medium">(chỉ cào ngày thiếu)</span>
                </label>
              </div>
            </div>
          </div>
          <button 
            onClick={handleTriggerScraping}
            className="w-full mt-4 bg-blue-600 hover:bg-blue-700 text-white py-2 rounded-lg font-medium text-sm transition-colors"
          >
            Kích Hoạt Cào Số (Bulk Scrape)
          </button>
        </div>

        {/* Auto Train Scheduler */}
        <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 text-yellow-400 font-semibold mb-3">
              <Brain size={18} />
              <span>Auto Train Scheduler</span>
            </div>
            <div className="space-y-3">
              <div>
                <div className="flex justify-between items-center mb-1">
                  <label className="block text-xs text-gray-400">Select Models (Chạy ngầm)</label>
                  <div className="flex gap-2">
                    <button onClick={() => setAutoTrainStreams(streams.map(s => s.id))} className="text-xs text-blue-400 hover:text-blue-300 flex items-center gap-1" title="Chọn tất cả">
                      <CheckSquare size={12} /> ALL
                    </button>
                    <button onClick={() => setAutoTrainStreams([])} className="text-xs text-gray-400 hover:text-gray-300 flex items-center gap-1" title="Bỏ chọn tất cả">
                      <XSquare size={12} /> NONE
                    </button>
                  </div>
                </div>
                <div className="h-28 overflow-y-auto border border-[#2e2e36] rounded-lg p-2 space-y-1.5 bg-[#121214] scrollbar-thin scrollbar-thumb-purple-600">
                  {streams.map(s => (
                    <label key={s.id} className="flex items-center gap-2 text-xs text-gray-300 cursor-pointer hover:text-white transition-colors">
                      <input 
                        type="checkbox" 
                        checked={autoTrainStreams.includes(s.id)}
                        onChange={() => handleToggleAutoTrainStream(s.id)}
                        className="rounded border-[#2e2e36] text-purple-600 focus:ring-purple-500 bg-[#121214] w-3.5 h-3.5"
                      />
                      <span>{s.name}</span>
                    </label>
                  ))}
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs text-gray-400 mb-1">Start Hour (0-23)</label>
                  <input 
                    type="number" 
                    min="0" max="23"
                    value={startHour}
                    onChange={(e) => setStartHour(Number(e.target.value))}
                    className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-purple-500"
                  />
                </div>
                <div>
                  <label className="block text-xs text-gray-400 mb-1">End Hour (0-23)</label>
                  <input 
                    type="number" 
                    min="0" max="23"
                    value={endHour}
                    onChange={(e) => setEndHour(Number(e.target.value))}
                    className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-1.5 text-sm text-gray-200 focus:outline-none focus:border-purple-500"
                  />
                </div>
              </div>
            </div>
          </div>
          <div className="mt-4 flex gap-2">
            <button 
              onClick={handleSaveAutoTrainConfig}
              className="flex-1 bg-yellow-600 hover:bg-yellow-700 text-white py-2 rounded-lg font-medium text-sm transition-colors"
            >
              Lưu Cấu Hình Auto Train
            </button>
            <button 
              onClick={handleStopPipeline}
              className="px-4 bg-red-600 hover:bg-red-700 text-white py-2 rounded-lg font-medium text-sm transition-colors flex items-center gap-1"
            >
              <Square size={14} fill="currentColor" /> Stop
            </button>
          </div>
        </div>

        {/* Inference & Telegram Broadcast Control */}
        <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 text-green-400 font-semibold mb-4">
              <Send size={18} />
              <span>Inference & Telegram Broadcast</span>
            </div>
            <p className="text-xs text-gray-400 leading-relaxed mb-4">
              Chạy dự đoán trực tiếp (Inference) dựa trên các Champion Models mới nhất vừa được thăng hạng từ Holdout. 
              Sau khi chạy xong, kết quả dự đoán sẽ tự động được lưu vào database và bắn trực tiếp lên các kênh Telegram Chat IDs đã đăng ký ở phần cài đặt.
            </p>
          </div>
          <button 
            onClick={handleTriggerInferenceDaily}
            className="w-full bg-green-600 hover:bg-green-700 text-white py-3 rounded-lg font-semibold text-sm transition-colors flex items-center justify-center gap-2 shadow-lg shadow-green-500/10"
          >
            <Send size={16} /> Chạy Dự Đoán & Gửi Số (Inference)
          </button>
        </div>

      </div>

      {/* Streams list */}
      <div>
        <div className="flex justify-between items-center mb-4">
          <div>
            <h3 className="text-lg font-semibold">Active Stream Telemetry</h3>
            <p className="text-xs text-gray-400">Real-time status of pipeline tasks.</p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {streams.map(stream => (
            <div key={stream.id} className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex flex-col gap-4">
              <div className="flex justify-between items-start">
                <div>
                  <span className="text-xs font-mono text-purple-400 bg-purple-500/10 px-2 py-1 rounded">{stream.id}</span>
                  <h3 className="font-semibold mt-2">{stream.name}</h3>
                </div>
                <StatusBadge status={stream.status} />
              </div>
              
              <div className="text-sm text-gray-400">
                Payout Config: <span className="text-gray-200">{stream.payout}</span>
              </div>

              <div className="mt-auto pt-4 border-t border-[#2e2e36] flex justify-end gap-2">
                <button className="p-2 hover:bg-[#25252b] rounded-lg text-gray-400 transition-colors" title="Settings">
                  <Settings2 size={18} />
                </button>
                {stream.status === 'running' ? (
                  <button onClick={handleStopPipeline} className="p-2 hover:bg-red-500/20 text-red-400 rounded-lg transition-colors" title="Stop">
                    <Square size={18} />
                  </button>
                ) : (
                  <button onClick={() => handleTrainSingle(stream.id)} className="p-2 hover:bg-green-500/20 text-green-400 rounded-lg transition-colors" title="Start">
                    <Play size={18} />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function StatusBadge({ status }) {
  const styles = {
    running: 'bg-green-500/10 text-green-400 border-green-500/20',
    idle: 'bg-gray-500/10 text-gray-400 border-gray-500/20',
    failed: 'bg-red-500/10 text-red-400 border-red-500/20'
  };
  
  return (
    <span className={`text-[10px] uppercase font-bold px-2 py-1 rounded-full border ${styles[status]}`}>
      {status}
    </span>
  );
}
