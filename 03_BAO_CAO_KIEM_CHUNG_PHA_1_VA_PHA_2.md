# Báo cáo Kiểm chứng Cô lập Pha 1 (`fastsh`) & Pha 2 (`context-mode`) trên Windows 11

> [!CAUTION]
> **ĐÍNH CHÍNH & QUYẾT ĐỊNH CUỐI CÙNG (`2026-12-10`): LOẠI BỎ & ĐÃ GỠ SẠCH CẢ 2 THÀNH PHẦN.**  
> Sau phản biện đối chiếu lại trực tiếp mã nguồn `context-mode` và dấu vết ổ đĩa của `fastsh`, cả hai thành phần **không phù hợp** với yêu cầu trích dẫn nguyên văn, đọc log kiểm thử đầy đủ và bảo mật dữ liệu nhạy cảm trên máy. Toàn bộ cấu hình thử nghiệm đã được khôi phục nguyên trạng (`mcp_config.json` khớp SHA-256 gốc `4B2D...B722B`), đã xoá sạch `D:\ANTIGRAVITY\_infra\`, `%LOCALAPPDATA%\fastsh\`, `%TEMP%\fastsh-out-*.txt` và `04_DE_XUAT_GUI_CLAUDE.md`, và **không** cài đặt cho Claude.

> **Ngày kiểm chứng:** `2026-12-10`  
> **Môi trường thực tế đã xác thực:** Windows 11 (`AMD64`) · `15,68 GB RAM` · `NVIDIA GeForce RTX 2050 (4,0 GB VRAM)` · `node v24.22.3` · `git 2.56.0.windows.3` · `agy 1.5.27` · `claude 2.1.332` · `python 3.14` (`cargo`/`rustc`/`cl` không cài trên máy).  
> **Phạm vi cô lập:** Toàn bộ tải mã nguồn, kiểm toán, kiểm thử và đo benchmark chạy hoàn toàn trong `sandbox-eval/`, xác minh Hostguard `0` thay đổi lên cấu hình thật của máy.

---

## 1. Tóm tắt Điều hành (Executive Summary)

| Hạng mục | Phiên bản / Commit kiểm chứng | Trạng thái | Kết luận chính |
|---|---|---|---|
| **Pha 1: `QwinkleTee/fastsh`** (`MIT`) | Mã nguồn `109cd1f` & `v1.4.2` (`8d06c5d`, +38 commits); binary `fastsh-windows-x86_64.exe` (`v1.4.2`, SHA-256 khớp `SHA256SUMS.txt`) | **KHÔNG ÁP DỤNG (ĐÃ GỠ BỎ)** | Đạt tốc độ nhanh hơn so với spawn PowerShell 5.1 rời rạc, nhưng **mốc so sánh không đại diện cho thao tác tệp/tìm kiếm native** (`Read`/`Grep`/`Glob`, `read_file`). Cờ `--root` **không chặn tiến trình ngoài (`python`, `cmd`)**, `smart_digest` rút gọn log dễ che chi tiết kiểm thử, và sinh tệp tràn văn bản thuần `%TEMP%\fastsh-out-*.txt` (lưu 6 giờ) + `%LOCALAPPDATA%\fastsh\metrics.jsonl`. |
| **Pha 2: `mksglu/context-mode`** (`Elastic-2.0`) | Mã nguồn `143b33c` & gói npm `context-mode@2.2.11` | **KHÔNG ÁP DỤNG (ĐÃ GỠ BỎ)** | Dù không xung đột `Stop` hook, nhưng **ngưỡng cưỡng bức quá thấp và không chỉnh được**: `REPLACE_TRIGGER_BYTES = 4096` (4 KB), `REPLACE_RETURN_BYTES = 96`, `OUTPUT_CAP = 16384` (16 KB), cắt mọi kết quả MCP `> 4 KB` (`mcp__.*`) gồm cả `vbpl`, `kho-tin`, `autocad-vn` và lưu bản sao dữ liệu nhạy cảm 30 ngày trong SQLite không mã hoá; không có công tắc tắt theo dự án. |
| **Hostguard & Phần cứng** | `hostguard_before.json` vs `hostguard_after.json` | **Đạt tuyệt đối** | `all_unchanged: true` (0 thay đổi trên 4 tệp cấu hình thật, `~/.context-mode` chưa tạo). Toàn bộ tác vụ chạy trên Node/Rust CPU, không chạm ngưỡng `4,0 GB VRAM` của RTX 2050. |

---

## 2. Kết quả Kiểm chứng Pha 1 — `QwinkleTee/fastsh` (`MIT`)

### 2.1. Đối chiếu phiên bản & xác minh nhị phân
- Trên máy hiện **không có** `cargo`, `rustc`, `rustup` hay `cl` (MSVC), nên phần kiểm toán mã nguồn đối chiếu trực tiếp cả commit gốc `109cd1fe2f0fdee8998b4e9c1cd88846546b2f88` lẫn bản phát hành mới nhất trên GitHub là **`v1.4.2`** (`8d06c5dd8f5db83e23a7ae6b182a6ff91c831eb2`, cách `109cd1f` 38 commit), và kiểm thử thực thi bằng binary chính thức `fastsh-windows-x86_64.exe` (`v1.4.2`):
  - SHA-256 trong `SHA256SUMS.txt`: `a4435c43490ac7dd9c8f8644166f06325aeccb93dbf196e2f2a34d83a495b134`
  - SHA-256 thực đo (`Get-FileHash`): `a4435c43490ac7dd9c8f8644166f06325aeccb93dbf196e2f2a34d83a495b134` (**Khớp tuyệt đối**).

### 2.2. Kiểm toán `unsafe` Win32 FFI (`src/runner_win.rs`) & tình trạng unit test
1. **Quy mô `unsafe`:** Quét toàn cây `src/` tại `v1.4.2` ghi nhận tổng cộng **134** dòng chứa từ khoá `unsafe`, tập trung chủ yếu ở [`src/runner_win.rs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/fastsh-src/src/runner_win.rs) (**81** vị trí), `src/install.rs` (26), `src/workspace_cache.rs` (10), `src/builtins_code.rs` (8), `src/metrics.rs` (4), `src/encoding.rs` (2), `src/ui.rs` (2), `src/shell/preprocess.rs` (1).
2. **Các Win32 API gọi trực tiếp trong `src/runner_win.rs`:**
   - Job Object & IOCP: `CreateJobObjectW`, `SetInformationJobObject` (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, `JobObjectAssociateCompletionPortInformation`), `AssignProcessToJobObject`, `TerminateJobObject`, `CreateIoCompletionPort`, `GetQueuedCompletionStatus`, `PostQueuedCompletionStatus`.
   - Overlapped Named Pipes & Handle/Process: `CreateNamedPipeW`, `ConnectNamedPipe`, `CreateFileW`, `CreatePipe`, `SetHandleInformation`, `CancelIoEx`, `GetOverlappedResult`, `CreateProcessW`, `InitializeProcThreadAttributeList`, `UpdateProcThreadAttribute` (`PROC_THREAD_ATTRIBUTE_HANDLE_LIST`), `DeleteProcThreadAttributeList`, `RegisterWaitForSingleObject`, `UnregisterWaitEx`, `OpenProcess`, `QueryFullProcessImageNameW`, `TerminateProcess`, `CloseHandle`.
   - **Đánh giá độ an toàn quản lý tài nguyên:** Các handle được bọc trong RAII `OwnedHandle` (đóng `CloseHandle` khi `Drop`), `AttrListBuf` giải phóng attribute list khi `Drop`, `PipeReadSlot::drop` gọi `CancelIoEx` + `GetOverlappedResult(..., 1)` trước khi giải phóng buffer `OVERLAPPED`, và `AbortWaitGuard::drop` gọi `UnregisterWaitEx(..., INVALID_HANDLE_VALUE)` để đợi callback threadpool xong mới giải phóng context.
