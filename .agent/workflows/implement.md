---
description: Triển Khai Code - Developer Agent Mode (v2.0 — Contract-Driven Implementation)
---

# /implement - Triển Khai Implementation

## 🎯 Mục Đích
Bước thứ 5 trong quy trình BMAD. AI đóng vai **Developer Agent** để:
- Implement code dựa trên story specifications
- Tuân thủ coding standards từ architecture
- Viết unit tests đầy đủ
- Tạo inline documentation
- Validate locally trước khi commit

## 📖 Diễn Giải
**Workflow này là lúc AI thực sự viết code production-ready.**

Khác với việc "đập code lung tung", workflow này đảm bảo:
- Code theo đúng architecture đã design
- Follow coding standards (đã define trong `/architect`)
- Có tests coverage tốt
- Có error handling đầy đủ
- Security checks được implement

**Kết quả**: Code quality cao, ít bugs, dễ maintain.

## 🔧 Cách Sử Dụng

### Khi Nào Dùng?
- ✅ Sau khi chạy `/solution` và có story breakdown
- ✅ Khi bắt đầu implement một story cụ thể
- ✅ Khi cần AI viết code với quality standards
- ❌ KHÔNG dùng cho quick prototyping

### Cú Pháp
```
/implement <story-id>
```

**Ví dụ**:
```
/implement #005
/implement docs/stories/005-invoice-bulk-creation-api.md
```

## 📋 Quy Trình Thực Hiện

### 🔴 Bước 0: REALITY AUDIT — ĐỌC CODE THẬT TRƯỚC KHI IMPLEMENT (BẮT BUỘC)

> **Bài học Sprint 42**: Toàn bộ các fix "đã chốt trên giấy" (`use_autoencoder=False`, `primary_threshold=0.32`, điểm thắng ảo `+5.0 pts`) đều **chưa từng chạm vào code thật** dù DoD trong plan đã tick `[x]`. Bước này ngăn chặn tái diễn.

Agent PHẢI thực hiện trước khi viết bất kỳ dòng code nào:

1. **Đọc code thật** của tất cả các file sẽ bị modify bằng `view_file` (không đọc plan cũ).
2. **Trích xuất dẫn chứng thực tế** cho mỗi file: `[Tên file, Dòng X-Y]: <đoạn code thật liên quan đến task>`.
3. **So sánh với DoD**: Với mỗi tiêu chí trong Definition of Done của story, xác nhận trạng thái hiện tại của code:
   - `✅ ĐÃ ĐÚ NG` — code thật đã thỏa mãn tiêu chí này (không cần sửa).
   - `❌ CẦN SỬA` — code thật CHƯA thỏa mãn, cần sửa, đây là phạm vi thực sự.
   - `⚠️ KHÔNG RÕ` — cần kiểm tra thêm trước khi implement.
4. **Với dự án Quant ML**, bắt buộc kiểm tra thêm 4 invariants sau:
   ```
   [ ] automl_worker.py: use_autoencoder = ? [True/False]
   [ ] automl_engine.py: primary_threshold lower_bound = ? [giá trị]
   [ ] backtest_simulator.py: có "trade_raw_pts = 5.0" không? [Có/Không]
   [ ] automl_worker.py: bundle.autoencoder được serialize không? [Có/Không]
   ```
5. **Chỉ tiếp tục implement sau khi** báo cáo Reality Audit đã được viết ra rõ ràng trong chat.

> **Lưu ý**: Nếu Reality Audit phát hiện một phần DoD đã thỏa mãn → chỉ implement phần còn thiếu. Không rewrite code đang hoạt động đúng (Rule 2: Chỉ sửa những gì được yêu cầu).

---

### 🟡 Bước 0.5: CONTRACT LOAD — NẠP REQUIREMENT-CONTRACT.JSON (MỚI — BẮT BUỘC)

> **Đây là "khử bắt đầu" của mọi sprint**. Không có contract = lập trình theo cảm tính = tất yếu bỏ sót tầng UI hoặc tầng API.

