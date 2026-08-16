import React, { useState, useEffect } from 'react';
import { Sparkles, Activity, ShieldAlert, CheckCircle2, History, Layers, ArrowLeft, ArrowRight, Compass } from 'lucide-react';
import { getVltkSignals } from '../services/api';

const ENGINE_METADATA = {
  NUM: {
    title: 'Thần Số Học',
    subtitle: 'Numerology Feedback Engine',
    icon: '🔮',
    color: 'from-amber-500/10 via-[#1e1b24] to-amber-950/20 border-amber-500/30 text-amber-400',
    badgeColor: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
    desc: 'Rút gọn 5 chữ số thành Core Number đại diện'
  },
  WX: {
    title: 'Ngũ Hành Âm Dương',
    subtitle: 'Wu Xing Balance Engine',
    icon: '☯️',
    color: 'from-emerald-500/10 via-[#1b241e] to-emerald-950/20 border-emerald-500/30 text-emerald-400',
    badgeColor: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
    desc: 'Cân bằng trường khí Phản Chiếu Âm Dương và Hành chiếm ưu thế'
  },
  LS: {
    title: 'Ma Trận Lạc Thư',
    subtitle: 'Luo Shu 3x3 Magic Square',
    icon: '🧩',
    color: 'from-blue-500/10 via-[#1b1f24] to-blue-950/20 border-blue-500/30 text-blue-400',
    badgeColor: 'bg-blue-500/20 text-blue-300 border-blue-500/40',
    desc: 'Ma phương 3x3 đối xung và ghép cung năng lượng'
  },
  MH: {
    title: 'Mai Hoa Dịch Số',
    subtitle: 'Mei Hua Yi Shu Engine',
    icon: '🌸',
    color: 'from-fuchsia-500/10 via-[#241b23] to-fuchsia-950/20 border-fuchsia-500/30 text-fuchsia-400',
    badgeColor: 'bg-fuchsia-500/20 text-fuchsia-300 border-fuchsia-500/40',
    desc: 'Trích xuất Quái Thượng / Quái Hạ Tiên Thiên & Hậu Thiên'
  },
  IC: {
    title: 'Kinh Dịch 6 Hào',
    subtitle: 'I Ching Hexagram Engine',
    icon: '📜',
    color: 'from-purple-500/10 via-[#201b24] to-purple-950/20 border-purple-500/30 text-purple-400',
    badgeColor: 'bg-purple-500/20 text-purple-300 border-purple-500/40',
    desc: 'Biến hào Lục Hào và cấu trúc dư khí 64 quẻ'
  }
};

