# E2E Test: Leaderboard WFO Validation
BASE_URL: http://localhost:5174
VERSION: 1.0.0

## TC-001: [Leaderboard] Kiểm tra Badge "WFO Certified"
1. Navigate to /
2. Click the "Leaderboard" tab (hoặc scroll tới bảng Leaderboard)
3. Verify that cột "Chứng nhận" is visible
4. Verify that the text "WFO Certified" is visible (đối với model có wfo_certified = true)
5. Verify that the text "Legacy" is visible (đối với model cũ không có wfo_certified)

## TC-002: [Leaderboard] Kiểm tra cột "Kiếp OOS" và "Sharpe"
1. Navigate to /
2. Click the "Leaderboard" tab
3. Verify that cột "Kiếp OOS" is visible
4. Verify that the text "5 kiếp" is visible (đối với model WFO)
5. Verify that cột "Sharpe" is visible

## TC-003: [Leaderboard] Tương tác Export JSON
1. Navigate to /
2. Click the "Leaderboard" tab
3. Click the "Export JSON" button
4. Verify that bảng chọn tải file (Download prompt) xuất hiện
