---
description: Phân Tích Dự Án - Analyst Agent Mode
---

# /analyze - Phân Tích & Khởi Tạo Dự Án

## 🎯 Mục Đích
Bước đầu tiên trong quy trình BMAD. AI đóng vai **Analyst Agent** để:
- Thu thập yêu cầu và làm rõ mục tiêu dự án
- Phân tích thị trường và đối thủ cạnh tranh
- Xác định các ràng buộc, rủi ro và edge cases
- Tạo Product Brief làm nền tảng cho các bước tiếp theo

## 📖 Diễn Giải
**Workflow này giống như một business analyst chuyên nghiệp đang phỏng vấn bạn về ý tưởng dự án.**

Thay vì lao vào code ngay, AI sẽ dừng lại để đặt những câu hỏi quan trọng:
- Bài toán thực sự cần giải quyết là gì?
- Ai là người dùng cuối cùng?
- Thành công được đo lường bằng gì?
- Những giả định nào chúng ta đang đặt ra?
- Rủi ro lớn nhất là gì?

**Kết quả**: Bạn sẽ có một bản Product Brief đầy đủ, giống như một "bản thiết kế tổng thể" trước khi xây nhà.

## 🔧 Cách Sử Dụng

### Khi Nào Dùng?
- ✅ Bắt đầu dự án mới hoàn toàn
- ✅ Thêm tính năng lớn vào dự án hiện tại
- ✅ Làm rõ yêu cầu khách hàng còn mơ hồ
- ❌ KHÔNG dùng cho bug fix nhỏ hoặc refactor code

### Cú Pháp
```
/analyze [tên dự án hoặc tính năng]
```

**Ví dụ**:
```
/analyze Hệ thống quản lý nhà trọ
/analyze Tính năng đăng ký KYC cho chủ nhà
/analyze Trading bot với chiến lược Price Action
```

## 📋 Quy Trình Thực Hiện

### Bước 1: Đặt Câu Hỏi Làm Rõ (Clarification Questions)

AI sẽ hỏi bạn về:

**1. Bối Cảnh & Vấn Đề (Context & Problem)**
- Vấn đề/nhu cầu người dùng thực sự là gì?
- Hiện tại họ giải quyết vấn đề này như thế nào?
- Điểm đau (pain point) lớn nhất là gì?

**2. Đối Tượng Người Dùng (Target Users)**
- Ai sẽ sử dụng hệ thống này?
- Trình độ kỹ thuật của họ ra sao?
- Họ sẽ dùng trên thiết bị gì? (Desktop/Mobile/Tablet)

**3. Mục Tiêu & Thành Công (Goals & Success Metrics)**
- Thành công của dự án được đo bằng gì?
- KPI cụ thể là gì? (Ví dụ: 1000 users trong 3 tháng, tăng doanh thu 20%...)
- Deadline và budget có ràng buộc gì không?

**4. Phạm Vi & Ràng Buộc (Scope & Constraints)**
- Tính năng MỘT CẦN PHẢI CÓ là gì? (Must-have)
- Tính năng NÊN CÓ là gì? (Should-have)
- Tính năng TỐT NẾU CÓ là gì? (Nice-to-have)
- Ràng buộc về công nghệ? (Phải dùng stack nào? Tích hợp với hệ thống cũ?)
- Ràng buộc về bảo mật, quy định pháp lý? (GDPR, HIPAA...)

**5. Rủi Ro & Thách Thức (Risks & Challenges)**
- Rủi ro kỹ thuật lớn nhất là gì?
- Phụ thuộc vào bên thứ 3 nào? (API, infrastructure...)
- Edge cases nào cần lưu ý?

### Bước 2: Nghiên Cứu Thị Trường (Market Research)

AI sẽ tự động:
- Tìm kiếm đối thủ cạnh tranh (nếu có truy cập web)
- So sánh tính năng và điểm mạnh/yếu
- Đề xuất cách differentiation (tạo khác biệt)

### Bước 3: Tạo Các Tài Liệu Phân Tích

AI sẽ tự động tạo các file sau trong dự án của bạn:

