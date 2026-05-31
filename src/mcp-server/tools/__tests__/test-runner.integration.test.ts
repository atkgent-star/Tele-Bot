/**
 * Integration test: Verify TestRunner can execute real Jest tests
 */

import { TestRunner } from '../test-runner';
import * as path from 'path';
import { fileURLToPath } from 'url';

const currentTestFile = fileURLToPath(import.meta.url);
const currentTestDir = path.dirname(currentTestFile);

describe('TestRunner Integration', () => {
    let runner: TestRunner;

    beforeEach(() => {
        runner = new TestRunner();
    });

    it('should execute a passing test file', async () => {
        const testPath = path.join(currentTestDir, '..', 'fixtures', '__tests__', 'sample.test.ts');
        const result = await runner.runTest(testPath);

        if (result.testsPassed === 0) {
            console.error('[TestRunner-Integration-Fail] Result:', JSON.stringify(result, null, 2));
        }

        // Should have 1 pass and 1 fail
        expect(result.testsPassed).toBeGreaterThan(0);
        expect(result.duration).toBeGreaterThan(0);
    }, 15000); // 15s timeout for real Jest execution
});
