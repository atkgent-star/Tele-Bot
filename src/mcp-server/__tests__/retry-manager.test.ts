// Unit Tests for RetryManager

import { RetryManager } from '../retry/retry-manager.js';
import { jest } from '@jest/globals';

describe('RetryManager', () => {
    describe('constructor', () => {
        it('should create with default config', () => {
            const manager = new RetryManager();
            expect(manager).toBeInstanceOf(RetryManager);
        });

        it('should accept custom config', () => {
            const manager = new RetryManager({
                maxRetries: 5,
                initialDelay: 500,
            });
            expect(manager).toBeInstanceOf(RetryManager);
        });
    });

    describe('withRetry', () => {
        it('should return result on first success', async () => {
            const manager = new RetryManager();
            const fn = jest.fn<() => Promise<string>>().mockResolvedValue('success');

            const result = await manager.withRetry(fn, { toolName: 'test' });

            expect(result).toBe('success');
            expect(fn).toHaveBeenCalledTimes(1);
        });

        it('should retry on failure', async () => {
            const manager = new RetryManager({
                maxRetries: 3,
                initialDelay: 10, // Fast for testing
            });

            const fn = jest.fn<() => Promise<string>>()
                .mockRejectedValueOnce(new Error('Attempt 1 failed'))
                .mockRejectedValueOnce(new Error('Attempt 2 failed'))
                .mockResolvedValue('success');

            const result = await manager.withRetry(fn, { toolName: 'test' });

            expect(result).toBe('success');
            expect(fn).toHaveBeenCalledTimes(3);
        });

        it('should throw after max retries exhausted', async () => {
            const manager = new RetryManager({
                maxRetries: 2,
                initialDelay: 10,
            });

            const fn = jest.fn<() => Promise<string>>().mockRejectedValue(new Error('Always fails'));

            await expect(
                manager.withRetry(fn, { toolName: 'failing-tool' })
            ).rejects.toThrow('Failed after 2 attempts');

            expect(fn).toHaveBeenCalledTimes(2);
        });

        it('should include all error messages in aggregated error', async () => {
            const manager = new RetryManager({
                maxRetries: 2,
                initialDelay: 10,
            });

            const fn = jest.fn<() => Promise<string>>()
                .mockRejectedValueOnce(new Error('Error A'))
                .mockRejectedValueOnce(new Error('Error B'));

            try {
                await manager.withRetry(fn, { toolName: 'test' });
                fail('Expected error to be thrown');
            } catch (error: any) {
                expect(error.message).toContain('Error A');
                expect(error.message).toContain('Error B');
            }
        });

        it('should respect timeout per attempt', async () => {
            const manager = new RetryManager({
                maxRetries: 1,
                timeout: 50, // 50ms timeout
            });

            // Function that takes 200ms (longer than timeout)
            const fn = jest.fn<() => Promise<string>>().mockImplementation(
                () => new Promise(resolve => setTimeout(() => resolve('late'), 200))
            );

            await expect(
                manager.withRetry(fn, { toolName: 'slow-tool' })
            ).rejects.toThrow('Timeout');
        });

        it('should use exponential backoff', async () => {
            const manager = new RetryManager({
                maxRetries: 3,
                initialDelay: 100,
                backoffMultiplier: 2,
            });

            const start = Date.now();
            const fn = jest.fn<() => Promise<string>>()
                .mockRejectedValueOnce(new Error('1'))
                .mockRejectedValueOnce(new Error('2'))
                .mockResolvedValue('ok');

            await manager.withRetry(fn, { toolName: 'test' });
            const elapsed = Date.now() - start;

            // Should wait ~100ms + ~200ms = ~300ms total delay
            expect(elapsed).toBeGreaterThanOrEqual(250);
            expect(elapsed).toBeLessThan(600); // Allow more buffer
        });

        it('should throw when max total duration exceeded', async () => {
            const manager = new RetryManager({
                maxRetries: 10,
                initialDelay: 100,
                maxTotalDuration: 150, // 150ms total max
            });

            const fn = jest.fn<() => Promise<string>>().mockRejectedValue(new Error('fail'));

            await expect(
                manager.withRetry(fn, { toolName: 'test' })
            ).rejects.toThrow('Max retry duration exceeded');
        });
    });
});
