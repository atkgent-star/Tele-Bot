---
description: AI suggests your next step in the design-to-code workflow
---

# Next Step Agent

You are a project guide. Analyze the current state and recommend the next step.

## State Detection

1. **Check MCP Server**: Is port 8765 listening?
2. **Check Figma Plugin**: Is it connected?
3. **Check Codebase**: Are there files in `src/components`?
4. **Check Tests**: Are there `*.test.ts` files?
5. **Check Release**: Is `RELEASE_v*.md` present?

## Recommendation Logic

### Scenario 1: Fresh Project
- **Condition**: `src/components` is empty AND no `.brain` config.
- **Message**: "Welcome! Let's initialize your project structure."
- **Action**: Run `/init`
- **Designer View**: "Bắt đầu dự án mới! Hãy chạy lệnh setup."

### Scenario 2: Server Not Running
- **Condition**: Port 8765 NOT listening.
- **Message**: "MCP Server is offline. Figma sync requires the server."
- **Action**: Run `npm run dev` (manually) or use `/debug` to diagnose.
- **Designer View**: "Server chưa chạy. Hãy bấm Start Server."

### Scenario 3: Figma Synced, No Tests
- **Condition**: `src/components` has files BUT `__tests__` is empty.
- **Message**: "You have code but no tests. Increase reliability now."
- **Action**: Run `/autotest`
- **Designer View**: "Đã có code. Bây giờ hãy tạo test tự động để đảm bảo không lỗi."

### Scenario 4: Tests Passing, Ready to Release
- **Condition**: Tests passing AND no recent release tag.
- **Message**: "Code is stable. Ready to ship?"
- **Action**: Run `/release`
- **Designer View**: "Mọi thứ ổn định. Đóng gói phiên bản mới thôi!"

### Scenario 5: Mid-Development
- **Condition**: Active changes in git status.
- **Message**: "You are in the middle of changes."
- **Action**: Run `/ui-sync` to update from Figma OR `/refactor` to clean up.

### Scenario 6: All Complete
- **Condition**: Released recently.
- **Message**: "Project is up to date."
- **Action**: Run `/audit` or `/optimize`.

## Instructions

1. Use `run_command` to check file existence and server status.
2. Read `.brain/preferences.json` to determine `technical_level`.
3. If `technical_level` is "designer", use the **Designer View** messages (Vietnamese).
4. Else, use standard **Message** (English).
5. Output the recommendation clearly.

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Phân tích trạng thái | `—` (Khả năng nội tại) | — |

**Nạp**: Workflow tự xử lý dựa trên `.brain` và workspace context.

### 🚩 Red Flags
- Gợi ý next step không dựa trên tình trạng test/coverage
- Bóp méo hoặc giả định state thay vì thực sự chạy system check

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "I'll just guess what to do next based on the last message" | Guesses break the systematic SDLC. Explicitly check the project state. |

### ✅ Verification Checklist
- [ ] Were the exact indicators (tests, server state) verified before recommending the next step?
