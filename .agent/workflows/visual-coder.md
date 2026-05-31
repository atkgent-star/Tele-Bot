---
description: Visual Coder - Screenshot to React Code (v1.8 Epic 2)
---

# /visual-coder - Screenshot to React Component

## 🎯 Mục Đích
Chuyển đổi UI screenshot thành React component với Tailwind CSS, kèm hot reload preview.

## 🔧 Cách Sử Dụng

```bash
# Basic: Convert screenshot hiện tại
/visual-coder

# With description
/visual-coder "Create login form component"

# Advanced options
/visual-coder --framework react --styling tailwind --typescript
```

## 📋 Workflow Steps

### Step 1: Upload Screenshot
User upload hoặc paste screenshot vào chat.

### Step 2: AI Analysis
- GPT-4 Vision phân tích UI structure
- Xác định: Layout, Components, Colors, Typography, Spacing

### Step 3: Code Generation
AI generates:
```
src/components/GeneratedComponent.tsx
src/styles/component.css (if needed)
```

### Step 4: Preview Server
AI auto-starts Vite preview:
```
✓ Preview running at http://localhost:5173
✓ Hot reload enabled
```

### Step 5: Iteration
User feedback → AI refines → Preview updates

## 🛠️ AI Instructions

When `/visual-coder` is invoked:

1. **Check for screenshot**:
   - If no screenshot → Ask "Please upload UI screenshot"
   - If screenshot exists → Proceed

2. **Analyze with GPT-4 Vision**:
   ```typescript
   const analysis = await analyzeScreenshot(imageUrl, {
     framework: 'react',
     styling: 'tailwind',
     typescript: true
   });
   ```

3. **Generate code**:
   - Use `src/mcp-server/visual-coder/code-generator.ts`
   - Apply Prettier formatting
   - Add TypeScript types

4. **Create preview**:
   - Use `src/mcp-server/visual-coder/preview-server.ts`
   - Start Vite dev server on port 5173
   - Enable hot module replacement

5. **Output**:
   ```
   ✅ Component created: src/components/LoginForm.tsx
   🎨 Preview: http://localhost:5173
   
   [Show code snippet]
   ```

## 💡 Examples

### Example 1: Login Form
```
User: *uploads login form screenshot*
User: /visual-coder

AI Output:
✓ Analyzed: Login form with email, password, remember me
✓ Generated: src/components/LoginForm.tsx (120 lines)
✓ Preview: http://localhost:5173
```

### Example 2: Dashboard with Dark Mode
```
User: *uploads dashboard screenshot*
User: /visual-coder "Add dark mode support"

AI Output:
✓ Component with dark mode variants
✓ Tailwind dark: classes applied
✓ Preview with theme toggle
```

## ⚙️ Configuration

Optional `.abi/visual-coder.json`:
```json
{
  "framework": "react",
  "styling": "tailwind",
  "typescript": true,
  "preview": {
    "port": 5173,
    "hot": true
  }
}
```

## 🔍 Troubleshooting

**Preview không hiển thị?**
```bash
netstat -ano | findstr :5173
pkill -f vite
```

**Code không đúng với screenshot?**
```
/visual-coder --refine "Make card shadows more prominent"
```

---

**Related Workflows:**
- `/implement` - Implement backend logic
- `/test` - Generate tests for component
- `/design` - Design system integration

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Screenshot | `cm-ui-preview` | Stitch |
| UX Check | `cm-ux-master` | Rules |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Hardcoded layout values (width: 500px) thay vì responsive
- Màu sắc chệch chuẩn so với Design System hiện tại
- Thiếu các state tương tác (Hover, Active, Focus, Disabled)

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "I'll make it pixel-perfect first, then make it responsive" | Responsive must be native to the generated code. |

### ✅ Verification Checklist
- [ ] Does the generated component match the screenshot intent?
- [ ] Are Tailwind utility classes used instead of inline styles?
