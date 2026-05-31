import path from "path";

export enum FileStatus {
    SAFE = "SAFE",     // Can be deleted automatically (logs, tmp)
    REVIEW = "REVIEW", // Large files, unknown extensions in temp dirs
    KEEP = "KEEP"      // Code, config, critical data
}

export interface CleanupResult {
    path: string;
    status: FileStatus;
    reason: string;
    size: number;
}

export class CleanupAnalyzer {
    analyze(filePath: string, size: number): CleanupResult {
        const ext = path.extname(filePath).toLowerCase();
        const fileName = path.basename(filePath).toLowerCase();

        // 1. KEEP Rules (Critical)
        if (fileName === ".brain" || fileName === "package.json" || fileName === ".env") {
            return { path: filePath, status: FileStatus.KEEP, reason: "Critical Config File", size };
        }
        if (filePath.includes("src") || filePath.includes("docs") || filePath.includes(".git")) {
            return { path: filePath, status: FileStatus.KEEP, reason: "Source/Documentation", size };
        }

        // 2. SAFE Rules (known junk)
        if (filePath.includes(".abi_tmp")) {
            return { path: filePath, status: FileStatus.SAFE, reason: "Inside .abi_tmp", size };
        }
        if (ext === ".log" || ext === ".tmp" || ext === ".bak") {
            return { path: filePath, status: FileStatus.SAFE, reason: "Temporary Extension", size };
        }
        if (fileName === "thumbs.db" || fileName === ".ds_store") {
            return { path: filePath, status: FileStatus.SAFE, reason: "OS Metadata", size };
        }

        // 3. REVIEW Rules
        // Everything else defaults to REVIEW or KEEP depending on location
        // Since we are mostly scanning specific folders in the workflow, let's look for large binaries
        if (size > 10 * 1024 * 1024) { // 10MB
            return { path: filePath, status: FileStatus.REVIEW, reason: "Large File (>10MB)", size };
        }

        // Default to KEEP if purely unknown to be safe
        return { path: filePath, status: FileStatus.KEEP, reason: "Unknown/Unclassified", size };
    }
}
