---
description: Thiết Kế Kiến Trúc - Architect Agent Mode
---

# /architect - Thiết Kế Kiến Trúc Kỹ Thuật

## 🎯 Mục Đích
Bước thứ 3 trong quy trình BMAD. AI đóng vai **Architect Agent** để:
- Thiết kế kiến trúc hệ thống dựa trên PRD
- Chọn tech stack phù hợp
- Thiết kế database schema và API contracts
- Định nghĩa coding standards và best practices
- Đánh giá rủi ro kỹ thuật và đề xuất giải pháp

## 📖 Diễn Giải
**Workflow này giống như một Solution Architect đang vẽ blueprint chi tiết trước khi động thổ xây dựng.**

Sau khi có PRD (biết phải làm GÌ), giờ là lúc quyết định làm NHƯ THẾ NÀO:
- Dùng công nghệ gì? (React hay Vue? SQL hay NoSQL?)
- Hệ thống chia thành những module nào?
- Database có bao nhiêu bảng? Quan hệ ra sao?
- API design như thế nào?
- Deploy ở đâu? (Cloud, VPS, On-premise?)

**Kết quả**: Bạn sẽ có một bộ Technical Specification đầy đủ, như bản thiết kế kiến trúc của một toàn nhà - developer có thể đọc và code ngay mà không cần "đoán".

## 🔧 Cách Sử Dụng

### Khi Nào Dùng?
- ✅ Sau khi chạy `/plan` và có PRD đầy đủ
- ✅ Khi cần đánh giá tech stack cho dự án mới
- ✅ Trước khi team bắt đầu sprint đầu tiên
- ❌ KHÔNG dùng khi chưa có PRD
- ❌ KHÔNG dùng cho bug fix hoặc minor feature

### Cú Pháp
```
/architect
```

**Lưu ý**: Workflow này tự động đọc `docs/planning/prd.md`, không cần thêm tham số.

## 📋 Quy Trình Thực Hiện

### Bước 1: Phân Tích PRD

AI sẽ tự động:
- Load file `docs/planning/prd.md`
- Parse ra functional requirements và NFRs
- Xác định technical challenges
- Liệt kê các integration requirements

### Bước 2: Thiết Kế Kiến Trúc Tổng Thể (High-Level Architecture)

AI tạo system design với:

**Architecture Pattern**: Lựa chọn pattern phù hợp
- Monolithic (đơn giản, phù hợp MVP nhỏ)
- Microservices (phức tạp, phù hợp scale lớn)
- Serverless (tối ưu chi phí, phù hợp MVP cloud-first)
- Hybrid (kết hợp các pattern trên)

**System Components**:
```
┌─────────────────────────────────────────────┐
│            CLIENT LAYER                     │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │ Web App  │  │Mobile App│  │Admin Panel │
│  │ (React)  │  │(React N.)│  │  (React)  │  │
│  └──────────┘  └──────────┘  └──────────┘  │
└─────────────────────────────────────────────┘
                    ↓ HTTPS
┌─────────────────────────────────────────────┐
│         API GATEWAY / LOAD BALANCER         │
│              (Nginx / CloudFlare)            │
└─────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────┐
│          APPLICATION LAYER                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │Auth      │  │Property  │  │Invoice   │  │
│  │Service   │  │Service   │  │Service   │  │
│  │(Node.js) │  │(Node.js) │  │(Node.js) │  │
│  └──────────┘  └──────────┘  └──────────┘  │
└─────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────┐
│            DATA LAYER                       │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │PostgreSQL│  │  Redis   │  │  S3      │  │
│  │(Primary) │  │  (Cache) │  │(Files)   │  │
│  └──────────┘  └──────────┘  └──────────┘  │
└─────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────┐
│         EXTERNAL SERVICES                   │
│  SendGrid │ Stripe │ Google Maps │ SMS API  │
└─────────────────────────────────────────────┘
```

### Bước 3: Lựa Chọn Tech Stack

AI phân tích và đề xuất tech stack dựa trên:
- NFRs (performance, scalability, security)
- Team skill set
- Budget & timeline
- Ecosystem và community support

**Ví dụ Tech Stack Recommendation**:

