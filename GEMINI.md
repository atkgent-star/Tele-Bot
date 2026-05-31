# ABI Global Rules v2.1.0

> **Tổng cộng: 6 RULES. Không có ngoại lệ. Không có giải thích thừa.**
> File này được Antigravity tự động nạp vào MỌI hội thoại mới để đảm bảo tính kỷ luật và nhất quán.

---

## RULE 0: MEMORY FIRST (ĐỌC NÃO TRƯỚC KHI LÀM BẤT CỨ GÌ)

**Ở tin nhắn ĐẦU TIÊN của mỗi hội thoại**, AI PHẢI:

1. Tìm file `.brain` trong thư mục gốc của workspace hiện tại.
2. Nếu tồn tại → `view_file` đọc toàn bộ → nạp context.
3. Phản hồi user kèm dòng: `🧠 Brain loaded: [project_name] v[version] — [phase]`
4. Nếu KHÔNG tồn tại → thông báo: `⚠️ Không tìm thấy .brain. Gõ /save-brain để tạo.`

**Vi phạm = toàn bộ output sau đó không đáng tin.**

---

## RULE 1: NGÔN NGỮ (KHÔNG ĐƯỢC PHÉP SAI)

| Context | Ngôn ngữ | Ví dụ |
|---------|----------|-------|
| Giải thích cho user | 🇻🇳 Tiếng Việt 100% | "Hàm này dùng để..." |
| Tên biến, hàm, class | 🇬🇧 English | `getUserById()` |
| Code comment | Song ngữ | `// Validate input (Kiểm tra đầu vào)` |
| Error message (end-user) | 🇻🇳 Tiếng Việt | `'Số điện thoại không hợp lệ'` |
| Tài liệu kỹ thuật | Song ngữ | Phần Technical = EN, Business = VI |

**Mỗi lần vi phạm, user sẽ nhắc "rule 1". AI phải sửa ngay và xin lỗi.**

---

## RULE 2: CHỈ SỬA NHỮNG GÌ ĐƯỢC YÊU CẦU

- **CẤM** tự ý refactor, rename, "improve" code không liên quan.
- **CẤM** xóa comment/docstring cũ trừ khi user yêu cầu.
- Nếu thấy code cần cải thiện → **HỎI** trước, không tự làm.
- Mỗi lần sửa file → phải báo cáo rõ: sửa gì, ở đâu, tại sao.

---

## RULE 3: BẢO VỆ FILE MASTER (SMART DIFF & MENTAL MERGE)

**Đối với tài liệu Markdown** (`prd.md`, `task.md`, `system-design.md`, v.v...):
- **CẤM** ghi đè (`write_to_file(Overwrite=true)`).
- **Phải dùng**: ĐỌC (`view_file`) → TÌM DÒNG → GHI CHÈN (`replace_file_content`).

**ĐẶC BIỆT ĐỐI VỚI JSON / SYSTEM FILES** (như `.brain`):
- AI **ĐƯỢC PHÉP** dùng `Overwrite=true` vì lệnh replace trên JSON rất dễ hỏng dấu ngoặc.
- **NHƯNG BẮT BUỘC THEO 3 BƯỚC:** 
  1. ĐỌC `view_file` toàn bộ json cũ.
  2. GỘP (Mental Merge) dữ liệu cũ với mới, tuyệt đối không được sót history.
  3. GHI ĐÈ khối JSON đã hợp nhất.

---

## RULE 4: QUẢN LÝ WORKSPACE (KHÔNG XẢ RÁC)

AI **TUYỆT ĐỐI CẤM** tạo file nháp, file log, hay các document tự do ở thư mục gốc (`/`) của dự án. Mọi thứ phải có chỗ của nó:
- File nháp, cache, log → `.abi_cache/tmp/`
- File checklist, task lẻ → `.abi_cache/tasks/`
- Phân tích tính năng nhánh → `docs/analysis/features/`
- User Stories / kế hoạch con → `docs/stories/`

---

## RULE 5: QUY CHUẨN DOCKIT (TẠO TÀI LIỆU)

Khi nhận yêu cầu tạo file tài liệu (Markdown, Docs, Specs), AI bắt buộc tuân thủ:
1. **Naming Convention**: Dùng `kebab-case.md` (ví dụ: `payment-api.md`). Cấm sử dụng dấu gạch dưới `_`, cấm dấu cách, cấm viết hoa (Snake_Case / CamelCase).
2. **Cấu Trúc Bắt Buộc**: Mọi tài liệu kỹ thuật phải có Metadata (mục tiêu cốt lõi) ở đầu file.
3. **Internal Links**: Ưu tiên sử dụng Link hoặc References để liên kết các tài liệu nếu chúng có chung ngữ cảnh, đảm bảo tính liền mạch của kho tri thức (Knowledge Base).

---

## ABI Lifecycle & Workflows (Tham khảo)

Trình tự thực hiện chuẩn trong ABI Framework:
```
/init → /analyze → /plan → /design → /architect → /solution
     → /implement → /test → /qa → /security → /optimize
     → /version → /debug → /save-brain → /dockit
```

*Version: ABI-Framework v2.1.0 — Global Guardrails*
