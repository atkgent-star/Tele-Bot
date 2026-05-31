---
description: Release Agent - Automates the 6-step release process (QA -> Backup -> Docs -> Version -> Package -> Deploy)
---

# /release - Official Release Workflow

## 🎯 Mục Đích
Tự động hóa quy trình phát hành phiên bản phần mềm theo chuẩn **ABI Release Process (6 Steps)**.
Đảm bảo chất lượng (QA), an toàn (Backup), và đầy đủ tài liệu (Docs) trước khi deploy.

## 📖 Quy Trình 6 Bước (Standard)

### Step 1: 🔍 Pre-flight Check (Quality Gate)
- **Tự động chạy**: `/qa`
- **Điều kiện**: Nếu QA fail (Lint/Test/Security) -> **STOP** release ngay lập tức.
- **Yêu cầu**: Git working tree phải sạch (clean).

### Step 2: 💾 (Smart) Backup
- **Hành động**: Tạo clean snapshot bằng `git archive`.
- **Lệnh**: `git archive --format=zip --output releases/backups/vX.Y.Z-pre-release.zip HEAD`
- **Lợi ích**: Tự động loại bỏ rác (`node_modules`, `dist`, `.git`, ignored files).
- **Mục đích**: Rollback point sạch sẽ.

### Step 3: 📚 Documentation (Auto-Update)
- **Bắt buộc**:
  - Update `CHANGELOG.md` (từ git commits).
  - Update `package.json` version.
  - Tạo `docs/releases/RELEASE_NOTES_vX.Y.Z.md`.
- **Có điều kiện** (Check git diff):
  - `README.md` (nếu có đổi setup).
  - `USER_GUIDE.html` (nếu có tính năng mới).
  - `CHEATSHEET.html` (nếu có workflow mới).

### Step 4: 🏷️ Versioning (SemVer)
- **Strategy**: Semantic Versioning (`MAJOR.MINOR.PATCH`).
- **Tùy chọn**:
  - `patch`: Bug fixes (v1.0.0 -> v1.0.1)
  - `minor`: Features (v1.0.0 -> v1.1.0)
  - `major`: Breaking changes (v1.0.0 -> v2.0.0)

### Step 5: 📦 Packaging (Build Artifacts)
- **Hành động**: Build và đóng gói file chạy (Deployable Artifacts).
- **Lệnh Build**: `npm run build` (hoặc lệnh tương ứng của project).
- **Lệnh Pack**: Tùy loại dự án (AI tự xác định):
  - **Static Web / SPA (Vite/React)**: Nén `dist/`.
    - *Note*: Config router/nginx nằm ở phía server, không cần đóng gói.
  - **SSR Web (Next.js)**: Nén `.next/` + `public/` + `package.json` + `next.config.js`.
  - **Backend (Node.js)**: Nén `dist/` + `package.json` + `.env.example`.
  - **Library**: Nén `lib/`.
- **Output**: `releases/builds/vX.Y.Z-deploy.zip`
- **Mục đích**: File nhẹ nhất có thể để upload lên Production Server.

### Step 6: 🚀 Publish & Deploy
- **Git**:
  - Commit: `chore(release): vX.Y.Z`
  - Tag: `vX.Y.Z`
  - Push: `git push --tags`
- **Thông báo**: Hiển thị hướng dẫn deploy cụ thể cho version này.

---

## 🔧 Cách Sử Dụng

```bash
/release           # Interactive mode (Hỏi chọn version)
/release patch     # Release patch version
/release minor     # Release minor version (Feature add)
/release major     # Release major version (Breaking change)
```

---

## 🛠️ AI Agent Instructions

When `/release` is invoked:

1.  **Phase 1: Validation**
    - Check git status. If dirty -> Warn user.
    - Run `/qa`. If fail -> Stop.

2.  **Phase 2: Prepare**
    - Execute Smart Backup:
      ```bash
      git archive --format=zip --output releases/backups/vX.Y.Z-pre-release.zip HEAD
      ```
    - Note: This guarantees no `node_modules` or "trash files" are included.
    - Determine Version: Parse args or suggest based on recent commits.

3.  **Phase 3: Update Docs**
    - Read `task.md` or git log to summarize changes.
    - Generate `RELEASE_NOTES.md`.
    - Update `CHANGELOG.md`.

4.  **Phase 4: Bump & Build**
    - Update `package.json`.
    - Run `npm run build` (if script exists).
    - **Determine Artifacts (Smart Detect)**:
      - **SPA (Vite/CRA)**: Zip `dist/`. (Router config is handled by Web Server).
      - **SSR (Next.js/Nuxt)**: Zip `.next` + `public` + `package.json` + `next.config.js`.
      - **Backend**: Zip `dist` + `package.json` + `.env.example`.
    - **Create Zip**:
      ```powershell
      Compress-Archive -Path <DetectedFolders> -DestinationPath releases/builds/vX.Y.Z-deploy.zip
      ```

5.  **Phase 5: Commit & Tag**
    - `git add .`
    - `git commit -m "chore(release): vX.Y.Z"`
    - `git tag vX.Y.Z`

6.  **Phase 6: Push to Remote (CRITICAL)**
    - `git push origin main`
    - `git push --tags`
    - **VERIFY**: Check GitHub to ensure the tag exists.

7.  **Phase 7: Finish**
    - Notify user "Release Success".
    - Provide Deploy Command.

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Trước khi Pack | `cm-safe-deploy` ⚡BẮT BUỘC | Phase 1 |
| Sau khi Deploy | `cm-quality-gate` | Post-deploy |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Releasing without running tests or security scans
- Unclear rollback mechanism in case of production failure
- Changing code directly on the release branch without tests
- Missing release notes or changelogs
- "Silent" releases that stakeholders are unaware of

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "It's a small fix, just deploy it" | Small fixes cause the biggest outages. Follow the pipeline. |
| "We can rollback by reverting the commit" | Data migrations are rarely fully revertible. Test thoroughly first. |

### ✅ Verification Checklist
- [ ] Did the CI/CD pipeline pass completely?
- [ ] Is the rollback plan documented and tested?
- [ ] Are all environment variables and secrets configured?
