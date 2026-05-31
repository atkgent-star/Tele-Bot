/**
 * Maps CodyMaster skill format (.agent-tasks / SKILL.md) to internal ABI metadata
 */
export class CMSkillMapper {
    /**
     * Resolves a cm-* command to a corresponding ABI skill executor
     */
    static resolve(skillId) {
        const mapping = {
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
    static normalizeInput(request) {
        return {
            target: request.projectPath || process.cwd(),
            branch: request.targetBranch || 'main',
            prompts: request.userPrompts || [],
            context: request.contextFiles || []
        };
    }
}
