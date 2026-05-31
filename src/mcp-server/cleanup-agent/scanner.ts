import fs from "fs";
import path from "path";
import { getPathConfig } from "../config/paths.js";

export class CleanupScanner {
    /**
     * Scans a directory recursively and returns all file paths.
     * Respects basic ignores like node_modules, .git.
     */
    async scan(dir: string, fileList: string[] = []): Promise<string[]> {
        if (!fs.existsSync(dir)) return [];

        const files = fs.readdirSync(dir);

        for (const file of files) {
            const filePath = path.join(dir, file);

            // Safety Limits
            if (file === "node_modules" || file === ".git" || file === ".brain") continue;

            try {
                const stat = fs.statSync(filePath);

                if (stat.isDirectory()) {
                    await this.scan(filePath, fileList);
                } else {
                    fileList.push(filePath);
                }
            } catch (err) {
                // Ignore access errors
            }
        }

        return fileList;
    }
}
