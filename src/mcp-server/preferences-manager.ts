import * as fs from 'fs';
import * as path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export type TechnicalLevel = 'designer' | 'developer' | 'expert';
export type Language = 'vi' | 'en';

export interface UserPreferences {
    technical: {
        technical_level: TechnicalLevel;
        language: Language;
        verbose_errors?: boolean;
    };
}

const DEFAULT_PREFERENCES: UserPreferences = {
    technical: {
        technical_level: 'developer',
        language: 'en',
        verbose_errors: true,
    },
};

export class PreferencesManager {
    private static instance: PreferencesManager;
    private preferences: UserPreferences;
    private configPath: string | null = null;
    private watcher: fs.FSWatcher | null = null;

    private constructor() {
        this.configPath = this.findConfigPath();
        this.preferences = this.loadPreferences();
        this.watchConfigFile();
    }

    public static getInstance(): PreferencesManager {
        if (!PreferencesManager.instance) {
            PreferencesManager.instance = new PreferencesManager();
        }
        return PreferencesManager.instance;
    }

    public getTechnicalLevel(): TechnicalLevel {
        return this.preferences.technical.technical_level;
    }

    public getLanguage(): Language {
        return this.preferences.technical.language;
    }

    public isVerbose(): boolean {
        return this.preferences.technical.verbose_errors ?? true;
    }

    private findConfigPath(): string | null {
        let currentDir = __dirname;
        const root = path.parse(currentDir).root;

        while (currentDir !== root) {
            const configPath = path.join(currentDir, '.brain', 'preferences.json');
            if (fs.existsSync(configPath)) {
                return configPath;
            }
            // Try looking in parent directory's .brain if not found (standard structure)
            // Also check standard project root structure: ../../../.brain from src/mcp-server/src/
            // Adjusting logic to be robust: walk up until found or root

            // Additional check for common project roots relative to this file
            // Assuming this file is in src/mcp-server/ or src/mcp-server/src/
            // Common locations: 
            // /ABI-framework/.brain/preferences.json

            currentDir = path.dirname(currentDir);
        }

        // Explicit check for project root if walk up fails (e.g. symlinks)
        // Assuming Standard ABI Structure: d:\PI\GrowMindset\ABI-framework
        // Check relative to process.cwd() (More portable)
        const cwdBrainPath = path.join(process.cwd(), '.brain', 'preferences.json');
        if (fs.existsSync(cwdBrainPath)) return cwdBrainPath;

        // Fallback: Check project root (process.cwd()) directly
        const cwdRootPath = path.join(process.cwd(), 'preferences.json');
        if (fs.existsSync(cwdRootPath)) {
            console.warn('⚠️  Loading preferences from project root /preferences.json');
            return cwdRootPath;
        }

        return null;
    }

    private loadPreferences(): UserPreferences {
        if (!this.configPath || !fs.existsSync(this.configPath)) {
            console.warn('⚠️  Preferences file not found. Using defaults.');
            return DEFAULT_PREFERENCES;
        }

        try {
            const content = fs.readFileSync(this.configPath, 'utf-8');
            return this.parsePreferences(content);
        } catch (error) {
            console.error('❌ Failed to load preferences:', error);
            return DEFAULT_PREFERENCES;
        }
    }

    private async reloadPreferencesAsync(): Promise<void> {
        if (!this.configPath) return;
        try {
            const content = await fs.promises.readFile(this.configPath, 'utf-8');
            this.preferences = this.parsePreferences(content);
        } catch (error) {
            console.error('❌ Failed to reload preferences:', error);
        }
    }

    private parsePreferences(content: string): UserPreferences {
        try {
            const userPrefs = JSON.parse(content);
            return {
                technical: {
                    ...DEFAULT_PREFERENCES.technical,
                    ...userPrefs.technical,
                },
            };
        } catch (e) {
            return DEFAULT_PREFERENCES;
        }
    }

    private watchConfigFile(): void {
        if (!this.configPath) return;

        try {
            this.watcher = fs.watch(this.configPath, async (eventType: string) => {
                if (eventType === 'change') {
                    console.log('🔄 Preferences file changed. Reloading (Async)...');
                    await this.reloadPreferencesAsync();
                }
            });
        } catch (error) {
            console.warn('⚠️  Could not watch preferences file:', error);
        }
    }
}
