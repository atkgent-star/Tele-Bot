// Unit Tests for DiagnosticHelper

import { DiagnosticHelper } from '../retry/diagnostics.js';
import * as net from 'net';

describe('DiagnosticHelper', () => {
    let helper: DiagnosticHelper;

    beforeEach(() => {
        helper = new DiagnosticHelper();
    });

    describe('checkPortAvailable', () => {
        it('should return true for available port', async () => {
            // Use a random high port that's likely available
            const port = 50000 + Math.floor(Math.random() * 10000);
            const result = await helper.checkPortAvailable(port);
            expect(result).toBe(true);
        });

        it('should return false for occupied port', async () => {
            // Create a server to occupy a port
            const server = net.createServer();
            const port = 50000 + Math.floor(Math.random() * 10000);

            await new Promise<void>((resolve) => {
                server.listen(port, () => resolve());
            });

            try {
                const result = await helper.checkPortAvailable(port);
                expect(result).toBe(false);
            } finally {
                server.close();
            }
        });
    });

    describe('getPluginStatus', () => {
        it('should return down when no clients', () => {
            const status = helper.getPluginStatus(0);
            expect(status.connected).toBe(false);
            expect(status.status).toBe('down');
        });

        it('should return ok when clients connected and active', () => {
            const recentTime = new Date().toISOString();
            const status = helper.getPluginStatus(1, recentTime);
            expect(status.connected).toBe(true);
            expect(status.status).toBe('ok');
        });

        it('should return degraded when client inactive for >30s', () => {
            const oldTime = new Date(Date.now() - 60000).toISOString(); // 60s ago
            const status = helper.getPluginStatus(1, oldTime);
            expect(status.connected).toBe(true);
            expect(status.status).toBe('degraded');
        });

        it('should return ok when no lastSeen but clients exist', () => {
            const status = helper.getPluginStatus(2);
            expect(status.connected).toBe(true);
            expect(status.status).toBe('ok');
        });
    });

    describe('suggestFix', () => {
        it('should suggest Figma plugin for "no clients" error', () => {
            const error = new Error('No clients connected');
            const suggestion = helper.suggestFix(error);
            expect(suggestion).toContain('Figma plugin');
        });

        it('should suggest Figma plugin for "not connected" error', () => {
            const error = new Error('Client not connected');
            const suggestion = helper.suggestFix(error);
            expect(suggestion).toContain('Figma');
        });

        it('should suggest timeout fix for timeout errors', () => {
            const error = new Error('Request timeout');
            const suggestion = helper.suggestFix(error);
            expect(suggestion).toContain('timed out');
        });

        it('should suggest port fix for EADDRINUSE', () => {
            const error = new Error('EADDRINUSE: port already in use');
            const suggestion = helper.suggestFix(error);
            expect(suggestion).toContain('Port 3000');
        });

        it('should return generic message for unknown errors', () => {
            const error = new Error('Some random error');
            const suggestion = helper.suggestFix(error);
            expect(suggestion).toContain('Unknown error');
        });

        it('should be case insensitive', () => {
            const error = new Error('TIMEOUT occurred');
            const suggestion = helper.suggestFix(error);
            expect(suggestion).toContain('timed out');
        });
    });

    describe('killProcessOnPort', () => {
        it('should return false for invalid port numbers', async () => {
            expect(await helper.killProcessOnPort(-1)).toBe(false);
            expect(await helper.killProcessOnPort(0)).toBe(false);
            expect(await helper.killProcessOnPort(70000)).toBe(false);
        });

        it('should return false when no process on port', async () => {
            // Very high port unlikely to be in use
            const result = await helper.killProcessOnPort(59999);
            expect(result).toBe(false);
        });
    });
});
