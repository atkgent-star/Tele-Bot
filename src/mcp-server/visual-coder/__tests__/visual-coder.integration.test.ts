/**
 * Integration test for Visual Coder
 * Tests the complete screenshot-to-code workflow
 */

import { VisualCoder } from '../index.js';
import fs from 'fs/promises';
import path from 'path';
import { fileURLToPath } from 'url';

const currentTestFile = fileURLToPath(import.meta.url);
const currentTestDir = path.dirname(currentTestFile);

describe('VisualCoder Integration', () => {
    const testDir = path.join(currentTestDir, '__test-visual-coder__');
    const outputDir = path.join(testDir, 'output');

    // Mock API key (won't actually call API in tests)
    const mockApiKey = process.env.OPENAI_API_KEY || 'sk-test-mock-key';

    beforeAll(async () => {
        await fs.mkdir(outputDir, { recursive: true });
    });

    afterAll(async () => {
        await fs.rm(testDir, { recursive: true, force: true });
    });

    describe('initialization', () => {
        it('should create VisualCoder instance', () => {
            const coder = new VisualCoder({
                apiKey: mockApiKey,
                outputDir,
                startPreview: false,
            });

            expect(coder).toBeDefined();
        });
    });

    describe('workflow', () => {
        it('should have generateFromScreenshot method', () => {
            const coder = new VisualCoder({
                apiKey: mockApiKey,
                outputDir,
                startPreview: false,
            });

            expect(typeof coder.generateFromScreenshot).toBe('function');
        });

        it('should have clearCache method', () => {
            const coder = new VisualCoder({
                apiKey: mockApiKey,
                outputDir,
                startPreview: false,
            });

            expect(typeof coder.clearCache).toBe('function');
            coder.clearCache(); // Should not throw
        });
    });

    // Note: Full workflow test would require actual API key and screenshot
    // This is better suited for manual testing or E2E tests with mocked API
});