| Layer | Technology | Lý Do Chọn |
|-------|-----------|-----------|
| **Frontend** | React + TypeScript + Vite | - React: Ecosystem lớn, nhiều libraries<br>- TypeScript: Type safety, giảm bugs<br>- Vite: Build nhanh, HMR tốt |
| **Backend** | Node.js + Express + TypeScript | - Same language với frontend (fullstack efficiency)<br>- Async I/O phù hợp với real-time features<br>- Large ecosystem (npm) |
| **Database** | PostgreSQL | - ACID compliance (quan trọng cho financial data)<br>- Support JSON columns (flexibility)<br>- Free và open-source |
| **Cache** | Redis | - Fast in-memory (sub-millisecond latency)<br>- Support pub/sub cho real-time notifications |
| **File Storage** | AWS S3 / Supabase Storage | - Scalable và reliable<br>- CDN integration |
| **Auth** | Supabase Auth / Passport.js | - Built-in email verification<br>- Support OAuth (Google, Facebook) |
| **Payment** | Stripe | - PCI compliant<br>- Excellent developer UX |
| **Email** | SendGrid | - 99.99% uptime SLA<br>- Template system |
| **Deployment** | Railway / Vercel | - Auto-deploy from Git<br>- Free tier for MVP |
| **Monitoring** | Sentry + Google Analytics | - Error tracking<br>- User behavior insights |

**Alternative Options** (nếu có constraints):
- *Low budget*: Replace Redis → In-memory cache, Replace S3 → Local storage
- *Vietnam-specific*: Replace Stripe → VNPay/MoMo

### Bước 4: Thiết Kế Database Schema

AI tạo ERD (Entity Relationship Diagram) chi tiết:

**Ví dụ: Property Management System**

```mermaid
erDiagram
    users ||--o{ properties : owns
    users ||--o{ tenants : manages
    properties ||--o{ rooms : contains
    rooms ||--o{ contracts : has
    contracts ||--o{ invoices : generates
    invoices ||--o{ invoice_items : contains
    contracts }o--|| tenants : signed_by
    
    users {
        uuid id PK
        string email UK
        string password_hash
        string full_name
        enum role "admin,landlord,tenant"
        timestamp email_verified_at
        timestamp created_at
        timestamp updated_at
    }
    
    properties {
        uuid id PK
        uuid owner_id FK
        string name
        text address
        int total_rooms
        json amenities
        timestamp created_at
    }
    
    rooms {
        uuid id PK
        uuid property_id FK
        string room_number
        decimal monthly_rent
        enum status "available,occupied,maintenance"
        int floor_number
        decimal area_sqm
    }
    
    contracts {
        uuid id PK
        uuid room_id FK
        uuid tenant_id FK
        date start_date
        date end_date
        decimal deposit_amount
        decimal monthly_rent
        json service_prices "electric,water,wifi"
        enum status "active,expired,terminated"
        timestamp created_at
    }
    
    tenants {
        uuid id PK
        uuid managed_by FK "user_id"
        string full_name
        string phone
        string email
        string id_number "CMND/CCCD"
        date date_of_birth
        text permanent_address
    }
    
    invoices {
        uuid id PK
        uuid contract_id FK
        int year
        int month
        date issue_date
        date due_date
        decimal total_amount
        decimal paid_amount
        decimal debt_amount
        enum status "unpaid,partial,paid,overdue"
        timestamp paid_at
        text notes
    }
    
    invoice_items {
        uuid id PK
        uuid invoice_id FK
        enum type "rent,electric,water,wifi,other"
        decimal quantity
        decimal unit_price
        decimal amount
        text description
    }
```

**Database Design Decisions**:
```markdown
### 1. UUID vs Auto-Increment ID
**Decision**: Sử dụng UUID
**Reasons**:
- Tránh enumeration attacks (không đoán được ID tiếp theo)
- Dễ merge data khi scale (distributed systems)
- API URLs không lộ thông tin "có bao nhiêu users"

### 2. Soft Delete vs Hard Delete
**Decision**: Soft delete cho critical tables (users, invoices)
**Implementation**: Thêm column `deleted_at TIMESTAMP NULL`
**Reasons**:
- Audit trail (theo dõi ai xóa gì, khi nào)
- Có thể restore data
- Compliance với luật Việt Nam (lưu hóa đơn 10 năm)

### 3. Normalization Level
**Decision**: 3NF (Third Normal Form) với một vài denormalization có chủ đích
**Denormalized Fields**:
- `invoice.total_amount`: Cache từ SUM(invoice_items.amount) để query nhanh
- `room.status`: Có thể derive từ contracts, nhưng cache để tránh JOIN

### 4. Indexing Strategy
**Primary Indexes**:
- `users.email` (UNIQUE INDEX, vì login bằng email)
- `contracts.room_id + status` (COMPOSITE INDEX, query frequent)
- `invoices.contract_id + year + month` (COMPOSITE INDEX, prevent duplicates)

**Full-Text Search**:
- `properties.name, address` (GIN index cho Vietnamese search)
```

