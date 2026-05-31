---
description: Lưu Trữ Context - Enhanced Brain Save
---

# /save-brain - Lưu Context Dự Án

## 🎯 Mục Đích
Lưu toàn bộ project context vào file `.brain` để AI không bao giờ "mất trí nhớ".

## 📖 Diễn Giải
**Infinite Memory System**: Cho phép bạn:
- Clear chat history mà không mấất context
- Onboard dev mới instantly
- Resume project sau vài tháng
- Share context giữa nhiều AI agents

## 🔧 Cách Sử Dụng
```
/save-brain
/save-brain --full  # Include code snippets
```

## 📋 Được Lưu

### `.brain` File Structure
```json
{
  "metadata": {
    "project_name": "NhaTot PMS",
    "version": "1.0.0",
    "last_updated": "2026-01-15T18:00:00Z",
    "phase": "implementation"
  },
  
  "analysis": {
    "problem_statement": "Chủ nhà quản lý nhà trọ bằng Excel, khó track công nợ",
    "target_users": ["Landlords với 5-50 phòng", "Tech-savvy, 25-45 tuổi"],
    "success_metrics": {
      "primary": "Giảm 50% thời gian quản lý hàng tháng",
      "kpi1": "1000 active landlords trong 6 tháng",
      "kpi2": "Churn rate < 15%"
    },
    "must_have_features": [
      "Property & room management",
      "Contract điện tử", 
      "Invoice auto-generation",
      "Payment tracking"
    ],
    "constraints": [
      "Must work offline (3G yếu ở Việt Nam)",
      "Must support Vietnamese",
      "Budget: $5000 for MVP"
    ]
  },
  
  "planning": {
    "total_epics": 4,
    "total_stories": 28,
    "current_sprint": 3,
    "sprint_velocity": 22,
    "critical_path": ["#001", "#002", "#005", "#007"]
  },
  
  "architecture": {
    "pattern": "monolithic",
    "tech_stack": {
      "frontend": "React + TypeScript + Vite",
      "backend": "Node.js + Express + TypeScript",
      "database": "PostgreSQL",
      "cache": "Redis",
      "storage": "Supabase Storage",
      "deployment": "Railway"
    },
    "database_tables": [
      "users", "properties", "rooms", "contracts",
      "invoices", "invoice_items", "tenants"
    ],
    "key_apis": [
      "POST /v1/invoices/bulk",
      "GET /v1/contracts?property_id=X",
      "PATCH /v1/invoices/:id/payment"
    ]
  },
  
  "implementation": {
    "completed_stories": ["#001", "#002", "#003", "#010"],
    "in_progress": ["#005", "#011"],
    "blocked": [],
    "test_coverage": 85.2,
    "known_issues": [
      {
        "severity": "medium",
        "description": "Invoice bulk API p99 latency > 1s",
        "mitigation": "Add DB indexes"
      }
    ]
  },
  
  "decisions": [
    {
      "date": "2026-01-10",
      "decision": "Use UUID instead of auto-increment IDs",
      "rationale": "Security + distributed systems ready",
      "alternatives_considered": ["ULID", "Auto-increment"]
    },
    {
      "date": "2026-01-12",
      "decision": "Soft delete for invoices",
      "rationale": "Legal requirement (lưu hóa đơn 10 năm)"
    }
  ],
  
  "continuity": {
    "active_goal": "Hoàn thành MVP Phase 1",
    "current_task": "Implement Invoice Bulk API",
    "just_completed": "Setup Database Schema",
    "next_actions": ["Write Integration Tests for Bulk API"]
  },
  
  "learnings": [
    {
      "issue": "Duplicate invoices created during high concurrency",
      "cause": "Missing composite unique constraint",
      "prevention": "Always add unique constraint cho (contract_id, year, month) để tránh duplicate",
      "scope": "database/invoices"
    },
    {
      "issue": "Vietnamese search returns poor results",
      "cause": "Default B-Tree index used for full-text search",
      "prevention": "Vietnamese full-text search cần GIN index với custom config",
      "scope": "database/search"
    }
  ],
  
  "dependencies": {
    "external_services": [
      "SendGrid (email)",
      "Stripe (payment)",
      "Google Maps API (location)"
    ],
    "critical_packages": [
      "express@4.18",
      "prisma@5.0",
      "zod@3.22"
    ]
  },
  
  "team": {
    "members": [
      { "name": "User", "role": "Product Owner + Fullstack Dev" }
    ],
    "working_hours": "Evenings + weekends (side project)"
  }
}
```

### Linked Documents

