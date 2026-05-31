---
description: Test Agent - Automated Testing & Security Verification
---

# Test Agent Workflow (/test)

**Role**: QA Automation Engineer & Security Tester
**Goal**: Chạy tests, báo cáo coverage, verify security implementations.
**Output**: Test results + Coverage report + Security verification

---

## 🎯 Khi Nào Sử Dụng

- Sau khi viết code mới
- Trước khi merge PR
- Chạy trong CI/CD pipeline
- Verify security fixes

---

## 🧪 Quy Trình Thực Hiện

### Phase 1: Detect Test Environment

**Bước 1: Xác định test framework**

| Framework | Detect By | Command |
|-----------|-----------|---------|
| Jest | `jest.config.js` | `npm test` |
| Vitest | `vitest.config.ts` | `npm test` |
| Mocha | `mocha` in package.json | `npm test` |
| Pytest | `pytest.ini`, `conftest.py` | `pytest` |

### Phase 2: Run Test Suite

**Bước 2: Chạy tests và thu thập kết quả**

```bash
# Node.js (Jest/Vitest)
npm test -- --coverage --json --outputFile=test-results.json

# Python
pytest --cov=src --cov-report=json
```

**Bước 3: Phân tích coverage**

| Coverage Level | Status | Action |
|----------------|--------|--------|
| > 80% | 🟢 Excellent | Maintain |
| 60-80% | 🟡 Good | Improve critical paths |
| 40-60% | 🟠 Fair | Add more tests |
| < 40% | 🔴 Poor | Prioritize testing |

### Phase 3: Security Testing

**Bước 4: Verify security implementations**

```typescript
// Test: Password phải được hash
describe('User Registration', () => {
  it('should hash password before saving', async () => {
    const user = await createUser({ password: 'Test123!' });
    expect(user.password).not.toBe('Test123!');
    expect(user.password).toMatch(/^\$2[ayb]\$.{56}$/); // bcrypt pattern
  });
});

// Test: PII phải được encrypt
describe('Customer Data', () => {
  it('should encrypt phone number', async () => {
    const customer = await createCustomer({ phone: '0901234567' });
    expect(customer.phone).not.toBe('0901234567');
    expect(customer.phone).toContain(':'); // encrypted format
  });
});

// Test: API phải reject unauthorized requests
describe('Protected Endpoints', () => {
  it('should return 401 without token', async () => {
    const res = await request(app).get('/api/invoices');
    expect(res.status).toBe(401);
  });
});
```

**Bước 5: Security Test Checklist**

- [ ] Passwords are hashed (not plain text)?
- [ ] PII fields are encrypted?
- [ ] SQL injection is prevented?
- [ ] XSS is prevented?
- [ ] Auth endpoints reject invalid tokens?
- [ ] Rate limiting works?
- [ ] Input validation rejects malicious input?

### Phase 4: Gap Analysis

**Bước 6: Xác định tests còn thiếu**

```
Analyzing codebase...

Functions without tests:
├── src/services/invoice.ts
│   ├── calculateTotal() - ❌ No test
│   └── generatePDF() - ❌ No test
├── src/controllers/user.ts
│   └── resetPassword() - ❌ No test

Suggested test cases:
1. calculateTotal() should sum all line items
2. calculateTotal() should apply tax correctly
3. generatePDF() should return valid PDF buffer
4. resetPassword() should invalidate old tokens
```

---

## 📝 Output Template

```markdown
# Test Report
**Project**: [Tên dự án]
**Date**: [Ngày]
**Framework**: Jest/Vitest/Pytest

## Summary
| Metric | Value |
|--------|-------|
| Total Tests | 45 |
| Passed | 43 ✅ |
| Failed | 2 ❌ |
| Coverage | 78.5% |

## Failed Tests
### 1. InvoiceService.calculateTotal
- **Expected**: 1,500,000
- **Received**: 1,400,000
- **Reason**: Tax calculation missing

## Coverage by Module
| Module | Statements | Branches | Functions |
|--------|------------|----------|-----------|
| auth | 95% 🟢 | 88% 🟢 | 100% 🟢 |
| invoices | 65% 🟡 | 50% 🟠 | 70% 🟡 |
| users | 80% 🟢 | 75% 🟡 | 85% 🟢 |

## Security Verification
| Check | Status |
|-------|--------|
| Password Hashing | ✅ Pass |
| PII Encryption | ❌ Fail (phone not encrypted) |
| Auth Rejection | ✅ Pass |
| Input Validation | ✅ Pass |

## Missing Tests (Auto-detected)
1. `invoice.service.ts:calculateTotal()`
2. `user.controller.ts:resetPassword()`

## Recommendations
1. Fix failing tests before merge
2. Add tests for calculateTotal()
3. Encrypt phone field in Customer model
```

