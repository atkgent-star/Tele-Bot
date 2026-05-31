/**
 * Code Generator - Generates production-ready code from ComponentTree
 * 
 * Supports multiple frameworks (React, Vue, Svelte) and CSS frameworks
 */

import prettier from 'prettier';
import type {
    ComponentTree,
    GenerationOptions,
    GeneratedCode,
    Framework,
    Template
} from '../types/visual-coder.types.js';
import { ReactTemplate } from './templates/react-template.js';

export class CodeGenerator {
    private templates: Map<Framework, Template>;

    constructor() {
        this.templates = new Map([
            ['react', new ReactTemplate()],
            // TODO: Add Vue and Svelte templates
        ]);
    }

    /**
     * Generate production-ready code
     */
    async generateCode(
        tree: ComponentTree,
        options: Partial<GenerationOptions> = {}
    ): Promise<GeneratedCode> {
        const fullOptions: GenerationOptions = {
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
    private async formatCode(code: string, options: GenerationOptions): Promise<string> {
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
        } catch (error: any) {
            console.warn('⚠️  Prettier formatting failed, returning unformatted code');
            return code;
        }
    }

    /**
     * Validate generated code (basic syntax check)
     */
    async validateCode(code: string): Promise<{ valid: boolean; errors: string[] }> {
        const errors: string[] = [];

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
    addTemplate(framework: Framework, template: Template): void {
        this.templates.set(framework, template);
    }

    /**
     * Get supported frameworks
     */
    getSupportedFrameworks(): Framework[] {
        return Array.from(this.templates.keys());
    }
}
