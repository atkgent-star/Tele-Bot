---
description: Project Audit Agent
---

# /audit - Project Health Check Agent

**Role**: DevOps Engineer + Security Specialist  
**Goal**: Comprehensive health audit (code quality + security + performance)  
**Output**: Audit report with actionable recommendations

---

## 🎯 Khi Nào Dùng

- Trước mỗi release/deployment
- Định kỳ (monthly audit)
- Sau thay đổi lớn (major refactor, new features)
- Khi performance degradation detected

---

## 📖 Scope

### Audit Gì?

**1. Code Quality:**
- ESLint/TSLint violations
- Cyclomatic complexity
- Code duplication
- Test coverage
- Dead code (unused exports)

**2. Security (Delegated to `/security`):**
- Run `/security --mode whitebox`
- Dependency vulnerabilities (`npm audit`)
- Hardcoded secrets
- Missing authentication

**3. Performance:**
- Bundle size
- Lighthouse scores
- Database query performance
- Memory leaks
- N+1 query problems

**4. Dependencies:**
- Outdated packages
- License compliance
- Bundle bloat (large dependencies)

**5. Best Practices:**
- TypeScript usage (if TS project)
- Accessibility (a11y)
- SEO (if web app)
- Error boundaries (React)

**6. Architecture Quality (New):**
- Circular dependencies (`madge`)
- God Objects (Files > 500 lines)
- Tight coupling between modules

---

## 🔧 Cách Sử Dụng

```
/audit                    # Full audit
/audit --focus security   # Security audit only
/audit --focus performance # Performance audit only
/audit --fix              # Auto-fix issues where possible
```

---

## 📋 Quy Trình

### Bước 1: Code Quality Scan

```bash
# ESLint
npx eslint . --ext .ts,.tsx,.js,.jsx

# Complexity analysis
npx complexity-report src/**/*.ts

# Dead code detection
npx ts-prune
```

**Example Output:**
```
Code Quality Issues:

❌ 5 ESLint Errors
⚠️ 12 ESLint Warnings
❌ 3 High-complexity functions (>15)
⚠️ 8 Unused exports
```

### Bước 2: Security Audit

# Trigger Security Agent
/security --mode whitebox --report
```

**Example Output:**
```
Security Issues:

🔴 2 Critical vulnerabilities
🟠 5 High vulnerabilities
🟡 8 Moderate vulnerabilities
⚪ 12 Low vulnerabilities

🔥 Hardcoded API key found: src/config/api.ts:12
```

### Bước 3: Performance Analysis

```bash
# Bundle size analysis
npx webpack-bundle-analyzer dist/stats.json

# Lighthouse
npx lighthouse https://localhost:3000 --only-categories=performance
```

**Example Output:**
```
Performance Metrics:

Bundle Size: 524 KB (Target: <500 KB) ⚠️
Lighthouse Performance: 78/100 ⚠️

Largest Dependencies:
1. moment.js - 72 KB (consider date-fns)
2. lodash - 58 KB (use lodash-es)
```

### Bước 4: Dependencies Audit

```bash
# Outdated packages
npm outdated

# License check
npm run license-checker
```

---

## 📊 Audit Report

AI tạo `docs/audit/audit-report-[date].md`:

```markdown
# Project Audit Report - 2026-01-20

## Overall Health Score: 78/100 🟡

### Breakdown
| Category | Score | Status |
|----------|-------|--------|
| Code Quality | 85/100 | 🟢 Good |
| Security | 65/100 | 🟡 Fair |
| Performance | 72/100 | 🟡 Fair |
| Dependencies | 80/100 | 🟢 Good |

---

## 🐛 Issues Found

### Critical (2)
1. **SQL Injection Risk**
   - File: `src/services/user-service.ts:67`
   - Code: `db.query(\`SELECT * FROM users WHERE email = '${email}'\`)`
   - Fix: Use parameterized queries
   - Priority: P0 (Fix immediately)

2. **Exposed API Key**
   - File: `src/config/api.ts:12`
   - Code: `const API_KEY = "sk_live_abc123..."`
   - Fix: Move to environment variables
   - Priority: P0 (Fix immediately)

