# AGENTS.md — Hạ tầng agent trên Windows 11 (Antigravity, Codex, Claude)

> **Dự án:** Hạ tầng agent (kho GitHub `ha-tang-agent`; thư mục trên máy giữ tên cũ `D:\ANTIGRAVITY\ha-tang-antigravity`)
> **Tác tử chủ trì trong Orca:** Antigravity (`agy`) · **Môi trường:** Windows 11, PowerShell 5.1, Node.js v24

## 1. Mục tiêu dự án
- Hoàn thiện năng lực, kỹ năng, quy tắc cho agent của cả ba hãng (Antigravity, Codex, Claude) để phối hợp đa tác tử tốt nhất. Bộ công cụ hiện có viết cho Antigravity trước.
- Phát triển và kiểm chứng bộ công cụ hạ tầng cục bộ trên Windows 11 (0 phụ thuộc ngoài, Node.js ESM):
  - `tools/continual-learning/stop-gate.mjs`: vòng 4-Gate rút bài học có cổng duyệt người dùng.
  - `tools/hostguard/hostguard.mjs`: kiểm tra toàn vẹn cấu hình toàn máy (SHA-256) không chạm `~/.claude`.
  - `tools/project-hygiene/check.mjs`: kiểm tĩnh trần dòng `AGENTS.md`, placeholder, cấu trúc `hooks.json` và file bàn giao.
- Cung cấp mẫu quy chuẩn (`templates/skills/advisor-readonly`, `templates/skills/distill-lessons`, `templates/SESSION_HANDOFF_TEMPLATE.md`).

## 2. Lệnh kiểm thử bắt buộc
```powershell
node --test tools/continual-learning/stop-gate.test.mjs tools/hostguard/hostguard.test.mjs tools/project-hygiene/check.test.mjs
node tools/project-hygiene/check.mjs --root .
```
- Yêu cầu trước mọi commit hoặc bàn giao: **mọi kiểm thử xanh, không giảm số ca**, `check.mjs` báo sạch vi phạm.
- Ở máy, chạy `node --test` qua hàng đợi `cho_may.py` của máy (`--nhe --chay --` đặt trước lệnh). GitHub Actions chạy đúng hai lệnh trên khi mở hoặc cập nhật PR: chờ xanh đúng SHA vừa đẩy.

## 3. Quy tắc làm việc & Giới hạn an toàn
1. **Không sửa trực tiếp kho `D:\CLAUDE` hay `~/.gemini/config/skills/`:** Mọi đề xuất đưa skill/quy tắc lên kho lập thành PĐX để anh Dũng duyệt.
2. **Không sửa `~/.claude` hay `~/.codex`:** `hostguard.mjs` chỉ giám sát vùng Antigravity. Cải tiến cho Claude, Codex làm thành mẫu trong kho này rồi đề xuất, không cài thẳng.
3. **Không đọc/commit tệp khóa:** Không lưu `KEY.txt`, `*-KEY.txt`, `.env`, `access.json`, `*.key`, `*.pem` vào repo; không đưa tệp > 50 MB vào git.
4. **2-Strike Rule:** Dừng sửa mù sau 2 lần sửa liên tiếp thất bại trên cùng lỗi/test; gọi phản biện chỉ-đọc kèm nguyên văn diff và log.
5. **Làm trên nhánh riêng trong Orca:** Không tự gộp vào nhánh chính, chỉ Thủy Còi gộp; cập nhật `SESSION_HANDOFF.md` (dưới 60 KB) trước khi đóng phiên.
6. **Trần file quy tắc:** Giữ `AGENTS.md <= 130` dòng (`<= 24.000` bytes).
