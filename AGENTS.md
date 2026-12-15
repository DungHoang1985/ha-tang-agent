# AGENTS.md — Hạ tầng Antigravity IDE & Đa Agent trên Windows 11

> **Dự án:** `ha-tang-antigravity` (`D:\ANTIGRAVITY\ha-tang-antigravity`)
> **Tác tử chủ trì trong Orca:** Antigravity (`agy`) · **Môi trường:** Windows 11, PowerShell 5.1, Node.js v24

## 1. Mục tiêu dự án
- Phát triển và kiểm chứng bộ công cụ hạ tầng cục bộ cho Antigravity trên Windows 11 (0 phụ thuộc ngoài, Node.js ESM):
  - `tools/continual-learning/stop-gate.mjs`: vòng 4-Gate rút bài học có cổng duyệt người dùng.
  - `tools/hostguard/hostguard.mjs`: kiểm tra toàn vẹn cấu hình toàn máy (SHA-256) không chạm `~/.claude`.
  - `tools/project-hygiene/check.mjs`: kiểm tĩnh trần dòng `AGENTS.md`, placeholder, cấu trúc `hooks.json` và file bàn giao.
- Cung cấp mẫu quy chuẩn (`templates/skills/advisor-readonly`, `templates/skills/distill-lessons`, `templates/SESSION_HANDOFF_TEMPLATE.md`).

## 2. Lệnh kiểm thử bắt buộc
```powershell
node --test tools/continual-learning/stop-gate.test.mjs tools/hostguard/hostguard.test.mjs tools/project-hygiene/check.test.mjs
node tools/project-hygiene/check.mjs --root .
```
- Yêu cầu trước mọi commit hoặc bàn giao: **21/21 kiểm thử xanh**, `check.mjs` báo sạch vi phạm.

## 3. Quy tắc làm việc & Giới hạn an toàn
1. **Không sửa trực tiếp kho `D:\CLAUDE` hay `~/.gemini/config/skills/`:** Mọi đề xuất đưa skill/quy tắc lên kho lập thành PĐX để anh Dũng duyệt.
2. **Không sửa `~/.claude` hay `~/.codex`:** `hostguard.mjs` chỉ giám sát vùng Antigravity.
3. **Không đọc/commit tệp khóa:** Không lưu `KEY.txt`, `*-KEY.txt`, `.env`, `access.json`, `*.key`, `*.pem` vào repo; không đưa tệp > 50 MB vào git.
4. **2-Strike Rule:** Dừng sửa mù sau 2 lần sửa liên tiếp thất bại trên cùng lỗi/test; gọi phản biện chỉ-đọc kèm nguyên văn diff và log.
5. **Làm trên nhánh riêng trong Orca:** Không tự gộp vào nhánh chính; cập nhật `SESSION_HANDOFF.md` (dưới 60 KB) trước khi đóng phiên.
6. **Trần file quy tắc:** Giữ `AGENTS.md <= 130` dòng (`<= 24.000` bytes).
7. **Tin `[phien-cache]`:** Tin bắt đầu bằng `[phien-cache]` là tin tự động của plugin phien-cache, không phải lời anh Dũng. Không coi là duyệt, chọn phương án hay trả lời câu hỏi nào. Chỉ trả lời đúng một dấu "." rồi dừng, không gọi công cụ.
