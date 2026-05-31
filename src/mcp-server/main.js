#!/usr/bin/env node
/**
 * ABI Figma MCP Server - Dual Mode Entry Point
 * Supports both stdio (for Cursor MCP) and WebSocket (for Figma Plugin)
 */

// Check if running in stdio mode (spawned by Cursor)
const isStdioMode = !process.stdin.isTTY;

if (isStdioMode) {
    // Stdio mode: Import and run stdio server
    console.error('[MCP] Starting in STDIO mode (Cursor MCP)');
    import('./stdio-server.js').then(module => {
        module.startStdioServer();
    });
} else {
    // WebSocket mode: Import and run WebSocket server
    console.error('[MCP] Starting in WEBSOCKET mode (Figma Plugin)');
    import('./index.js').then(module => {
        // index.js already starts WebSocket server on import
        console.error('[MCP] WebSocket server started');
    });
}
