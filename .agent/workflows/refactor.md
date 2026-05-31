---
description: Code Refactoring Agent
---

# /refactor - Code Refactoring Agent

**Role**: Senior Developer (Refactoring Specialist)  
**Goal**: Dọn dẹp code để dễ đọc, dễ maintain, tối ưu performance  
**Output**: Refactored code + Refactor report

---

## 🎯 Khi Nào Dùng

- Code hoạt động nhưng messy, khó đọc
- Sau khi export code từ Figma (thường có duplicate styles)
- Trước khi release (clean up tech debt)
- Khi có code smell (long functions, duplicated logic)

---

## 📖 Scope

### Refactor Gì?

**1. Code Structure:**
- Extract reusable components
- Split long functions (>50 lines)
- Remove duplicated code
- Apply SOLID principles

**2. CSS/Styles (Figma Export):**
- Remove duplicate CSS classes
- Consolidate similar styles into design tokens
- Extract common patterns to utility classes
- Optimize selector specificity

**3. Performance:**
- Remove unused imports
- Optimize database queries
- Cache expensive computations
- Lazy load components

**4. Code Smells:**
- Magic numbers → Constants
- Long parameter lists → Objects
- Nested conditionals → Early returns
- Deep nesting → Flattening

---

## 🔧 Cách Sử Dụng

```
/refactor                  # Refactor toàn bộ project
/refactor <file>           # Refactor file cụ thể
/refactor --scope styles   # Chỉ refactor CSS/styles
/refactor --scope logic    # Chỉ refactor business logic
```

---

## 📋 Quy Trình

### Bước 1: Phân Tích Code Smells

AI scan code để tìm:
- Functions > 50 lines
- Cyclomatic complexity > 10
- Duplicated code blocks
- Unused variables/imports
- Magic numbers

**Example Output:**
```
Code Smells Detected:

1. Long Function (78 lines)
   File: src/components/PropertyCard.tsx
   Function: PropertyCard.render()
   Recommendation: Extract into smaller components

2. Duplicated Logic (4 instances)
   Pattern: formatCurrency(value)
   Locations:
   - src/components/InvoiceTable.tsx:45
   - src/components/PropertyCard.tsx:67
   - src/utils/formatters.ts:12
   - src/pages/Dashboard.tsx:89
   Recommendation: Create utility function
```

### Bước 2: Đề Xuất Refactoring Plan

AI tạo plan với priority:

```markdown
## Refactoring Plan

### P0 - Critical (Must Do)
1. Extract PropertyCard.render() into sub-components
   - Benefit: Reduce complexity from 18 to <10
   - Effort: 30 minutes

2. Consolidate formatCurrency() into utils
   - Benefit: DRY principle, easier to maintain
   - Effort: 15 minutes

### P1 - High Priority (Should Do)
3. Remove 12 unused imports
   - Benefit: Smaller bundle size
   - Effort: 5 minutes

### P2 - Nice to Have
4. Refactor nested conditionals in handleSubmit()
   - Benefit: Easier to read
   - Effort: 20 minutes
```

### Bước 3: Execute Refactoring

AI refactor code với examples:

**Before:**
```typescript
// ❌ Long function, magic numbers, duplicated logic
function PropertyCard({ property }) {
  const monthlyRevenue = property.rooms.reduce((sum, room) => {
    if (room.status === 'occupied') {
      return sum + room.rent + (room.electric * 3500) + (room.water * 15000);
    }
    return sum;
  }, 0);
  
  const formattedRevenue = monthlyRevenue.toLocaleString('vi-VN') + ' ₫';
  
  // ... 70 more lines ...
}
```

**After:**
```typescript
// ✅ Extracted, constants, utility functions
const UTILITY_PRICES = {
  ELECTRIC_PER_KWH: 3500,
  WATER_PER_M3: 15000,
} as const;

function calculateRoomRevenue(room: Room): number {
  if (room.status !== 'occupied') return 0;
  
  return room.rent 
    + (room.electric * UTILITY_PRICES.ELECTRIC_PER_KWH)
    + (room.water * UTILITY_PRICES.WATER_PER_M3);
}

function PropertyCard({ property }: Props) {
  const monthlyRevenue = property.rooms
    .reduce((sum, room) => sum + calculateRoomRevenue(room), 0);
  
  const formattedRevenue = formatCurrency(monthlyRevenue);
  
  return <PropertyCardUI revenue={formattedRevenue} property={property} />;
}
```

