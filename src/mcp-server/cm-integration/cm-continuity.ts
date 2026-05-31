/**
 * Continuity Memory Engine - Error tracking & Recovery
 * Extends the existing ABI state-manager.
 */

interface ErrorMemoryRecord {
    skillId: string;
    errorMessage: string;
    contextDiff?: string;
    timestamp: string;
    resolutionPath?: string;
    errorVector?: string;
    fixVector?: string;
}

export class CMContinuity {
    private static memoryStore: ErrorMemoryRecord[] = [];

    /**
     * Store anti-patterns and errors into the active session-store
     * Automatically rewrites "recurrent fail" -> "lessons learned"
     */
    public static logAntiPattern(record: ErrorMemoryRecord): void {
        console.log(`[CM-Continuity] Registering anti-pattern: ${record.errorMessage} from ${record.skillId}`);
        
        // Compute learning vector
        record.errorVector = `FAILED_WITH_${record.errorMessage.replace(/[^A-Za-z0-9_]/g, '_').substring(0, 30)}`;
        record.fixVector = record.resolutionPath || "DO_NOT_REPEAT_ACTION";
        
        this.memoryStore.push(record);
        
        // TODO: Persist to ABI SQLite Database or mem0 session-store
    }

    /**
     * Retrieve known error context before executing a skill to prevent repeating mistakes
     * Returns "Lessons Learned" prompt injections
     */
    public static getContextWarnings(skillId: string): string[] {
        const warnings = this.memoryStore
            .filter(r => r.skillId === skillId)
            .map(r => `[LESSON LEARNED]: Previously failed with '${r.errorVector}'. Resolution protocol: ${r.fixVector}`);
            
        return warnings.slice(-3); // Only return top 3 recent lessons to save tokens
    }
}
