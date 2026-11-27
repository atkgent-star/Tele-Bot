import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';

vi.mock('../services/api', () => ({
  getAutoTrainConfig: vi.fn(),
  saveAutoTrainConfig: vi.fn(),
  triggerTrain: vi.fn(),
  triggerCloudTrain: vi.fn(),
  stopPipeline: vi.fn(),
  getCloudStatus: vi.fn(),
  getCloudShardsDetail: vi.fn(),
  resetCloudTrainLock: vi.fn(),
}));
vi.mock('./MlAuditHub', () => ({ default: () => null }));

import AutoTrainManager from './AutoTrainManager';
import {
  getAutoTrainConfig,
  getCloudShardsDetail,
  getCloudStatus,
  resetCloudTrainLock,
  saveAutoTrainConfig,
  triggerCloudTrain,
} from '../services/api';

const config = {
  full_train: { enabled: true, start_hour: 3, start_minute: 0, end_hour: 7, end_minute: 0, cpu_limit_pct: 70 },
  background_train: { enabled: false, cpu_limit_pct: 25 },
  cloud_train: {
    enabled: false,
    n_trials: 10,
    max_hours: 1,
    auto_promote_green: false,
    cadence_days: 14,
    drift_cooldown_days: 7,
  },
  models: ['m1_match2'],
};

beforeEach(() => {
  vi.clearAllMocks();
  getAutoTrainConfig.mockResolvedValue({ data: config });
  getCloudShardsDetail.mockResolvedValue({ data: { success: true, shards: [] } });
  saveAutoTrainConfig.mockResolvedValue({ data: { success: true } });
  resetCloudTrainLock.mockResolvedValue({ data: { success: true } });
});

describe('AutoTrain Cloud Push gate', () => {
  it('keeps both Push buttons disabled while backend status is unknown', async () => {
    getCloudStatus.mockRejectedValue(new Error('offline'));
    render(<AutoTrainManager />);
    await waitFor(() => expect(getCloudStatus).toHaveBeenCalled());
    expect(screen.getByRole('button', { name: /Push To Cloud GPU/i }).disabled).toBe(true);
    expect(screen.getByRole('button', { name: /Bắn Lệnh Train Lên Cloud Ngay/i }).disabled).toBe(true);
    expect(triggerCloudTrain).not.toHaveBeenCalled();
  });

  it('blocks ambiguous submit and enables Push only after COMPLETE', async () => {
    getCloudStatus.mockResolvedValueOnce({ data: { dispatch_status: 'SUBMIT_UNKNOWN' } });
    render(<AutoTrainManager />);
    const push = screen.getByRole('button', { name: /Push To Cloud GPU/i });
    await waitFor(() => expect(push.title).toMatch(/reconcile/i));
    expect(push.disabled).toBe(true);
  });

  it('allows Push when backend confirms idle COMPLETE', async () => {
    getCloudStatus.mockResolvedValue({ data: { dispatch_status: 'COMPLETE', status: 'NOT_FOUND' } });
    render(<AutoTrainManager />);
    await waitFor(() => expect(screen.getByRole('button', { name: /Push To Cloud GPU/i }).disabled).toBe(false));
    expect(screen.getByRole('button', { name: /Bắn Lệnh Train Lên Cloud Ngay/i }).disabled).toBe(false);
  });

  it('sends the Frontend Auto choice with the Cloud dispatch intent', async () => {
    getAutoTrainConfig.mockResolvedValue({
      data: { ...config, cloud_train: { ...config.cloud_train, auto_promote_green: true } }
    });
    getCloudStatus.mockResolvedValue({ data: { dispatch_status: 'COMPLETE', status: 'NOT_FOUND' } });
    triggerCloudTrain.mockResolvedValue({ data: { success: true, job_id: 'isolated-shard' } });
    render(<AutoTrainManager />);
    const push = screen.getByRole('button', { name: /Push To Cloud GPU/i });
    await waitFor(() => expect(push.disabled).toBe(false));
    fireEvent.click(push);
    await waitFor(() => expect(triggerCloudTrain).toHaveBeenCalledWith(
      expect.objectContaining({ promotion_mode: 'auto' })
    ));
  });
});