### Bước 4: Test & Verify

AI verify refactored code:
- Run existing tests (must all pass)
- Check bundle size change
- Verify no regressions

---

## 📊 Refactor Report

AI tạo `docs/refactor/refactor-report-[date].md`:

```markdown
# Refactor Report - 2026-01-20

## Summary
- Files refactored: 5
- Lines reduced: 247 → 189 (-23%)
- Complexity reduced: Avg 12.5 → 7.3
- Duplicated code: 8.2% → 1.1%

## Changes Made

### 1. PropertyCard Component
**File:** `src/components/PropertyCard.tsx`

**Before:** 78 lines, complexity 18  
**After:** 25 lines, complexity 6

**Changes:**
- Extracted `calculateRoomRevenue()` helper
- Moved utility prices to constants
- Split render logic into `PropertyCardUI`

**Impact:** -53 lines, -67% complexity

### 2. Utility Functions Consolidation
**Created:** `src/utils/currency.ts`

**Consolidated:**
- `formatCurrency()` - previously duplicated 4x
- `formatPercentage()` - previously duplicated 2x

**Impact:** Removed 6 duplicates

## Metrics

| Metric | Before | After | Change |
|--------|--------|-------|--------|
| Total Lines | 2,450 | 2,203 | -247 (-10%) |
| Avg Complexity | 12.5 | 7.3 | -42% |
| Duplicated Code | 8.2% | 1.1% | -87% |
| Bundle Size | 245 KB | 238 KB | -7 KB |

## Tests
✅ All 87 tests passed  
✅ No regressions detected  
✅ Performance benchmarks unchanged
```

---

## 💡 Best Practices

### DRY (Don't Repeat Yourself)
- Duplicate code > 3 lines → Extract function
- Duplicate logic → Create utility
- Duplicate styles → Create design token

### SOLID Principles
- Single Responsibility: One function, one purpose
- Open/Closed: Easy to extend, hard to break
- Liskov Substitution: Subtypes work everywhere
- Interface Segregation: Small, focused interfaces
- Dependency Inversion: Depend on abstractions

### Naming Conventions
- ✅ `calculateMonthlyRevenue()` - Clear verb + noun
- ❌ `doStuff()` - Vague
- ✅ `isUserAdmin()` - Boolean prefix
- ❌ `userAdmin()` - Ambiguous

---

## 🛠️ AI Agent Instructions

When `/refactor` is invoked:

1. **Scan for code smells**
2. **Prioritize refactorings** (P0, P1, P2)
3. **Execute refactorings** with examples
4. **Run tests** to verify
5. **Generate report** with metrics
6. **Update code** if tests pass

**Auto-refactor only if safe:**
- Remove unused imports ✅
- Extract constants ✅
- Consolidate duplicates ✅
- Complex restructuring → Ask user first ⚠️

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Refactoring | `cm-code-review` | Code Smells |
| Check Hồi Quy | `cm-tdd` | Phase 4 |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Simplification that requires modifying tests to pass (you likely changed behavior)
- "Simplified" code that is longer and harder to follow than the original
- Renaming things to match your preferences rather than project conventions
- Removing error handling because "it makes the code cleaner"
- Simplifying code you don't fully understand
- Batching many simplifications into one large, hard-to-review commit
- Refactoring code outside the scope of the current task without being asked

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "It's working, no need to touch it" | Working code that's hard to read will be hard to fix later. Simplifying saves time on every future change. |
| "Fewer lines is always simpler" | Simplicity is about comprehension speed, not line count. |
| "I'll just quickly simplify this unrelated code too" | Unscoped simplification creates noisy diffs and risks regressions. Stay focused. |
| "The types make it self-documenting" | Types document structure, not intent. |
| "I'll refactor while adding this feature" | Separate refactoring from feature work. Mixed changes are harder to review and revert. |

### ✅ Verification Checklist
- [ ] All existing tests pass without modification
- [ ] Build succeeds with no new warnings
- [ ] Linter/formatter passes (no style regressions)
- [ ] Each simplification is a reviewable, incremental change
- [ ] The diff is clean — no unrelated changes mixed in
- [ ] No error handling was removed or weakened
