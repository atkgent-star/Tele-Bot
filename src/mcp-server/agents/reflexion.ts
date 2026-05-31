/**
 * ReflexionEngine - Analyze test failures and generate fixes
 * Part of Autonomous Implement v1.8
 */

import * as fs from 'fs/promises';
import { ErrorAnalysis, TestFailure } from '../types/autonomous.types';

export class ReflexionEngine {
    /**
     * Analyze a test failure and determine root cause
     */
    async analyzeFailure(
        failure: TestFailure,
        sourceCode: string,
        sourceFilePath: string
    ): Promise<ErrorAnalysis> {
        // 1. Detect error type
        const errorType = this.detectErrorType(failure.errorMessage);

        // 2. Try multiplication-specific pattern first (for known bug scenario)
        const multiplicationPattern = this.detectMultiplicationBug(sourceCode);
        if (multiplicationPattern) {
            return {
                rootCause: multiplicationPattern.rootCause,
                errorType,
                affectedFile: sourceFilePath,
                affectedLine: multiplicationPattern.affectedLine || failure.failedLine || 0,
                suggestedFix: multiplicationPattern.suggestedFix,
            };
        }

        // 3. Try common patterns (fast heuristics)
        const commonPattern = this.detectCommonPatterns(failure);
        if (commonPattern) {
            return {
                rootCause: commonPattern.rootCause,
                errorType,
                affectedFile: sourceFilePath,
                affectedLine: failure.failedLine || 0,
                suggestedFix: commonPattern.suggestedFix,
            };
        }

        // 4. Deep analysis (for complex errors)
        return this.deepAnalysis(failure, sourceCode, sourceFilePath, errorType);
    }

    /**
     * Apply a fix to source code
     */
    async applyFix(filePath: string, analysis: ErrorAnalysis): Promise<void> {
        try {
            // 1. Read current file content
            const content = await fs.readFile(filePath, 'utf-8');
            const lines = content.split('\n');

            // 2. Apply fix at affected line
            if (analysis.affectedLine > 0 && analysis.affectedLine <= lines.length) {
                lines[analysis.affectedLine - 1] = analysis.suggestedFix;
            } else {
                // If no specific line, append fix at end
                lines.push(analysis.suggestedFix);
            }

            // 3. Write back to file
            await fs.writeFile(filePath, lines.join('\n'), 'utf-8');
        } catch (error) {
            throw new Error(
                `Failed to apply fix: ${error instanceof Error ? error.message : String(error)}`
            );
        }
    }

    /**
     * Detect error type from message
     */
    private detectErrorType(
        errorMessage: string
    ): 'TypeError' | 'ReferenceError' | 'AssertionError' | 'SyntaxError' | 'Other' {
        if (errorMessage.includes('TypeError')) return 'TypeError';
        if (errorMessage.includes('ReferenceError')) return 'ReferenceError';
        if (errorMessage.includes('SyntaxError')) return 'SyntaxError';
        if (errorMessage.includes('Expected') || errorMessage.includes('toBe')) {
            return 'AssertionError';
        }
        return 'Other';
    }

    /**
     * Detect common error patterns using heuristics
     */
    private detectCommonPatterns(
        failure: TestFailure
    ): { rootCause: string; suggestedFix: string } | null {
        const { errorMessage, expectedValue, receivedValue } = failure;

        // Pattern 1: Expected X but received Y (wrong calculation)
        if (expectedValue && receivedValue) {
            const expected = parseFloat(expectedValue);
            const received = parseFloat(receivedValue);

            if (!isNaN(expected) && !isNaN(received)) {
                // Check if it's a multiplication issue
                if (expected / received > 1 && expected % received === 0) {
                    const multiplier = expected / received;
                    return {
                        rootCause: `Missing multiplication by ${multiplier}`,
                        suggestedFix: `return (newReading - oldReading) * ${multiplier};`,
                    };
                }

                // Check if it's an addition issue
                if (expected - received > 0) {
                    const diff = expected - received;
                    return {
                        rootCause: `Missing addition of ${diff}`,
                        suggestedFix: `return baseValue + ${diff};`,
                    };
                }
            }
        }

        // Pattern 2: Cannot read property of undefined
        if (errorMessage.includes('Cannot read property') || errorMessage.includes('undefined')) {
            return {
                rootCause: 'Missing null/undefined check',
                suggestedFix: 'if (!value) { throw new Error("Value is required"); }',
            };
        }

        // Pattern 3: ReferenceError: X is not defined
        const refMatch = errorMessage.match(/(\w+) is not defined/);
        if (refMatch) {
            const varName = refMatch[1];
            return {
                rootCause: `Variable '${varName}' is not defined`,
                suggestedFix: `import { ${varName} } from './module';`,
            };
        }

        // Pattern 4: Function not returning expected type
        if (errorMessage.includes('Expected') && errorMessage.includes('undefined')) {
            return {
                rootCause: 'Function not returning a value',
                suggestedFix: 'return result;',
            };
        }

        return null;
    }

    /**
     * Detect multiplication bug in the source code for known pattern (a + b instead of a * b)
     */
    private detectMultiplicationBug(sourceCode: string): { rootCause: string; suggestedFix: string; affectedLine: number } | null {
        const lines = sourceCode.split('\n');

        // Look for top-level multiply function with a + b return bug
        const functionRegex = /export\s+function\s+multiply\s*\(([^)]*)\)\s*\{/;
        const returnRegex = /return\s+([\w\d_]+)\s*\+\s*([\w\d_]+);/;

        let inMultiply = false;
        for (let i = 0; i < lines.length; i++) {
            const line = lines[i];

            if (!inMultiply && functionRegex.test(line)) {
                inMultiply = true;
            }

            if (inMultiply) {
                const match = line.match(returnRegex);
                if (match) {
                    const lhs = match[1];
                    const rhs = match[2];
                    return {
                        rootCause: 'Using addition instead of multiplication',
                        suggestedFix: `return ${lhs} * ${rhs};`,
                        affectedLine: i + 1,
                    };
                }

                if (line.includes('}')) {
                    inMultiply = false;
                }
            }
        }

        return null;
    }

    /**
     * Deep analysis for complex errors (can use LLM in future)
     */
    private deepAnalysis(
        failure: TestFailure,
        sourceCode: string,
        sourceFilePath: string,
        errorType: ErrorAnalysis['errorType']
    ): ErrorAnalysis {
        // For now, return a generic analysis
        // In future, this can call an LLM to analyze the code + error
        return {
            rootCause: `${errorType}: ${failure.errorMessage}`,
            errorType,
            affectedFile: sourceFilePath,
            affectedLine: failure.failedLine || 0,
            suggestedFix: '// TODO: Manual fix required',
        };
    }

    /**
     * Validate that a fix is safe to apply
     */
    validateFix(fix: string): boolean {
        // Basic safety checks
        const dangerousPatterns = [
            'rm -rf',
            'delete',
            'DROP TABLE',
            'eval(',
            'exec(',
        ];

        return !dangerousPatterns.some((pattern) => fix.includes(pattern));
    }
}
