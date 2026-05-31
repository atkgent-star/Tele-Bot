/**
 * Screenshot Analyzer - Analyzes UI screenshots using GPT-4 Vision API
 * 
 * Converts screenshots into structured ComponentTree for code generation
 */

import OpenAI from 'openai';
import crypto from 'crypto';
import type {
    ComponentTree,
    AnalysisOptions,
    AnalysisResult,
    UIElement,
    ColorPalette,
    LayoutType
} from '../types/visual-coder.types.js';

export class ScreenshotAnalyzer {
    private openai: OpenAI;
    private cache: Map<string, ComponentTree>;

    constructor(apiKey: string) {
        if (!apiKey) {
            throw new Error('OpenAI API key is required');
        }

        this.openai = new OpenAI({ apiKey });
        this.cache = new Map();
    }

    /**
     * Analyze screenshot and extract UI structure
     */
    async analyzeImage(
        imageBuffer: Buffer,
        options: AnalysisOptions = {}
    ): Promise<AnalysisResult> {
        const cacheKey = this.hashImage(imageBuffer);

        // Check cache first
        if (this.cache.has(cacheKey)) {
            return {
                tree: this.cache.get(cacheKey)!,
                confidence: 1.0,
                warnings: [],
                suggestions: ['Loaded from cache'],
            };
        }

        // Validate image
        this.validateImage(imageBuffer);

        // Call GPT-4 Vision API
        const base64 = imageBuffer.toString('base64');
        const mimeType = this.detectMimeType(imageBuffer);

        console.log('🔍 Analyzing screenshot with GPT-4 Vision...');
        const startTime = Date.now();

        try {
            const response = await this.openai.chat.completions.create({
                model: 'gpt-4-vision-preview',
                messages: [{
                    role: 'user',
                    content: [
                        {
                            type: 'text',
                            text: this.buildPrompt(options)
                        },
                        {
                            type: 'image_url',
                            image_url: {
                                url: `data:${mimeType};base64,${base64}`,
                                detail: 'high'
                            }
                        }
                    ]
                }],
                max_tokens: 2000,
                temperature: 0.2, // Low temperature for consistent output
            });

            const duration = ((Date.now() - startTime) / 1000).toFixed(2);
            console.log(`✅ Analysis complete in ${duration}s`);

            // Parse response
            const tree = this.parseResponse(response.choices[0].message.content || '{}');

            // Cache result
            this.cache.set(cacheKey, tree);

            return {
                tree,
                confidence: this.calculateConfidence(tree),
                warnings: this.detectWarnings(tree),
                suggestions: this.generateSuggestions(tree),
            };

        } catch (error: any) {
            console.error('❌ Screenshot analysis failed:', error.message);
            throw new Error(`Screenshot analysis failed: ${error.message}`);
        }
    }

    /**
     * Build prompt for GPT-4 Vision
     */
    private buildPrompt(options: AnalysisOptions): string {
        const framework = options.framework || 'react';

        return `You are an expert UI/UX analyzer. Analyze this screenshot and return a JSON structure describing the UI components.

IMPORTANT: Return ONLY valid JSON, no markdown, no explanations.

Required JSON format:
{
  "name": "ComponentName",
  "layout": "flex-col" | "flex-row" | "grid" | "absolute",
  "components": [
    {
      "id": "unique-id",
      "type": "button" | "input" | "text" | "card" | "image" | "container" | "heading" | "link" | "icon",
      "text": "visible text content",
      "position": { "x": 0, "y": 0, "width": 100, "height": 50 },
      "style": {
        "color": "#hex",
        "backgroundColor": "#hex",
        "fontSize": "16px",
        "fontWeight": "normal" | "bold",
        "borderRadius": "4px",
        "padding": "8px",
        "margin": "0px"
      },
      "children": []
    }
  ],
  "colors": {
    "primary": "#hex",
    "secondary": "#hex",
    "background": "#hex",
    "text": "#hex",
    "accent": "#hex"
  },
  "metadata": {
    "width": 1920,
    "height": 1080,
    "deviceType": "desktop" | "tablet" | "mobile"
  }
}

Guidelines:
1. Identify ALL visible UI elements
2. Use semantic types (button, not just container)
3. Extract exact text content
4. Estimate positions relative to container
5. Extract color palette (primary, secondary, etc.)
6. Detect layout type (flex-col for vertical, flex-row for horizontal, grid for grid-like)
7. Nest children components properly
8. Target framework: ${framework}

Return ONLY the JSON, nothing else.`;
    }

