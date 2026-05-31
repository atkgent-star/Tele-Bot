/**
 * Unit tests for PreviewServer
 */

import { PreviewServer } from '../preview-server.js';
import fs from 'fs/promises';
import path from 'path';
import os from 'os';
import { fileURLToPath } from 'url';

const currentTestFile = fileURLToPath(import.meta.url);
const currentTestDir = path.dirname(currentTestFile);

describe('PreviewServer', () => {
    let testDir: string;

    async function cleanupDir(dir: string) {
        for (let attempt = 1; attempt <= 5; attempt++) {
            try {
                await fs.rm(dir, { recursive: true, force: true });
                return;
            } catch (err: any) {
                if (attempt === 5) throw err;
                await new Promise((resolve) => setTimeout(resolve, 100));
            }
        }
    }

    let componentPath: string;

    beforeEach(async () => {
        testDir = await fs.mkdtemp(path.join(os.tmpdir(), 'abi-preview-'));
        componentPath = path.join(testDir, 'src', 'TestComponent.tsx');

        await fs.mkdir(path.join(testDir, 'src'), { recursive: true });

        // Create dummy component
        await fs.writeFile(
            componentPath,
            `export const TestComponent = () => <div>Test</div>;`
        );
    });

    afterEach(async () => {
        await cleanupDir(testDir);
    });

    describe('constructor', () => {
        it('should initialize with default port', () => {
            const server = new PreviewServer({
                projectRoot: testDir,
                componentPath,
            });

            expect(server.isRunning()).toBe(false);
        });

        it('should accept custom port', () => {
            const server = new PreviewServer({
                port: 3000,
                projectRoot: testDir,
                componentPath,
            });

            expect(server.getUrl()).toBe('http://localhost:3000');
        });
    });

    describe('setupPreviewProject', () => {
        it('should create project structure', async () => {
            const server = new PreviewServer({
                projectRoot: testDir,
                componentPath,
            });

            // Access private method for testing
            await (server as any).setupPreviewProject();

            // Check files exist
            const indexHtml = await fs.readFile(path.join(testDir, 'index.html'), 'utf-8');
            expect(indexHtml).toContain('<!DOCTYPE html>');
            expect(indexHtml).toContain('ABI Preview');

            const mainTsx = await fs.readFile(path.join(testDir, 'src', 'main.tsx'), 'utf-8');
            expect(mainTsx).toContain('ReactDOM.createRoot');
        });

        it('should create package.json', async () => {
            const server = new PreviewServer({
                projectRoot: testDir,
                componentPath,
            });

            await (server as any).setupPreviewProject();

            const packageJson = JSON.parse(
                await fs.readFile(path.join(testDir, 'package.json'), 'utf-8')
            );

            expect(packageJson.name).toBe('abi-preview');
            expect(packageJson.dependencies).toHaveProperty('react');
        });

        it('should create tsconfig.json', async () => {
            const server = new PreviewServer({
                projectRoot: testDir,
                componentPath,
            });

            await (server as any).setupPreviewProject();

            const tsconfig = JSON.parse(
                await fs.readFile(path.join(testDir, 'tsconfig.json'), 'utf-8')
            );

            expect(tsconfig.compilerOptions.jsx).toBe('react-jsx');
        });
    });

    describe('getUrl', () => {
        it('should return correct URL', () => {
            const server = new PreviewServer({
                port: 5173,
                projectRoot: testDir,
                componentPath,
            });

            expect(server.getUrl()).toBe('http://localhost:5173');
        });
    });

    describe('isRunning', () => {
        it('should return false when not started', () => {
            const server = new PreviewServer({
                projectRoot: testDir,
                componentPath,
            });

            expect(server.isRunning()).toBe(false);
        });
    });

    // Note: Full server start/stop tests would require actual Vite server
    // which is slow for unit tests. These should be integration tests.
});
