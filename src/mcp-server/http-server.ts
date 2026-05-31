import express from 'express';
import { Server as SocketIOServer } from 'socket.io';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { SSEServerTransport } from '@modelcontextprotocol/sdk/server/sse.js';
import { z } from 'zod';
import cors from 'cors';
import http from 'http';

const app = express();
const httpServer = http.createServer(app);
const PORT = 38450;

// Enable CORS
app.use(cors());
app.use(express.json());

// Socket.IO server for Figma plugin communication
const io = new SocketIOServer(httpServer, {
    cors: {
        origin: '*',
        methods: ['GET', 'POST']
    }
});

// Tool call queue (request ID → promise resolver)
const pendingToolCalls = new Map<string, {
    resolve: (result: any) => void;
    reject: (error: any) => void;
}>();

// Socket.IO connection handler
io.on('connection', (socket) => {
    console.error('[Socket.IO] Figma plugin connected');

    // Handle tool results from Figma
    socket.on('tool_result', (data) => {
        const { requestId, result, error } = data;

        if (pendingToolCalls.has(requestId)) {
            const { resolve, reject } = pendingToolCalls.get(requestId)!;

            if (error) {
                reject(new Error(error));
            } else {
                resolve(result);
            }

            pendingToolCalls.delete(requestId);
        }
    });

    socket.on('disconnect', () => {
        console.error('[Socket.IO] Figma plugin disconnected');
    });
});

// Helper: Send tool call to Figma and wait for result
async function executeToolInFigma(toolName: string, params: any): Promise<any> {
    return new Promise((resolve, reject) => {
        const requestId = `req_${Date.now()}_${Math.random()}`;

        // Store promise resolver
        pendingToolCalls.set(requestId, { resolve, reject });

        // Send to Figma plugin
        io.emit('tool_call', {
            requestId,
            toolName,
            params
        });

        // Timeout after 10 seconds
        setTimeout(() => {
            if (pendingToolCalls.has(requestId)) {
                pendingToolCalls.delete(requestId);
                reject(new Error('Timeout waiting for Figma response'));
            }
        }, 10000);
    });
}

// Initialize MCP Server
const mcpServer = new McpServer({
    name: 'abi-figma-bridge',
    version: '1.8.0',
});

// Define create_node tool
mcpServer.tool(
    'create_node',
    'Create a node (Frame, Rectangle, Text, or Ellipse) in Figma',
    {
        nodeType: z.enum(['FRAME', 'RECTANGLE', 'TEXT', 'ELLIPSE']),
        name: z.string(),
        x: z.number().default(0),
        y: z.number().default(0),
        width: z.number().default(100),
        height: z.number().default(100),
        fills: z.string().optional().describe('Hex color code, e.g. #FF0000'),
        content: z.string().optional().describe('Text content (for TEXT nodes only)'),
        fontSize: z.number().optional().describe('Font size (for TEXT nodes only)'),
    },
    async (params: {
        nodeType: 'FRAME' | 'RECTANGLE' | 'TEXT' | 'ELLIPSE';
        name: string;
        x?: number;
        y?: number;
        width?: number;
        height?: number;
        fills?: string;
        content?: string;
        fontSize?: number;
    }) => {
        try {
            const result = await executeToolInFigma('create_node', params);
            return {
                content: [{
                    type: 'text',
                    text: `✅ Created ${params.nodeType} '${params.name}' (ID: ${result.nodeId})`
                }],
            };
        } catch (error: any) {
            return {
                content: [{ type: 'text', text: `❌ Error: ${error.message}` }],
                isError: true,
            };
        }
    }
);

// Define read_selection tool
mcpServer.tool(
    'read_selection',
    'Read properties of currently selected nodes in Figma',
    {},
    async () => {
        try {
            const result = await executeToolInFigma('read_selection', {});
            const nodes = result.nodes || [];

            if (nodes.length === 0) {
                return {
                    content: [{ type: 'text', text: '⚠️  No nodes selected in Figma' }],
                };
            }

            // Format node data
            const nodeInfo = nodes.map((node: any, index: number) => {
                const fills = node.fills?.map((f: any) =>
                    f.type === 'SOLID'
                        ? `rgb(${Math.round(f.color.r * 255)}, ${Math.round(f.color.g * 255)}, ${Math.round(f.color.b * 255)})`
                        : f.type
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
                    type: 'text',
                    text: `✅ Selected ${nodes.length} node(s):\n\n${nodeInfo}`
                }],
            };
        } catch (error: any) {
            return {
                content: [{ type: 'text', text: `❌ Error: ${error.message}` }],
                isError: true,
            };
        }
    }
);

// Define list_styles tool
mcpServer.tool(
    'list_styles',
    'List all color and text styles in the Figma file',
    {
        type: z.enum(['COLOR', 'TEXT', 'ALL']).default('ALL'),
    },
    async ({ type }: { type: 'COLOR' | 'TEXT' | 'ALL' }) => {
        try {
            const result = await executeToolInFigma('list_styles', { type });
            const styles = result.styles || [];

            if (styles.length === 0) {
                return {
                    content: [{ type: 'text', text: '⚠️  No styles found' }],
                };
            }

            const styleInfo = styles.map((style: any) =>
                `${style.name}: ${style.description || 'No description'}`
            ).join('\n');

            return {
                content: [{
                    type: 'text',
                    text: `✅ Found ${styles.length} style(s):\n\n${styleInfo}`
                }],
            };
        } catch (error: any) {
            return {
                content: [{ type: 'text', text: `❌ Error: ${error.message}` }],
                isError: true,
            };
        }
    }
);

// MCP endpoint with SSE transport
app.get('/mcp', async (req, res) => {
    console.error('[MCP] Client connected via SSE');

    const transport = new SSEServerTransport('/mcp', res);
    await mcpServer.connect(transport);

    console.error('[MCP] MCP server connected to transport');
});

// Health check endpoint
app.get('/health', (req, res) => {
    res.json({
        status: 'ok',
        server: 'abi-figma-bridge',
        version: '1.8.0',
        connectedClients: io.engine.clientsCount
    });
});

// Start server
httpServer.listen(PORT, () => {
    console.error(`[HTTP] Server listening on http://localhost:${PORT}`);
    console.error(`[MCP] MCP endpoint: http://localhost:${PORT}/mcp`);
    console.error(`[Socket.IO] Waiting for Figma plugin connection...`);
});
