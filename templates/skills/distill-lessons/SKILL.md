---
name: distill-lessons
description: >-
  Rút bài học kỹ thuật có kiểm chứng từ hàng đợi continual-learning hoặc trace cục bộ
  của Antigravity IDE, trình người dùng duyệt qua ask_question trước khi cập nhật AGENTS.md.
---

# Distill Lessons (Human-in-the-Loop)

Chỉ chạy cục bộ trên máy trạm; **tuyệt đối không** gửi trace ra dịch vụ đánh giá ngoài và **không** tự sửa `AGENTS.md` khi chưa được duyệt.

## Quy trình 5 bước

1. **Đọc hàng đợi metadata:** Kiểm tra `.agents/state/continual-learning-queue.jsonl` (các mục `status: "pending_human_review"`). Nếu hàng đợi rỗng, đọc trực tiếp `transcript.jsonl` được người dùng chỉ định.
2. **Lọc sự kiện có giá trị:** Chỉ tìm các cặp *lỗi thật / sửa lỗi thành công*, hiểu nhầm yêu cầu đã được người dùng đính chính, hoặc ràng buộc môi trường bền vững (bỏ qua chi tiết nhất thời của một task đơn lẻ).
3. **Soạn tối đa 3 bài học ứng viên:** Mỗi bài học tối đa 3 dòng gồm:
   - Quy tắc / bài học cụ thể.
   - Bằng chứng (tệp, lệnh, hoặc lỗi thực tế đã gặp).
   - Loại bỏ hoàn toàn secret, đường dẫn riêng tư nhạy cảm hoặc nội dung hội thoại thô.
4. **Trình duyệt bắt buộc qua `ask_question`:** Gửi hộp kiểm cho người dùng chọn bài học nào được phép lưu, sửa hoặc loại bỏ.
5. **Ghi có kiểm soát trần dòng:** Chỉ ghi mục đã được duyệt vào `AGENTS.md` (hoặc tệp rule dự án), sau đó chạy `node tools/project-hygiene/check.mjs --root .` để bảo đảm `AGENTS.md <= 130` dòng (`<= 24.000` bytes) và cập nhật trạng thái trong hàng đợi sang `"reviewed"`.
