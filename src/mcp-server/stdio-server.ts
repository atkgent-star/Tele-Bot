#!/usr/bin/env node
/**
 * ABI Figma MCP Server - Stdio Mode
 * Exposes Figma tools via stdio protocol for Cursor MCP integration
 * 
 * This server acts as a CLIENT to the WebSocket server (index.ts)
 * It receives MCP tool calls from Cursor via stdio, forwards to WebSocket server,
 * and returns results back to Cursor.
 */

import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { WebSocket } from 'ws';

const WS_URL = 'ws://localhost:3005';
let ws: WebSocket | null = null;
let isConnected = false;

// Connect to WebSocket server
function connectToWebSocket(): Promise<void> {
    return new Promise((resolve, reject) => {
        ws = new WebSocket(WS_URL);

        ws.on('open', () => {
            console.error('[Stdio MCP] Connected to WebSocket server');
            isConnected = true;
            resolve();
        });

        ws.on('error', (err) => {
            console.error('[Stdio MCP] WebSocket error:', err.message);
            isConnected = false;
            reject(err);
        });

        ws.on('close', () => {
            console.error('[Stdio MCP] WebSocket disconnected');
            isConnected = false;
        });
    });
}

// Send command to WebSocket server and wait for response
function sendCommand(command: any): Promise<any> {
    return new Promise((resolve, reject) => {
        if (!ws || !isConnected) {
            reject(new Error('WebSocket not connected'));
            return;
        }

        const requestId = command.requestId || `req_${Date.now()}`;
        command.requestId = requestId;

        // Set up response handler
        const messageHandler = (data: Buffer) => {
            try {
                const response = JSON.parse(data.toString());
                if (response.requestId === requestId) {
                    ws?.removeListener('message', messageHandler);
                    resolve(response);
                }
            } catch (err) {
                console.error('[Stdio MCP] Parse error:', err);
            }
        };

        ws.on('message', messageHandler);

        // Send command
        ws.send(JSON.stringify(command));

        // Timeout after 10 seconds
        setTimeout(() => {
            ws?.removeListener('message', messageHandler);
            reject(new Error('Timeout waiting for response'));
        }, 10000);
    });
}

// Initialize MCP Server
const server = new McpServer({
    name: "abi-figma-bridge",
    version: "1.8.0",
});

// Define create_node tool
server.tool(
    "create_node",
    "Create a node (Frame, Rectangle, Text, or Ellipse) in Figma",
    {
        nodeType: z.enum(["FRAME", "RECTANGLE", "TEXT", "ELLIPSE"]),
        name: z.string(),
        x: z.number().default(0),
        y: z.number().default(0),
        width: z.number().default(100),
        height: z.number().default(100),
        fills: z.string().optional().describe("Hex color code, e.g. #FF0000"),
        content: z.string().optional().describe("Text content (for TEXT nodes only)"),
        fontSize: z.number().optional().describe("Font size (for TEXT nodes only)"),
    },
    async ({ nodeType, name, x, y, width, height, fills, content, fontSize }) => {
        try {
            const command = {
                type: "CREATE_NODE",
                payload: { nodeType, name, x, y, width, height, fills, content, fontSize },
            };

            const response = await sendCommand(command);

            if (response.type === 'ACTION_SUCCESS') {
                return {
                    content: [{
                        type: "text",
                        text: `✅ Created ${nodeType} '${name}' (ID: ${response.payload.nodeId})`
                    }],
                };
            } else {
                return {
                    content: [{ type: "text", text: `❌ Error: ${response.payload?.error || 'Unknown error'}` }],
                    isError: true,
                };
            }
        } catch (error: any) {
            return {
                content: [{ type: "text", text: `❌ Error: ${error.message}` }],
                isError: true,
            };
        }
    }
);

// Define read_selection tool
server.tool(
    "read_selection",
    "Read properties of currently selected nodes in Figma",
    {},
    async () => {
        try {
            const command = {
                type: "READ_SELECTION",
            };

            const response = await sendCommand(command);

            if (response.type === 'SELECTION_DATA') {
                const nodes = response.payload.nodes || [];
                if (nodes.length === 0) {
                    return {
                        content: [{ type: "text", text: "⚠️  No nodes selected in Figma" }],
                    };
                }

                // Format node data as readable text
                const nodeInfo = nodes.map((node: any, index: number) => {
                    const fills = node.fills?.map((f: any) =>
                        f.type === 'SOLID' ? `rgb(${Math.round(f.color.r * 255)}, ${Math.round(f.color.g * 255)}, ${Math.round(f.color.b * 255)})` : f.type
                    ).join(', ') || 'none';

                    return `
Node ${index + 1}: ${node.name}
  Type: ${node.type}
  Position: (${node.x}, ${node.y})
  Size: ${node.width} × ${node.height}
  Fills: ${fills}
${node.fontSize ? `  Font Size: ${node.fontSize}px` : ''}
${node.characters ? `  Text: "${node.characters}"` : ''}
          `.trim();
                }).join('\n\n');

                return {
                    content: [{
                        type: "text",
                        text: `✅ Selected ${nodes.length} node(s):\n\n${nodeInfo}`
                    }],
                };
            } else {
                return {
                    content: [{ type: "text", text: `❌ Error: ${response.payload?.error || 'Unknown error'}` }],
                    isError: true,
                };
            }
        } catch (error: any) {
            return {
                content: [{ type: "text", text: `❌ Error: ${error.message}` }],
                isError: true,
            };
        }
    }
);

// Define list_styles tool
server.tool(
    "list_styles",
    "List all color and text styles in the Figma file",
    {
        type: z.enum(["COLOR", "TEXT", "ALL"]).default("ALL"),
    },
    async ({ type }) => {
        try {
            const command = {
                type: "LIST_STYLES",
                payload: { styleType: type },
            };

            const response = await sendCommand(command);

            if (response.type === 'STYLES_DATA') {
                const styles = response.payload.styles || [];
                if (styles.length === 0) {
                    return {
                        content: [{ type: "text", text: "⚠️  No styles found" }],
                    };
                }

                const styleInfo = styles.map((style: any) =>
                    `${style.name}: ${style.description || 'No description'}`
                ).join('\n');

                return {
                    content: [{
                        type: "text",
                        text: `✅ Found ${styles.length} style(s):\n\n${styleInfo}`
                    }],
                };
            } else {
                return {
                    content: [{ type: "text", text: `❌ Error: ${response.payload?.error || 'Unknown error'}` }],
                    isError: true,
                };
            }
        } catch (error: any) {
            return {
                content: [{ type: "text", text: `❌ Error: ${error.message}` }],
                isError: true,
            };
        }
    }
);

// Start server
async function main() {
    try {
        // Connect to WebSocket server first
        console.error('[Stdio MCP] Connecting to WebSocket server...');
        await connectToWebSocket();

        // Start stdio transport
        const transport = new StdioServerTransport();
        await server.connect(transport);

        console.error('[Stdio MCP] Server ready (stdio mode)');
    } catch (error) {
        console.error('[Stdio MCP] Failed to start:', error);
        process.exit(1);
    }
}

main();
