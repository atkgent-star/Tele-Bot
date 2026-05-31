/**
 * Unit tests for TestRunner
 */

import { TestRunner } from '../test-runner';
import * as fs from 'fs/promises';
import * as path from 'path';
import { fileURLToPath } from 'url';

const currentTestFile = fileURLToPath(import.meta.url);
const currentTestDir = path.dirname(currentTestFile);

describe('TestRunner', () => {
    let runner: TestRunner;
    const testDir = path.join(currentTestDir, 'fixtures');

    beforeAll(async () => {
        // Create test fixtures directory
        await fs.mkdir(testDir, { recursive: true });
    });

    beforeEach(() => {
        runner = new TestRunner();
    });

    afterAll(async () => {
        // Cleanup
        await fs.rm(testDir, { recursive: true, force: true });
    });

    describe('parseJestOutput', () => {
        it('should parse successful test result', () => {
            const mockOutput = JSON.stringify({
                success: true,
                numPassedTests: 3,
                numFailedTests: 0,
                testResults: [
                    {
                        assertionResults: [
                            { status: 'passed', fullName: 'Test 1' },
                            { status: 'passed', fullName: 'Test 2' },
                            { status: 'passed', fullName: 'Test 3' },
                        ],
                    },
                ],
            });

            const result = (runner as any).parseJestOutput(mockOutput);

            expect(result.success).toBe(true);
            expect(result.testsPassed).toBe(3);
            expect(result.testsFailed).toBe(0);
            expect(result.failures).toHaveLength(0);
        });

        it('should parse failed test result', () => {
            const mockOutput = JSON.stringify({
                success: false,
                numPassedTests: 1,
                numFailedTests: 1,
                testResults: [
                    {
                        assertionResults: [
                            { status: 'passed', fullName: 'Test 1' },
                            {
                                status: 'failed',
                                fullName: 'Test 2: should calculate correctly',
                                failureMessages: ['Expected: 100\nReceived: 50'],
                            },
                        ],
                    },
                ],
            });

            const result = (runner as any).parseJestOutput(mockOutput);

            expect(result.success).toBe(false);
            expect(result.testsPassed).toBe(1);
            expect(result.testsFailed).toBe(1);
            expect(result.failures).toHaveLength(1);
            expect(result.failures[0].testName).toBe('Test 2: should calculate correctly');
            expect(result.failures[0].expectedValue).toBe('100');
            expect(result.failures[0].receivedValue).toBe('50');
        });
    });

    describe('cleanErrorMessage', () => {
        it('should remove ANSI color codes', () => {
            const message = '\u001b[31mError: Expected 100\u001b[0m';
            const cleaned = (runner as any).cleanErrorMessage(message);
            expect(cleaned).toBe('Error: Expected 100');
        });

        it('should extract first meaningful line', () => {
            const message = `
        ● Test suite failed
        
        Expected: 100
        Received: 50
        
        at Object.<anonymous> (test.ts:10:5)
      `;
            const cleaned = (runner as any).cleanErrorMessage(message);
            expect(cleaned).toContain('Expected: 100');
        });
    });

    describe('setTimeout', () => {
        it('should allow custom timeout', () => {
            runner.setTimeout(60000);
            expect((runner as any).timeout).toBe(60000);
        });
    });
});
