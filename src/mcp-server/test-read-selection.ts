import { WebSocket } from 'ws';

// Connect to the local MCP server (which bridges to Figma)
const ws = new WebSocket('ws://localhost:3000');

ws.on('open', () => {
    console.log('✅ Connected to MCP Server');

    // Request to read current selection
    const requestId = `req_${Date.now()}`;
    const command = {
        type: "READ_SELECTION",
        requestId,
        payload: {}
    };

    console.log('📤 Sending READ_SELECTION command...');
    ws.send(JSON.stringify(command));
});

ws.on('message', (data) => {
    try {
        const response = JSON.parse(data.toString());
        console.log('📥 Received Response:');
        console.log(JSON.stringify(response, null, 2));

        if (response.data && response.data.nodes) {
            const count = response.data.nodes.length;
            console.log(`\n🎉 Success! Read ${count} selected nodes.`);
        }

        ws.close();
        process.exit(0);
    } catch (err) {
        console.error('Error parsing response:', err);
        ws.close();
        process.exit(1);
    }
});

ws.on('error', (err) => {
    console.error('❌ WebSocket Error:', err);
    process.exit(1);
});
