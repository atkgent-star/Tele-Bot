---
description: ABI - AI Build Integration (Full lifecycle pipeline)
---

# /abi - AI Build Integration

**Mục đích:**
- Cung cấp một entrypoint duy nhất để kích hoạt toàn bộ "ABI Engine" (AI Build Integration) — một bộ công cụ full lifecycle, được tối ưu cho quy trình phát triển hiện tại.
- Cho phép gọi các chế độ (mode) khác nhau như Full Build, Feature, QA, Security, Research, Game Build, v.v.

## Cách dùng

```bash
/abi build a production-grade SaaS for [your idea]
/abi add feature [description]
/abi qa
/abi security audit
/abi research on [topic]
/abi build a game with Unity
```

## Cơ chế hoạt động

- **Workflow này chỉ là entrypoint**: Khi được gọi, agent sẽ:
  1. Đọc toàn bộ config/workflow của ABI (docs + templates)
  2. Xác định chế độ thực thi dựa trên nội dung yêu cầu
  3. **NEW**: Nếu command bắt đầu bằng `cm:` (VD: `/abi cm:dashboard`, `/abi cm:build`), ngay lập tức thiết lập request sang file Gateway `src/mcp-server/cm-integration/index.ts` (runCmSkill).
  4. Nếu là command thông thường của ABI, chuyển hướng đến engine ABI (nằm trong `abi-core/`)
  5. Thực thi tương ứng với một trong 19 mode (Full Build / Feature / QA / Security / Research / Game Build / v.v.)

## Phân loại mode (ví dụ)

| Phân loại | Trigger (cụm từ / lệnh) | Chế độ chạy |
|----------|------------------------|-------------|
| Full Build | "build a SaaS", "build a product" | Full Build (all skills) |
| Feature | "add feature", "implement" | Feature Mode |
| QA | "qa", "test", "quality" | QA Mode (auto test + report) |
| Security | "security", "harden", "audit" | Security Mode |
| Research | "research", "deep research" | Research Mode |
---

## Gateway `/abi` — Routing Skill Mồ Côi

Các lệnh sau được gọi thẳng từ Gateway `/abi` và tự nạp skill tương ứng:

| Lệnh | Nạp Skill | Đặc điểm |
|---------|----------|---------|
| `/abi deploy` | `cm-safe-deploy` | Deploy qua 8 cổng (khi không dùng /release) |
| `/abi jtbd` | `cm-jtbd` | Phân tích Jobs-to-be-Done |
| `/abi search [query]` | `cm-deep-search` | Semantic search (khi không dùng /smart-architect) |
| `/abi review` | `cm-code-review` | Review PR (khi không dùng /qa) |
| `/abi chain [a,b,c]` | `cm-skill-chain` | Xâu chuỗi nhiều skill |
| `/abi content [topic]` | `cm-content-factory` | Tạo nội dung marketing |
| `/abi ads` | `cm-ads-tracker` | Setup tracking pixel |
| `/abi worktree` | `cm-git-worktrees` | Tạo nhánh Git cách ly |
| `/abi identity` | `cm-identity-guard` | Xác minh tài khoản |
| `/abi i18n` | `cm-safe-i18n` | Đồng bộ đa ngôn ngữ |
| `/abi bootstrap` | `cm-project-bootstrap` | Scaffold dự án mới |
| `/abi start [goal]` | `cm-start` | Chạy RARV tự động |
| `/abi read [url]` | `cm-readit` | Đọc URL/docs nhanh |
| `/abi cro` | `cro-methodology` | Tối ưu conversion |
| `/abi dashboard` | `cm-dashboard` | Mở browser dashboard |
| `/abi status` | `cm-status` | Xem tiến độ terminal |

---

## 🎮 Game Development (Gamedev)

Kích hoạt chế độ chuyên biệt cho lập trình game. AI sẽ tự động nạp Persona tương ứng (Artist, Level Designer, Multiplayer Engineer...):

| Lệnh | Game Engine | Personas nạp thêm |
|---------|----------|---------|
| `/abi build game unity` | **Unity** ⚡ | `unity-engineer`, `shader-artist`, `physics-pro` |
| `/abi build game unreal` | **Unreal** ⚡ | `unreal-engineer`, `cpp-expert`, `niagara-fx` |
| `/abi build game godot` | **Godot** ⚡ | `godot-engineer`, `gdscript-master` |
| `/abi build game roblox` | **Roblox** ⚡ | `roblox-engineer`, `luau-specialist` |
| `/abi build game xr` | **AR/VR/MR** | `xr-engineer`, `spatial-interaction` |

---

## Notes

- Nếu `abi-core/` không tồn tại hoặc chưa cài, workflow sẽ cảnh báo và đề xuất chạy `./setup.ps1` hoặc `./install.ps1`.
- Để sử dụng đầy đủ năng lực (48 skills + quality gates + memory + parallel dispatch), cần cài đặt và cập nhật `abi-core/`.
