// Session State Type Definitions for ABI v1.4
/** Default state when no file exists */
export function getDefaultState() {
    return {
        version: "1.4.0",
        lastSync: new Date().toISOString(),
        activeContext: {
            frameId: null,
            frameName: null,
            pageId: null,
            pageName: null,
        },
        cachedStyles: {
            colors: [],
            typography: [],
            fetchedAt: new Date().toISOString(),
            ttl: 300000, // 5 minutes
        },
        recentCommands: [],
        metrics: {
            totalToolCalls: 0,
            successfulCalls: 0,
            failedCalls: 0,
            avgResponseTime: 0,
        },
    };
}