`.brain` file chỉ là summary, full details ở:
- `docs/analysis/project-brief.md` - Product Brief
- `docs/planning/prd.md` - Requirements
- `docs/architecture/system-design.md` - Architecture
- `docs/stories/sprint-plan.md` - Implementation plan
- `docs/qa/qa-report-latest.md` - QA status

## 📖 Cách Dùng Brain File

### Restore Context
```
/recap
```
AI sẽ đọc `.brain` và load lại toàn bộ context.

### Share với Team
```bash
# Dev mới join project
git clone repo
cat .brain  # Hiểu ngay project đang ở đâu
/recap      # AI explain chi tiết
```

### Resume sau Break
```
User: "Tôi đã nghỉ 3 tháng, giờ quay lại project này, đang ở đâu rồi?"
AI: /recap
→ AI summary: "Dự án đang ở Sprint 3, đã complete auth + CRUD.
   Đang implement Invoice API (#005).
   Test coverage 85%, ready to deploy MVP sau 2 sprints."
```

---

## 🛠️ AI Instructions

<details>
<summary>Implementation</summary>

When `/save-brain` is invoked:

> 🚨 **[QUY TRÌNH LƯU BRAIN BẮT BUỘC (ANTI-AMNESIA) - MENTAL MERGE]**
>
> Để tránh làm hỏng cú pháp phân tầng của JSON, AI **NGHIÊM CẤM** dùng `replace_file_content` (dễ gây lỗi thiếu ngoặc {}).
> Thay vào đó, AI **ĐƯỢC KHIẾN KHÍCH** dùng `write_to_file(Overwrite=true)`. 
>
> **NHƯNG PHẢI TUÂN THỦ CHẶT CHẼ 3 BƯỚC VẬT LÝ:**
> 1. **ĐỌC BẰNG MỌI GIÁ:** Chạy tool `view_file` để lưu cấu trúc JSON cũ của `.brain` vào RAM. CẤM tạo file mới mà bỏ qua bước này.
> 2. **HỢP NHẤT TƯ DUY (Mental Merge):** Sinh ra khối JSON mới, trong đó BẮT BUỘC BÊ NGUYÊN XI các bản ghi lịch sử của những block mảng array (`completed_stories`, `decisions`, `learnings`, `known_issues`) từ file cũ nối cùng dữ kiện mới. CẤM để rớt dữ kiện quá khứ.
> 3. **GHI ĐÈ AN TOÀN:** Lưu cục JSON hoàn hảo đó xuống đè lên file `.brain`.
>
>
> **TÍCH HỢP BẮT LỖI (Error Capture Protocol):**
> 4. Khi chạy `/save-brain` sau một debugging session, AI TỰ ĐỘNG phân tích lỗi vừa giải quyết thành object (issue → cause → prevention) và push vào mảng `learnings`.
> 5. Cập nhật `continuity` block (active_goal, current_task, next_actions) để lưu context hiện tại.
1. **Scan project files**:
   - `docs/analysis/*.md`
   - `docs/planning/*.md`
   - `docs/architecture/*.md`
   - `docs/stories/*.md`
   - `docs/qa/*.md`
   
2. **Extract key information**:
   - From Product Brief: Goals, users, metrics, constraints
   - From PRD: Epics, stories, NFRs
   - From Architecture: Tech stack, DB schema, API contracts
   - From Stories: Sprint progress, velocity
   - From QA: Test coverage, known issues

3. **Create/Update `.brain` file** với structure ở trên

4. **Summary generation**:
   ```json
   {
     "summary_one_liner": "Property Management SaaS cho landlords, hiện đang Sprint 3/6, MVP ready Q2 2026",
     "next_milestone": "Complete Invoice API + UI (Sprint 3)",
     "blockers": "None",
     "health_status": "green"
   }
   ```

5. **Notify user**:
   ```
   ✅ Brain saved successfully!
   📊 Project: NhaTot PMS (Sprint 3/6)
   📈 Progress: 14/28 stories complete (50%)
   🧪 Test Coverage: 85.2%
   🚀 Next: Complete Invoice API
   ```

### Update Strategy
- **Auto-save**: Sau mỗi major milestone (sprint end, phase change)
- **Manual save**: User chạy `/save-brain`
- **Smart diff**: Chỉ update phần thay đổi, keep old decisions

</details>


### 🧠 Bước bổ sung: Merge Working Memory (cm-continuity)
Nếu tồn tại `.cm/learnings.json`:
  → Đọc toàn bộ learnings có status="active"
  → Merge vào .brain.learnings[] (tránh duplicate)
Nếu tồn tại `.cm/decisions.json`:
  → Merge vào .brain.decisions[]