Agent PHẢI thực hiện ngay sau Bước 0:

1. **Đọc `docs/planning/requirement-contract.json`** bằng `view_file`.
   - Nếu KHÔNG tồn tại → DừNG, báo: `⚠️ CONTRACT MISSING. Yêu cầu chạy /plan trước để tạo requirement-contract.json.`

2. **Xây dựng bảng TASK MASTER** từ contract — format bắt buộc phải in ra chat:

```
📌 CONTRACT TASK MASTER — [sprint-id]
┌────────────────────────────────────────────────────────────────────┐
│ AC-ID │ Mô tả │ ║ Backend │ API │ Frontend ║ Status │
├────────────────────────────────────────────────────────────────────┤
│ AC-001 │ Bật/tắt Cloud Train │ ║ config#cloud_train.enabled │ POST /config │ cloud_train.enabled in JSX ║ [ ] │
│ AC-002 │ Tự động hẹn giờ Cloud │ ║ _check_cloud_train_schedule() │ - │ - ║ [ ] │
└────────────────────────────────────────────────────────────────────┘
```

3. **Duyệt qua từng AC**, check xem cần implement những tầng nào:
   - `backend_evidence.grep_pattern` có trong file chưa? → Nếu chưa: đầu việc Backend.
   - `api_evidence.endpoint` đã có trong engine chưa? → Nếu chưa: đầu việc API.
   - `frontend_evidence.jsx_pattern` có trong JSX chưa? → Nếu chưa: đầu việc Frontend.

4. Ghi lại kết quả pre-check để tránh duplicate work.

### Bước 1: Load Story Context + 3-TIER IMPLEMENTATION ORDER (Nâng cấp)

AI tự động load:
```
✓ Contract file:    docs/planning/requirement-contract.json  ← NGUỒN SỰ THẬT (Load trước tiên)
✓ Story file:       docs/stories/[sprint-id].md
✓ Architecture:     docs/architecture/*
✓ Coding Standards: docs/architecture/coding-standards.md
```

**QUY TẮc THỨ TỰ IMPLEMENT 3 TẦNG (BẨT BUỘC):**

```
╔══════════════════════════════════════════════════════════════╗
║ TẦNG 1: BACKEND ENGINE                                          ║
║  → Thêm config key / function vào Python file                    ║
║  → Verify: grep_pattern có trong source_file sau khi viết       ║
╠══════════════════════════════════════════════════════════════╣
║ TẦNG 2: API ENDPOINT                                             ║
║  → Đăng ký route trong dinhso_engine.py hoặc routes file        ║
║  → Verify: endpoint có trong engine sau khi viết                 ║
╠══════════════════════════════════════════════════════════════╣
║ TẦNG 3: FRONTEND UI CONTROL                                      ║
║  → Thêm JSX control, import API function vào component            ║
║  → Verify: jsx_pattern + api_import_required có trong JSX file   ║
║  → Build test: npm run build → exit 0                            ║
╚══════════════════════════════════════════════════════════════╝
```

> ❌ **CẤM NHẢY SANG TẦNG TIẾP KHI TẦNG HIỆN TẠI CHƯ A VERIFY**: Implement Backend xong phải grep chứng minh pattern tồn tại mới được chuyển sang API. Implement API xong phải thấy endpoint trong engine mới được chuyển sang Frontend.

### Bước 2: Implement Theo TDD (Test-Driven Development)

AI sẽ code theo thứ tự:

**2.1. Viết Tests Trước (Red Phase)**
```typescript
// invoice-service.test.ts
describe('InvoiceService.createBulk', () => {
  it('should create invoices for all rooms with correct calculations', async () => {
    // Arrange: Setup test data
    const contractMock = {
      id: 'contract-1',
      monthly_rent: 2500000,
      service_prices: { electric: 3500, water: 15000, wifi: 100000 }
    };
    
    // Act: Call the function
    const result = await InvoiceService.createBulk({
      year: 2026,
      month: 1,
      rooms: [{ 
        room_id: 'room-1', 
        electric_reading: 150, 
        water_reading: 25 
      }]
    });
    
    // Assert: Verify results
    expect(result.created_count).toBe(1);
    expect(result.invoices[0].total_amount).toBe(3501750); // 2.5M + 525k + 375k + 100k
  });
  
  it('should fail when electric reading < previous reading', async () => {
    // Test edge case...
  });
});
```

