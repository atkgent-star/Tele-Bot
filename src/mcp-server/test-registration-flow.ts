import { WebSocket } from 'ws';

console.log("🎨 Testing Registration Flow Visualization...\n");

const ws = new WebSocket('ws://localhost:3000');

ws.on('open', () => {
    console.log("✅ Connected to Figma Plugin\n");

    // Draw Registration Flow
    const commands = [
        // Main Container
        { nodeType: "FRAME", name: "Registration Flow", x: 0, y: 0, width: 1200, height: 800, fills: "#F9FAFB" },

        // Step 1: Start
        { nodeType: "RECTANGLE", name: "Step 1: Start", x: 50, y: 50, width: 200, height: 80, fills: "#10B981" },
        { nodeType: "TEXT", name: "Start Text", content: "Trang Đăng ký", fontSize: 16, fills: "#FFFFFF", x: 90, y: 75 },

        // Step 2: Choose Method
        { nodeType: "RECTANGLE", name: "Step 2: Choice", x: 50, y: 180, width: 200, height: 80, fills: "#3B82F6" },
        { nodeType: "TEXT", name: "Choice Text", content: "Chọn phương thức?", fontSize: 14, fills: "#FFFFFF", x: 70, y: 205 },

        // Branch: Google
        { nodeType: "RECTANGLE", name: "Google Auth", x: 320, y: 100, width: 180, height: 60, fills: "#EF4444" },
        { nodeType: "TEXT", name: "Google Text", content: "Google OAuth", fontSize: 14, fills: "#FFFFFF", x: 350, y: 120 },

        // Branch: Form
        { nodeType: "RECTANGLE", name: "Form Input", x: 320, y: 200, width: 180, height: 60, fills: "#8B5CF6" },
        { nodeType: "TEXT", name: "Form Text", content: "Nhập Email/Pass", fontSize: 14, fills: "#FFFFFF", x: 340, y: 220 },

        // Validation
        { nodeType: "RECTANGLE", name: "Validate", x: 570, y: 200, width: 180, height: 60, fills: "#F59E0B" },
        { nodeType: "TEXT", name: "Validate Text", content: "Validate Input", fontSize: 14, fills: "#000000", x: 600, y: 220 },

        // API Register
        { nodeType: "RECTANGLE", name: "API Register", x: 820, y: 200, width: 180, height: 60, fills: "#06B6D4" },
        { nodeType: "TEXT", name: "API Text", content: "Gửi API Register", fontSize: 14, fills: "#FFFFFF", x: 840, y: 220 },

        // Email Verification
        { nodeType: "RECTANGLE", name: "Email Verify", x: 820, y: 320, width: 180, height: 60, fills: "#8B5CF6" },
        { nodeType: "TEXT", name: "Email Text", content: "Gửi Email xác thực", fontSize: 13, fills: "#FFFFFF", x: 835, y: 340 },

        // Wait Page
        { nodeType: "RECTANGLE", name: "Wait Page", x: 820, y: 440, width: 180, height: 60, fills: "#64748B" },
        { nodeType: "TEXT", name: "Wait Text", content: "Chờ xác thực", fontSize: 14, fills: "#FFFFFF", x: 860, y: 460 },

        // Click Link
        { nodeType: "RECTANGLE", name: "Click Link", x: 820, y: 560, width: 180, height: 60, fills: "#EC4899" },
        { nodeType: "TEXT", name: "Click Text", content: "Click link mail", fontSize: 14, fills: "#FFFFFF", x: 850, y: 580 },

        // Success Page
        { nodeType: "RECTANGLE", name: "Success", x: 820, y: 680, width: 180, height: 60, fills: "#10B981" },
        { nodeType: "TEXT", name: "Success Text", content: "Kích hoạt OK!", fontSize: 14, fills: "#FFFFFF", x: 855, y: 700 },

        // Auto Login
        { nodeType: "ELLIPSE", name: "Auto Login", x: 1050, y: 690, width: 100, height: 60, fills: "#F59E0B" },
        { nodeType: "TEXT", name: "Login Text", content: "Auto Login", fontSize: 12, fills: "#000000", x: 1070, y: 710 },
    ];

    let delay = 0;
    commands.forEach((payload, index) => {
        setTimeout(() => {
            const command = { type: "CREATE_NODE", payload };
            ws.send(JSON.stringify(command));
            console.log(`📤 [${index + 1}/${commands.length}] Drawing: ${payload.name}`);

            if (index === commands.length - 1) {
                setTimeout(() => {
                    console.log("\n✅ Registration Flow complete!");
                    console.log("👀 Check your Figma canvas!");
                    ws.close();
                    process.exit(0);
                }, 500);
            }
        }, delay);
        delay += 150; // 150ms between each element
    });
});

ws.on('error', (err) => {
    console.error("❌ WebSocket Error:", err.message);
    console.error("\n💡 Make sure:");
    console.error("  1. MCP Server is running (npm start in src/mcp-server)");
    console.error("  2. Figma Plugin is connected");
    process.exit(1);
});
