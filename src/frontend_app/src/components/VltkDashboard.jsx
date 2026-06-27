import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { Sparkles, Activity, ShieldAlert, CheckCircle2, History } from 'lucide-react';

const VltkDashboard = () => {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetchSignals();
  }, []);

  async function fetchSignals() {
    try {
      setLoading(true);
      const res = await axios.get('/api/vltk/signals');
      if (res.data.success) {
        setData(res.data);
      } else {
        setError(res.data.message);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const getEngineColor = (action) => {
    if (action === 'BET') return 'from-emerald-500/20 to-teal-500/20 border-emerald-500/50 text-emerald-400';
    if (action === 'OBSERVE') return 'from-orange-500/20 to-amber-500/20 border-orange-500/50 text-orange-400';
    return 'from-gray-600/20 to-gray-500/20 border-gray-600/50 text-gray-400';
  };

  const getEngineIcon = (action) => {
    if (action === 'BET') return <CheckCircle2 className="text-emerald-400" size={24} />;
    if (action === 'OBSERVE') return <ShieldAlert className="text-orange-400" size={24} />;
    return <Activity className="text-gray-400" size={24} />;
  };

  if (loading) return (
    <div className="flex items-center justify-center h-64 text-purple-400">
      <Sparkles className="animate-spin mr-3" size={24} /> Đang thỉnh quẻ từ Meta-Learner...
    </div>
  );

  if (error) return (
    <div className="p-4 bg-red-500/10 border border-red-500/50 rounded-xl text-red-400">
      <p>Lỗi kết nối: {error}</p>
    </div>
  );

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header Seed */}
      <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-2xl p-6 relative overflow-hidden group">
        <div className="absolute top-0 right-0 w-64 h-64 bg-purple-500/5 rounded-full blur-3xl -translate-y-1/2 translate-x-1/2 group-hover:bg-purple-500/10 transition-all duration-700"></div>
        <div className="flex justify-between items-center relative z-10">
          <div>
            <h2 className="text-2xl font-bold bg-gradient-to-r from-purple-400 to-fuchsia-400 bg-clip-text text-transparent flex items-center gap-2">
              <Sparkles size={24} className="text-purple-400" />
              Tín Hiệu VLTK Meta-Learner
            </h2>
            <p className="text-gray-400 mt-2 flex items-center gap-2">
              <History size={16} /> 
              Hạt giống (Seed): Giải ĐB ngày <strong>{data?.seed_date}</strong> là <span className="px-2 py-1 bg-[#25252b] rounded-md text-gray-200 font-mono text-lg tracking-widest">{data?.seed_special}</span>
            </p>
          </div>
          <button 
            onClick={fetchSignals}
            className="px-4 py-2 bg-[#25252b] hover:bg-[#2e2e36] border border-[#3e3e46] rounded-lg transition-colors flex items-center gap-2"
          >
            <Activity size={16} /> Làm mới
          </button>
        </div>
      </div>

      {/* Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {data?.data?.map((item, idx) => (
          <div 
            key={idx} 
            className={`bg-gradient-to-br ${getEngineColor(item.action)} border rounded-2xl p-6 relative overflow-hidden transform transition-all duration-300 hover:scale-[1.02] hover:shadow-xl backdrop-blur-sm`}
          >
            <div className="flex justify-between items-start mb-4">
              <div>
                <h3 className="text-xl font-bold font-mono tracking-tight">{item.engine}</h3>
                <span className="text-sm opacity-80 uppercase tracking-wider">{item.variant}</span>
              </div>
              <div className="p-2 bg-black/20 rounded-full backdrop-blur-md">
                {getEngineIcon(item.action)}
              </div>
            </div>

            <div className="mb-6">
              <p className="text-sm opacity-80 mb-2">Bộ số dự báo:</p>
              <div className="flex flex-wrap gap-2">
                {(() => {
                  let numsArray = [];
                  let isDict = false;
                  if (Array.isArray(item.signals)) {
                    numsArray = item.signals;
                  } else if (typeof item.signals === 'object' && item.signals !== null) {
                    numsArray = Object.keys(item.signals);
                    isDict = true;
                  } else if (item.signals) {
                    numsArray = String(item.signals).split(',');
                  } else {
                    numsArray = ['Chưa có số'];
                  }
                  
                  return numsArray.map((num, i) => {
                    const cleanNum = num.trim && typeof num === 'string' ? num.trim() : num;
                    const tooltip = isDict ? JSON.stringify(item.signals[num]).replace(/[{}"']/g, ' ') : '';
                    return (
                      <span 
                        key={i} 
                        title={tooltip}
                        className="px-3 py-1 bg-black/30 rounded-lg font-mono font-bold text-lg shadow-inner cursor-help hover:bg-black/50 transition-colors"
                      >
                        {cleanNum}
                      </span>
                    );
                  });
                })()}
              </div>
            </div>

            <div className="mt-auto border-t border-white/10 pt-4 flex justify-between items-center">
              <div>
                <p className="text-xs opacity-80">Độ tín nhiệm AI</p>
                <p className="text-2xl font-black">{item.confidence}%</p>
              </div>
              <div className={`px-4 py-2 rounded-xl font-bold tracking-widest text-sm ${
                item.action === 'BET' ? 'bg-emerald-500 text-white shadow-[0_0_15px_rgba(16,185,129,0.5)]' :
                item.action === 'OBSERVE' ? 'bg-orange-500 text-white' : 'bg-gray-600 text-gray-300'
              }`}>
                {item.action}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default VltkDashboard;
