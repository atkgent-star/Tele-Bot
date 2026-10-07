const STATUS_STYLES = {
  PASS: { dotClass: 'bg-emerald-400', badgeClass: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30' },
  WARN: { dotClass: 'bg-amber-400', badgeClass: 'bg-amber-500/20 text-amber-300 border-amber-500/30' },
  FAIL: { dotClass: 'bg-red-400', badgeClass: 'bg-red-500/20 text-red-400 border-red-500/30' },
  STALE: { dotClass: 'bg-gray-400', badgeClass: 'bg-gray-500/20 text-gray-300 border-gray-500/30' },
  UNCHECKED: { dotClass: 'bg-gray-500', badgeClass: 'bg-gray-500/20 text-gray-400 border-gray-500/30' },
};

export function getAuditStatus(report = {}) {
  const rawStatus = report.verdict || report.status || 'UNCHECKED';
  const label = Object.hasOwn(STATUS_STYLES, rawStatus) ? rawStatus : 'UNCHECKED';
  return { label, ...STATUS_STYLES[label] };
}
