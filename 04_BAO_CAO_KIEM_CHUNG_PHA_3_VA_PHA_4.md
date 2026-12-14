# Báo cáo Kiểm chứng Cô lập Pha 3 & Pha 4 (CHỈ Antigravity IDE trên Windows 11)

> **Ngày kiểm chứng:** `2026-12-10`  
> **Môi trường thực tế đã xác thực:** Windows 11 (`x64`) · `node v24.22.3` · `15,68 GB RAM` · `NVIDIA GeForce RTX 2050 (4,0 GB VRAM)` · không dùng Rust/Go/MSVC và không dùng PowerShell ở các công cụ mới.  
> **Phạm vi cô lập:** Toàn bộ mã nguồn mới, mẫu skill/hook và bộ kiểm thử chạy 100% trong workspace; **0 thay đổi** lên `C:\Users\Admin\.gemini\config\*`, `D:\ADD IN\_luu-cuc-bo\antigravity-nghien-cuu\.agents\hooks.json`, và **không** đụng chạm `~/.claude/*`.

---

## 1. Tóm tắt Điều hành (Executive Summary)

| Hạng mục | Nguồn tham khảo đã ghim SHA-40 & License | Hiện vật triển khai trong workspace | Kết quả kiểm chứng |
|---|---|---|---|
| **Dọn `sandbox-eval/` Pha 1–2** | — | Giữ `results/`, `tests/`, `fixtures/`, `cm-data-bench/` | **Đạt** — Đã xoá 6 thư mục nặng (`fastsh-src`, `fastsh-bin`, `context-mode-src`, `context-mode-pkg`, `fake-home`, `cm-data`; `bench-repo` không tồn tại). |
| **Pha 3A: Hostguard 3 chế độ** | `Asymptote-Labs/agent-beacon` @ `f5eab936c42df3323ac49f4350480b63fdfa0cd1` (**MIT**) | [`hostguard.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/tools/hostguard/hostguard.mjs) · [`hostguard.test.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/tools/hostguard/hostguard.test.mjs) | **PASS (`7/7` test)** — Hỗ trợ `watchFull`, `watchExistence`, `watchBeaconEntries`/`watchEntries`, tách `servicesAvailable` chống báo giả; Hostguard `before` vs `after` đạt `allUnchanged: true` (`9` đường dẫn). |
| **Pha 3B: 4-Gate Stop Hook & Advisor** | `cursor/plugins` @ `848dd7c4ce57b59a2a505ff9e2a972218e5d4389` (`continual-learning/LICENSE` & `advisor/LICENSE`: **MIT**) + `agent-beacon` (`beacon-memory-distill`: **MIT**) | [`stop-gate.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/tools/continual-learning/stop-gate.mjs) · [`stop-gate.test.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/tools/continual-learning/stop-gate.test.mjs) · [`distill-lessons/SKILL.md`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/templates/skills/distill-lessons/SKILL.md) · [`advisor-readonly/SKILL.md`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/templates/skills/advisor-readonly/SKILL.md) · [`continual-learning-hooks.example.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/templates/hooks/continual-learning-hooks.example.json) | **PASS (`7/7` test)** — Khớp hợp đồng camelCase của Antigravity IDE, chặn lặp vô hạn (`continuationActive`), không sao chép nội dung transcript, chạy song song không xung đột với `anti-fabrication-core-gate`. |
| **Pha 4: Static Checker & Mẫu Bàn giao** | `ferhatcore/claude-codex-project-os` @ `3f420b6bfa81a2c0e0039cb8323bd55f42488c3e` (**MIT**) | [`check.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/tools/project-hygiene/check.mjs) · [`check.test.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/tools/project-hygiene/check.test.mjs) · [`SESSION_HANDOFF_TEMPLATE.md`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/templates/SESSION_HANDOFF_TEMPLATE.md) | **PASS (`7/7` test)** — Khoá trần `<= 130` dòng & `<= 24.000` bytes cho `AGENTS.md`/`CLAUDE.md`/`GEMINI.md`, kiểm schema `hooks.json` Antigravity, bắt placeholder sót, kiểm mẫu bàn giao 5 mục (`32` dòng). |

---

## 2. Nhật ký Dọn `sandbox-eval/` (Pha 1–2)

- **Đã xoá:** `context-mode-src` (908 tệp / 94,90 MB), `fastsh-bin` (2 tệp / 14,78 MB), `fastsh-src` (80 tệp / 9,14 MB), `context-mode-pkg` (46 tệp / 6,69 MB), `cm-data` (2 tệp / 2,54 MB), `fake-home` (5 tệp / 0,00 MB); `bench-repo` không có sẵn trên đĩa.
- **Giữ lại đối chiếu:** `results/` (8 tệp JSON gốc Pha 1–2 + các tệp kết quả Pha 3–4 mới), `tests/` (4 tệp test Pha 1–2), cùng `fixtures/` (0,67 MB) và `cm-data-bench/` (0,45 MB) không nằm trong danh sách xoá, và bổ sung `phase3-4-refs/` lưu bản đối chiếu nguyên văn các tệp MIT đã ghim SHA-40.

---

## 3. Đối chiếu Mã nguồn Gốc & Chuyển hoá sang Antigravity IDE (Windows 11)

1. **Khắc phục lỗi PowerShell 5.1 trong sandbox:** Thực nghiệm xác nhận chạy `run_command` trong sandbox ở đường dẫn workspace chứa `&` và tiếng Việt treo tại `Attempting to perform the InitializeDefaultDrives operation on the 'FileSystem' provider failed.` Do đó toàn bộ công cụ Pha 3–4 dùng **Node.js v24 ESM thuần (0 dependency ngoài)**; riêng `hostguard.mjs` dùng trực tiếp `sc.exe query type= service state= all` (giống `hostguard.go` dòng 238) thay cho PowerShell, và `check.mjs` cảnh báo khi phát hiện `hooks.json` gọi `powershell`/`pwsh`.
2. **Chuyển hoá `continual-learning-stop.ts` sang hợp đồng Antigravity `Stop` hook:**
   - Bản gốc của `cursor/plugins` dùng `bun`, snake_case (`status`, `loop_count`, `generation_id`) và trả `followup_message`.
   - [`stop-gate.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/tools/continual-learning/stop-gate.mjs) dùng `node`, đọc payload camelCase của Antigravity (`conversationId`, `transcriptPath`, `terminationReason`, `fullyIdle`, `continuationActive`, `executionNum`, `cwd`), trả `{"decision":"allow"}` hoặc `{"decision":"continue","reason":"..."}`, và **mặc định chạy ở chế độ `advisory-queue`** (chỉ ghi 1 dòng metadata không chứa nội dung chat vào `.agents/state/continual-learning-queue.jsonl` để chờ người duyệt qua `distill-lessons`).