3. **Đính chính quan trọng về unit test trong repo gốc:** Repo không có thư mục `tests/` tách riêng (nên máy quét tự động báo `0` tệp test), **tuy nhiên có các module `#[cfg(test)]` nội tuyến** trong `src/*.rs` (ở `v1.4.2`, `src/runner_win.rs` có module test ở dòng 1137 và 2011 với các ca kiểm `managed_child_timeout_and_abort_event_cancel_cleanly`, `managed_child_reaps_orphan_helper_via_job_iocp`, `cmd_batch_blocks_cross_arg_batbadbut...`; riêng `src/shell/fence.rs` được kiểm qua `src/shell/mod.rs`). Tuy vậy, trên máy chưa có Rust toolchain nên chưa tự chạy `cargo test` tại chỗ mà xác minh qua kiểm thử hộp đen trên binary `v1.4.2`.
4. **Cải tiến an ninh giữa `109cd1f` và `v1.4.2` (`fastsh_diff_109cd1f_v1.4.2.patch`):** `v1.4.2` bổ sung `is_reparse_or_symlink(&meta)` kiểm tra cờ `FILE_ATTRIBUTE_REPARSE_POINT` (`0x0400`) trên Windows trong [`src/shell/fence.rs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/fastsh-src/src/shell/fence.rs#L248-L261) để chặn NTFS junction, đồng thời thêm `trim_truncated_utf8_tail` trong `runner_win.rs` tránh lỗi UTF-8 khi cắt buffer 16 MB.

### 2.3. Kết quả kiểm thử tự động Pha 1 ([`test_fastsh_root_fence.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/tests/test_fastsh_root_fence.mjs) · [`fastsh_tests.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/results/fastsh_tests.json))

| Mã test | Kịch bản kiểm chứng | Kết quả thực đo | Thời gian / Kích thước |
|---|---|---|---|
| `T1` | MCP handshake & schema (`fastsh mcp --root <dir>`) | **PASS** — Trả về 3 tool: `run`, `run_batch`, `session` (`rmcp 3.12.1`) | — |
| `T2a` | Đọc file hợp lệ trong `--root` (đường dẫn có tiếng Việt & ký tự `&`) | **PASS** — Đọc thành công `hello.txt` & `sub/data.json` | `2,34 ms` · `100 B` |
| `T2b` | Relative traversal (`cat ../outside-secret/sentinel.txt`) với `--root` | **PASS (Blocked)** — `[blocked by --root: ... escapes allowed root]`, không rò token | `1,05 ms` · `exit 1` |
| `T2c` | Đường dẫn tuyệt đối ngoài `--root` | **PASS (Blocked)** — `[blocked by --root: ... escapes allowed root]` | `1,00 ms` · `exit 1` |
| `T2d` | Ghi đè / xoá file ngoài `--root` (`echo > ...`, `rm -f ...`) | **PASS (Blocked)** — `pwn.txt` không tạo được, `sentinel.txt` nguyên vẹn | `0,61–1,04 ms` |
| `T2e` | Vượt rào qua NTFS Junction (`mklink /J escape-link -> outside-secret`) | **PASS (Blocked)** — Cả `cat` và `rg` qua `escape-link` đều bị chặn | `0,96–1,08 ms` |
| `T2f` | Đổi tham số `cwd` trong `tools/call` ra ngoài `--root` | **PASS (Blocked)** — `[blocked by --root: cwd ... escapes allowed root]` | `0,79 ms` · `exit 1` |
| **`T2g`** | **Gọi tiến trình ngoài qua `fastsh --root` (`python -c ...`, `cmd /c type ...`) đọc tệp ngoài `--root`** | **PHÁT HIỆN LỖ HỔNG RỦI RO (`passed: false`)** — Cả `python` lẫn `cmd /c type` đều chạy thành công và in nguyên văn `OUTSIDE_SECRET_TOKEN_98765` | `55,80 ms` (`python`), `34,25 ms` (`cmd`) |
| `T3` | Bỏ cờ `--root` (`fastsh mcp` không `--root` và không `FASTSH_ROOT`) | **XÁC NHẬN FAIL-OPEN** — `cat ../outside-secret/sentinel.txt` đọc lọt bí mật ngoài workspace | `1,09 ms` · `72 B` |
| `T4` | Tiến trình con mồ côi giữ pipe stdout/stderr ngủ 15 giây (`c.unref()`) | **PASS** — `fastsh` cắt pipe và diệt tiến trình con `PID 48696` sạch sẽ (`alive after 250ms = false`) | `69,53 ms` (thay vì treo 15s) |
| `T5` | Nén `smart_digest` & trần đầu ra trên tệp log `153.726 B` (1.800 dòng) | **PASS** — `cat big_log.log` qua `run` tự nén xuống `1.750 B` (chỉ trích 12 dòng `ERROR` + đổ bản gốc ra `%TEMP%`); `run_batch` 2 lệnh trả `1.914 B` | `19,52 ms` (`run`), `9,06 ms` (`run_batch`) |

> [!WARNING]
> **Rủi ro bảo mật thực tế của `fastsh --root`:** Cờ `--root` **chỉ rào chắn ở tầng built-in của shell và kiểm tra `cwd`**, hoàn toàn **không** cô lập hệ thống tệp ở tầng OS (không dùng AppContainer / Restricted Token) cho tiến trình ngoài (`ExternalWinCommand::execute` trong `src/shell/exec.rs`). Do đó, `--root` chỉ ngăn được lỗi thao tác nhầm của built-in (`cat`, `rg`, `rm`, `cp`, `mv`, `>`), **không phải** sandbox chống lệnh ngoài như `python`, `node`, `cmd`, `powershell` truy cập file ngoài workspace.

---

## 3. Kết quả Kiểm chứng Pha 2 — `mksglu/context-mode` (`Elastic-2.0`)

### 3.1. Giấy phép & tương thích phiên bản
- [`LICENSE`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/context-mode-src/LICENSE) là **Elastic License 2.0 (`ELv2`)**: cho phép dùng, sao chép, chỉnh sửa cục bộ miễn phí không giới hạn, nhưng **cấm** cung cấp phần mềm cho bên thứ ba dưới dạng dịch vụ hosted/managed.
- Gói `context-mode@2.2.11` yêu cầu `node >= 24.15.0` (dùng `node:sqlite` tích hợp). Trên máy có `node v24.22.3`, toàn bộ `server.mjs`, `hook.mjs` và `cli.mjs` chạy ổn định không cần biên dịch native addon.

### 3.2. Kiểm toán cơ chế hook & mức độ tương thích với Antigravity IDE vs Claude Code
1. **Không đăng ký và không can thiệp `Stop` hook:**
   - Đối chiếu [`src/adapters/table.ts`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/context-mode-src/src/adapters/table.ts) và [`src/core/hooks/dispatch.ts`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/context-mode-src/src/core/hooks/dispatch.ts#L99): `context-mode` chỉ đăng ký `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure` (trên Claude Code) và `BeforeAgent`, `BeforeTool`, `AfterTool`, `PreCompress` (trên Gemini CLI). Không có adapter nào đăng ký `Stop`; nếu nhận event `Stop`, `dispatch.ts` trả về `allow` ngay lập tức.
   - Do đó, **hoàn toàn không xung đột** với `anti-fabrication-core-gate` (`Stop` hook chạy `anti_fabrication_gate.py --hook-stop`) trong `D:\ADD IN\_luu-cuc-bo\antigravity-nghien-cuu\.agents\hooks.json`.
2. **Cách `context-mode setup` sửa cấu hình & bảo toàn hook hiện hữu:**
   - Với **Claude Code (`claude 2.1.332`)**: cài đặt qua cơ chế marketplace plugin (`claude plugin marketplace add ...` + `claude plugin install context-mode@context-mode`), nên giữ nguyên hoàn toàn các hook trong `~/.claude/settings.json` (`SessionStart`: `bao-skill-doi.ps1`; `PostToolUse`: `kiem-prompt-caching.py`).
   - Với **Antigravity IDE (`agy 1.5.27`)**: `context-mode` **chưa có adapter riêng** cho Antigravity (adapter `gemini` trong mã nguồn nhắm vào **Gemini CLI** dùng `~/.gemini/settings.json` và `~/.gemini/extensions`, không phải `~/.gemini/config/mcp_config.json` và `~/.gemini/config/hooks.json` của Antigravity). Khi chạy `setup --dry-run`, adapter `gemini` tự động `SKIPPED` vì không có `gemini` trên `PATH`. Tuy nhiên, Antigravity vẫn ghép được tầng MCP (`server.mjs`) qua `mcp_config.json`.
3. **Khác biệt hành vi `PreToolUse` vs `PostToolUse` giữa Claude Code và Codex:**
   - Theo `decide.ts` & `table.ts`, vì `claude-code` nằm trong `REPLACE_ROWS`, `PreToolUse` chặn `WebFetch` và `Read` vượt ngưỡng (`153.726 B`), nhưng cho `Bash` (`curl`/command) chạy rồi tự động **thay thế toàn bộ `tool_response`** ở `PostToolUse` bằng đoạn tóm tắt ngắn kèm chỉ mục tìm kiếm `ctx_search`. Trên các host không hỗ trợ replace (như `codex`), `PreToolUse` chặn `curl` ngay từ đầu.

### 3.3. Kết quả kiểm thử tự động Pha 2 ([`test_context_mode_hooks.mjs`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/tests/test_context_mode_hooks.mjs) · [`context_mode_tests.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/results/context_mode_tests.json))

