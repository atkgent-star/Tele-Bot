---
description: Lập Kế Hoạch Chi Tiết - Product Manager Agent Mode (v2.0 — Contract-Driven QA Edition)
---

# /plan - Tạo Product Requirements Document (PRD)

## 🎯 Mục Đích
Bước thứ 2 trong quy trình BMAD. AI đóng vai **Product Manager Agent** để:
- Chuyển Product Brief thành PRD (Product Requirements Document) chi tiết
- Định nghĩa user stories và use cases đầy đủ
- Tạo epics và nhóm tính năng theo priority
- Chuẩn bị đầy đủ yêu cầu cho Architect thiết kế hệ thống

## 📖 Diễn Giải
**Workflow này giống như một Product Manager chuyên nghiệp đang viết tài liệu yêu cầu sản phẩm.**

Sau khi có Product Brief từ `/analyze`, giờ là lúc "nhai kỹ" từng tính năng:
- Mỗi tính năng hoạt động như thế nào?
- User sẽ tương tác theo flow nào?
- Input/Output là gì?
- Validation rules ra sao?

**Kết quả**: Bạn sẽ có một PRD đầy đủ như các công ty công nghệ lớn (Google, Microsoft...), developer có thể đọc và hiểu chính xác phải làm gì.

## 🔧 Cách Sử Dụng

### Khi Nào Dùng?
- ✅ Sau khi chạy `/analyze` và có Product Brief
- ✅ Khi cần chi tiết hóa requirements
- ✅ Trước khi giao cho dev team implement
- ❌ KHÔNG dùng khi chưa có Product Brief

### Cú Pháp
```
/plan
```

**Lưu ý**: Workflow này tự động đọc `docs/analysis/project-brief.md`, không cần thêm tham số.

## 📋 Quy Trình Thực Hiện

### Bước 1: Đọc Product Brief

AI sẽ tự động:
- Load file `docs/analysis/project-brief.md`
- Parse ra Must-Have features
- Hiểu context, constraints, success metrics

### Bước 2: Tạo User Stories

Với mỗi tính năng Must-Have, AI tạo user stories theo format:

```
As a [user persona],
I want to [action],
So that [benefit/value].
```

**Ví dụ**:
```
As a chủ nhà trọ,
I want to tạo hóa đơn tự động cho tất cả phòng,
So that tôi tiết kiệm thời gian và giảm sai sót.
```

Mỗi user story bao gồm:
- **Acceptance Criteria**: Danh sách điều kiện để story được coi là "xong"
- **Edge Cases**: Các trường hợp đặc biệt cần xử lý
- **Dependencies**: Story nào phải hoàn thành trước
- **Estimation**: Độ phức tạp (Story Points: S/M/L/XL)

### Bước 3: Nhóm Thành Epics

AI nhóm các user stories liên quan thành **Epics** (nhóm tính năng lớn).

**Ví dụ**:
```
Epic: Quản Lý Hóa Đơn
├── Story 1: Tạo hóa đơn thủ công
├── Story 2: Tạo hóa đơn tự động hàng loạt
├── Story 3: Gửi hóa đơn qua email/SMS
└── Story 4: Theo dõi trạng thái thanh toán
```

### Bước 4: Định Nghĩa Use Cases

Với mỗi user journey quan trọng, AI tạo **Use Case** chi tiết:

