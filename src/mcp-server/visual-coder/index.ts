/**
 * Visual Coder - Main orchestrator for screenshot-to-code workflow
 * 
 * Combines ScreenshotAnalyzer, CodeGenerator, and PreviewServer
 */

import fs from 'fs/promises';
import path from 'path';
import { ScreenshotAnalyzer } from './screenshot-analyzer.js';
import { CodeGenerator } from './code-generator.js';
import { PreviewServer } from './preview-server.js';
import type {
    AnalysisOptions,
    GenerationOptions,
    GeneratedCode,
    AnalysisResult
} from '../types/visual-coder.types.js';

export interface VisualCoderOptions {
    apiKey: string;
    outputDir: string;
    startPreview?: boolean;
    previewPort?: number;
}

export interface VisualCoderResult {
    analysis: AnalysisResult;
    code: GeneratedCode;
    files: {
        component: string;
        types?: string;
    };
    previewUrl?: string;
}

export class VisualCoder {
    private analyzer: ScreenshotAnalyzer;
    private generator: CodeGenerator;
    private previewServer: PreviewServer | null = null;
    private outputDir: string;
    private startPreview: boolean;
    private previewPort: number;

    constructor(options: VisualCoderOptions) {
        this.analyzer = new ScreenshotAnalyzer(options.apiKey);
        this.generator = new CodeGenerator();
        this.outputDir = options.outputDir;
        this.startPreview = options.startPreview ?? false;
        this.previewPort = options.previewPort || 5173;
    }

    /**
     * Generate code from screenshot (end-to-end)
     */
    async generateFromScreenshot(
        screenshotPath: string,
        analysisOptions?: AnalysisOptions,
        generationOptions?: Partial<GenerationOptions>
    ): Promise<VisualCoderResult> {
        console.log('🎨 Starting Visual Coder workflow...');
        const startTime = Date.now();

        try {
            // Step 1: Read screenshot
            console.log('📸 Reading screenshot...');
            const imageBuffer = await fs.readFile(screenshotPath);

            // Step 2: Analyze screenshot
            console.log('🔍 Analyzing UI structure...');
            const analysis = await this.analyzer.analyzeImage(imageBuffer, analysisOptions);

            console.log(`✅ Analysis complete (confidence: ${(analysis.confidence * 100).toFixed(0)}%)`);
            if (analysis.warnings.length > 0) {
                console.log('⚠️  Warnings:', analysis.warnings.join(', '));
            }

            // Step 3: Generate code
            console.log('🔧 Generating code...');
            const code = await this.generator.generateCode(analysis.tree, generationOptions);

            // Step 4: Validate code
            const validation = await this.generator.validateCode(code.component);
            if (!validation.valid) {
                console.warn('⚠️  Code validation warnings:', validation.errors.join(', '));
            }

            // Step 5: Write files
            console.log('💾 Writing files...');
            const files = await this.writeFiles(code, analysis.tree.name);

            // Step 6: Start preview (optional)
            let previewUrl: string | undefined;
            if (this.startPreview) {
                console.log('🚀 Starting preview server...');
                previewUrl = await this.startPreviewServer(files.component);
            }

            const duration = ((Date.now() - startTime) / 1000).toFixed(2);
            console.log(`✅ Visual Coder complete in ${duration}s`);

            return {
                analysis,
                code,
                files,
                previewUrl,
            };

        } catch (error: any) {
            console.error('❌ Visual Coder failed:', error.message);
            throw error;
        }
    }

    /**
     * Write generated files to disk
     */
    private async writeFiles(
        code: GeneratedCode,
        componentName: string
    ): Promise<{ component: string; types?: string }> {
        await fs.mkdir(this.outputDir, { recursive: true });

        const ext = code.framework === 'react' ? 'tsx' : 'ts';
        const componentPath = path.join(this.outputDir, `${componentName}.${ext}`);

        // Write component file
        await fs.writeFile(componentPath, code.component);
        console.log(`✅ Created: ${componentPath}`);

        // Write types file (if TypeScript)
        let typesPath: string | undefined;
        if (code.types) {
            typesPath = path.join(this.outputDir, `${componentName}.types.ts`);
            await fs.writeFile(typesPath, code.types);
            console.log(`✅ Created: ${typesPath}`);
        }

        return {
            component: componentPath,
            types: typesPath,
        };
    }

    /**
     * Start preview server
     */
    private async startPreviewServer(componentPath: string): Promise<string> {
        this.previewServer = new PreviewServer({
            port: this.previewPort,
            projectRoot: this.outputDir,
            componentPath,
        });

        await this.previewServer.start();
        return this.previewServer.getUrl();
    }

    /**
     * Stop preview server
     */
    async stopPreview(): Promise<void> {
        if (this.previewServer) {
            await this.previewServer.stop();
            this.previewServer = null;
        }
    }

    /**
     * Get preview URL
     */
    getPreviewUrl(): string | null {
        return this.previewServer?.getUrl() || null;
    }

    /**
     * Clear analyzer cache
     */
    clearCache(): void {
        this.analyzer.clearCache();
    }
}
