/**
 * Type definitions for Smart Architect subsystem
 */

/**
 * File metadata from indexing
 */
export interface FileMetadata {
    path: string;
    name: string;
    ext: string;
    size: number;
    mtime: number;
    symbols: Symbol[];
    imports: string[];
    exports: string[];
}

/**
 * Symbol (function, class, variable, etc.)
 */
export interface Symbol {
    name: string;
    type: SymbolType;
    line: number;
    signature?: string;
    documentation?: string;
}

export type SymbolType = 'function' | 'class' | 'interface' | 'type' | 'variable' | 'const';

/**
 * Search result
 */
export interface SearchResult {
    name: string;
    type: SymbolType;
    line: number;
    signature?: string;
    path: string;
    score?: number;
}

/**
 * Search options
 */
export interface SearchOptions {
    type?: SymbolType;
    ext?: string;
    limit?: number;
    fuzzy?: boolean;
}

/**
 * File context for AI
 */
export interface FileContext {
    path: string;
    reason: string;
    score: number;
    symbols?: Symbol[];
}

/**
 * Dependency edge
 */
export interface DependencyEdge {
    from: string;
    to: string;
    type: 'import' | 'export';
    line: number;
}

/**
 * Dependency graph
 */
export interface DependencyGraph {
    nodes: FileNode[];
    edges: DependencyEdge[];
}

/**
 * File node in dependency graph
 */
export interface FileNode {
    id: string;
    path: string;
    imports: string[];
    importedBy: string[];
}

/**
 * Indexing options
 */
export interface IndexingOptions {
    projectRoot: string;
    extensions?: string[];
    exclude?: string[];
    maxFiles?: number;
}

/**
 * Indexing progress
 */
export interface IndexingProgress {
    total: number;
    current: number;
    currentFile: string;
    percentage: number;
}

/**
 * Context loading options
 */
export interface ContextLoadingOptions {
    maxFiles?: number;
    currentFile?: string;
    includeTests?: boolean;
}
