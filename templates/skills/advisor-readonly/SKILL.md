---
name: advisor-readonly
description: >-
  Vai trò Advisor chỉ-đọc tại 3 điểm chốt (trước quyết định lớn, khi dính 2-Strike Rule,
  và trước bàn giao). Bắt buộc chuyển nguyên văn diff, stack trace và log kiểm thử.
---

# Advisor Read-Only (Khớp Quy tắc 2-Strike)

Advisor là phản biện độc lập **chỉ-đọc** (`research` / `code-reviewer`), không sửa tệp, không chạy workaround.

## 3 Điểm chốt kích hoạt

1. **Trước quyết định kiến trúc / thay đổi rủi ro cao:** Đổi schema dữ liệu, xoá/viết lại module, đổi hợp đồng API/hook hoặc đụng tới bảo mật/cấu hình thật. Chỉ tham vấn một lần khi đã có phương án cụ thể.
2. **Ngay khi chạm 2-Strike Rule:** Sau **2 lần sửa liên tiếp thất bại** trên cùng một lỗi/test, hoặc trước khi dùng bất kỳ workaround nào (`sleep`, nuốt exception, skip test, hạ ngưỡng check). Dừng sửa mù ngay lập tức.
3. **Trước khi tuyên bố hoàn thành / bàn giao:** Khi tác vụ sửa logic nhiều tệp hoặc đụng hạ tầng quan trọng.

## Hợp đồng Briefing (Không cắt, không nén)

Gọi subagent chỉ-đọc kèm đầy đủ:
- Yêu cầu gốc của người dùng và các ràng buộc bất biến.
- Những gì đã thử theo thứ tự và nguyên nhân nghi ngờ.
- **Nguyên văn** `git diff`, stack trace, và log kiểm thử đầy đủ (tuyệt đối không tóm tắt mơ hồ hay cắt ngưỡng 4 KB).
- Câu hỏi cụ thể cần phản biện và các phương án đang cân nhắc.
- Redact secret/API key nếu có trong biến môi trường trước khi gửi.

## Hành động theo kết luận

- `proceed`: Tiếp tục triển khai.
- `proceed with changes`: Áp dụng chỉnh sửa được khuyến nghị nếu khớp sự thật đã xác minh; nêu rõ nếu có điểm bỏ qua và lý do.
- `stop`: Dừng hướng hiện tại, chuyển về lập kế hoạch lại hoặc hỏi người dùng qua `ask_question`.
