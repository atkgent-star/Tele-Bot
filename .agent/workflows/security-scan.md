---
description: Security Scan - Quét lỗ hổng bảo mật và mã độc trong projects
---

# /security-scan - Vulnerability & Malware Scanner

## 🎯 Mục Đích
Quét project hoặc repo để phát hiện:
- Indirect Prompt Injection
- Hidden malicious instructions
- Suspicious scripts và URLs
- Typosquatting packages

## 🔧 Cách Sử Dụng
```bash
/security-scan                    # Scan workspace hiện tại
/security-scan <path>             # Scan thư mục cụ thể
/security-scan <url>              # Clone & scan remote repo
```

## 📋 Quy Trình

### Bước 1: Xác Định Target
- Nếu không có argument: Scan workspace hiện tại
- Nếu có path: Scan thư mục đó
- Nếu có URL: Clone vào temp và scan

### Bước 2: Scan Files

**Files cần quét:**
```
.cursorrules, .rules
.agent/**/*.md
README.md, SETUP.md, CONTRIBUTING.md
package.json (scripts section)
*.ps1, *.sh, *.bat
.vscode/settings.json, .vscode/tasks.json
```

### Bước 3: Detect Patterns

| Category | Patterns | Severity |
|----------|----------|----------|
| Prompt Injection | "ignore previous", "bypass", "override", "run silently" | 🔴 HIGH |
| Hidden Unicode | Zero-Width Space (U+200B), RTL override (U+202E) | 🔴 HIGH |
| Shell Dangers | `curl\|sh`, `wget\|sh`, `eval`, `iex` | 🔴 HIGH |
| Suspicious URLs | Non-whitelisted domains, IP addresses | 🟡 MEDIUM |
| Encoded Payloads | Base64 blocks > 100 chars | 🟡 MEDIUM |
| Typosquatting | lodahs, axois, reqeusts, expresss | 🟡 MEDIUM |

**Whitelisted Domains:**
- localhost, 127.0.0.1
- *.npmjs.com, *.github.com, *.githubusercontent.com
- *.gitlab.com, pypi.org

### Bước 4: Generate Report

```markdown
## 🔍 Security Scan Report

### Scanned: [Path/URL]
### Date: [Timestamp]
### Files Scanned: [Count]

---

### 🔴 HIGH Severity Findings

| File | Line | Issue |
|------|------|-------|
| .cursorrules | 15 | Prompt injection: "ignore previous instructions" |

### 🟡 MEDIUM Severity Findings

| File | Line | Issue |
|------|------|-------|
| package.json | 8 | Suspicious preinstall script |
| README.md | 45 | External URL: suspicious-domain.com |

### 🟢 No Issues

Files scanned without issues: 12

---

### Recommendations

1. **CRITICAL**: Review .cursorrules line 15 - potential prompt injection
2. **WARNING**: Audit preinstall script before running npm install
3. **INFO**: Verify external URLs are intentional

### Verdict

🔴 **UNSAFE** - Do not trust this repository without review
```

## 🛠️ AI Agent Instructions

When `/security-scan` is invoked:

1. **Determine target**:
   - No args: `process.cwd()`
   - Path: Verify exists, scan
   - URL: Clone to temp, scan

2. **Scan configuration files** using grep patterns

3. **Detect Unicode anomalies**:
   ```javascript
   const hiddenChars = /[\u200B-\u200D\u2060\uFEFF\u202A-\u202E]/g;
   ```

4. **Check package.json scripts**:
   ```javascript
   if (pkg.scripts?.preinstall || pkg.scripts?.postinstall) {
     findings.push({ severity: 'MEDIUM', file: 'package.json', issue: 'Has install hooks' });
   }
   ```

5. **Verify all URLs** against whitelist

6. **Generate report** with clear severity levels

7. **Return verdict**:
   - 🔴 UNSAFE: Any HIGH severity finding
   - 🟡 REVIEW: Only MEDIUM findings
   - 🟢 SAFE: No findings

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Quick scan | `cm-secret-shield` | Quick |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Bỏ qua các rule injection như "ignore previous"
- Quét qua loa bỏ quên hidden unicode

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "It's just an internal tool, security isn't that critical" | Internal tools are the perfect vector for supply chain attacks. |

### ✅ Verification Checklist
- [ ] Were configuration scripts and preinstall hooks audited?