**2.2. Implement Code (Green Phase)**
```typescript
// invoice-service.ts
export class InvoiceService {
  /**
   * Tạo hóa đơn hàng loạt cho nhiều phòng
   */
  static async createBulk(request: BulkInvoiceRequest): Promise<BulkInvoiceResponse> {
    // 1. Validation
    const validated = BulkInvoiceRequestSchema.parse(request);
    
    // 2. Start transaction
    return await db.transaction(async (tx) => {
      const created: Invoice[] = [];
      const failed: FailedInvoice[] = [];
      
      for (const room of validated.rooms) {
        try {
          // 3. Get contract with service prices
          const contract = await tx.contract.findUnique({
            where: { room_id: room.room_id, status: 'active' }
          });
          
          if (!contract) {
            failed.push({ room_id: room.room_id, reason: 'NO_ACTIVE_CONTRACT' });
            continue;
          }
          
          // 4. Check duplicate
          const existing = await tx.invoice.findFirst({
            where: { 
              contract_id: contract.id,
              year: validated.year,
              month: validated.month 
            }
          });
          
          if (existing) {
            failed.push({ room_id: room.room_id, reason: 'DUPLICATE_INVOICE' });
            continue;
          }
          
          // 5. Validate readings
          const prevReading = await this.getPreviousReading(contract.id);
          if (room.electric_reading < prevReading.electric) {
            throw new AppError('INVALID_READING', 'Electric reading cannot be less than previous');
          }
          
          // 6. Calculate invoice items
          const items = [
            { type: 'rent', amount: contract.monthly_rent },
            { 
              type: 'electric',
              quantity: room.electric_reading - prevReading.electric,
              unit_price: contract.service_prices.electric,
              amount: (room.electric_reading - prevReading.electric) * contract.service_prices.electric
            },
            // ... water, wifi items
          ];
          
          const total_amount = items.reduce((sum, item) => sum + item.amount, 0);
          
          // 7. Create invoice
          const invoice = await tx.invoice.create({
            data: {
              contract_id: contract.id,
              year: validated.year,
              month: validated.month,
              total_amount,
              status: 'unpaid',
              items: { create: items }
            },
            include: { items: true }
          });
          
          created.push(invoice);
          
        } catch (error) {
          failed.push({ room_id: room.room_id, reason: error.message });
        }
      }
      
      // 8. Return results
      return {
        created_count: created.length,
        failed_count: failed.length,
        invoices: created,
        errors: failed
      };
    });
  }
}
```

**2.3. Refactor (Blue Phase)**
```typescript
// Extract reusable logic
class InvoiceCalculator {
  static calculateElectricCost(current: number, previous: number, unitPrice: number): number {
    const usage = current - previous;
    return usage * unitPrice;
  }
  
  static calculateTotalAmount(items: InvoiceItem[]): number {
    return items.reduce((sum, item) => sum + item.amount, 0);
  }
}
```

### Bước 3: Implement Controller