    /**
     * Parse GPT-4 Vision response
     */
    private parseResponse(content: string): ComponentTree {
        try {
            // Remove markdown code blocks if present
            const cleaned = content
                .replace(/```json\n?/g, '')
                .replace(/```\n?/g, '')
                .trim();

            const parsed = JSON.parse(cleaned);

            // Validate structure
            if (!parsed.name || !parsed.components || !parsed.colors) {
                throw new Error('Invalid response structure');
            }

            return parsed as ComponentTree;

        } catch (error: any) {
            console.error('Failed to parse response:', content);
            throw new Error(`Failed to parse GPT-4 response: ${error.message}`);
        }
    }

    /**
     * Calculate confidence score
     */
    private calculateConfidence(tree: ComponentTree): number {
        let score = 1.0;

        const hasPrimaryColor = Boolean(tree.colors && tree.colors.primary);
        const hasMetadata = Boolean(tree.metadata);
        const components = Array.isArray(tree.components) ? tree.components : [];

        // Reduce confidence if missing critical data
        if (!hasPrimaryColor) score -= 0.1;
        if (!hasMetadata) score -= 0.1;
        if (components.length === 0) score -= 0.3;

        // Reduce confidence if components lack detail
        const incompleteComponents = components.filter(
            (c) => !c.text && !c.children?.length
        );

        if (components.length > 0) {
            score -= (incompleteComponents.length / components.length) * 0.2;
        }

        return Math.max(0, Math.min(1, score));
    }

    /**
     * Detect potential issues
     */
    private detectWarnings(tree: ComponentTree): string[] {
        const warnings: string[] = [];

        if (tree.components.length === 0) {
            warnings.push('No components detected - screenshot may be unclear');
        }

        if (!tree.colors.primary) {
            warnings.push('Primary color not detected - using default');
        }

        const overlappingComponents = this.detectOverlaps(tree.components);
        if (overlappingComponents.length > 0) {
            warnings.push(`${overlappingComponents.length} components may be overlapping`);
        }

        return warnings;
    }

    /**
     * Generate improvement suggestions
     */
    private generateSuggestions(tree: ComponentTree): string[] {
        const suggestions: string[] = [];

        if (tree.components.length > 20) {
            suggestions.push('Consider breaking into smaller components');
        }

        if (!tree.metadata?.deviceType) {
            suggestions.push('Add responsive breakpoints for mobile/tablet');
        }

        return suggestions;
    }

    /**
     * Detect overlapping components
     */
    private detectOverlaps(components: UIElement[]): UIElement[] {
        const overlapping: UIElement[] = [];

        for (let i = 0; i < components.length; i++) {
            for (let j = i + 1; j < components.length; j++) {
                if (this.isOverlapping(components[i], components[j])) {
                    overlapping.push(components[i], components[j]);
                }
            }
        }

        return [...new Set(overlapping)];
    }

    /**
     * Check if two components overlap
     */
    private isOverlapping(a: UIElement, b: UIElement): boolean {
        return !(
            a.position.x + a.position.width < b.position.x ||
            b.position.x + b.position.width < a.position.x ||
            a.position.y + a.position.height < b.position.y ||
            b.position.y + b.position.height < a.position.y
        );
    }

    /**
     * Validate image buffer
     */
    private validateImage(buffer: Buffer): void {
        const maxSize = 10 * 1024 * 1024; // 10MB
        if (buffer.length > maxSize) {
            throw new Error(`Image too large (${(buffer.length / 1024 / 1024).toFixed(2)}MB). Max 10MB.`);
        }

        const mimeType = this.detectMimeType(buffer);
        if (!['image/png', 'image/jpeg', 'image/jpg'].includes(mimeType)) {
            throw new Error(`Unsupported image type: ${mimeType}. Use PNG or JPEG.`);
        }
    }

    /**
     * Detect MIME type from buffer
     */
    private detectMimeType(buffer: Buffer): string {
        const header = buffer.toString('hex', 0, 4);

        if (header.startsWith('89504e47')) return 'image/png';
        if (header.startsWith('ffd8ff')) return 'image/jpeg';

        return 'image/unknown';
    }

    /**
     * Hash image for caching
     */
    private hashImage(buffer: Buffer): string {
        return crypto.createHash('md5').update(buffer).digest('hex');
    }

    /**
     * Clear cache
     */
    clearCache(): void {
        this.cache.clear();
    }

    /**
     * Get cache size
     */
    getCacheSize(): number {
        return this.cache.size;
    }
}
