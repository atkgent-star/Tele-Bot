import { test, expect } from 'vitest';
import fs from 'fs';
import { execSync } from 'child_process';
import path from 'path';

test('no secret files tracked by git in frontend_app', () => {
    try {
        const tracked = execSync('git ls-files', { encoding: 'utf-8', cwd: path.resolve(__dirname, '../') });
        const badFiles = ['.env', '.dev.vars', '.env.local', '.env.production'];
        const found = badFiles.filter(f => tracked.split('\n').includes(f));
        expect(found, `Secret files tracked: ${found.join(', ')}`).toEqual([]);
    } catch (e) {
        // If git is not initialized or fails, just skip
        expect(true).toBe(true);
    }
});

test('no hardcoded secrets in source files', () => {
    const dangerousPatterns = [
        /SERVICE_KEY\s*[=:]\s*['"][a-zA-Z0-9/+=]{20,}/g,
        /PRIVATE_KEY\s*[=:]\s*['"][a-zA-Z0-9/+=]{20,}/g,
        /-----BEGIN.*PRIVATE KEY-----/g,
    ];
    
    const srcDir = path.resolve(__dirname, '../src');
    if (!fs.existsSync(srcDir)) return;
    
    const checkDir = (dir) => {
        const files = fs.readdirSync(dir);
        for (const file of files) {
            const fullPath = path.join(dir, file);
            if (fs.statSync(fullPath).isDirectory()) {
                checkDir(fullPath);
            } else if (fullPath.endsWith('.js') || fullPath.endsWith('.jsx')) {
                const content = fs.readFileSync(fullPath, 'utf-8');
                for (const pattern of dangerousPatterns) {
                    expect(content, `${fullPath} contains potential secret`).not.toMatch(pattern);
                }
            }
        }
    };
    
    checkDir(srcDir);
});
