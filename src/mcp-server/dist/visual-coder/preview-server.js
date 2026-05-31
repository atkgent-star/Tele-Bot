/**
 * Preview Server - Vite-based dev server for live preview
 *
 * Provides hot reload for generated components with <500ms latency
 */
import { createServer } from 'vite';
import react from '@vitejs/plugin-react';
import chokidar from 'chokidar';
import fs from 'fs/promises';
import path from 'path';
export class PreviewServer {
    server = null;
    watcher = null;
    port;
    projectRoot;
    componentPath;
    constructor(options) {
        this.port = options.port || 5173;
        this.projectRoot = options.projectRoot;
        this.componentPath = options.componentPath;
    }
    /**
     * Start preview server
     */
    async start() {
        console.log('🚀 Starting preview server...');
        try {
            // Create preview project structure
            await this.setupPreviewProject();
            // Create Vite server
            this.server = await createServer({
                root: this.projectRoot,
                server: {
                    port: this.port,
                    open: false,
                    strictPort: true,
                },
                plugins: [react()],
                optimizeDeps: {
                    include: ['react', 'react-dom'],
                },
            });
            await this.server.listen();
            const url = `http://localhost:${this.port}`;
            console.log(`✅ Preview server running at ${url}`);
            console.log(`📁 Watching: ${this.componentPath}`);
            // Start file watcher
            this.watchFiles();
        }
        catch (error) {
            console.error('❌ Failed to start preview server:', error.message);
            throw error;
        }
    }
    /**
     * Watch files for changes and trigger hot reload
     */
    watchFiles() {
        this.watcher = chokidar.watch(this.componentPath, {
            ignoreInitial: true,
            awaitWriteFinish: {
                stabilityThreshold: 100,
                pollInterval: 50,
            },
        });
        this.watcher.on('change', async (filePath) => {
            const startTime = Date.now();
            console.log(`📝 File changed: ${path.basename(filePath)}`);
            try {
                await this.hotReload(filePath);
                const duration = Date.now() - startTime;
                console.log(`⚡ Hot reload complete in ${duration}ms`);
            }
            catch (error) {
                console.error('❌ Hot reload failed:', error.message);
            }
        });
        this.watcher.on('error', (error) => {
            console.error('❌ File watcher error:', error);
        });
    }
    /**
     * Hot reload specific file
     */
    async hotReload(filePath) {
        if (!this.server) {
            throw new Error('Server not running');
        }
        // Invalidate module in Vite's module graph
        const module = await this.server.moduleGraph.getModuleByUrl(filePath);
        if (module) {
            this.server.moduleGraph.invalidateModule(module);
            // Send HMR update to client
            this.server.ws.send({
                type: 'update',
                updates: [
                    {
                        type: 'js-update',
                        path: filePath,
                        acceptedPath: filePath,
                        timestamp: Date.now(),
                    },
                ],
            });
        }
        else {
            // If module not found, do full reload
            this.server.ws.send({
                type: 'full-reload',
                path: '*',
            });
        }
    }
    /**
     * Setup preview project structure
     */
    async setupPreviewProject() {
        const previewDir = this.projectRoot;
        // Create directories
        await fs.mkdir(path.join(previewDir, 'src'), { recursive: true });
        await fs.mkdir(path.join(previewDir, 'public'), { recursive: true });
        // Create index.html
        const indexHtml = this.generateIndexHtml();
        await fs.writeFile(path.join(previewDir, 'index.html'), indexHtml);
        // Create main.tsx
        const mainTsx = this.generateMainTsx();
        await fs.writeFile(path.join(previewDir, 'src', 'main.tsx'), mainTsx);
        // Create package.json if not exists
        const packageJsonPath = path.join(previewDir, 'package.json');
        try {
            await fs.access(packageJsonPath);
        }
        catch {
            const packageJson = this.generatePackageJson();
            await fs.writeFile(packageJsonPath, JSON.stringify(packageJson, null, 2));
        }
        // Create tsconfig.json
        const tsconfigPath = path.join(previewDir, 'tsconfig.json');
        try {
            await fs.access(tsconfigPath);
        }
        catch {
            const tsconfig = this.generateTsConfig();
            await fs.writeFile(tsconfigPath, JSON.stringify(tsconfig, null, 2));
        }
    }
    /**
     * Generate index.html
     */
    generateIndexHtml() {
        return `<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>ABI Preview</title>
    <script src="https://cdn.tailwindcss.com"></script>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>`;
    }
    /**
     * Generate main.tsx
     */
    generateMainTsx() {
        const componentName = path.basename(this.componentPath, path.extname(this.componentPath));
        return `import React from 'react';
import ReactDOM from 'react-dom/client';
import { ${componentName} } from './${componentName}';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <${componentName} />
  </React.StrictMode>
);`;
    }
    /**
     * Generate package.json
     */
    generatePackageJson() {
        return {
            name: 'abi-preview',
            private: true,
            version: '0.0.0',
            type: 'module',
            scripts: {
                dev: 'vite',
                build: 'vite build',
            },
            dependencies: {
                react: '^18.2.0',
                'react-dom': '^18.2.0',
            },
            devDependencies: {
                '@types/react': '^18.2.0',
                '@types/react-dom': '^18.2.0',
                '@vitejs/plugin-react': '^4.2.0',
                typescript: '^5.3.0',
                vite: '^5.0.0',
            },
        };
    }
    /**
     * Generate tsconfig.json
     */
    generateTsConfig() {
        return {
            compilerOptions: {
                target: 'ES2020',
                useDefineForClassFields: true,
                lib: ['ES2020', 'DOM', 'DOM.Iterable'],
                module: 'ESNext',
                skipLibCheck: true,
                moduleResolution: 'bundler',
                allowImportingTsExtensions: true,
                resolveJsonModule: true,
                isolatedModules: true,
                noEmit: true,
                jsx: 'react-jsx',
                strict: true,
                noUnusedLocals: true,
                noUnusedParameters: true,
                noFallthroughCasesInSwitch: true,
            },
            include: ['src'],
        };
    }
    /**
     * Stop server and watcher
     */
    async stop() {
        console.log('🛑 Stopping preview server...');
        if (this.watcher) {
            await this.watcher.close();
            this.watcher = null;
        }
        if (this.server) {
            await this.server.close();
            this.server = null;
        }
        console.log('✅ Preview server stopped');
    }
    /**
     * Get server URL
     */
    getUrl() {
        return `http://localhost:${this.port}`;
    }
    /**
     * Check if server is running
     */
    isRunning() {
        return this.server !== null;
    }
}
