export interface CMSkillRequest {
    id: string;
    projectPath?: string;
    targetBranch?: string;
    userPrompts?: string[];
    contextFiles?: string[];
}

export interface ABIExecutionResult {
    status: 'success' | 'failed' | 'blocked';
    artifacts: string[];
    logs: string[];
    metrics?: {
        timeMs: number;
        tokens: number;
    };
}

/**
 * Maps CodyMaster skill format (.agent-tasks / SKILL.md) to internal ABI metadata
 */
export class CMSkillMapper {
    /**
     * Resolves a cm-* command to a corresponding ABI skill executor
     */
    public static resolve(skillId: string): string {
        const mapping: Record<string, string> = {
            'cm-dashboard': 'abi-dashboard-mode',
            'cm-test-gate': 'abi-qa-pro-gate',
            'cm-design-system': 'abi-design-system',
            'cm-ui-preview': 'abi-ui-preview',
            'cm-dockit': 'abi-architect-docs',
            'cm-build': 'abi-code-mode'
        };
        
        return mapping[skillId] || 'abi-fallback-mode';
    }

    /**
     * Normalizes CLI/Prompt inputs into standard ABI runtime context
     */
    public static normalizeInput(request: CMSkillRequest): any {
        return {
            target: request.projectPath || process.cwd(),
            branch: request.targetBranch || 'main',
            prompts: request.userPrompts || [],
            context: request.contextFiles || []
        };
    }
}
