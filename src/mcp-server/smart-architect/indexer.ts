/**
 * Codebase Indexer - Indexes TypeScript/JavaScript codebase for fast search
 * 
 * Uses SQLite for storage with inverted index for full-text search
 */

import Database from 'better-sqlite3';
import fs from 'fs/promises';
import path from 'path';
import chokidar, { FSWatcher } from 'chokidar';
import { TypeScriptParser } from './typescript-parser.js';
import type {
    IndexingOptions,
    IndexingProgress,
    FileMetadata
} from '../types/smart-architect.types.js';

export class CodebaseIndexer {
    private db: Database.Database;
    private parser: TypeScriptParser;
    private watcher: FSWatcher | null = null;
    private projectRoot: string;
    private extensions: string[];
    private exclude: string[];

    constructor(dbPath: string, options: Partial<IndexingOptions> = {}) {
        this.db = new Database(dbPath);
        this.parser = new TypeScriptParser();
        this.projectRoot = options.projectRoot || process.cwd();
        this.extensions = options.extensions || ['.ts', '.tsx', '.js', '.jsx'];
        this.exclude = options.exclude || ['node_modules', 'dist', 'build', '.git'];

        this.initDatabase();
    }

    /**
     * Initialize SQLite database schema
     */
    private initDatabase(): void {
        this.db.exec(`
      CREATE TABLE IF NOT EXISTS files (
        path TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        ext TEXT NOT NULL,
        size INTEGER NOT NULL,
        mtime INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS symbols (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_path TEXT NOT NULL,
        name TEXT NOT NULL,
        type TEXT NOT NULL,
        line INTEGER NOT NULL,
        signature TEXT,
        documentation TEXT,
        FOREIGN KEY (file_path) REFERENCES files(path) ON DELETE CASCADE
      );

      CREATE TABLE IF NOT EXISTS imports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        file_path TEXT NOT NULL,
        import_path TEXT NOT NULL,
        FOREIGN KEY (file_path) REFERENCES files(path) ON DELETE CASCADE
      );

      CREATE TABLE IF NOT EXISTS inverted_index (
        word TEXT NOT NULL,
        file_path TEXT NOT NULL,
        frequency INTEGER NOT NULL,
        PRIMARY KEY (word, file_path),
        FOREIGN KEY (file_path) REFERENCES files(path) ON DELETE CASCADE
      );

      CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(name);
      CREATE INDEX IF NOT EXISTS idx_symbols_type ON symbols(type);
      CREATE INDEX IF NOT EXISTS idx_inverted_word ON inverted_index(word);
      CREATE INDEX IF NOT EXISTS idx_imports_file ON imports(file_path);
      CREATE INDEX IF NOT EXISTS idx_imports_import ON imports(import_path);
    `);
    }

    /**
     * Index entire project
     */
    async indexProject(
        onProgress?: (progress: IndexingProgress) => void
    ): Promise<void> {
        console.log('🔍 Indexing project:', this.projectRoot);
        const startTime = Date.now();

        // Find all files
        const files = await this.findFiles(this.projectRoot);
        const total = files.length;

        console.log(`📁 Found ${total} files to index`);

        // Index files
        for (let i = 0; i < files.length; i++) {
            const file = files[i];

            try {
                await this.indexFile(file);

                if (onProgress) {
                    onProgress({
                        total,
                        current: i + 1,
                        currentFile: file,
                        percentage: ((i + 1) / total) * 100,
                    });
                }

                if ((i + 1) % 10 === 0) {
                    console.log(`Progress: ${i + 1}/${total} files`);
                }
            } catch (error: any) {
                console.warn(`⚠️  Failed to index ${file}:`, error.message);
            }
        }

        const duration = ((Date.now() - startTime) / 1000).toFixed(2);
        console.log(`✅ Indexed ${total} files in ${duration}s`);
    }

