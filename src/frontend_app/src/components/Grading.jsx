import React, { useState, useEffect, useMemo } from 'react';
import { Target, Award, TrendingUp, RefreshCw, CheckCircle2, XCircle, Sparkles, Layers, ArrowLeft, ArrowRight } from 'lucide-react';
import { getDailyGrades, triggerGrading } from '../services/api';
import { useChampions } from '../contexts/ChampionContext';

export default function Grading() {
  const [grades, setGrades] = useState([]);
  const [dateStr, setDateStr] = useState(new Date().toISOString().split('T')[0]);
  const [loading, setLoading] = useState(false);
  
  // Dynamic Ensemble Simulation Controls
  const [topN, setTopN] = useState(3);
  const [ensembleStrategy, setEnsembleStrategy] = useState('Union');
  const [activeTab, setActiveTab] = useState('ALL');

  const fetchGrades = async (targetDate) => {
    const queryDate = targetDate || dateStr;
    setLoading(true);
    try {
      const res = await getDailyGrades(queryDate);
      if (res.data && res.data.success) {
        const mapped = (res.data.data || []).map(item => {
          let parsedPreds = [];
          try {
            const raw = JSON.parse(item.predicted_numbers);
            if (Array.isArray(raw) && raw.length > 0 && typeof raw[0] === 'object' && raw[0].numbers) {
              parsedPreds = raw.flatMap(a => a.numbers || []);
            } else if (Array.isArray(raw)) {
              parsedPreds = raw.map(String);
            } else {
              parsedPreds = [String(raw)];
            }
          } catch {
            parsedPreds = item.predicted_numbers ? [String(item.predicted_numbers)] : [];
          }

          return {
            id: item.id,
            date: item.date,
            region: item.region || 'MB',
            modelsUsed: item.model_name,
            predictionsList: parsedPreds,
            predictionsRaw: item.predicted_numbers,
            confidenceScore: item.confidence_score || 0,
            actual: item.actual_results || 'Đang cập nhật...',
            status: item.status === 'WIN' ? 'HIT' : item.status === 'LOSE' ? 'MISS' : 'PENDING',
            hitNumbers: item.hit_numbers || '',
            pnl: item.actual_pnl || 0
          };
        });
        setGrades(mapped);
      }
    } catch (err) {
      console.error("Lỗi khi tải dữ liệu chấm điểm:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchGrades(dateStr);
  }, [dateStr]);

  const handleTriggerGrading = async () => {
    try {
      const res = await triggerGrading(dateStr);
      alert(res.data?.message || "Đã kích hoạt chấm điểm!");
      setTimeout(() => fetchGrades(dateStr), 2000);
    } catch (err) {
      alert("Lỗi: " + (err.response?.data?.message || err.message));
    }
  };

  // Thay đổi ngày (Previous / Next Day)
  const shiftDate = (days) => {
    const current = new Date(dateStr);
    current.setDate(current.getDate() + days);
    setDateStr(current.toISOString().split('T')[0]);
  };

  // Champion visibility filter
  const { isVisible } = useChampions();

  const filteredGrades = grades
    .filter(g => activeTab === 'ALL' || g.region === activeTab)
    .filter(g => isVisible(g.modelsUsed));

  const hiddenGradesCount = grades
    .filter(g => activeTab === 'ALL' || g.region === activeTab)
    .length - filteredGrades.length;

  // Stats calculation
  const settledGrades = filteredGrades.filter(g => g.status !== 'PENDING');
  const totalRuns = settledGrades.length;
  const hits = settledGrades.filter(g => g.status === 'HIT').length;
  const winRate = totalRuns > 0 ? ((hits / totalRuns) * 100).toFixed(1) : '0.0';
  const totalPnL = filteredGrades.reduce((sum, g) => sum + (g.pnl || 0), 0);

  // ── ENSEMBLE SIMULATION LOGIC (Gap Closure REQ-F-006) ─────────────────────
  const ensemblePreview = useMemo(() => {
    if (filteredGrades.length === 0) return null;
    // Sắp xếp các model theo confidence score hoặc PnL
    const topModels = [...filteredGrades]
      .sort((a, b) => (b.confidenceScore || 0) - (a.confidenceScore || 0))
      .slice(0, topN);

    if (topModels.length === 0) return null;

    let combinedNumbers = [];
    const allNumberArrays = topModels.map(m => m.predictionsList);

    if (ensembleStrategy === 'Union') {
      // Hợp tất cả các số (Deduplicate)
      combinedNumbers = Array.from(new Set(allNumberArrays.flat()));
    } else {
      // Intersection: Các số xuất hiện từ 2 models trở lên (hoặc tất cả nếu topN <= 2)
      const minAppearances = topN > 2 ? 2 : topN;
      const countMap = {};
      allNumberArrays.flat().forEach(num => {
        countMap[num] = (countMap[num] || 0) + 1;
      });
      combinedNumbers = Object.keys(countMap).filter(k => countMap[k] >= minAppearances);
    }

    // Đếm số hit thực tế của bộ số Ensemble này nếu có kết quả
    const allActualHits = topModels.flatMap(m => (m.hitNumbers ? m.hitNumbers.split(',').map(s => s.trim()) : []));
    const uniqueEnsembleHits = Array.from(new Set(combinedNumbers.filter(n => allActualHits.includes(n))));

    return {
      modelCount: topModels.length,
      modelNames: topModels.map(m => m.modelsUsed).join(', '),
      numbers: combinedNumbers,
      hits: uniqueEnsembleHits,
      isHit: uniqueEnsembleHits.length > 0
    };
  }, [filteredGrades, topN, ensembleStrategy]);

  return (
    <div className="space-y-6">
      
      {/* Dynamic Setup Section */}
      <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] grid grid-cols-1 md:grid-cols-2 gap-6 items-center">
        <div>
          <div className="flex items-center gap-2 text-purple-400 font-semibold mb-2">
            <Target size={18} />
            <span>Cấu Hình Hợp Nhất Mô Hình (Ensemble Auto-Selection)</span>
          </div>
          <p className="text-xs text-gray-400 leading-relaxed">
            Hệ thống tự động lọc ra **Top {topN} Models** có độ tự tin cao nhất để tổng hợp tín hiệu giao dịch. 
            Xem trước ma trận kết hợp đa mô hình (Union/Intersection) ngay bên dưới.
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
              <option value={3}>Top 3 Models Dẫn Đầu</option>
              <option value={5}>Top 5 Models Dẫn Đầu</option>
              <option value={10}>Top 10 Models Dẫn Đầu</option>
            </select>
          </div>
          <div>
            <label className="block text-[10px] uppercase font-bold text-gray-400 mb-1">Chiến Lược Hợp Nhất (Ensemble)</label>
            <select 
              value={ensembleStrategy} 
              onChange={(e) => setEnsembleStrategy(e.target.value)}
              className="w-full bg-[#121214] border border-[#2e2e36] rounded-lg px-3 py-2 text-sm text-gray-200 focus:outline-none focus:border-purple-500"
            >
              <option value="Union">Union (Lấy hợp — Phân bổ rộng)</option>
              <option value="Intersection">Intersection (Lấy giao — Lọc số trùng)</option>
            </select>
          </div>
        </div>
      </div>

      {/* Ensemble Aggregator Preview Banner */}
      {ensemblePreview && ensemblePreview.numbers.length > 0 && (
        <div className="bg-gradient-to-r from-purple-950/30 via-[#1f1a2e] to-purple-950/30 border border-purple-500/30 rounded-xl p-4 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-purple-500/10 rounded-lg text-purple-400">
              <Layers size={20} />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-purple-300">Tín Hiệu Tổng Hợp Top {topN} ({ensembleStrategy})</span>
                <span className="text-[10px] px-2 py-0.5 rounded bg-purple-500/20 text-purple-300 font-mono">{ensemblePreview.numbers.length} số</span>
              </div>
              <div className="flex flex-wrap gap-1.5 mt-2">
                {ensemblePreview.numbers.map((num, idx) => {
                  const isHit = ensemblePreview.hits.includes(num);
                  return (
                    <span 
                      key={idx} 
                      className={`text-xs font-bold font-mono px-2 py-1 rounded border ${
                        isHit 
                          ? 'bg-green-500/20 border-green-500/40 text-green-300 shadow-sm' 
                          : 'bg-[#121214] border-[#2e2e36] text-purple-300'
                      }`}
                    >
                      {num} {isHit && '✓'}
                    </span>
                  );
                })}
              </div>
            </div>
          </div>
          <div className="text-right shrink-0">
            <span className="text-[10px] text-gray-400 block">Kết Quả Ensemble:</span>
            {ensemblePreview.hits.length > 0 ? (
              <span className="text-sm font-bold text-green-400 flex items-center gap-1 justify-end">
                <CheckCircle2 size={16} /> Khớp {ensemblePreview.hits.length} số ({ensemblePreview.hits.join(', ')})
              </span>
            ) : (
              <span className="text-xs text-gray-400 italic">Chưa khớp / Đang chờ kết quả</span>
            )}
          </div>
        </div>
      )}

      {/* Real-world Performance Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex items-center justify-between">
          <div>
            <span className="text-xs text-gray-400">Tỷ Lệ Khớp Thực Tế (Hit Rate)</span>
            <h3 className="text-2xl font-bold text-green-400 mt-1">{winRate}%</h3>
            <span className="text-[10px] text-gray-500">{hits}/{totalRuns} lệnh khớp kết quả</span>
          </div>
          <div className="p-3 bg-green-500/10 rounded-lg text-green-400">
            <Award size={20} />
          </div>
        </div>

        <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex items-center justify-between">
          <div>
            <span className="text-xs text-gray-400">Lợi Nhuận Thực Tế (Net PnL)</span>
            <h3 className={`text-2xl font-bold mt-1 ${totalPnL >= 0 ? 'text-green-400' : 'text-rose-400'}`}>
              {totalPnL >= 0 ? `+${totalPnL.toLocaleString('vi-VN')}` : totalPnL.toLocaleString('vi-VN')}K VNĐ
            </h3>
            <span className="text-[10px] text-gray-500">Đơn vị: Nghìn đồng (K VNĐ)</span>
          </div>
          <div className={`p-3 rounded-lg ${totalPnL >= 0 ? 'bg-green-500/10 text-green-400' : 'bg-rose-500/10 text-rose-400'}`}>
            <TrendingUp size={20} />
          </div>
        </div>

        <div className="bg-[#1a1a1f] p-5 rounded-xl border border-[#2e2e36] flex items-center justify-between">
          <div>
            <span className="text-xs text-gray-400">Tổng Số Lệnh Đã Chấm Điểm</span>
            <h3 className="text-2xl font-bold text-gray-200 mt-1">{filteredGrades.length} Tín Hiệu</h3>
            <span className="text-[10px] text-gray-500">{filteredGrades.filter(g => g.status === 'PENDING').length} lệnh đang chờ (PENDING)</span>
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
            <h3 className="font-semibold text-lg text-gray-100">Bảng Chấm Điểm Kết Quả Thực Tế (Daily Grading History)</h3>
            <p className="text-xs text-gray-400 mb-2">Đối chiếu chi tiết giữa dự báo của hệ thống và kết quả thực tế.</p>
            {hiddenGradesCount > 0 && (
              <p className="text-xs text-yellow-600/70 mb-2">
                ⚠ {hiddenGradesCount} bản ghi đầu ra đang ẩn do Champion Visibility filter.
              </p>
            )}
            
            {/* Date Navigator */}
            <div className="flex items-center gap-2 mt-1">
              <button 
                onClick={() => shiftDate(-1)} 
                title="Ngày hôm trước"
                className="p-1.5 bg-[#121214] hover:bg-[#25252b] border border-[#2e2e36] rounded-lg text-gray-400 hover:text-gray-200 transition-colors"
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
                title="Ngày tiếp theo"
                className="p-1.5 bg-[#121214] hover:bg-[#25252b] border border-[#2e2e36] rounded-lg text-gray-400 hover:text-gray-200 transition-colors"
              >
                <ArrowRight size={14} />
              </button>
              <button 
                onClick={handleTriggerGrading}
                disabled={loading}
                className="flex items-center gap-1.5 bg-green-600 hover:bg-green-700 text-white px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors disabled:opacity-50"
              >
                <RefreshCw size={14} className={loading ? "animate-spin" : ""} /> Chấm Điểm Tự Động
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
                <th className="px-6 py-3">Kết Quả Thực Tế</th>
                <th className="px-6 py-3">Trạng Thái</th>
                <th className="px-6 py-3 text-right">Lợi Nhuận (Net PnL)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#2e2e36]">
              {filteredGrades.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-6 py-8 text-center text-gray-500 text-sm">
                    Không có tín hiệu giao dịch nào trong ngày {dateStr}. Hãy thử chọn ngày khác hoặc chạy Chấm Điểm Tự Động.
                  </td>
                </tr>
              ) : (
                filteredGrades.map((grade) => (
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
                    <td className="px-6 py-4 text-xs font-semibold text-gray-300">
                      {grade.modelsUsed}
                      <span className="block text-[10px] text-gray-500 font-normal mt-0.5">
                        Conf: {((grade.confidenceScore || 0) * 100).toFixed(1)}%
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex flex-wrap gap-1 max-h-16 overflow-y-auto max-w-xs pr-1">
                        {grade.predictionsList.map((p, idx) => (
                          <span key={idx} className="font-mono text-xs font-bold text-purple-300 bg-[#121214] px-1.5 py-0.5 rounded border border-[#2e2e36]">
                            {p}
                          </span>
                        ))}
                      </div>
                      {grade.predictionsList.length > 5 && (
                        <span className="text-[10px] text-gray-500 block mt-1">({grade.predictionsList.length} số)</span>
                      )}
                    </td>
                    <td className="px-6 py-4 text-xs">
                      {grade.status === 'HIT' ? (
                        <div>
                          <span className="text-green-400 font-semibold">{grade.hitNumbers ? `Khớp (${grade.hitNumbers})` : 'Khớp'}</span>
                          <span className="text-gray-500 text-[10px] ml-1.5 block">KQ: {grade.actual}</span>
                        </div>
                      ) : grade.status === 'PENDING' ? (
                        <span className="text-yellow-400 italic">Đang chờ kết quả...</span>
                      ) : (
                        <div>
                          <span className="text-gray-400">Trượt tất cả</span>
                          <span className="text-gray-500 text-[10px] ml-1.5 block">KQ: {grade.actual}</span>
                        </div>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      {grade.status === 'HIT' ? (
                        <span className="inline-flex items-center gap-1 text-green-400 text-xs font-bold bg-green-500/10 px-2 py-0.5 rounded border border-green-500/20">
                          <CheckCircle2 size={12} /> KHỚP
                        </span>
                      ) : grade.status === 'PENDING' ? (
                        <span className="inline-flex items-center gap-1 text-yellow-400 text-xs font-bold bg-yellow-500/10 px-2 py-0.5 rounded border border-yellow-500/20">
                          PENDING
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-rose-400 text-xs font-bold bg-rose-500/10 px-2 py-0.5 rounded border border-rose-500/20">
                          <XCircle size={12} /> TRƯỢT
                        </span>
                      )}
                    </td>
                    <td className={`px-6 py-4 text-right font-mono text-xs font-bold ${
                      grade.status === 'PENDING' ? 'text-gray-500' :
                      grade.pnl >= 0 ? 'text-green-400' : 'text-rose-400'
                    }`}>
                      {grade.status === 'PENDING' ? '--' :
                       grade.pnl >= 0 ? `+${Number(grade.pnl).toLocaleString('vi-VN')}K` : `${Number(grade.pnl).toLocaleString('vi-VN')}K`}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
