// State File I/O Handler

import * as fs from "fs";
import * as path from "path";
import type { FigmaState } from "../types/figma-state.js";
import { getDefaultState } from "../types/figma-state.js";

export class StateFile {
    private filePath: string;
    private backupPath: string;

    constructor(filePath: string = "./figma_state.json") {
        this.filePath = path.resolve(filePath);
        this.backupPath = `${this.filePath}.bak`;
    }

    /**
     * Read state from file
     * Returns default state if file doesn't exist or is corrupted
     */
    read(): FigmaState {
        try {
            if (!this.exists()) {
                console.error("[StateFile] No state file found, using default");
                return getDefaultState();
            }

            const content = fs.readFileSync(this.filePath, "utf-8");
            const state = JSON.parse(content) as FigmaState;

            // Basic validation
            if (!state.version || !state.activeContext) {
                throw new Error("Invalid state structure");
            }

            return state;
        } catch (error) {
            console.error("[StateFile] Error reading state, using default:", error);
            return getDefaultState();
        }
    }

    /**
     * Write state to file
     * Creates backup before writing
     */
    write(state: FigmaState): void {
        try {
            // Backup existing file
            if (this.exists()) {
                this.backup();
            }

            // Write new state
            const content = JSON.stringify(state, null, 2);
            fs.writeFileSync(this.filePath, content, "utf-8");
        } catch (error) {
            console.error("[StateFile] Error writing state:", error);
            throw error;
        }
    }

    /**
     * Check if state file exists
     */
    exists(): boolean {
        return fs.existsSync(this.filePath);
    }

    /**
     * Create backup of current state file
     */
    backup(): void {
        try {
            if (this.exists()) {
                fs.copyFileSync(this.filePath, this.backupPath);
            }
        } catch (error) {
            console.error("[StateFile] Error creating backup:", error);
        }
    }

    /**
     * Get file path (for debugging)
     */
    getPath(): string {
        return this.filePath;
    }
}
