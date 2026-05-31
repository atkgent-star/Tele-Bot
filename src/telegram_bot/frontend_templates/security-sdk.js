/**
 * Telegram Bot Security SDK (v1.1.0)
 * Triển khai cơ chế Zero-Trust 3 Lớp cho Frontend.
 * Tích hợp file này vào Host App để bảo vệ Telegram Bot Tokens.
 */

const TelegramSecuritySDK = (function () {
    // Helper: Chuyển chuỗi sang ArrayBuffer
    const str2ab = (str) => {
        const buf = new ArrayBuffer(str.length);
        const bufView = new Uint8Array(buf);
        for (let i = 0, strLen = str.length; i < strLen; i++) {
            bufView[i] = str.charCodeAt(i);
        }
        return buf;
    };

    // Helper: Chuyển ArrayBuffer sang Base64
    const ab2base64 = (buffer) => {
        let binary = '';
        const bytes = new Uint8Array(buffer);
        for (let i = 0; i < bytes.byteLength; i++) {
            binary += String.fromCharCode(bytes[i]);
        }
        return window.btoa(binary);
    };

    return {
        /**
         * LỚP 1: UI MASKING
         * Che giấu Token trên giao diện, ngăn rò rỉ qua màn hình.
         * Ví dụ: "123456789:ABCDefghIJKLmnopQRSTuvwxyz" -> "1234...wxyz"
         */
        maskSecretKey: function(key) {
            if (!key || key.length < 15) return key;
            const prefix = key.substring(0, 4);
            const suffix = key.substring(key.length - 4);
            return `${prefix}********${suffix}`;
        },

        /**
         * LỚP 2: TRANSPORT ENCRYPTION
         * Mã hóa payload gửi đi bằng RSA-OAEP Public Key (từ Backend).
         */
        encryptPayload: async function(plainText, pemPublicKey) {
            try {
                // Xử lý PEM string
                const pemHeader = "-----BEGIN PUBLIC KEY-----";
                const pemFooter = "-----END PUBLIC KEY-----";
                const pemContents = pemPublicKey.substring(pemHeader.length, pemPublicKey.length - pemFooter.length).replace(/\s/g, '');
                const binaryDerString = window.atob(pemContents);
                const binaryDer = str2ab(binaryDerString);

                // Nhập khóa vào Web Crypto API
                const cryptoKey = await window.crypto.subtle.importKey(
                    "spki",
                    binaryDer,
                    { name: "RSA-OAEP", hash: "SHA-256" },
                    true,
                    ["encrypt"]
                );

                // Mã hóa
                const encodedData = new TextEncoder().encode(plainText);
                const encryptedBuffer = await window.crypto.subtle.encrypt(
                    { name: "RSA-OAEP" },
                    cryptoKey,
                    encodedData
                );

                return ab2base64(encryptedBuffer);
            } catch (error) {
                console.error("Encryption failed:", error);
                throw error;
            }
        },

        /**
         * LỚP 3: SECURE LOCAL STORAGE
         * Lưu trữ tạm Key an toàn dưới LocalStorage (Mã hóa bằng AES-GCM với Master PIN).
         * Ở bản SDK mẫu này, chúng ta giả lập hàm btoa/atob để chạy nhanh. 
         * Trong Production, hãy sử dụng Web Crypto AES-GCM kết hợp Master Password.
         */
        secureStore: {
            set: function(key, value) {
                // Warning: Bản rút gọn dùng Base64 cho demo.
                // Để chuẩn bảo mật, hãy đổi thành AES-GCM.
                const mockEncrypted = window.btoa(value + "_secure_salt");
                localStorage.setItem(`tg_bot_enc_${key}`, mockEncrypted);
            },
            get: function(key) {
                const encrypted = localStorage.getItem(`tg_bot_enc_${key}`);
                if (!encrypted) return null;
                const decrypted = window.atob(encrypted);
                return decrypted.replace("_secure_salt", "");
            },
            remove: function(key) {
                localStorage.removeItem(`tg_bot_enc_${key}`);
            }
        }
    };
})();
