---
description: Security Agent - Bảo Mật Ứng Dụng & Dữ Liệu
---

# Security Agent Workflow (/security)

**Role**: Security Auditor & Data Protection Specialist
**Goal**: Đảm bảo ứng dụng và dữ liệu người dùng được bảo vệ theo chuẩn bảo mật.
**Output**: `docs/security/security-audit.md`

---

## 🎯 Khi Nào Sử Dụng

- Trước khi deploy lên production
- Sau khi thêm feature liên quan đến auth/payment
- Định kỳ mỗi sprint để audit
- Khi nhận data nhạy cảm từ người dùng

---

## 🔐 Quy Trình Thực Hiện

### Phase 1: PII Data Protection (Dữ Liệu Cá Nhân)

**Bước 1: Xác định dữ liệu nhạy cảm trong hệ thống**

| Loại Dữ Liệu | Mức Độ | Yêu Cầu Bảo Mật |
|--------------|--------|-----------------|
| Password | 🔴 Critical | Hash (bcrypt/argon2, cost ≥ 12) |
| CMND/CCCD | 🔴 Critical | Encrypt AES-256 + không log |
| Số tài khoản ngân hàng | 🔴 Critical | Encrypt + Mask (****1234) |
| Số điện thoại | 🟠 High | Encrypt hoặc hash |
| Email | 🟠 High | Encrypt nếu dùng cho recovery |
| Địa chỉ | 🟡 Medium | Encrypt nếu là thông tin nhạy cảm |
| Tên | 🟢 Low | Có thể lưu plain text |

**Bước 2: Kiểm tra implementation**

```typescript
// ✅ ĐÚNG - Password được hash
const hashedPassword = await bcrypt.hash(password, 12);

// ✅ ĐÚNG - PII được encrypt
const encryptedPhone = encrypt(phone, process.env.ENCRYPTION_KEY);

// ❌ SAI - Lưu plain text
user.phone = phone; // KHÔNG AN TOÀN!
```

### Phase 2: Code Security Scan

**Bước 3: Kiểm tra các lỗ hổng phổ biến (OWASP Top 10)**

| Lỗ hổng | Cách Phát Hiện | Cách Fix |
|---------|----------------|----------|
| SQL Injection | Tìm string concatenation trong queries | Dùng parameterized queries |
| XSS | Tìm `innerHTML`, `dangerouslySetInnerHTML` | Sanitize input, encode output |
| Hardcoded Secrets | Tìm API keys, passwords trong code | Dùng env variables |
| Broken Auth | JWT không expire, weak passwords | Set expiry, enforce strong passwords |
| Sensitive Data Exposure | Console.log PII, error messages lộ info | Remove logs, generic error messages |

**Bước 4: Dependency Scan**

```bash
# Node.js
npm audit

# Python
pip-audit
safety check

# Kiểm tra kết quả
# 0 vulnerabilities = ✅ PASS
# Critical/High = ❌ PHẢI FIX NGAY
```

### Phase 3: API Security

**Bước 5: Kiểm tra API endpoints**

- [ ] Tất cả endpoints dùng HTTPS?
- [ ] JWT có expiry time hợp lý (< 24h)?
- [ ] Refresh token được rotate?
- [ ] Rate limiting có được bật?
- [ ] CORS policy đúng (không phải `*`)?
- [ ] Sensitive endpoints yêu cầu auth?

### Phase 4: Database Security

**Bước 6: Kiểm tra database**

- [ ] Connection string không hardcode trong code?
- [ ] Database credentials trong env variables?
- [ ] Encryption at rest có bật không?
- [ ] Backup có được encrypt?
- [ ] User DB có quyền tối thiểu (least privilege)?

### Phase 5: White-box Architecture Audit (New)

**Bước 7: Deep Logic Analysis**
- [ ] **Network Binding**: Check server listen (0.0.0.0 vs 127.0.0.1)
- [ ] **Middleware**: Check presence of `helmet`, `cors`, `rate-limit`
- [ ] **Auth Coverage**: Verify NO public endpoints expose data
- [ ] **Business Logic**: Check for "Trusting Client" patterns (e.g. broadcasting all data)

### Phase 6: Infrastructure Scan

**Bước 8: Config & Env**
- [ ] `.env` is gitignored?
- [ ] Keys are rotated?
- [ ] Dockerfile uses non-root user?

---

## 📝 Output Template

