---
description: Agentic Test Agent - Tự động sinh và sửa test case (Unit + E2E)
---

# /autotest - AI Automated Testing

## 🎯 Mục Đích
Sử dụng AI Agent để ** tự động sinh test case** (Unit/Integration) và **tự động sửa lỗi** khi test fail.
Được thiết kế để chạy song song với workflow `/test` (QA Standard).

## 📖 Diễn Giải
Nếu `/test` là **Giám ngục** (kiểm tra khắt khe), thì `/autotest` là **Thợ xây** (sinh code test giúp bạn).

Nó sử dụng `src/mcp-server/test-engine` để:
1.  Phân tích code logic của bạn (`jest-gen.ts`).
2.  Sinh file test đầy đủ (`.test.ts`).
3.  Cung cấp mock data chuẩn (`fixtures`).

## 🔧 Cách Sử Dụng

```bash
/autotest --gen <file>     # Sinh test cho file cụ thể
/autotest --fix <test>     # Sửa file test đang fail
/autotest --dry-run <file> # Xem trước test code, không lưu
```

**Ví dụ**:
```bash
/autotest --gen src/services/user-service.ts
/autotest --fix src/services/user-service.test.ts
```

## 📋 Quy Trình (Internal)

## 📋 Quy Trình (Internal)

### 1. Generation Phase (`--gen`)
Agent sẽ:
1.  Đọc file source (`user-service.ts`).
2.  Gọi tool `TestGenerator.generateSkeleton()`.
3.  Điền logic vào skeleton dựa trên nội dung hàm.
4.  Lưu Unit Test vào `tests/unit/<filename>.test.ts`.
5.  **Tự động sinh luôn E2E Markdown** vào `tests/e2e/specs/<feature>.md`.
6.  Hỏi user: "Chạy `/e2e-run` để test UI luôn không?"

### 2. Remediate Phase (`--fix`)
Agent sẽ:
1.  Chạy `npm test <file>`.
2.  Đọc lỗi từ output.
3.  Phân tích logic sai (do code sai hay test sai).
4.  Sửa code trực tiếp.


## 🛠️ AI Agent Instructions

<details>
<summary>Agent Implementation</summary>

When `/autotest` is invoked:

1.  **Check Arguments**:
    *   If `--gen <file>`:
        *   Validate file exists.
        *   Read file content.
        *   **Context**: Import `TestGenerator` (`src/mcp-server/test-engine/generator/jest-gen.ts`).
        *   **Action A (Unit Test)**: Run `generator.generateSkeleton()`.
        *   **Enhance**: Use LLM to fill "TODO" logic in skeleton based on source code.
        *   **Save**: Write to `tests/unit/<filename>.test.ts`.
        *   **Action B (E2E Markdown - AUTO)**: Based on the same source file, generate E2E scenarios.
            *   Identify user-facing actions (API endpoints, form interactions, page navigations).
            *   **Extract Port**: Look for the actual dev port used by checking `package.json` scripts, `.env` file, or `vite.config.ts` (so we do not guess ports like 3000 or 5173).
            *   Write to `tests/e2e/specs/<feature>.md` using this format:

```markdown
# E2E Test: [Feature Name]
BASE_URL: http://localhost:[DETECTED_PORT]
VERSION: 1.0.0

## TC-001: [Happy path scenario]
1. Navigate to /path
2. Click the "X" button
3. Type "value" in the Y field
4. Verify that "Success" is visible

## TC-002: [Error scenario]
1. Navigate to /path
2. Click the "Submit" button without filling fields
3. Verify that "Required field" error is visible
```

        *   **Notify**: "✅ Unit test đã sinh. ✅ E2E test đã sinh. Chạy `/e2e-run` để test UI trên browser không?"

    *   If `--fix <file>`:
        *   **Context**: Import `JestRunner` (`src/mcp-server/test-engine/runner/jest-runner.ts`).
        *   **Action**: Run `runner.run(file)`.
        *   **Analyze**: Look at `failedTests` and `output`.
        *   **Refactor**: Modify test file to fix logic errors.

    *   If `--dry-run`:
        *   Just output code block to chat.

2.  **Usage of Fixtures**:
    *   Creating test data? Use `FixtureFactory.create('Template', overriddenData)`.

</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Sinh test | `cm-tdd` ⚡BẮT BUỘC | Pattern |
| Setup | `cm-test-gate` | Layer 1-4 |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Viết test để "pass" thay vì để "kiểm chứng behavior"
- Bỏ qua các edge cases hoặc error states (chỉ viết happy path)
- Test logic quá phức tạp dẫn đến "test cho test"

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "This logic is too simple to test" | Simple logic still regresses when others touch it. Test it. |

### ✅ Verification Checklist
- [ ] Do the generated tests cover failure modes?
- [ ] Can the tests be run independently?
