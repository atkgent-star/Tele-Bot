import React from 'react';
import { Radar, RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, ResponsiveContainer, Tooltip } from 'recharts';

export default function PrudexRadarChart({ data }) {
  const defaultData = [
    { subject: 'Profitability', A: 80, fullMark: 100 },
    { subject: 'Risk (Drawdown)', A: 90, fullMark: 100 },
    { subject: 'Up-trend (Elo)', A: 65, fullMark: 100 },
    { subject: 'Stability (OOF)', A: 75, fullMark: 100 },
    { subject: 'Expectation (EV)', A: 85, fullMark: 100 },
  ];

  const chartData = data || defaultData;

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart cx="50%" cy="50%" outerRadius="70%" data={chartData}>
          <PolarGrid stroke="#2e2e36" />
          <PolarAngleAxis dataKey="subject" tick={{ fill: '#9ca3af', fontSize: 11 }} />
          <PolarRadiusAxis angle={30} domain={[0, 100]} tick={{ fill: '#4b5563', fontSize: 10 }} />
          <Tooltip 
            contentStyle={{ backgroundColor: '#1a1a1f', borderColor: '#2e2e36', color: '#f3f4f6' }}
            itemStyle={{ color: '#c084fc' }}
          />
          <Radar name="Champion" dataKey="A" stroke="#a855f7" fill="#c084fc" fillOpacity={0.3} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  );
}
