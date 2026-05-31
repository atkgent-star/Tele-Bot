// Retry Configuration Types

export interface RetryConfig {
    maxRetries: number;
    initialDelay: number; // milliseconds
    backoffMultiplier: number;
    timeout: number; // per-attempt timeout
    maxTotalDuration: number; // total max duration for all retries
}

export const DEFAULT_RETRY_CONFIG: RetryConfig = {
    maxRetries: 3,
    initialDelay: 1000, // 1s
    backoffMultiplier: 1.5, // Exponential: 1s, 1.5s, 2.25s
    timeout: 5000, // 5s per attempt
    maxTotalDuration: 15000, // 15s total
};

export interface RetryContext {
    toolName: string;
    payload: any;
    currentAttempt: number;
    errors: Error[];
}
