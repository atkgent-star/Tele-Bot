/// <reference types="@figma/plugin-typings" />

// Show UI with network access
figma.showUI(__html__, { width: 300, height: 200 });

// Handle messages from UI (WebSocket relay)
figma.ui.onmessage = async (msg) => {
    if (msg.type === "CREATE_NODE") {
        const { nodeType, name, x, y, width, height, fills, content, fontSize } = msg.payload;
        let node: SceneNode;

        if (nodeType === "FRAME") {
            const frame = figma.createFrame();
            frame.name = name;
            frame.resize(width, height);
            frame.x = x;
            frame.y = y;
            node = frame;
        } else if (nodeType === "RECTANGLE") {
            const rect = figma.createRectangle();
            rect.name = name;
            rect.resize(width, height);
            rect.x = x;
            rect.y = y;

            if (fills) {
                const color = hexToRgb(fills);
                if (color) {
                    rect.fills = [{ type: "SOLID", color }];
                }
            }
            node = rect;
        } else if (nodeType === "TEXT") {
            const text = figma.createText();
            text.name = name;
            text.x = x;
            text.y = y;

            // Load font before setting text content
            await figma.loadFontAsync({ family: "Inter", style: "Regular" })
                .catch(() => figma.loadFontAsync({ family: "Roboto", style: "Regular" }));

            text.characters = content || "Text";
            if (fontSize) {
                text.fontSize = fontSize;
            }
            if (fills) {
                const color = hexToRgb(fills);
                if (color) {
                    text.fills = [{ type: "SOLID", color }];
                }
            }
            node = text;
        } else if (nodeType === "ELLIPSE") {
            const ellipse = figma.createEllipse();
            ellipse.name = name;
            ellipse.resize(width, height);
            ellipse.x = x;
            ellipse.y = y;

            if (fills) {
                const color = hexToRgb(fills);
                if (color) {
                    ellipse.fills = [{ type: "SOLID", color }];
                }
            }
            node = ellipse;
        } else {
            console.error("Unknown node type:", nodeType);
            return;
        }

        figma.currentPage.appendChild(node);
        figma.viewport.scrollAndZoomIntoView([node]);

        // Send success back to UI -> MCP
        figma.ui.postMessage({
            type: "ACTION_SUCCESS",
            requestId: msg.requestId, // v1.6.0 Fix: Echo Request ID
            payload: { nodeId: node.id, name: node.name }
        });
    } else if (msg.type === "READ_SELECTION") {
        const selection = figma.currentPage.selection;

        if (selection.length === 0) {
            figma.ui.postMessage({
                requestId: msg.requestId,
                error: "No nodes selected"
            });
            return;
        }

        const nodes = selection.map(node => {
            const baseInfo: any = {
                id: node.id,
                name: node.name,
                type: node.type,
                x: node.x,
                y: node.y,
                width: node.width,
                height: node.height,
            };

            // Add fills if available
            if ('fills' in node && node.fills !== figma.mixed) {
                const fills = node.fills as Paint[];
                if (fills.length > 0 && fills[0].type === 'SOLID') {
                    const color = fills[0].color;
                    baseInfo.fills = rgbToHex(color.r, color.g, color.b);
                }
            }

            // Add layout properties for frames
            if (node.type === 'FRAME') {
                const frame = node as FrameNode;
                baseInfo.layoutMode = frame.layoutMode;
                baseInfo.paddingTop = frame.paddingTop;
                baseInfo.paddingBottom = frame.paddingBottom;
                baseInfo.paddingLeft = frame.paddingLeft;
                baseInfo.paddingRight = frame.paddingRight;
                baseInfo.itemSpacing = frame.itemSpacing;
                baseInfo.cornerRadius = frame.cornerRadius;
            }

            // Add text content for text nodes
            if (node.type === 'TEXT') {
                const textNode = node as TextNode;
                baseInfo.content = textNode.characters;
                baseInfo.fontSize = textNode.fontSize;
            }

            return baseInfo;
        });

        figma.ui.postMessage({
            requestId: msg.requestId,
            data: { nodes }
        });
    } else if (msg.type === "LIST_STYLES") {
        const styleType = msg.payload?.type || "ALL";
        const styles: any[] = [];

        // Get Paint Styles (Colors)
        if (styleType === "PAINT" || styleType === "ALL") {
            const paintStyles = figma.getLocalPaintStyles();
            paintStyles.forEach(style => {
                const paints = style.paints as Paint[];
                let value = "";

                if (paints.length > 0 && paints[0].type === 'SOLID') {
                    const color = paints[0].color;
                    value = rgbToHex(color.r, color.g, color.b);
                }

                styles.push({
                    id: style.id,
                    name: style.name,
                    type: "PAINT",
                    description: style.description,
                    value
                });
            });
        }

        // Get Text Styles (Typography)
        if (styleType === "TEXT" || styleType === "ALL") {
            const textStyles = figma.getLocalTextStyles();
            textStyles.forEach(style => {
                styles.push({
                    id: style.id,
                    name: style.name,
                    type: "TEXT",
                    description: style.description,
                    fontSize: style.fontSize,
                    fontFamily: (style.fontName as FontName).family,
                    fontWeight: (style.fontName as FontName).style
                });
            });
        }

        figma.ui.postMessage({
            requestId: msg.requestId,
            data: { styles }
        });
    }
};

function hexToRgb(hex: string): { r: number, g: number, b: number } | null {
    const result = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
    return result ? {
        r: parseInt(result[1], 16) / 255,
        g: parseInt(result[2], 16) / 255,
        b: parseInt(result[3], 16) / 255
    } : null;
}

function rgbToHex(r: number, g: number, b: number): string {
    const toHex = (val: number) => {
        const hex = Math.round(val * 255).toString(16);
        return hex.length === 1 ? '0' + hex : hex;
    };
    return `#${toHex(r)}${toHex(g)}${toHex(b)}`.toUpperCase();
}
