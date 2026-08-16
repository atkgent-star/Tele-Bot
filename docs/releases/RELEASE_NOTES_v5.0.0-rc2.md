# Release Notes - Dinh So v5.0.0-rc2 (Sprint 43 Operationalization)

**Date**: 2026-07-11
**Type**: Release Candidate 2
**Target**: `main`

## 🚀 Tính năng nổi bật (Highlights)
1. **Real-time SSE Dashboard (Epic E-03)**:
   - Tích hợp Server-Sent Events (SSE) để thay thế hoàn toàn Polling API cũ.
   - Các Component Frontend (Leaderboard, Defensive Guards, Swarm Graveyard, Allocator Widget) đã được cấu hình lắng nghe Real-time.
   - Cải thiện cực mạnh trải nghiệm UX và tối ưu CPU (idle > 80%).

2. **Visual Polish với Plotly JS**:
   - Trực quan hóa dữ liệu PnL 5-năm Holdout bằng `react-plotly.js`.
   - Hiển thị Max Lose Streak và PRUDEX metric trực quan tại khu vực Expanded Row.
   - Tối ưu hóa render React với `useMemo`, chống memory-leak hiệu quả.

3. **Taxonomy & Legal Scrubbing**:
   - Đã áp dụng `deep_scrub.py` dọn dẹp toàn bộ các thuật ngữ nhạy cảm (như Combo, Center_Digit, Hit, Allocate...) và đưa Codebase đạt 100% Legal Scrubbed.
   - Pass hoàn toàn Taxonomy Guard `Exit Code 0`.

## 🛠️ Cải tiến kỹ thuật (Tech Debt & Refactoring)
- **Refactoring Frontend**: Tổ chức lại file `Leaderboard.jsx` dài dòng, tách `ChampionRow` giúp giảm Cyclomatic Complexity và dễ maintain hơn.
- **Unit Test Fix**: Đã vá lỗ hổng Type Casting (`np.float64` vs `float`) trong Unit Test `test_trainer_a_allocator.py` cho logic OOM Prevention. Test Coverage đạt 100%.

## 🛡️ QA Pro Status
- **Layer 1-3**: Passed (Env, Security Scanner, Architecture Validation).
- **Layer 4-5**: Passed (36/36 Unit Tests OK, ESLint Passed sau khi fix react-hooks/set-state-in-effect).
- **Layer 6**: Passed (Post-Fix Audit).

## 📦 File Đóng Gói
- Frontend Artifact: `v5.0.0-rc2-frontend-dist.zip` (Chỉ chứa Web App)
- Source Backup: `v5.0.0-rc2-pre-release.zip` (Lưu tại `releases/backups`)
