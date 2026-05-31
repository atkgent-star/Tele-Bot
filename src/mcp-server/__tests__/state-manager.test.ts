// Unit Tests for StateManager

import { StateManager } from '../state/state-manager.js';
import type { CommandLog, CachedPaintStyle, CachedTextStyle } from '../types/figma-state.js';
import * as fs from 'fs';
import * as path from 'path';
import * as os from 'os';

describe('StateManager', () => {
    let stateManager: StateManager;
    let tempFilePath: string;

    beforeEach(() => {
        // Create a unique temp file for each test
        tempFilePath = path.join(os.tmpdir(), `test-state-${Date.now()}.json`);
        stateManager = new StateManager(tempFilePath);
    });

    afterEach(() => {
        // Cleanup temp file
        if (fs.existsSync(tempFilePath)) {
            fs.unlinkSync(tempFilePath);
        }
    });

    describe('constructor', () => {
        it('should create StateManager with default state', () => {
            expect(stateManager).toBeInstanceOf(StateManager);
            const state = stateManager.getState();
            expect(state).toBeDefined();
            expect(state.version).toBe('1.4.0');
        });

        it('should load state from file if exists', () => {
            // Save initial state
            stateManager.setActiveContext({ frameId: 'test-123' });

            // Create new manager with same file
            const newManager = new StateManager(tempFilePath);
            expect(newManager.getActiveContext().frameId).toBe('test-123');
        });
    });

    describe('getCachedStyles / setCachedStyles', () => {
        it('should return null when cache is empty', () => {
            const cached = stateManager.getCachedStyles();
            expect(cached).toBeNull();
        });

        it('should store and retrieve cached styles', () => {
            const colors: CachedPaintStyle[] = [
                { id: '1', name: 'Primary', type: 'PAINT', value: '#667eea', description: 'Primary color' }
            ];
            const typography: CachedTextStyle[] = [
                { id: '2', name: 'Heading', type: 'TEXT', fontFamily: 'Inter', fontSize: 24, fontWeight: 700, description: 'Heading style' }
            ];

            stateManager.setCachedStyles(colors, typography);
            const cached = stateManager.getCachedStyles();

            expect(cached).not.toBeNull();
            expect(cached!.colors).toHaveLength(1);
            expect(cached!.colors[0].value).toBe('#667eea');
            expect(cached!.typography).toHaveLength(1);
        });

        it('should set TTL of 5 minutes (300000ms)', () => {
            stateManager.setCachedStyles([], []);
            // clearCache sets empty arrays with TTL
            stateManager.clearCache();
            const state = stateManager.getState();
            expect(state.cachedStyles.ttl).toBe(300000);
        });
    });

    describe('clearCache', () => {
        it('should clear cached styles', () => {
            const colors: CachedPaintStyle[] = [
                { id: '1', name: 'Color', type: 'PAINT', value: '#fff', description: '' }
            ];
            stateManager.setCachedStyles(colors, []);

            stateManager.clearCache();

            // After clearCache, cache should be empty
            const state = stateManager.getState();
            expect(state.cachedStyles.colors).toHaveLength(0);
            expect(state.cachedStyles.typography).toHaveLength(0);
        });
    });

    describe('activeContext', () => {
        it('should get default active context', () => {
            const context = stateManager.getActiveContext();
            expect(context.frameId).toBeNull();
            expect(context.pageName).toBeNull();
        });

        it('should set partial active context', () => {
            stateManager.setActiveContext({ frameId: 'frame-123', frameName: 'Login' });

            const context = stateManager.getActiveContext();
            expect(context.frameId).toBe('frame-123');
            expect(context.frameName).toBe('Login');
            expect(context.pageId).toBeNull(); // Not set, should remain null
        });

        it('should merge active context on update', () => {
            stateManager.setActiveContext({ frameId: 'frame-1' });
            stateManager.setActiveContext({ pageId: 'page-1' });

            const context = stateManager.getActiveContext();
            expect(context.frameId).toBe('frame-1');
            expect(context.pageId).toBe('page-1');
        });

        it('should clear context', () => {
            stateManager.setActiveContext({ frameId: 'frame-1', pageName: 'Home' });
            stateManager.clearContext();

            const context = stateManager.getActiveContext();
            expect(context.frameId).toBeNull();
            expect(context.pageName).toBeNull();
        });
    });

    describe('logCommand', () => {
        it('should log a command to history', () => {
            const log: CommandLog = {
                tool: 'create_node',
                timestamp: new Date().toISOString(),
                duration: 150,
                status: 'success',
            };

            stateManager.logCommand(log);

            const history = stateManager.getCommandHistory();
            expect(history).toHaveLength(1);
            expect(history[0].tool).toBe('create_node');
        });

        it('should keep only last 10 commands', () => {
            for (let i = 0; i < 15; i++) {
                stateManager.logCommand({
                    tool: `tool-${i}`,
                    timestamp: new Date().toISOString(),
                    duration: 100,
                    status: 'success',
                });
            }

            const history = stateManager.getCommandHistory();
            expect(history).toHaveLength(10);
            expect(history[0].tool).toBe('tool-14'); // Most recent
            expect(history[9].tool).toBe('tool-5');  // Oldest
        });

        it('should update metrics on success', () => {
            stateManager.logCommand({
                tool: 'read_selection',
                timestamp: new Date().toISOString(),
                duration: 200,
                status: 'success',
            });

            const metrics = stateManager.getMetrics();
            expect(metrics.totalToolCalls).toBe(1);
            expect(metrics.successfulCalls).toBe(1);
            expect(metrics.failedCalls).toBe(0);
        });

        it('should update metrics on error', () => {
            stateManager.logCommand({
                tool: 'create_node',
                timestamp: new Date().toISOString(),
                duration: 100,
                status: 'error',
                errorMessage: 'Connection timeout',
            });

            const metrics = stateManager.getMetrics();
            expect(metrics.failedCalls).toBe(1);
        });

        it('should calculate avg response time correctly', () => {
            stateManager.logCommand({
                tool: 'tool1',
                timestamp: new Date().toISOString(),
                duration: 100,
                status: 'success',
            });
            stateManager.logCommand({
                tool: 'tool2',
                timestamp: new Date().toISOString(),
                duration: 200,
                status: 'success',
            });

            const metrics = stateManager.getMetrics();
            expect(metrics.avgResponseTime).toBe(150); // (100 + 200) / 2
        });
    });

    describe('persistence', () => {
        it('should persist state to file on save', () => {
            stateManager.setActiveContext({ frameId: 'persist-test' });

            // File should exist
            expect(fs.existsSync(tempFilePath)).toBe(true);

            // Read file content
            const content = JSON.parse(fs.readFileSync(tempFilePath, 'utf-8'));
            expect(content.activeContext.frameId).toBe('persist-test');
        });

        it('should update lastSync on save', () => {
            const before = new Date().toISOString();
            stateManager.save();
            const after = new Date().toISOString();

            const state = stateManager.getState();
            expect(state.lastSync).toBeDefined();
            expect(new Date(state.lastSync).getTime()).toBeGreaterThanOrEqual(new Date(before).getTime());
            expect(new Date(state.lastSync).getTime()).toBeLessThanOrEqual(new Date(after).getTime());
        });
    });
});
