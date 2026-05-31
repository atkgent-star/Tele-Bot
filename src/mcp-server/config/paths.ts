import path from "path";
import fs from "fs";

/**
 * Technical Design: ABI Infrastructure (v1.6.0)
 * Single Source of Truth for directory paths.
 */

export interface PathConfig {
    rootDir: string;
    tempDir: string;
    logsDir: string;
    testGenDir: string;
    cleanupDir: string;
    fixturesDir: string;
    brainPath: string;
}

class PathManager {
    private static instance: PathManager;
    private config: PathConfig;

    private constructor() {
        const rootDir = this.findProjectRoot();
        const tempDir = path.join(rootDir, ".abi_tmp");

        this.config = {
            rootDir,
            tempDir,
            logsDir: path.join(tempDir, "logs"),
            testGenDir: path.join(tempDir, "test-gen"),
            cleanupDir: path.join(tempDir, "cleanup"),
            fixturesDir: path.join(rootDir, "tests", "fixtures"),
            brainPath: path.join(rootDir, ".brain"),
        };

        this.ensureStructure();
    }

    public static getInstance(): PathManager {
        if (!PathManager.instance) {
            PathManager.instance = new PathManager();
        }
        return PathManager.instance;
    }

    public getConfig(): PathConfig {
        return this.config;
    }

    /**
     * Find project root by looking for package.json or .brain
     */
    private findProjectRoot(): string {
        if (process.env.ABIFRAMEWORK_ROOT) {
            return path.resolve(process.env.ABIFRAMEWORK_ROOT);
        }

        let currentDir = process.cwd();
        // Simple traversal up to find package.json
        for (let i = 0; i < 5; i++) {
            if (fs.existsSync(path.join(currentDir, "package.json")) || fs.existsSync(path.join(currentDir, ".brain"))) {
                return currentDir;
            }
            const parentDir = path.dirname(currentDir);
            if (parentDir === currentDir) break;
            currentDir = parentDir;
        }

        // Fallback to CWD if not found (mostly for scripts running inside the project)
        return process.cwd();
    }

    /**
     * Ensure necessary directories exist
     */
    private ensureStructure(): void {
        const dirs = [
            this.config.tempDir,
            this.config.logsDir,
            this.config.testGenDir,
            this.config.cleanupDir,
            this.config.fixturesDir
        ];

        dirs.forEach(dir => {
            if (!fs.existsSync(dir)) {
                try {
                    fs.mkdirSync(dir, { recursive: true });
                } catch (error) {
                    console.error(`[PathManager] Failed to create dir: ${dir}`, error);
                }
            }
        });
    }
}

export const getPathConfig = (): PathConfig => {
    return PathManager.getInstance().getConfig();
};