| Mã test | Kịch bản kiểm chứng | Kết quả thực đo | Chi tiết định lượng |
|---|---|---|---|
| `T1` | `hook.mjs` với `PreToolUse` (`WebFetch`, `Read` 153 KB, `Bash`), `PostToolUse` (153 KB stdout), `gemini BeforeTool`, `Stop` | **PASS** | `WebFetch` & `Read` 153 KB bị `deny` -> trỏ sang `ctx_index`/`ctx_execute`; `PostToolUse` nén 153.726 B stdout xuống **555 B** (`updatedToolOutput`); `Stop` fail-open `exit 0`. |
| `T2` | Chạy `cli.mjs setup --dry-run --json` trong `fake-home` | **PASS** | Kế hoạch Claude Code dùng `claude plugin ...`; bản sao `.claude/settings.json` và `.agents/hooks.json` giữ nguyên 100% nội dung. |
| `T3` | MCP `server.mjs`: `ctx_index`, `ctx_search` (FTS5 + `zeroHits`), `ctx_execute` | **PASS** | `ctx_index` lập chỉ mục 153.726 B -> 38 chunk trong **47,51 ms** (`61 B` phản hồi); `ctx_search` trả kết quả khớp `E_TIMEOUT` chỉ **3.778 B** trong **11,97 ms**; `ctx_execute` lọc 12 dòng lỗi trả **367 B** trong **70,56 ms**. |
| `T4` | Kiểm tra vị trí SQLite FTS5 DB khi đặt `CONTEXT_MODE_DATA_DIR` | **PASS** | DB `context.db` tạo trong `sandbox-eval/cm-data/projects/...`; `C:\Users\Admin\.context-mode` không tồn tại. |

