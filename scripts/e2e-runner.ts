#!/usr/bin/env node
/**
 * ABI Framework - E2E Test Runner
 * Chạy Markdown test cases qua Playwright, lưu evidence vào tests/reports/
 * Tích hợp tự động quản lý server lifecycle.
 */
import { chromium, Page } from 'playwright';
import * as fs from 'fs';
import * as path from 'path';
import { spawn, ChildProcess } from 'child_process';
import * as net from 'net';

// =====================================================
// TYPES
// =====================================================
interface TestStep {
    index: number;
    raw: string;
}

interface TestCase {
    id: string;
    name: string;
    steps: TestStep[];
}

interface TestFile {
    title: string;
    baseUrl: string;
    version: string;
    cases: TestCase[];
}

interface StepResult {
    step: string;
    status: 'pass' | 'fail' | 'skip';
    error?: string;
}

interface CaseResult {
    id: string;
    name: string;
    status: 'pass' | 'fail';
    screenshotPath: string;
    steps: StepResult[];
    duration: number;
}

interface RunReport {
    file: string;
    date: string;
    version: string;
    total: number;
    passed: number;
    failed: number;
    cases: CaseResult[];
    reportPath: string;
}

// =====================================================
// UTILS: PORT WAITER
// =====================================================
async function waitForPort(port: number, timeoutMs: number = 30000): Promise<boolean> {
    const startTime = Date.now();
    while (Date.now() - startTime < timeoutMs) {
        try {
            await new Promise<void>((resolve, reject) => {
                const socket = net.connect(port, 'localhost', () => {
                    socket.end();
                    resolve();
                });
                socket.on('error', reject);
                socket.setTimeout(1000);
            });
            return true;
        } catch {
            await new Promise(r => setTimeout(r, 500));
        }
    }
    return false;
}

// =====================================================
// MARKDOWN PARSER
// =====================================================
function parseMarkdownTest(filePath: string): TestFile {
    const content = fs.readFileSync(filePath, 'utf-8');
    const lines = content.split('\n');

    let title = '';
    let baseUrl = '';
    let version = '1.0.0';
    const cases: TestCase[] = [];
    let currentCase: TestCase | null = null;

    for (const line of lines) {
        const trimmed = line.trim();

        // # Title
        if (trimmed.startsWith('# ')) {
            title = trimmed.substring(2).trim();
        }
        // META: BASE_URL, VERSION
        else if (trimmed.startsWith('BASE_URL:')) {
            baseUrl = trimmed.split(':', 2)[1].trim();
        } else if (trimmed.startsWith('VERSION:')) {
            version = trimmed.split(':', 2)[1].trim();
        }
        // ## TC-XXX: Test Case Name
        else if (trimmed.startsWith('## TC-')) {
            if (currentCase) cases.push(currentCase);
            const match = trimmed.match(/^## (TC-\d+):\s*(.+)/);
            if (match) {
                currentCase = { id: match[1], name: match[2], steps: [] };
            }
        }
        // Numbered steps: 1. Navigate to...
        else if (currentCase && /^\d+\.\s/.test(trimmed)) {
            const stepText = trimmed.replace(/^\d+\.\s/, '').trim();
            currentCase.steps.push({ index: currentCase.steps.length + 1, raw: stepText });
        }
    }

    if (currentCase) cases.push(currentCase);
    return { title, baseUrl, version, cases };
}

// =====================================================
// STEP EXECUTOR (Natural Language → Playwright)
// =====================================================
async function executeStep(page: Page, step: string, baseUrl: string): Promise<void> {
    const s = step.toLowerCase();

    // Navigate to /path
    const navMatch = step.match(/navigate to (.+)/i);
    if (navMatch) {
        const target = navMatch[1].trim();
        const url = target.startsWith('http') ? target : baseUrl + target;
        await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 15000 });
        return;
    }

    // Click the "X" button/link/element
    const clickMatch = step.match(/click(?:\s+the)?\s+"([^"]+)"/i);
    if (clickMatch) {
        const label = clickMatch[1];
        try {
            await page.getByRole('button', { name: label }).click({ timeout: 5000 });
        } catch {
            try {
                await page.getByRole('link', { name: label }).click({ timeout: 5000 });
            } catch {
                await page.getByText(label).first().click({ timeout: 5000 });
            }
        }
        return;
    }

    // Type "val" in the X field/input
    const typeMatch = step.match(/type "([^"]+)" in (?:the\s+)?"?(.+?)"?\s+(?:field|input|textarea)/i);
    if (typeMatch) {
        const value = typeMatch[1];
        const fieldName = typeMatch[2].trim();
        try {
            await page.getByLabel(new RegExp(fieldName, 'i')).fill(value);
        } catch {
            await page.getByPlaceholder(new RegExp(fieldName, 'i')).fill(value);
        }
        return;
    }

    // Verify that "X" is visible
    const verifyTextMatch = step.match(/verify that (?:the\s+)?(?:text\s+)?"([^"]+)" is visible/i);
    if (verifyTextMatch) {
        const { expect } = await import('@playwright/test');
        await expect(page.getByText(verifyTextMatch[1]).first()).toBeVisible({ timeout: 8000 });
        return;
    }

    // Verify that URL contains "/x"
    const verifyUrlMatch = step.match(/verify that url contains "([^"]+)"/i);
    if (verifyUrlMatch) {
        if (!page.url().includes(verifyUrlMatch[1])) {
            throw new Error(`URL "${page.url()}" does not contain "${verifyUrlMatch[1]}"`);
        }
        return;
    }

    // Wait X seconds
    const waitMatch = step.match(/wait (\d+) seconds?/i);
    if (waitMatch) {
        await page.waitForTimeout(parseInt(waitMatch[1]) * 1000);
        return;
    }

    // Fallback: warn but don't fail
    console.warn(`[WARN] Unrecognized step: "${step}" — skipping`);
}

