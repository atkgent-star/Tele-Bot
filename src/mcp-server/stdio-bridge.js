#!/usr/bin/env node
/**
 * Stdio Bridge for ABI Figma MCP Server
 * Converts stdio (Cursor MCP) <-> WebSocket (MCP Server)
 */

import { WebSocket } from 'ws';
import { createInterface } from 'readline';

const WS_URL = 'ws://localhost:3005';
let ws = null;
let reconnectTimer = null;

// Connect to WebSocket server
function connect() {
    ws = new WebSocket(WS_URL);

    ws.on('open', () => {
        console.error('[Bridge] Connected to MCP server');
    });

    ws.on('message', (data) => {
        // Forward WebSocket message to stdout (Cursor)
        process.stdout.write(data.toString() + '\n');
    });

    ws.on('error', (err) => {
        console.error('[Bridge] WebSocket error:', err.message);
    });

    ws.on('close', () => {
        console.error('[Bridge] Disconnected from MCP server, reconnecting...');
        reconnectTimer = setTimeout(connect, 1000);
    });
}

// Read from stdin (Cursor)
const rl = createInterface({
    input: process.stdin,
    output: process.stdout,
    terminal: false
});

rl.on('line', (line) => {
    if (ws && ws.readyState === WebSocket.OPEN) {
        // Forward stdin to WebSocket server
        ws.send(line);
    } else {
        console.error('[Bridge] WebSocket not ready, message dropped');
    }
});

// Cleanup on exit
process.on('SIGINT', () => {
    if (reconnectTimer) clearTimeout(reconnectTimer);
    if (ws) ws.close();
    process.exit(0);
});

// Start
connect();
