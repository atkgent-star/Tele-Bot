// 1. Imports
import express from "express";
import cors from "cors";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { SSEServerTransport } from "@modelcontextprotocol/sdk/server/sse.js";
import { z } from "zod";
import { WebSocketServer, WebSocket } from "ws";
import { StateManager } from "./state/state-manager.js";
import { RetryManager } from "./retry/retry-manager.js";
import { cmDashboardRouter } from "./cm-integration/cm-dashboard.js";
// 2. Constants & Setup
const PORT = 3005;
const app = express();
process.on('uncaughtException', (err) => {
    console.error('[FATAL] Uncaught Exception:', err);
});
process.on('unhandledRejection', (reason, promise) => {
    console.error('[FATAL] Unhandled Rejection at:', promise, 'reason:', reason);
});
// Middleware
app.use(cors());
app.use(express.json());
// State Management
const stateManager = new StateManager();
const retryManager = new RetryManager();
const clients = new Set();
const pendingRequests = new Map();
// 3. MCP Server Declaration
const server = new McpServer({
    name: "abi-figma-bridge",
    version: "1.8.1",
});
// --- TOOL DEFINITIONS (Keep logic but allow access to `clients`) ---
server.tool("create_node", "Create a node (Frame, Rectangle, Text, or Ellipse) in Figma", {
    nodeType: z.enum(["FRAME", "RECTANGLE", "TEXT", "ELLIPSE"]),
    name: z.string(),
    x: z.number().default(0),
    y: z.number().default(0),
    width: z.number().default(100),
    height: z.number().default(100),
    fills: z.string().optional(),
    content: z.string().optional(),
    fontSize: z.number().optional(),
}, async ({ nodeType, name, x, y, width, height, fills, content, fontSize }) => {
    if (clients.size === 0) {
        return {
            content: [{ type: "text", text: "Error: No Figma Connection. Please open Figma and run the plugin." }],
            isError: true,
        };
    }
    const command = {
        type: "CREATE_NODE",
        payload: { nodeType, name, x, y, width, height, fills, content, fontSize },
    };
    clients.forEach(client => {
        if (client.readyState === WebSocket.OPEN)
            client.send(JSON.stringify(command));
    });
    return { content: [{ type: "text", text: `[Command Sent] Create ${nodeType} '${name}'` }] };
});
server.tool("read_selection", "Read properties of currently selected nodes in Figma", {}, async () => {
    if (clients.size === 0) {
        return { content: [{ type: "text", text: "Error: No Figma Connection." }], isError: true };
    }
    const requestId = `req_${Date.now()}`;
    const command = { type: "READ_SELECTION", requestId };
    // Send to Plugin
    clients.forEach(client => {
        if (client.readyState === WebSocket.OPEN)
            client.send(JSON.stringify(command));
    });
    // Wait for response via WebSocket
    try {
        const response = await new Promise((resolve, reject) => {
            pendingRequests.set(requestId, { resolve, reject });
            setTimeout(() => {
                if (pendingRequests.has(requestId)) {
                    pendingRequests.delete(requestId);
                    reject(new Error("Timeout waiting for Figma response"));
                }
            }, 8000); // 8s timeout
        });
        if (response.error)
            return { content: [{ type: "text", text: `Error: ${response.error}` }], isError: true };
        return { content: [{ type: "text", text: JSON.stringify(response.data, null, 2) }] };
    }
    catch (err) {
        return { content: [{ type: "text", text: `Error: ${err.message}` }], isError: true };
    }
});
server.tool("list_styles", "List all color and text styles from the current Figma file", {
    type: z.enum(["PAINT", "TEXT", "ALL"]).optional().default("ALL"),
    forceRefresh: z.boolean().optional().default(false),
}, async ({ type, forceRefresh }) => {
    // 1. Check Cache
    if (!forceRefresh) {
        const cached = stateManager.getCachedStyles();
        if (cached) {
            const filteredResult = type === "PAINT"
                ? { colors: cached.colors, typography: [] }
                : type === "TEXT"
                    ? { colors: [], typography: cached.typography }
                    : { colors: cached.colors, typography: cached.typography };
            return { content: [{ type: "text", text: JSON.stringify({ ...filteredResult, source: "cache" }, null, 2) }] };
        }
    }
    if (clients.size === 0)
        return { content: [{ type: "text", text: "Error: No Figma Connection." }], isError: true };
    const requestId = `req_${Date.now()}_styles`;
    const request = { type: "LIST_STYLES", requestId, payload: { type } };
    clients.forEach(client => {
        if (client.readyState === WebSocket.OPEN)
            client.send(JSON.stringify(request));
    });
    try {
        const response = await new Promise((resolve, reject) => {
            pendingRequests.set(requestId, { resolve, reject });
            setTimeout(() => {
                if (pendingRequests.has(requestId)) {
                    pendingRequests.delete(requestId);
                    reject(new Error("Timeout"));
                }
            }, 5000);
        });
        if (response.data)
            stateManager.setCachedStyles(response.data.colors, response.data.typography);
        return { content: [{ type: "text", text: JSON.stringify({ ...response.data, source: "figma" }, null, 2) }] };
    }
    catch (err) {
        return { content: [{ type: "text", text: `Error: ${err.message}` }], isError: true };
    }
});
// --- DIRECT HTTP ENDPOINTS (For PowerShell/Standalone access) ---
app.post("/tools/create_node", async (req, res) => {
    if (clients.size === 0) {
        return res.status(503).json({ error: "No Figma Connection" });
    }
    const { nodeType, name, x, y, width, height, fills, content, fontSize } = req.body;
    const command = {
        type: "CREATE_NODE",
        payload: { nodeType, name, x, y, width, height, fills, content, fontSize },
    };
    clients.forEach(client => {
        if (client.readyState === WebSocket.OPEN)
            client.send(JSON.stringify(command));
    });
    res.json({ message: `[Command Sent] Create ${nodeType} '${name}'` });
});
app.post("/tools/read_selection", async (req, res) => {
    if (clients.size === 0) {
        return res.status(503).json({ error: "No Figma Connection" });
    }
    const requestId = `req_${Date.now()}_http`;
    const command = { type: "READ_SELECTION", requestId };
    clients.forEach(client => {
        if (client.readyState === WebSocket.OPEN)
            client.send(JSON.stringify(command));
    });
    try {
        const response = await new Promise((resolve, reject) => {
            pendingRequests.set(requestId, { resolve, reject });
            setTimeout(() => {
                if (pendingRequests.has(requestId)) {
                    pendingRequests.delete(requestId);
                    reject(new Error("Timeout waiting for Figma response"));
                }
            }, 8000);
        });
        if (response.error)
            return res.status(500).json({ error: response.error });
        res.json({ selection: response.data });
    }
    catch (err) {
        res.status(500).json({ error: err.message });
    }
});
app.post("/tools/list_styles", async (req, res) => {
    if (clients.size === 0) {
        return res.status(503).json({ error: "No Figma Connection" });
    }
    const { type = "ALL" } = req.body;
    const requestId = `req_${Date.now()}_styles_http`;
    const request = { type: "LIST_STYLES", requestId, payload: { type } };
    clients.forEach(client => {
        if (client.readyState === WebSocket.OPEN)
            client.send(JSON.stringify(request));
    });
    try {
        const response = await new Promise((resolve, reject) => {
            pendingRequests.set(requestId, { resolve, reject });
            setTimeout(() => {
                if (pendingRequests.has(requestId)) {
                    pendingRequests.delete(requestId);
                    reject(new Error("Timeout"));
                }
            }, 5000);
        });
        if (response.data)
            stateManager.setCachedStyles(response.data.colors, response.data.typography);
        res.json({ styles: response.data });
    }
    catch (err) {
        res.status(500).json({ error: err.message });
    }
});
app.post("/tools/set_properties", async (req, res) => {
    if (clients.size === 0) {
        return res.status(503).json({ error: "No Figma Connection" });
    }
    const properties = req.body;
    const command = {
        type: "SET_PROPERTIES", // Assumes plugin handles SET_PROPERTIES or UDPATE_NODE
        payload: properties,
    };
    clients.forEach(client => {
        if (client.readyState === WebSocket.OPEN)
            client.send(JSON.stringify(command));
    });
    res.json({ message: "Properties update command sent" });
});
// --- CM INTEGRATION BRIDGE ---
app.use('/api/cm-dashboard', cmDashboardRouter);
// 4. Transport Setup (SSE)
let transport;
app.get("/sse", async (req, res) => {
    console.log("[HTTP] New SSE Connection Request");
    transport = new SSEServerTransport("/messages", res);
    // Re-connect server to new transport
    await server.connect(transport);
});
app.post("/messages", async (req, res) => {
    if (transport) {
        await transport.handlePostMessage(req, res);
    }
    else {
        res.status(400).json({ error: "No active SSE connection" });
    }
});
app.get("/health", (req, res) => {
    res.json({ status: "ok", clients: clients.size, port: PORT });
});
// 5. Start HTTP Server
const httpServer = app.listen(PORT, () => {
    console.log(`[MCP] Server listening on port ${PORT} (HTTP + WS)`);
    console.log(`[MCP] SSE Endpoint: http://localhost:${PORT}/sse`);
});
// 6. WebSocket Server (Attached to HTTP)
const wss = new WebSocketServer({ server: httpServer });
wss.on("connection", (ws) => {
    console.log(`[WS] Plugin Connected (Total: ${wss.clients.size})`);
    clients.add(ws);
    ws.on("close", () => {
        console.log("[WS] Plugin Disconnected");
        clients.delete(ws);
    });
    ws.on("message", (message) => {
        try {
            const data = JSON.parse(message.toString());
            // Handle Request Responses
            if (data.requestId && pendingRequests.has(data.requestId)) {
                const { resolve } = pendingRequests.get(data.requestId);
                resolve(data);
                pendingRequests.delete(data.requestId);
            }
            // Log diagnostics?
        }
        catch (err) {
            console.error("[WS] Parse Error:", err);
        }
    });
});
