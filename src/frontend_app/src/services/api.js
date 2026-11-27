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
export const testBotConnection = (target = 'ALL') => api.post('/bot/test', { target });
export const saveCronSchedule = (data) => api.post('/settings/cron', data);
export const getScheduleSettings = () => api.get('/settings/schedule');
export const saveScheduleSettings = (data) => api.post('/settings/schedule', data);
export const getPayoutSettings = () => api.get('/settings/payout');
export const savePayoutSettings = (data) => api.post('/settings/payout', data);
export const getAutoTrainConfig = () => api.get('/settings/autotrain');
export const saveAutoTrainConfig = (data) => api.post('/settings/autotrain', data);
export const getTradeChampions = () => api.get('/settings/trade-champions');
export const saveTradeChampions = (data) => api.post('/settings/trade-champions', data);

export const triggerScrape = (data) => api.post('/pipeline/scrape', data);
export const triggerTrain = (data) => api.post('/pipeline/train', data);
export const triggerCloudTrain = (data) => api.post('/pipeline/train_cloud', data);
export const getCloudStatus = () => api.get('/pipeline/cloud_status');
export const resetCloudTrainLock = () => api.post('/cloud-train/reset-lock');
export const triggerInference = () => api.post('/pipeline/trigger', { mode: 'daily' });
export const stopPipeline = () => api.post('/pipeline/stop');

export const getPipelineStatus = () => api.get('/pipeline/status');
export const getDailyGrades = (date) => api.get('/grading/daily', { params: { date } });
export const getGradingHistory = () => api.get('/grading/history');
export const triggerGrading = (date) => api.post('/grading/run', { date });
export const getLatestPredictions = () => api.get('/predictions/latest');

export const getLeaderboard = (includeReserve = false, payoutMode = 'offline', forceRefresh = false) => 
  api.get('/leaderboard', { params: { include_reserve: includeReserve, payout_mode: payoutMode, force_refresh: forceRefresh } });
export const getSystemDefenses = () => api.get('/system/defenses');
export const resetB3Defense = () => api.post('/defenses/b3/reset');
export const getSystemStats = () => api.get('/system/stats');
export const getAllocatorStatus = () => api.get('/allocator/status');
export const getAgentsLifecycle = () => api.get('/agents/lifecycle');
export const getConfidenceStatus = () => api.get('/confidence-status');
export const getVltkSignals = (date) => api.get('/vltk/signals', { params: { date } });
export const getMlopsPipelineStatus = () => api.get('/pipeline/mlops-pipeline-status');
export const triggerRunAudit = () => api.post('/pipeline/run-audit');
export const getCloudShardsDetail = () => api.get('/pipeline/cloud-shards');
export const getStagingCandidates = () => api.get('/pipeline/staging-candidates');
export const promoteCandidate = (candidate_id) => api.post('/pipeline/promote-candidate', { candidate_id });
export const rejectCandidate = (candidate_id, reason) => api.post('/pipeline/reject-candidate', { candidate_id, reason });
export const triggerEvaluateRealityGap = (candidate_id, days = 90) => api.post('/pipeline/evaluate-reality-gap', { candidate_id, days });
export const triggerAutonomousCycle = (mode = 'auto') => api.post('/pipeline/run-autonomous-cycle', { mode });
export const triggerInstantHarvest = () => api.post('/pipeline/harvest-now');
export const deleteChampion = (candidate_id, reason) => api.post('/pipeline/delete-champion', { candidate_id, reason });
export const getTop2SniperDriftReport = () => api.get('/top2-sniper/drift-report');

// Sprint 59 Portfolio APIs
export const getPortfolioStatus = (portfolio_id = 'PF_MB_x7') => api.get('/portfolio/status', { params: { portfolio_id } });
export const getPortfolioSummary = () => api.get('/portfolio/summary');
export const getPortfolioAuditReport = (portfolio_id = 'PF_MB_x7') => api.get('/portfolio/audit-report', { params: { portfolio_id } });
export const getPortfolioSensitivity = (portfolio_id = 'PF_MB_x7') => api.get('/portfolio/sensitivity', { params: { portfolio_id } });
export const getPortfolioBenchmark = (portfolio_id = 'PF_MB_x7') => api.get('/portfolio/benchmark', { params: { portfolio_id } });
export const togglePortfolioKillSwitch = (portfolio_id, active, reason) => api.post('/portfolio/kill-switch', { portfolio_id, active, reason });

export default api;

