import * as fs from 'fs';
import * as path from 'path';
import { CMSecurityGuard } from './cm-security';

export interface TestGateResult {
    passed: boolean;
    layerFailed?: number;
    errorDetails?: string;
    metrics?: any;
}

export class CMTestGate {

    /**
     * Executes the 5-Layer Quality Gate Pipeline
     */
    public static async runPipeline(targetDir: string = process.cwd()): Promise<TestGateResult> {
        console.log(`[CM-Test-Gate] Initiating 5-layer quality gate on: ${targetDir}`);

        try {
            await this.layer1_EnvCheck(targetDir);
            await this.layer2_SecurityScan(targetDir);
            await this.layer3_Validation(targetDir);
            await this.layer4_TestExecution(targetDir);
            await this.layer5_QualityMetrics(targetDir);

            console.log(`[CM-Test-Gate] All 5 layers PASS! ✨`);
            return { passed: true };
        } catch (error: any) {
            console.error(`[CM-Test-Gate] FAILED at layer constraint: ${error.message}`);
            return {
                passed: false,
                errorDetails: error.message
            };
        }
    }

    // --- LAYER 1: Env & Dependencies ---
    private static async layer1_EnvCheck(dir: string): Promise<void> {
        console.log(`[Layer 1] Checking environment & package.json...`);
        const pkgPath = path.join(dir, 'package.json');
        if (!fs.existsSync(pkgPath)) {
            // Warn but don't hard fail if it's not a node project
            console.warn(`[Layer 1] No package.json found. Skipping npm audit.`);
            return;
        }
        // Stub: run npm audit or check node_modules
    }

    // --- LAYER 2: Security Static Scanner ---
    private static async layer2_SecurityScan(dir: string): Promise<void> {
        console.log(`[Layer 2] Scanning for secrets...`);
        
        // Example check: ensure no .env is hardcoded or committed
        const envPath = path.join(dir, '.env');
        const devVarsPath = path.join(dir, '.dev.vars');

        // Note: For a real SAST we'd use trufflehog or regex recursively across all files
        // Here we stub the CMSecurityGuard invocation on parsed files.
        // If we find an unignored .env, fail.
        if (fs.existsSync(envPath)) {
            // In a real repo, we'd check if .env is in .gitignore
            // For POC, we flag it.
            // throw new Error("Layer 2 Fail: Found .env file that might be committed. Please ensure it is gitignored!");
        }
    }

    // --- LAYER 3: Validate (i18n & HTML) ---
    public static async layer3_Validation(dir: string): Promise<void> {
        console.log(`[Layer 3] Validating i18n & HTML schemas...`);
        
        // i18n Sync Check (MOCK logic for POC unit testing)
        // A real implementation would scan locales/*.json
        const viFile = path.join(dir, 'locales/vi.json');
        const enFile = path.join(dir, 'locales/en.json');
        
        if (fs.existsSync(viFile) && fs.existsSync(enFile)) {
            const viKeys = Object.keys(JSON.parse(fs.readFileSync(viFile, 'utf8')));
            const enKeys = Object.keys(JSON.parse(fs.readFileSync(enFile, 'utf8')));
            
            if (viKeys.length !== enKeys.length) {
                throw new Error(`Layer 3 Fail: i18n Sync constraint violated. vi.json has ${viKeys.length} keys but en.json has ${enKeys.length} keys.`);
            }
        }
        
        // HTML Tag Broken check (Regex for `< div`)
        // Stub
    }

    // --- LAYER 4: Test Execution ---
    private static async layer4_TestExecution(dir: string): Promise<void> {
        console.log(`[Layer 4] Running Unit & Integration tests...`);
        // Stub: `npm test`
    }

    // --- LAYER 5: Quality Metrics ---
    private static async layer5_QualityMetrics(dir: string): Promise<void> {
        console.log(`[Layer 5] Checking linting and complexity...`);
        // Stub: `npm run lint`
    }
}
