// Diagnostic Helper for Auto-Healing

import * as net from "net";
import { exec } from "child_process";
import { promisify } from "util";

const execAsync = promisify(exec);

export class DiagnosticHelper {
    /**
     * Check if a port is available
     */
    async checkPortAvailable(port: number): Promise<boolean> {
        return new Promise((resolve) => {
            const server = net.createServer();

            server.once("error", () => {
                resolve(false); // Port is occupied
            });

            server.once("listening", () => {
                server.close();
                resolve(true); // Port is available
            });

            server.listen(port);
        });
    }

    /**
     * Kill process on a specific port (Windows)
     */
    async killProcessOnPort(port: number): Promise<boolean> {
        // Validate port number (security)
        if (port < 1 || port > 65535) {
            console.error(`[Diagnostic] Invalid port number: ${port}`);
            return false;
        }

        try {
            // Find PID using port
            // On Windows, findstr returns exit code 1 if no match found, which exec treats as error.
            // We'll wrap it to handle this case gracefully.
            const cmd = `netstat -ano | findstr :${port}`;
            let stdout = "";
            try {
                const result = await execAsync(cmd);
                stdout = result.stdout;
            } catch (err: any) {
                // If exit code is 1, it just means no process found
                if (err.code === 1) {
                    return false;
                }
                throw err;
            }

            if (!stdout) {
                return false; // No process found
            }


            // Extract PID from output
            const lines = stdout.split("\n");
            const pidMatch = lines[0]?.match(/(\d+)$/);

            if (!pidMatch) {
                return false;
            }

            const pid = pidMatch[1];
            console.error(`[Diagnostic] Killing process ${pid} on port ${port}`);

            // Kill process
            await execAsync(`taskkill /PID ${pid} /F`);

            // Wait a moment for port to be released
            await this.sleep(1000);

            return true;
        } catch (error) {
            console.error(`[Diagnostic] Error killing process on port ${port}:`, error);
            return false;
        }
    }

    /**
     * Get plugin connection status
     */
    getPluginStatus(clientCount: number, lastSeen?: string): {
        connected: boolean;
        status: "ok" | "degraded" | "down";
    } {
        if (clientCount === 0) {
            return { connected: false, status: "down" };
        }

        if (lastSeen) {
            const lastSeenTime = new Date(lastSeen).getTime();
            const now = Date.now();
            const inactiveDuration = now - lastSeenTime;

            if (inactiveDuration > 30000) {
                // Inactive for >30s
                return { connected: true, status: "degraded" };
            }
        }

        return { connected: true, status: "ok" };
    }

    /**
     * Suggest fix for common errors
     */
    suggestFix(error: Error): string {
        const message = error.message.toLowerCase();

        if (message.includes("no clients") || message.includes("not connected")) {
            return "Figma plugin not connected. Please open Figma Desktop → Plugins → Development → 'ABI Bridge'.";
        }

        if (message.includes("timeout")) {
            return "Request timed out. Check if Figma Desktop is running and plugin is active.";
        }

        if (message.includes("eaddrinuse")) {
            return "Port 3000 is occupied. Server will attempt to auto-kill the process.";
        }

        return "Unknown error. Check logs for details.";
    }

    /**
     * Sleep utility
     */
    private sleep(ms: number): Promise<void> {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }
}
