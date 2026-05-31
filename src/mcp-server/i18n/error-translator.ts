import { PreferencesManager } from '../preferences-manager.js';

interface ErrorTranslation {
    pattern: RegExp;
    designer: string;
    developer: string;
    fix?: string;
}

const ERROR_TRANSLATIONS_VI: Record<string, ErrorTranslation> = {
    ECONNREFUSED: {
        pattern: /ECONNREFUSED.*:(\d+)/,
        designer: "🔌 Không kết nối được! Figma Plugin chưa mở.",
        developer: "WebSocket connection refused on port {port}. Start MCP server with `npm run dev`.",
        fix: "Mở Figma và chạy plugin."
    },
    FIGMA_AUTH_FAILED: {
        pattern: /401|Unauthorized/,
        designer: "🔐 Figma chưa cho phép truy cập.",
        developer: "Figma API authentication failed (401). Check plugin manifest permissions.",
        fix: "Vào Figma Settings và cấp quyền cho plugin."
    },
    TIMEOUT: {
        pattern: /ETIMEDOUT|timed out/,
        designer: "⌛ Hết thời gian chờ.",
        developer: "Connection timed out.",
        fix: "Kiểm tra kết nối mạng."
    },
    NODE_NOT_FOUND: {
        pattern: /Node not found|Cannot find node/,
        designer: "🔍 Không tìm thấy thành phần này trong Figma.",
        developer: "Figma node not found by ID.",
        fix: "Chọn lại frame trong Figma và thử lại."
    },
    FILE_WRITE_ERROR: {
        pattern: /EACCES|EPERM|permission denied/,
        designer: "🚫 Không thể lưu file. Thiếu quyền truy cập.",
        developer: "File system permission denied.",
        fix: "Kiểm tra quyền ghi thư mục src/."
    },
    PORT_IN_USE: {
        pattern: /EADDRINUSE/,
        designer: "⚠️ Cổng kết nối đang bận.",
        developer: "Port is already in use.",
        fix: "Tắt server cũ hoặc đổi cổng trong config."
    },
    NETWORK_UNREACHABLE: {
        pattern: /ENETUNREACH/,
        designer: "🌐 Không có mạng.",
        developer: "Network unreachable.",
        fix: "Kiểm tra wifi/internet."
    },
    JSON_PARSE_ERROR: {
        pattern: /Unexpected token|JSON/,
        designer: "📄 Dữ liệu từ Figma bị lỗi.",
        developer: "JSON parse error from Figma payload.",
        fix: "Gửi lại request từ plugin."
    }
};

const ERROR_TRANSLATIONS_EN: Record<string, ErrorTranslation> = {
    ECONNREFUSED: {
        pattern: /ECONNREFUSED.*:(\d+)/,
        designer: "🔌 Connection failed! Figma Plugin not open.",
        developer: "WebSocket connection refused on port {port}. Start MCP server with `npm run dev`."
    },
    FIGMA_AUTH_FAILED: {
        pattern: /401|Unauthorized/,
        designer: "🔐 Figma access denied.",
        developer: "Figma API authentication failed (401)."
    }
};

export function translateError(error: any): string {
    const prefs = PreferencesManager.getInstance();
    const level = prefs.getTechnicalLevel();
    const lang = prefs.getLanguage();

    const errorMessage = error instanceof Error ? error.message : String(error);

    // Select dictionary
    const dictionary = lang === 'vi' ? ERROR_TRANSLATIONS_VI : ERROR_TRANSLATIONS_EN;

    for (const key in dictionary) {
        const translation = dictionary[key];
        const match = errorMessage.match(translation.pattern);

        if (match) {
            let message = level === 'designer' ? translation.designer : translation.developer;
            const fix = translation.fix;

            // Substitute placeholders
            if (match[1]) {
                message = message.replace('{port}', match[1]);
            }

            // Add fix instruction for designer
            if (level === 'designer' && fix) {
                message = `${message} → ${fix}`;
            }

            return message;
        }
    }

    // Fallback
    return errorMessage;
}
