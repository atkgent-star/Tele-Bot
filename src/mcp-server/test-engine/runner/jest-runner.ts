import { exec } from "child_process";
import util from "util";
import path from "path";
import { getPathConfig } from "../../config/paths.js";

const execAsync = util.promisify(exec);

export interface TestResult {
    success: boolean;
    output: string;
    failedTests: string[];
}

export class JestRunner {
    /**
     * Runs Jest (npm test).
     * Optionally targets a specific file.
     */
    async run(testFile?: string): Promise<TestResult> {
        const config = getPathConfig();
        let command = "npm test";

        if (testFile) {
            // If absolute path, use it. If name, try to match
            const target = path.isAbsolute(testFile) ? testFile : testFile;
            command += ` -- ${target}`;
        }

        // Capture JSON output for parsing? Jest --json is reliable but verbose.
        // For now, let's just capture standard output to keep it simple for the LLM to read.
        // We add --colors=false to make parsing easier.
        command += " -- --colors=false --passWithNoTests";

        try {
            // Execute in strict mode
            const { stdout, stderr } = await execAsync(command, {
                cwd: config.rootDir,
                env: { ...process.env, CI: "true" } // Force CI mode to avoid watch 
            });

            return {
                success: true,
                output: stdout + "\n" + stderr,
                failedTests: []
            };

        } catch (error: any) {
            // Jest exits with 1 if tests fail
            const output = error.stdout + "\n" + error.stderr;
            const failedTests = this.parseFailedTests(output);

            return {
                success: false,
                output,
                failedTests
            };
        }
    }

    private parseFailedTests(output: string): string[] {
        const failed: string[] = [];
        // Basic regex to find "FAIL path/to/file.test.ts"
        const regex = /FAIL\s+(.*\.test\.ts)/g;
        let match;
        while ((match = regex.exec(output)) !== null) {
            failed.push(match[1]);
        }
        return failed;
    }
}
