/**
 * Context Manager - Manages AI context (which files are loaded)
 * 
 * Auto-loads relevant files based on user query and current file
 */

import { SearchEngine } from './search-engine.js';
import type {
    FileContext,
    ContextLoadingOptions
} from '../types/smart-architect.types.js';

export class ContextManager {
    private context: FileContext[] = [];
    private maxFiles: number;
    private searchEngine: SearchEngine;

    constructor(searchEngine: SearchEngine, maxFiles: number = 10) {
        this.searchEngine = searchEngine;
        this.maxFiles = maxFiles;
    }

    /**
     * Auto-load relevant files based on user query
     */
    async loadRelevantFiles(
        query: string,
        options: ContextLoadingOptions = {}
    ): Promise<string[]> {
        const { currentFile, includeTests = false } = options;
        const relevantFiles: FileContext[] = [];

        // 1. Search for symbols mentioned in query
        const symbols = this.extractSymbols(query);
        for (const symbol of symbols) {
            const results = this.searchEngine.search(symbol, { limit: 3 });

            for (const result of results) {
                // Skip test files if not included
                if (!includeTests && this.isTestFile(result.path)) {
                    continue;
                }

                relevantFiles.push({
                    path: result.path,
                    reason: `Contains symbol: ${symbol}`,
                    score: result.score || 1,
                });
            }
        }

        // 2. If current file is known, load its dependencies
        if (currentFile) {
            const deps = this.searchEngine.getDependencies(currentFile);
            for (const dep of deps) {
                relevantFiles.push({
                    path: dep,
                    reason: 'Dependency of current file',
                    score: 0.9,
                });
            }

            // Also load files that import current file
            const importedBy = this.searchEngine.getImportedBy(currentFile);
            for (const file of importedBy.slice(0, 2)) {
                relevantFiles.push({
                    path: file,
                    reason: 'Imports current file',
                    score: 0.8,
                });
            }
        }

        // 3. Full-text search for additional context
        const fullTextResults = this.searchEngine.fullTextSearch(query, 5);
        for (const result of fullTextResults) {
            if (!includeTests && this.isTestFile(result.path)) {
                continue;
            }

            relevantFiles.push({
                path: result.path,
                reason: 'Matches query keywords',
                score: result.score / 100, // Normalize score
            });
        }

        // 4. Remove duplicates and rank by score
        const uniqueFiles = this.deduplicateFiles(relevantFiles);
        const ranked = uniqueFiles
            .sort((a, b) => b.score - a.score)
            .slice(0, this.maxFiles);

        this.context = ranked;
        return ranked.map((f) => f.path);
    }

    /**
     * Get current context
     */
    getContext(): FileContext[] {
        return this.context;
    }

    /**
     * Manually add file to context
     */
    addToContext(filePath: string, reason: string = 'Manual'): void {
        // Check if already in context
        if (this.context.some((f) => f.path === filePath)) {
            return;
        }

        // If at max capacity, remove lowest score
        if (this.context.length >= this.maxFiles) {
            this.context.pop();
        }

        this.context.push({
            path: filePath,
            reason,
            score: 1,
        });
    }

    /**
     * Remove file from context
     */
    removeFromContext(filePath: string): void {
        this.context = this.context.filter((f) => f.path !== filePath);
    }

    /**
     * Clear all context
     */
    clearContext(): void {
        this.context = [];
    }

    /**
     * Get context summary (for display)
     */
    getContextSummary(): string {
        if (this.context.length === 0) {
            return 'No files loaded in context';
        }

        const lines = this.context.map((f, i) => {
            const score = (f.score * 100).toFixed(0);
            return `${i + 1}. ${f.path} (${score}% - ${f.reason})`;
        });

        return `Loaded ${this.context.length} files:\n${lines.join('\n')}`;
    }

    /**
     * Extract symbols from natural language query
     */
    private extractSymbols(query: string): string[] {
        // Extract PascalCase and camelCase words
        const regex = /\b[A-Z][a-z]+(?:[A-Z][a-z]+)*\b|\b[a-z]+(?:[A-Z][a-z]+)+\b/g;
        const matches = query.match(regex) || [];

        // Also extract quoted words
        const quoted = query.match(/"([^"]+)"|'([^']+)'/g) || [];
        const quotedWords = quoted.map((q) => q.replace(/['"]/g, ''));

        return [...new Set([...matches, ...quotedWords])];
    }

    /**
     * Check if file is a test file
     */
    private isTestFile(filePath: string): boolean {
        return (
            filePath.includes('.test.') ||
            filePath.includes('.spec.') ||
            filePath.includes('__tests__')
        );
    }

    /**
     * Remove duplicate files (keep highest score)
     */
    private deduplicateFiles(files: FileContext[]): FileContext[] {
        const map = new Map<string, FileContext>();

        for (const file of files) {
            const existing = map.get(file.path);
            if (!existing || file.score > existing.score) {
                map.set(file.path, file);
            }
        }

        return Array.from(map.values());
    }

    /**
     * Set max files limit
     */
    setMaxFiles(max: number): void {
        this.maxFiles = max;

        // Trim context if needed
        if (this.context.length > max) {
            this.context = this.context.slice(0, max);
        }
    }
}
