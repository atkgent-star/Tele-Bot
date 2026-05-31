/**
 * Search Engine - Fast search across indexed codebase
 * 
 * Supports exact match, fuzzy match, and full-text search
 */

import Database from 'better-sqlite3';
import type { SearchResult, SearchOptions, SymbolType } from '../types/smart-architect.types.js';

export class SearchEngine {
    private db: Database.Database;

    constructor(dbPath: string) {
        this.db = new Database(dbPath, { readonly: true });
    }

    /**
     * Search for symbols/files
     */
    search(query: string, options: SearchOptions = {}): SearchResult[] {
        const { type, ext, limit = 20, fuzzy = true } = options;

        // Try exact match first
        let results = this.exactMatch(query, type, ext);

        // If no results and fuzzy enabled, try fuzzy match
        if (results.length === 0 && fuzzy) {
            results = this.fuzzyMatch(query, type, ext);
        }

        // Rank results by relevance
        results = this.rankResults(results, query);

        return results.slice(0, limit);
    }

    /**
     * Exact match search
     */
    private exactMatch(query: string, type?: SymbolType, ext?: string): SearchResult[] {
        let sql = `
      SELECT s.name, s.type, s.line, s.signature, f.path
      FROM symbols s
      JOIN files f ON s.file_path = f.path
      WHERE s.name = ?
    `;

        const params: any[] = [query];

        if (type) {
            sql += ` AND s.type = ?`;
            params.push(type);
        }

        if (ext) {
            sql += ` AND f.ext = ?`;
            params.push(ext);
        }

        const stmt = this.db.prepare(sql);
        return stmt.all(...params) as SearchResult[];
    }

    /**
     * Fuzzy match using Levenshtein distance
     */
    private fuzzyMatch(query: string, type?: SymbolType, ext?: string): SearchResult[] {
        // Get all symbols (with optional filters)
        let sql = `
      SELECT s.name, s.type, s.line, s.signature, f.path
      FROM symbols s
      JOIN files f ON s.file_path = f.path
      WHERE 1=1
    `;

        const params: any[] = [];

        if (type) {
            sql += ` AND s.type = ?`;
            params.push(type);
        }

        if (ext) {
            sql += ` AND f.ext = ?`;
            params.push(ext);
        }

        const stmt = this.db.prepare(sql);
        const symbols = stmt.all(...params) as SearchResult[];

        // Calculate similarity scores
        const qLower = query.toLowerCase();
        const scored = symbols.map((s) => {
            const nameLower = s.name.toLowerCase();
            const baseScore = this.similarity(qLower, nameLower);

            let score = baseScore;
            if (nameLower === qLower) {
                score = 1.0;
            } else if (nameLower.startsWith(qLower) && nameLower.length > qLower.length) {
                // Prefer longer symbol names when query is a prefix (classic shorthand search)
                score = 1.0;
            } else if (nameLower.startsWith(qLower)) {
                score = 0.99;
            }

            return {
                ...s,
                score,
            };
        });

        // Filter by threshold (>0.6)
        return scored.filter((s) => (s.score || 0) > 0.6);
    }

    /**
     * Full-text search using inverted index
     */
    fullTextSearch(query: string, limit: number = 20): Array<{ path: string; score: number }> {
        const words = query.toLowerCase().split(/\s+/);
        const results = new Map<string, number>();

        for (const word of words) {
            const stmt = this.db.prepare(`
        SELECT file_path, frequency
        FROM inverted_index
        WHERE word LIKE ?
      `);

            const matches = stmt.all(`%${word}%`) as Array<{ file_path: string; frequency: number }>;

            for (const match of matches) {
                const currentScore = results.get(match.file_path) || 0;
                results.set(match.file_path, currentScore + match.frequency);
            }
        }

        // Convert to array and sort by score
        return Array.from(results.entries())
            .map(([path, score]) => ({ path, score }))
            .sort((a, b) => b.score - a.score)
            .slice(0, limit);
    }

    /**
     * Get file dependencies (imports)
     */
    getDependencies(filePath: string): string[] {
        const normalizedPath = filePath.replace(/\\/g, '/');
        const stmt = this.db.prepare(`
      SELECT import_path
      FROM imports
      WHERE file_path = ?
    `);

        const results = stmt.all(normalizedPath) as Array<{ import_path: string }>;
        return results.map((r) => r.import_path);
    }

    /**
     * Get files that import this file
     */
    getImportedBy(filePath: string): string[] {
        const normalizedPath = filePath.replace(/\\/g, '/');
        const stmt = this.db.prepare(`
      SELECT file_path
      FROM imports
      WHERE import_path LIKE ?
    `);

        const results = stmt.all(`%${normalizedPath}%`) as Array<{ file_path: string }>;
        return results.map((r) => r.file_path);
    }

    /**
     * Get all symbols in a file
     */
    getFileSymbols(filePath: string): SearchResult[] {
        const normalizedPath = filePath.replace(/\\/g, '/');
        const stmt = this.db.prepare(`
      SELECT name, type, line, signature, ? as path
      FROM symbols
      WHERE file_path = ?
    `);

        return stmt.all(normalizedPath, normalizedPath) as SearchResult[];
    }

    /**
     * Rank results by relevance
     */
    private rankResults(results: SearchResult[], query: string): SearchResult[] {
        return results.sort((a, b) => {
            // Exact match first
            if (a.name === query && b.name !== query) return -1;
            if (b.name === query && a.name !== query) return 1;

            // Then by similarity score
            const scoreA = a.score || 0;
            const scoreB = b.score || 0;
            if (scoreA !== scoreB) return scoreB - scoreA;

            // Then by type priority (class > function > interface > type > variable)
            const typePriority: Record<string, number> = {
                class: 5,
                function: 4,
                interface: 3,
                type: 2,
                variable: 1,
                const: 1,
            };

            const priorityA = typePriority[a.type] || 0;
            const priorityB = typePriority[b.type] || 0;
            return priorityB - priorityA;
        });
    }

    /**
     * Calculate string similarity (0-1)
     */
    private similarity(a: string, b: string): number {
        const distance = this.levenshtein(a, b);
        const maxLen = Math.max(a.length, b.length);
        return 1 - distance / maxLen;
    }

    /**
     * Levenshtein distance algorithm
     */
    private levenshtein(a: string, b: string): number {
        const matrix: number[][] = [];

        for (let i = 0; i <= b.length; i++) {
            matrix[i] = [i];
        }

        for (let j = 0; j <= a.length; j++) {
            matrix[0][j] = j;
        }

        for (let i = 1; i <= b.length; i++) {
            for (let j = 1; j <= a.length; j++) {
                if (b.charAt(i - 1) === a.charAt(j - 1)) {
                    matrix[i][j] = matrix[i - 1][j - 1];
                } else {
                    matrix[i][j] = Math.min(
                        matrix[i - 1][j - 1] + 1, // substitution
                        matrix[i][j - 1] + 1, // insertion
                        matrix[i - 1][j] + 1 // deletion
                    );
                }
            }
        }

        return matrix[b.length][a.length];
    }

    /**
     * Close database
     */
    close(): void {
        this.db.close();
    }
}
