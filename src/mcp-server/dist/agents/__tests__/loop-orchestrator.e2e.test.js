/**
 * E2E Test: Verify Self-Healing Loop works end-to-end
 *
 * This test creates a buggy implementation and verifies that
 * LoopOrchestrator can automatically fix it.
 */
import { LoopOrchestrator } from '../loop-orchestrator.js';
import * as fs from 'fs/promises';
import * as path from 'path';
import { fileURLToPath } from 'url';
const currentTestFile = fileURLToPath(import.meta.url);
const currentTestDir = path.dirname(currentTestFile);
describe('Self-Healing Loop E2E', () => {
    const testDir = path.join(currentTestDir, 'e2e-fixtures');
    const testFile = path.join(testDir, 'calculator.test.ts');
    const sourceFile = path.join(testDir, 'calculator.ts');
    beforeAll(async () => {
        await fs.mkdir(testDir, { recursive: true });
    });
    afterAll(async () => {
        await fs.rm(testDir, { recursive: true, force: true });
    });
    it('should fix missing multiplication bug automatically', async () => {
        // 1. Create test file (correct expectations)
        await fs.writeFile(testFile, `
describe('Calculator', () => {
  it('should multiply correctly', () => {
    const { multiply } = require('./calculator');
    expect(multiply(5, 10)).toBe(50);
  });

  it('should handle zero', () => {
    const { multiply } = require('./calculator');
    expect(multiply(0, 10)).toBe(0);
  });
});
      `.trim());
        // 2. Create buggy implementation (missing multiplication)
        await fs.writeFile(sourceFile, `
export function multiply(a, b) {
  return a + b; // BUG: Should be a * b
}
      `.trim());
        // 3. Run Self-Healing Loop
        const orchestrator = new LoopOrchestrator();
        orchestrator.setMaxAttempts(3); // Limit for faster test
        const result = await orchestrator.execute(testFile, sourceFile);
        // 4. Verify it fixed the bug
        expect(result.status).toBe('success');
        expect(result.attempt).toBeLessThanOrEqual(3);
        expect(result.fixes.length).toBeGreaterThan(0);
        // 5. Verify final code is correct
        const fixedCode = await fs.readFile(sourceFile, 'utf-8');
        expect(fixedCode).toContain('*'); // Should have multiplication now
    }, 30000); // 30s timeout for real Jest execution
    it('should give up after max attempts if unfixable', async () => {
        // Create a test that's impossible to fix with simple patterns
        await fs.writeFile(testFile, `
describe('Complex Logic', () => {
  it('should do complex calculation', () => {
    const { complexCalc } = require('./calculator');
    expect(complexCalc(5, 10, 3)).toBe(42); // Complex business logic
  });
});
      `.trim());
        await fs.writeFile(sourceFile, `
export function complexCalc(a, b, c) {
  return a + b; // Wrong logic, needs manual fix
}
      `.trim());
        const orchestrator = new LoopOrchestrator();
        orchestrator.setMaxAttempts(1);
        const result = await orchestrator.execute(testFile, sourceFile);
        // Should fail after max attempts
        expect(result.status).toBe('failed');
        expect(result.attempt).toBe(1);
    }, 30000);
});
