/**
 * Type definitions for Autonomous Implement (v1.8)
 */

export interface TestResult {
    success: boolean;
    exitCode: number;
    testsPassed: number;
    testsFailed: number;
    failures: TestFailure[];
    duration: number; // milliseconds
    coverage?: CoverageReport;
}

export interface TestFailure {
    testName: string;
    errorMessage: string;
    stackTrace: string;
    failedLine?: number;
    expectedValue?: any;
    receivedValue?: any;
}

export interface CoverageReport {
    statements: number;
    branches: number;
    functions: number;
    lines: number;
}

export interface ErrorAnalysis {
    rootCause: string;
    errorType: 'TypeError' | 'ReferenceError' | 'AssertionError' | 'SyntaxError' | 'Other';
    affectedFile: string;
    affectedLine: number;
    suggestedFix: string;
}

export interface LoopState {
    attempt: number;
    maxAttempts: number;
    testResult: TestResult | null;
    fixes: ErrorAnalysis[];
    status: 'running' | 'success' | 'failed' | 'timeout';
    startTime: number;
    endTime?: number;
}
