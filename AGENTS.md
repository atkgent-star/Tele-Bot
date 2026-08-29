# ABI Framework (AI Build Integration) — Agent Guide

> This file is read by the agent on every new session to understand available commands and how to route requests.

## Key Concepts
- **ABI** = **AI Build Integration**: a full-stack AI build engine embedded in this repo.
- **48 skills, 19 modes**: Full lifecycle coverage (research → design → build → harden → ship → grow).

## Primary entrypoint
**Use `/abi` as the main command**. It routes to the correct mode and invokes the underlying ABI engine (located in `abi-core/`).

### Example commands
- `/abi build a production-grade SaaS for a two-sided marketplace`
- `/abi add feature user profile settings page`
- `/abi qa` (run quality pipeline)
- `/abi security audit` (run security hardening)
- `/abi research on AI-powered recommendation systems`
- `/abi build a game with Unity`

## How the agent should work
1. **Classify the user request** into one of ABI modes (Full Build, Feature, QA, Security, Research, Game Build, etc.).
2. **Find and execute** corresponding workflows in `.agent/workflows/` (e.g., `abi.md`, `qa.md`, `security.md`).
3. **If the request needs deep execution**, delegate to the ABI engine (`abi-core/`), using its orchestrator model. Read `abi-core/skills/production-grade/SKILL.md` for details.
4. **The 1% Skill-Check Rule**: Even if you are only 1% sure a specialized `cm-*` skill is relevant, you MUST check the Skill Enrichment Map of the active workflow or the Gateway table in `abi.md` before proceeding. Don't reinvent the wheel if a skill already exists.

## Intent Routing Table

Khi user KHÔNG dùng slash command, AI phân loại intent rồi route:

| User nói | Route | Skill nạp thêm |
|----------|-------|-----------------|
| "phân tích cái này", "review" | `/analyze` hoặc `/qa` | `cm-deep-search` |
| "viết spec", "tạo PRD", "lên plan" | `/plan` | `cm-planning` |
| "thiết kế UI", "mockup", "flow" | `/design` | `cm-ux-master`, `cm-ui-preview` |
| "code cái này", "implement" | `/implement` hoặc `/code` | `cm-tdd`, `cm-execution` |
| "test", "chạy test", "QA" | `/test` hoặc `/qa` | `cm-test-gate` |
| "fix bug", "sao bị lỗi" | `/debug` | `cm-debugging` |
| "deploy", "release", "ship" | `/release` | `cm-safe-deploy` |
| "refactor", "dọn code" | `/refactor` | `cm-code-review` |
| "security", "bảo mật" | `/security` | `cm-secret-shield` |
| "tạo tài liệu", "docs" | `/dockit` | `cm-dockit` |
| "brainstorm", "ý tưởng" | `/brainstorm` | `cm-brainstorm-idea` |
| "làm game", "Unity", "Unreal", "Godot" | `/abi build game [engine]` | (Unity/Unreal/Godot Personas) |
| "save context" | `/save-brain` | — |
| "optimize", "chậm quá" | `/optimize` | `cm-quality-gate` |
| "phân tích ml", "kết quả train", "champion" | `/ml-analyze` | `cm-deep-search` |
| "hiệu suất champion", "báo cáo gene", "pnl đa chiều" | `/champion-performance` | `cm-deep-search` |

### Routing Priority:
1. Slash command (`/implement`, vv.) → Chạy trực tiếp (ưu tiên cao nhất)
2. `/abi` + intent → Gateway routing (Tầng 2)
3. Natural language → Intent table trên (fallback)
4. Ambiguous → HỎI user để clarify

## Workflow files (important)
- `.agent/workflows/abi.md` — main entrypoint for ABI requests
- `.agent/workflows/champion-performance.md` — multi-dimensional champion performance auditor
- `.agent/workflows/qa.md` — quick QA pipeline (lint/test/security)
- `.agent/workflows/qa-pro.md` — pro QA pipeline (full test generation + quality gate)

---

