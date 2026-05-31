import { WebSocketServer } from 'ws';

console.log("🟦 [TEST] Starting Verification Server on port 3000...");
const wss = new WebSocketServer({ port: 3000 });

wss.on('connection', (ws) => {
    console.log("🟩 [TEST] Figma Plugin Connected!");

    // Send a draw command immediately
    const command = {
        type: "CREATE_NODE",
        payload: {
            nodeType: "RECTANGLE",
            name: "Verified by ABI",
            x: 0,
            y: 0,
            width: 300,
            height: 200,
            fills: "#10B981" // Green color
        }
    };

    console.log("📤 [TEST] Sending Draw Command...");
    ws.send(JSON.stringify(command));

    ws.on('message', (msg) => {
        const data = JSON.parse(msg.toString());
        console.log("📩 [TEST] Received from Figma:", data);
        if (data.type === 'ACTION_SUCCESS') {
            console.log("✅ [SUCCESS] Rectangle created! Test Passed.");
            process.exit(0);
        }
    });
});
