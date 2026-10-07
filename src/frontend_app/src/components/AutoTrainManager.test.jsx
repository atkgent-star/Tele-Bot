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
}));
vi.mock('./MlAuditHub', () => ({ default: () => null }));

import AutoTrainManager from './AutoTrainManager';
import { getAutoTrainConfig, getCloudStatus, getCloudShardsDetail, triggerCloudTrain } from '../services/api';

const config = {
  full_train: { start_hour: 3, start_minute: 0, end_hour: 7, end_minute: 0 },
  background_train: { enabled: false },
  cloud_train: { enabled: false, n_trials: 10, max_hours: 1, auto_promote_green: false },
  models: ['m1_match2'],
};

beforeEach(() => {
  vi.clearAllMocks();
  getAutoTrainConfig.mockResolvedValue({ data: config });
  getCloudShardsDetail.mockResolvedValue({ data: { success: true, shards: [] } });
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