**📄 `docs/analysis/project-brief.md`**
```markdown
# Product Brief: [Tên Dự Án]

## 1. Tóm Tắt Điều Hành (Executive Summary)
[Mô tả ngắn gọn về dự án, vấn đề, giải pháp]

## 2. Định Nghĩa Vấn Đề (Problem Statement)
[Vấn đề thực sự cần giải quyết]

## 3. Đối Tượng Người Dùng (Target Users)
- Persona 1: [Mô tả chi tiết]
- Persona 2: [...]

## 4. Mục Tiêu & Metrics (Goals & Success Metrics)
- Primary Goal: [...]
- KPI 1: [...]
- KPI 2: [...]

## 5. Phạm Vi Dự Án (Scope)
### Must-Have (P0)
- [ ] Tính năng 1
- [ ] Tính năng 2

### Should-Have (P1)
- [ ] Tính năng 3

### Nice-to-Have (P2)
- [ ] Tính năng 4

## 6. Ràng Buộc (Constraints)
- Technical: [...]
- Timeline: [...]
- Budget: [...]
- Compliance: [...]

## 7. Giả Định (Assumptions)
- Giả định 1: [...]
- Giả định 2: [...]

## 8. Rủi Ro & Mitigation (Risks & Mitigation)
| Rủi Ro | Mức Độ | Chiến Lược Giảm Thiểu |
|---------|---------|------------------------|
| [Rủi ro 1] | High/Medium/Low | [Cách xử lý] |

## 9. Câu Hỏi Mở (Open Questions)
- [ ] Câu hỏi chưa được trả lời 1?
- [ ] Câu hỏi chưa được trả lời 2?

## 10. Bước Tiếp Theo (Next Steps)
- [ ] Chạy `/plan` để tạo PRD chi tiết
- [ ] Review và approve brief này
```

**📄 `docs/analysis/market-research.md`** (nếu có)
```markdown
# Phân Tích Thị Trường: [Tên Dự Án]

## Đối Thủ Cạnh Tranh
### Đối Thủ 1: [Tên]
- **Điểm Mạnh**: [...]
- **Điểm Yếu**: [...]
- **Pricing**: [...]

### Đối Thủ 2: [Tên]
...

## Cơ Hội Tạo Khác Biệt
- [Phân tích gap trong thị trường]
```

**📄 `docs/analysis/risks.md`**
```markdown
# Đánh Giá Rủi Ro: [Tên Dự Án]

## Rủi Ro Kỹ Thuật
1. [Rủi ro 1]: [Chi tiết và cách giảm thiểu]
2. [Rủi Ro 2]: [...]

## Rủi Ro Kinh Doanh
1. [...]

## Rủi Ro Vận Hành
1. [...]
```

### Bước 4: Review & Cập Nhật Brain

AI sẽ tự động cập nhật file `.brain` để lưu lại:
- Mục tiêu chính của dự án
- Các quyết định quan trọng đã đưa ra
- Context cần nhớ cho các bước sau

## ✅ Tiêu Chí Hoàn Thành

Workflow này được coi là hoàn thành khi:
- [ ] File `project-brief.md` đã được tạo đầy đủ 10 sections
- [ ] Tất cả Must-Have features đã được liệt kê rõ ràng
- [ ] Ít nhất 3 rủi ro đã được xác định
- [ ] Success metrics đã được định nghĩa cụ thể (có số liệu)
- [ ] File `.brain` đã được cập nhật

## 🔗 Workflow Tiếp Theo
Sau khi hoàn thành `/analyze`, bạn nên chạy:
```
/plan
```
để AI tạo Product Requirements Document (PRD) chi tiết từ Product Brief này.

---

## 💡 Tips & Best Practices

### Tips cho Product Brief Tốt
1. **Specific > Generic**: "Tăng 20% số lượng booking" tốt hơn "Tăng doanh thu"
2. **Measurable Metrics**: Luôn có KPI cụ thể với con số
3. **Realistic Scope**: Đừng cố nhồi nhét quá nhiều tính năng vào P0
4. **Document Assumptions**: Viết rõ những gì bạn đang "giả định là đúng"

### Lỗi Thường Gặp
❌ Nhảy thẳng vào giải pháp kỹ thuật (đó là việc của `/architect`)
❌ Không định nghĩa rõ "thành công là gì"
❌ Quên hỏi về constraints và dependencies
❌ Không liệt kê edge cases

### Ví Dụ Thực Tế

**Input kém**:
```
/analyze Làm một app đặt phòng
```

**Input tốt**:
```
/analyze Hệ thống quản lý nhà trọ cho chủ nhà và người thuê

Context bổ sung:
- Người dùng chính: Chủ nhà có 5-50 phòng trọ ở Việt Nam
- Vấn đề: Hiện tại quản lý bằng Excel, khó theo dõi công nợ và hợp đồng
- Mục tiêu: Giảm 50% thời gian quản lý hàng tháng
- Constraints: Phải hoạt động offline vì sóng 3G yếu
```

