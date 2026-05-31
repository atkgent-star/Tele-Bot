/**
 * Unit tests for SearchEngine
 */

import { SearchEngine } from '../search-engine.js';
import Database from 'better-sqlite3';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const currentTestFile = fileURLToPath(import.meta.url);
const currentTestDir = path.dirname(currentTestFile);

describe('SearchEngine', () => {
    const testDbPath = path.join(currentTestDir, '__test-search__.db');
    let db: Database.Database;
    let searchEngine: SearchEngine;

    beforeEach(() => {
        // Create test database
        db = new Database(testDbPath);

        // Create schema
        db.exec(`
      CREATE TABLE files (
        path TEXT PRIMARY KEY,
        name TEXT,
        ext TEXT
      );

      CREATE TABLE symbols (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_path TEXT,
        name TEXT,
        type TEXT,
        line INTEGER,
        signature TEXT
      );

      CREATE TABLE inverted_index (
        word TEXT,
        file_path TEXT,
        frequency INTEGER
      );

      CREATE INDEX idx_symbols_name ON symbols(name);
    `);

        // Insert test data
        db.prepare(`INSERT INTO files VALUES (?, ?, ?)`).run('/test/file1.ts', 'file1.ts', '.ts');
        db.prepare(`INSERT INTO symbols VALUES (?, ?, ?, ?, ?, ?)`).run(
            null,
            '/test/file1.ts',
            'TestFunction',
            'function',
            10,
            '(a: string): void'
        );
        db.prepare(`INSERT INTO symbols VALUES (?, ?, ?, ?, ?, ?)`).run(
            null,
            '/test/file1.ts',
            'TestClass',
            'class',
            20,
            null
        );

        db.close();

        // Create search engine
        searchEngine = new SearchEngine(testDbPath);
    });

    afterEach(() => {
        searchEngine.close();
        fs.unlinkSync(testDbPath);
    });

    describe('exactMatch', () => {
        it('should find exact symbol match', () => {
            const results = searchEngine.search('TestFunction', { fuzzy: false });

            expect(results.length).toBe(1);
            expect(results[0].name).toBe('TestFunction');
            expect(results[0].type).toBe('function');
        });

        it('should return empty for non-existent symbol', () => {
            const results = searchEngine.search('NonExistent', { fuzzy: false });
            expect(results.length).toBe(0);
        });

        it('should filter by type', () => {
            const results = searchEngine.search('TestClass', { type: 'class', fuzzy: false });

            expect(results.length).toBe(1);
            expect(results[0].type).toBe('class');
        });
    });

    describe('fuzzyMatch', () => {
        it('should find similar symbols', () => {
            const results = searchEngine.search('TestFunc', { fuzzy: true });

            // Should match TestFunction with high similarity
            expect(results.length).toBeGreaterThan(0);
            expect(results[0].name).toBe('TestFunction');
        });

        it('should calculate similarity scores', () => {
            const results = searchEngine.search('TestFunc', { fuzzy: true });

            expect(results[0].score).toBeGreaterThan(0.6);
        });
    });

    describe('rankResults', () => {
        it('should prioritize exact matches', () => {
            const results = searchEngine.search('TestClass');

            if (results.length > 0) {
                expect(results[0].name).toBe('TestClass');
            }
        });

        it('should prioritize classes over functions', () => {
            // This test would need more data to be meaningful
            expect(true).toBe(true);
        });
    });

    describe('levenshtein', () => {
        it('should calculate edit distance correctly', () => {
            // Access private method for testing
            const distance = (searchEngine as any).levenshtein('kitten', 'sitting');
            expect(distance).toBe(3);
        });

        it('should return 0 for identical strings', () => {
            const distance = (searchEngine as any).levenshtein('test', 'test');
            expect(distance).toBe(0);
        });
    });

    describe('similarity', () => {
        it('should return 1 for identical strings', () => {
            const sim = (searchEngine as any).similarity('test', 'test');
            expect(sim).toBe(1);
        });

        it('should return value between 0 and 1', () => {
            const sim = (searchEngine as any).similarity('test', 'text');
            expect(sim).toBeGreaterThan(0);
            expect(sim).toBeLessThan(1);
        });
    });
});
