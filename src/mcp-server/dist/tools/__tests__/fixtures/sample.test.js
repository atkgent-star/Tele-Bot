"use strict";
/**
 * Simple fixture test to verify TestRunner works
 */
describe('Sample Test for TestRunner', () => {
    it('should pass simple assertion', () => {
        expect(1 + 1).toBe(2);
    });
    it('should fail with clear error', () => {
        const result = 10 * 5;
        expect(result).toBe(100); // Intentional failure: should be 50
    });
});
