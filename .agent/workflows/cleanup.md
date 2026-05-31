---
description: Intelligent Cleanup Agent - Dọn dẹp file rác an toàn
---

# /cleanup - Dọn Dẹp Hệ Thống

## 🎯 Mục Đích
Tìm và xóa các file tạm, log, cache (`.abi_tmp`, `.log`) để giải phóng dung lượng và làm sạch workspace.
**Nguyên tắc**: Luôn Dry Run trước, Safety First.

## 📖 Diễn Giải
Cleanup Agent quét các thư mục được chỉ định trong `PathConfig`, phân loại file thành SAFE/REVIEW/KEEP.
Chỉ file SAFE mới được tự động xóa khi có cờ `--force`.

## 🔧 Cách Sử Dụng

```bash
/cleanup           # Dry Run: Quét và báo cáo thôi
/cleanup --logs    # Chỉ quét log files
/cleanup --force   # THỰC HIỆN XÓA (Cẩn thận!)
```

## 📋 Quy Trình (Internal)

### 1. Scan Phase
Agent gọi `Scanner` để quét:
- `.abi_tmp/`
- `tests/fixtures/` (optional)
- Root (chỉ tìm file `.log`, `.tmp`)

### 2. Analyze Phase
Agent gọi `Analyzer` để gán nhãn:
- 🟢 **SAFE**: `.log`, `.tmp`, file trong `.abi_tmp`
- 🟡 **REVIEW**: File lạ, file lớn
- 🔴 **KEEP**: Source code, git

### 3. Report Phase
Agent hiển thị báo cáo MD cho User.

### 4. Execute Phase (`--force`)
Nếu user đồng ý, gọi `Executor` để `unlink` các file SAFE.

---

## 🛠️ AI Agent Instructions

<details>
<summary>Agent Implementation</summary>

When `/cleanup` is invoked:

1.  **Context**: Import modules from `src/mcp-server/cleanup-agent/`.
    - `CleanupScanner`
    - `CleanupAnalyzer`
    - `CleanupExecutor`
    - `getPathConfig`

2.  **Logic**:
    - **Step 1**: Get paths from configuration (`tempDir`, `logsDir`).
    - **Step 2**: `scanner.scan(tempDir)` + scan root for logs.
    - **Step 3**: Loop through files -> `analyzer.analyze(file)`.
    - **Step 4**: Should execute?
        - If NO `--force`: Call `executor.generateReport(results)` -> Print to chat.
        - If `--force`: Call `executor.execute(results)` -> Print summary ("Deleted X files").

3.  **Safety Check**:
    - NEVER delete `.brain`, `.git`, `src/`.
    - Analyzer's "KEEP" status overrides any force flag.

</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Dọn dẹp | `—` (Utility) | — |

**Nạp**: Tự thân, không nạp skill ngoài.

### 🚩 Red Flags
- Xóa file mà chưa dry-run hay user confirm (với force flag)
- Xóa đè vào source code hoặc Master memory (`.brain`)

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "They asked me to clean it up, I'll just delete tmp folders immediately" | Immediate deletion causes data loss. Classify into SAFE/REVIEW/KEEP first. |

### ✅ Verification Checklist
- [ ] Was the Dry Run report shown if the `--force` flag was omitted?
