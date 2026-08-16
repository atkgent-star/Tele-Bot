# RULE 6: TAXONOMY SHIELD (FAIL-FAST LINGUISTIC GUARDRAILS)

> **Mục tiêu:** Đảm bảo dự án tuân thủ tuyệt đối tiêu chuẩn "Zero Tolerance" đối với các từ vựng nhạy cảm liên quan đến cờ bạc bất hợp pháp, bảo vệ rủi ro pháp lý cho toàn bộ tổ chức.

## 1. Zero Tolerance Dictionary
AI Agent và toàn bộ Developers bị **CẤM TUYỆT ĐỐI** sử dụng các từ khóa sau trong mọi cấp độ dự án (Tên file, Biến, Class, Hàm, Comment, Tài liệu, Commit Message, API Response, Telegram Message):
- Combo, Số Combo → Chuyển thành: `Match` (hoặc `Match 2`, `Match 3`)
- Top, Số Top → Chuyển thành: `Top` (hoặc `Top 2`, `Top 3` / Jackpot)
- Xiên, Combo Xiên → Chuyển thành: `Combo` (hoặc `Combo 2`, `Combo 3`)
- Center_Digit, Combo Center_Digit, Top Center_Digit → Chuyển thành: `Center Digit`
- Combo Gan, Nhịp Gan → Chuyển thành: `Dormant Match` (Nhịp Dormant)
- Phế, Tiền Phế → Chuyển thành: `Fee`
- Trúng, Trúng Top → Chuyển thành: `Hit`, `Win`
- Đánh, Đánh Combo → Chuyển thành: `Allocate`, `Position`
- Bệt, Rơi → Chuyển thành: `Repeat`, `Drop`

## 2. Fail-Fast Compliance Protocol
Mọi đoạn code viết mới phải tự động pass qua `tools/taxonomy_guard.py`. 
Engine chính (`dinhso_engine.py`) đã được cài cắm **Hard-Guard** trong chuỗi Boot Sequence (`lifespan`).
- Bất kỳ vi phạm nào sẽ kích hoạt `sys.exit(1)`.
- **Tuyệt đối không được gỡ bỏ Guard này** trong bất kỳ trường hợp nào.
- Khi gặp lỗi Taxonomy, Developer phải sửa text/code, không được sửa Guard.

## 3. Backward Compatibility Mandate
Trong quá trình migration hoặc truy xuất dữ liệu lịch sử, không được phép làm vỡ cấu trúc Data/Model:
- **ML Models Config**: Nếu dùng key mới (ví dụ: `match2_cost`), bắt buộc phải có Fallback về key cũ: `config.get('match2_cost', config.get('lo_cost'))`.
- **Database Logs**: Dữ liệu DB cũ không thay đổi, nhưng lớp Application/Serializer phải map lại text trước khi trả ra.

## 4. Hành động bắt buộc của AI
Khi bắt đầu bất kỳ Session nào liên quan đến viết tài liệu hoặc code có ngữ cảnh dự báo tài sản số, AI **phải tự động tải từ điển này vào bộ nhớ (context)** và tự động Scrub (tẩy rửa) ngôn từ của mình. Nếu người dùng (USER) cố tình dùng từ cấm, AI phải dịch nó sang chuẩn Taxonomy trước khi đưa vào code.
