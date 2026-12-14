# Phiếu 1 — Kế hoạch Triển khai ha-tang-antigravity (`2026-12-10`)

> **Workspace triển khai:** `D:\ANTIGRAVITY\ha-tang-antigravity`
> **Môi trường máy trạm đã xác thực:** `Windows 11` · `15,68 GB RAM` · `NVIDIA GeForce RTX 2050 (4,0 GB VRAM)` · `agy 1.5.27` · `claude 2.1.332` · `node v24.22.3` · `Python 3.12.12` / `3.14.3`.
> **Lưu ý tách biệt:** Phần nâng cấp riêng cho hệ thống quét GitHub & Cổng Chống Bịa (`antigravity-nghien-cuu`) được đặt tách trong thư mục con [`Đề xuất nghiên cứu riêng - Hệ thống Quét và Kiểm toán/`](./Đề%20xuất%20nghiên%20cứu%20riêng%20-%20Hệ%20thống%20Quét%20và%20Kiểm%20toán/) (Phiếu 5).

---

## 1. Tài liệu & Bằng chứng Đã Chuyển Sang Thư mục Này

- [`01_tai-lieu-nghien-cuu/2026-12-09.md`](./01_tai-lieu-nghien-cuu/2026-12-09.md) — Báo cáo phân tích `QwinkleTee/fastsh`, `cursor/plugins`, `ChromeDevTools/chrome-devtools-mcp`, `KIvanow/sessionly`.
- [`01_tai-lieu-nghien-cuu/2026-12-10.md`](./01_tai-lieu-nghien-cuu/2026-12-10.md) — Báo cáo phân tích `mksglu/context-mode`, `Asymptote-Labs/agent-beacon`, `ferhatcore/claude-codex-project-os`.
- [`01_tai-lieu-nghien-cuu/machine_facts.json`](./01_tai-lieu-nghien-cuu/machine_facts.json) — Thông số phần cứng thực tế (`RTX 2050 — 4,0 GB VRAM`).
- [`02_bang-chung-doi-chung-json/`](./02_bang-chung-doi-chung-json/) — `deep_verification.json`, `deep_verification_pass2.json`, `deep_verification_pass3.json`, `verified_evidence.json` chứa commit HEAD & trích đoạn mã nguồn đã kiểm chứng.

---

## 2. Kế hoạch Triển khai 4 Pha (An toàn — Đo được — Fail-Closed)

### Pha 1 — Tăng tốc Thực thi Windows 11 với `QwinkleTee/fastsh` (`MIT`, commit `109cd1f`)
- **Mục tiêu:** Giảm độ trễ khởi tạo PowerShell (~150 ms/lệnh), cắt treo pipe sau `150 ms` thay vì treo 25–60s, và dùng `smart_digest` nén đầu ra dưới trần 10 KB của Antigravity IDE.
- **Điểm kiểm tra an toàn bắt buộc trước khi bật:**
  1. Thẩm định `src/runner_win.rs` (81 KB mã `unsafe` Win32 IOCP + Job Object, hiện có **`0` tệp unit test** trong repo gốc).
  2. Bắt buộc truyền cờ **`--root <workspace>`** khi cấu hình MCP để kích hoạt `src/shell/fence.rs` fail-closed (nếu thiếu `--root`, `None => Ok(candidate)` mở toàn quyền đường dẫn).
- **Nghiệm thu Pha 1:** Chạy benchmark thực tế 1 tác vụ 10–15 lệnh trên Windows 11 (đo tổng thời gian & hành vi chặn đường dẫn ngoài `--root`).

### Pha 2 — Nén Ngữ cảnh Công cụ với `mksglu/context-mode` (`Elastic-2.0`, commit `143b33c`)
- **Mục tiêu:** Chặn log/file/web lớn ở tầng `PreToolUse`, lưu vào SQLite FTS5 cục bộ (`~/.context-mode`), chỉ trả đoạn trích gọn (giảm tới 99,4% byte thô vào context window).
- **Điều kiện tương thích & bản quyền:**
  - Máy hiện có **`node v24.22.3`**, đáp ứng ngay yêu cầu `engines.node >= 24.15.0` của `context-mode` `v2.2.11`.
  - **Cảnh báo giấy phép `Elastic-2.0 (ELv2)`:** Miễn phí cài đặt và dùng cục bộ nội bộ, **cấm** đóng gói thành dịch vụ hosted/managed cung cấp cho bên thứ ba.