### Bước 5: Thiết Kế API Contracts

AI tạo API specification theo RESTful best practices:

**Ví dụ: Invoice API**

```yaml
# API Endpoint: Invoice Management

BASE_URL: https://api.example.com/v1

## Authentication
All endpoints require JWT token in header:
Authorization: Bearer <token>

---

### 1. Create Bulk Invoices (Monthly Generation)
POST /invoices/bulk

**Description**: Tạo hóa đơn hàng loạt cho tất cả phòng đang thuê

**Request Body**:
{
  "year": 2026,
  "month": 1,
  "rooms": [
    {
      "room_id": "uuid",
      "electric_reading": 150.5,  // kWh
      "water_reading": 25.0        // m³
    },
    {
      "room_id": "uuid",
      "electric_reading": 200.0,
      "water_reading": 30.0
    }
  ]
}

**Response 200 OK**:
{
  "success": true,
"data": {
    "created_count": 2,
    "failed_count": 0,
    "invoices": [
      {
        "id": "uuid",
        "contract_id": "uuid",
        "room_number": "101",
        "tenant_name": "Nguyễn Văn A",
        "total_amount": 3500000,  // VND
        "items": [
          {
            "type": "rent",
            "amount": 2500000,
            "description": "Tiền phòng tháng 01/2026"
          },
          {
            "type": "electric",
            "quantity": 150.5,
            "unit_price": 3500,
            "amount": 526750,
            "description": "Điện: 150.5 kWh × 3,500 đ"
          },
          {
            "type": "water",
            "quantity": 25.0,
            "unit_price": 15000,
            "amount": 375000,
            "description": "Nước: 25 m³ × 15,000 đ"
          },
          {
            "type": "wifi",
            "amount": 100000,
            "description": "Internet cố định"
          }
        ],
        "status": "unpaid",
        "due_date": "2026-01-10"
      }
    ],
    "errors": []
  }
}

**Error Responses**:
400 Bad Request:
{
  "success": false,
  "error": {
    "code": "DUPLICATE_INVOICE",
    "message": "Hóa đơn tháng 01/2026 đã tồn tại cho phòng 101",
    "details": {
      "room_id": "uuid",
      "existing_invoice_id": "uuid"
    }
  }
}

422 Unprocessable Entity:
{
  "success": false,
  "error": {
    "code": "INVALID_READING",
    "message": "Chỉ số điện/nước không hợp lệ",
    "details": {
      "room_id": "uuid",
      "electric_reading": 150.5,
      "previous_reading": 200.0,
      "reason": "Chỉ số mới (150.5) nhỏ hơn chỉ số cũ (200.0)"
    }
  }
}

---

### 2. Get Invoice Details
GET /invoices/:id

**Response 200 OK**:
{
  "success": true,
  "data": {
    "id": "uuid",
    "contract": {
      "id": "uuid",
      "room": {
        "number": "101",
        "property_name": "Nhà Trọ ABC"
      },
      "tenant": {
        "name": "Nguyễn Văn A",
        "phone": "0901234567"
      }
    },
    "year": 2026,
    "month": 1,
    "issue_date": "2026-01-01",
    "due_date": "2026-01-10",
    "total_amount": 3500000,
    "paid_amount": 0,
    "debt_amount": 3500000,
    "status": "unpaid",
    "items": [...],
    "payment_history": [],
    "created_at": "2026-01-01T08:00:00Z",
    "updated_at": "2026-01-01T08:00:00Z"
  }
}

---

### 3. Mark Invoice as Paid
PATCH /invoices/:id/payment

**Request Body**:
{
  "paid_amount": 3500000,
  "payment_method": "cash" | "bank_transfer" | "momo" | "vnpay",
  "payment_date": "2026-01-05",  // ISO date
  "notes": "Khách thanh toán đầy đủ bằng tiền mặt"
}

**Response 200 OK**:
{
  "success": true,
  "data": {
    "id": "uuid",
    "status": "paid",  // changed from "unpaid"
    "paid_amount": 3500000,
    "debt_amount": 0,
    "paid_at": "2026-01-05T10:30:00Z"
  }
}

---

### 4. List Invoices (with Filters)
GET /invoices?contract_id=uuid&status=unpaid&year=2026&page=1&limit=20

**Query Parameters**:
- contract_id (optional): Filter by contract
- property_id (optional): Filter by property
- status (optional): unpaid | partial | paid | overdue
- year (optional): Filter by year
- month (optional): Filter by month
- page (default: 1)
- limit (default: 20, max: 100)

**Response 200 OK**:
{
  "success": true,
  "data": {
    "invoices": [...],
    "pagination": {
      "total": 150,
      "page": 1,
      "limit": 20,
      "total_pages": 8
    },
    "summary": {
      "total_amount": 525000000,      // Tổng số tiền tất cả hóa đơn
      "total_paid": 400000000,        // Đã thu
      "total_debt": 125000000         // Còn nợ
    }
  }
}
```

