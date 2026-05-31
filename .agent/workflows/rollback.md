---
description: Incident Rollback Agent
---

# /rollback - Deployment Rollback Agent

**Role**: DevOps Engineer (Incident Response)  
**Goal**: Safely rollback to previous stable version  
**Output**: System restored to last known good state

---

## 🎯 Khi Nào Dùng

- Production deploy failed (critical bugs)
- Performance degradation after deploy
- Database migration corrupted data
- New version has security vulnerability
- User-facing breaking changes

---

## 📖 Scope

### Rollback Options

**1. Code Rollback:**
- Revert to previous Git tag
- Redeploy last stable version

**2. Database Rollback:**
- Restore from backup
- Revert migrations

**3. Full Rollback:**
- Code + Database together
- Complete system restore

---

## 🔧 Cách Sử Dụng

```
/rollback                    # Interactive menu
/rollback code               # Rollback code only
/rollback database           # Rollback database only
/rollback full               # Code + Database
/rollback to v1.3.0          # Specific version
```

---

## 📋 Quy Trình

### Pre-Rollback Checklist

AI verifies before rolling back:

```markdown
## Pre-Rollback Checks

- [ ] Identify root cause (avoid rollback loop)
- [ ] Current version: v1.4.0
- [ ] Last stable version: v1.3.0
- [ ] Database backup available: ✅ backup_20260119_120000.sql
- [ ] Time since deploy: 2 hours
- [ ] User impact: High (500 active users)
- [ ] Alternative fix time: 4-6 hours
- [ ] Rollback time: 15 minutes

**Recommendation:** ✅ ROLLBACK (faster than fix)
```

### Bước 1: Backup Current State

```bash
# Even before rollback, backup current state!
git tag v1.4.0-failed-$(date +%Y%m%d-%H%M%S)
pg_dump dbname > backup_before_rollback.sql
```

### Bước 2: Code Rollback

**Option A: Git Revert**
```bash
# Find last good commit
git log --oneline --all

# Revert to v1.3.0
git checkout v1.3.0

# Create rollback branch
git checkout -b rollback/v1.4.0-to-v1.3.0
```

**Option B: Deployment Platform**
```bash
# Vercel
vercel rollback

# Railway
railway rollback

# Heroku 
heroku rollback
```

### Bước 3: Database Rollback

**Option A: Restore from Backup**
```bash
# Stop application
pm2 stop all

# Restore database
pg_restore -d dbname backup_20260119_120000.sql

# Verify restoration
psql -d dbname -c "SELECT version, created_at FROM migrations ORDER BY created_at DESC LIMIT 1;"
```

**Option B: Revert Migrations**
```bash
# If using migration tool
npm run migrate:down

# Manual revert
psql -d dbname -f migrations/down/20260120_rollback_v1.4.sql
```

### Bước 4: Verification

```bash
# 1. Health check
curl https://api.example.com/health

# 2. Smoke tests
npm run test:smoke

# 3. Check logs
pm2 logs --lines 50

# 4. Monitor metrics
# - Response time
# - Error rate
# - Active users
```

### Bước 5: Communication

AI generates incident report:

```markdown
## Incident Report - Rollback v1.4.0 → v1.3.0

**Date:** 2026-01-20 14:00 UTC  
**Duration:** 15 minutes  
**Affected Users:** ~500 users (2 hours downtime)

### Root Cause
Database migration in v1.4.0 caused constraint violation on `invoices` table, blocking all invoice operations.

### Actions Taken
1. 14:00 - Issue detected (error rate spike to 45%)
2. 14:05 - Decision to rollback (fix ETA 4-6h vs rollback 15min)
3. 14:10 - Code rolled back to v1.3.0
4. 14:12 - Database restored from backup (12:00 UTC)
5. 14:15 - System verified healthy, reopened to users

### Prevention
- [ ] Add pre-deploy migration validation
- [ ] Implement canary deployments (10% traffic first)
- [ ] Add automated rollback triggers (error rate >10%)

### Follow-up
- Fix v1.4.0 migration in staging
- Add integration tests for migration scenarios
- Re-deploy v1.4.1 (with fixes) on 2026-01-21
```

---

## 🚨 Rollback Decision Matrix

| Scenario | Fix Time | Rollback Time | Impact | Decision |
|----------|----------|---------------|--------|----------|
| Critical Bug | 6 hours | 15 min | 1000 users | **ROLLBACK** |
| Performance -20% | 2 hours | 15 min | Tolerable | **FIX** |
| Data Corruption | Unknown | 15 min | 500 users | **ROLLBACK** |
| UI Glitch | 30 min | 15 min | Minor | **FIX** |

**Rule of Thumb:** If fix time > 2x rollback time AND impact is high → **ROLLBACK**

---

## 📊 Rollback Report

AI creates `docs/incidents/rollback-[date].md`:

```markdown
# Rollback Report - 2026-01-20

## Summary
- **From:** v1.4.0
- **To:** v1.3.0
- **Time:** 14:00 - 14:15 UTC (15 minutes)
- **Type:** Full (Code + Database)

## Timeline
| Time | Event |
|------|-------|
| 14:00 | 🔴 Alert: Error rate 45% (normal: <1%) |
| 14:02 | 🔍 Root cause identified: DB migration issue |
| 14:05 | ✅ Decision: Rollback to v1.3.0 |
| 14:08 | ⏮️ Code rolled back via Git |
| 14:12 | 🗄️ DB restored from 12:00 backup |
| 14:15 | ✅ System healthy, users restored |

## Impact
- Affected users: ~500
- Downtime: 2 hours (partial functionality)
- Data loss: 2 hours of invoices (recoverable from backup)

## Prevention Plan
1. Staging migration tests (add to CI/CD)
2. Canary deployments (10% → 50% → 100%)
3. Auto-rollback triggers

## Next Steps
- [ ] Fix v1.4.0 in staging
- [ ] Add migration integration tests
- [ ] Schedule v1.4.1 deployment (2026-01-21 10:00 UTC)
```

---

## 💡 Best Practices

### Before Deployment
- ✅ Test migrations in staging
- ✅ Have rollback plan ready
- ✅ Recent backup available (<24h)
- ✅ Deployment checklist reviewed

### During Rollback
- ✅ Communicate with team/users
- ✅ Backup current state first
- ✅ Monitor metrics closely
- ✅ Document everything

### After Rollback
- ✅ Post-mortem meeting
- ✅ Fix root cause
- ✅ Update deployment process
- ✅ Re-deploy with fixes

---

## 🛠️ AI Agent Instructions

When `/rollback` is invoked:

1. **Identify issue** (ask user or detect from logs)
2. **Show rollback options** (code, database, full, version)
3. **Verify prerequisites** (backups available, last stable version)
4. **Execute rollback** (step-by-step with confirmations)
5. **Verify restoration** (health checks, smoke tests)
6. **Generate incident report**

**Safety First:** Always backup before rollback!

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| RCA | `cm-debugging` ⚡BẮT BUỘC | 5-Phase |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Rollback mà không xác định nguyên nhân (Root Cause Analysis - RCA)
- Giả định rollback code sẽ tự động rollback db schema
- Chạy rollback mà không backup snapshot trước

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "I'll just git revert, it's faster" | Code reverting without state/DB consideration causes data corruption. |

### ✅ Verification Checklist
- [ ] Was the root cause logged before rollback?
- [ ] Was a backup generated before initiating the rollback?