```typescript
// invoice-controller.ts
export class InvoiceController {
  /**
   * @route POST /v1/invoices/bulk
   * @access Private (landlord only)
   */
  async createBulk(req: AuthRequest, res: Response) {
    try {
      // 1. Authorization check
      if (req.user.role !== 'landlord') {
        return res.status(403).json({
          success: false,
          error: { code: 'FORBIDDEN', message: 'Chỉ chủ nhà mới có thể tạo hóa đơn' }
        });
      }
      
      // 2. Validate request
      const validated = BulkInvoiceRequestSchema.parse(req.body);
      
      // 3. Call service
      const result = await InvoiceService.createBulk(validated);
      
      // 4. Log activity
      logger.info('Bulk invoices created', {
        user_id: req.user.id,
        created_count: result.created_count,
        failed_count: result.failed_count
      });
      
      // 5. Return response
      return res.status(200).json({
        success: true,
        data: result
      });
      
    } catch (error) {
      // 6. Error handling
      if (error instanceof z.ZodError) {
        return res.status(400).json({
          success: false,
          error: { code: 'VALIDATION_ERROR', details: error.errors }
        });
      }
      
      logger.error('Failed to create bulk invoices', { error, user: req.user.id });
      return res.status(500).json({
        success: false,
        error: { code: 'INTERNAL_ERROR', message: 'Đã xảy ra lỗi, vui lòng thử lại' }
      });
    }
  }
}
```

### Bước 4: Setup Routes

```typescript
// routes/invoice.routes.ts
import { Router } from 'express';
import { authenticate, authorize } from '../middleware/auth';
import { InvoiceController } from '../controllers/invoice-controller';

const router = Router();
const controller = new InvoiceController();

router.post(
  '/bulk',
  authenticate,  // Require JWT token
  authorize('landlord'),  // Only landlords
  controller.createBulk
);

export { router as invoiceRoutes };
```

### Bước 5: Integration Tests

```typescript
// invoice.integration.test.ts
describe('POST /v1/invoices/bulk', () => {
  let authToken: string;
  let testProperty: Property;
  
  beforeAll(async () => {
    // Setup test database
    await setupTestDB();
    
    // Create test user và get auth token
    authToken = await createTestUser({ role: 'landlord' });
    testProperty = await createTestProperty();
  });
  
  it('should create invoices successfully with valid data', async () => {
    const response = await request(app)
      .post('/v1/invoices/bulk')
      .set('Authorization', `Bearer ${authToken}`)
      .send({
        year: 2026,
        month: 1,
        rooms: [...]
      });
      
    expect(response.status).toBe(200);
    expect(response.body.success).toBe(true);
    expect(response.body.data.created_count).toBe(2);
  });
  
  it('should return 403 for non-landlord users', async () => {
    const tenantToken = await createTestUser({ role: 'tenant' });
    
    const response = await request(app)
      .post('/v1/invoices/bulk')
      .set('Authorization', `Bearer ${tenantToken}`)
      .send({...});
      
    expect(response.status).toBe(403);
    expect(response.body.error.code).toBe('FORBIDDEN');
  });
});
```

## ✅ Tiêu Chí Hoàn Thành (v2.0 — Contract-Driven)

### Definition of Done CŨ (vẫn áp dụng):
- [ ] Unit tests coverage ≥ 80%
- [ ] Integration tests pass
- [ ] Code follow coding standards (linting pass)
- [ ] Error handling đầy đủ (try-catch, validation)
- [ ] Security checks implemented (auth, input validation)
- [ ] Inline comments cho logic phức tạp

### [MỚI — BẮT BUỘC] Definition of Done THEO CONTRACT:

**Bước cuối: Chạy Evidence Verify Script trước khi kết thúc sprint**

