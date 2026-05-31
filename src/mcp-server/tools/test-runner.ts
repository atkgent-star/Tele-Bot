/**
 * TestRunner - Execute Jest tests and parse results
 * Part of Autonomous Implement v1.8
 */

import { spawn, ChildProcess } from 'child_process';
import * as fs from 'fs/promises';
import * as path from 'path';
import { TestResult, TestFailure } from '../types/autonomous.types';

export class TestRunner {
    private timeout: number = 30000; // 30 seconds
    private projectRoot: string;

    constructor(projectRoot?: string) {
        this.projectRoot = projectRoot || process.cwd();
    }

    /**
     * Execute Jest for a specific test file
     * @param testFilePath - Relative or absolute path to test file
     * @returns Promise<TestResult>
     */
    async runTest(testFilePath: string): Promise<TestResult> {
        const startTime = Date.now();

        try {
            // 1. Validate file exists
            const absolutePath = path.isAbsolute(testFilePath)
                ? testFilePath
                : path.join(this.projectRoot, testFilePath);

            await this.validateTestFile(absolutePath);

            // Use relative path inside project root where Jest expects it
            let relativeTestPath = path.relative(this.projectRoot, absolutePath);
            // Normalize to POSIX-style paths for Jest on Windows
            relativeTestPath = relativeTestPath.replace(/\\/g, '/');

            // 2. Execute Jest with JSON output
            console.log(`[TestRunner] Running Jest on: ${relativeTestPath} (Root: ${this.projectRoot})`);
            const output = await this.executeJest(relativeTestPath);

            // 3. Parse JSON output
            const result = this.parseJestOutput(output);
            result.duration = Date.now() - startTime;

            return result;
        } catch (error) {
            // Return error as failed test result
            return {
                success: false,
                exitCode: 1,
                testsPassed: 0,
                testsFailed: 1,
                failures: [
                    {
                        testName: 'Test Execution',
                        errorMessage: error instanceof Error ? error.message : String(error),
                        stackTrace: error instanceof Error ? error.stack || '' : '',
                    },
                ],
                duration: Date.now() - startTime,
            };
        }
    }

    /**
     * Validate that test file exists
     */
    private async validateTestFile(filePath: string): Promise<void> {
        try {
            await fs.access(filePath);
        } catch {
            throw new Error(`Test file not found: ${filePath}`);
        }
    }

    /**
     * Execute Jest command and capture output
     */
    private executeJest(testFilePath: string): Promise<string> {
        return new Promise((resolve, reject) => {
            const args = [
                testFilePath,
                '--json',
                '--testLocationInResults',
                '--no-coverage', // Disable coverage for speed (can enable later)
                '--runInBand',
            ];

            const jestPath = path.join(this.projectRoot, 'node_modules', 'jest', 'bin', 'jest.js');
            const nodeArgs = [
                '--experimental-vm-modules',
                jestPath,
                ...args
            ];

            const jestProcess: ChildProcess = spawn(process.execPath, nodeArgs, {
                cwd: this.projectRoot,
                // Disable shell to avoid escaping issues on Windows
                shell: false,
            });

            let stdout = '';
            let stderr = '';

            jestProcess.stdout?.on('data', (data) => {
                stdout += data.toString();
            });

            jestProcess.stderr?.on('data', (data) => {
                stderr += data.toString();
            });

            // Timeout protection
            const timeoutId = setTimeout(() => {
                jestProcess.kill('SIGTERM');
                reject(new Error(`Test execution timeout (>${this.timeout}ms)`));
            }, this.timeout);

            jestProcess.on('close', (code) => {
                clearTimeout(timeoutId);

                // Try parsing from stdout first
                if (stdout.trim()) {
                    const firstBrace = stdout.indexOf('{');
                    const lastBrace = stdout.lastIndexOf('}');
                    
                    if (firstBrace !== -1 && lastBrace !== -1 && lastBrace > firstBrace) {
                        const jsonOutput = stdout.slice(firstBrace, lastBrace + 1);
                        try {
                            JSON.parse(jsonOutput);
                            resolve(jsonOutput);
                            return;
                        } catch (e) {
                            // Continue to combined output
                        }
                    }
                }

                const combinedOutput = (stdout + stderr).trim();
                
                if (combinedOutput) {
                    const firstBrace = combinedOutput.indexOf('{');
                    const lastBrace = combinedOutput.lastIndexOf('}');
                    
                    if (firstBrace !== -1 && lastBrace !== -1 && lastBrace > firstBrace) {
                        const jsonOutput = combinedOutput.slice(firstBrace, lastBrace + 1);
                        try {
                            JSON.parse(jsonOutput);
                            resolve(jsonOutput);
                            return;
                        } catch (e) {
                             // Silently fail here
                        }
                    }
                }

                if (stderr.trim()) {
                    reject(new Error(`Jest execution failed: ${stderr}`));
                } else if (code !== 0) {
                    reject(new Error(`Jest exited with code ${code}`));
                } else {
                    reject(new Error('No JSON output found from Jest'));
                }
            });

            jestProcess.on('error', (error) => {
                clearTimeout(timeoutId);
                reject(new Error(`Failed to spawn Jest: ${error.message}`));
            });
        });
    }

