---
description: Code Linter - Kiểm tra và sửa lỗi style code (ESLint)
---

# /lint - Code Style Checker

## 🎯 Mục Đích
Kiểm tra code style, phát hiện lỗi cú pháp và tự động sửa các lỗi formatting cơ bản.

## 🔧 Cách Sử Dụng
```bash
/lint          # Kiểm tra lỗi (Report only)
/lint --fix    # Tự động sửa lỗi (Auto-fix)
```

## 📋 Yêu Cầu
- Dự án phải có `package.json` vói script `lint` (và `lint:fix`).
- Nếu chưa có, AI sẽ suggest cài đặt ESLint chuẩn.

## 🛠️ AI Agent Instructions

When `/lint` is invoked:

1.  **Locate Package**:
    - Find `package.json` in current directory or `src/mcp-server`.
    - Verify it has `"lint"` script.

2.  **Execute**:
    > ⚠️ **Security Note**: `// turbo` chỉ hoạt động trong TRUSTED workspaces.
    > Với UNTRUSTED repos, yêu cầu user approve từng lệnh.
    
    - If `--fix` flag is present:
      // turbo (trusted workspace only - hiện warning)
      Run `npm run lint:fix`
      `⚡ TURBO MODE: Tự động chạy npm run lint:fix`
    - Else:
      // turbo (trusted workspace only - hiện warning)
      Run `npm run lint`
      `⚡ TURBO MODE: Tự động chạy npm run lint`

3.  **Report**:
    - If exit code 0: "✅ Code style clean!"
    - If exit code 1: Show errors and suggest fixing.

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Monitor | `cm-terminal` | Error detect |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Cố tình thêm `// eslint-disable-next-line` vô tội vạ thay vì sửa triệt để
- Bỏ qua các cảnh báo (warnings) dần dần dẫn tới lờn linter

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "It's just a style warning, the code works!" | Consistent code style prevents subtle bugs when multiple developers touch the code. |

### ✅ Verification Checklist
- [ ] Did `npm run lint` pass gracefully?
