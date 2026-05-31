---
description: Senior Dev Mode - Code với Quality Standards
---

# /code - Senior Developer Mode

## 🎯 Mục Đích
Viết code production-ready với built-in quality checks:
- Input validation tự động
- Security checks (SQL injection, XSS, CSRF)
- Error handling đầy đủ
- Unit tests tự động generate

## 📖 Diễn Giải
**Workflow này giống như có một Senior Dev ngồi cạnh review code real-time.**

Khác với code thông thường, `/code` đảm bảo:
✅ Mọi input đều được validate
✅ Mọi DB query đều parameterized (anti SQL injection)
✅ Mọi function đều có try-catch
✅ Mọi endpoint đều có auth check
✅ Tự động generate unit tests

## 🔧 Cách Sử Dụng
```
/code <mô tả feature cần code>
```

**Ví dụ**:
```
/code API endpoint để tạo user mới với email verification
/code React component hiển thị list invoices với pagination
/code Function tính toán tổng tiền hóa đơn
```

## 📋 Quality Checklist (Tự Động)

Mỗi khi `/code` chạy, AI phải check:

### 1. Input Validation ✅
```typescript
// ✅ MUST: Validate với Zod/Joi
const UserSchema = z.object({
  email: z.string().email().max (255),
  password: z.string().min(8).max(100),
  name: z.string().min(1).max(100)
});

function createUser(data: unknown) {
  const validated = UserSchema.parse(data); // Throw if invalid
  // ... proceed with validated data
}
```

### 2. SQL Injection Prevention ✅
```typescript
// ✅ CORRECT: Parameterized query
const user = await db.query('SELECT * FROM users WHERE email = $1', [email]);

// ❌ WRONG: String concatenation
const user = await db.query(`SELECT * FROM users WHERE email = '${email}'`);
```

### 3. XSS Prevention ✅
```typescript
// Frontend: Sanitize HTML
import DOMPurify from 'dompurify';
const clean = DOMPurify.sanitize(userInput);

// Backend: Encode output
import { escape } from 'html-escaper';
res.json({ message: escape(userMessage) });
```

### 4. Authentication Check ✅
```typescript
// ✅ MUST: Check auth cho mọi protected endpoint
router.post('/invoices', authenticate, authorize('landlord'), createInvoice);
```

### 5. Error Handling ✅
```typescript
// ✅ MUST: Try-catch cho async operations
async function createInvoice(data) {
  try {
    const invoice = await db.invoice.create(data);
    return { success: true, data: invoice };
  } catch (error) {
    logger.error('Failed to create invoice', { error });
    throw new AppError('INVOICE_CREATE_FAILED', 'Không thể tạo hóa đơn');
  }
}
```

### 6. Auto-Generate Tests ✅
```typescript
// AI tự động tạo test file
describe('createInvoice', () => {
  it('should create invoice with valid data', () => { ... });
  it('should throw error with invalid email', () => { ... });
  it('should throw error when duplicate', () => { ... });
});
```

## ✅ Output

Khi chạy `/code`, AI sẽ tạo:
- Implementation file (`.ts`, `.tsx`, `.py`, etc.)
- Test file (`*.test.ts` or `*.spec.ts`)
- JSDoc/comments cho public functions
- Error handling cho edge cases

---

## 🛠️ AI Agent Instructions

<details>
<summary>Agent Implementation</summary>

When `/code` is invoked:

1. **Load coding standards** từ `docs/architecture/coding-standards.md` (nếu có)
2. **Implement với checklist**:
   - [ ] Input validation (Zod, Joi, class-validator)
   - [ ] Parameterized DB queries
   - [ ] Try-catch error handling
   - [ ] Authentication/Authorization checks (cho APIs)
   - [ ] XSS/CSRF prevention (cho user inputs)
   - [ ] Logging (info cho success, error cho failures)
3. **Generate unit tests**:
   - Happy path test
   - Edge case tests (empty input, null, max length)
   - Error case tests (invalid input, duplicate)
4. **Add inline comments** cho logic phức tạp
5. **Follow naming conventions** từ coding standards

### Security Patterns (MANDATORY)

**Password Storage**:
```typescript
import bcrypt from 'bcrypt';
const hash = await bcrypt.hash(password, 12); // Cost factor ≥12
```

**JWT Tokens**:
```typescript
const token = jwt.sign({ userId }, SECRET, { expiresIn: '24h' });
```

**Rate Limiting**:
```typescript
import rateLimit from 'express-rate-limit';
const limiter = rateLimit({ windowMs: 15 * 60 * 1000, max: 100 });
app.use('/api/', limiter);
```

### Step 7: CM Continuity Memory (Lessons Learned)
**NEW in ABI v2.1+**: Bất kể khi nào bạn (AI Agent) code sai, gây vỡ test, hoặc gặp lỗi biên dịch trong Step 6. Bạn BẮT BUỘC phải lưu lại bài học kinh nghiệm.
- **Tại sao?** Giúp cho các lần Prompt sau bạn không đi vào vết xe đổ.
- **Nơi Lưu Điểm Nhớ**: Viết Logs/Anti-patterns vào file `.brain` hoặc DB nội bộ (`CM Continuity`).
- **Log Cách Nào**: Bạn tự động tổng hợp lỗi (Ví dụ: "Quên import UUID") -> chuyển hoá thành cấu trúc {"errorVector": "...", "fixVector": "..."} và gọi cơ chế lưu của ABI. Khi session mới bắt đầu, bạn đọc lại `.brain` trước tiên.

</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Code xong | `cm-quality-gate` | Gate 2: Evidence |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Viết > 100 dòng code liên tục mà không có test hay verify
- Gom > 3 changes scope khác nhau vào cùng 1 round code
- Commits "too big to review" (thường bắt nguồn từ việc code chay quá đà)

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "Tí nữa test 1 thể" | Bugs compound. Nếu 1 dòng sai ở dưới, kéo theo việc debug mệt mỏi ở trên. |
| "Làm phát ăn luôn cho lẹ" | Nhanh ở lúc gõ nhưng rất chậm ở lúc debug. Hãy code từng slice mỏng. |

### ✅ Verification Checklist
- [ ] Change Size Check: Increment hiện tại <= 100 dòng? Nếu lớn hơn, hãy xem xét chẻ nhỏ.
- [ ] Dịch vụ/chức năng vừa tạo có test cover đầy đủ các case "Happy path" chưa?
- [ ] Run test locally thành công bằng tay chưa?
