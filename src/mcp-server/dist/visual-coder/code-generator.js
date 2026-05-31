/**
 * Code Generator - Generates production-ready code from ComponentTree
 *
 * Supports multiple frameworks (React, Vue, Svelte) and CSS frameworks
 */
import prettier from 'prettier';
import { ReactTemplate } from './templates/react-template.js';
export class CodeGenerator {
    templates;
    constructor() {
        this.templates = new Map([
            ['react', new ReactTemplate()],
            // TODO: Add Vue and Svelte templates
        ]);
    }
    /**
     * Generate production-ready code
     */
    async generateCode(tree, options = {}) {
        const fullOptions = {
            framework: options.framework || 'react',
            typescript: options.typescript ?? true,
            cssFramework: options.cssFramework || 'tailwind',
            componentName: options.componentName || tree.name,
            includeTests: options.includeTests ?? false,
        };
        const template = this.templates.get(fullOptions.framework);
        if (!template) {
            throw new Error(`Unsupported framework: ${fullOptions.framework}`);
        }
        console.log(`🔧 Generating ${fullOptions.framework} code...`);
        // Generate component code
        const componentCode = template.generateComponent(tree, fullOptions);
        // Format code with Prettier
        const formatted = await this.formatCode(componentCode, fullOptions);
        // Generate types (if TypeScript)
        const types = fullOptions.typescript ? template.generateTypes(tree) : undefined;
        // Get imports
        const imports = template.getImports(fullOptions);
        return {
            component: formatted,
            types,
            imports,
            framework: fullOptions.framework,
        };
    }
    /**
     * Format code with Prettier
     */
    async formatCode(code, options) {
        try {
            const parser = options.typescript ? 'typescript' : 'babel';
            return await prettier.format(code, {
                parser,
                semi: true,
                singleQuote: true,
                tabWidth: 2,
                trailingComma: 'es5',
                printWidth: 100,
            });
        }
        catch (error) {
            console.warn('⚠️  Prettier formatting failed, returning unformatted code');
            return code;
        }
    }
    /**
     * Validate generated code (basic syntax check)
     */
    async validateCode(code) {
        const errors = [];
        // Check for common issues
        if (!code.includes('export')) {
            errors.push('No export statement found');
        }
        if (code.includes('undefined')) {
            errors.push('Code contains undefined values');
        }
        // Check for dangerous patterns
        const dangerousPatterns = [
            'eval(',
            'Function(',
            'innerHTML',
            'dangerouslySetInnerHTML',
        ];
        for (const pattern of dangerousPatterns) {
            if (code.includes(pattern)) {
                errors.push(`Dangerous pattern detected: ${pattern}`);
            }
        }
        return {
            valid: errors.length === 0,
            errors,
        };
    }
    /**
     * Add framework support
     */
    addTemplate(framework, template) {
        this.templates.set(framework, template);
    }
    /**
     * Get supported frameworks
     */
    getSupportedFrameworks() {
        return Array.from(this.templates.keys());
    }
}