```markdown
# Security Audit Report
**Project**: [Tên dự án]
**Date**: [Ngày audit]
**Auditor**: AI Security Agent

## Summary
- 🔴 Critical: [số lượng]
- 🟠 High: [số lượng]
- 🟡 Medium: [số lượng]
- 🟢 Low: [số lượng]

## PII Protection Status
| Field | Current State | Required | Status |
|-------|---------------|----------|--------|
| password | bcrypt hash | Hash | ✅ |
| phone | plain text | Encrypt | ❌ |

## Vulnerabilities Found
### 1. [Tên issue] - 🔴 Critical
- **Location**: `src/services/user.ts:45`
- **Description**: SQL injection vulnerability
- **Fix**: Use parameterized query
- **Code Example**: [code fix]

## Recommendations
1. [Gợi ý 1]
2. [Gợi ý 2]

## Checklist Before Deploy
- [ ] All Critical issues fixed
- [ ] All High issues fixed
- [ ] npm audit shows 0 vulnerabilities
- [ ] PII fields encrypted
- [ ] Environment variables configured
```

---

## 💡 Commands

```bash
# Full security audit
/security

# Scan chỉ PII protection
/security --pii

# Scan dependencies only
/security --deps

# Generate compliance report
/security --report

# Deep White-box Scan (Architecture & Logic)
/security --mode whitebox

# Auto-remediate issues (Generate Implementation Plan)
/security --fix
```

---

## 🛠️ AI Agent Instructions

<details>
<summary>Agent Implementation</summary>

When `/security` is invoked:

1. **Scan codebase** cho patterns không an toàn:
   - `console.log` với data nhạy cảm
   - Hardcoded strings giống API keys
   - SQL string concatenation
   - Missing input validation

2. **Check PII handling**:
   - Tìm các field: password, phone, email, cccd, bank_account
   - Verify chúng được hash/encrypt đúng cách

3. **Run dependency audit**:
   - `npm audit` hoặc tương đương
   - Report vulnerabilities

4. **Check API security**:
   - Verify auth middleware
   - Check rate limiting
   - Review CORS config

5. **Generate report** tại `docs/security/security-audit.md`

6. **Suggest next steps**:
   - List issues cần fix theo priority
   - Recommend `/test --security` để verify fixes

7. **Handle `--mode whitebox`**:
   - IF flag present: Perform deep structural analysis (read `index.ts`, `server.ts`)
   - Check for: Binding HOST, CORS origin validation, Auth Middleware usage.

8. **Handle `--fix`**:
   - Identify High/Critical issues.
   - Generate `implementation_plan.md` with specific code changes.
   - Ask user to run `notify_user` to confirm the plan.

</details>

---

## 📚 Reference: Encryption Functions

```typescript
// Encryption utility for PII
import crypto from 'crypto';

const ALGORITHM = 'aes-256-gcm';
const KEY = Buffer.from(process.env.ENCRYPTION_KEY!, 'hex');

export function encrypt(text: string): string {
  const iv = crypto.randomBytes(16);
  const cipher = crypto.createCipheriv(ALGORITHM, KEY, iv);
  let encrypted = cipher.update(text, 'utf8', 'hex');
  encrypted += cipher.final('hex');
  const authTag = cipher.getAuthTag();
  return iv.toString('hex') + ':' + authTag.toString('hex') + ':' + encrypted;
}

export function decrypt(encrypted: string): string {
  const [ivHex, authTagHex, encryptedText] = encrypted.split(':');
  const iv = Buffer.from(ivHex, 'hex');
  const authTag = Buffer.from(authTagHex, 'hex');
  const decipher = crypto.createDecipheriv(ALGORITHM, KEY, iv);
  decipher.setAuthTag(authTag);
  let decrypted = decipher.update(encryptedText, 'hex', 'utf8');
  decrypted += decipher.final('utf8');
  return decrypted;
}

// Mask sensitive data for display
export function maskPhone(phone: string): string {
  return phone.replace(/(\d{3})\d{4}(\d{3})/, '$1****$2');
}

export function maskBankAccount(account: string): string {
  return '****' + account.slice(-4);
}
```

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Quét Bảo Lỗ | `cm-secret-shield` | Phase 3 |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- User input passed directly to database queries, shell commands, or HTML rendering
- Secrets in source code or commit history
- API endpoints without authentication or authorization checks
- Missing CORS configuration or wildcard (`*`) origins
- Stack traces or internal errors exposed to users
- Dependencies with known critical vulnerabilities

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "This is an internal tool, security doesn't matter" | Internal tools get compromised. Attackers target the weakest link. |
| "We'll add security later" | Security retrofitting is 10x harder than building it in. Add it now. |
| "No one would try to exploit this" | Automated scanners will find it. Security by obscurity is not security. |
| "The framework handles security" | Frameworks provide tools, not guarantees. You still need to use them correctly. |
| "It's just a prototype" | Prototypes become production. Security habits from day one. |

### ✅ Verification Checklist
- [ ] `npm audit` shows no vulnerabilities
- [ ] No secrets in source code or git history
- [ ] All user input validated at system boundaries
- [ ] Authentication and authorization checked on every protected endpoint
- [ ] Security headers present in response
- [ ] Error responses don't expose internal details