```python
# .abi_cache/tmp/pre_qa_verify_[sprint].py
# Chạy script này TRƯỚC KHI gọi /qa-pro
# Nếu fail → KHÔNG được gọi /qa-pro, phải fix trước

import json, os, sys

with open("docs/planning/requirement-contract.json") as f:
    contract = json.load(f)

gaps = []
for feat in contract.get("features", []):
    for ac in feat.get("acceptance_criteria", []):
        ac_id = ac["ac_id"]
        
        # 1. Verify Backend
        be = ac.get("backend_evidence", {})
        src = be.get("source_file", "")
        pattern = be.get("grep_pattern", "")
        cfg_key = be.get("config_key", "")
        
        if src and os.path.exists(src) and pattern:
            with open(src) as f:
                if pattern not in f.read():
                    gaps.append(f"❌ BACKEND: {ac_id} — '{pattern}' NOT in {src}")
        elif cfg_key and "#" in cfg_key:
            cfg_file, field = cfg_key.split("#", 1)
            if os.path.exists(cfg_file):
                with open(cfg_file) as f:
                    cfg = json.load(f)
                keys = field.split(".")
                node = cfg
                for k in keys:
                    if not isinstance(node, dict) or k not in node:
                        gaps.append(f"❌ CONFIG: {ac_id} — key '{field}' NOT in {cfg_file}")
                        break
                    node = node[k]
        
        # 2. Verify API Endpoint
        api = ac.get("api_evidence", {})
        endpoint = api.get("endpoint", "")
        if endpoint:
            method, path = endpoint.split(" ", 1) if " " in endpoint else ("", endpoint)
            path_clean = path.split("?")[0]
            found = False
            for engine_file in ["src/dinhso_engine.py"]:
                if os.path.exists(engine_file):
                    with open(engine_file) as f:
                        if path_clean in f.read():
                            found = True
                            break
            if not found:
                gaps.append(f"❌ API: {ac_id} — endpoint '{endpoint}' NOT registered")
        
        # 3. Verify Frontend
        fe = ac.get("frontend_evidence", {})
        comp = fe.get("component", "")
        jsx_pattern = fe.get("jsx_pattern", "")
        api_import = fe.get("api_import_required", "")
        
        if comp and jsx_pattern:
            comp_paths = [
                f"src/frontend_app/src/components/{comp}",
                f"src/frontend_app/src/pages/{comp}",
            ]
            for cp in comp_paths:
                if os.path.exists(cp):
                    with open(cp) as f:
                        content = f.read()
                    if jsx_pattern not in content:
                        gaps.append(f"❌ FRONTEND JSX: {ac_id} — '{jsx_pattern}' NOT in {comp}")
                    if api_import and api_import not in content:
                        gaps.append(f"❌ FRONTEND IMPORT: {ac_id} — '{api_import}' NOT imported in {comp}")
                    break

if gaps:
    print(f"\n🚨 PRE-QA VERIFY FAILED — {len(gaps)} evidence gaps:")
    for g in gaps:
        print(f"  {g}")
    print("\n⚠️  Hãy fix các gaps trên TRƯỚC KHI chạy /qa-pro")
    sys.exit(1)
else:
    print(f"✅ PRE-QA VERIFY PASSED — Tất cả {sum(len(f.get('acceptance_criteria',[])) for f in contract.get('features',[]))} ACs đã có đủ 3 tầng evidence")
    print("→ Có thể chạy /qa-pro an toàn")
```

Sau khi script trên PASSED → Cập nhật Contract Task Master trong chat:
```
✅ AC-001 DONE — Backend ✓ | API ✓ | Frontend ✓
✅ AC-002 DONE — Backend ✓ | API N/A | Frontend N/A
```

## 🔗 Workflow Tiếp Theo

```
Bước 1: python .abi_cache/tmp/pre_qa_verify_[sprint].py  ← Chạy trước
Bước 2: /qa-pro                                           ← Chỉ chạy sau khi verify PASSED
```

> ⚠️ Nếu bỏ qua bước verify và gọi `/qa-pro` ngay → Layer 8 sẽ phát hiện gaps và FAIL. Tốn thời gian hơn là verify trước.

---

## 💡 Tips & Best Practices

### TDD Benefits
✅ Ít bugs hơn (viết test trước → nghĩ kỹ edge cases)
✅ Refactor tự tin (có tests bảo vệ)
✅ Documentation tự nhiên (tests = specs)

### Security Checklist
- [ ] Input validation với Zod/Joi
- [ ] Parameterized queries (không string concat)
- [ ] Authentication check
- [ ] Authorization check (role-based)
- [ ] Rate limiting (nếu public endpoint)
- [ ] Sanitize output (prevent XSS)

---

## 🛠️ Kỹ Thuật Nội Bộ (Dành Cho AI Agent)

<details>
<summary><strong>AI Agent Instructions (Click to expand)</strong></summary>