3. **Đếm dòng chuẩn hoá trong `check.mjs`:** Bản gốc `claude-codex-project-os` dùng `text.split('\n').length > 130` (dễ đếm dư 1 dòng khi tệp có trailing newline `\n`). [`check.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/tools/project-hygiene/check.mjs) chuẩn hoá CRLF/LF và bỏ tối đa 1 `\n` cuối tệp trước khi đếm, đồng thời kiểm tra thêm trần `24.000` bytes của Antigravity và validate cấu trúc `hooks.json`.

---

## 4. Kết quả Kiểm thử Tự động & Kiểm tra Tĩnh (`node --test` + `check.mjs`)

Toàn bộ kết quả định lượng lưu tại [`phase3_4_verification.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/results/phase3_4_verification.json):

- **Unit & Integration Tests (`node --test`):** **`21 / 21` PASS**, `0` fail, `0` skipped (`481,17 ms` nội bộ test runner; `543,42 ms` tổng tiến trình):
  - `tools/hostguard/hostguard.test.mjs`: `7/7` PASS (`watchFull` không rò secret, `watchExistence` bỏ qua log phình, `watchBeaconEntries`/`watchEntries`, `servicesAvailable=false` -> `inconclusive`, exit codes `0/1/2`).
  - `tools/continual-learning/stop-gate.test.mjs`: `7/7` PASS (`continuationActive` chống lặp, từng cổng 1–4 trượt độc lập, `advisory-queue` không rò secret transcript, `prompt-review`, fail-open JSON hỏng, đồng tồn tại tuần tự cùng `anti-fabrication-core-gate`).
  - `tools/project-hygiene/check.test.mjs`: `7/7` PASS (trần 130 dòng LF/CRLF & 24.000 B, placeholder ngoài `templates/`, schema `hooks.json`, tệp nhạy cảm `.env`/`.key`/`.pem` + `--denylist`, kiểm 5 mục bàn giao phiên, pin SHA-40 GitHub Actions, exit codes `0/1/2`).