    /**
     * Parse Jest JSON output into structured TestResult
     */
    private parseJestOutput(jsonOutput: string): TestResult {
        try {
            // Jest outputs JSON to stdout
            const jestResult = JSON.parse(jsonOutput);

            const testsPassed = jestResult.numPassedTests || 0;
            const testsFailed = jestResult.numFailedTests || 0;
            const success = testsFailed === 0 && jestResult.success === true;

            // Extract failures
            const failures: TestFailure[] = [];
            if (jestResult.testResults) {
                for (const fileResult of jestResult.testResults) {
                    for (const testCase of fileResult.assertionResults || []) {
                        if (testCase.status === 'failed') {
                            failures.push(this.parseTestFailure(testCase));
                        }
                    }
                }
            }

            return {
                success,
                exitCode: success ? 0 : 1,
                testsPassed,
                testsFailed,
                failures,
                duration: 0, // Will be set by caller
            };
        } catch (error) {
            throw new Error(
                `Failed to parse Jest output: ${error instanceof Error ? error.message : String(error)}`
            );
        }
    }

    /**
     * Parse individual test failure
     */
    private parseTestFailure(testCase: any): TestFailure {
        const errorMessage = testCase.failureMessages?.[0] || 'Unknown error';

        // Try to extract expected/received values from error message
        const expectedMatch = errorMessage.match(/Expected:?\s*(.+)/i);
        const receivedMatch = errorMessage.match(/Received:?\s*(.+)/i);

        // Try to extract line number from stack trace
        const lineMatch = errorMessage.match(/:(\d+):\d+/);
        const failedLine = lineMatch ? parseInt(lineMatch[1], 10) : undefined;

        return {
            testName: testCase.fullName || testCase.title || 'Unknown test',
            errorMessage: this.cleanErrorMessage(errorMessage),
            stackTrace: errorMessage,
            failedLine,
            expectedValue: expectedMatch ? expectedMatch[1].trim() : undefined,
            receivedValue: receivedMatch ? receivedMatch[1].trim() : undefined,
        };
    }

    /**
     * Clean error message for better readability
     */
    private cleanErrorMessage(message: string): string {
        // Remove ANSI color codes
        // eslint-disable-next-line no-control-regex
        const cleaned = message.replace(/\u001b\[\d+m/g, '');

        // Extract first meaningful line (usually the assertion error)
        const lines = cleaned.split('\n');
        for (const line of lines) {
            if (line.trim() && !line.includes('at ') && !line.includes('●')) {
                return line.trim();
            }
        }

        return cleaned.trim();
    }

    /**
     * Set custom timeout (for testing or special cases)
     */
    setTimeout(ms: number): void {
        this.timeout = ms;
    }
}
