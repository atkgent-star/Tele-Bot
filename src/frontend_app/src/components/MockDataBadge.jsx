import React from 'react';
import { AlertTriangle } from 'lucide-react';

export default function MockDataBadge() {
  return (
    <div className="flex items-center gap-1.5 px-2 py-1 bg-yellow-500/10 border border-yellow-500/20 rounded-md">
      <AlertTriangle size={14} className="text-yellow-500 animate-pulse" />
      <span className="text-xs font-semibold text-yellow-500 tracking-wide">MOCK DATA</span>
    </div>
  );
}