- **Kiểm tra tĩnh thực tế bằng `check.mjs`:**
  - `tools/` (`6` tệp): **`ok: true`**, `0` lỗi, `0` cảnh báo.
  - `templates/` (`4` tệp, gồm `SESSION_HANDOFF_TEMPLATE.md` `32` dòng / `1.394` B): **`ok: true`**, `0` lỗi, `0` cảnh báo.
  - `D:\ADD IN\_luu-cuc-bo\antigravity-nghien-cuu\.agents` (read-only): **`ok: true`**, `hooks.json` hợp lệ schema Antigravity.
  - Toàn bộ workspace `--root .` (`32` tệp): phát hiện `1` lỗi có sẵn ở tài liệu cũ [`00_PHIEU_5_DE_XUAT_NGHIEN_CUU_RIENG_2026-12-10.md`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/%C4%90%E1%BB%81%20xu%E1%BA%A5t%20nghi%C3%AAn%20c%E1%BB%A9u%20ri%C3%AAng%20-%20H%E1%BB%87%20th%E1%BB%91ng%20Qu%C3%A9t%20v%C3%A0%20Ki%E1%BB%83m%20to%C3%A1n/00_PHIEU_5_DE_XUAT_NGHIEN_CUU_RIENG_2026-12-10.md) (`unresolved template marker or placeholder`) và xác nhận `tai-lieu-va-ma-nguon-hien-trang/AGENTS.md` đạt `20` dòng / `4.481` B (`<= 130` dòng).

---

## 5. Kết quả Kiểm chứng Hostguard (`before` vs `after`)

Đối chiếu [`phase3_4_hostguard_before.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/results/phase3_4_hostguard_before.json) và [`phase3_4_hostguard_after.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/results/phase3_4_hostguard_after.json):
- **`allUnchanged: true`** · **`statusDescription: "host_state_unchanged"`** · **`servicesComparison: "unchanged"`** (`servicesAvailable: true`, `services: []`).
- Các tệp `watchFull` (SHA-256 tính trên `mode=0666;<bytes>` khớp tuyệt đối trước/sau):
  - `C:\Users\Admin\.gemini\config\mcp_config.json` — `sha256:dbfa5d4f63745df96f8f679a3543d1b0da458af90bdeb8e5df9dc80b6839a1f9`
  - `C:\Users\Admin\.gemini\config\hooks.json` — `sha256:167536226e62e1f9c1033b803ce49def2d9e9a6d3022d62de9fe82285dfebcdc`
  - `C:\Users\Admin\.gemini\config\config.json` — `sha256:19f5be859321250030ac04ea99ae57a7d7e5846ad3b3a6f6b1986db53a9d3344`
  - `C:\Users\Admin\.gemini\config\rules\user_system_preferences.md` — `sha256:b1c2f02015f009e814c7fbbd86a800da40a6ed7dfb461f3f06cc5cd664270ae7`
  - `D:\ADD IN\_luu-cuc-bo\antigravity-nghien-cuu\.agents\hooks.json` — `sha256:a0d66dd77572a0c9150d0576c5d4483004790271ccddf782f724be27bdfd506a`
- Các thư mục `watchEntries` (`plugins`, `rules`, `skills`) và `watchExistence` (`brain`): giữ nguyên 100%, không có tệp hay thư mục mới ngoài ý muốn.

---

## 6. Hướng dẫn Sử dụng Nhanh trong Workspace

```text
# 1. Kiểm tra toàn vẹn cấu hình Antigravity thật so với baseline
node tools/hostguard/hostguard.mjs verify --baseline sandbox-eval/results/phase3_4_hostguard_before.json --probe-services

# 2. Chạy toàn bộ bộ kiểm thử tự động Pha 3 & Pha 4
node --test tools/hostguard/hostguard.test.mjs tools/continual-learning/stop-gate.test.mjs tools/project-hygiene/check.test.mjs

# 3. Kiểm tra tĩnh một thư mục dự án & tệp bàn giao phiên
node tools/project-hygiene/check.mjs --root <duong_dan_du_an> --check-handoff <duong_dan_HANDOFF.md>
```

> [!NOTE]
> - Do đường dẫn workspace chứa ký tự `&` và tiếng Việt, khi chạy tự động hoá trong Antigravity hoặc CI nội bộ hãy gọi trực tiếp `node ...` (tránh bọc qua PowerShell 5.1 trong sandbox).
> - Toàn bộ công cụ và mẫu skill/hook hiện nằm cô lập trong `tools/` và `templates/`, **chưa** ghi vào `~/.gemini/config/`.
