import { describe, expect, test } from 'vitest';
import { getAuditStatus } from '../src/utils/auditStatus';

describe('ML Audit Hub status', () => {
  test.each(['STALE', 'UNCHECKED', undefined])('does not color %s as PASS', (status) => {
    const badge = getAuditStatus({ verdict: status });
    expect(badge.label).not.toBe('PASS');
    expect(badge.dotClass).not.toBe('bg-emerald-400');
  });

  test('colors explicit PASS green', () => {
    expect(getAuditStatus({ verdict: 'PASS' }).dotClass).toBe('bg-emerald-400');
  });
});