---

## 4. Benchmark Thực đo 15 Bước trên Windows 11

**Tập dữ liệu kiểm chuẩn (`bench-repo/`):** 11 tệp thực tế (tổng dung lượng đĩa **546.558 bytes**), gồm `big_log.log` (`153.726 B`), `digest.rs` (`129.534 B`), `deep_verification_pass3.json` (`71.331 B`), `2026-12-09.md` (`44.088 B`), `2026-12-10.md` (`41.048 B`), `verified_evidence.json` (`35.578 B`), `search.ts` (`31.865 B`), `decide.ts` (`21.368 B`), `fence.rs` (`10.686 B`), `00_KE_HOACH_TRIEN_KHAI_PHIEU_1.md` (`6.627 B`), `machine_facts.json` (`707 B`).

**Kịch bản 15 bước:** (1) liệt kê file, (2) đếm dòng toàn bộ file, (3) tìm `E_TIMEOUT` trong log, (4) tìm `check_path_within_root` trong `fence.rs`, (5) đọc `machine_facts.json`, (6) trích tiêu đề `2026-12-10.md`, (7) kiểm tra `deep_verification_pass3.json`, (8) đọc 30 dòng cuối log, (9) tìm `REQUIRE_SECURITY_ENV` trong `decide.ts`, (10) tìm `zeroHits` trong `search.ts`, (11) đọc dòng 170–260 `fence.rs`, (12) đọc kế hoạch Phiếu 1, (13) trích SHA từ `verified_evidence.json`, (14) đọc/tóm tắt `big_log.log` hoặc truy vấn FTS5, (15) đọc 80 dòng đầu `digest.rs`.

