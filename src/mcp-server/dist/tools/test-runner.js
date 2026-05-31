/**
 * TestRunner - Execute Jest tests and parse results
 * Part of Autonomous Implement v1.8
 */
import { spawn } from 'child_process';
import * as fs from 'fs/promises';
import * as path from 'path';
export class TestRunner {
    timeout = 30000; // 30 seconds
    projectRoot;
    constructor(projectRoot) {
        this.projectRoot = projectRoot || process.cwd();
    }
    /**
     * Execute Jest for a specific test file
     * @param testFilePath - Relative or absolute path to test file
     * @returns Promise<TestResult>
     */
    async runTest(testFilePath) {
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
            const output = await this.executeJest(relativeTestPath);
            // 3. Parse JSON output
            const result = this.parseJestOutput(output);
            result.duration = Date.now() - startTime;
            return result;
        }
        catch (error) {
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
    async validateTestFile(filePath) {
        try {
            await fs.access(filePath);
        }
        catch {
            throw new Error(`Test file not found: ${filePath}`);
        }
    }
    /**
     * Execute Jest command and capture output
     */
    executeJest(testFilePath) {
        return new Promise((resolve, reject) => {
            const args = [
                testFilePath,
                '--json',
                '--testLocationInResults',
                '--no-coverage', // Disable coverage for speed (can enable later)
                '--runInBand',
            ];
            const jestProcess = spawn('npx', ['jest', ...args], {
                cwd: this.projectRoot,
                shell: true,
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
                // Jest returns exit code 1 when tests fail (not an error)
                // We need the JSON output regardless of exit code
                if (stdout.trim()) {
                    let jsonOutput = stdout.trim();
                    const firstBrace = jsonOutput.indexOf('{');
                    if (firstBrace > 0) {
                        jsonOutput = jsonOutput.slice(firstBrace);
                    }
                    resolve(jsonOutput);
                }
                else if (stderr.trim()) {
                    // If no stdout but has stderr, it's a real error
                    reject(new Error(`Jest execution failed: ${stderr}`));
                }
                else {
                    reject(new Error('No output from Jest'));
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
    parseJestOutput(jsonOutput) {
        try {
            // Jest outputs JSON to stdout
            const jestResult = JSON.parse(jsonOutput);
            const testsPassed = jestResult.numPassedTests || 0;
            const testsFailed = jestResult.numFailedTests || 0;
            const success = testsFailed === 0 && jestResult.success === true;
            // Extract failures
            const failures = [];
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
        }
        catch (error) {
            throw new Error(`Failed to parse Jest output: ${error instanceof Error ? error.message : String(error)}`);
        }
    }
    /**
     * Parse individual test failure
     */
    parseTestFailure(testCase) {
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
    cleanErrorMessage(message) {
        // Remove ANSI color codes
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
    setTimeout(ms) {
        this.timeout = ms;
    }
}
