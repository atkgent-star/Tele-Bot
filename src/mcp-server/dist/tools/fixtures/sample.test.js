"use strict";
describe('Sample Test Fixture', () => {
    test('passes basic math', () => {
        expect(1 + 1).toBe(2);
    });
    test('fails intentionally to verify runner behavior', () => {
        expect(1 + 1).toBe(3);
    });
});
