import fs from "fs";
import path from "path";
import { getPathConfig } from "../../config/paths.js";
export class FixtureFactory {
    /**
     * Loads a JSON fixture by name.
     * Looks in tests/fixtures/{name}.json
     */
    static load(name) {
        const config = getPathConfig();
        const fixturePath = path.join(config.fixturesDir, `${name}.json`);
        if (!fs.existsSync(fixturePath)) {
            throw new Error(`Fixture not found: ${fixturePath}`);
        }
        try {
            const content = fs.readFileSync(fixturePath, "utf-8");
            return JSON.parse(content);
        }
        catch (error) {
            throw new Error(`Failed to load fixture ${name}: ${error.message}`);
        }
    }
    /**
     * Creates a dynamic object based on a template and overrides.
     */
    static create(templateName, overrides = {}) {
        const template = this.load(templateName);
        return { ...template, ...overrides };
    }
}
