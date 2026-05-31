/**
 * Smart Architect - Main orchestrator for codebase understanding
 *
 * Combines CodebaseIndexer, SearchEngine, and ContextManager
 */
import path from 'path';
import { CodebaseIndexer } from './indexer.js';
import { SearchEngine } from './search-engine.js';
import { ContextManager } from './context-manager.js';
export class SmartArchitect {
    indexer;
    searchEngine;
    contextManager;
    dbPath;
    constructor(options) {
        this.dbPath = options.dbPath || path.join(options.projectRoot, '.abi-index.db');
        this.indexer = new CodebaseIndexer(this.dbPath, {
            projectRoot: options.projectRoot,
        });
        this.searchEngine = new SearchEngine(this.dbPath);
        this.contextManager = new ContextManager(this.searchEngine, options.maxContextFiles || 10);
    }
    /**
     * Index project (first-time setup)
     */
    async indexProject() {
        await this.indexer.indexProject((progress) => {
            if (progress.current % 10 === 0) {
                console.log(`Indexing: ${progress.percentage.toFixed(0)}% (${progress.current}/${progress.total})`);
            }
        });
        const stats = this.indexer.getStats();
        console.log(`📊 Index stats: ${stats.files} files, ${stats.symbols} symbols, ${stats.words} words`);
    }
    /**
     * Watch for file changes
     */
    watchChanges() {
        this.indexer.watchChanges();
    }
    /**
     * Search for symbols
     */
    search(query, options) {
        return this.searchEngine.search(query, options);
    }
    /**
     * Load relevant files for AI context
     */
    async loadContext(query, options) {
        await this.contextManager.loadRelevantFiles(query, options);
        return this.contextManager.getContext();
    }
    /**
     * Get current context
     */
    getContext() {
        return this.contextManager.getContext();
    }
    /**
     * Get context summary
     */
    getContextSummary() {
        return this.contextManager.getContextSummary();
    }
    /**
     * Add file to context manually
     */
    addToContext(filePath, reason) {
        this.contextManager.addToContext(filePath, reason);
    }
    /**
     * Clear context
     */
    clearContext() {
        this.contextManager.clearContext();
    }
    /**
     * Get index statistics
     */
    getStats() {
        return this.indexer.getStats();
    }
    /**
     * Close all connections
     */
    close() {
        this.indexer.close();
        this.searchEngine.close();
    }
}
