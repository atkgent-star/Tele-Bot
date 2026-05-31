import { CMSecurityGuard } from './cm-security';
import { CMSkillMapper, CMSkillRequest, ABIExecutionResult } from './cm-skill-mapper';

/**
 * Universal Command Gateway for running CodyMaster skills inside ABI
 */
export async function runCmSkill(request: CMSkillRequest): Promise<ABIExecutionResult> {
    console.log(`[CM-Gateway] Received execution request for: ${request.id}`);
    
    // 1. Map & Normalize
    const abiSkillId = CMSkillMapper.resolve(request.id);
    const normalizedContext = CMSkillMapper.normalizeInput(request);
    
    const startTime = Date.now();

    try {
        // 2. Pre-execution Security Hook (Will throw if violated)
        CMSecurityGuard.preSkillExecutionHook(normalizedContext);
        
        // 3. Dispatch ABI Internal Engine (Stub)
        console.log(`[CM-Gateway] Dispatching internal ABI skill: ${abiSkillId}`);
        // const output = await dispatchAbiSkill(abiSkillId, normalizedContext);
        
        // Simulating the execution
        const mockResult: ABIExecutionResult = {
            status: 'success',
            artifacts: [],
            logs: [`Executed ${abiSkillId} successfully.`],
            metrics: {
                timeMs: Date.now() - startTime,
                tokens: 1540
            }
        };

        // 4. Post-execution Security Hook
        CMSecurityGuard.postSkillExecutionHook(mockResult);

        return mockResult;

    } catch (error: any) {
        console.error(`[CM-Gateway] Execution blocked/failed:`, error.message);
        
        // Record anti-pattern silently via cm-continuity (Stub)
        // cmContinuity.logError(request.id, error);
        
        return {
            status: 'failed',
            artifacts: [],
            logs: [error.message],
            metrics: { timeMs: Date.now() - startTime, tokens: 0 }
        };
    }
}
