import React, { useState, useEffect } from 'react';
import { ShieldAlert, Activity, AlertTriangle, Radar, AlertOctagon } from 'lucide-react';
import { getSystemDefenses } from '../services/api';

export default function DefensiveGuards() {
  const [data, setData] = useState({
    m5: { state: "Loading...", cluster: 0, description: "Loading..." },
    m6: { lookback_days: 0, progress_pct: 0, optimizer: "Loading..." },
    m7: { anomaly_score: 0, threshold: 0.15, is_safe: true, lose_streak: 0 }
  });

  useEffect(() => {
    const fetchData = async () => {
      try {
        const res = await getSystemDefenses();
        if (res.data) {
          setData(res.data);
        }
      } catch (err) {
        console.error('Failed to fetch system defenses', err);
      }
    };
    fetchData();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-xl font-bold text-gray-100">Defensive Guards</h2>
          <p className="text-sm text-gray-400 mt-1">Hệ thống phòng vệ toàn diện M5-M6-M7</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {/* M5 Regime Detector */}
        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-6 relative overflow-hidden group">
          <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
            <Activity size={80} className="text-green-500" />
          </div>
          <div className="flex items-center gap-3 mb-4">
            <div className="p-2 bg-green-500/10 rounded-lg">
              <Activity className="text-green-500" size={24} />
            </div>
            <h3 className="font-semibold text-gray-200">M5 Regime Detector</h3>
          </div>
          <div className="mt-4">
            <div className="text-sm text-gray-400 mb-1">Current State</div>
            <div className={`text-3xl font-bold flex items-center gap-3 ${data.m5.state === 'Trending' ? 'text-green-400' : 'text-yellow-400'}`}>
              {data.m5.state} <span className={`w-3 h-3 rounded-full animate-pulse ${data.m5.state === 'Trending' ? 'bg-green-500' : 'bg-yellow-500'}`}></span>
            </div>
            <p className="text-xs text-gray-500 mt-2">HMM/GMM Cluster: #{data.m5.cluster} ({data.m5.description})</p>
          </div>
        </div>

        {/* M6 Walk-Forward Calibrator */}
        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-6 relative overflow-hidden group">
          <div className="absolute top-0 right-0 p-4 opacity-10 group-hover:opacity-20 transition-opacity">
            <Radar size={80} className="text-blue-500" />
          </div>
          <div className="flex items-center gap-3 mb-4">
            <div className="p-2 bg-blue-500/10 rounded-lg">
              <Radar className="text-blue-500" size={24} />
            </div>
            <h3 className="font-semibold text-gray-200">M6 Calibration Matrix</h3>
          </div>
          <div className="mt-4">
            <div className="text-sm text-gray-400 mb-1">Optimal Lookback Window</div>
            <div className="text-3xl font-bold text-blue-400">
              {data.m6.lookback_days} Days
            </div>
            <div className="w-full bg-[#25252b] h-2 rounded-full mt-3 overflow-hidden">
              <div className="bg-gradient-to-r from-blue-600 to-blue-400 h-full" style={{ width: `${data.m6.progress_pct}%` }}></div>
            </div>
            <p className="text-xs text-gray-500 mt-2">{data.m6.optimizer}</p>
          </div>
        </div>

        {/* M7 Circuit Breaker */}
        <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-6 relative overflow-hidden group">
          <div className="absolute inset-0 bg-red-500/5 opacity-0 group-hover:opacity-100 transition-opacity"></div>
          <div className="flex items-center gap-3 mb-4 relative z-10">
            <div className={`p-2 rounded-lg ${!data.m7.is_safe ? 'bg-red-500/20' : 'bg-green-500/10'}`}>
              <ShieldAlert className={!data.m7.is_safe ? 'text-red-500' : 'text-green-500'} size={24} />
            </div>
            <h3 className="font-semibold text-gray-200">M7 Circuit Breaker</h3>
          </div>
          <div className="mt-4 relative z-10">
            <div className="text-sm text-gray-400 mb-1">Lose Streak Anomaly Score</div>
            <div className="text-3xl font-bold text-gray-100 flex items-end gap-2">
              {data.m7.anomaly_score.toFixed(2)} <span className="text-sm font-normal text-gray-500 mb-1">/ {data.m7.threshold} limit ({data.m7.lose_streak} streak)</span>
            </div>
            <div className="w-full bg-[#25252b] h-2 rounded-full mt-3 overflow-hidden">
              <div className={`bg-gradient-to-r h-full ${!data.m7.is_safe ? 'from-red-600 to-red-400' : 'from-green-500 to-yellow-500'}`} style={{ width: `${Math.min((data.m7.anomaly_score / data.m7.threshold) * 100, 100)}%` }}></div>
            </div>
            <p className={`text-xs mt-2 flex items-center gap-1 ${!data.m7.is_safe ? 'text-red-500 font-bold' : 'text-green-500'}`}>
              {!data.m7.is_safe ? <><AlertOctagon size={12} /> System lockdown triggered</> : <><ShieldAlert size={12} /> System Safe - No Lockdown</>}
            </p>
          </div>
        </div>
      </div>
      
      {/* Visual Component Area */}
      <div className="bg-[#1a1a1f] border border-[#2e2e36] rounded-xl p-6 h-64 flex items-center justify-center">
        <div className="text-center">
          <AlertTriangle size={32} className="text-yellow-500 mx-auto mb-2 opacity-50" />
          <p className="text-gray-400 text-sm">Calibration Heatmap Visualization Area</p>
        </div>
      </div>
    </div>
  );
}
