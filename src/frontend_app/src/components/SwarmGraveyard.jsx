import React, { useState, useEffect } from 'react';
import { Ghost, Moon, Activity } from 'lucide-react';
import { getAgentsLifecycle } from '../services/api';

export default function SwarmGraveyard() {
  const [graveyardData, setGraveyardData] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const res = await getAgentsLifecycle();
        if (res.data && res.data.success) {
          setGraveyardData(res.data.data || []);
        }
      } catch (err) {
        console.error('Failed to fetch agents lifecycle', err);
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  const formatVND = (amount) => {
    return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(amount);
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-xl font-bold text-gray-100">Swarm Graveyard & Lifecycle</h2>
          <p className="text-sm text-gray-400 mt-1">Giám sát trạng thái sinh tử của Agents</p>
        </div>
      </div>

      <div className="bg-[#1a1a1f] rounded-xl border border-[#2e2e36] overflow-hidden">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="bg-[#25252b] text-gray-400 text-xs uppercase font-semibold">
              <th className="py-3 px-6">Agent ID</th>
              <th className="py-3 px-6">Status</th>
              <th className="py-3 px-6">Net PnL</th>
              <th className="py-3 px-6">Reason / Note</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#2e2e36]">
            {graveyardData.length === 0 && !loading && (
              <tr>
                <td colSpan="4" className="py-8 text-center text-gray-500">
                  Chưa có Agent nào rơi vào trạng thái nguy hiểm.
                </td>
              </tr>
            )}
            
            {graveyardData.map((agent) => (
              <tr key={agent.id} className="hover:bg-[#25252b]/50 transition-colors text-sm">
                <td className="py-4 px-6 font-mono text-gray-300">{agent.id}</td>
                <td className="py-4 px-6">
                  {agent.status === 'Dead' && (
                    <span className="flex items-center gap-1.5 text-red-400 bg-red-400/10 px-2 py-1 rounded w-max">
                      <Ghost size={14} /> Dead (Graveyard)
                    </span>
                  )}
                  {agent.status === 'Hibernation' && (
                    <span className="flex items-center gap-1.5 text-blue-400 bg-blue-400/10 px-2 py-1 rounded w-max">
                      <Moon size={14} /> Hibernation
                    </span>
                  )}
                  {agent.status === 'Probation' && (
                    <span className="flex items-center gap-1.5 text-yellow-400 bg-yellow-400/10 px-2 py-1 rounded w-max">
                      <Activity size={14} /> Probation
                    </span>
                  )}
                </td>
                <td className={`py-4 px-6 font-semibold ${agent.pnl < 0 ? 'text-red-400' : 'text-green-400'}`}>
                  {formatVND(agent.pnl)}
                </td>
                <td className="py-4 px-6 text-gray-400">{agent.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
