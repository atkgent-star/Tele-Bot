---
description: Kiểm Tra Chất Lượng - QA Agent Mode (Super Orchestrator)
---

# /qa - Quality Assurance Orchestrator

## 🎯 Mục Đích
Lệnh `/qa` mới đóng vai trò **"Tổng Chỉ Huy"**, tự động điều phối các Agent chuyên biệt để thực hiện quy trình kiểm tra toàn diện.

## 📋 Quy Trình "Super QA" (Mới)

Thay vì tự làm mọi thứ, `/qa` sẽ gọi 4 bước sau:

### Bước 1: Requirement Check (Product Owner)
*   👉 **Chạy lệnh**: `/verify-req`
*   **Nhiệm vụ**: Kiểm tra code có đúng với PRD/Requirements không?
*   **Output**: Verification Report.

### Bước 2: Static Analysis (Developer)
*   👉 **Chạy lệnh**: `npm run lint` & `npm run type-check` (nếu có)
*   **Nhiệm vụ**: Bắt lỗi cú pháp, typing, coding style ngay lập tức.
*   **Output**: Lint Report.

### Bước 3: Testing (Tester Agent)
*   👉 **Chạy lệnh**: `/test`
*   **Nhiệm vụ**: Chạy toàn bộ Test Suite (Unit, Integration) theo chuẩn cũ.
*   *Note: Phần "Test Suite" của QA cũ giờ do `/test` đảm nhận.*

### Bước 4: Security Audit (Security Agent)
*   👉 **Chạy lệnh**: `/security --mode quick`
*   **Nhiệm vụ**: Quét lỗ hổng bảo mật và dependencies.
*   *Note: Phần "Security Scan" của QA cũ giờ do `/security` đảm nhận.*

## 📊 Tổng Hợp Báo Cáo (QA Report)

Sau khi 4 bước chạy xong, `/qa` sẽ tổng hợp kết quả cuối cùng:

| Step | Agent | Status | Notes |
|------|-------|--------|-------|
| 1. Req Check | `/verify-req` | ✅ PASS | 10/10 features found |
| 2. Linting | `npm` | ✅ PASS | 0 errors |
| 3. Testing | `/test` | ❌ FAIL | 2 unit tests failed |
| 4. Security | `/security` | ✅ PASS | No high vulns |

**Kết luận**: 🔴 **REJECTED** (Do lỗi Test tại bước 3).

## 🔧 Cách Sử Dụng

```bash
/qa           # Chạy full pipeline
/qa --quick   # Bỏ qua Security & Integration test
```

## 💡 AI Agent Instructions

1. **Step 1**: Execute `/verify-req`. If output contains "FAIL", mark Step 1 as FAILED.
2. **Step 2**: Execute `npm run lint`. Read stderr/stdout.
3. **Step 3**: Execute `/test`. This workflow handles `npm run test`, coverage, etc.
4. **Step 4**: Execute `/security`.
5. **Final**: Generate markdown table summarizing all 4 steps.

---

### FAQ: Các phần QA cũ đi đâu?

*   **Test Suite (Unit/Integration)** ➡️ Đã chuyển sang workflow `/test`.
*   **Security Scan** ➡️ Đã chuyển sang workflow `/security`.
*   **Complexity/Duplication** ➡️ Nên dùng `/audit` (hoặc chạy định kỳ, không bắt buộc mỗi lần QA).
*   **Performance** ➡️ Nên dùng `/optimize`.

👉 `/qa` bây giờ gọn nhẹ hơn, tập trung vào việc **điều phối** và **ra quyết định** (Merge/Reject) dựa trên kết quả của các Agent con.

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Testing | `cm-quality-gate` | Phase 1 |
| Review | `cm-code-review` | PR |
| Test Gen | `cm-test-gate` | 4 Layers |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- PRs merged without any review
- Review that only checks if tests pass (ignoring other axes)
- "LGTM" without evidence of actual review
- Security-sensitive changes without security-focused review
- Large PRs that are "too big to review properly" (split them)
- Review comments without severity labels
- Accepting "I'll fix it later" — it never happens

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "It works, that's good enough" | Working code that's unreadable or insecure creates debt that compounds. |
| "We'll clean it up later" | Later never comes. The review is the quality gate — use it. |
| "AI-generated code is probably fine" | AI code needs more scrutiny, not less. It's confident and plausible, even when wrong. |
| "The tests pass, so it's good" | Tests don't catch architecture problems, security issues, or readability concerns. |

### ✅ Verification Checklist
- [ ] 5-Axis Review: Correctness + Readability + Architecture + Security + Performance
- [ ] All Critical issues are resolved
- [ ] The verification story is documented (what changed, how it was verified)
