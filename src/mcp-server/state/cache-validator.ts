// Cache Validation Logic

export class CacheValidator {
    /**
     * Check if cached data is expired based on TTL
     * @param fetchedAt ISO timestamp when data was fetched
     * @param ttl Time-to-live in milliseconds
     * @returns true if expired, false if still valid
     */
    isExpired(fetchedAt: string, ttl: number): boolean {
        const fetchedTime = new Date(fetchedAt).getTime();
        const now = Date.now();
        const age = now - fetchedTime;
        return age > ttl;
    }

    /**
     * Check if cached styles should be refreshed
     * @param cachedStyles Cached styles object
     * @returns true if should refresh, false if cache is valid
     */
    shouldRefresh(cachedStyles: { fetchedAt: string; ttl: number; colors: any[]; typography: any[] }): boolean {
        // Empty cache = should refresh
        if (cachedStyles.colors.length === 0 && cachedStyles.typography.length === 0) {
            return true;
        }

        // Expired cache = should refresh
        return this.isExpired(cachedStyles.fetchedAt, cachedStyles.ttl);
    }
}
