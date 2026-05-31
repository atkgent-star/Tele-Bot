# Helper Guide: Installing ABI Bridge Plugin

## Pre-requisites
1. Figma Desktop App installed.
2. `npm start` running in `src/mcp-server`.

## Installation Steps
1. Open Figma Desktop App.
2. Go to **Menu** > **Plugins** > **Development** > **New Plugin...**.
   * _Or right-click on canvas > Plugins > Development > Import plugin from manifest..._
3. Select the file: `D:\PI\GrowMindset\Antigravity\abi-framework\src\figma-plugin\manifest.json`.

## Usages
1. Run the plugin "ABI Bridge (MCP)".
2. A UI window should appear saying "Connected to ABI Agent".
3. If it says "Disconnected", ensure your MCP Server is running (`npm start` in `src/mcp-server`) and click "Reconnect".

## Troubleshooting
- **Error in console**: Check `Plugins > Development > Show/Hide Console`.
- **Connection Refused**: Ensure `localhost:3000` is reachable.
