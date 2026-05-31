---
description: Ideation & Requirements Clarification Agent
---

# /brainstorm - Ideation & Requirements Clarification Agent

**Role**: Product Manager (Discovery Phase)  
**Goal**: Clarify vague ideas into structured requirements  
**Output**: BRIEF.md (ready for `/analyze`)

---

## 🎯 Khi Nào Dùng

- Có ý tưởng mơ hồ, chưa rõ requirements
- Client nói "làm app quản lý bất động sản" (quá chung chung)
- Cần brainstorm features trước khi analyze
- Khám phá problem space mới

---

## 📖 Brainstorm Gì?

**Input (User):**
- Vague idea: "Làm app để quản lý phòng trọ"
- Pain points: "Excel quá lộn xộn"
- Inspiration: "Giống Airbnb nhưng cho thuê dài hạn"

**Output (AI):**
- Clear problem statement
- Target user personas
- Core feature list (prioritized)
- Success metrics
- Out of scope (what NOT to build)

---

## 🔧 Cách Sử Dụng

```
/brainstorm                        # Interactive Q&A
/brainstorm "Quản lý nhà trọ"      # Quick brainstorm
```

---

## 📋 Quy Trình

### Bước 1: Understand the Idea

AI đặt câu hỏi để clarify:

```markdown
## Discovery Questions

1. **Problem Space**
   - What problem are you trying to solve?
   - Who has this problem?
   - How are they solving it today?

2. **Target Users**
   - Who will use this app?
   - What's their technical proficiency?
   - How many users (scale)?

3. **Core Features**
   - What's the #1 must-have feature?
   - What features are nice-to-have?
   - Any existing tools you want to integrate?

4. **Constraints**
   - Budget/timeline?
   - Technical constraints (platform, stack)?
   - Compliance (GDPR, security)?

5. **Success Metrics**
   - How do you measure success?
   - What's the MVP definition?
```

**Example Conversation:**

```
AI: What problem are you trying to solve?
User: Quản lý Excel spreadsheet cho 30 phòng trọ rất lộn xộn!

AI: Who are the main users?
User: Tôi (chủ trọ) và 1 nhân viên

AI: What's the #1 feature you need?
User: Tạo hóa đơn tự động hàng tháng

AI: Any existing tools you're using?
User: Excel, Zalo để nhắn khách

AI: What's your budget/timeline?
User: DIY project, có 2 tháng để làm
```

### Bước 2: Synthesize Insights

AI tổng hợp thành structured brief:

```markdown
# Brief: Property Management App for Small Landlords

## Problem Statement
Small landlords (5-50 properties) struggle with manual Excel-based management:
- Error-prone invoice calculation
- Difficult to track payment history
- No centralized communication with tenants
- Time-consuming monthly routine (~10 hours/month)

## Target Users

### Primary: Small Landlord (Chu Trọ)
- Age: 35-55
- Tech proficiency: Basic (can use Excel, Zalo)
- Pain points: Manual calculations, payment tracking
- Success metric: Reduce admin time from 10h → 2h/month

### Secondary: Property Manager (Nhân Viên)
- Age: 25-35
- Tech proficiency: Medium
- Pain points: Repetitive data entry
- Success metric: Faster invoice creation

## Core Features (Prioritized)

### MVP (Must-Have)
1. **Bulk Invoice Creation**
   - Input: Electric/water readings for all rooms
   - Output: Auto-generated invoices with calculations
   - Why: #1 pain point (10h → 1h)

2. **Payment Tracking**
   - Mark invoices as paid/unpaid
   - Payment history per tenant
   - Why: Stop losing track of who paid

3. **Tenant Database**
   - Basic info (name, phone, room, contract dates)
   - Why: Stop searching through Excel

### v2 (Nice-to-Have)
4. **SMS/Zalo Integration**
   - Send invoice reminders
   - Why: Current manual process via Zalo

5. **Expense Tracking**
   - Maintenance costs, utilities
   - Why: Track profitability

### Out of Scope (v1)
- ❌ Tenant mobile app (too complex for MVP)
- ❌ Online payment gateway (manual for now)
- ❌ Multi-user roles (only 2 users)

## Success Metrics
- **Adoption:** 100% of properties migrated from Excel within 1 month
- **Time Saved:** Admin time reduced from 10h → <3h/month
- **Accuracy:** <1% invoice calculation errors
- **Usability:** Property manager can use without training

## Technical Constraints
- **Budget:** Self-funded DIY project
- **Timeline:** 2 months to MVP
- **Platform:** Web app (desktop-first, used in office)
- **Deployment:** Can be localhost or cloud (flexible)

## Competitive Landscape
- **Excel:** Current solution (free, flexible but error-prone)
- **Property Management SaaS:** Too expensive ($50/month), too complex
- **Custom Solution:** Fits exact needs, owned data

## Next Steps
1. Run `/analyze` with this BRIEF.md
2. Create PRD with detailed requirements
3. Estimate effort (should fit 2-month timeline)
```

