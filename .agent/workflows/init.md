---
description: Khởi Tạo Dự Án - Project Initialization
---

# /init - Khởi Tạo Cấu Trúc Dự Án

## 🎯 Mục Đích
Tạo cấu trúc thư mục chuẩn cho dự án mới, tích hợp sẵn BMAD + AWF workflows.

## 📖 Diễn Giải
Giống như chạy `create-react-app` nhưng với structure tối ưu cho AI-driven development.

## 🔧 Cách Sử Dụng
```
/init <project-name> <project-type>
```

**Ví dụ**:
```
/init nhatot-pms web-app
/init trading-bot api-only
```

## 📋 Được Tạo

### Folder Structure
```
project-name/
├── docs/
│   ├── analysis/          # Product briefs từ /analyze
│   ├── brainstorm/        # [NEW] Output ý tưởng từ /brainstorm
│   ├── planning/          # PRD và Checklist từ /plan
│   ├── design/            # UI Specs từ /design
│   ├── architecture/      # Tech specs từ /architect
│   ├── stories/           # Implementation stories từ /solution
│   ├── research/          # [NEW] Thư mục R&D
│   │   └── repos/         # [NEW] Insight Cards (Phân tích đối thủ)
│   └── qa/                # QA reports từ /qa
├── src/
│   ├── controllers/
│   ├── services/
│   ├── models/
│   ├── routes/
│   └── utils/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/          # [NEW] Mock data JSON
├── .abi_tmp/              # [NEW] Temp artifacts
│   ├── logs/
│   ├── test-gen/
│   └── cleanup/
├── .brain                 # Project memory file
├── .cursorrules           # [NEW] Global AI Rules
├── .gitignore
├── README.md
├── package.json
└── .env.example
```

### Files Created
- `.brain` - Project context cho AI memory
- `.cursorrules` - Copy từ ABI Framework templates (Global Rules)
- `docs/planning/checklist.md` - [NEW] Master Checklist (Pre-filled template)
- `docs/design/design-system.md` - [NEW] Master Design System (Pre-filled template)
- `docs/research/repos/_registry.md` - [NEW] Insight Registry (Pre-filled template)
- `README.md` - Project documentation template
- `.gitignore` - Common ignore patterns (includes `.abi_tmp/`)
- `.env.example` - Environment variables template
- `package.json` (if web-app/api)

---

## 🛠️ AI Agent Instructions

<details>
<summary>Agent Implementation</summary>

When `/init` is invoked:

1. **Create directory structure** as shown above, specifically ensure `docs/brainstorm/` and `docs/research/repos/` are created.
   - Create `.abi_tmp/` with subfolders `logs/`, `test-gen/`, `cleanup/`
   - Create `tests/fixtures/`
   - Add `.abi_tmp` to `.gitignore`
2. **Create PRE-FILLED Master Files**:
   - `docs/planning/checklist.md`: Include standard Header + `[ ]` rules.
   - `docs/design/design-system.md`: Include Design Philosophy + Component sections.
   - `docs/research/repos/_registry.md`: Include the Markdown Table `| # | Repo | URL | Date | Key Ideas | Insight Link |`.
3. **Copy Rules**:
   - Copy `ABI-framework/templates/.cursorrules` -> `[project]/.cursorrules`.
   - Ensure Agent behaves consistently.