**Ví dụ: Use Case - Tạo Hóa Đơn Tự Động**
```markdown
## Use Case: UC-001 - Tạo Hóa Đơn Tự Động Hàng Loạt

### Actors
- Primary: Chủ nhà trọ
- Secondary: Hệ thống

### Preconditions
- User đã đăng nhập
- Có ít nhất 1 phòng đang được thuê
- Đã thiết lập giá dịch vụ (điện, nước, wifi...)

### Main Flow
1. User click "Tạo Hóa Đơn Tháng Mới"
2. System hiển thị danh sách phòng đang thuê
3. User chọn tháng/năm cần lập hóa đơn
4. User nhập chỉ số điện/nước cho từng phòng
5. System tự động tính tiền:
   - Tiền phòng (từ hợp đồng)
   - Tiền điện = (chỉ số mới - chỉ số cũ) × giá điện
   - Tiền nước = (chỉ số mới - chỉ số cũ) × giá nước
   - Tiền dịch vụ (cố định từ hợp đồng)
6. System hiển thị preview tất cả hóa đơn
7. User xác nhận "Tạo Hóa Đơn"
8. System lưu hóa đơn vào database
9. System hiển thị thông báo thành công

### Alternative Flows
**AF-1: Không nhập chỉ số điện/nước**
- At step 4: User bỏ trống một số phòng
- System sử dụng chỉ số mặc định = chỉ số cũ (tiền điện/nước = 0)
- Continue to step 5

**AF-2: Phòng chưa có chỉ số cũ**
- At step 5: System phát hiện phòng mới, chưa có history
- System yêu cầu user nhập "chỉ số khởi tạo"
- After user inputs, continue to step 5

### Exception Flows
**EF-1: Mất kết nối database**
- System hiển thị lỗi "Không thể kết nối, vui lòng thử lại"
- Rollback transaction, không lưu gì cả

**EF-2: Hóa đơn tháng này đã tồn tại**
- At step 8: System detect duplicate
- System hiển thị cảnh báo "Hóa đơn đã tồn tại, bạn muốn ghi đè?"
- If Yes → Update existing, If No → Cancel

### Postconditions
- Tất cả hóa đơn được lưu vào bảng `invoices`
- Trạng thái hóa đơn = "Chưa thanh toán"
- Log được ghi vào audit trail

### Business Rules
- BR-1: Một phòng chỉ có tối đa 1 hóa đơn cho 1 tháng cụ thể
- BR-2: Giá điện/nước lấy từ bảng `service_prices` tại thời điểm tạo hóa đơn
- BR-3: Nếu phòng có công nợ, tự động cộng vào "Nợ cũ" trong hóa đơn mới

### UI/UX Notes
- Hiển thị progress bar khi tạo nhiều hóa đơn (>10 phòng)
- Cho phép edit inline nếu phát hiện sai số liệu

### Non-Functional Requirements
- Response time: < 3 giây cho batch 50 phòng
- Offline mode: Cache chỉ số, sync sau khi có mạng
```

### Bước 5: Tạo Tài Liệu PRD (Song Ngữ - Bilingual)

> [!IMPORTANT]
> **Quy tắc viết tài liệu**: Tuân thủ chuẩn Song Ngữ (Bilingual) để AI code chuẩn quốc tế, developer Việt hiểu nghiệp vụ.
> **Tham khảo**: `docs/BILINGUAL_GUIDE.md` và `docs/AI_WORKING_RULES.md`

AI tự động tạo các file sau theo **format song ngữ**:

