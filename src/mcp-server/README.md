# ABI Figma MCP Server

This is the bridge component between ABI Agent and Figma.

## Tech Stack
- Runtime: Node.js (via `tsx`)
- SDK: `@modelcontextprotocol/sdk` (Standard MCP)
- Transport: `StdioServerTransport` (for ABI communication)
- WebSocket: `ws` (port 3000, for Figma Plugin communication)

## Setup
```bash
npm install
```

## Running
To start the server (usually called automatically by ABI/Cursor):
```bash
npm start
```

## Tools Provided
- `create_frame({ name, x, y, width, height })`
- `create_rectangle({ name, ... })`

## Architecture
```
ABI Agent <--> [Stdio] <--> MCP Server <--> [WebSocket :3000] <--> Figma Plugin
```