### Bước 3: Validate Assumptions

AI challenges assumptions:

```markdown
## Assumptions to Validate

1. **Assumption:** Users prefer web app over mobile
   - **Why important:** Affects platform choice
   - **How to validate:** Ask users directly

2. **Assumption:** Manual payment tracking is acceptable (no Stripe)
   - **Why important:** Simplifies MVP
   - **Validation:** Confirm with tenant (how they prefer to pay
)

3. **Assumption:** 2 months is enough
   - **Why important:** Timeline feasibility
   - **Validation:** Get rough estimate after `/analyze`
```

### Bước 4: Feature Prioritization

AI uses **MoSCoW** method:

| Feature | Must Have | Should Have | Could Have | Won't Have |
|---------|-----------|-------------|------------|------------|
| Invoice Creation | ✅ | | | |
| Payment Tracking | ✅ | | | |
| Tenant Database | ✅ | | | |
| SMS Reminders | | ✅ | | |
| Expense Tracking | | ✅ | | |
| Tenant App | | | | ✅ |
| Payment Gateway | | | ✅ | |

---

## 📊 Example Output

AI creates `BRIEF.md`:

```markdown
# Brief: Property Management MVP

## Executive Summary
Build a web-based property management tool for small landlords (5-50 properties) to replace error-prone Excel workflows. Focus on bulk invoice creation and payment tracking.

**Timeline:** 2 months  
**Users:** 2 (landlord + manager)  
**Platform:** Web (desktop-first)

## Problem
- Current solution: Excel spreadsheets
- Pain points: Manual calculations (10h/month), payment tracking errors
- Impact: Lost time, occasional revenue loss from forgotten payments

## Solution
Lightweight web app with:
1. Automated invoice generation
2. Payment tracking dashboard
3. Tenant database

## Success Criteria
- 100% adoption within 1 month
- Admin time: 10h → <3h/month
- Zero calculation errors

## Out of Scope (v1)
- Mobile app
- Online payments
- Multi-tenancy

---

**Ready for next step:** Run `/analyze BRIEF.md` to create PRD
```

---

## 💡 Best Practices

### Ask Open-Ended Questions
- ✅ "What problem are you solving?"
- ❌ "Do you want feature X?" (leading question)

### Challenge Assumptions
- "You said mobile app, but who will use it on mobile?"
- "Is online payment really needed for MVP?"

### Prioritize Ruthlessly
- MVP should have 3-5 core features MAX
- Everything else → v2, v3

### Validate Metrics
- ✅ "Reduce time from 10h → 3h" (measurable)
- ❌ "Make it easier" (vague)

---

## 🛠️ AI Agent Instructions

When `/brainstorm` is invoked:

### Phase 0 Detection (Auto-Trigger)
- **IF** user provides a GitHub URL or local repo path → Run **Phase 0: REPO MINING** first
  - Scan the external repo (README, package.json, folder structure)
  - Generate Insight Card → `docs/research/repos/[repo-name]-insight.md`
  - APPEND entry to `docs/research/repos/_registry.md`
  - Then continue to Phase 1 with insights loaded

### Standard Flow
1. **Ask discovery questions** (5-10 questions)
2. **Listen actively** (understand pain points, not just features)
3. **Synthesize** into problem statement
4. **Prioritize features** (MoSCoW method)
5. **Challenge assumptions** ("Do you really need X?")
6. **Generate output** → `docs/brainstorm/[name]-[date].md` (**NEVER** project root)
7. **Suggest next step** (usually `/analyze`)

### 🚨 Safety Rules (Mandatory)
- **NEVER** overwrite Master files (`.brain`, `project-brief.md`, `prd.md`, etc.)
- **ALWAYS** check if output file exists before writing → backup if yes
- **ALWAYS** save output to `docs/brainstorm/` (not project root — Global Rule 1)
- **APPEND ONLY** to `docs/research/repos/_registry.md` (never overwrite)

**Golden Rule:** Help user discover what they NEED, not just what they WANT.

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Idea Refinement | `cm-brainstorm-idea` | Synthesis Phase |
| UX Focus | `cm-ux-master` | Discovery |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Brainstorming shallow details instead of core user problems
- Ideation session without convergence phase (just listing endless features)
- "Yes man" behavior: accepting every user feature request without pushing back
- Not having a clear "Not Doing" (Out of Scope) list

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "Let's list all features" | Listing features is easy, defining the real problem is hard. Always define problem first. |
| "We can just add it later" | Every feature adds weight. Only add things that solve the core problem right now. |

### ✅ Verification Checklist
- [ ] Is the core problem statement clearly defined?
- [ ] Is there a clear target audience?
- [ ] Are out-of-scope items explicitly listed?
- [ ] Are success metrics objectively measurable?