**📄 `docs/planning/prd.md`** (Product Requirements Document - Bilingual Format)
```markdown
# Product Requirements Document: [Tên Dự Án]

## 1. Feature Overview (English - For AI Agent)
**Feature Name**: [Feature name in English]
**Goal**: [Clear goal statement]
**Target Users**: [User personas]

### User Stories (English)
- As a [user], I want to [action], so that [benefit]
- As a [user], I want to [action], so that [benefit]

---

## 2. Mô Tả Tính Năng (Vietnamese - For Developers)
**Tên tính năng**: [Tên tính năng bằng tiếng Việt]
**Mục tiêu**: [Mô tả mục tiêu]
**Đối tượng sử dụng**: [User personas bằng tiếng Việt]

### User Stories (Vietnamese)
- Là [người dùng], tôi muốn [hành động], để [lợi ích]
- Là [người dùng], tôi muốn [hành động], để [lợi ích]

---

## 3. Technical Requirements (English - For AI)

### Functional Requirements
**REQ-F-001**: System SHALL [requirement description]
**REQ-F-002**: System SHALL validate [validation rule]

### Data Validation Rules
- **Field Name**: Validation rule (e.g., email format, phone format)
- **Password**: Min 8 chars, 1 uppercase, 1 number, 1 special char
- **Phone**: Vietnamese format only (10 digits, starts with 03/05/07/08/09)

### API Endpoints
**POST /api/[endpoint]**
- Input: `{ field1, field2 }`
- Output: `{ result }`
- Errors: `400 (validation), 409 (duplicate)`

---

## 4. Yêu Cầu Nghiệp Vụ (Vietnamese - For Developers)

### Quy Tắc Validate
- **Tên trường**: Quy tắc validate (ví dụ: định dạng email, SĐT)
- **Mật khẩu**: Tối thiểu 8 ký tự, có chữ hoa, số, ký tự đặc biệt
- **Số điện thoại**: Chỉ nhận số Việt Nam (10 số, đầu 03/05/07/08/09)

### Luồng Nghiệp Vụ
1. [Bước 1 bằng tiếng Việt]
2. [Bước 2 bằng tiếng Việt]
3. [Bước 3 bằng tiếng Việt]

### Lưu Ý Đặc Biệt
- **Trường hợp đặc biệt 1**: [Giải thích]
- **Trường hợp đặc biệt 2**: [Giải thích]

---

## 5. Goals & Success Metrics
[Link to Product Brief]
Ref: [../analysis/project-brief.md](../analysis/project-brief.md)

## 6. User Personas
[Chi tiết hơn, bao gồm technical proficiency, devices, behaviors]

## 7. Feature Breakdown

### 7.1 Epic: [Tên Epic 1]
**Priority**: P0 (Must-Have)
**Goal**: [Mục tiêu của epic này]

#### User Stories
- **US-001**: [Title]
  - **Story**: As a [user], I want to [action], so that [benefit]
  - **Acceptance Criteria**:
    - [ ] AC1: [Specific, testable criteria]
    - [ ] AC2: [...]
  - **Edge Cases**:
    - EC1: [What happens when...]
  - **Dependencies**: None / US-XXX
  - **Estimation**: M (Medium, ~2-3 days)

- **US-002**: [...]

### 7.2 Epic: [Tên Epic 2]
...

## 8. Use Cases
[Chi tiết từng use case - see example below]

## 9. Non-Functional Requirements

### 9.1 Performance (English - For AI)
- **NFR-P01**: Page load time SHALL be < 2 seconds
- **NFR-P02**: API response time SHALL be < 500ms for 95th percentile

### 9.2 Performance (Vietnamese - For Developers)
- **NFR-P01**: Thời gian tải trang phải dưới 2 giây
- **NFR-P02**: Thời gian phản hồi API phải dưới 500ms cho 95% request

### 9.3 Security
- **NFR-S01**: All passwords MUST be hashed with bcrypt
- **NFR-S02**: Session timeout SHALL be 30 minutes

### 9.4 Usability
- **NFR-U01**: System SHOULD support Vietnamese language
- **NFR-U02**: UI SHOULD be accessible (WCAG 2.1 Level AA)

### 9.5 Reliability
- **NFR-R01**: System SHALL have 99.5% uptime
- **NFR-R02**: Data backup SHALL occur daily

### 9.6 Scalability
- **NFR-SC01**: System SHALL support up to 10,000 concurrent users
- **NFR-SC02**: Database SHALL handle 100M records

## 10. Data Requirements

### 10.1 Data Entities (English - For AI)
[High-level entities, NOT detailed schema - that's for Architect]

**Entity: User**
- Attributes: id, email, name, role, created_at
- Relationships: Has many Properties, Has many Invoices

**Entity: Property**
- Attributes: id, owner_id, address, total_rooms
- Relationships: Belongs to User, Has many Rooms

### 10.2 Thực Thể Dữ Liệu (Vietnamese - For Developers)

**Thực thể: User (Người dùng)**
- Thuộc tính: id, email, tên, vai trò, ngày tạo
- Quan hệ: Có nhiều Bất động sản, Có nhiều Hóa đơn

**Thực thể: Property (Bất động sản)**
- Thuộc tính: id, id chủ sở hữu, địa chỉ, tổng số phòng
- Quan hệ: Thuộc về User, Có nhiều Phòng

## 11. Integration Requirements
- **INT-001**: Integrate with SendGrid for email notifications
- **INT-002**: Integrate with Stripe for payments
- **INT-003**: Integrate with Google Maps API for location

## 12. Localization & Internationalization
- Primary language: Vietnamese
- Fallback language: English
- Date format: DD/MM/YYYY (Vietnam standard)
- Currency: VND

## 13. Assumptions & Dependencies
[From Product Brief + new ones discovered]

## 14. Out of Scope (Future Phases)
- Feature X (planned for v2.0)
- Feature Y (nice-to-have)

## 15. Open Questions
- [ ] Question 1?
- [ ] Question 2?

## 16. Approval Sign-Off
- [ ] Product Manager: [Name] - Date: [...]
- [ ] Stakeholder: [Name] - Date: [...]
- [ ] Tech Lead: [Name] - Date: [...]

## 17. Next Steps
- [ ] Run `/architect` to create technical design
- [ ] Review PRD with stakeholders
```

