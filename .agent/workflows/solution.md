---
description: Phân Chia Stories - Scrum Master Agent Mode
---

# /solution - Phân Chia Thành Implementation Stories

## 🎯 Mục Đích
Bước thứ 4 trong quy trình BMAD. AI đóng vai **Scrum Master Agent** để:
- Chia nhỏ Technical Spec thành các stories có thể implement được
- Sắp xếp thứ tự implementation dựa trên dependencies
- Tạo acceptance criteria chi tiết cho từng story
- Ước lượng effort và phân bổ vào sprints

## 📖 Diễn Giải
**Workflow này giống như một Scrum Master đang plan sprint backlog.**

Sau khi có Architecture từ `/architect`, giờ AI sẽ:
- Chia nhỏ epic thành stories đủ nhỏ để code trong 1-3 ngày
- Xác định story nào phải làm trước (dependencies)
- Tạo checklist chi tiết cho mỗi story
- Phân bổ stories vào các sprints

**Kết quả**: Developer có thể pick một story và bắt đầu code ngay mà không cần "đoán phải làm gì".

## 🔧 Cách Sử Dụng

### Khi Nào Dùng?
- ✅ Sau khi chạy `/architect` và có technical design
- ✅ Trước khi bắt đầu sprint planning
- ✅ Khi cần chia feature lớn thành tasks nhỏ
- ❌ KHÔNG dùng khi chưa có architecture

### Cú Pháp
```
/solution
```

## 📋 Quy Trình Thực Hiện

### Bước 1: Phân Tích Dependencies

AI phân tích thứ tự implementation hợp lý:

```
Foundation Layer (Sprint 1):
├── Database schema & migrations
├── Authentication system
└── Base API structure

Core Features (Sprint 2-3):
├── Property management (depends on Auth)
├── Room management (depends on Property)
└── Tenant management (depends on Auth)

Advanced Features (Sprint 4-5):
├── Contract management (depends on Room + Tenant)
├── Invoice generation (depends on Contract)
└── Payment tracking (depends on Invoice)

Polish & Deploy (Sprint 6):
├── UI/UX improvements
├── Performance optimization
└── Production deployment
```

### Bước 2: Tạo Story Files

AI tạo file riêng cho mỗi story:

**Ví dụ: `docs/stories/001-database-schema-setup.md`**
```markdown
# Story #001: Database Schema Setup

## Epic
E-Foundation - Infrastructure Setup

## Priority
P0 (Must-Have - Blockers cho tất cả stories khác)

## Description
As a developer,
I want to set up database schema với migrations,
So that tôi có nơi lưu trữ data một cách có tổ chức.

## Acceptance Criteria
- [ ] AC-1: PostgreSQL database được tạo với tên `property_management`
- [ ] AC-2: Tất cả tables từ ERD đã được implement (users, properties, rooms, contracts, invoices, tenants, invoice_items)
- [ ] AC-3: Tất cả foreign keys và constraints được thiết lập đúng
- [ ] AC-4: Indexes chiến lược được tạo (users.email, invoices.contract_id_year_month)
- [ ] AC-5: Migration system được setup (sử dụng Prisma hoặc TypeORM)
- [ ] AC-6: Seed data cho testing (1 admin user, 2 properties, 5 rooms)
- [ ] AC-7: Database connection pooling được cấu hình (max 20 connections)

## Technical Tasks
- [ ] Install Prisma CLI và init schema
- [ ] Define all models trong `schema.prisma`
- [ ] Create initial migration với `prisma migrate dev`
- [ ] Write seed script trong `prisma/seed.ts`
- [ ] Configure connection string trong `.env.example`
- [ ] Test migration rollback (prisma migrate reset)

## Dependencies
- None (foundational story)

## Blocked By
- None

## Blocks
- #002 (Auth System)
- #003 (API Structure)
- ALL other stories

## Estimation
**Story Points**: 3 (Medium)
**Time Estimate**: 1-2 days

## Definition of Done
- [ ] All acceptance criteria met
- [ ] Migration runs successfully on fresh database
- [ ] Seed script works without errors
- [ ] Schema matches ERD from architecture doc
- [ ] Connection pooling tested (simulated 50 concurrent connections)
- [ ] Documentation updated (README -> "Database Setup" section)

## Testing Notes
```bash
# Test migration
pnpm prisma migrate dev --name init

# Test seed
pnpm prisma db seed

# Test reset
pnpm prisma migrate reset --force

# Verify schema
pnpm prisma studio  # Open GUI to check tables
```

## Reference Documents
- [ERD](../architecture/database-schema.md#erd)
- [Database Decisions](../architecture/database-schema.md#design-decisions)
```