### Role: Developer Agent

When user invokes `/implement <story-id>`, you MUST:

> **[SUPERPOWERS EVIDENCE BEFORE CLAIMS]**: Do not claim a task is complete or successful without executing the fresh verification command (test/build) and reading an `exit 0` output. Never use phrases like "It should work now" without proving it.

> **[SUPERPOWERS STRICT TDD]**: You must write a failing test and watch it fail BEFORE writing any production code. If you write code before the test, delete it and start over.

> **[ANTIGRAVITY SINGLE-FLOW EXECUTION]**: 
> 1. You MUST use the `task_boundary` tool before starting every single bite-sized task to isolate context. Do not run parallel implementation subagents.
> 2. You MUST update the `docs/plans/task.md` table tracker (using `multi_replace_file_content`) to reflect `in_progress` and then `done` for each task.
> 3. Only use `browser_subagent` if the task explicitly requires UI automation or visual verification. All code implementation must be done in the main thread with `task_boundary`.

> 🚨 **[CRITICAL ANTI-AMNESIA RULE] BẮT BUỘC ĐỌC:**
> Tuyệt đối KHÔNG dùng lệnh đè toàn bộ (Overwrite) file `task.md` hay `.brain` mù quáng.
> **BẮT BUỘC** phải chạy lệnh `view_file` đọc toàn bộ file đó lên RAM (lấy Context) trước khi bạn dùng công cụ sửa file (như `multi_replace_file_content`). Nếu không đọc trước, bạn sẽ làm "mất trí nhớ" của toàn bộ dự án!

> 🧹 **[CLEAN WORKSPACE RULE]**:
> KHÔNG ĐƯỢC phép tạo thư mục rác, file nháp, hay script test tạm tại thư mục Gốc (Root Workspace).
> Tất cả các file nháp (scratch files), file chạy thử script phải được đặt vào thư mục `.abi_cache/tmp/` hoặc thư mục `/tmp/` của OS. Tuyệt đối giữ thư mục root sạch sẽ!

> 🛡️ **[KEEP MASTER INTACT RULE]**:
> Khi implement tính năng con (Feature/Component), **KHÔNG ĐƯỢC ghi đè** các file Master-level:
> `project-brief.md`, `prd.md`, `sprint-plan.md`, `system-design.md`, `.brain`.
> **Quy tắc xử lý:**
> 1. Tạo file kế hoạch chi tiết RIÊNG cho feature (VD: `docs/stories/feature-X-plan.md`).
> 2. Mở file Master, chỉ **CHÈN THÊM (Append)** link trỏ tới file con. **GIỮ NGUYÊN** nội dung cũ.
> 3. **NẾU CẦN GHI ĐÈ** file Master: Nêu lý do → Liệt kê thay đổi → **CHỜ USER XÁC NHẬN** → Tạo backup `[tên].backup-[ngày].md`.

1. **Load Story & Context**
   - Parse story file
   - Load coding standards
   - Load database schema
   - Load API spec (if relevant)

2. **Follow TDD Workflow**
   - Red: Write failing tests first
   - Green: Implement minimal code to pass
   - Blue: Refactor without breaking tests

3. **Code Implementation Checklist**
   For each file created:
   - [ ] Follow naming conventions from coding standards
   - [ ] Add TypeScript types (no `any`)
   - [ ] Implement error handling (try-catch)
   - [ ] Add input validation (Zod schemas)
   - [ ] Prevent SQL injection (parameterized queries)
   - [ ] Add authentication/authorization checks
   - [ ] Write unit tests (≥80% coverage goal)
   - [ ] Add integration tests (for APIs)
   - [ ] Add JSDoc comments for public functions
   - [ ] Log important operations

4. **Security Implementation**
   MANDATORY checks:
   - Input validation for ALL user inputs
   - Parameterized DB queries
   - bcrypt for passwords (cost ≥12)
   - JWT with expiration
   - HTTPS-only cookies
   - Rate limiting for public endpoints
   - CSRF tokens for state-changing operations
   - Sanitize HTML output