**API Design Principles**:
```markdown
1. **RESTful Naming**: Sử dụng danh từ số nhiều (`/invoices`, không phải `/getInvoice`)
2. **HTTP Methods**: GET (read), POST (create), PATCH (partial update), DELETE (remove)
3. **Versioning**: `/v1/` trong URL để dễ maintain
4. **Consistent Response Format**:
   - Success: `{ success: true, data: {...} }`
   - Error: `{ success: false, error: { code, message, details } }`
5. **Pagination**: Luôn có `page`, `limit`, `total` cho list endpoints
6. **Filtering**: Query params cho filters, sorting
7. **Error Codes**: Semantic codes như `DUPLICATE_INVOICE`, `INVALID_READING`
8. **Date Format**: ISO 8601 (2026-01-01T08:00:00Z)
9. **Currency**: Always in VND (smallest unit, no decimals for VND)
10. **Vietnamese Support**: Response messages có thể tiếng Việt cho user-facing errors
```

### Bước 6: Định Nghĩa Coding Standards

AI tạo coding standards document:

**`docs/architecture/coding-standards.md`**:
```markdown
# Coding Standards: [Project Name]

## General Principles
- **DRY** (Don't Repeat Yourself): No code duplication
- **KISS** (Keep It Simple, Stupid): Prefer simplicity over cleverness
- **SOLID**: Follow SOLID principles (especially Single Responsibility)
- **Boy Scout Rule**: Leave code cleaner than you found it

## TypeScript/JavaScript Standards

### 1. Naming Conventions
- **Files**: kebab-case (`invoice-service.ts`, not `InvoiceService.ts`)
- **Classes**: PascalCase (`class InvoiceService`)
- **Functions**: camelCase (`function calculateTotal()`)
- **Constants**: UPPER_SNAKE_CASE (`const MAX_RETRY_COUNT = 3`)
- **Interfaces**: PascalCase with `I` prefix (`interface IInvoice`)
- **Enums**: PascalCase (`enum InvoiceStatus`)

### 2. File Structure
```typescript
// 1. Imports (external libraries first, then internal)
import express from 'express';
import { InvoiceService } from './invoice-service';

// 2. Types & Interfaces
interface IInvoiceRequest {
  contractId: string;
  amount: number;
}

// 3. Constants
const MAX_INVOICE_PER_REQUEST = 50;

// 4. Main code
class InvoiceController {
  // ...
}

// 5. Exports
export { InvoiceController };
```

### 3. Error Handling
**MUST**: Always use try-catch for async operations
```typescript
// ✅ Correct
async function createInvoice(data: IInvoiceRequest) {
  try {
    const invoice = await db.invoice.create(data);
    return { success: true, data: invoice };
  } catch (error) {
    logger.error('Failed to create invoice', { error, data });
    throw new AppError('INVOICE_CREATE_FAILED', error.message);
  }
}

// ❌ Wrong: No error handling
async function createInvoice(data: IInvoiceRequest) {
  const invoice = await db.invoice.create(data);  // What if this fails?
  return invoice;
}
```

### 4. Input Validation
**MUST**: Validate ALL user inputs using Zod or Joi
```typescript
import { z } from 'zod';

