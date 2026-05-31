/**
 * Unit tests for ReflexionEngine
 */

import { ReflexionEngine } from '../reflexion';
import { TestFailure } from '../../types/autonomous.types';

describe('ReflexionEngine', () => {
    let engine: ReflexionEngine;

    beforeEach(() => {
        engine = new ReflexionEngine();
    });

    describe('detectErrorType', () => {
        it('should detect TypeError', () => {
            const type = (engine as any).detectErrorType('TypeError: Cannot read property');
            expect(type).toBe('TypeError');
        });

        it('should detect AssertionError', () => {
            const type = (engine as any).detectErrorType('Expected 100 toBe 50');
            expect(type).toBe('AssertionError');
        });

        it('should detect ReferenceError', () => {
            const type = (engine as any).detectErrorType('ReferenceError: x is not defined');
            expect(type).toBe('ReferenceError');
        });
    });

    describe('detectCommonPatterns', () => {
        it('should detect missing multiplication', () => {
            const failure: TestFailure = {
                testName: 'calc test',
                errorMessage: 'Expected 100, received 50',
                stackTrace: '',
                expectedValue: '100',
                receivedValue: '50',
            };

            const pattern = (engine as any).detectCommonPatterns(failure);

            expect(pattern).not.toBeNull();
            expect(pattern?.rootCause).toContain('multiplication');
            expect(pattern?.rootCause).toContain('2');
        });

        it('should detect undefined variable', () => {
            const failure: TestFailure = {
                testName: 'test',
                errorMessage: 'ReferenceError: myVar is not defined',
                stackTrace: '',
            };

            const pattern = (engine as any).detectCommonPatterns(failure);

            expect(pattern).not.toBeNull();
            expect(pattern?.rootCause).toContain('myVar');
            expect(pattern?.suggestedFix).toContain('import');
        });

        it('should detect missing null check', () => {
            const failure: TestFailure = {
                testName: 'test',
                errorMessage: 'Cannot read property of undefined',
                stackTrace: '',
            };

            const pattern = (engine as any).detectCommonPatterns(failure);

            expect(pattern).not.toBeNull();
            expect(pattern?.rootCause).toContain('null');
        });
    });

    describe('validateFix', () => {
        it('should reject dangerous fixes', () => {
            expect(engine.validateFix('rm -rf /')).toBe(false);
            expect(engine.validateFix('DROP TABLE users')).toBe(false);
            expect(engine.validateFix('eval(userInput)')).toBe(false);
        });

        it('should accept safe fixes', () => {
            expect(engine.validateFix('return value * 2;')).toBe(true);
            expect(engine.validateFix('if (!value) throw new Error();')).toBe(true);
        });
    });
});
