import fs from "fs";
import { CleanupResult, FileStatus } from "./analyzer.js";

export class CleanupExecutor {
    /**
     * Generates a markdown report for the user to review.
     */
    generateReport(results: CleanupResult[]): string {
        const safe = results.filter(r => r.status === FileStatus.SAFE);
        const review = results.filter(r => r.status === FileStatus.REVIEW);

        const safeSize = safe.reduce((acc, r) => acc + r.size, 0) / 1024 / 1024;

        return `
# 🧹 Cleanup Dry Run Report

## Summary
- 🟢 **Safe to Delete**: ${safe.length} files (${safeSize.toFixed(2)} MB)
- 🟡 **Need Review**: ${review.length} files
- 🔴 **Keep**: ${results.filter(r => r.status === FileStatus.KEEP).length} files

## 🟢 Safe Candidates (Auto-deletable)
${safe.map(r => `- [ ] ${r.path} (${r.reason})`).join("\n")}

## 🟡 Review Candidates (Requires Manual Check)
${review.map(r => `- [?] ${r.path} (${r.reason})`).join("\n")}

## Action
To proceed with deletion of SAFE files, run:
\`/cleanup --force\`
    `.trim();
    }

    /**
     * Executes deletion for SAFE files.
     */
    execute(results: CleanupResult[]): { deleted: number, failed: number } {
        let deleted = 0;
        let failed = 0;

        for (const result of results) {
            if (result.status === FileStatus.SAFE) {
                try {
                    fs.unlinkSync(result.path);
                    deleted++;
                } catch (error) {
                    failed++;
                    console.error(`Failed to delete ${result.path}:`, error);
                }
            }
        }
        return { deleted, failed };
    }
}