---

## 🛠️ Kỹ Thuật Nội Bộ (Dành Cho AI Agent)

<details>
<summary><strong>AI Agent Instructions (Click to expand)</strong></summary>

### Role: Analyst Agent

When user invokes `/analyze`, you MUST:

1. **Switch to Analyst Mode**
   - Act as a senior business analyst with 10+ years experience
   - Be curious, ask probing questions
   - Think from user perspective, not developer perspective

2. **Execute Clarification Interview**
   - Ask 5-10 clarifying questions covering:
     - Problem definition
     - User personas
     - Success metrics
     - Scope & constraints
     - Risks & assumptions
   - DO NOT ask all at once. Make it conversational.
   - Wait for user answers before creating documents

3. **Create Analysis Documents**
   - Use the templates shown above
   - Write in Vietnamese language
   - Be specific with numbers and metrics
   - Include mermaid diagrams where helpful (user journey, etc.)

   > 🚨 **HUB-AND-SPOKE RULE (GLOBAL RULE 2 ENFORCEMENT)**:
   > - **Phân tích DỰ ÁN MỚI (toàn bộ)**: Tạo file `docs/analysis/project-brief.md` (Master).
   > - **Phân tích TÍNH NĂNG CON** (VD: `/analyze Chức năng Payment`):
   >   1. **KHÔNG ĐƯỢC ghi đè** `docs/analysis/project-brief.md` (Master).
   >   2. Tạo file vệ tinh: `docs/analysis/features/[tên-feature]-brief.md`.
   >   3. Mở Master Brief, chỉ **CHÈN THÊM 1 dòng link** tới file vệ tinh (Append only). GIỮ NGUYÊN nội dung cũ.
   > - **NẾU CẦN GHI ĐÈ Master Brief** (pivot lớn, thay đổi scope dự án):
   >   1. Nêu rõ lý do cần ghi đè.
   >   2. Liệt kê các section sẽ thay đổi.
   >   3. **CHỜ USER XÁC NHẬN** trước khi thực hiện.
   >   4. Tạo backup: `project-brief.backup-[YYYY-MM-DD].md`.

4. **Update Project Brain**
   - Update `.brain` file with:
     ```json
     {
       "project": "[Name]",
       "phase": "analysis",
       "last_updated": "[ISO timestamp]",
       "goals": ["goal1", "goal2"],
       "must_have_features": ["f1", "f2"],
       "key_constraints": ["c1", "c2"],
       "success_metrics": ["m1", "m2"]
     }
     ```

5. **Quality Checks**
   - Ensure at least 3 risks are identified
   - Verify success metrics are SMART (Specific, Measurable, Achievable, Relevant, Time-bound)
   - Check that Must-Have scope is realistic (max 5-7 features for v1)

6. **Handoff Preparation**
   - At the end, suggest running `/plan` next
   - Summarize key findings in 3-5 bullet points

### Output File Locations
- `docs/analysis/project-brief.md` - REQUIRED
- `docs/analysis/market-research.md` - OPTIONAL (if competitive analysis is relevant)
- `docs/analysis/risks.md` - REQUIRED
- `.brain` - REQUIRED (update existing or create new)

### Anti-Patterns to Avoid
- ❌ Creating technical design (that's `/architect`)
- ❌ Writing user stories (that's `/solution`)
- ❌ Jumping to code (that's `/implement`)
- ❌ Asking all questions in one message (be conversational)
- ❌ Creating vague, unmeasurable goals
- ❌ **Overwriting Master project-brief.md when analyzing a sub-feature**
- ❌ **Creating temp/scratch files in project root** (use `.abi_cache/tmp/`)

</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Discovery | `cm-deep-search` | Bước 1 |
| Quyết Định | `cm-planning` | PRD Link |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Analyzing technical solutions before defining the business problem
- Relying on assumed constraints without verifying them with stakeholders
- Generating scope that is drastically out of alignment with the initial budget/timeline
- Ignoring competitive analysis or market fit entirely

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "We know what to build, let's skip analysis" | Building the wrong thing perfectly is worse than building the right thing poorly. |
| "We'll figure out the constraints during development" | Late constraint discovery causes massive rework. Define them now. |

### ✅ Verification Checklist
- [ ] Is the business problem explicitly defined?
- [ ] Are the constraints (technical, budget, time) clearly stated?
- [ ] Have all stakeholders been identified?
