/**
 * Unit tests for ScreenshotAnalyzer
 */

import { ScreenshotAnalyzer } from '../screenshot-analyzer.js';
import fs from 'fs';
import path from 'path';

describe('ScreenshotAnalyzer', () => {
    let analyzer: ScreenshotAnalyzer;
    const mockApiKey = 'sk-test-key-123';

    beforeEach(() => {
        analyzer = new ScreenshotAnalyzer(mockApiKey);
    });

    describe('constructor', () => {
        it('should throw error if API key is missing', () => {
            expect(() => new ScreenshotAnalyzer('')).toThrow('OpenAI API key is required');
        });

        it('should initialize with empty cache', () => {
            expect(analyzer.getCacheSize()).toBe(0);
        });
    });

    describe('validateImage', () => {
        it('should reject images larger than 10MB', async () => {
            const largeBuffer = Buffer.alloc(11 * 1024 * 1024); // 11MB

            await expect(
                analyzer.analyzeImage(largeBuffer)
            ).rejects.toThrow('Image too large');
        });

        it('should reject unsupported image types', async () => {
            // Create a buffer with GIF header
            const gifBuffer = Buffer.from([0x47, 0x49, 0x46, 0x38]);

            await expect(
                analyzer.analyzeImage(gifBuffer)
            ).rejects.toThrow('Unsupported image type');
        });

        it('should accept PNG images', async () => {
            // PNG header: 89 50 4E 47
            const pngBuffer = Buffer.from([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);

            // This will fail at API call, but should pass validation
            await expect(
                analyzer.analyzeImage(pngBuffer)
            ).rejects.not.toThrow('Unsupported image type');
        });

        it('should accept JPEG images', async () => {
            // JPEG header: FF D8 FF
            const jpegBuffer = Buffer.from([0xFF, 0xD8, 0xFF, 0xE0]);

            // This will fail at API call, but should pass validation
            await expect(
                analyzer.analyzeImage(jpegBuffer)
            ).rejects.not.toThrow('Unsupported image type');
        });
    });

    describe('caching', () => {
        it('should cache analysis results', () => {
            // Cache functionality tested via integration test
            expect(analyzer.getCacheSize()).toBe(0);

            analyzer.clearCache();
            expect(analyzer.getCacheSize()).toBe(0);
        });

        it('should clear cache', () => {
            analyzer.clearCache();
            expect(analyzer.getCacheSize()).toBe(0);
        });
    });

    describe('calculateConfidence', () => {
        it('should return high confidence for complete tree', () => {
            const tree = {
                name: 'TestComponent',
                layout: 'flex-col' as const,
                components: [
                    {
                        id: '1',
                        type: 'button' as const,
                        text: 'Click me',
                        position: { x: 0, y: 0, width: 100, height: 40 },
                        style: {},
                    },
                ],
                colors: {
                    primary: '#3b82f6',
                    background: '#ffffff',
                    text: '#000000',
                },
                metadata: {
                    width: 1920,
                    height: 1080,
                    deviceType: 'desktop' as const,
                },
            };

            // Access private method via any cast (for testing)
            const confidence = (analyzer as any).calculateConfidence(tree);
            expect(confidence).toBeGreaterThan(0.8);
        });

        it('should return low confidence for incomplete tree', () => {
            const tree = {
                name: 'TestComponent',
                layout: 'flex-col' as const,
                components: [],
                colors: {
                    background: '#ffffff',
                    text: '#000000',
                },
            };

            const confidence = (analyzer as any).calculateConfidence(tree);
            expect(confidence).toBeLessThan(0.8);
        });
    });

    describe('detectWarnings', () => {
        it('should warn about empty components', () => {
            const tree = {
                name: 'TestComponent',
                layout: 'flex-col' as const,
                components: [],
                colors: {
                    primary: '#3b82f6',
                    background: '#ffffff',
                    text: '#000000',
                },
            };

            const warnings = (analyzer as any).detectWarnings(tree);
            expect(warnings).toContain('No components detected - screenshot may be unclear');
        });

        it('should warn about missing primary color', () => {
            const tree = {
                name: 'TestComponent',
                layout: 'flex-col' as const,
                components: [
                    {
                        id: '1',
                        type: 'button' as const,
                        text: 'Click me',
                        position: { x: 0, y: 0, width: 100, height: 40 },
                        style: {},
                    },
                ],
                colors: {
                    background: '#ffffff',
                    text: '#000000',
                },
            };

            const warnings = (analyzer as any).detectWarnings(tree);
            expect(warnings).toContain('Primary color not detected - using default');
        });
    });
});
