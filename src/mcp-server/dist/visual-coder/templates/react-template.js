/**
 * React Template - Generates React + TypeScript code
 */
export class ReactTemplate {
    framework = 'react';
    /**
     * Generate React component code
     */
    generateComponent(tree, options) {
        const { componentName = tree.name, typescript = true, cssFramework = 'tailwind' } = options;
        const imports = this.getImports(options).join('\n');
        const types = typescript ? this.generateTypes(tree) : '';
        const component = this.generateComponentBody(tree, componentName, typescript, cssFramework);
        return `${imports}\n\n${types}\n\n${component}`;
    }
    /**
     * Generate TypeScript types
     */
    generateTypes(tree) {
        const props = this.extractProps(tree);
        if (props.length === 0) {
            return `interface ${tree.name}Props {}\n`;
        }
        const propsStr = props.map(p => `  ${p.name}${p.optional ? '?' : ''}: ${p.type};`).join('\n');
        return `interface ${tree.name}Props {\n${propsStr}\n}\n`;
    }
    /**
     * Get required imports
     */
    getImports(options) {
        const imports = [];
        if (options.typescript) {
            imports.push(`import React from 'react';`);
        }
        else {
            imports.push(`import React from 'react';`);
        }
        return imports;
    }
    /**
     * Generate component body
     */
    generateComponentBody(tree, name, typescript, cssFramework) {
        const propsType = typescript ? `: React.FC<${name}Props>` : '';
        const elements = this.generateElements(tree.components, cssFramework, 1);
        return `export const ${name}${propsType} = () => {
  return (
    <div className="${this.getContainerClasses(tree, cssFramework)}">
${elements}
    </div>
  );
};`;
    }
    /**
     * Generate JSX elements
     */
    generateElements(elements, cssFramework, indent) {
        const indentStr = '  '.repeat(indent);
        return elements.map(el => {
            const classes = this.generateClasses(el, cssFramework);
            const content = this.generateContent(el, cssFramework, indent);
            switch (el.type) {
                case 'button':
                    return `${indentStr}<button className="${classes}">\n${indentStr}  ${el.text || 'Button'}\n${indentStr}</button>`;
                case 'input':
                    return `${indentStr}<input\n${indentStr}  type="text"\n${indentStr}  placeholder="${el.text || 'Enter text'}"\n${indentStr}  className="${classes}"\n${indentStr}/>`;
                case 'heading':
                    return `${indentStr}<h2 className="${classes}">${el.text || 'Heading'}</h2>`;
                case 'text':
                    return `${indentStr}<p className="${classes}">${el.text || 'Text'}</p>`;
                case 'link':
                    return `${indentStr}<a href="#" className="${classes}">${el.text || 'Link'}</a>`;
                case 'image':
                    return `${indentStr}<img src="/placeholder.png" alt="${el.text || 'Image'}" className="${classes}" />`;
                case 'card':
                case 'container':
                    const children = el.children ? this.generateElements(el.children, cssFramework, indent + 1) : '';
                    return `${indentStr}<div className="${classes}">\n${children}\n${indentStr}</div>`;
                default:
                    return `${indentStr}<div className="${classes}">${el.text || ''}</div>`;
            }
        }).join('\n');
    }
    /**
     * Generate Tailwind classes
     */
    generateClasses(el, cssFramework) {
        if (cssFramework !== 'tailwind') {
            return el.id; // Use CSS modules or styled-components
        }
        const classes = [];
        // Layout
        if (el.children && el.children.length > 0) {
            classes.push('flex', 'flex-col', 'gap-2');
        }
        // Spacing
        if (el.style.padding) {
            const padding = this.convertToTailwind('padding', el.style.padding);
            if (padding)
                classes.push(padding);
        }
        // Colors
        if (el.style.backgroundColor) {
            const bg = this.convertColorToTailwind(el.style.backgroundColor, 'bg');
            if (bg)
                classes.push(bg);
        }
        if (el.style.color) {
            const text = this.convertColorToTailwind(el.style.color, 'text');
            if (text)
                classes.push(text);
        }
        // Typography
        if (el.style.fontSize) {
            const size = this.convertToTailwind('fontSize', el.style.fontSize);
            if (size)
                classes.push(size);
        }
        if (el.style.fontWeight === 'bold') {
            classes.push('font-bold');
        }
        // Border radius
        if (el.style.borderRadius) {
            const rounded = this.convertToTailwind('borderRadius', el.style.borderRadius);
            if (rounded)
                classes.push(rounded);
        }
        // Element-specific classes
        switch (el.type) {
            case 'button':
                classes.push('px-4', 'py-2', 'rounded', 'hover:opacity-80', 'transition');
                break;
            case 'input':
                classes.push('px-3', 'py-2', 'border', 'rounded', 'focus:outline-none', 'focus:ring-2');
                break;
            case 'card':
                classes.push('p-4', 'rounded-lg', 'shadow');
                break;
        }
        return classes.join(' ');
    }
    /**
     * Convert CSS value to Tailwind class
     */
    convertToTailwind(property, value) {
        const maps = {
            padding: {
                '4px': 'p-1',
                '8px': 'p-2',
                '12px': 'p-3',
                '16px': 'p-4',
                '20px': 'p-5',
                '24px': 'p-6',
            },
            fontSize: {
                '12px': 'text-xs',
                '14px': 'text-sm',
                '16px': 'text-base',
                '18px': 'text-lg',
                '20px': 'text-xl',
                '24px': 'text-2xl',
            },
            borderRadius: {
                '4px': 'rounded',
                '8px': 'rounded-lg',
                '12px': 'rounded-xl',
                '16px': 'rounded-2xl',
                '9999px': 'rounded-full',
            },
        };
        return maps[property]?.[value] || null;
    }
    /**
     * Convert hex color to Tailwind class
     */
    convertColorToTailwind(hex, prefix) {
        // Simple mapping for common colors
        const colorMap = {
            '#ffffff': 'white',
            '#000000': 'black',
            '#3b82f6': 'blue-500',
            '#ef4444': 'red-500',
            '#10b981': 'green-500',
            '#f59e0b': 'yellow-500',
            '#6366f1': 'indigo-500',
            '#8b5cf6': 'purple-500',
            '#ec4899': 'pink-500',
        };
        const color = colorMap[hex.toLowerCase()];
        return color ? `${prefix}-${color}` : null;
    }
    /**
     * Generate content for element
     */
    generateContent(el, cssFramework, indent) {
        if (el.children && el.children.length > 0) {
            return this.generateElements(el.children, cssFramework, indent + 1);
        }
        return el.text || '';
    }
    /**
     * Get container classes
     */
    getContainerClasses(tree, cssFramework) {
        if (cssFramework !== 'tailwind')
            return 'container';
        const classes = ['w-full', 'max-w-7xl', 'mx-auto', 'p-4'];
        switch (tree.layout) {
            case 'flex-col':
                classes.push('flex', 'flex-col', 'gap-4');
                break;
            case 'flex-row':
                classes.push('flex', 'flex-row', 'gap-4');
                break;
            case 'grid':
                classes.push('grid', 'grid-cols-1', 'md:grid-cols-2', 'lg:grid-cols-3', 'gap-4');
                break;
        }
        return classes.join(' ');
    }
    /**
     * Extract props from tree
     */
    extractProps(tree) {
        // For now, return empty array
        // In future, could detect props from component structure
        return [];
    }
}