// =====================================================
// REPORT GENERATOR
// =====================================================
function generateMarkdownReport(report: RunReport): string {
    const lines = [
        `# E2E Test Report`,
        `**Date**: ${report.date}`,
        `**Version**: ${report.version}`,
        `**File**: ${report.file}`,
        ``,
        `## Summary`,
        `| Total | Pass | Fail |`,
        `|-------|------|------|`,
        `| ${report.total} | ${report.passed} ✅ | ${report.failed} ❌ |`,
        ``,
    ];

    for (const tc of report.cases) {
        const icon = tc.status === 'pass' ? '✅ PASS' : '❌ FAIL';
        lines.push(`## ${tc.id}: ${tc.name} — ${icon}`);
        lines.push(`**Duration**: ${tc.duration}ms`);
        lines.push(`**Screenshot**: [View](${path.basename(tc.screenshotPath)})`);

        const failedStep = tc.steps.find(s => s.status === 'fail');
        if (failedStep) {
            lines.push(`**Failed at**: ${failedStep.step}`);
            lines.push(`**Error**: \`${failedStep.error}\``);
        }
        lines.push('');
    }

    return lines.join('\n');
}

// =====================================================
// MAIN RUNNER
// =====================================================
async function runE2ETests(markdownFile: string, urlOverride?: string): Promise<RunReport> {
    const testFile = parseMarkdownTest(markdownFile);
    const baseUrl = urlOverride || testFile.baseUrl;

    if (!baseUrl) {
        throw new Error(`[ERROR] No BASE_URL found in ${markdownFile} and no --url override provided. Please specify one!`);
    }

    // Determine package version
    let pkgVersion = testFile.version;
    try {
        const pkgPath = path.join(process.cwd(), 'package.json');
        if (fs.existsSync(pkgPath)) {
            pkgVersion = JSON.parse(fs.readFileSync(pkgPath, 'utf-8')).version || pkgVersion;
        }
    } catch { }

    // Setup report directory: tests/reports/v{version}/{date}/
    const today = new Date().toISOString().split('T')[0];
    const reportDir = path.join(process.cwd(), 'tests', 'reports', `v${pkgVersion}`, today);
    fs.mkdirSync(reportDir, { recursive: true });

    console.log(`\n🚀 ABI E2E Runner`);
    console.log(`📄 File: ${markdownFile}`);
    console.log(`🌐 Base URL: ${baseUrl}`);
    console.log(`📁 Reports: ${reportDir}\n`);

    const browser = await chromium.launch({ headless: false });
    const context = await browser.newContext({ viewport: { width: 1280, height: 720 } });
    const page = await context.newPage();

    const results: CaseResult[] = [];

    for (const tc of testFile.cases) {
        console.log(`\n▶ Running ${tc.id}: ${tc.name}`);
        const startTime = Date.now();
        const stepResults: StepResult[] = [];
        let caseStatus: 'pass' | 'fail' = 'pass';

        for (const step of tc.steps) {
            try {
                await executeStep(page, step.raw, baseUrl);
                stepResults.push({ step: step.raw, status: 'pass' });
                console.log(`  ✅ ${step.raw}`);
            } catch (err: any) {
                caseStatus = 'fail';
                stepResults.push({ step: step.raw, status: 'fail', error: err.message });
                console.log(`  ❌ ${step.raw}`);
                console.log(`     Error: ${err.message}`);
                break; // Stop at first failure
            }
        }

        // Screenshot
        const screenshotName = `${tc.id}-${tc.name.replace(/\s+/g, '-').slice(0, 30)}-${caseStatus.toUpperCase()}.png`;
        const screenshotPath = path.join(reportDir, screenshotName);
        await page.screenshot({ path: screenshotPath, fullPage: true });

        const duration = Date.now() - startTime;
        results.push({ id: tc.id, name: tc.name, status: caseStatus, screenshotPath, steps: stepResults, duration });

        console.log(`  ${caseStatus === 'pass' ? '✅' : '❌'} ${tc.id} (${duration}ms)`);
    }

    await browser.close();

    const passed = results.filter(r => r.status === 'pass').length;
    const failed = results.filter(r => r.status === 'fail').length;

    const report: RunReport = {
        file: markdownFile,
        date: today,
        version: pkgVersion,
        total: results.length,
        passed,
        failed,
        cases: results,
        reportPath: path.join(reportDir, 'report.md'),
    };

    // Save report
    fs.writeFileSync(report.reportPath, generateMarkdownReport(report), 'utf-8');

    console.log(`\n📊 Results: ${passed}/${report.total} passed`);
    console.log(`📁 Report: ${report.reportPath}`);

    return report;
}

