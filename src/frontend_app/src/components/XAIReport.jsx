import React from 'react';
import { BrainCircuit, Info } from 'lucide-react';

export default function XAIReport({ features }) {
  const defaultFeatures = [
    { name: 'Khoảng cách Gan', weight: 45 },
    { name: 'Tần suất chuỗi lặp', weight: 25 },
    { name: 'Tần suất 30 ngày', weight: 15 },
    { name: 'Chu kỳ ngũ hành', weight: 10 },
    { name: 'Khác', weight: 5 },
  ];

  const data = features && features.length > 0 ? features : defaultFeatures;
  const isMock = !features || features.length === 0;

  return (
    <div className="h-full flex flex-col justify-between">
      <div>
        <h4 className="text-sm font-semibold text-gray-200 mb-3 flex items-center gap-2">
          <BrainCircuit size={16} className="text-blue-400" />
          Feature Importance (XAI)
          {isMock && <span className="text-[10px] bg-red-500/20 text-red-300 px-2 py-0.5 rounded-full ml-auto">MOCK DATA</span>}
        </h4>
        <div className="space-y-3">
          {data.map((feat, idx) => (
            <div key={idx}>
              <div className="flex justify-between text-xs mb-1">
                <span className="text-gray-400">{feat.name}</span>
                <span className="text-blue-400 font-medium">{feat.weight}%</span>
              </div>
              <div className="w-full bg-[#25252b] h-1.5 rounded-full overflow-hidden">
                <div 
                  className="bg-blue-500 h-full opacity-80" 
                  style={{ width: `${feat.weight}%` }}
                ></div>
              </div>
            </div>
          ))}
        </div>
      </div>
      
      <div className="mt-4 p-3 bg-blue-500/10 border border-blue-500/20 rounded-lg flex gap-2">
        <Info size={16} className="text-blue-400 shrink-0 mt-0.5" />
        <p className="text-xs text-blue-200/70">
          Agent ưu tiên các con số có độ trễ Gan lớn hơn 15 ngày kết hợp nhịp chu kỳ ngắn hạn.
        </p>
      </div>
    </div>
  );
}