## If abi-core is missing
If `abi-core/` is not present, the agent should:
1. Inform the user: "ABI engine not installed. Run `./install.ps1` or `./setup.ps1` to install." 
2. Fall back to existing ABI workflows only (e.g., `/qa`, `/implement`, `/security`).

---

## 🚨 GLOBAL RULES (Bắt buộc tuân thủ trong MỌI workflow)

### GLOBAL RULE 1: STRICT DIRECTORY STRUCTURE (Không xả rác thư mục gốc)

> **TUYỆT ĐỐI KHÔNG** tạo file nhật ký, checklist, task.md, implementation_plan.md, hoặc bất kỳ file tạm (scratch file) nào ở thư mục ROOT (`/`) của dự án.
>
> **Quy tắc:**
> - File tạm, log, cache → `.abi_cache/tmp/`
> - File task/checklist riêng lẻ → `.abi_cache/tasks/`
> - File phân tích tính năng con → `docs/analysis/features/[tên-feature].md`
> - File kế hoạch tính năng con → `docs/stories/[tên-feature]-plan.md`
>
> Vi phạm quy tắc này sẽ gây ô nhiễm Workspace và làm rối loạn cho Engineer!

### GLOBAL RULE 2: KEEP MASTER INTACT (Chống huỷ diệt bản gốc)

> Khi nhận nhiệm vụ làm một tính năng con (Component/Feature), **KHÔNG ĐƯỢC** ghi đè (overwrite) các file Master-level sau:
> - `.brain` (Master Context / Project Memory)
> - `task.md` (Task Tracker — nếu có trong dự án)
> - `docs/analysis/project-brief.md` (Master Brief)
> - `docs/planning/prd.md` hoặc `prd-*.md` (Master PRD)
> - `docs/stories/sprint-plan.md` (Master Sprint Plan)
> - `docs/architecture/system-design.md` (Master Architecture)
> - `docs/design/design-system.md` (Master Design)
> - `docs/planning/checklist.md` (Master Checklist)
>
> **Quy tắc xử lý:**
> 1. Tạo file kế hoạch/phân tích chi tiết RIÊNG cho tính năng con (VD: `docs/stories/feature-payment-plan.md`).
> 2. Mở file Master, chỉ **CHÈN THÊM (Append)** một dòng link trỏ tới file con mới tạo. **GIỮ NGUYÊN** toàn bộ nội dung cũ của Master.
> 3. **NẾU CẦN GHI ĐÈ** file Master (vì thay đổi kiến trúc, pivot lớn...), AI **BẮT BUỘC** phải:
>    - Nêu rõ lý do cần ghi đè.
>    - Liệt kê các phần sẽ bị thay đổi/xoá.
>    - **CHỜ USER XÁC NHẬN ĐỒNG Ý** trước khi thực hiện bất kỳ thay đổi nào.
>    - Tạo bản sao lưu (backup) trước khi ghi đè: `[tên-file].backup-[ngày].md`.

### GLOBAL RULE 3: SMART DIFF MANDATE (ĐỌC → CẬP NHẬT → GHI)

> **TUYỆT ĐỐI KHÔNG** Blind Overwrite `.brain` và các file nhạy cảm.
>
> **Quy trình bắt buộc khi cập nhật file Master:**
> 1. **ĐỌC** (`view_file`): Đọc toàn bộ file hiện tại lên RAM trước.
> 2. **CẬP NHẬT**: Xác định chính xác vùng cần thay đổi, GIỮ NGUYÊN phần còn lại.
> 3. **GHI** (`replace_file_content` / `multi_replace_file_content`): Chỉ sửa đúng vùng cần sửa.
>
> **CẤM**: Dùng `write_to_file(Overwrite=true)` trên file Master đã tồn tại.
> **Ngoại lệ**: File chưa tồn tại (tạo mới lần đầu) → được dùng `write_to_file`.
>
> **Áp dụng cho**: Mọi workflow (`/save-brain`, `/analyze`, `/plan`, `/dockit`, `/brainstorm`, etc.)


