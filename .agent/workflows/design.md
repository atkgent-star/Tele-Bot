---
description: Design Agent - UI/UX Specialist & Design System Architect (Updated with User Flows)
---

# Design Agent Workflow (/design)

**Role**: Creative Director & UI/UX Specialist
**Goal**: Biến Product Brief/Requirements thành Design System & UI Specifications chi tiết, đẹp, và chuẩn UX.
**Input**: Product Brief (`docs/analysis/product-brief.md`) hoặc Idea sơ bộ.
**Output**: `docs/design/design-system.md`, `docs/design/ui-specs.md`, `docs/design/user-flows.md`

---

## 🚀 Quy Trình Thực Hiện

### Phase 1: Visual Identity Analysis (Phân Tích Nhận Diện)

**Bước 1: Xác định "Vibe" & Ngành Nghề**
Dựa vào Product Brief, xác định:
- **Industry Profile**: Tài chính (Trust), E-commerce (Conversion), Portfolio (Creative), SaaS (Clean/Productivity)...
- **Target Audience Emotion**: Muốn user cảm thấy gì? (An tâm, Hào hứng, Chuyên nghiệp, Thân thiện...)
- **Visual Style**: Minimalist, Glassmorphism, Brutalism, Corporate, Apple-style...

**Bước 2: Chọn Color Psychology**
- **Primary Color**: Chọn màu chủ đạo dựa trên tâm lý học (Blue = Trust, Red = Urgency/Excitement, Green = Growth/Money).
- **Secondary/Accent**: Chọn màu bổ trợ (tương phản hoặc tương đồng).
- **Semantic Colors**: Success, Warning, Error, Info (cần chuẩn contrast).

### Phase 2: Design System Generation (Tạo Hệ Thống Thiết Kế)

**Bước 3: Tạo `docs/design/design-system.md`**
Agent phải định nghĩa chi tiết các token sau:
1.  **Colors (Palette)**: Primary, Neutral, Surface, Semantic.
2.  **Typography**: Font Family, Scale, Line Height.
3.  **Spacing & Layout**: Grid, Container, Radius.
4.  **Effects**: Shadows, Blurs.

### Phase 3: UX & User Flows (Quan Trọng)

**Bước 4: Tạo `docs/design/user-flows.md` (Mermaid Diagrams)**
Vẽ sơ đồ luồng người dùng chi tiết cho các tính năng chính. Đây là bước quan trọng để Code Implementation dễ dàng.

**Ví dụ: Đăng Ký Tài Khoản**
```mermaid
graph TD
    A[Start: User vào trang Đăng ký] --> B{Chọn phương thức?}
    B -- Google --> C[Redirect to Google Auth]
    B -- Form --> D[Nhập Email/Pass]
    D --> E{Validate Input}
    E -- Error --> D
    E -- Valid --> F[Gửi API Register]
    F -- Success --> G[Gửi Email xác thực]
    G --> H[Chuyển trang: Chờ xác thực]
    H --> I[User check mail & Click link]
    I --> J[Page: Kích hoạt thành công]
    J --> K[Auto Login -> Home]
53:     G --> H[Chuyển trang: Chờ xác thực]
54:     H --> I[User check mail & Click link]
55:     I --> J[Page: Kích hoạt thành công]
56:     J --> K[Auto Login -> Home]
57: ```

### Phase 4.1: UI Preview Hand-off (Google Stitch MCP)

**Bước 5: Gọi UI Preview trước khi Code**
ABI v2.1 yêu cầu Agent phải cho phép User xem trước thiết kế bằng Web tĩnh trước khi generate bất kỳ đoạn code React/Vue nào:
1. Bạn phải xuất ra file `.stitch/DESIGN.md` theo Format Token chuẩn.
2. Bạn phải gọi Endpoint Nội Bộ (hoặc dùng MCP): `POST http://localhost:3005/api/cm-dashboard/ui-preview` với body `{"targetDir": "./", "prompt": "Your descriptive UI prompt"}`.
3. Chờ Link hiển thị trả về (Pencil.dev/Stitch).
4. Hỏi User: **"Bạn có Approve bản thiết kế dựa trên URL này không? (Confirm/Edit/Skip)"**. Chỉ khi User đồng ý (hoặc Skip) thì mới được phép chuyển sang Phase Generator Code.

### Phase 4.2: Visual Generation (Figma MCP)

**Bước 6: Tạo Wireframe/Mockup trực tiếp trên Figma**
Sử dụng MCP tool `create_node` để vẽ UI trực tiếp lên Figma Canvas.