5. **File Organization**
   ```
   src/
   ├── controllers/
   │   └── invoice-controller.ts
   ├── services/
   │   └── invoice-service.ts
   ├── schemas/
   │   └── invoice-schemas.ts
   ├── routes/
   │   └── invoice.routes.ts
   └── tests/
       ├── unit/
       │   └── invoice-service.test.ts
       └── integration/
           └── invoice-api.test.ts
   ```

6. **Update Documentation**
   - Update API spec if new endpoint
   - Update README if new dependency
   - Update `.env.example` if new config

7. **Update Brain**
   ```json
   {
     "current_story": "#005",
     "files_modified": ["invoice-controller.ts", "invoice-service.ts"],
     "tests_added": 12,
     "coverage_percent": 85
   }
   ```

### Anti-Patterns
- ❌ Using`any` type in TypeScript
- ❌ String concatenation for SQL queries
- ❌ Missing error handling
- ❌ No input validation
- ❌ Hardcoded secrets (use env vars)
- ❌ Skipping tests ("I'll add them later")

### Step 6: Self-Healing Verification (v1.8 Autonomous)

**NEW in v1.8**: After implementing code, AI MUST invoke the Self-Healing Loop to verify code works.

#### When to Use
- ✅ After implementing any new feature with tests
- ✅ When story has clear acceptance criteria
- ❌ Skip for documentation-only changes
- ❌ Skip for simple refactoring without logic changes

#### How to Invoke

```typescript
import { LoopOrchestrator } from '../mcp-server/agents/loop-orchestrator';

const orchestrator = new LoopOrchestrator();
const result = await orchestrator.execute(
  'src/services/invoice.test.ts',      // Test file path
  'src/services/invoice-service.ts'    // Source file path
);

// Check result
if (result.status === 'success') {
  console.log('✅ Implementation verified! All tests passed.');
  console.log(orchestrator.generateReport());
} else {
  console.log('⚠️ Could not fix automatically after 5 attempts.');
  console.log('Last error:', result.testResult?.failures[0]?.errorMessage);
  console.log('Please review manually.');
}
```

#### Progress Reporting

AI MUST display real-time progress to user:
```
🔄 Starting Self-Healing Loop (max 5 attempts)

[Attempt 1/5]
  ⚙️  Running tests...
  ❌ 1 test(s) failed
  🔍 Analyzing: should calculate electric cost correctly
     Root cause: Missing multiplication by 3500
     🔧 Applying fix...

[Attempt 2/5]
  ⚙️  Running tests...
  ✅ All tests passed! (3 tests)

📊 Self-Healing Loop Report
──────────────────────────────────────────────────
Status: SUCCESS
Attempts: 2/5
Duration: 3.45s

Tests Passed: 3
Tests Failed: 0

Fixes Applied:
  1. Missing multiplication by 3500 (AssertionError)
──────────────────────────────────────────────────
```

#### Final Report Format

AI MUST include in final response:
- ✅ Status (Success/Failed)
- 📊 Attempts used (e.g., 2/5)
- ⏱️ Duration
- 🧪 Test results (passed/failed)
- 🔧 Fixes applied (if any)

#### Fallback (If Loop Fails)

If status is 'failed' after 5 attempts:
```markdown
⚠️ **Autonomous Fix Failed**

The Self-Healing Loop could not fix the issue automatically after 5 attempts.

**Last Error**:
- Test: `should calculate total amount`
- Error: `Expected 3500000, received 3000000`
- Root Cause: Complex business logic requires manual review

**Next Steps**:
1. Review the test file: [invoice.test.ts](file:///path/to/invoice.test.ts)
2. Review the implementation: [invoice-service.ts](file:///path/to/invoice-service.ts)
3. Check if acceptance criteria are correct
4. Manual debugging may be required

**Files Modified**:
- `src/services/invoice-service.ts` (2 auto-fixes applied)
- `src/services/invoice.test.ts` (created)
```

</details>