const InvoiceCreateSchema = z.object({
  contractId: z.string().uuid(),
  electricReading: z.number().min(0).max(10000),
  waterReading: z.number().min(0).max(1000),
});

function createInvoice(req: Request) {
  const validated = InvoiceCreateSchema.parse(req.body);  // Throws if invalid
  // ... proceed with validated data
}
```

### 5. Database Queries
**MUST**: Use parameterized queries (NEVER string concatenation)
```typescript
// ✅ Correct: Parameterized query (SQL injection safe)
const user = await db.query(
  'SELECT * FROM users WHERE email = $1',
  [email]
);

// ❌ DANGEROUS: String concatenation (SQL injection vulnerable)
const user = await db.query(
  `SELECT * FROM users WHERE email = '${email}'`
);
```

### 6. Comments & Documentation
```typescript
/**
 * Tạo hóa đơn hàng loạt cho tất cả phòng trong một property
 * 
 * @param propertyId - UUID of the property
 * @param year - Năm lập hóa đơn (YYYY)
 * @param month - Tháng lập hóa đơn (1-12)
 * @param readings - Mảng chứa chỉ số điện/nước cho từng phòng
 * @returns Promise<{ created: Invoice[], failed: FailedInvoice[] }>
 * @throws {AppError} Khi property không tồn tại hoặc không có phòng đang thuê
 * 
 * @example
 * ```typescript
 * const result = await createBulkInvoices(propertyId, 2026, 1, [
 *   { roomId: 'uuid', electricReading: 150, waterReading: 25 }
 * ]);
 * console.log(`Created ${result.created.length} invoices`);
 * ```
 */
async function createBulkInvoices(...) {
  // Implementation
}
```

### 7. Testing Requirements
**MUST**: Write unit tests for:
- All business logic functions
- All API endpoints
- All utility functions

**Test Coverage Target**: Minimum 80%

```typescript
// invoice-service.test.ts
describe('InvoiceService', () => {
  describe('calculateTotal', () => {
    it('should calculate correct total with all items', () => {
      const items = [
        { type: 'rent', amount: 2500000 },
        { type: 'electric', amount: 500000 },
      ];
      const total = InvoiceService.calculateTotal(items);
      expect(total).toBe(3000000);
    });

    it('should handle empty items array', () => {
      expect(InvoiceService.calculateTotal([])).toBe(0);
    });
  });
});
```

## Security Standards

### 1. Authentication & Authorization
- **MUST**: Hash passwords with bcrypt (cost factor ≥ 12)
- **MUST**: Use JWT with expiration (max 24 hours)
- **MUST**: Implement refresh token mechanism
- **MUST**: Check user permissions before any sensitive operation

### 2. Data Protection
- **MUST**: Encrypt sensitive data at rest (e.g., CMND/CCCD numbers)
- **MUST**: Use HTTPS for all API communications
- **MUST**: Sanitize all user inputs (prevent XSS)
- **MUST**: Implement rate limiting (max 100 requests/minute per IP)

### 3. Logging & Monitoring
- **MUST**: Log all authentication attempts (success & failure)
- **MUST**: Log all data modifications (who changed what, when)
- **MUST NOT**: Log passwords or sensitive tokens
- **MUST**: Use structured logging (JSON format)

```typescript
// ✅ Correct: Structured logging
logger.info('Invoice created', {
  invoiceId: invoice.id,
  contractId: invoice.contractId,
  amount: invoice.totalAmount,
  userId: req.user.id,
  timestamp: new Date().toISOString()
});

// ❌ Wrong: Unstructured string
logger.info(`Invoice ${invoice.id} created by user ${req.user.id}`);
```

## Git Workflow

### Commit Message Format
```
<type>(<scope>): <subject>

<body>

<footer>
```

**Types**: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`

**Example**:
```
feat(invoice): add bulk invoice creation API

- Implement POST /invoices/bulk endpoint
- Add validation for electric/water readings
- Add unit tests for InvoiceService.createBulk()

Closes #123
```

