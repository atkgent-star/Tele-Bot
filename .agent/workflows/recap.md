---
description: Khôi Phục Context - Restore Brain
---

# /recap - Khôi Phục Project Memory

## 🎯 Mục Đích
Load lại toàn bộ project context từ `.brain` file.

## 📖 Diễn Giải
Sau khi chạy `/save-brain`, bạn có thể:
- Clear chat history
- Close IDE, quay lại sau 3 tháng
- Switch sang AI agent khác

Chạy `/recap` và AI sẽ nhớ lại mọi thứ.

## 🔧 Cách Sử Dụng
```
/recap
/recap --detailed  # Include technical specs
```

## 📋 Output Example

```markdown
# Project Recap: NhaTot PMS

## 📊 Project Overview
- **Name**: NhaTot - Property Management System
- **Type**: SaaS Web Application
- **Phase**: Implementation (Sprint 3/6)
- **Status**: 🟢 On Track

## 🎯 Mission
Giúp chủ nhà quản lý 5-50 phòng trọ dễ dàng hơn, thay thế Excel.
**Goal**: Giảm 50% thời gian quản lý hàng tháng.

## 👥 Target Users
- Landlords, 25-45 tuổi, tech-savvy
- Quản lý 5-50 phòng ở VN
- Pain point: Excel phức tạp, khó track công nợ

## ✅ Must-Have Features (MVP)
1. ✅ User authentication với email verification
2. ✅ Property & Room CRUD
3. 🔄 Contract management (in progress)
4. 🔄 Invoice auto-generation (in progress)
5. ⏳ Payment tracking
6. ⏳ Email notifications

## 🏗️ Tech Stack
- **Frontend**: React + TypeScript + Vite
- **Backend**: Node.js + Express + TypeScript
- **Database**: PostgreSQL
- **Cache**: Redis
- **Deploy**: Railway

## 📈 Progress
- **Completed**: 14/28 stories (50%)
- **Current Sprint**: Sprint 3 (Week 5-6)
- **Sprint Velocity**: 22 points
- **Test Coverage**: 85.2% ✅

### Sprint 3 Focus
- [ ] #005: Invoice Bulk Creation API (8 pts) - In Progress
- [ ] #011: Invoice UI với filters (8 pts) - Not Started
- [ ] #012: Payment tracking (8 pts) - Not Started

## 🔑 Key Architecture Decisions
1. **UUID vs Auto-ID**: Chọn UUID (security + distributed-ready)
2. **Soft Delete**: For invoices (legal requirement: lưu 10 năm)
3. **Offline Mode**: Use service workers + IndexedDB (3G yếu ở VN)

## 🐛 Known Issues
1. **Medium**: Invoice bulk API p99 latency > 1s
   - Mitigation: Add DB index on (contract_id, year, month)
2. **Low**: Email sometimes go to spam
   - Mitigation: Setup SPF/DKIM records

## 🚀 Next Steps
1. Complete Invoice API implementation
2. Add DB indexes for performance
3. Start Invoice UI development
4. Run `/qa` to verify quality

## 📚 Important Documents
- [Product Brief](docs/analysis/project-brief.md)
- [PRD](docs/planning/prd.md)
- [Architecture](docs/architecture/system-design.md)
- [Sprint Plan](docs/stories/sprint-plan.md)

---
*Context loaded from `.brain` file (last updated: 2026-01-15)*
```

---

## 🛠️ AI Instructions

<details>
<summary>Implementation</summary>

When `/recap` is invoked:

1. **Check for `.brain` file** in project root
2. **Parse JSON** và extract all sections
3. **Generate human-readable summary** như example trên
4. **Load context into AI memory** (treat as system prompt append)
5. **Offer to continue**: "Bạn muốn tiếp tục làm gì? (Gợi ý: /implement #005)"

### If `.brain` không tồn tại:
```
❌ Không tìm thấy `.brain` file.
💡 Gợi ý:
- Nếu đây là project mới: Chạy `/init` để khởi tạo
- Nếu đây là project cũ: Chạy `/save-brain` để tạo brain file
```

</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Khôi phục context | `—` (Khả năng nội tại) | — |

**Nạp**: Đọc `.brain` nội tại.

### 🚩 Red Flags
- Bỏ sót `decisions` hoặc `learnings` khi recap
- Tóm tắt máy móc thay vì đưa ra nhận định thực tế

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "I'll just output the raw JSON" | The user needs human-readable context assimilation, not raw dumps. |

### ✅ Verification Checklist
- [ ] Has the AI successfully loaded the context into its memory prompt?
