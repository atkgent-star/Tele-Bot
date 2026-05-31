/**
 * LoopOrchestrator - Manage Self-Healing Loop
 * Part of Autonomous Implement v1.8
 */

import { TestRunner } from '../tools/test-runner';
import { ReflexionEngine } from './reflexion';
import { LoopState, TestResult } from '../types/autonomous.types';
import * as fs from 'fs/promises';

export class LoopOrchestrator {
    private state: LoopState;
    private testRunner: TestRunner;
    private reflexion: ReflexionEngine;

    constructor() {
        this.state = {
            attempt: 0,
            maxAttempts: 5,
            testResult: null,
            fixes: [],
            status: 'running',
            startTime: Date.now(),
        };
        this.testRunner = new TestRunner();
        this.reflexion = new ReflexionEngine();
    }

    /**
     * Main loop: Test -> Analyze -> Fix -> Retry
     */
    async execute(testFilePath: string, sourceFilePath: string): Promise<LoopState> {
        console.log(`🔄 Starting Self-Healing Loop (max ${this.state.maxAttempts} attempts)`);

        while (this.state.attempt < this.state.maxAttempts) {
            this.state.attempt++;

            console.log(`\n[Attempt ${this.state.attempt}/${this.state.maxAttempts}]`);

            // Step 1: Run test
            console.log('  ⚙️  Running tests...');
            const result = await this.testRunner.runTest(testFilePath);
            this.state.testResult = result;

            // Step 2: Check if passed
            if (result.success) {
                this.state.status = 'success';
                this.state.endTime = Date.now();
                console.log(`  ✅ All tests passed! (${result.testsPassed} tests)`);
                return this.state;
            }

            console.log(`  ❌ ${result.testsFailed} test(s) failed`);

            // Step 3: Analyze failures
            const sourceCode = await fs.readFile(sourceFilePath, 'utf-8');

            for (const failure of result.failures) {
                console.log(`  🔍 Analyzing: ${failure.testName}`);

                const analysis = await this.reflexion.analyzeFailure(
                    failure,
                    sourceCode,
                    sourceFilePath
                );

                console.log(`     Root cause: ${analysis.rootCause}`);
                this.state.fixes.push(analysis);

                // Step 4: Apply fix
                if (this.reflexion.validateFix(analysis.suggestedFix)) {
                    console.log(`     🔧 Applying fix...`);
                    await this.reflexion.applyFix(sourceFilePath, analysis);
                } else {
                    console.log(`     ⚠️  Fix validation failed, skipping`);
                }
            }

            // Brief pause before retry (let file system sync)
            await this.sleep(500);
        }

        // Max retries exceeded
        this.state.status = 'failed';
        this.state.endTime = Date.now();
        console.log(`\n❌ Max retries exceeded. Could not fix automatically.`);
        return this.state;
    }

    /**
     * Get current state (for monitoring)
     */
    getState(): LoopState {
        return { ...this.state };
    }

    /**
     * Reset state (for new execution)
     */
    reset(): void {
        this.state = {
            attempt: 0,
            maxAttempts: 5,
            testResult: null,
            fixes: [],
            status: 'running',
            startTime: Date.now(),
        };
    }

    /**
     * Set custom max attempts
     */
    setMaxAttempts(max: number): void {
        this.state.maxAttempts = max;
    }

    /**
     * Sleep utility
     */
    private sleep(ms: number): Promise<void> {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }

    /**
     * Generate summary report
     */
    generateReport(): string {
        const duration = this.state.endTime
            ? this.state.endTime - this.state.startTime
            : Date.now() - this.state.startTime;

        const report = [
            '\n📊 Self-Healing Loop Report',
            '─'.repeat(50),
            `Status: ${this.state.status.toUpperCase()}`,
            `Attempts: ${this.state.attempt}/${this.state.maxAttempts}`,
            `Duration: ${(duration / 1000).toFixed(2)}s`,
            '',
        ];

        if (this.state.testResult) {
            report.push(
                `Tests Passed: ${this.state.testResult.testsPassed}`,
                `Tests Failed: ${this.state.testResult.testsFailed}`,
                ''
            );
        }

        if (this.state.fixes.length > 0) {
            report.push('Fixes Applied:');
            this.state.fixes.forEach((fix, i) => {
                report.push(`  ${i + 1}. ${fix.rootCause} (${fix.errorType})`);
            });
        }

        report.push('─'.repeat(50));

        return report.join('\n');
    }
}