// =====================================================
// CLI ENTRY POINT
// =====================================================
const args = process.argv.slice(2);
const fileArg = args.find((_a, i) => args[i - 1] === '--file');
const dirArg = args.find((_a, i) => args[i - 1] === '--dir');
const urlArg = args.find((_a, i) => args[i - 1] === '--url');
const startCmd = args.find((_a, i) => args[i - 1] === '--start-cmd');
const portArg = args.find((_a, i) => args[i - 1] === '--port');

async function main() {
    let serverProcess: ChildProcess | null = null;

    try {
        if (startCmd && portArg) {
            const port = parseInt(portArg);
            console.log(`\n🛠️  Starting server: "${startCmd}"`);
            
            serverProcess = spawn(startCmd, {
                shell: true,
                stdio: 'inherit',
                detached: false
            });

            console.log(`⏳ Waiting for port ${port} to be ready...`);
            const ready = await waitForPort(port);
            if (!ready) {
                throw new Error(`Server failed to start on port ${port} within timeout.`);
            }
            console.log(`✅ Server is ready!`);
        }

        if (fileArg) {
            await runE2ETests(fileArg, urlArg);
        } else if (dirArg) {
            const files = fs.readdirSync(dirArg).filter(f => f.endsWith('.md'));
            for (const file of files) {
                await runE2ETests(path.join(dirArg, file), urlArg);
            }
        } else {
            console.error('Usage: ts-node e2e-runner.ts [--file <path> | --dir <path>] [--url <base-url>] [--start-cmd <cmd> --port <port>]');
            process.exit(1);
        }
    } finally {
        if (serverProcess) {
            console.log(`\n🛑 Stopping server...`);
            if (process.platform === 'win32') {
                spawn('taskkill', ['/pid', serverProcess.pid!.toString(), '/f', '/t']);
            } else {
                serverProcess.kill();
            }
            console.log(`✅ Server stopped.`);
        }
    }
}

main().catch(err => {
    console.error(`\n💥 Fatal error:`, err);
    process.exit(1);
});