---

## 💡 Commands

```bash
# Chạy tất cả tests
/test

# Chạy tests cho module cụ thể
/test --module invoices
/test --file invoice.service.test.ts

# Hiển thị coverage report
/test --coverage

# Chỉ chạy security tests
/test --security

# Phân tích tests còn thiếu
/test --suggest

# Watch mode (chạy lại khi code thay đổi)
/test --watch
```

---

## 🛠️ AI Agent Instructions

<details>
<summary>Agent Implementation</summary>

When `/test` is invoked:

> **[SUPERPOWERS EVIDENCE BEFORE CLAIMS]**: Never claim that tests have passed or code is verified without running the explicit testing commands and outputting the true result. Evidence before assertions always.

1. **Detect test framework** từ config files

2. **Run test suite**:
   ```bash
   npm test -- --coverage
   ```

3. **Parse results**:
   - Total passed/failed
   - Coverage percentage
   - Failed test details

4. **Security verification**:
   - Look for security-related tests
   - Verify password hashing tests exist
   - Check PII encryption tests

5. **Gap analysis**:
   - Find functions without test coverage
   - Suggest test cases

6. **Generate report** với:
   - Summary statistics
   - Failed test details
   - Coverage by module
   - Security verification status
   - Missing test suggestions

7. **Provide actionable next steps**

</details>

---

## 📚 Security Test Templates

```typescript
// Template: Auth Security Tests
describe('Authentication Security', () => {
  describe('Password Handling', () => {
    it('should hash password on registration', async () => {
      const result = await AuthService.register({
        email: 'test@example.com',
        password: 'SecurePass123!'
      });
      expect(result.user.password).not.toBe('SecurePass123!');
    });

    it('should reject weak passwords', async () => {
      await expect(AuthService.register({
        email: 'test@example.com',
        password: '123'
      })).rejects.toThrow('Password too weak');
    });
  });

  describe('Token Security', () => {
    it('should expire token after specified time', async () => {
      const token = await AuthService.generateToken(user, { expiresIn: '1s' });
      await new Promise(r => setTimeout(r, 1500));
      await expect(AuthService.verifyToken(token)).rejects.toThrow('Token expired');
    });
  });
});

// Template: PII Encryption Tests
describe('PII Data Protection', () => {
  it('should encrypt phone number in database', async () => {
    const customer = await CustomerService.create({ phone: '0901234567' });
    const raw = await db.query('SELECT phone FROM customers WHERE id = ?', [customer.id]);
    expect(raw[0].phone).not.toBe('0901234567');
  });

  it('should decrypt phone when accessed via service', async () => {
    const customer = await CustomerService.create({ phone: '0901234567' });
    const retrieved = await CustomerService.findById(customer.id);
    expect(retrieved.phone).toBe('0901234567');
  });
});
```

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| TDD cycle | `cm-tdd` | Iron Law |
| 4-layer tests | `cm-test-gate` | Setup |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Writing code without any corresponding tests
- Tests that pass on the first run (they may not be testing what you think)
- "All tests pass" but no tests were actually run
- Bug fixes without reproduction tests
- Tests that test framework behavior instead of application behavior
- Test names that don't describe the expected behavior
- Skipping tests to make the suite pass

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "I'll write tests after the code works" | You won't. And tests written after the fact test implementation, not behavior. |
| "This is too simple to test" | Simple code gets complicated. The test documents the expected behavior. |
| "Tests slow me down" | Tests slow you down now. They speed you up every time you change the code later. |
| "I tested it manually" | Manual testing doesn't persist. Tomorrow's change might break it with no way to know. |
| "The code is self-explanatory" | Tests ARE the specification. They document what the code should do, not what it does. |
| "It's just a prototype" | Prototypes become production code. Tests from day one prevent the "test debt" crisis. |

### ✅ Verification Checklist
- [ ] Every new behavior has a corresponding test
- [ ] All tests pass: `npm test`
- [ ] Bug fixes include a reproduction test that failed before the fix
- [ ] Test names describe the behavior being verified
- [ ] No tests were skipped or disabled
- [ ] Coverage hasn't decreased (if tracked)
