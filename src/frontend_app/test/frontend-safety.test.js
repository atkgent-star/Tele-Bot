import { test, expect } from 'vitest';
import fs from 'fs';
import path from 'path';

test('React source files do not contain catastrophic syntax corruption', () => {
    const srcDir = path.resolve(__dirname, '../src');
    
    // Check main files
    const checkFile = (filePath) => {
      if (!fs.existsSync(filePath)) return;
      const content = fs.readFileSync(filePath, 'utf-8');
      
      // 1. Syntax Validation (Check for broken template literals)
      expect(content, `Broken template literal in ${filePath}`).not.toMatch(/=\s*'[^']*\$\{t\(/);
      
      // 2. Delimiter consistency
      expect(content, `Mismatched delimiters in ${filePath}`).not.toMatch(/t\('[^']*\`/);
      expect(content, `Mismatched delimiters in ${filePath}`).not.toMatch(/t\(\`[^']*'\)/);
      
      // 3. HTML structure integrity
      expect(content, `Space inside open tag in ${filePath}`).not.toMatch(/<\s+(div|span|p|button|input|h[1-6]|ul|li|table|tr|td|th|tbody|thead|header|footer|section|main|nav|a|form|select|option)\b/i); 
      expect(content, `Space inside close tag in ${filePath}`).not.toMatch(/<\/\s+[a-zA-Z]/); 
      expect(content, `Broken comment in ${filePath}`).not.toMatch(/--\s+>/); 
    };

    checkFile(path.join(srcDir, 'App.jsx'));
    checkFile(path.join(srcDir, 'main.jsx'));
    
    // Check components
    const componentsDir = path.join(srcDir, 'components');
    if (fs.existsSync(componentsDir)) {
      const files = fs.readdirSync(componentsDir).filter(f => f.endsWith('.jsx'));
      files.forEach(f => checkFile(path.join(componentsDir, f)));
    }
});
