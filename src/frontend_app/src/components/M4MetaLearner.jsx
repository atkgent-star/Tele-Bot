import React, { useState, useEffect } from 'react';
import { Sparkles, PieChart, ShieldAlert } from 'lucide-react';
import { getM4Status } from '../services/api';

export default function M4MetaLearner() {
  const [data, setData] = useState({
    allocations: [],
    final_decision: null,
    drawdown_pct: 100
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const res = await getM4Status();
        if (res.data && res.data.success) {
          setData({
            allocations: res.data.allocations || [],
            final_decision: res.data.final_decision,
            drawdown_pct: res.data.drawdown_pct || 100
          });
        }
      } catch (err) {
        console.error('Failed to fetch M4 status', err);
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-xl font-bold text-gray-100">Swarm Oracle (M4 Meta-Learner)</h2>
          <p className="text-sm text-gray-400 mt-1">Hệ thống tổng hợp tín hiệu OOF & Phân bổ vốn Fractional Kelly</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Drawdown Protector */}
        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-6 relative overflow-hidden group">
          <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
            <ShieldAlert size={80} className="text-purple-500" />
          </div>
          <div className="flex items-center gap-3 mb-4">
            <div className="p-2 bg-purple-500/10 rounded-lg">
              <ShieldAlert className="text-purple-500" size={24} />
            </div>
            <h3 className="font-semibold text-gray-200">Drawdown Protector</h3>
          </div>
          <div className="mt-4">
            <div className="text-sm text-gray-400 mb-1">Current Capital Allocation Limit</div>
            <div className="text-4xl font-bold text-purple-400 flex items-center gap-2">
              {data.drawdown_pct}% <span className="text-sm font-normal text-green-500 bg-green-500/10 px-2 py-0.5 rounded">Optimal</span>
            </div>
            <p className="text-xs text-gray-500 mt-2">Hệ thống đang hoạt động với {data.drawdown_pct}% Volume.</p>
          </div>
        </div>

        {/* Kelly Portfolio Allocation */}
        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-6 relative overflow-hidden group">
          <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
            <PieChart size={80} className="text-blue-500" />
          </div>
          <div className="flex items-center gap-3 mb-4">
            <div className="p-2 bg-blue-500/10 rounded-lg">
              <PieChart className="text-blue-500" size={24} />
            </div>
            <h3 className="font-semibold text-gray-200">Fractional Kelly Allocation</h3>
          </div>
          <div className="mt-4 space-y-3">
            {data.allocations.length === 0 && !loading && <div className="text-gray-500 text-sm">Chưa có dữ liệu phân bổ vốn</div>}
            {data.allocations.map((alloc, idx) => (
              <React.Fragment key={idx}>
                <div className="flex justify-between items-center text-sm pt-2">
                  <span className="text-gray-300">{alloc.model} ({alloc.region})</span>
                  <span className="font-bold text-blue-400">{alloc.pct}%</span>
                </div>
                <div className="w-full bg-[#25252b] h-1.5 rounded-full overflow-hidden">
                  <div className="bg-blue-500 h-full" style={{ width: `${alloc.pct}%` }}></div>
                </div>
              </React.Fragment>
            ))}
          </div>
        </div>
      </div>

      {/* Meta-Learner Signal Output */}
      <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-6">
        <h3 className="font-semibold text-gray-200 mb-4 flex items-center gap-2">
          <Sparkles className="text-yellow-500" size={20} /> Today's Final Decision
        </h3>
        {data.final_decision ? (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-4 bg-[#25252b] rounded-lg text-center">
              <div className="text-xs text-gray-400 mb-1">Target Number</div>
              <div className="text-2xl font-bold text-gray-100">{data.final_decision.number}</div>
            </div>
            <div className="p-4 bg-[#25252b] rounded-lg text-center">
              <div className="text-xs text-gray-400 mb-1">M4 Confidence</div>
              <div className="text-2xl font-bold text-green-400">{data.final_decision.confidence}%</div>
            </div>
            <div className="p-4 bg-[#25252b] rounded-lg text-center">
              <div className="text-xs text-gray-400 mb-1">Action</div>
              <div className={`text-2xl font-bold ${data.final_decision.action === 'BET' ? 'text-blue-400' : 'text-yellow-400'}`}>{data.final_decision.action}</div>
            </div>
            <div className="p-4 bg-[#25252b] rounded-lg text-center">
              <div className="text-xs text-gray-400 mb-1">Region</div>
              <div className="text-2xl font-bold text-purple-400">{data.final_decision.region}</div>
            </div>
          </div>
        ) : (
          <div className="text-center text-gray-500 py-4">
            {loading ? "Đang tải dữ liệu..." : "Chưa có quyết định chốt lệnh cho ngày hôm nay."}
          </div>
        )}
      </div>
    </div>
  );
}
