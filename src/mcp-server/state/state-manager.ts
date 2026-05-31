// State Manager - Central state management for ABI v1.4

import type { FigmaState, ActiveContext, CachedStyles, CommandLog, CachedPaintStyle, CachedTextStyle } from "../types/figma-state.js";
import { getDefaultState } from "../types/figma-state.js";
import { StateFile } from "./state-file.js";
import { CacheValidator } from "./cache-validator.js";

export class StateManager {
    private state: FigmaState;
    private stateFile: StateFile;
    private cacheValidator: CacheValidator;

    constructor(filePath?: string) {
        this.stateFile = new StateFile(filePath);
        this.cacheValidator = new CacheValidator();
        this.state = this.load();
    }

    /**
     * Load state from file or create default
     */
    load(): FigmaState {
        const state = this.stateFile.read();
        console.error(`[StateManager] Loaded state from ${this.stateFile.getPath()}`);
        return state;
    }

    /**
     * Save current state to file
     */
    save(): void {
        this.state.lastSync = new Date().toISOString();
        this.stateFile.write(this.state);
    }

    /**
     * Get cached styles (returns null if expired or empty)
     */
    getCachedStyles(): CachedStyles | null {
        if (this.cacheValidator.shouldRefresh(this.state.cachedStyles)) {
            return null; // Cache expired or empty
        }
        return this.state.cachedStyles;
    }

    /**
     * Set cached styles with new data
     */
    setCachedStyles(colors: CachedPaintStyle[], typography: CachedTextStyle[]): void {
        this.state.cachedStyles = {
            colors,
            typography,
            fetchedAt: new Date().toISOString(),
            ttl: 300000, // 5 minutes
        };
        this.save();
    }

    /**
     * Clear cache (force refresh)
     */
    clearCache(): void {
        this.state.cachedStyles = {
            colors: [],
            typography: [],
            fetchedAt: new Date().toISOString(),
            ttl: 300000,
        };
        this.save();
    }

    /**
     * Get active context
     */
    getActiveContext(): ActiveContext {
        return this.state.activeContext;
    }

    /**
     * Set active context (save frameId for later use)
     */
    setActiveContext(context: Partial<ActiveContext>): void {
        this.state.activeContext = {
            ...this.state.activeContext,
            ...context,
        };
        this.save();
    }

    /**
     * Clear active context
     */
    clearContext(): void {
        this.state.activeContext = {
            frameId: null,
            frameName: null,
            pageId: null,
            pageName: null,
        };
        this.save();
    }

    /**
     * Log a command to history (circular buffer, max 10)
     */
    logCommand(log: CommandLog): void {
        this.state.recentCommands.unshift(log);

        // Keep only last 10
        if (this.state.recentCommands.length > 10) {
            this.state.recentCommands = this.state.recentCommands.slice(0, 10);
        }

        // Update metrics
        this.state.metrics.totalToolCalls++;
        if (log.status === "success" || log.status === "retried_success") {
            this.state.metrics.successfulCalls++;
        } else {
            this.state.metrics.failedCalls++;
        }

        // Update avg response time (moving average)
        const { totalToolCalls, avgResponseTime } = this.state.metrics;
        this.state.metrics.avgResponseTime =
            (avgResponseTime * (totalToolCalls - 1) + log.duration) / totalToolCalls;

        this.save();
    }

    /**
     * Get command history (last 10)
     */
    getCommandHistory(): CommandLog[] {
        return this.state.recentCommands;
    }

    /**
     * Get metrics
     */
    getMetrics() {
        return this.state.metrics;
    }

    /**
     * Get full state (for debugging)
     */
    getState(): FigmaState {
        return this.state;
    }
}
