// Unit Tests for CacheValidator

import { CacheValidator } from '../state/cache-validator.js';
import type { CachedStyles, CachedPaintStyle, CachedTextStyle } from '../types/figma-state.js';

describe('CacheValidator', () => {
    let validator: CacheValidator;

    beforeEach(() => {
        validator = new CacheValidator();
    });

    describe('shouldRefresh', () => {
        it('should return true for empty cache', () => {
            const cache: CachedStyles = {
                colors: [],
                typography: [],
                fetchedAt: new Date().toISOString(),
                ttl: 300000,
            };
            expect(validator.shouldRefresh(cache)).toBe(true);
        });

        it('should return false for valid cache within TTL', () => {
            const colors: CachedPaintStyle[] = [
                { id: '1', name: 'Primary', type: 'PAINT', value: '#000', description: '' }
            ];
            const cache: CachedStyles = {
                colors,
                typography: [],
                fetchedAt: new Date().toISOString(), // Just now
                ttl: 300000, // 5 minutes
            };
            expect(validator.shouldRefresh(cache)).toBe(false);
        });

        it('should return true for expired cache', () => {
            const expiredTime = new Date(Date.now() - 400000).toISOString(); // 6+ minutes ago
            const colors: CachedPaintStyle[] = [
                { id: '1', name: 'Primary', type: 'PAINT', value: '#000', description: '' }
            ];
            const cache: CachedStyles = {
                colors,
                typography: [],
                fetchedAt: expiredTime,
                ttl: 300000, // 5 minutes TTL
            };
            expect(validator.shouldRefresh(cache)).toBe(true);
        });

        it('should return false for cache at exactly TTL boundary', () => {
            // Cache fetched exactly 4.9 minutes ago (just under 5 min TTL)
            const almostExpiredTime = new Date(Date.now() - 294000).toISOString();
            const colors: CachedPaintStyle[] = [
                { id: '1', name: 'Color', type: 'PAINT', value: '#fff', description: '' }
            ];
            const cache: CachedStyles = {
                colors,
                typography: [],
                fetchedAt: almostExpiredTime,
                ttl: 300000,
            };
            expect(validator.shouldRefresh(cache)).toBe(false);
        });

        it('should handle cache with typography but no colors', () => {
            const typography: CachedTextStyle[] = [
                { id: '1', name: 'Body', type: 'TEXT', fontFamily: 'Arial', fontSize: 16, fontWeight: 400, description: '' }
            ];
            const cache: CachedStyles = {
                colors: [],
                typography,
                fetchedAt: new Date().toISOString(),
                ttl: 300000,
            };
            // Has typography, so not empty
            expect(validator.shouldRefresh(cache)).toBe(false);
        });
    });
});