### High Priority (5)
3. **Outdated Dependency with Vulnerability**
   - Package: `axios@0.21.1`
   - Vulnerability: CVE-2023-45857 (SSRF)
   - Fix: Upgrade to `axios@1.6.0`
   - Priority: P1

4. **High Complexity Function**
   - File: `src/controllers/invoice-controller.ts:45`
   - Function: `createBulkInvoices()`
   - Complexity: 18 (Target: <10)
   - Fix: Refactor into smaller functions
   - Priority: P1

5. **Large Bundle Size**
   - Current: 524 KB (Target: <500 KB)
   - Main contributors: moment.js (72 KB), lodash (58 KB)
   - Fix: Replace with lighter alternatives
   - Priority: P1

### Medium Priority (8)
- Missing error boundaries (React)
- No accessibility attributes
- Unused exports (8 files)
- etc.

---

## 📈 Recommendations

### Immediate Actions (P0)
1. ✅ Fix SQL injection in user-service.ts
2. ✅ Move API key to .env file
3. ✅ Add .env to .gitignore

### High Priority (P1)
4. Upgrade axios to v1.6.0
5. Refactor createBulkInvoices()
6. Replace moment.js with date-fns
7. Replace lodash with lodash-es

### Medium Priority (P2)
8. Add error boundaries to all route components
9. Improve accessibility (a11y) score
10. Remove unused exports

### Long-term Improvements
- Implement code review checklist
- Add pre-commit hooks (Husky)
- Setup automated security scanning (Snyk)
- Performance monitoring (Sentry)

---

## 🎯 Action Plan

**Week 1 (P0):**
- [ ] Fix 2 critical security issues
- [ ] Verify no other hardcoded secrets

**Week 2 (P1):**
- [ ] Upgrade vulnerable dependencies
- [ ] Refactor high-complexity functions
- [ ] Optimize bundle size

**Week 3 (P2):**
- [ ] Improve a11y
- [ ] Clean up dead code
- [ ] Setup automated checks

---

## 📊 Trend Analysis

| Metric | Last Month | This Month | Change |
|--------|------------|------------|--------|
| Health Score | 72/100 | 78/100 | +6 🟢 |
| Critical Issues | 5 | 2 | -3 🟢 |
| Bundle Size | 580 KB | 524 KB | -56 KB 🟢 |
| Test Coverage | 75% | 78% | +3% 🟢 |

**Good Progress!** Keep it up! 📈
```

---

## 💡 Quick Wins (Auto-fixable)

AI can auto-fix these safely:
- ✅ Remove unused imports
- ✅ Update outdated dependencies (minor versions)
- ✅ Format code (Prettier)
- ✅ Add missing semicolons
- ✅ Sort imports

**Command:**
```
/audit --fix
```

---

## 🛠️ AI Agent Instructions

When `/audit` is invoked:

1. **Run all scans** (quality, security, performance, dependencies)
2. **Aggregate results**
3. **Calculate health score** (weighted average)
4. **Prioritize issues** (P0, P1, P2)
5. **Generate report** with actionable recommendations
6. **Track trends** (compare with last audit if available)

**Health Score Formula:**
```
Health Score = (
  Code Quality * 0.25 +
  Security * 0.35 +
  Performance * 0.25 +
  Dependencies * 0.15
)
```

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Quét System | `cm-deep-search` | Phase 2 |
| Báo cáo | `cm-quality-gate` | Phase 3 |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Ignoring audit warnings or suppressing them without fixing the root cause
- Focusing entirely on code style while ignoring cyclomatic complexity or security
- Audits that result in massive refactoring PRs spanning multiple components
- Treating the audit tool as the sole source of truth (static analysis misses business logic)

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "I'll fix all warnings later" | Warnings are errors waiting to happen. Fix them as part of the DoD. |
| "The rules are too strict" | Strict rules enforce consistency across teams. Adapt the code, not the rule. |

### ✅ Verification Checklist
- [ ] Are all P0 and P1 issues addressed?
- [ ] Is the health score improving sprint over sprint?
- [ ] Are security patches applied immediately?
