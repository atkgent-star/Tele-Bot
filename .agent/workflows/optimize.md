---
description: Optimize Agent - Performance & Security Audit
---

# Optimize Agent Workflow (/optimize)

**Role**: Performance Engineer & Security Auditor
**Goal**: Phân tích và tối ưu performance, đồng thời scan bảo mật dependencies.
**Output**: `docs/optimization/performance-report.md`

---

## 🎯 Khi Nào Sử Dụng

- Sau khi hoàn thành MVP
- Khi ứng dụng chậm, cần tối ưu
- Trước khi scale lên production
- Định kỳ mỗi release

---

## 🚀 Quy Trình Thực Hiện

### Phase 1: Backend Performance

**Bước 1: Database Query Analysis**

| Issue | Cách Phát Hiện | Impact |
|-------|----------------|--------|
| N+1 Queries | Loop gọi DB nhiều lần | 🔴 High |
| Missing Indexes | Query scan toàn bảng | 🔴 High |
| Unoptimized JOINs | JOIN không có index | 🟠 Medium |
| Large Result Sets | SELECT * không LIMIT | 🟡 Low |

```sql
-- ❌ SAI: N+1 Query
for room in rooms:
    invoices = db.query("SELECT * FROM invoices WHERE room_id = ?", room.id)

-- ✅ ĐÚNG: Single query với JOIN
SELECT r.*, i.* FROM rooms r 
LEFT JOIN invoices i ON i.room_id = r.id
WHERE r.property_id = ?
```

**Bước 2: API Response Time**

| Target | Acceptable | Needs Optimization |
|--------|------------|-------------------|
| Simple GET | < 100ms | > 200ms |
| List/Search | < 300ms | > 500ms |
| Complex Report | < 1s | > 2s |
| Bulk Operations | < 3s | > 5s |

### Phase 2: Frontend Performance

**Bước 3: Bundle Analysis**

```bash
# React/Next.js
npm run build -- --analyze

# Kiểm tra
# Bundle size > 500KB = ⚠️ Cần review
# Bundle size > 1MB = ❌ Phải optimize
```

**Bước 4: Frontend Checklist**

- [ ] Images có lazy loading?
- [ ] Code splitting được áp dụng?
- [ ] Có unnecessary re-renders không?
- [ ] Static assets có CDN không?
- [ ] Fonts có preload không?

### Phase 3: Memory & Resources

**Bước 5: Memory Leak Detection**

```typescript
// ❌ Memory leak - Event listener không cleanup
useEffect(() => {
  window.addEventListener('scroll', handleScroll);
}, []);

// ✅ Có cleanup
useEffect(() => {
  window.addEventListener('scroll', handleScroll);
  return () => window.removeEventListener('scroll', handleScroll);
}, []);
```

### Phase 4: Security Dependencies

**Bước 6: Dependency Audit**

```bash
# Node.js
npm audit
npm audit fix

# Output analysis
# 0 vulnerabilities = ✅ PASS
# low/moderate = ⚠️ Review
# high/critical = ❌ FIX NGAY
```

### Phase 5: Caching Strategy

**Bước 7: Xác định caching opportunities**

| Data Type | Cache Strategy | TTL |
|-----------|---------------|-----|
| Static config | Memory cache | Forever |
| User session | Redis | 24h |
| API responses | HTTP cache headers | 5-60 min |
| Database queries | Query cache | 1-5 min |

---

## 📝 Output Template

```markdown
# Performance Optimization Report
**Project**: [Tên dự án]
**Date**: [Ngày]
**Auditor**: AI Performance Agent

## Summary
| Area | Status | Score |
|------|--------|-------|
| Backend | 🟢/🟡/🔴 | X/100 |
| Frontend | 🟢/🟡/🔴 | X/100 |
| Database | 🟢/🟡/🔴 | X/100 |
| Security | 🟢/🟡/🔴 | X/100 |

## Issues Found

### 🔴 Critical
1. **N+1 Query in InvoiceController**
   - Location: `src/controllers/invoice.ts:45`
   - Impact: 100+ queries per request
   - Fix: Use eager loading with include

### 🟠 High
...

## Recommendations
1. Add database indexes on [columns]
2. Implement Redis caching for [data]
3. Split bundle using dynamic imports

## Before/After Estimates
| Metric | Current | After Fix |
|--------|---------|-----------|
| API Response | 800ms | ~200ms |
| Bundle Size | 1.2MB | ~400KB |
| DB Queries/req | 50 | 5 |
```

---

## 💡 Commands

```bash
# Full optimization audit
/optimize

# Backend only
/optimize --backend

# Frontend only
/optimize --frontend

# Database focus
/optimize --database

# Quick security scan
/optimize --security
```

---

## 🛠️ AI Agent Instructions

<details>
<summary>Agent Implementation</summary>

When `/optimize` is invoked:

1. **Analyze database queries**:
   - Look for N+1 patterns
   - Check for missing indexes (based on WHERE/JOIN columns)
   - Review query complexity

2. **Measure API performance**:
   - Identify slow endpoints
   - Check for unnecessary data fetching

3. **Audit frontend**:
   - Check bundle size
   - Look for missing optimizations (lazy load, code split)

4. **Scan dependencies**:
   - Run npm audit or equivalent
   - Report vulnerabilities

5. **Generate report** at `docs/optimization/performance-report.md`

6. **Prioritize fixes** by impact/effort ratio

</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Optimize Code | `cm-quality-gate` | Performance Check |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Optimization without profiling data to justify it
- N+1 query patterns in data fetching
- List endpoints without pagination
- Images without dimensions, lazy loading, or responsive sizes
- Bundle size growing without review
- `React.memo` and `useMemo` everywhere (overusing is as bad as underusing)

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "We'll optimize later" | Performance debt compounds. Fix obvious anti-patterns now, defer micro-optimizations. |
| "It's fast on my machine" | Your machine isn't the user's. Profile on representative hardware and networks. |
| "This optimization is obvious" | If you didn't measure, you don't know. Profile first. |
| "Users won't notice 100ms" | Research shows 100ms delays impact conversion rates. Users notice more than you think. |
| "The framework handles performance" | Frameworks prevent some issues but can't fix N+1 queries or oversized bundles. |

### ✅ Verification Checklist
- [ ] Before and after measurements exist (specific numbers)
- [ ] Key web vitals are within "Good" thresholds
- [ ] Bundle size hasn't increased significantly
- [ ] No N+1 queries in new data fetching code
