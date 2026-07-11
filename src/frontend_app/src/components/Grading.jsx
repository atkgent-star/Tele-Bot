import React, { useState, useEffect } from 'react';
import { Target, Award, TrendingUp, Filter, CheckCircle2, XCircle, RefreshCw } from 'lucide-react';
import { getDailyGrades, triggerGrading } from '../services/api';

export default function Grading() {
  const [grades, setGrades] = useState([]);
  const [dateStr, setDateStr] = useState(new Date().toISOString().split('T')[0]);
  
  // Dynamic settings
  const [topN, setTopN] = useState(3);
  const [ensembleStrategy, setEnsembleStrategy] = useState('Union');
  const [activeTab, setActiveTab] = useState('ALL');

  const fetchGrades = async () => {
    try {
      const res = await getDailyGrades(dateStr);
      if (res.data && res.data.success) {
        const mapped = res.data.data.map(item => ({
          id: item.id,
          date: item.date,
          region: item.region || 'MB',
          modelsUsed: item.model_name,
          predictions: item.predicted_numbers,
          actual: item.actual_results || 'Đang cập nhật...',
          status: item.status === 'WIN' ? 'HIT' : item.status === 'LOSE' ? 'MISS' : 'PENDING',
          hitNumbers: item.status === 'WIN' ? (item.hit_numbers ? `Trúng (${item.hit_numbers})` : 'Trúng') : '',
          pnl: item.actual_pnl || 0
        }));
        setGrades(mapped);
      }
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    fetchGrades();
  }, [dateStr]);

  const handleTriggerGrading = async () => {
    try {
      const res = await triggerGrading(dateStr);
      alert(res.data.message);
      setTimeout(fetchGrades, 2000); // Tự tải lại sau 2 giây
    } catch (err) {
      alert("Lỗi: " + (err.response?.data?.message || err.message));
    }
  };

  const filteredGrades = activeTab === 'ALL' 
    ? grades 
    : grades.filter(g => g.region === activeTab);

  // Stats calculation
  const totalRuns = filteredGrades.length;
  const hits = filteredGrades.filter(g => g.status === 'HIT').length;
  const winRate = totalRuns > 0 ? ((hits / totalRuns) * 100).toFixed(1) : 0;
  const totalPnL = filteredGrades.reduce((sum, g) => sum + g.pnl, 0).toFixed(1);

  return (
    <div className="space-y-6">
      
      {/* Dynamic Setup Section */}
      <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] grid grid-cols-1 md:grid-cols-2 gap-6 items-center">
        <div>
          <div className="flex items-center gap-2 text-purple-400 font-semibold mb-2">
            <Target size={18} />
            <span>Định Cấu Hình Chọn Số Tự Động (Auto-Selection Settings)</span>
          </div>
          <p className="text-xs text-gray-400 leading-relaxed">
            Hệ thống tự động lọc ra **N Models Champion** có điểm Holdout/Winrate cao nhất hàng ngày để sinh tín hiệu. 
            Cấu hình tại đây sẽ trực tiếp điều khiển thuật toán lựa chọn ở backend.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Số Lượng Models (Top N)</label>
            <select 
              value={topN} 
              onChange={(e) => setTopN(Number(e.target.value))}
              className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-2 text-sm text-gray-200 focus:outline-none focus:border-purple-500"
            >
              <option value={3}>Top 3 Models</option>
              <option value={5}>Top 5 Models</option>
              <option value={10}>Top 10 Models</option>
            </select>
          </div>
          <div>
            <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Chiến Lược Hợp Nhất (Ensemble)</label>
            <select 
              value={ensembleStrategy} 
              onChange={(e) => setEnsembleStrategy(e.target.value)}
              className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-2 text-sm text-gray-200 focus:outline-none focus:border-purple-500"
            >
              <option value="Union">Union (Lấy hợp - Đánh rộng)</option>
              <option value="Intersection">Intersection (Lấy giao - Lọc số trùng)</option>
            </select>
          </div>
        </div>
      </div>

      {/* Real-world Performance Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex items-center justify-between">
          <div>
            <span className="text-xs text-gray-400">Tỷ Lệ Trúng Thực Tế (Win Rate)</span>
            <h3 className="text-2xl font-bold text-green-400 mt-1">{winRate}%</h3>
          </div>
          <div className="p-3 bg-green-500/10 rounded-lg text-green-400">
            <Award size={20} />
          </div>
        </div>

        <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex items-center justify-between">
          <div>
            <span className="text-xs text-gray-400">Lợi Nhuận Thực Tế (Real PnL)</span>
            <h3 className={`text-2xl font-bold mt-1 ${Number(totalPnL) >= 0 ? 'text-green-400' : 'text-red-400'}`}>
              {totalPnL >= 0 ? `+${totalPnL}` : totalPnL}M
            </h3>
          </div>
          <div className="p-3 bg-purple-500/10 rounded-lg text-purple-400">
            <TrendingUp size={20} />
          </div>
        </div>

        <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex items-center justify-between">
          <div>
            <span className="text-xs text-gray-400">Tổng Số Vòng Chạy (Evaluations)</span>
            <h3 className="text-2xl font-bold text-gray-200 mt-1">{totalRuns} Vòng</h3>
          </div>
          <div className="p-3 bg-blue-500/10 rounded-lg text-blue-400">
            <Target size={20} />
          </div>
        </div>
      </div>

      {/* Daily Grading Table */}
      <div className="bg-[#1a1a1f] rounded-xl border border-[#2e2e36] overflow-hidden">
        <div className="p-5 border-b border-[#2e2e36] flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
          <div>
            <h3 className="font-semibold text-lg">Bảng Chấm Điểm Kết Quả Thực Tế (Daily Grading History)</h3>
            <p className="text-xs text-gray-400 mb-2">Đối chiếu chi tiết giữa dự báo của hệ thống và giải trúng thưởng xổ số.</p>
            <div className="flex gap-2">
              <input 
                type="date" 
                value={dateStr}
                onChange={(e) => setDateStr(e.target.value)}
                className="bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-1.5 text-xs text-gray-200 focus:outline-none focus:border-purple-500"
              />
              <button 
                onClick={handleTriggerGrading}
                className="flex items-center gap-1 bg-green-600 hover:bg-green-700 text-white px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors"
              >
                <RefreshCw size={14} /> Chấm Điểm Tự Động
              </button>
            </div>
          </div>
          
          {/* Region Tabs filter */}
          <div className="flex gap-1 bg-[#121214] p-1 rounded-lg border border-[#2e2e36]">
            {['ALL', 'MB', 'MT', 'MN'].map(reg => (
              <button 
                key={reg}
                onClick={() => setActiveTab(reg)}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition-all ${
                  activeTab === reg ? 'bg-purple-600 text-white shadow-sm' : 'text-gray-400 hover:text-gray-200'
                }`}
              >
                {reg}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-gray-300">
            <thead className="bg-[#121214] text-[10px] uppercase font-bold text-gray-400 border-b border-[#2e2e36]">
              <tr>
                <th className="px-6 py-3">Ngày</th>
                <th className="px-6 py-3">Miền</th>
                <th className="px-6 py-3">Cấu Hình Models</th>
                <th className="px-6 py-3">Số Dự Đoán</th>
                <th className="px-6 py-3">KQXS Thực Tế</th>
                <th className="px-6 py-3">Trạng Thái</th>
                <th className="px-6 py-3 text-right">Lợi Nhuận (PnL)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#2e2e36]">
              {filteredGrades.map((grade) => (
                <tr key={grade.id} className="hover:bg-[#25252b] transition-colors">
                  <td className="px-6 py-4 font-mono text-xs text-gray-400">{grade.date}</td>
                  <td className="px-6 py-4">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                      grade.region === 'MB' ? 'bg-red-500/10 text-red-400 border border-red-500/20' :
                      grade.region === 'MT' ? 'bg-blue-500/10 text-blue-400 border border-blue-500/20' :
                      'bg-green-500/10 text-green-400 border border-green-500/20'
                    }`}>
                      {grade.region}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-xs text-gray-400">{grade.modelsUsed}</td>
                  <td className="px-6 py-4 font-mono text-xs font-semibold text-purple-400">{grade.predictions}</td>
                  <td className="px-6 py-4 text-xs">
                    {grade.status === 'HIT' ? (
                      <div>
                        <span className="text-green-400 font-semibold">{grade.hitNumbers}</span>
                        <span className="text-gray-500 text-[10px] ml-1.5">({grade.actual})</span>
                      </div>
                    ) : (
                      <span className="text-gray-500 italic">Trượt tất cả ({grade.actual})</span>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    {grade.status === 'HIT' ? (
                      <span className="inline-flex items-center gap-1 text-green-400 text-xs font-bold bg-green-500/10 px-2 py-0.5 rounded border border-green-500/20">
                        <CheckCircle2 size={12} /> TRÚNG
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-red-400 text-xs font-bold bg-red-500/10 px-2 py-0.5 rounded border border-red-500/20">
                        <XCircle size={12} /> TRƯỢT
                      </span>
                    )}
                  </td>
                  <td className={`px-6 py-4 text-right font-mono text-xs font-semibold ${
                    grade.pnl >= 0 ? 'text-green-400' : 'text-red-400'
                  }`}>
                    {grade.pnl >= 0 ? `+${grade.pnl}` : grade.pnl}M
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