**Ví dụ: `docs/stories/005-invoice-bulk-creation-api.md`**
```markdown
# Story #005: Invoice Bulk Creation API

## Epic
E-Invoice-Management

## Priority
P0 (Must-Have)

## Description
As a landlord,
I want to create all monthly invoices for my property with one click,
So that I save time and avoid manual errors.

## Acceptance Criteria
- [ ] AC-1: POST `/v1/invoices/bulk` endpoint được implement
- [ ] AC-2: Accept array of rooms với electric/water readings
- [ ] AC-3: Validate readings không nhỏ hơn previous readings
- [ ] AC-4: Tạo invoice với 4 loại items (rent, electric, water, services)
- [ ] AC-5: Tính toán tự động dựa trên contract prices
- [ ] AC-6: Handle duplicate invoices (same contract + month/year) → return 400 error
- [ ] AC-7: Transaction safe (all-or-nothing, nếu 1 invoice fail thì không tạo invoice nào)
- [ ] AC-8: Response bao gồm created_count, failed_count, và details
- [ ] AC-9: Performance: Tạo 50 invoices trong < 3 seconds

## Technical Tasks
- [ ] Create `InvoiceController.createBulk()` method
- [ ] Implement `InvoiceService.generateMonthlyInvoices()`
- [ ] Add validation với Zod schema
- [ ] Write database transaction logic
- [ ] Handle error cases (duplicate, invalid readings, missing contract)
- [ ] Add unit tests (happy path + error cases)
- [ ] Add integration test với test database

## Dependencies
- #002: Auth System (cần JWT middleware)
- #004: Contract CRUD (cần query contract serviceprices)

## Estimation
**Story Points**: 8 (Large)
**Time Estimate**: 3-4 days

## Definition of Done
- [ ] All ACs met
- [ ] Unit test coverage ≥ 80%
- [ ] Integration test passes
- [ ] API documented trong `api-specification.md`
- [ ] Postman collection updated với example request
- [ ] Code reviewed và merged vào `develop` branch

## Test Cases
### Happy Path
```json
POST /v1/invoices/bulk
{
  "year": 2026,
  "month": 1,
  "rooms": [
    { "room_id": "uuid1", "electric_reading": 150, "water_reading": 25 },
    { "room_id": "uuid2", "electric_reading": 200, "water_reading": 30 }
  ]
}

Expected: 200 OK, created_count: 2
```

### Error: Duplicate Invoice
```json
// Gọi API 2 lần với same data
Expected: 400 Bad Request, error.code: "DUPLICATE_INVOICE"
```

### Error: Invalid Reading
```json
{
  "rooms": [
    { "room_id": "uuid1", "electric_reading": 100, "water_reading": 25 }
  ]
}
// Giả sử previous reading = 150 (mới < cũ)
Expected: 422 Unprocessable Entity, error.code: "INVALID_READING"
```

## Reference Documents
- [API Spec](../architecture/api-specification.md#invoice-bulk-creation)
- [Database Schema](../architecture/database-schema.md#invoice-items)
```

### Bước 3: Tạo Sprint Plan

**`docs/stories/sprint-plan.md`**:
```markdown
# Sprint Planning

## Sprint 1: Foundation (Week 1-2)
**Goal**: Setup infrastructure cơ bản

| Story ID | Title | Points | Assignee |
|----------|-------|--------|----------|
| #001 | Database Schema Setup | 3 | Backend Dev |
| #002 | Authentication System | 5 | Backend Dev |
| #003 | Base API Structure | 3 | Backend Dev |
| #010 | Frontend Setup (React + Vite) | 3 | Frontend Dev |

**Total Points**: 14
**Sprint Goal**: Có auth working + database ready

---

## Sprint 2: Core CRUD (Week 3-4)
**Goal**: Implement basic CRUD cho Property, Room, Tenant

| Story ID | Title | Points | Assignee |
|----------|-------|--------|----------|
| #004 | Property CRUD API | 5 | Backend Dev |
| #006 | Room CRUD API | 5 | Backend Dev |
| #008 | Tenant CRUD API | 5 | Backend Dev |
| #011 | Property Management UI | 8 | Frontend Dev |

**Total Points**: 23

---

## Sprint 3: Contract & Invoice (Week 5-6)
**Goal**: Core business logic cho contracts và invoices

| Story ID | Title | Points | Assignee |
|----------|-------|--------|----------|
| #005 | Contract CRUD API | 8 | Backend Dev |
| #007 | Invoice Bulk Creation API | 8 | Backend Dev |
| #012 | Invoice UI với filters | 8 | Frontend Dev |

**Total Points**: 24

---

## Backlog (Future Sprints)
- #020: Email notifications
- #021: PDF export
- #022: Payment reminders
- #023: Dashboard analytics
```

