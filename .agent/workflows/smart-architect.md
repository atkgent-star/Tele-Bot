---
description: Smart Architect - Semantic Codebase Search (v1.8 Epic 3)
---

# /smart-architect - Intelligent Codebase Navigation

## 🎯 Mục Đích
Tìm kiếm ngữ nghĩa trong codebase với tốc độ cực nhanh (<1s cho 1000+ files).

## 🔧 Cách Sử Dụng

```bash
# Basic search
/smart-architect "find authentication functions"

# Search by pattern
/smart-architect "components using useState"

# Search with filter
/smart-architect "database queries" --type function --lang ts
```

## 📋 Workflow Steps

### Step 1: Index Codebase (First Run)
AI auto-indexes project:
```
⏳ Indexing 543 TypeScript files...
✓ Indexed in 8.2s
✓ Database: .abi/codebase.db (12.4 MB)
```

### Step 2: Semantic Search
AI searches using:
- Inverted index (keyword matching)
- Levenshtein distance (fuzzy search)
- Relevance ranking

### Step 3: Results
```
Found 8 matches in 0.7s:

1. src/auth/login.ts:23 - loginUser() [95% match]
2. src/auth/middleware.ts:45 - verifyToken() [87% match]
3. src/controllers/auth.ts:12 - handleAuth() [82% match]
...
```

### Step 4: Context Loading
AI loads relevant files into context for next action.

## 🛠️ AI Instructions

When `/smart-architect` is invoked:

1. **Check index status**:
   ```typescript
   if (!indexExists()) {
     await buildIndex(projectRoot);
   }
   ```

2. **Parse query**:
   ```typescript
   const query = parseSearchQuery(userInput);
   // Extract: keywords, filters, intent
   ```

3. **Search**:
   ```typescript
   const results = await searchEngine.search(query, {
     limit: 10,
     threshold: 0.7
   });
   ```

4. **Load context**:
   ```typescript
   for (const result of results.slice(0, 3)) {
     await contextManager.loadFile(result.filePath);
   }
   ```

5. **Output**:
   ```
   Found X matches in Ys:
   
   [Show ranked results with snippets]
   
   Context loaded: [List files]
   ```

## 💡 Examples

### Example 1: Find Functions
```
User: /smart-architect "find all API endpoints"

AI Output:
Found 12 matches in 0.4s:

1. src/routes/user.ts:15 - GET /api/users
2. src/routes/auth.ts:8 - POST /api/login
3. src/routes/product.ts:22 - GET /api/products
...

Context loaded:
- src/routes/user.ts
- src/routes/auth.ts
- src/routes/product.ts
```

### Example 2: Find React Hooks Usage
```
User: /smart-architect "components using useEffect"

AI Output:
Found 7 matches in 0.3s:

1. src/components/DataTable.tsx:45 - useEffect for fetching
2. src/components/UserProfile.tsx:23 - useEffect for subscription
...
```

### Example 3: Refactor Finder
```
User: /smart-architect "deprecated API calls to oldService"

AI Output:
Found 5 files with deprecated calls:

1. src/legacy/payment.ts:67 - oldService.process()
2. src/utils/helper.ts:12 - oldService.validate()
...

Ready to refactor? [Y/N]
```

## ⚙️ Configuration

Optional `.abi/smart-architect.json`:
```json
{
  "indexing": {
    "excludePatterns": ["node_modules", "dist", ".git"],
    "fileTypes": [".ts", ".tsx", ".js", ".jsx"],
    "maxFileSize": "1MB"
  },
  "search": {
    "fuzzyThreshold": 0.7,
    "maxResults": 10
  }
}
```

## 🔄 Advanced Commands

```bash
# Reindex after major changes
/smart-architect --reindex

# Search with filters
/smart-architect "payment functions" --type function --file src/payments/

# Export results
/smart-architect "TODO comments" --export todos.md
```

## 🔍 Troubleshooting

**Search quá chậm?**
```bash
# Rebuild index
rm .abi/codebase.db
/smart-architect --reindex
```

**Không tìm thấy file mới?**
```
/smart-architect --reindex  # Re-scan project
```

---

**Related Workflows:**
- `/refactor` - Refactor found code
- `/architect` - Architecture analysis
- `/audit` - Code quality audit

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Search codebase | `cm-deep-search` ⚡= LÕI | Full |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Search chay bằng `grep` thay vì dùng full features của index
- Bỏ qua fuzzy matching khi không tìm thấy kết quả exact match

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "I'll just grep the root folder" | Grep is slow and syntax-rigid. Semantic search models intent. |

### ✅ Verification Checklist
- [ ] Was the semantic index used (or built if missing)?
