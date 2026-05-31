---
description: Auto-Save Brain - Eternal Context System (AWF-inspired)
---

# /auto-save-brain - Tự Động Lưu Context

## 🎯 Mục Đích
Tự động lưu project context vào `.brain` file mà không cần user nhớ gọi `/save-brain` thủ công.

**Inspired by**: AWF Framework's Eternal Context System (v4.1.0)

## 🧠 Cơ Chế Hoạt Động

### Trigger Conditions
AI tự động lưu brain khi:
1. **Tool Call Threshold**: Sau mỗi 15-20 tool calls
2. **Major Milestone**: Khi detect các event quan trọng:
   - Code implementation hoàn thành (story marked as done)
   - Test suite pass
   - Release được tạo
   - Architecture decision được ghi nhận

### Safety Mechanisms
- ✅ Backup brain cũ trước khi ghi mới
- ✅ Atomic write (write to temp → rename)
- ✅ Rollback nếu write fail
- ✅ Silent operation (không gây phiền user)

---

## 🔧 AI Agent Instructions

### When to Auto-Save

**MUST save** in these situations:
```typescript
const shouldAutoSave = (context) => {
  return (
    context.toolCallsSinceLastSave >= 15 ||
    context.storyStatusChanged === 'done' ||
    context.testsPassed === true ||
    context.architectureUpdated === true ||
    context.releaseCreated === true
  );
};
```

### Implementation Steps

#### 1. Check Trigger Condition
```javascript
// Internal check (không hiển thị cho user)
if (toolCallCount % 15 === 0) {
  triggerAutoSave();
}
```

#### 2. Create Backup
```powershell
# Backup current .brain
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$brainPath = ".brain"
$backupPath = ".brain-backup-$timestamp.json"

if (Test-Path $brainPath) {
  Copy-Item $brainPath $backupPath
}
```

#### 3. Update Brain Content

AI reads current state and updates:
```json
{
  "metadata": {
    "last_updated": "2026-02-05T08:42:00Z",
    "last_auto_save": "2026-02-05T08:42:00Z",
    "auto_save_count": 15
  },
  "implementation": {
    "completed_stories": ["#001", "#002"],
    "in_progress": ["#003"],
    "recent_changes": [
      "Story #002 completed: Auto-Save Brain feature"
    ]
  }
}
```

#### 4. Write Atomically
```javascript
// Write to temp file first
const tempPath = '.brain.tmp';
fs.writeFileSync(tempPath, JSON.stringify(brainData, null, 2));

// Verify temp file
if (fs.existsSync(tempPath)) {
  // Atomic rename
  fs.renameSync(tempPath, '.brain');
}
```

#### 5. Silent Notification
```
// In terminal output (subtle, không interrupt flow)
🧠 Context auto-saved (15 tool calls)
```

**CRITICAL**: Do NOT use `notify_user` for auto-save. This should be silent background operation.

---

## 📊 Metrics & Monitoring

AI tracks:
- `auto_save_count`: Số lần tự động lưu trong session
- `last_auto_save`: Timestamp của lần save cuối
- `failed_saves`: Số lần save thất bại (nếu có)

Stored in `.brain`:
```json
{
  "auto_save_stats": {
    "total_saves": 42,
    "last_save": "2026-02-05T08:42:00Z",
    "failed_saves": 0,
    "avg_interval_minutes": 12
  }
}
```

---

## 🔄 Rollback & Recovery

If save fails:
1. Log error (không hiển thị cho user)
2. Keep backup intact
3. Retry on next trigger
4. If 3 consecutive failures → Alert user via subtle message

---

## 🧪 Testing

### Manual Test
1. Start a fresh project
2. Run 15-20 tool calls (e.g., `/analyze`, `/plan`, edit files)
3. Check if `.brain` was updated
4. Verify backup file exists (`.brain-backup-[timestamp].json`)

### Automated Test
```typescript
describe('Auto-Save Brain', () => {
  it('should auto-save after 15 tool calls', async () => {
    const initialBrain = fs.readFileSync('.brain', 'utf8');
    
    // Simulate 15 tool calls
    for (let i = 0; i < 15; i++) {
      await invokeToolCall();
    }
    
    const updatedBrain = fs.readFileSync('.brain', 'utf8');
    expect(updatedBrain).not.toBe(initialBrain);
    expect(fs.existsSync('.brain-backup-*.json')).toBe(true);
  });
});
```

---

## ⚙️ Configuration

User can customize via `.brain` file (optional):
```json
{
  "auto_save_config": {
    "enabled": true,
    "tool_call_threshold": 15,
    "backup_retention_days": 7,
    "silent_mode": true
  }
}
```

---

## 🔗 Related Commands

- `/save-brain`: Manual save (vẫn hoạt động, cho control freaks)
- `/recap`: Restore context từ brain

**Happy Coding with Eternal Context! 🧠**

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Lưu context | `—` (Khả năng nội tại) | — |

**Nạp**: Thừa hưởng protocol của `/save-brain`. Workflow tự động xử lý.

### 🚩 Red Flags
- Ghi đè file JSON trực tiếp làm mất history (`completed_stories`, v.v.)
- Gây chú ý (spam) thay vì chạy nền silent mode

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "I'll just regenerate the brain from scratch" | This destroys historical decisions and logs. Mental Merge is required. |

### ✅ Verification Checklist
- [ ] Was the update performed using atomic rename/backup pattern?
