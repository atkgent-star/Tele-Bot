import fs from 'node:fs';
import path from 'node:path';
import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';

vi.mock('../services/api', () => ({
  getMlopsPipelineStatus: vi.fn(),
  triggerRunAudit: vi.fn(),
  getStagingCandidates: vi.fn(),
  promoteCandidate: vi.fn(),
  rejectCandidate: vi.fn(),
  triggerEvaluateRealityGap: vi.fn(),
  triggerAutonomousCycle: vi.fn(),
  triggerInstantHarvest: vi.fn(),
  getAutoTrainConfig: vi.fn(),
  getTop2SniperDriftReport: vi.fn(),
  getPortfolioAuditReport: vi.fn(),
  getPortfolioSensitivity: vi.fn(),
}));

import MlAuditHub from './MlAuditHub';
import {
  getAutoTrainConfig,
  getMlopsPipelineStatus,
  getPortfolioAuditReport,
  getPortfolioSensitivity,
  getStagingCandidates,
  getTop2SniperDriftReport,
} from '../services/api';

const baseAudit = {
  production_safe: true,
  verdict: 'PROMOTED',
  oos_window: '2026-08-01 → 2026-10-30',
  oos_metrics: { net_pnl: 500000, true_roi: 12.5, max_dd: -100000, sharpe: 1.8 },
  forward_metrics: { net_pnl: 150000, active_days: 14, max_dd: -20000 },
};

const baseSens = {
  total_cells: 27,
  positive_cells: 24,
  pass_ratio: 24 / 27,
  pass: true,
  median_pnl: 350000,
  candidate_pnl: 400000,
};

async function flushAsync() {
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  getAutoTrainConfig.mockResolvedValue({ data: { cloud_train: { auto_promote_green: false } } });
  getMlopsPipelineStatus.mockResolvedValue({ data: { reality_gap_results: [] } });
  getStagingCandidates.mockResolvedValue({
    data: {
      candidates: [
        {
          candidate_id: 'cand_synth',
          model_name: 'm1_match2',
          gene_hash: 'abc1234',
          pnl: 250000,
          roi: 10.2,
          max_drawdown: -50000,
          win_rate: 54.0,
          audit_status: 'PASS',
          has_weights: true,
          inference_mode: 'SYNTHETIC_FALLBACK',
        },
      ],
    },
  });
  getTop2SniperDriftReport.mockResolvedValue({ data: { status: 'OK', actual_roi_pct: 5.2, roi_gap_pct: 1.1 } });
  getPortfolioAuditReport.mockResolvedValue({ data: baseAudit });
  getPortfolioSensitivity.mockResolvedValue({ data: { sensitivity: baseSens } });
});

afterEach(() => {
  vi.useRealTimers();
});

describe('MlAuditHub Sprint 61 fixes', () => {
  it('blocks approve button for SYNTHETIC_FALLBACK candidates just like SYNTHESIZED_PLACEHOLDER', async () => {
    render(<MlAuditHub />);
    await flushAsync();

    const btn = document.getElementById('btn-promote-candidate');
    expect(btn).toBeTruthy();
    expect(btn.disabled).toBe(true);
    expect(screen.getByText(/Dữ liệu tổng hợp/i)).toBeTruthy();
  });

  it('keeps selectedPortfolio (PF_MB_x2) across 8s polling interval without stale closure reset', async () => {
    vi.useFakeTimers();
    render(<MlAuditHub />);
    await flushAsync();

    fireEvent.click(screen.getByRole('button', { name: 'PF_MB_x2' }));
    await flushAsync();

    getPortfolioAuditReport.mockClear();
    await act(async () => {
      vi.advanceTimersByTime(8100);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(getPortfolioAuditReport).toHaveBeenCalledWith('PF_MB_x2');
    expect(getPortfolioAuditReport).not.toHaveBeenCalledWith('PF_MB_x7');
  });

  it('renders 0/27 red cells when positive_cells is 0 (no || 27 fallback)', async () => {
    getPortfolioSensitivity.mockResolvedValue({
      data: {
        sensitivity: {
          total_cells: 27,
          positive_cells: 0,
          pass_ratio: 0,
          pass: false,
          median_pnl: -100,
          candidate_pnl: -100,
        },
      },
    });

    render(<MlAuditHub />);
    await flushAsync();

    expect(screen.getAllByText(/0\s*\/\s*27/).length).toBeGreaterThanOrEqual(1);
    const cell1 = screen.getByTitle(/Ô #1:/);
    expect(cell1.className).toContain('bg-rose-500/20');
    expect(cell1.title).toContain('Net PnL <= 0');
  });

  it('renders dynamic OOS window and correct MB Top2 1:80 payout subtitle', async () => {
    render(<MlAuditHub />);
    await flushAsync();

    expect(screen.getByText(/2026-08-01 → 2026-10-30/)).toBeTruthy();
    expect(screen.queryByText(/2026-06-11 → 2026-09-08/)).toBeNull();
    expect(screen.getByText(/Top2 \(1 ăn 80/i)).toBeTruthy();
    expect(screen.queryByText(/Top2 \(1 ăn 70\)/i)).toBeNull();
  });

  it('fixes the Chuộc sách policy typo to Chính sách policy', () => {
    const src = fs.readFileSync(path.resolve(__dirname, './MlAuditHub.jsx'), 'utf8');
    expect(src).toContain('Chính sách policy');
    expect(src).not.toContain('Chuộc sách policy');
  });
});
