---
description: Visual Bridge Agent - Bidirectional Sync between Figma & Code (MCP)
---

# Visual Bridge Workflow (/ui-sync)

**Role**: UI/UX Integrator & Visual Architect
**Goal**: Đồng bộ hóa hai chiều giữa Tư duy Logic (Antigravity) và Trực quan (Figma) thông qua MCP.
**Frequency**: Chạy khi bắt đầu code UI, khi update Design System, hoặc khi cần tạo mockup nhanh.

---

## 🔄 Tổng Quan Tương Tác 2 Chiều

Workflow này thiết lập đường dây nóng (Hotline) giữa Code và Design:

1.  **Downlink (Push): Logic ➡️ Visual**
    *   Antigravity ra lệnh vẽ Wireframe/UI từ User Stories.
    *   Antigravity audit file Figma (check lỗi contrast, layer naming).
    *   Antigravity thực hiện bulk-edit trên Figma (đổi màu, đổi text hàng loạt).

2.  **Uplink (Pull): Visual ➡️ Logic**
    *   Antigravity đọc Design Tokens (Color, Font) từ Figma để tạo file Config (CSS/Tailwind).
    *   Antigravity đọc thông số Layer (Width, Height, Padding) để viết Code CSS pixel-perfect.
    *   Antigravity so sánh Design vs Code để tìm điểm sai lệch (QA).

---

## 🤖 AI Agent Instructions (v2.0 - PowerShell)

**Architecture:** HTTP-First using PowerShell Module (NO MCP dependency)

**Why PowerShell Instead of MCP?**
- MCP runtime không ổn định sau Antigravity updates
- PowerShell module: 100% reliability, cross-workspace compatible
- Direct HTTP API calls to Figma server

---

When `/ui-sync` is invoked, you MUST follow these steps:

### Step 1: Check Server Connection

```powershell
Import-Module ABI.FigmaSync -ErrorAction Stop

$status = Test-FigmaConnection
if (-not $status.Connected) {
    Write-Error "Figma server không chạy. Hãy start server:
    cd D:\PI\GrowMindset\ABI-framework\src\mcp-server
    npm start"
    exit 1
}

Write-Host "✅ Connected to Figma ($($status.PluginCount) plugins)"
```

### Step 2: Execute Figma Commands

**Create Nodes:**
```powershell
# Create a frame
Invoke-FigmaCreateNode -NodeType "FRAME" -Name "Dashboard" -Width 1200 -Height 800

# Create a rectangle
Invoke-FigmaCreateNode -NodeType "RECTANGLE" -Name "Header" -Width 1200 -Height 80 -Fills "#2563EB"

# Or use high-level helpers
New-FigmaFrame -Name "Login Page" -Width 375 -Height 812
New-FigmaButton -Text "Sign In" -BackgroundColor "#10B981" -Width 200 -Height 48
```

**Read Selection:**
```powershell
$selection = Invoke-FigmaReadSelection
if ($selection) {
    $layer = $selection[0]
    Write-Host "Layer: $($layer.name)"
    Write-Host "Width: $($layer.width)px"
    Write-Host "Height: $($layer.height)px"
}
```

**Get Design Tokens:**
```powershell
$styles = Invoke-FigmaListStyles -Type "COLOR"
foreach ($style in $styles) {
    Write-Host "--$($style.name): $($style.value)"
}
```

### Step 3: Error Handling

**If module không tìm thấy:**
```
❌ Import-Module: The specified module 'ABI.FigmaSync' was not loaded

📝 Giải pháp:
   .\scripts\install-ui-sync-global.ps1
   Restart PowerShell
```

**If server không chạy:**
```
❌ Connection error: ECONNREFUSED

📝 Giải pháp:
   cd src/mcp-server
   npm start
```

---

## 🚀 Hướng Dẫn Chi Tiết

### Chiều 1: Pull - Từ Figma Ra Code (Dành cho Dev)

**Cơ chế Kỹ Thuật (Lưu ý quan trọng)**:
Antigravity **KHÔNG** đọc file `.fig` lưu trên máy bạn. Thay vào đó, nó "hỏi" Figma trực tiếp qua MCP:
*   *"Layer đang chọn có màu gì?"* -> Figma trả về JSON `{ "fails": [{ "color": "#FF0000" }] }`.
*   Antigravity phân tích JSON đó để viết code.

**Bước 1: Sync Design Tokens**
*   **Lệnh**: "Sử dụng MCP, đọc tất cả Color Styles trong file Figma này và cập nhật vào `src/styles/variables.css`."
*   **Hành động của AI**:
    1.  Gọi `mcp.list_styles()` -> Nhận về danh sách JSON (KHÔNG phải file).
    2.  Parse JSON -> Convert sang CSS Variables format `--primary: #2563EB`.
    3.  Ghi đè nội dung vào file CSS local.

