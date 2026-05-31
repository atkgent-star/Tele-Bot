// Retry Manager for Auto-Healing
import { DEFAULT_RETRY_CONFIG } from "../types/retry-config.js";
export class RetryManager {
    config;
    constructor(config = {}) {
        this.config = { ...DEFAULT_RETRY_CONFIG, ...config };
    }
    /**
     * Wrap a function with retry logic
     * @param fn Function to retry
     * @param context Retry context (tool name, payload)
     * @returns Promise with result or error
     */
    async withRetry(fn, context) {
        const startTime = Date.now();
        const errors = [];
        for (let attempt = 1; attempt <= this.config.maxRetries; attempt++) {
            // Check total duration
            if (Date.now() - startTime > this.config.maxTotalDuration) {
                throw new Error(`Max retry duration exceeded (${this.config.maxTotalDuration}ms)`);
            }
            try {
                console.error(`[Retry] ${context.toolName} attempt ${attempt}/${this.config.maxRetries}`);
                // Execute function with per-attempt timeout
                const result = await this.withTimeout(fn(), this.config.timeout);
                if (attempt > 1) {
                    console.error(`[Retry] ${context.toolName} succeeded on attempt ${attempt}`);
                }
                return result;
            }
            catch (error) {
                errors.push(error);
                console.error(`[Retry] ${context.toolName} attempt ${attempt} failed:`, error.message);
                // Don't sleep after last attempt
                if (attempt < this.config.maxRetries) {
                    const delay = this.calculateDelay(attempt);
                    console.error(`[Retry] Waiting ${delay}ms before next attempt`);
                    await this.sleep(delay);
                }
            }
        }
        // All retries exhausted
        const aggregatedError = new Error(`Failed after ${this.config.maxRetries} attempts. Errors: ${errors.map(e => e.message).join(", ")}`);
        throw aggregatedError;
    }
    /**
     * Calculate exponential backoff delay
     */
    calculateDelay(attempt) {
        return Math.floor(this.config.initialDelay * Math.pow(this.config.backoffMultiplier, attempt - 1));
    }
    /**
     * Wrap promise with timeout
     */
    withTimeout(promise, timeout) {
        return Promise.race([
            promise,
            new Promise((_, reject) => setTimeout(() => reject(new Error("Timeout")), timeout)),
        ]);
    }
    /**
     * Sleep utility
     */
    sleep(ms) {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }
}