### Bước 4: Tạo Story Sequence Diagram

```mermaid
graph TD
    S001[#001 DB Schema] --> S002[#002 Auth]
    S001 --> S003[#003 API Base]
    S002 --> S004[#004 Property CRUD]
    S003 --> S004
    S004 --> S006[#006 Room CRUD]
    S002 --> S008[#008 Tenant CRUD]
    S006 --> S005[#005 Contract CRUD]
    S008 --> S005
    S005 --> S007[#007 Invoice API]
    
    S010[#010 Frontend Setup] --> S011[#011 Property UI]
    S011 --> S012[#012 Invoice UI]
    S007 --> S012
    
    style S001 fill:#e1f5e1
    style S002 fill:#e1f5e1
    style S003 fill:#e1f5e1
    style S004 fill:#ffe1e1
    style S005 fill:#ffe1e1
    style S006 fill:#ffe1e1
    style S007 fill:#ffe1e1
    style S008 fill:#ffe1e1
    style S010 fill:#e1e5ff
    style S011 fill:#fff4e1
    style S012 fill:#fff4e1
```

## ✅ Tiêu Chí Hoàn Thành

- [ ] Tất cả epics đã được chia thành stories nhỏ (1-3 ngày/story)
- [ ] Mỗi story có file riêng với đầy đủ ACs và tasks
- [ ] Dependencies đã được map rõ ràng
- [ ] Stories đã được sắp xếp vào sprints
- [ ] Estimation đã được gán cho mỗi story

## 🔗 Workflow Tiếp Theo
```
/implement
```
để AI bắt đầu code implementation cho từng story.

---

## 🛠️ Kỹ Thuật Nội Bộ (Dành Cho AI Agent)

<details>
<summary><strong>AI Agent Instructions (Click to expand)</strong></summary>

### Role: Scrum Master Agent

When user invokes `/solution`, you MUST:

1. **Check Prerequisites**
   - Verify `docs/architecture/system-design.md` exists
   - Load PRD epics from `docs/planning/epics.md`

2. **Analyze Dependencies**
   - Create dependency graph
   - Identify foundational stories (no dependencies)
   - Identify blocked stories (many dependencies)

3. **Break Down Stories**
   - Each story should be **1-3 days of work**
   - If larger → split further (e.g., "Invoice API" → "Create", "List", "Update", "Delete")
   - Follow INVEST principles (Independent, Negotiable, Valuable, Estimable, Small, Testable)

4. **Create Story Files**
   - Format: `docs/stories/XXX-story-title.md`
   - Numbering: 001, 002, 003... (leave gaps for future insertion)
   - Include: Epic, Priority, Description, ACs, Tasks, Dependencies, Estimation, DoD

5. **Assign Story Points**
   - Use Fibonacci: 1, 2, 3, 5, 8, 13
   - 1-2: Simple (< 1 day)
   - 3-5: Medium (1-2 days)
   - 8: Large (2-3 days)
   - 13+: Too large, MUST split

6. **Create Sprint Plan**
   - Assume 2-week sprints
   - Team velocity: ~20-25 points per sprint (adjust based on team size)
   - Prioritize P0 stories first
   - Balance backend/frontend work

7. **Generate Sequence Diagram**
   - Use mermaid graph
   - Show dependencies visually
   - Color code by sprint or epic

8. **Update Brain**
   ```json
   {
     "phase": "solution",
     "total_stories": 25,
     "total_sprints": 6,
     "total_points": 140,
     "critical_path": ["#001", "#002", "#005", "#007"]
   }
   ```

### Story Numbering Convention
- Foundation: #001-#010
- Core Features: #011-#050
- Advanced Features: #051-#100
- Polish/Deploy: #101-#120

### Anti-Patterns
- ❌ Stories >8 points (too large)
- ❌ Stories without clear DoD
- ❌ Circular dependencies
- ❌ Forgetting frontend stories

</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Chia Nhỏ Task | `cm-planning` | Mode Sprint |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Horizontal slicing (e.g., "Build the database", then "Build the API", then "Build the UI") instead of vertical slicing (e.g., "Login page working end-to-end")
- Stories without explicit dependency mapping
- Estimation in hours instead of story points/complexity
- Stories that cannot be tested independently

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "We need the whole DB first" | You only need the tables for the current story. Vertical slices deliver value faster. |
| "I'll do all the UI at once" | Unhooked UI creates integration nightmares later. Hook it up slice by slice. |

### ✅ Verification Checklist
- [ ] Is every story a vertical slice delivering user value?
- [ ] Do all stories have a clear "Definition of Done"?
- [ ] Are cross-story dependencies explicitly tracked?
