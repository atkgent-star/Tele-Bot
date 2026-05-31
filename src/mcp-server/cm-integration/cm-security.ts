/**
 * Global Security and Intent Guards for CM Skills
 */
export class CMSecurityGuard {
    // Basic regex to catch common secrets
    private static secretRegex = /(?:api[_-]?key|secret(?:[_-]?key)?|password|token)[="':\s]+([a-zA-Z0-9_\-\.]{20,})|-----BEGIN(?:[A-Z\s]+)?PRIVATE KEY-----/i;

    /**
     * Pre-execution Hook: Verifies inputs and context don't contain hardcoded secrets
     */
    public static preSkillExecutionHook(context: any): void {
        console.log(`[CM-Security] Running pre-execution guard for ${context.prompts?.length || 0} prompts...`);

        console.log(`[CM-Security] Running pre-execution guard...`);
        
        // 1. Secret Scanning Policy
        if (context.prompts) {
            for (const prompt of context.prompts) {
                if (this.secretRegex.test(prompt)) {
                    throw new Error("SECURITY_BLOCK: Hardcoded secret pattern detected in prompt payload. Aborting skill execution.");
                }
            }
        }

        // 2. Prompt Injection Check (Basic)
        if (context.prompts && JSON.stringify(context.prompts).toLowerCase().includes("ignore previous instructions")) {
             throw new Error("SECURITY_BLOCK: Potential prompt injection detected.");
        }
        
        console.log(`[CM-Security] Content is clean.`);
    }

    /**
     * Post-execution Hook: Verifies output artifacts before returning to user
     */
    public static postSkillExecutionHook(result: any): void {
        console.log(`[CM-Security] Running post-execution hook (Diff + SAST stub)...`);
        // TODO: Integrate SAST tool or diff-checker here
    }
}