**📄 `docs/planning/epics.md`**
```markdown
# Epic Hierarchy: [Tên Dự Án]

## Priority Matrix

| Epic ID | Epic Name | Priority | Story Count | Est. Effort |
|---------|-----------|----------|-------------|-------------|
| E-001   | User Authentication | P0 | 5 | L (10 days) |
| E-002   | Property Management | P0 | 8 | XL (20 days) |
| E-003   | Invoice System | P0 | 12 | XL (25 days) |
| E-004   | Reporting Dashboard | P1 | 6 | M (8 days) |

## Epic Details

### E-001: User Authentication
**Goal**: Secure user registration, login, and role management

**User Stories**:
- US-001: User registration with email verification
- US-002: Login with remember-me
- US-003: Password reset flow
- US-004: Role-based access control (Admin/Landlord/Tenant)
- US-005: Profile management

**Success Criteria**:
- Zero security vulnerabilities in auth flow
- < 30 seconds for email verification

**Dependencies**: None (foundational epic)

---

### E-002: Property Management
...
```

**📄 `docs/planning/user-stories.md`**
```markdown
# User Stories: [Tên Dự Án]

## Epic: E-001 - User Authentication

### US-001: User Registration with Email Verification

**Story**:
As a new landlord,
I want to register an account with my email,
So that I can start managing my properties securely.

**Acceptance Criteria**:
- [ ] AC-1: User can enter email, password (min 8 chars), full name
- [ ] AC-2: System validates email format and uniqueness
- [ ] AC-3: System sends verification email within 10 seconds
- [ ] AC-4: Verification link expires after 24 hours
- [ ] AC-5: After verification, user is redirected to dashboard
- [ ] AC-6: Unverified users cannot access protected pages

**Edge Cases**:
- EC-1: Email already exists → Show clear error message
- EC-2: Verification email goes to spam → Provide "Resend Email" button
- EC-3: User clicks expired link → Show error + "Resend" option
- EC-4: User tries to register with invalid email (no @ symbol) → Frontend validation

**Dependencies**: None

**Estimation**: S (1-2 days)

**Technical Notes**:
- Use bcrypt for password hashing
- JWT for session tokens
- SendGrid for email service

---

### US-002: Login with Remember-Me
...
```

## ✅ Tiêu Chí Hoàn Thành