4. **Initialize .brain file**:
   ```json
   {
     "project_name": "[name]",
     "project_type": "[type]",
     "created_at": "[ISO date]",
     "phase": "initialization",
     "tech_stack": null,
---
description: Khởi Tạo Dự Án - Project Initialization
---

# /init - Khởi Tạo Cấu Trúc Dự Án

## 🎯 Mục Đích
Tạo cấu trúc thư mục chuẩn cho dự án mới, tích hợp sẵn BMAD + AWF workflows.

## 📖 Diễn Giải
Giống như chạy `create-react-app` nhưng với structure tối ưu cho AI-driven development.

## 🔧 Cách Sử Dụng
```
/init <project-name> <project-type>
```

**Ví dụ**:
```
/init nhatot-pms web-app
/init trading-bot api-only
```

## 📋 Được Tạo

### Folder Structure
```
project-name/
├── docs/
│   ├── analysis/          # Product briefs từ /analyze
│   ├── brainstorm/        # [NEW] Output ý tưởng từ /brainstorm
│   ├── planning/          # PRD và Checklist từ /plan
│   ├── design/            # UI Specs từ /design
│   ├── architecture/      # Tech specs từ /architect
│   ├── stories/           # Implementation stories từ /solution
│   ├── research/          # [NEW] Thư mục R&D
│   │   └── repos/         # [NEW] Insight Cards (Phân tích đối thủ)
│   └── qa/                # QA reports từ /qa
├── src/
│   ├── controllers/
│   ├── services/
│   ├── models/
│   ├── routes/
│   └── utils/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/          # [NEW] Mock data JSON
├── .abi_tmp/              # [NEW] Temp artifacts
│   ├── logs/
│   ├── test-gen/
│   └── cleanup/
├── .brain                 # Project memory file
├── .cursorrules           # [NEW] Global AI Rules
├── .gitignore
├── README.md
├── package.json
└── .env.example
```

### Files Created
- `.brain` - Project context cho AI memory
- `.cursorrules` - Copy từ ABI Framework templates (Global Rules)
- `docs/planning/checklist.md` - [NEW] Master Checklist (Pre-filled template)
- `docs/design/design-system.md` - [NEW] Master Design System (Pre-filled template)
- `docs/research/repos/_registry.md` - [NEW] Insight Registry (Pre-filled template)
- `README.md` - Project documentation template
- `.gitignore` - Common ignore patterns (includes `.abi_tmp/`)
- `.env.example` - Environment variables template
- `package.json` (if web-app/api)

---

## 🛠️ AI Agent Instructions

<details>
<summary>Agent Implementation</summary>

When `/init` is invoked:

1. **Create directory structure** as shown above, specifically ensure `docs/brainstorm/` and `docs/research/repos/` are created.
   - Create `.abi_tmp/` with subfolders `logs/`, `test-gen/`, `cleanup/`
   - Create `tests/fixtures/`
   - Add `.abi_tmp` to `.gitignore`
2. **Create PRE-FILLED Master Files**:
   - `docs/planning/checklist.md`: Include standard Header + `[ ]` rules.
   - `docs/design/design-system.md`: Include Design Philosophy + Component sections.
   - `docs/research/repos/_registry.md`: Include the Markdown Table `| # | Repo | URL | Date | Key Ideas | Insight Link |`.
3. **Copy Rules**:
   - Copy `ABI-framework/templates/.cursorrules` -> `[project]/.cursorrules`.
   - Ensure Agent behaves consistently.
4. **Initialize .brain file**:
   ```json
   {
     "project_name": "[name]",
     "project_type": "[type]",
     "created_at": "[ISO date]",
     "phase": "initialization",
     "tech_stack": null,
     "architecture_pattern": null
   }
   ```
5. **Create README.md** with project name.
6. **Suggest next step**: 
   - If user wants to scaffold code explicitly (React/Astro/etc) → Automatically trigger **`cm-project-bootstrap`**.
   - Else, recommend running `/analyze` or `/brainstorm` to start BMAD process.
</details>

---

## 🔋 ABI v2.4 Upgrade Block

### 🔗 Skill Enrichment Map
> Workflow này tự động tham chiếu skills bên dưới. AI đọc bảng để biết skill nạp.

| Khi nào | Nạp Skill | Section |
|---------|-----------|---------|
| Setup thư mục | `cm-project-bootstrap` | Full |

**Nạp**: Đọc `abi-core/skills/[name]/SKILL.md` → Áp dụng protocol.

### 🚩 Red Flags
- Không sinh ra `.brain` hoặc file global `.cursorrules`
- Bỏ sót các thư mục insight của BMAD (brainstorm/research)

### 🛡️ Rationalizations vs Reality
| Rationalization | Reality |
|---|---|
| "I'll just use create-react-app directly" | Standard scaffolding misses the context injection required by ABI. Use the internal bootstrap. |

### ✅ Verification Checklist
- [ ] Are all standard directories and Master files (Checklist, Design System, etc.) in place?
