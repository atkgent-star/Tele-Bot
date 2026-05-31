---
description: Requirement Verification - Kiểm Tra Đáp Ứng Yêu Cầu
---

# /verify-req - PRD Compliance Checker

## 🎯 Mục Đích
Kiểm tra code hiện tại đã đáp ứng đúng và đủ các yêu cầu trong PRD (Product Requirement Document) hoặc User Stories chưa.

## 📖 Diễn Giải
AI đóng vai **Product Owner (PO)** hoặc **BA** để nghiệm thu sản phẩm:
1. Đọc Requirements (PRD/Stories).
2. Quét Codebase hiện tại.
3. So sánh đối chiếu từng yêu cầu.
4. Báo cáo:
   - ✅ Hoàn thành (Implemented)
   - ⚠️ Một phần (Partial)
   - ❌ Chưa làm (Missing)
   - ❓ Sai lệch (Deviation)

## 🔧 Cách Sử Dụng

```bash
/verify-req                   # Kiểm tra với PRD mặc định (.brain/docs/PRD.md)
/verify-req --story <id>      # Kiểm tra 1 story cụ thể
/verify-req --path <prd-file> # Kiểm tra với file PRD chỉ định
```

## 📋 Quy Trình Thực Hiện

### Bước 1: Thu Thập Yêu Cầu (Requirements Gathering)
AI tìm và đọc các nguồn yêu cầu:
- `.brain/docs/PRD.md` (Ưu tiên 1)
- `.brain/docs/requirements.md`
- `.agent/workflows/stories/*.md`

### Bước 2: Phân Tích Code (Code Analysis)
AI quét cấu trúc dự án:
- `src/components`: Kiểm tra UI components
- `src/features` / `src/services`: Kiểm tra logic
- `src/api`: Kiểm tra integration points

### Bước 3: Đối Chiếu (Verification Matrix)
Tạo ma trận so sánh:

| Requirement ID | Requirement Description | Code Location | Status | Notes |
|----------------|-------------------------|---------------|--------|-------|
| REQ-01 | User login via Google | `src/auth/GoogleLogin.tsx` | ✅ PASS | implemented |
| REQ-02 | Export Invoice to PDF | - | ❌ FAIL | Not found |
| REQ-03 | Admin Dashboard Chart | `src/admin/Dashboard.tsx` | ⚠️ PARTIAL | UI only, no logic |

### Bước 4: Tạo Báo Cáo
Tạo file báo cáo `docs/reports/verification-report-[date].md` và tóm tắt ra màn hình.

## 💡 AI Agent Instructions

1. **Locate Requirements**: Search for `PRD.md` or similar in `.brain/` folder. If verification targets a specific story, read that story file.
2. **Understand Intent**: Extract key "MUST HAVE" criteria from the text.
3. **Verify Implementation**:
   - Use `find_file` to look for relevant filenames.
   - Use `read_file` to check for specific functions/classes mentioned in requirements.
   - Don't just check file existence; check for *logic* (e.g., if req says "Validation", check for validation code).
4. **Report Findings**: Be strict. If you can't find evidence, mark as FAIL or WARNING.

---

**Ví dụ Báo Cáo:**

## 📊 Verification Result: 85% Compliant

### 🟢 Completed
- [x] Login Screen (src/components/Login.tsx)
- [x] Data Sync (src/services/sync.ts)

### 🔴 Missing
- [ ] Offline Mode (No caching logic found in SW or LocalStorage)
- [ ] Dark Mode Support (Tailwind 'dark' class not used)

### 💡 Recommendation
> "Tính năng Offline Mode là yêu cầu cốt lõi nhưng chưa thấy triển khai. Cần ưu tiên làm ngay ở Sprint tiếp theo."

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Kiểm tra code | `—` (Khả năng nội tại) | — |

**Nạp**: Workflow tự xử lý (Self-sufficient), không trigger external skill.

### 🚩 Red Flags
- QA requirement lướt qua bằng mắt thay vì tìm file
- "Có chữ Offline trong file" kết luận luôn là có tính năng

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "The feature is mostly done, I'll count it as PASS" | QA must be binary. If it's missing critical logic, it's PARTIAL or FAIL. |

### ✅ Verification Checklist
- [ ] Are missing/partial features strictly reported?