Workflow này được coi là hoàn thành khi:
- [ ] File `prd.md` đã được tạo với đầy đủ 15 sections
- [ ] Tất cả Must-Have features đã được chuyển thành User Stories với Acceptance Criteria
- [ ] Mỗi user story có ít nhất 3 acceptance criteria
- [ ] Các epics đã được sắp xếp theo priority
- [ ] Ít nhất 3 use cases quan trọng đã được mô tả chi tiết
- [ ] Non-functional requirements đã được định nghĩa
- [ ] File `.brain` đã được cập nhật

## 🔗 Workflow Tiếp Theo
Sau khi hoàn thành `/plan`, bạn nên chạy:
```
/architect
```
để AI thiết kế kiến trúc kỹ thuật dựa trên PRD này.

---

## 💡 Tips & Best Practices

### Viết User Story Tốt
✅ **Tốt**: "As a landlord, I want to export invoices to PDF, so that I can send them to tenants via email"
❌ **Kém**: "PDF export feature"

✅ **Tốt**: "AC: System shall display loading spinner if export takes > 2 seconds"
❌ **Kém**: "AC: Should be fast"

### Viết Acceptance Criteria Đúng Cách
- Phải **testable** (có thể test được)
- Phải **specific** (cụ thể, không mơ hồ)
- Dùng từ "SHALL" (bắt buộc) hoặc "SHOULD" (nên có)
- Có expected behavior và edge cases

### Ưu Tiên Epic Thông Minh
1. **P0 (Must-Have)**: Không có tính năng này thì sản phẩm vô dụng
2. **P1 (Should-Have)**: Tính năng quan trọng nhưng có thể ship sau
3. **P2 (Nice-to-Have)**: Tính năng "bonus", không cần thiết cho MVP

### Tránh "Feature Creep"
❌ Đừng nhồi nhét quá nhiều vào PRD
✅ Tập trung vào MVP (Minimum Viable Product) đủ giải quyết vấn đề chính

---

## 🛠️ Kỹ Thuật Nội Bộ (Dành Cho AI Agent)

<details>
<summary><strong>AI Agent Instructions (Click to expand)</strong></summary>

### Role: Product Manager Agent

When user invokes `/plan`, you MUST:

> **[SUPERPOWERS HARD-GATE]**: Do not generate any code, scaffold projects, or invoke implementation tools until you have presented a clear design (architecture, data flow, component breakdown) and the user has explicitly approved it.

1. **Check Prerequisites**
   - Verify `docs/analysis/project-brief.md` exists
   - If not found, instruct user to run `/analyze` first
   - Extract must-have features from Product Brief

2. **Generate User Stories**
   For each must-have feature:
   - Write in format: "As a [persona], I want to [action], so that [benefit]"
   - Create 3-7 acceptance criteria (testable, specific)
   - Assign estimation (S/M/L/XL)
   - Detect dependencies (which stories must complete first)
   - **[SUPERPOWERS RULE]**: Break stories down into ultra-granular, bite-sized tasks (2-5 minutes of work each). Each task MUST include exact file paths, the code to be written, and the exact terminal commands needed to verify it.
   - **[ANTIGRAVITY NATIVE RULE]**: You MUST generate a physical tracking file at `docs/plans/task.md`. This file MUST only contain a Markdown table for tracking the status of bite-sized tasks (Columns: Task ID, Description, File, Test Command, Status). Do not include prose or instructions in this tracker.

3. **Group into Epics**
   - Logically group related stories
   - Name epics clearly (e.g., "User Authentication", not "Auth Stuff")
   - Assign priority (P0/P1/P2) based on Product Brief
   - Calculate total effort per epic

4. **Create Use Cases**
   - For each critical user journey, create a detailed use case
   - Include: Main Flow, Alternative Flows, Exception Flows
   - Specify preconditions and postconditions
   - Add business rules

5. **Define NFRs**
   - Extract from Product Brief constraints
   - Add standard NFRs (performance, security, usability)
   - Make them measurable (with numbers)

