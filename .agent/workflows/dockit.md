---
description: Systematization Engine - Creates Personas, Architecture, SOPs using CM-Dockit
---

# /dockit - Systematization & Docs Generator

## 🎯 Mục Đích
Lệnh `/dockit` tự động scan dự án, thu thập cấu trúc logic (JTBD, Personas, Architecture, SOP) và sinh ra hệ thống tài liệu chuẩn xác. Nó sử dụng Engine `CM-Dockit` nội bộ của ABI v2.1+.

## 📖 Diễn Giải
**Khác với /architect, /dockit chuyên trị "Brownfield" (CodeLegacy).**
Nó đọc code CÓ SẴN và Reverse Engineer ra tài liệu, hoặc khởi tạo nền tảng Docs (VitePress/Markdown) cho team.

## 🔧 Cách Sử Dụng
```
/dockit [target-dir] [--format vitepress|markdown]
```

**Ví dụ**:
```
/dockit ./ --format vitepress
/dockit src/core/ --format markdown
```

## 📋 Mệnh lệnh Hệ Thống (Dành Cho Agent AI)

Khi User gõ lệnh `/dockit`, bạn (AI) **BẮT BUỘC** gọi vào Endpoint hoặc Skill của `cm-dockit`.
*Flow thực thi:*
1. Thiết lập biến môi trường với Input thư mục.
2. Gọi command: `/abi cm:dockit targetDir="./" format="markdown"`
3. Engine sẽ tự động chạy:
   - Quét `.env`, `package.json`, codebase.
   - Viết `docs/architecture.md` (System Diagrams)
   - Viết `docs/SOP.md` (Standard Operating Procedures)
   - Viết `docs/API_REFERENCE.md`
4. Trả về kết quả cho User: Danh sách các link file đã sinh ra thành công.

## 🧠 Chú Ý SEO & AI
Các file sinh ra bởi `/dockit` sẽ có thẻ metadata tương thích hoàn toàn LLM Optimization. Khuyến nghị user build bằng VitePress để trải nghiệm tốt nhất.

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Generate Docs | `cm-dockit` ⚡BẮT BUỘC | Generation Flow |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Architectural decisions with no written rationale (ADRs)
- Public APIs with no documentation or types
- README that doesn't explain how to run the project
- Commented-out code instead of deletion
- TODO comments that have been there for weeks
- Documentation that restates the code instead of explaining intent

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "The code is self-documenting" | Code shows what. It doesn't show why, what alternatives were rejected, or constraints. |
| "We'll write docs when the API stabilizes" | APIs stabilize faster when you document them. The doc is the first test of the design. |
| "Nobody reads docs" | Agents do. Future engineers do. Your 3-months-later self does. |
| "ADRs are overhead" | A 10-minute ADR prevents a 2-hour debate about the same decision six months later. |
| "Comments get outdated" | Comments on *why* are stable. Comments on *what* get outdated — only write the former. |

### ✅ Verification Checklist
- [ ] ADRs exist for all significant architectural decisions
- [ ] README covers quick start, commands, and architecture overview
- [ ] API functions have parameter and return type documentation
- [ ] Known gotchas are documented inline where they matter
- [ ] No commented-out code or stale TODOs remain
