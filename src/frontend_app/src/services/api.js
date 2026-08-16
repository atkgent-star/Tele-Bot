import axios from 'axios';

// Because Vite proxy maps /api to http://127.0.0.1:8888/api
const api = axios.create({
  baseURL: '/api',
  headers: {
    'Content-Type': 'application/json',
  },
});

export const getBotConfig = () => api.get('/bot/config');
export const saveBotConfig = (data) => api.post('/bot/config', data);
export const testBotConnection = () => api.post('/bot/test');
export const saveCronSchedule = (data) => api.post('/settings/cron', data);
export const getScheduleSettings = () => api.get('/settings/schedule');
export const saveScheduleSettings = (data) => api.post('/settings/schedule', data);
export const getPayoutSettings = () => api.get('/settings/payout');
export const savePayoutSettings = (data) => api.post('/settings/payout', data);
export const getAutoTrainConfig = () => api.get('/settings/autotrain');
export const saveAutoTrainConfig = (data) => api.post('/settings/autotrain', data);

export const triggerScrape = (data) => api.post('/pipeline/scrape', data);
export const triggerTrain = (data) => api.post('/pipeline/train', data);
export const triggerCloudTrain = (data) => api.post('/pipeline/train_cloud', data);
export const getCloudStatus = () => api.get('/pipeline/cloud_status');
export const triggerInference = () => api.post('/pipeline/trigger', { mode: 'daily' });
export const stopPipeline = () => api.post('/pipeline/stop');

export const getPipelineStatus = () => api.get('/pipeline/status');
export const getDailyGrades = (date) => api.get('/grading/daily', { params: { date } });
export const getGradingHistory = () => api.get('/grading/history');
export const triggerGrading = (date) => api.post('/grading/run', { date });
export const getLatestPredictions = () => api.get('/predictions/latest');

export const getLeaderboard = () => api.get('/leaderboard');
export const getSystemDefenses = () => api.get('/system/defenses');
export const resetB3Defense = () => api.post('/defenses/b3/reset');
export const getSystemStats = () => api.get('/system/stats');
export const getAllocatorStatus = () => api.get('/allocator/status');
export const getAgentsLifecycle = () => api.get('/agents/lifecycle');
export const getConfidenceStatus = () => api.get('/confidence-status');
export const getVltkSignals = (date) => api.get('/vltk/signals', { params: { date } });

export default api;