### Branch Naming
- Feature: `feature/invoice-bulk-creation`
- Bug fix: `fix/invoice-calculation-error`
- Hotfix: `hotfix/security-vulnerability-xyz`
```

### Bước 7: Đánh Giá Rủi Ro Kỹ Thuật

AI tạo technical risk assessment:

**`docs/architecture/technical-risks.md`**:
```markdown
# Technical Risk Assessment

## High Priority Risks

### Risk 1: Database Performance Degradation
**Scenario**: Khi có >100,000 invoices, query list invoices trở nên chậm (>3 seconds)

**Impact**: HIGH (ảnh hưởng user experience)
**Likelihood**: MEDIUM (sẽ xảy ra khi scale)

**Mitigation**:
1. Implement database indexing strategy (contract_id, year, month)
2. Add pagination (max 100 records per page)
3. Implement caching layer với Redis (cache 5 minutes)
4. Monitor slow queries với pg_stat_statements

**Contingency Plan**:
- If still slow: Implement materialized views
- If still slow: Archive old invoices (>2 years) to separate table

---

### Risk 2: Email Delivery Failure
**Scenario**: SendGrid down hoặc emails vào spam folder

**Impact**: MEDIUM (invoices không gửi được cho tenants)
**Likelihood**: LOW (SendGrid 99.99% uptime)

**Mitigation**:
1. Implement retry mechanism (3 retries with exponential backoff)
2. Queue emails với Bull/BullMQ (persistent queue)
3. Add fallback: SMS notification nếu email fail 3 lần
4. Monitor email delivery rate với SendGrid webhooks

**Contingency Plan**:
- Provide manual "Resend Invoice" button trong UI
- Store all email payloads in database for audit

---

### Risk 3: Concurrency Issues (Race Conditions)
**Scenario**: 2 users cùng tạo hóa đơn cho cùng phòng, cùng tháng

**Impact**: MEDIUM (duplicate invoices, data inconsistency)
**Likelihood**: LOW (nhưng có thể xảy ra)

**Mitigation**:
1. Add UNIQUE constraint: `(contract_id, year, month)`
2. Use database transactions with SERIALIZABLE isolation
3. Implement optimistic locking với `version` column