**Bước 2: Pixel-Perfect Implementation**
*   **Lệnh**: "Đọc layer `Card` đang chọn và viết component React + Tailwind."
*   **Hành động của AI**:
    1.  Gọi `mcp.read_selection()` -> Nhận về cây dữ liệu JSON khổng lồ mô tả layer (gồm padding, shadow, border...).
    2.  Mapping:
        *   `itemSpacing: 16` -> `gap-4`
        *   `paddingTop: 24` -> `pt-6`
        *   `effect: drop-shadow` -> `shadow-lg`
    3.  Generate code chính xác từng pixcel.

### Chiều 2: Push - Từ Ý Tưởng Vào Figma (Dành cho Designer/PO)

**Bước 3: Generate Wireframes**
*   **Lệnh**: "Dựa trên `docs/analysis/project-brief.md`, hãy vẽ cho tôi một Dashboard Frame cơ bản trên Figma."
*   **Hành động của AI**:
    1.  Đọc file requirement local.
    2.  Gọi `mcp.create_frame(name="Dashboard")`.
    3.  Gọi `mcp.create_text()` và `mcp.create_rectangle()` để dựng bố cục.

**Bước 4: Design Audit & Fix**
*   **Lệnh**: "Kiểm tra toàn bộ text trong Frame 'Landing Page', nếu cái nào size nhỏ hơn 12px thì báo cáo lại."
*   **Hành động của AI**:
    1.  Gọi `mcp.get_page_structure()`.
    2.  Duyệt qua danh sách nodes (Recursive traversal).
    3.  Filter node có `fontSize < 12`.
    4.  Trả về báo cáo Markdown cho người dùng.

---

## 🛠️ MCP Toolset Reference

Dưới đây là các công cụ MCP lõi được sử dụng trong workflow này:

| Tool Name | Direction | Chức Năng |
| :--- | :--- | :--- |
| `read_selection` | 🔼 Pull | Lấy thông tin chi tiết của layer đang chọn |
| `get_page_structure` | 🔼 Pull | Quét toàn bộ cây thư mục của Page |
| `create_node` | 🔽 Push | Tạo mới Frame, Rectangle, Text... |
| `set_properties` | 🔽 Push | Thay đổi màu sắc, kích thước, nội dung |
| `list_styles` | 🔼 Pull | Lấy danh sách Color/Text Styles |

---

## 💡 Pro Tips

*   **Context là vua**: Trước khi chạy `/ui-sync`, hãy mở đúng file Design và chọn đúng Layer trên Figma.
*   **Kiểm tra kết nối**: MCP Server tự động chạy khi Cursor khởi động. Kiểm tra plugin Figma hiển thị "Connected to ABI Agent" (màu xanh).
*   **Iterative Process**: Đừng mong AI vẽ đẹp ngay lần đầu. Hãy dùng vòng lặp: Vẽ (Push) -> Review -> Sửa (Push) -> Code (Pull).

---

## ⚙️ Setup Requirements (v2.0 - PowerShell)

**One-time setup (< 2 minutes):**

1. ✅ **Install PowerShell Module** (run once):
   ```powershell
   cd D:\PI\GrowMindset\ABI-framework
   .\scripts\install-ui-sync-global.ps1
   ```
   
2. ✅ **Restart PowerShell** to auto-load module

3. ✅ **Start Figma Server** (if not running):
   ```powershell
   cd D:\PI\GrowMindset\ABI-framework\src\mcp-server
   npm start
   ```
   Leave terminal open (server must run in background)

4. ✅ **Open Figma Desktop** with plugin imported

**Verification:**
```powershell
Test-FigmaConnection
# Should return: Connected = True, PluginCount > 0
```

**Cross-Workspace Usage:**

Nếu dùng ở workspace khác (ví dụ: Nhatot):
```powershell
# Option 1: Already installed globally (just use /ui-sync)
# Option 2: Copy module manually
Copy-Item "D:\PI\GrowMindset\ABI-framework\modules\ABI.FigmaSync" `
          -Destination "D:\PI\GrowMindset\Nhatot\.abi\modules\" -Recurse
```

Module đã install global → Hoạt động ở **mọi workspace**, không cần config thêm!

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Sync tokens | `cm-design-system` | Token Export |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Không sử dụng design tokens (màu sắc/kích thước) được định nghĩa trước
- Bỏ qua naming convention của Figma
- Tạo layer rác không gom nhóm (Grouping/Auto-layout)

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "This specific color isn't in tokens, I'll hardcode it just for this UI" | Hardcoding fragments the design system. Add it to tokens or reuse existing ones. |

### ✅ Verification Checklist
- [ ] Are variables exported and mapped correctly?
- [ ] Is Auto-layout utilized for generated Figma frames?
