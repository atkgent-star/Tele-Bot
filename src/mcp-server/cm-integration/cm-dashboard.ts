import { Router } from 'express';
import { CMUIPreview } from './cm-ui-preview';
import { CMDesignSystem } from './cm-design-system';

/**
 * Controller for CM Dashboard
 * Provides API endpoints for the HTML UI and triggers for ABI commands
 */
export const cmDashboardRouter = Router();

// In-memory state mock for the UI
const systemState = {
    activeAgents: 3,
    activeTasks: ['Implement Auth', 'Design Pricing UI'],
    recentDeploys: 0,
    health: 'green',
    lastSync: Date.now(),
    uiPreviewState: 'idle' // 'idle', 'generating', 'waiting-for-approval'
};

cmDashboardRouter.get('/status', (req, res) => {
    res.json({
        success: true,
        data: {
            ...systemState,
            serverUpTime: process.uptime(),
            uptimeFormatted: `${Math.floor(process.uptime() / 60)} minutes`
        }
    });
});

cmDashboardRouter.post('/ui-preview', async (req, res) => {
    try {
        const { targetDir, prompt } = req.body;
        if (!targetDir || !prompt) {
            return res.status(400).json({ error: 'targetDir and prompt are required' });
        }

        systemState.uiPreviewState = 'generating';
        
        // Ensure tokens exist
        const designPath = await CMDesignSystem.generateDesignTokens(targetDir, 'shadcn');
        
        // Generate Preview
        const previewUrl = await CMUIPreview.generatePreview(designPath, prompt);
        
        systemState.uiPreviewState = 'waiting-for-approval';
        
        res.json({
            success: true,
            previewUrl,
            designMdPath: designPath,
            message: "Please review the UI link. Confirm to proceed to code generation, or skip."
        });
    } catch (error: any) {
        systemState.uiPreviewState = 'idle';
        res.status(500).json({ error: error.message });
    }
});

/**
 * Triggered by the command line: `/abi cm:dashboard`
 * Simply logs out instructions or triggers a browser subagent/open command in a real env.
 */
export function runDashboard(): { status: string, messages: string[] } {
    console.log(`[CM-Dashboard] Launching Mission Control UI...`);
    return {
        status: 'success',
        messages: [
            'Mission Control Dashboard launched!',
            'Visit: http://localhost:3005/api/cm-dashboard/status (API demo)'
        ]
    };
}