    /**
     * Index single file
     */
    async indexFile(filePath: string): Promise<void> {
        const metadata = await this.parser.parseFile(filePath);

        // Begin transaction for atomic updates
        const insertFile = this.db.prepare(`
      INSERT OR REPLACE INTO files (path, name, ext, size, mtime)
      VALUES (?, ?, ?, ?, ?)
    `);

        const insertSymbol = this.db.prepare(`
      INSERT INTO symbols (file_path, name, type, line, signature, documentation)
      VALUES (?, ?, ?, ?, ?, ?)
    `);

        const insertImport = this.db.prepare(`
      INSERT INTO imports (file_path, import_path)
      VALUES (?, ?)
    `);

        const insertWord = this.db.prepare(`
      INSERT OR REPLACE INTO inverted_index (word, file_path, frequency)
      VALUES (?, ?, ?)
    `);

        const deleteSymbols = this.db.prepare(`DELETE FROM symbols WHERE file_path = ?`);
        const deleteImports = this.db.prepare(`DELETE FROM imports WHERE file_path = ?`);
        const deleteWords = this.db.prepare(`DELETE FROM inverted_index WHERE file_path = ?`);

        // Pre-calculate inverted index data (async)
        const content = await fs.readFile(filePath, 'utf-8');
        const words = this.tokenize(content);
        const wordFreq = new Map<string, number>();

        for (const word of words) {
            wordFreq.set(word, (wordFreq.get(word) || 0) + 1);
        }

        const transaction = this.db.transaction(() => {
            const normalizedPath = metadata.path.replace(/\\/g, '/');
            // Insert file
            insertFile.run(normalizedPath, metadata.name, metadata.ext, metadata.size, metadata.mtime);

            // Delete old data
            deleteSymbols.run(normalizedPath);
            deleteImports.run(normalizedPath);
            deleteWords.run(normalizedPath);

            // Insert symbols
            for (const symbol of metadata.symbols) {
                insertSymbol.run(
                    normalizedPath,
                    symbol.name,
                    symbol.type,
                    symbol.line,
                    symbol.signature || null,
                    symbol.documentation || null
                );
            }

            // Insert imports
            for (const importPath of metadata.imports) {
                insertImport.run(normalizedPath, importPath);
            }

            // Build inverted index

            for (const [word, freq] of wordFreq) {
                insertWord.run(word, normalizedPath, freq);
            }
        });

        transaction();
    }

    /**
     * Find all TypeScript/JavaScript files
     */
    private async findFiles(dir: string): Promise<string[]> {
        const files: string[] = [];

        const walk = async (currentDir: string) => {
            const entries = await fs.readdir(currentDir, { withFileTypes: true });

            for (const entry of entries) {
                const fullPath = path.join(currentDir, entry.name);

                // Skip excluded directories
                if (this.exclude.some((ex) => fullPath.includes(ex))) {
                    continue;
                }

                if (entry.isDirectory()) {
                    await walk(fullPath);
                } else if (entry.isFile()) {
                    const ext = path.extname(entry.name);
                    if (this.extensions.includes(ext)) {
                        files.push(fullPath.replace(/\\/g, '/'));
                    }
                }
            }
        };

        await walk(dir);
        return files;
    }

    /**
     * Tokenize content for inverted index
     */
    private tokenize(content: string): string[] {
        // Remove comments and strings
        const cleaned = content
            .replace(/\/\*[\s\S]*?\*\//g, '') // Block comments
            .replace(/\/\/.*/g, '') // Line comments
            .replace(/"[^"]*"/g, '') // Double quotes
            .replace(/'[^']*'/g, '') // Single quotes
            .replace(/`[^`]*`/g, ''); // Template literals

        // Extract words (alphanumeric + underscore)
        const words = cleaned.match(/\b[a-zA-Z_][a-zA-Z0-9_]*\b/g) || [];

        // Filter out common keywords
        const keywords = new Set(['const', 'let', 'var', 'function', 'class', 'if', 'else', 'for', 'while', 'return']);

        return words
            .filter((w) => w.length > 2 && !keywords.has(w))
            .map((w) => w.toLowerCase());
    }

    /**
     * Watch for file changes
     */
    watchChanges(): void {
        console.log('👀 Watching for file changes...');

        this.watcher = chokidar.watch(this.projectRoot, {
            ignored: this.exclude.map((ex) => `**/${ex}/**`),
            ignoreInitial: true,
            awaitWriteFinish: {
                stabilityThreshold: 500,
                pollInterval: 100,
            },
        });

        this.watcher.on('change', async (filePath) => {
            const ext = path.extname(filePath);
            if (this.extensions.includes(ext)) {
                console.log(`📝 Re-indexing: ${path.basename(filePath)}`);
                await this.indexFile(filePath);
            }
        });

        this.watcher.on('unlink', (filePath) => {
            console.log(`🗑️  Removing: ${path.basename(filePath)}`);
            this.removeFile(filePath);
        });
    }

    /**
     * Remove file from index
     */
    private removeFile(filePath: string): void {
        const stmt = this.db.prepare(`DELETE FROM files WHERE path = ?`);
        stmt.run(filePath.replace(/\\/g, '/'));
    }

    /**
     * Get index statistics
     */
    getStats(): { files: number; symbols: number; words: number } {
        const files = this.db.prepare(`SELECT COUNT(*) as count FROM files`).get() as { count: number };
        const symbols = this.db.prepare(`SELECT COUNT(*) as count FROM symbols`).get() as { count: number };
        const words = this.db.prepare(`SELECT COUNT(DISTINCT word) as count FROM inverted_index`).get() as { count: number };

        return {
            files: files.count,
            symbols: symbols.count,
            words: words.count,
        };
    }

    /**
     * Close database and watcher
     */
    close(): void {
        if (this.watcher) {
            this.watcher.close();
        }
        this.db.close();
    }
}