**Contingency Plan**:
- Handle duplicate key error gracefully (return 400 với message rõ ràng)
```

## ✅ Tiêu Chí Hoàn Thành

Workflow này được coi là hoàn thành khi:
- [ ] File `system-design.md` đã được tạo với architecture diagram
- [ ] Tech stack đã được chọn và justify lý do
- [ ] Database schema đã được thiết kế đầy đủ với ERD
- [ ] Ít nhất 5 API endpoints đã được spec chi tiết
- [ ] Coding standards document đã được tạo
- [ ] Ít nhất 3 technical risks đã được xác định với mitigation plan
- [ ] File `.brain` đã được cập nhật

## 🔗 Workflow Tiếp Theo
Sau khi hoàn thành `/architect`, bạn nên chạy:
```
/solution
```
để AI chia nhỏ technical specs thành các implementation stories.

---

## 💡 Tips & Best Practices

### Chọn Tech Stack Đúng Đắn
1. **Không phải "mới nhất" = "tốt nhất"**: Chọn tech đã mature, có community lớn
2. **Consider Team Skill**: Đừng chọn Rust nếu team chỉ biết JavaScript
3. **MVP vs Scale**: Monolith đơn giản OK cho MVP, không cần microservices ngay

### Thiết Kế Database Tốt
1. **Normalize trước, denormalize sau**: Bắt đầu với 3NF, chỉ denormalize khi có proof của performance issue
2. **Index Wisely**: Mỗi index tốn storage + slow down INSERT/UPDATE
3. **Use UUIDs cho Public IDs**: Tránh lộ thông tin internal (số lượng users, orders...)

### API Design Best Practices
1. **Versioning từ đầu**: Ngay cả v1 cũng nên có `/v1/` trong URL
2. **Consistent Error Format**: Tất cả errors đều cùng structure
3. **Document với OpenAPI/Swagger**: Tạo file `openapi.yaml` để auto-generate docs

---

## 🛠️ Kỹ Thuật Nội Bộ (Dành Cho AI Agent)

<details>
<summary><strong>AI Agent Instructions (Click to expand)</strong></summary>

### Role: Architect Agent

When user invokes `/architect`, you MUST:

1. **Check Prerequisites**
   - Verify `docs/planning/prd.md` exists
   - Extract all functional & non-functional requirements
   - If PRD not found, instruct user to run `/plan` first

2. **Design System Architecture**
   - Choose appropriate architecture pattern (monolith/microservices/serverless)
   - Create high-level component diagram (use mermaid)
   - Define communication protocols (REST, GraphQL, WebSocket, etc.)

3. **Select Tech Stack**
   - Analyze NFRs (performance, scalability, security)
   - Consider team skill, budget, timeline from Product Brief
   - Create comparison table with justification
   - Provide alternative options for different constraints

4. **Design Database Schema**
   - Create ERD with mermaid diagrams
   - Define all entities, attributes, relationships
   - Document design decisions (UUID vs ID, soft delete, etc.)
   - Specify indexing strategy
   - Consider data migration strategy if needed

5. **Design API Contracts**
   - For each critical endpoint, specify:
     - Method, URL, authentication
     - Request/response body (with examples)
     - Error responses with codes
     - Query parameters, pagination
   - Follow RESTful principles
   - Use OpenAPI/Swagger format if possible

6. **Create Coding Standards**
   - Language-specific conventions
   - File structure
   - Naming conventions
   - Error handling patterns
   - Testing requirements
   - Security guidelines
   - Git workflow

7. **Assess Technical Risks**
   - Identify 3-5 high/medium risks
   - For each risk:
     - Scenario description
     - Impact & likelihood
     - Mitigation strategy
     - Contingency plan

8. **Create Architecture Documents**
   Files to create:
   - `docs/architecture/system-design.md` - High-level architecture
   - `docs/architecture/tech-stack.md` - Technology decisions
   - `docs/architecture/database-schema.md` - ERD and schema
   - `docs/architecture/api-specification.md` - API contracts
   - `docs/architecture/coding-standards.md` - Development guidelines
   - `docs/architecture/technical-risks.md` - Risk assessment

9. **Update Brain**
   ```json
   {
     "project": "[Name]",
     "phase": "architecture",
     "last_updated": "[ISO timestamp]",
     "tech_stack": {
       "frontend": "React",
       "backend": "Node.js",
       "database": "PostgreSQL"
     },
     "architecture_pattern": "monolithic",
     "critical_risks": ["risk1", "risk2"]
   }
   ```

10. **Quality Checks**
    - Database schema has proper indexes
    - All API endpoints have error handling spec
    - Tech stack choices are justified
    - At least 3 technical risks identified
    - Coding standards cover security

11. **Handoff Preparation**
    - Suggest running `/solution` next
    - Summarize key architecture decisions

### Output Standards

**Diagram Format**: Use mermaid for all diagrams (architecture, ERD, sequence)

**Tech Stack Table Format**:
| Layer | Technology | Justification |
|-------|-----------|---------------|

**API Spec Format**: OpenAPI 3.0 or detailed markdown with examples

**Risk Format**:
- **Scenario**: [What could go wrong]
- **Impact**: HIGH/MEDIUM/LOW
- **Likelihood**: HIGH/MEDIUM/LOW
- **Mitigation**: [Proactive steps]
- **Contingency**: [Reactive plan if it happens]

### Anti-Patterns to Avoid
- ❌ Choosing tech because "it's cool/new"
- ❌ Over-engineering (microservices for MVP with 1 dev)
- ❌ Under-specifying API contracts (missing error cases)
- ❌ Ignoring security in architecture
- ❌ Not documenting design decisions (future devs will ask "why?")

</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Thiết Kế System | `cm-architect` ⚡BẮT BUỘC | Tech Stack |
| Data Model | `cm-planning` | ERD |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Selecting technologies based on hype rather than requirements
- Designing distributed systems for pre-PMF (Product Market Fit) applications
- Missing API contracts or data models
- Unidentified external dependencies or third-party integrations
- Security added as an afterthought rather than a core layered constraint

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "We'll need microservices to scale later" | Premature scaling kills more projects than actual scaling bottlenecks. Start monolithic. |
| "Let's use NoSQL because it's flexible" | Relational data belongs in a relational DB. Flexibility often means "we don't know our data model yet". |

### ✅ Verification Checklist
- [ ] Are all architectural decisions documented in an ADR format?
- [ ] Are API boundaries and data contracts fully defined?
- [ ] Is the architecture aligned with the defined NFRs (Performance, Security)?
