// Session State Type Definitions for ABI v1.4

export interface FigmaState {
    /** Metadata */
    version: string;
    lastSync: string; // ISO timestamp

    /** Active Context */
    activeContext: ActiveContext;

    /** Cached Design Tokens */
    cachedStyles: CachedStyles;

    /** Command History (Last 10) */
    recentCommands: CommandLog[];

    /** Metrics */
    metrics: StateMetrics;
}

export interface ActiveContext {
    frameId: string | null;
    frameName: string | null;
    pageId: string | null;
    pageName: string | null;
}

export interface CachedStyles {
    colors: CachedPaintStyle[];
    typography: CachedTextStyle[];
    fetchedAt: string; // ISO timestamp
    ttl: number; // milliseconds (default: 300000 = 5min)
}

export interface CachedPaintStyle {
    id: string;
    name: string;
    type: "PAINT";
    value: string; // Hex color (e.g., "#1a1a1a")
    description: string;
}

export interface CachedTextStyle {
    id: string;
    name: string;
    type: "TEXT";
    fontSize: number;
    fontFamily: string;
    fontWeight: number;
    description: string;
}

export interface CommandLog {
    timestamp: string; // ISO timestamp
    tool: string; // "create_node" | "read_selection" | "list_styles"
    status: "success" | "error" | "retried_success";
    duration: number; // milliseconds
    errorMessage?: string;
    retryCount?: number;
}

export interface StateMetrics {
    totalToolCalls: number;
    successfulCalls: number;
    failedCalls: number;
    avgResponseTime: number; // milliseconds
}

/** Default state when no file exists */
export function getDefaultState(): FigmaState {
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