- **Điểm kiểm tra an toàn:** Đọc `src/core/policy/decide.ts` & `src/core/tools/search.ts` (`zeroHits`); kiểm tra việc đăng ký hook của `context-mode` không ghi đè hoặc xung đột với `.agents/hooks.json` (`Stop` hook `anti_fabrication_gate.py`) của từng workspace.
- **Nghiệm thu Pha 2:** Đo lượng byte vào context trước/sau trên cùng 1 tác vụ đọc log/code dài và xác nhận `Stop` hook vẫn kích hoạt bình thường.

### Pha 3 — Bộ nhớ Xuyên Harness (`agy` <-> `claude`) & Phản biện Chỉ-Đọc
- **Kho mã tham khảo:** `Asymptote-Labs/agent-beacon` (`MIT`, commit `f5eab93`) & `cursor/plugins` (`MIT`, commit `848dd7c`).
- **Hạng mục triển khai:**
  1. Học `beacon-sandbox/hostguard/hostguard.go` (băm 3 chế độ `watchFull` / `watchExistence` / `watchBeaconEntries`) để mọi thử nghiệm cấu hình không làm hỏng `~/.claude` hay `~/.gemini` thật.
  2. Áp dụng vòng lặp `beacon-memory-distill` (máy rút ứng viên từ trace -> **con người duyệt** mới ghi bộ nhớ) kết hợp `4-Gate Stop Hook` (`continual-learning`: đủ lượt, đủ 120 phút, session kết thúc sạch, transcript mới hơn index) để không làm loãng quy tắc.
  3. Chuẩn hoá vai trò `Advisor` chỉ-đọc tại 3 điểm chốt (`cursor/plugins:advisor/skills/advisor/SKILL.md`), khớp quy tắc 2-Strike trên máy.

### Pha 4 — Khoá Trần Quy tắc & Kỷ luật Đa Vai trò (`ferhatcore/claude-codex-project-os`, `MIT`, commit `3f420b6`)
- Áp dụng script kiểm tra tĩnh theo mẫu `scripts/check.mjs` để khoá trần **`CLAUDE.md` / `AGENTS.md <= 130` dòng**, bắt placeholder sót và chuẩn hoá cấu trúc tệp bàn giao phiên khi chuyển qua lại giữa `agy` và `claude`.

---

## 3. Ranh giới An toàn & Giới hạn Phần cứng
- **Không** chạy các model/embedding nặng cục bộ vượt quá **`4,0 GB VRAM`** của `NVIDIA GeForce RTX 2050`.
- **Không** tự ý sửa cấu hình toàn cục `~/.gemini/` hay `~/.claude/` trước khi người dùng duyệt phương án ở từng pha (thử nghiệm trong thư mục cô lập trước).

---

## 4. Prompt Khởi Động Tại Workspace Này (Copy–Paste)

```text
/plan Hãy đọc 00_KE_HOACH_TRIEN_KHAI_PHIEU_1.md cùng 01_tai-lieu-nghien-cuu/2026-12-10.md, 2026-12-09.md và 02_bang-chung-doi-chung-json/deep_verification_pass3.json.

Mục tiêu: Triển khai có kiểm chứng Pha 1 (QwinkleTee/fastsh @ commit 109cd1f, MIT) và Pha 2 (mksglu/context-mode @ commit 143b33c, Elastic-2.0) cho hạ tầng Antigravity IDE (agy 1.5.27) + Claude Code (claude 2.1.332) trên Windows 11 (Node v24.22.3, RTX 2050 4 GB VRAM).
Yêu cầu:
1. Kiểm tra kỹ rủi ro lớp unsafe FFI của fastsh và viết test thử nghiệm xác minh cờ --root fail-closed trước khi ghép vào MCP.
2. Kiểm tra cơ chế hook của context-mode (chỉ dùng cục bộ theo Elastic-2.0) bảo đảm không xung đột với .agents/hooks.json (Stop hook) ở các dự án.
3. Đo benchmark thời gian chạy + byte đưa vào context trên 1 tác vụ mẫu 10–15 bước trước khi đề xuất áp dụng toàn máy.
```
