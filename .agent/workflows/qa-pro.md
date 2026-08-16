---
description: QA Pro - Full test generation + quality gate (Forgewright-powered)
---

# /qa-pro - QA Pro (Full Test + Quality Gate)

## 🎯 Mục Đích

Lệnh `/qa-pro` cung cấp quy trình QA toàn diện **mạnh hơn `/qa`**:
- Tự động **tạo và chạy test** (unit, integration, e2e, performance, contract, visual)
- Chấm điểm **quality gate + coverage**
- So sánh với **brownfield context** (nếu có)
- Tự động **tạo test plan + report + traceability**

Nó được thiết kế để hoạt động dựa trên engine **ABI QA** (qa-engineer skill). Nếu engine không khả dụng, nó sẽ **fallback về `/qa`** và thêm một số bước bổ sung.

## 🔧 Cách sử dụng

```bash
/qa-pro              # Full QA pipeline (tiêu chuẩn Forgewright)
/qa-pro --quick      # Chạy nhanh (tương tự /qa) nhưng vẫn ghi nhận QA plan
```

## 🧩 Quy Trình (Conceptual)

1. **Detect context**
   - Nếu có `.forgewright/codebase-context.md` hoặc `integrations/forgewright/` → bật Full QA
   - Nếu không, fallback sang `/qa` + `/audit` + `/optimize`

2. **Phân tích (Test Planning)**
   - Xây test plan (what to test, scope, coverage targets)
   - Ghi lại plan vào `.forgewright/qa-engineer/test-plan.md`

3. **Chạy The 6-Layer Quality Gate (cm-test-gate)**
   - `Layer 1`: **Environment Check** (Kiểm tra package.json/requirements.txt, dependency audit).
   - `Layer 2`: **Security Scanner** (Quét secret lộ lọt, prompt injection pattern, block `.env`).
   - `Layer 3`: **Validation** (Bắt buộc đồng bộ key i18n, quét lỗi vỡ thẻ HTML, schema strictness).
   - `Layer 4`: **Test Execution** (Chạy Unit/Integration/E2E test).
   - `Layer 5`: **Quality Metrics** (Linting, complexity, test coverage threshold).
  - `Layer 6`: **Alignment Check (Architecture vs Code)** - Tích hợp toàn bộ sức mạnh của `/review`:
     - Đối chiếu chéo mã nguồn vừa implement với PRD/Plan/Story.
     - Checklist: Acceptance Criteria, Data Schema, Security Guardrails.
     - Phát hiện Gap (Gap/Xung đột nghiệp vụ, missing Acceptance Criteria) và đề xuất lệnh `replace_file_content` vá ngay lập tức.

4. **Chấm Điểm & Output**
   - Tính điểm: Nếu bất kỳ Layer nào trong 6 Layer trên (đặc biệt là Security & Alignment) fail -> “QA FAILED” lập tức chặn merge.
   - Output artifacts lưu tại `.forgewright/qa-engineer/` (plan, report, findings).

## 🔁 Khi nào dùng

- Chạy trước khi merge vào main (pre-merge gate)
- Release candidate (phòng tránh regression)
- Khi muốn có **bản QA report có thể compare** qua từng lần chạy

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Full gate | `cm-test-gate` ⚡BẮT BUỘC | Full |
| Quality | `cm-quality-gate` ⚡BẮT BUỘC | All Gates |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Bỏ qua Quality Gates báo đỏ để force merge
- Chạy QA pro với testing coverage dưới threshold
- Phớt lờ security layer

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "The missing coverage is on getters/setters" | Low coverage thresholds normalize slipping standards. Enforce the gate. |

### ✅ Verification Checklist
- [ ] Did all 5 layers of the Quality Gate pass?
- [ ] Is the generated Test Plan documented?