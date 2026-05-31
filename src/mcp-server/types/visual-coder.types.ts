/**
 * Type definitions for Visual Coder subsystem
 */

/**
 * Supported frontend frameworks
 */
export type Framework = 'react' | 'vue' | 'svelte';

/**
 * Layout types detected from screenshot
 */
export type LayoutType = 'flex-col' | 'flex-row' | 'grid' | 'absolute';

/**
 * UI element types
 */
export type UIElementType =
    | 'button'
    | 'input'
    | 'text'
    | 'card'
    | 'image'
    | 'container'
    | 'heading'
    | 'link'
    | 'icon';

/**
 * Component tree structure from screenshot analysis
 */
export interface ComponentTree {
    name: string;
    layout: LayoutType;
    components: UIElement[];
    colors: ColorPalette;
    metadata?: {
        width: number;
        height: number;
        deviceType?: 'mobile' | 'tablet' | 'desktop';
    };
}

/**
 * Individual UI element
 */
export interface UIElement {
    id: string;
    type: UIElementType;
    text?: string;
    position: {
        x: number;
        y: number;
        width: number;
        height: number;
    };
    style: {
        color?: string;
        backgroundColor?: string;
        fontSize?: string;
        fontWeight?: string;
        borderRadius?: string;
        padding?: string;
        margin?: string;
    };
    children?: UIElement[];
    props?: Record<string, any>;
}

/**
 * Color palette extracted from screenshot
 */
export interface ColorPalette {
    primary: string;
    secondary?: string;
    background: string;
    text: string;
    accent?: string;
}

/**
 * Generated code output
 */
export interface GeneratedCode {
    component: string;
    types?: string;
    styles?: string;
    imports: string[];
    framework: Framework;
}

/**
 * Screenshot analysis options
 */
export interface AnalysisOptions {
    framework?: Framework;
    targetWidth?: number;
    targetHeight?: number;
    includeResponsive?: boolean;
}

/**
 * Code generation options
 */
export interface GenerationOptions {
    framework: Framework;
    typescript: boolean;
    cssFramework: 'tailwind' | 'css-modules' | 'styled-components';
    componentName?: string;
    includeTests?: boolean;
}

/**
 * Template interface for code generation
 */
export interface Template {
    framework: Framework;
    generateComponent(tree: ComponentTree, options: GenerationOptions): string;
    generateTypes(tree: ComponentTree): string;
    getImports(options: GenerationOptions): string[];
}

/**
 * Screenshot analyzer result
 */
export interface AnalysisResult {
    tree: ComponentTree;
    confidence: number; // 0-1
    warnings: string[];
    suggestions: string[];
}