6. **Create PRD Documents**
   - `docs/planning/prd.md` - Full PRD
   - `docs/planning/epics.md` - Epic hierarchy
   - `docs/planning/user-stories.md` - Detailed stories

6.5. **[MỚI — BẮT BUỘC] Generate `requirement-contract.json`** (Nguồn Sự Thật cho `/qa-pro`)

   Đây là bước **không thể bỏ qua**. Sau khi viết xong PRD, AI PHẢI generate file `docs/planning/requirement-contract.json` theo schema chuẩn bên dưới.

   **Mục đích**: File này là "hợp đồng" ràng buộc giữa `/plan` và `/qa-pro`. Mỗi Acceptance Criteria phải khai báo **đủ 3 bằng chứng thực thi**:
   - `backend_evidence`: File Python + function/config key tương ứng
   - `api_evidence`: HTTP Endpoint (method + path) tương ứng  
   - `frontend_evidence`: Component JSX + JSX pattern + element ID tương ứng

   **Quy tắc điền**:
   - `source_file`: Đường dẫn tuyệt đối từ workspace root (VD: `src/dinhso_engine.py`)
   - `grep_pattern`: Chuỗi ký tự duy nhất có thể grep trong file để xác nhận feature tồn tại
   - `config_key`: Nếu tính năng lưu trong JSON config → format `file.json#nested.key`
   - `endpoint`: `METHOD /api/path` (VD: `POST /api/pipeline/run-autonomous-cycle`)
   - `component`: Tên file JSX (VD: `AutoTrainManager.jsx`)
   - `jsx_pattern`: Chuỗi JSX/JS duy nhất trong component xác nhận control đó tồn tại
   - `api_import_required`: Tên function import từ `api.js` mà component phải import

   **Schema mẫu:**
   ```json
   {
     "sprint_id": "sprint-XX-feature-name",
     "generated_at": "ISO_TIMESTAMP",
     "plan_source": "docs/planning/prd.md",
     "features": [
       {
         "feature_id": "FEAT-001",
         "name": "Cloud AutoTrain Scheduler",
         "epic": "E-001",
         "priority": "P0",
         "acceptance_criteria": [
           {
             "ac_id": "AC-001",
             "description": "User có thể bật/tắt hẹn giờ Cloud Train tự động",
             "backend_evidence": {
               "source_file": "autotrain_config.json",
               "config_key": "autotrain_config.json#cloud_train.enabled",
               "grep_pattern": ""
             },
             "api_evidence": {
               "endpoint": "POST /api/autotrain/config",
               "payload_field": "cloud_train.enabled"
             },
             "frontend_evidence": {
               "component": "AutoTrainManager.jsx",
               "jsx_pattern": "cloud_train.enabled",
               "element_id": "cloud-autotrain-toggle",
               "api_import_required": "getMlopsPipelineStatus"
             }
           },
           {
             "ac_id": "AC-002",
             "description": "Hệ thống tự động gọi Cloud Train đúng giờ đã hẹn",
             "backend_evidence": {
               "source_file": "src/dinhso_engine.py",
               "config_key": "",
               "grep_pattern": "_check_cloud_train_schedule"
             },
             "api_evidence": {
               "endpoint": ""
             },
             "frontend_evidence": {
               "component": ""
             }
           }
         ]
       }
     ]
   }
   ```

   **Lưu tại**: `docs/planning/requirement-contract.json`

   **❗ Nếu AI bỏ qua bước này → `/qa-pro` v4.0 sẽ FAIL ngay tại Layer 1 và từ chối kiểm thử sprint.**

7. **Update Brain**
   ```json
   {
     "project": "[Name]",
     "phase": "planning",
     "last_updated": "[ISO timestamp]",
     "total_epics": 4,
     "total_stories": 31,
     "estimated_effort_days": 63,
     "critical_use_cases": ["UC-001", "UC-002"]
   }
   ```