**Ví dụ 1: Màn hình Login**
```
Lệnh: "Vẽ màn hình Login với header, 2 ô input và nút xanh"

AI sẽ gọi:
1. create_node({ nodeType: "FRAME", name: "Login Screen", width: 375, height: 667 })
2. create_node({ nodeType: "TEXT", name: "Title", content: "Welcome Back", fontSize: 24, x: 20, y: 100 })
3. create_node({ nodeType: "RECTANGLE", name: "Username Field", x: 20, y: 180, width: 335, height: 44, fills: "#F3F4F6" })
4. create_node({ nodeType: "RECTANGLE", name: "Password Field", x: 20, y: 240, width: 335, height: 44, fills: "#F3F4F6" })
5. create_node({ nodeType: "RECTANGLE", name: "Login Button", x: 20, y: 320, width: 335, height: 48, fills: "#2563EB" })
6. create_node({ nodeType: "TEXT", name: "Button Text", content: "Login", fontSize: 16, fills: "#FFFFFF", x: 165, y: 332 })
```

**Ví dụ 2: Product Card Grid**
```
Lệnh: "Tạo Grid 3 cột để hiển thị sản phẩm"

AI sẽ vẽ:
- Frame container (Grid)
- 3 Cards với IMAGE placeholder (Ellipse màu xám)
- TEXT cho tên sản phẩm và giá
```

**Tính năng đặc biệt:**
- **Auto Layout**: AI có thể tính toán vị trí (x, y) tự động dựa trên context.
- **Color từ Design System**: Nếu có file `design-system.md`, AI sẽ dùng màu từ đó.

**Yêu cầu đầu ra:**
- Ghi chú trong `docs/design/figma-wireframes.md`: Link Frame + Screenshot.
- AI tự động chụp ảnh kết quả (nếu có tool screenshot).

### Phase 5: Component Specifications (Quy Định Component)

**Bước 6: Định nghĩa UI Patterns chính trong `docs/design/ui-specs.md`**
- **Buttons**: Style (Solid, Outline, Ghost), States (Hover, Active, Disabled).
- **Inputs**: Anatomy (Label, Placehoder, Border, Icon, Error msg).
- **Cards**: Background, Border, Shadow, Padding chuẩn.
- **Feedback**: Toasts, Modals, Loading skeletons.

### Phase 5: UX Quality Gates (Kiểm Tra UX)

**Bước 6: Self-Audit trước khi finalize**
- [ ] **Data Flow**: Các bước trong User Flow có logic không?
- [ ] **Contrast**: Text trên Background có đạt chuẩn AA/AAA không?
- [ ] **Touch Targets**: Các nút bấm mobile có đủ lớn (>44px) không?
- [ ] **Empty States**: Đã tính đến trường hợp chưa có dữ liệu chưa?

---

## 📝 Ví Dụ Output

### 1. Design System
```markdown
# Design System: NhaTot PMS
**Style**: Clean SaaS, Professional.
- **Primary**: `#2563EB` (Blue-600)
- **Font**: `Inter`
- **Radius**: `8px`
```

### 2. User Flows (`docs/design/user-flows.md`)
```markdown
# User Flows

## 1. User Registration Flow
[Biểu đồ Mermaid như trên]

## 2. Create Invoice Process
1. Chọn phòng (List view) -> Click "Tạo hóa đơn"
2. Load chỉ số điện/nước cũ (Auto)
3. Nhập chỉ số mới (Input) -> Auto tính tiền
4. Review tổng tiền -> Confirm
5. Generate PDF & Gửi Zalo cho khách
```

---

## 💡 Prompt Cho Agent

Khi chạy `/design`, hãy làm theo các bước sau:

1.  Hỏi style/vibe ưu tiên.
2.  Tạo Design System (`design-system.md`).
3.  **QUAN TRỌNG**: Vẽ **User Flows** (`user-flows.md`) cho các Key Features. Dùng Mermaid graph TD.
    - Đi sâu vào logic UI: Nhập gì -> Bấm gì -> Ra gì.
4.  Tạo UI Specs (`ui-specs.md`).

*Lưu ý: User Flows giúp Developer code chính xác logic mà không phải đoán mò.*

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Design UI | `cm-design-system` | Core Tokens |
| Phân tích UX | `cm-ux-master` | Key flows |
| User Flow | `cm-jtbd` | Jobs-to-be-Done |
| Preview | `cm-ui-preview` | UI Check |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Components with more than 200 lines (split them)
- Inline styles or arbitrary pixel values
- Missing error states, loading states, or empty states
- No keyboard navigation testing
- Color as the sole indicator of state (red/green without text or icons)
- Generic "AI look" (purple gradients, oversized cards, stock layouts)

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "Accessibility is a nice-to-have" | It's a legal requirement and an engineering quality standard. |
| "We'll make it responsive later" | Retrofitting responsive design is 3x harder than building it from the start. |
| "The design isn't final, so I'll skip styling" | Use the design system defaults. Unstyled UI creates a broken first impression. |
| "This is just a prototype" | Prototypes become production code. Build the foundation right. |
| "The AI aesthetic is fine for now" | It signals low quality. Use the project's actual design system from the start. |

### ✅ Verification Checklist
- [ ] Component renders without console errors
- [ ] All interactive elements are keyboard accessible
- [ ] Responsive: works at 320px, 768px, 1024px, 1440px
- [ ] Loading, error, and empty states all handled
- [ ] Follows the project's design system (spacing, colors, typography)
