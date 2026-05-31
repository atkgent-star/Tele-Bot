/**
 * Integration test for Smart Architect
 * Tests the complete indexing and search workflow
 */

import { SmartArchitect } from '../index.js';
import fs from 'fs/promises';
import path from 'path';
import { fileURLToPath } from 'url';

const currentTestFile = fileURLToPath(import.meta.url);
const currentTestDir = path.dirname(currentTestFile);

describe('SmartArchitect Integration', () => {
    const testDir = path.join(currentTestDir, '__test-smart-architect__');
    const testProjectRoot = path.join(testDir, 'test-project');
    const dbPath = path.join(testDir, 'test-index.db');

    beforeAll(async () => {
        // Create test project structure
        await fs.mkdir(path.join(testProjectRoot, 'src'), { recursive: true });

        // Create test files
        await fs.writeFile(
            path.join(testProjectRoot, 'src', 'calculator.ts'),
            `
export class Calculator {
  add(a: number, b: number): number {
    return a + b;
  }

  subtract(a: number, b: number): number {
    return a - b;
  }
}
      `.trim()
        );

        await fs.writeFile(
            path.join(testProjectRoot, 'src', 'utils.ts'),
            `
export function formatNumber(num: number): string {
  return num.toString();
}

export const PI = 3.14159;
      `.trim()
        );

        await fs.writeFile(
            path.join(testProjectRoot, 'src', 'index.ts'),
            `
import { Calculator } from './calculator';
import { formatNumber } from './utils';

const calc = new Calculator();
const result = calc.add(1, 2);
console.log(formatNumber(result));
      `.trim()
        );
    });

    afterAll(async () => {
        await fs.rm(testDir, { recursive: true, force: true });
    });

    describe('indexing', () => {
        let architect: SmartArchitect;

        beforeAll(async () => {
            architect = new SmartArchitect({
                projectRoot: testProjectRoot,
                dbPath,
            });

            await architect.indexProject();
        });

        afterAll(() => {
            architect.close();
        });

        it('should index all files', () => {
            const stats = architect.getStats();

            expect(stats.files).toBe(3); // calculator.ts, utils.ts, index.ts
            expect(stats.symbols).toBeGreaterThan(0);
        });

        it('should find symbols by exact match', () => {
            const results = architect.search('Calculator');

            expect(results.length).toBeGreaterThan(0);
            expect(results[0].name).toBe('Calculator');
            expect(results[0].type).toBe('class');
        });

        it('should find symbols by fuzzy match', () => {
            const results = architect.search('Calc', { fuzzy: true });

            expect(results.length).toBeGreaterThan(0);
            expect(results[0].name).toBe('Calculator');
        });

        it('should find functions', () => {
            const results = architect.search('formatNumber');

            expect(results.length).toBeGreaterThan(0);
            expect(results[0].name).toBe('formatNumber');
            expect(results[0].type).toBe('function');
        });

        it('should find constants', () => {
            const results = architect.search('PI');

            expect(results.length).toBeGreaterThan(0);
            expect(results[0].name).toBe('PI');
            expect(results[0].type).toBe('const');
        });
    });

    describe('context loading', () => {
        let architect: SmartArchitect;

        beforeAll(async () => {
            architect = new SmartArchitect({
                projectRoot: testProjectRoot,
                dbPath,
                maxContextFiles: 5,
            });

            await architect.indexProject();
        });

        afterAll(() => {
            architect.close();
        });

        it('should load relevant files for query', async () => {
            const context = await architect.loadContext('How do I use Calculator?', { includeTests: true });

            expect(context.length).toBeGreaterThan(0);
            expect(context.some(f => f.path.includes('calculator.ts'))).toBe(true);
        });

        it('should provide context summary', async () => {
            await architect.loadContext('Calculator', { includeTests: true });
            const summary = architect.getContextSummary();

            expect(summary).toContain('Loaded');
            expect(summary).toContain('files');
        });

        it('should allow manual context management', () => {
            architect.clearContext();
            expect(architect.getContext().length).toBe(0);

            architect.addToContext(path.join(testProjectRoot, 'src', 'utils.ts'), 'Manual');
            expect(architect.getContext().length).toBe(1);
        });
    });

    describe('performance', () => {
        it('should index small project quickly', async () => {
            const architect = new SmartArchitect({
                projectRoot: testProjectRoot,
                dbPath: path.join(testDir, 'perf-test.db'),
            });

            const startTime = Date.now();
            await architect.indexProject();
            const duration = Date.now() - startTime;

            expect(duration).toBeLessThan(5000); // Should complete in <5s

            architect.close();
        });

        it('should search quickly', async () => {
            const architect = new SmartArchitect({
                projectRoot: testProjectRoot,
                dbPath,
            });

            await architect.indexProject();

            const startTime = Date.now();
            architect.search('Calculator');
            const duration = Date.now() - startTime;

            expect(duration).toBeLessThan(100); // Should complete in <100ms

            architect.close();
        });
    });
});