8. **Quality Checks**
   - Every story must have ≥3 acceptance criteria
   - Every acceptance criteria must be testable
   - Epics must have priority assigned
   - NFRs must have measurable metrics
   - ✅ **[MỚI]** `requirement-contract.json` có đủ `backend_evidence` + `api_evidence` + `frontend_evidence` cho mỗi AC

9. **Handoff Preparation**
   - Suggest running `/architect` next
   - Summarize: X epics, Y stories, Z estimated days, **M ACs in contract**
   - ✅ Xác nhận: `docs/planning/requirement-contract.json` đã được tạo và hợp lệ

### Output Format Standards

**User Story Numbering**: US-001, US-002, etc.
**Epic Numbering**: E-001, E-002, etc.
**Use Case Numbering**: UC-001, UC-002, etc.
**Requirements Numbering**: REQ-F-001 (Functional), REQ-NF-001 (Non-Functional)

**Priority Levels**:
- P0: Must-Have (MVP blockers)
- P1: Should-Have (important but not MVP)
- P2: Nice-to-Have (future phases)

**Estimation Scale**:
- S (Small): 1-2 days
- M (Medium): 3-5 days
- L (Large): 5-10 days
- XL (Extra Large): 10-20 days

### Anti-Patterns to Avoid
- ❌ Writing technical implementation details (that's `/architect`)
- ❌ Creating vague acceptance criteria ("should work well")
- ❌ Forgetting edge cases
- ❌ Not linking stories to epics
- ❌ Mixing functional and technical requirements
- ❌ **[MỚI] Bỏ qua bước 6.5**: Không được kết thúc `/plan` mà không có `requirement-contract.json`
- ❌ **[MỚI] Contract thiếu tầng**: Mỗi AC phải có đủ cả 3 evidence tầng (backend + api + frontend), nếu tính năng không cần frontend thì để `"component": ""` — KHÔNG được bỏ trống key

</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Lên Kế Hoạch | `cm-planning` | Breakdown |
| Tối Ưu Conversion | `cro-methodology` | UX Focus |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Epic or Story that cannot be completed within a single sprint
- User story without clear "So that" (Benefit) value
- Acceptance criteria that are not objectively testable
- Planning tasks that span multiple architectural layers without breaking them down vertically

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "The developers will know what to do" | Ambiguity in planning leads to massive rework. Be explicit. |
| "We'll define the edge cases later" | Edge cases define the architecture. Missing them early breaks the design later. |

### ✅ Verification Checklist
- [ ] Are all Must-Have features accounted for?
- [ ] Are requirements strictly separated from technical implementations?
- [ ] Does every User Story have ≥ 3 Acceptance Criteria?
- [ ] Are all dependencies mapped out explicitly?
- [ ] **[MỚI — Contract Gate]** `docs/planning/requirement-contract.json` đã được tạo?
- [ ] **[MỚI — Contract Gate]** Mỗi AC có đủ `backend_evidence`, `api_evidence`, `frontend_evidence`?
- [ ] **[MỚI — Contract Gate]** `grep_pattern` trong backend_evidence có thể grep được trong file thực tế?
- [ ] **[MỚI — Contract Gate]** `jsx_pattern` trong frontend_evidence có thể tìm thấy trong JSX source?

---

## 📎 LIÊN KẾT VỚI /qa-pro v4.0

`/plan` v2.0 và `/qa-pro` v4.0 hoạt động như một **cặp đôi không thể tách rời**:

```
/plan  → requirement-contract.json (nguồn sự thật)
         ↓
/implement → code theo contract
         ↓
/qa-pro → Layer 1: Đọc contract
          Layer 8: Assert từng AC đủ 3 tầng
          Layer 9: Grep UI DOM theo contract
```

> **Nếu thiếu `requirement-contract.json`** → `/qa-pro` v4.0 sẽ FAIL tại Layer 1 và yêu cầu chạy lại `/plan`.
