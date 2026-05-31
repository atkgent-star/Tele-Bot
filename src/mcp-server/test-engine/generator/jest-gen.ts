import fs from "fs";
import path from "path";
import { getPathConfig } from "../../config/paths.js";

interface TestGenerationOptions {
    sourcePath: string;
    className?: string; // If targeting a specific class
}

export class TestGenerator {
    /**
     * Generates a Jest test file skeleton for a given source file.
     */
    public generateSkeleton(options: TestGenerationOptions): string {
        const { sourcePath } = options;
        const fileName = path.basename(sourcePath, path.extname(sourcePath));
        const className = options.className || this.guessClassName(fileName);

        // Basic Template
        return `
import { ${className} } from '../src/${this.getRelativeImportPath(sourcePath)}';

describe('${className}', () => {
  let instance: ${className};

  beforeEach(() => {
    // TODO: Initialize instance
    // instance = new ${className}();
  });

  afterEach(() => {
    jest.clearAllMocks();
  });

  it('should be defined', () => {
    expect(instance).toBeDefined();
  });

  // TODO: Add methods to test
  // it('should perform action', async () => {
  //   const result = await instance.method();
  //   expect(result).toBe(true);
  // });
});
    `.trim();
    }

    /**
     * Saves the generated test to the temp folder (Agent will move it later)
     */
    public saveToTemp(content: string, originalFileName: string): string {
        const config = getPathConfig();
        const testFileName = `${originalFileName.replace(/\.ts$/, "")}.test.ts`;
        const outputPath = path.join(config.testGenDir, testFileName);

        // Ensure dir exists
        if (!fs.existsSync(config.testGenDir)) {
            fs.mkdirSync(config.testGenDir, { recursive: true });
        }

        fs.writeFileSync(outputPath, content);
        return outputPath;
    }

    private guessClassName(fileName: string): string {
        // cookie-parser -> CookieParser
        return fileName
            .split(/[-_]/)
            .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
            .join("");
    }

    private getRelativeImportPath(sourcePath: string): string {
        // Simplified relative path logic
        // In a real scenario, this would calculate path relative to the test file location
        return path.relative(process.cwd(), sourcePath).replace(/\\/g, "/").replace(/\.ts$/, "");
    }
}
