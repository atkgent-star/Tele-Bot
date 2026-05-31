// Retry Configuration Types
export const DEFAULT_RETRY_CONFIG = {
    maxRetries: 3,
    initialDelay: 1000, // 1s
    backoffMultiplier: 1.5, // Exponential: 1s, 1.5s, 2.25s
    timeout: 5000, // 5s per attempt
    maxTotalDuration: 15000, // 15s total
};