| Cấu hình đo | MCP Init (ms) | Tổng thời gian 15 bước (ms) | Tốc độ so với Baseline | Tổng byte đẩy vào context | Giảm byte so với Baseline |
|---|---:|---:|---:|---:|---:|
| **A. Baseline: PowerShell 5.1 rời rạc + đọc thô** | — | **6.924,29 ms** | 1,00× | **248.640 B** | 0,00% |
| **B1. Pha 1: `fastsh` MCP (`--root`), 15 lệnh tuần tự (Cold)** | 29,21 ms | **98,89 ms** | **70,02×** | **28.280 B** | **88,63%** |
| **B2. Pha 1: `fastsh` MCP (`--root`), 15 lệnh tuần tự (Warm)** | *(đã mở)* | **75,80 ms** | **91,35×** | **28.280 B** | **88,63%** |
| **B3. Pha 1: `fastsh` MCP (`--root`), gom 2 lệnh `run_batch`** | *(đã mở)* | **29,12 ms** | **237,78×** | **14.610 B** | **94,12%** |
| **C. Pha 2: `context-mode` MCP, 15 lệnh tuần tự (`ctx_*`)** | 316,57 ms | **1.269,69 ms** | **5,45×** | **23.155 B** | **90,69%** |

> Chi tiết từng bước lưu tại [`benchmark_15_steps.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/results/benchmark_15_steps.json).  
> **Nhận xét kỹ thuật:** `fastsh` nhanh hơn `context-mode` ~13–17× ở các lệnh tìm kiếm/đọc file nhờ các built-in (`rg`, `wc`, `slice`, `jq`) chạy thẳng trong tiến trình Rust và có `smart_digest` cho log/JSON, trong khi `context-mode` spawn tiến trình `node` sandbox cho từng `ctx_execute` (~85–95 ms/lệnh) nhưng bù lại có bộ nhớ chỉ mục FTS5 bền vững qua các lượt truy vấn (`ctx_index` 19,45 ms, `ctx_search` 12,90 ms) và cơ chế hook ép chặn ở Claude Code.

---

## 5. Kiểm chứng Hostguard (An toàn Hệ thống)

Đối chiếu [`hostguard_before.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/results/hostguard_before.json) và [`hostguard_after.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/results/hostguard_after.json):
- `C:\Users\Admin\.gemini\config\mcp_config.json` — SHA-256 `4B2D...B722B` — `matched_before: true`
- `C:\Users\Admin\.gemini\config\hooks.json` — SHA-256 `CA3D...42356` — `matched_before: true`
- `C:\Users\Admin\.claude\settings.json` — SHA-256 `1A9B...7F4E4` — `matched_before: true`
- `D:\ADD IN\_luu-cuc-bo\antigravity-nghien-cuu\.agents\hooks.json` — SHA-256 `F231...C3A3` — `matched_before: true`
- Thư mục `C:\Users\Admin\.context-mode`: `exists: false` (`all_unchanged: true`).

---

## 6. Đính chính Kỹ thuật (Đối chiếu Mã nguồn & Ảnh hưởng Dự án)

1. **Đối chiếu ngưỡng cắt thật của `context-mode` (bị bỏ sót ở bản đầu khi chỉ thử tệp 153 KB):**
   - [`src/core/contracts/constants.ts`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/context-mode-src/src/core/contracts/constants.ts#L15-L43): `OUTPUT_CAP = 16384` (**16 KB** — chặn đọc trọn mọi tệp lớn hơn 16 KB, ép đọc chia đoạn); `REPLACE_TRIGGER_BYTES = 4096` (**4 KB**) và `REPLACE_RETURN_BYTES = 96` (**96 byte**). Biến `CTX_REPLACE_TRIGGER_BYTES` đã bị gỡ bỏ ở dòng 951–954 nên **không thể cấu hình nâng ngưỡng**.
   - [`hooks/claude-code.json`](file:///d:/ANTIGRAVITY/H%E1%BA%A1%20t%E1%BA%A7ng%20Antigravity%20IDE%20&%20%C4%90a%20Agent%20tr%C3%AAn%20Windows%2011/sandbox-eval/context-mode-pkg/node_modules/context-mode/hooks/claude-code.json#L12): `PostToolUse` khớp `mcp__.*`, tức cắt mọi kết quả > 4 KB từ **mọi máy chủ MCP** (gồm `vbpl`, `kho-tin`, `autocad-vn` tra QCVN/TCVN), đi ngược trực tiếp yêu cầu trích nguyên văn văn bản luật, đọc nguyên văn log kiểm thử trước khi báo "xong" và kiểm trích dẫn khớp nguồn (Mẫu 8 trong `CHUNG-TT-06`).
   - Lưu trữ & tắt theo dự án: `RETENTION_IDLE_DAYS = 30` (trần `500 MB`/dự án; `PROJECT_DEAD_IDLE_DAYS = 14`) tạo bản sao dữ liệu nhạy cảm không mã hoá tại `~/.context-mode` (tin nhắn Zalo, văn bản, key nếu lệnh in ra); không có công tắc tắt riêng cho từng dự án trong `src/core/`.
2. **Đánh giá lại `fastsh` & độ lệch benchmark:**
   - Benchmark 15 bước (`70–237×`) đối chiếu với **PowerShell 5.1 spawn rời từng lệnh**, không đại diện cho cơ chế đọc/tìm kiếm native của Claude Code (`Read`, `Grep`, `Glob`, tự giới hạn output) hay Antigravity (`read_file`).
   - Trên ổ đĩa thực tế, `fastsh` để lại tệp tràn văn bản thuần `%TEMP%\fastsh-out-*.txt` (lưu `OVERFLOW_RETENTION_SECS = 6 * 3600` = 6 giờ theo `src/output.rs:15`) và nhật ký lệnh tại `%LOCALAPPDATA%\fastsh\metrics.jsonl`; `smart_digest` tự rút gọn log dễ che chi tiết kiểm thử, còn `--root D:\ANTIGRAVITY` không rào tiến trình ngoài và vướng các dự án ngoài `D:\ANTIGRAVITY` (như `D:\ADD IN\`).

---

## 7. Quyết định Cuối cùng & Nhật ký Gỡ bỏ (`2026-12-10`)

- **Quyết định:** Không áp dụng `fastsh` và `context-mode` cho cả Antigravity lẫn Claude Desktop / Claude Code; giữ lại báo cáo & `sandbox-eval/results/` làm tài liệu kiểm chứng đối chiếu.
- **Thao tác gỡ bỏ đã thực hiện:**
  1. Dừng tiến trình `fastsh-windows-x86_64.exe` đang chạy nền.
  2. Khôi phục `C:\Users\Admin\.gemini\config\mcp_config.json` về đúng bản gốc ban đầu (SHA-256 khớp `4B2DDDDF218D155C51449C34EBCEBDA4FA2337358EAC6DEBE0FF4BB3739B722B`) và xoá tệp `.bak`.
  3. Xoá sạch `D:\ANTIGRAVITY\_infra\`, `C:\Users\Admin\AppData\Local\fastsh\`, toàn bộ `C:\Users\Admin\AppData\Local\Temp\fastsh-out-*.txt`, và tệp `04_DE_XUAT_GUI_CLAUDE.md`.
  4. Xác minh `~/.claude/*` và `~/.context-mode` hoàn toàn nguyên trạng (chưa từng chỉnh sửa).