describe('AutoTrain Sprint 61 fixes', () => {
  it('excludes the 5 deleted Tier-3 models and updates CPCV badge + telemetry pill', async () => {
    getCloudStatus.mockResolvedValue({ data: { dispatch_status: 'COMPLETE', status: 'NOT_FOUND' } });
    render(<AutoTrainManager />);
    await waitFor(() => expect(getAutoTrainConfig).toHaveBeenCalled());

    for (const removed of ['vip_ensemble', 'de', 'xien', 'l3_cang', '3_cang']) {
      expect(screen.queryByText(removed)).toBeNull();
    }
    expect(screen.queryByText(/CPCV/i)).toBeNull();
    expect(screen.getByText(/WFO.*Blind Vault/i)).toBeTruthy();
    expect(screen.getByText(/v5\.3\/60\.1/i)).toBeTruthy();
    expect(screen.getByText(/\/model/i)).toBeTruthy();
  });

  it('supports independent Local/Cloud model selection, overlap warning, cooldown save & empty cloud fail-closed', async () => {
    getAutoTrainConfig.mockResolvedValue({
      data: {
        ...config,
        models: ['m1_match2'],
        cloud_train: { ...config.cloud_train, selected_models: ['m1_match2', 'm2_match2'] },
      },
    });
    getCloudStatus.mockResolvedValue({ data: { dispatch_status: 'COMPLETE', status: 'NOT_FOUND' } });
    render(<AutoTrainManager />);
    await waitFor(() => expect(screen.getByText(/Trùng.*Local.*Cloud/i)).toBeTruthy());

    const cooldownInput = document.getElementById('cloud-drift-cooldown-input');
    expect(cooldownInput).toBeTruthy();
    fireEvent.change(cooldownInput, { target: { value: '5' } });

    const cloudM1 = screen.getByTestId('cloud-toggle-m1_match2');
    const cloudM2 = screen.getByTestId('cloud-toggle-m2_match2');
    fireEvent.click(cloudM1);
    fireEvent.click(cloudM2);

    // Empty Cloud list disables Cloud Push buttons fail-closed
    expect(screen.getByRole('button', { name: /Push To Cloud GPU/i }).disabled).toBe(true);

    // Re-select m2_match2 for Cloud only -> saves both arrays and cooldown
    fireEvent.click(cloudM2);
    expect(screen.getByRole('button', { name: /Push To Cloud GPU/i }).disabled).toBe(false);

    fireEvent.click(screen.getAllByRole('button', { name: /Lưu Cấu Hình/i })[0]);
    await waitFor(() => expect(saveAutoTrainConfig).toHaveBeenCalledWith(
      expect.objectContaining({
        models: ['m1_match2'],
        cloud_train: expect.objectContaining({
          selected_models: ['m2_match2'],
          drift_cooldown_days: 5,
        }),
      })
    ));
  });

  it('renders Emergency Reset Cloud Lock button, configError, cloudStatus.error, and unique shard IDs', async () => {
    getAutoTrainConfig.mockRejectedValueOnce(new Error('Config API 500'));
    getCloudStatus.mockResolvedValue({
      data: {
        dispatch_status: 'COMPLETE',
        status: 'FAILED',
        error: 'Kaggle timeout exceeded',
      },
    });
    getCloudShardsDetail.mockResolvedValue({
      data: {
        success: true,
        shards: [
          { shard_id: 's1', status: 'FAILED', models: ['m1_match2'] },
          { shard_id: 's2', status: 'FAILED', models: ['m2_match2'] },
        ],
      },
    });
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValueOnce(true);

    render(<AutoTrainManager />);
    await waitFor(() => expect(screen.getByText(/Config API 500/)).toBeTruthy());
    expect(screen.getByText(/Kaggle timeout exceeded/)).toBeTruthy();

    const cards = screen.getAllByTestId('shard-progress-card');
    expect(cards.map(c => c.id)).toEqual(['shard-progress-card-1', 'shard-progress-card-2']);

    const resetBtn = screen.getByRole('button', { name: /Reset Cloud Lock/i });
    fireEvent.click(resetBtn);
    await waitFor(() => expect(resetCloudTrainLock).toHaveBeenCalledTimes(1));
    confirmSpy.mockRestore();
  });
});