const getTooltipExplanation = (rawVal) => {
  if (!rawVal) return 'Tín hiệu sinh từ mô hình';
  let str = typeof rawVal === 'object' ? JSON.stringify(rawVal) : String(rawVal);
  str = str.replace(/[{}"'\s]/g, '').replace(/^s:/, '');
  
  const dict = {
    'Core_Num': 'Số Đại Diện Nhóm Thần Số Học (Core Number)',
    'Thuong_Que': 'Quái Thượng Tiên Thiên (Mai Hoa Dịch Số)',
    'Ha_Que': 'Quái Hạ Hậu Thiên (Mai Hoa Dịch Số)',
    'Ghep_Que': 'Ghép Thượng/Hạ Quái',
    'Ghep_Que_Lon': 'Ghép Quái Nghịch Đảo',
    'Bong_Duong': 'Phản Chiếu Âm Dương Tương Sinh (Ngũ Hành)',
    'Bong_Duong_Lon': 'Phản Chiếu Âm Dương Bậc Cao',
    'Bong_Dominant': 'Hành Chiếm Ưu Thế (Dư Khí)',
    'Lien_Ke': 'Cung Liền Kề Ma Phương Lạc Thư',
    'Lien_Ke_Lon': 'Cung Liền Kề Mở Rộng',
    'Dau_Cuoi': 'Cung Đầu Cuối Trục Lạc Thư',
    'Ghep_Tam': 'Ghép Cung Tâm Ma Trận',
    'Ghep_Tam_Lon': 'Ghép Cung Tâm Mở Rộng',
    'Que_Chinh': 'Quẻ Chính 6 Hào (Kinh Dịch)',
    'So_Lon_Chinh': 'Số Lớn Quẻ Chính',
    'Bong_Mo': 'Hào Biến & Vùng Mở Rộng',
    'So_Lon_Bong': 'Số Lớn Vùng Mở Rộng'
  };
  return dict[str] || `Cơ sở phân tích: ${str}`;
};

export default function VltkDashboard() {
  const [data, setData] = useState(null);
  const [dateStr, setDateStr] = useState(new Date().toISOString().split('T')[0]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetchSignals(dateStr);
  }, [dateStr]);

  async function fetchSignals(targetDate) {
    try {
      setLoading(true);
      setError(null);
      const res = await getVltkSignals(targetDate || dateStr);
      if (res.data && res.data.success) {
        setData(res.data);
      } else {
        setError(res.data?.message || 'Không thể tải tín hiệu VLTK');
      }
    } catch (err) {
      setError(err.response?.data?.message || err.message);
    } finally {
      setLoading(false);
    }
  }

  const shiftDate = (days) => {
    const current = new Date(dateStr);
    current.setDate(current.getDate() + days);
    setDateStr(current.toISOString().split('T')[0]);
  };

  const getActionBadge = (action) => {
    if (action === 'BET') {
      return (
        <span className="inline-flex items-center gap-1.5 px-3 py-1 bg-emerald-500/20 border border-emerald-500/40 text-emerald-400 font-bold rounded-lg text-xs tracking-wider shadow-sm">
          <CheckCircle2 size={14} /> KHUYẾN NGHỊ PHÂN BỔ
        </span>
      );
    }
    if (action === 'OBSERVE') {
      return (
        <span className="inline-flex items-center gap-1.5 px-3 py-1 bg-amber-500/20 border border-amber-500/40 text-amber-400 font-bold rounded-lg text-xs tracking-wider">
          <ShieldAlert size={14} /> QUAN SÁT THẬN TRỌNG
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1.5 px-3 py-1 bg-gray-500/20 border border-gray-500/40 text-gray-400 font-bold rounded-lg text-xs tracking-wider">
        <Activity size={14} /> TẠM BỎ QUA
      </span>
    );
  };

  if (loading) return (
    <div className="flex flex-col items-center justify-center h-64 text-purple-400 space-y-3">
      <Sparkles className="animate-spin text-purple-400" size={32} />
      <span className="text-sm font-semibold">Đang trích xuất tín hiệu từ VLTK Meta-Learner...</span>
    </div>
  );

  if (error) return (
    <div className="p-5 bg-red-500/10 border border-red-500/40 rounded-xl text-red-400 space-y-2">
      <div className="font-bold flex items-center gap-2">
        <ShieldAlert size={18} /> Lỗi Tải Tín Hiệu VLTK
      </div>
      <p className="text-xs text-gray-300">{error}</p>
      <button 
        onClick={() => fetchSignals(dateStr)}
        className="px-3 py-1.5 bg-[#25252b] hover:bg-[#2e2e36] border border-[#3e3e46] rounded-lg text-xs text-gray-200 transition-colors"
      >
        Thử lại
      </button>
    </div>
  );

  return (
    <div className="space-y-6 animate-fade-in">
      
      {/* Header Seed & Date Navigator */}
      <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-2xl p-6 relative overflow-hidden group">
        <div className="absolute top-0 right-0 w-80 h-80 bg-purple-500/5 rounded-full blur-3xl -translate-y-1/2 translate-x-1/2 group-hover:bg-purple-500/10 transition-all duration-700 pointer-events-none"></div>
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 relative z-10">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-2xl">🔮</span>
              <h2 className="text-2xl font-bold bg-gradient-to-r from-purple-400 via-fuchsia-300 to-amber-300 bg-clip-text text-transparent">
                VLTK Oracle & Meta-Learner Consensus
              </h2>
            </div>
            <p className="text-xs text-gray-400 mt-1.5 flex items-center gap-2">
              <History size={14} /> 
              Hạt giống (T-1 Seed): Giải ĐB ngày <strong>{data?.seed_date}</strong> là <span className="px-2 py-0.5 bg-[#25252b] rounded-md text-amber-300 font-mono text-base font-bold tracking-widest border border-[#3e3e46]">{data?.seed_special}</span>
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button 
              onClick={() => shiftDate(-1)} 
              title="Kỳ quay trước"
              className="p-2 bg-[#121214] hover:bg-[#25252b] border border-[#2e2e36] rounded-lg text-gray-400 hover:text-gray-200 transition-colors"
            >
              <ArrowLeft size={14} />
            </button>
            <input 
              type="date" 
              value={dateStr}
              onChange={(e) => setDateStr(e.target.value)}
              className="bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-1.5 text-xs text-gray-200 focus:outline-none focus:border-purple-500"
            />
            <button 
              onClick={() => shiftDate(1)} 
              title="Kỳ quay tiếp theo"
              className="p-2 bg-[#121214] hover:bg-[#25252b] border border-[#2e2e36] rounded-lg text-gray-400 hover:text-gray-200 transition-colors"
            >
              <ArrowRight size={14} />
            </button>
            <button 
              onClick={() => fetchSignals(dateStr)}
              className="px-3 py-1.5 bg-[#25252b] hover:bg-[#2e2e36] border border-[#3e3e46] rounded-lg text-xs text-gray-200 transition-colors flex items-center gap-1.5"
            >
              <Activity size={14} /> Làm mới
            </button>
          </div>
        </div>
      </div>

      {/* Layer 2: Consensus AI Shortlist Banner (Giao Tập Đồng Thuận Đa Engine) */}
      {data?.consensus_top && data.consensus_top.length > 0 && (
        <div className="bg-gradient-to-r from-purple-950/40 via-[#1f182d] to-amber-950/40 border border-purple-500/40 rounded-2xl p-5 shadow-lg">
          <div className="flex items-center justify-between mb-3 border-b border-white/5 pb-3">
            <div className="flex items-center gap-2.5">
              <div className="p-2 bg-purple-500/20 text-purple-300 rounded-lg">
                <Layers size={18} />
              </div>
              <div>
                <h3 className="text-sm font-bold text-gray-100 flex items-center gap-2">
                  Bảng Đồng Thuận AI (Consensus Top Shortlist)
                  <span className="text-[10px] px-2 py-0.5 rounded bg-purple-500/20 text-purple-300 font-normal">Layer 2 Stacking</span>
                </h3>
                <p className="text-[11px] text-gray-400">
                  Các con số có độ hội tụ cao nhất được đồng thuận bởi nhiều Engine Huyền Học trong cùng phiên gieo quẻ.
                </p>
              </div>
            </div>
            <div className="text-right">
              <span className="text-[10px] text-gray-400">Đồng thuận tối đa:</span>
              <span className="text-xs font-bold text-amber-400 ml-1">5/5 Engines</span>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-3">
            {data.consensus_top.map((c, i) => {
              const isHighConsensus = c.votes >= 2;
              return (
                <div 
                  key={i}
                  className={`p-3 rounded-xl border flex flex-col justify-between transition-all duration-200 ${
                    isHighConsensus 
                      ? 'bg-purple-900/20 border-purple-500/40 shadow-sm' 
                      : 'bg-[#121214]/60 border-[#2e2e36]'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-xl font-bold font-mono text-amber-300">{c.number}</span>
                    <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                      isHighConsensus ? 'bg-purple-500/30 text-purple-200' : 'bg-gray-700/40 text-gray-400'
                    }`}>
                      {c.votes} Engines
                    </span>
                  </div>
                  
                  <div className="flex flex-wrap gap-1 mt-1">
                    {c.voted_by?.map((eng, idx) => (
                      <span key={idx} className="text-[9px] px-1 py-0.5 rounded bg-black/40 text-gray-300 font-mono">
                        {eng}
                      </span>
                    ))}
                  </div>

                  <div className="mt-2 pt-2 border-t border-white/5 flex justify-between items-center text-[10px] text-gray-400">
                    <span>Điểm AI:</span>
                    <span className="font-bold text-purple-300 font-mono">{c.score}</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Layer 1B: 5 Base Metaphysics Engine Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {data?.data?.map((item, idx) => {
          const meta = ENGINE_METADATA[item.engine] || {
            title: item.engine,
            subtitle: item.variant,
            icon: '⚡',
            color: 'from-gray-700/10 via-[#1b1b1f] to-gray-900/20 border-gray-600/30 text-gray-300',
            badgeColor: 'bg-gray-600/20 text-gray-300 border-gray-500/40',
            desc: item.variant
          };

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

          return (
            <div 
              key={idx} 
              className={`bg-gradient-to-br ${meta.color} border rounded-2xl p-5 relative overflow-hidden flex flex-col justify-between transition-all duration-300 hover:scale-[1.01] hover:shadow-xl`}
            >
              <div>
                {/* Card Header */}
                <div className="flex justify-between items-start mb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xl">{meta.icon}</span>
                      <h3 className="text-base font-bold text-gray-100">{meta.title}</h3>
                    </div>
                    <span className={`inline-block mt-1 text-[10px] px-2 py-0.5 rounded border font-mono ${meta.badgeColor}`}>
                      {item.engine} · {item.variant}
                    </span>
                  </div>

                  <div className="text-right">
                    <span className="text-[10px] text-gray-400 block">Độ Tín Nhiệm AI</span>
                    <span className="text-lg font-black font-mono text-gray-100">{item.confidence}%</span>
                  </div>
                </div>

                <p className="text-xs text-gray-400 mb-4 leading-relaxed line-clamp-2">
                  {meta.desc}
                </p>

                {/* Numbers Grid */}
                <div className="mb-4">
                  <div className="flex justify-between items-center mb-1.5">
                    <span className="text-[10px] uppercase font-bold text-gray-400">Dàn Số Dự Báo ({numsArray.length} số):</span>
                    <span className="text-[9px] text-gray-500">Hover để xem cơ sở</span>
                  </div>

                  <div className="flex flex-wrap gap-1.5 max-h-24 overflow-y-auto pr-1">
                    {numsArray.map((num, i) => {
                      const cleanNum = num.trim && typeof num === 'string' ? num.trim() : num;
                      const rawMeta = isDict ? item.signals[num] : null;
                      const tooltip = getTooltipExplanation(rawMeta);

                      return (
                        <span 
                          key={i} 
                          title={tooltip}
                          className="px-2.5 py-1 bg-[#121214]/80 border border-white/10 rounded-lg font-mono font-bold text-sm text-gray-200 shadow-inner cursor-help hover:border-purple-400 hover:text-purple-300 transition-colors"
                        >
                          {cleanNum}
                        </span>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Card Footer: Action Recommendation */}
              <div className="pt-3 border-t border-white/5 flex justify-between items-center mt-auto">
                <span className="text-[11px] text-gray-400">Khuyến nghị:</span>
                {getActionBadge(item.action)}
              </div>
            </div>
          );
        })}
      </div>

    </div>
  );
}
