/**
 * TypeScript Parser - Parses TypeScript files using TS Compiler API
 * 
 * Extracts symbols, imports, exports for indexing
 */

import ts from 'typescript';
import fs from 'fs';
import path from 'path';
import type { FileMetadata, Symbol, SymbolType } from '../types/smart-architect.types.js';

export class TypeScriptParser {
    /**
     * Parse TypeScript file
     */
    async parseFile(filePath: string): Promise<FileMetadata> {
        const content = fs.readFileSync(filePath, 'utf-8');
        const stats = fs.statSync(filePath);

        // Create source file
        const sourceFile = ts.createSourceFile(
            filePath,
            content,
            ts.ScriptTarget.Latest,
            true
        );

        // Extract symbols
        const symbols = this.extractSymbols(sourceFile);

        // Extract imports
        const imports = this.extractImports(sourceFile, filePath);

        // Extract exports
        const exports = this.extractExports(sourceFile);

        return {
            path: filePath,
            name: path.basename(filePath),
            ext: path.extname(filePath),
            size: stats.size,
            mtime: stats.mtimeMs,
            symbols,
            imports,
            exports,
        };
    }

    /**
     * Extract symbols (functions, classes, etc.)
     */
    private extractSymbols(sourceFile: ts.SourceFile): Symbol[] {
        const symbols: Symbol[] = [];

        const visit = (node: ts.Node) => {
            // Function declarations
            if (ts.isFunctionDeclaration(node) && node.name) {
                symbols.push({
                    name: node.name.text,
                    type: 'function',
                    line: sourceFile.getLineAndCharacterOfPosition(node.getStart()).line + 1,
                    signature: this.getFunctionSignature(node),
                    documentation: this.getJsDocComment(node),
                });
            }

            // Class declarations
            if (ts.isClassDeclaration(node) && node.name) {
                symbols.push({
                    name: node.name.text,
                    type: 'class',
                    line: sourceFile.getLineAndCharacterOfPosition(node.getStart()).line + 1,
                    documentation: this.getJsDocComment(node),
                });
            }

            // Interface declarations
            if (ts.isInterfaceDeclaration(node)) {
                symbols.push({
                    name: node.name.text,
                    type: 'interface',
                    line: sourceFile.getLineAndCharacterOfPosition(node.getStart()).line + 1,
                    documentation: this.getJsDocComment(node),
                });
            }

            // Type alias declarations
            if (ts.isTypeAliasDeclaration(node)) {
                symbols.push({
                    name: node.name.text,
                    type: 'type',
                    line: sourceFile.getLineAndCharacterOfPosition(node.getStart()).line + 1,
                    documentation: this.getJsDocComment(node),
                });
            }

            // Variable declarations
            if (ts.isVariableStatement(node)) {
                node.declarationList.declarations.forEach((decl) => {
                    if (ts.isIdentifier(decl.name)) {
                        const isConst = node.declarationList.flags & ts.NodeFlags.Const;
                        symbols.push({
                            name: decl.name.text,
                            type: isConst ? 'const' : 'variable',
                            line: sourceFile.getLineAndCharacterOfPosition(decl.getStart()).line + 1,
                        });
                    }
                });
            }

            ts.forEachChild(node, visit);
        };

        visit(sourceFile);
        return symbols;
    }

    /**
     * Extract imports
     */
    private extractImports(sourceFile: ts.SourceFile, currentFilePath: string): string[] {
        const imports: string[] = [];
        const currentDir = path.dirname(currentFilePath);

        const visit = (node: ts.Node) => {
            if (ts.isImportDeclaration(node)) {
                const moduleSpecifier = node.moduleSpecifier;
                if (ts.isStringLiteral(moduleSpecifier)) {
                    const importPath = moduleSpecifier.text;

                    // Resolve relative imports
                    if (importPath.startsWith('.')) {
                        const resolved = path.resolve(currentDir, importPath);
                        imports.push(this.normalizeImportPath(resolved));
                    } else {
                        // External package
                        imports.push(importPath);
                    }
                }
            }

            ts.forEachChild(node, visit);
        };

        visit(sourceFile);
        return imports;
    }

    /**
     * Extract exports
     */
    private extractExports(sourceFile: ts.SourceFile): string[] {
        const exports: string[] = [];

        const visit = (node: ts.Node) => {
            // Export declarations
            if (ts.isExportDeclaration(node)) {
                // export { foo, bar }
                if (node.exportClause && ts.isNamedExports(node.exportClause)) {
                    node.exportClause.elements.forEach((element) => {
                        exports.push(element.name.text);
                    });
                }
            }

            // Export assignments
            if (ts.isExportAssignment(node)) {
                // export default Foo
                exports.push('default');
            }

            // Exported functions/classes
            // Fix: Cast node to any to check for modifiers property (TS version compatibility)
            if ((node as any).modifiers?.some((m: any) => m.kind === ts.SyntaxKind.ExportKeyword)) {
                if (ts.isFunctionDeclaration(node) && node.name) {
                    exports.push(node.name.text);
                }
                if (ts.isClassDeclaration(node) && node.name) {
                    exports.push(node.name.text);
                }
                if (ts.isInterfaceDeclaration(node)) {
                    exports.push(node.name.text);
                }
                if (ts.isTypeAliasDeclaration(node)) {
                    exports.push(node.name.text);
                }
            }

            ts.forEachChild(node, visit);
        };

        visit(sourceFile);
        return exports;
    }

    /**
     * Get function signature
     */
    private getFunctionSignature(node: ts.FunctionDeclaration): string {
        const params = node.parameters
            .map((p) => {
                const name = p.name.getText();
                const type = p.type ? `: ${p.type.getText()}` : '';
                return `${name}${type}`;
            })
            .join(', ');

        const returnType = node.type ? `: ${node.type.getText()}` : '';
        return `(${params})${returnType}`;
    }

    /**
     * Get JSDoc comment
     */
    private getJsDocComment(node: ts.Node): string | undefined {
        const jsDoc = (node as any).jsDoc;
        if (jsDoc && jsDoc.length > 0) {
            return jsDoc[0].comment;
        }
        return undefined;
    }

    /**
     * Normalize import path (remove extensions, normalize slashes)
     */
    private normalizeImportPath(importPath: string): string {
        // Remove .ts, .tsx, .js, .jsx extensions
        let normalized = importPath.replace(/\.(ts|tsx|js|jsx)$/, '');

        // Normalize path separators
        normalized = normalized.replace(/\\/g, '/');

        return normalized;
    }
}
