# Phiếu 5 — Đề xuất Nghiên cứu Riêng cho Hệ thống Quét & Kiểm toán (`antigravity-nghien-cuu`) (`2026-12-10`)

> **Phạm vi riêng:** Thư mục này tách riêng đề xuất nâng cấp cho chính đường ống quét GitHub & Cổng Chống Bịa tại `D:\ADD IN\_luu-cuc-bo\antigravity-nghien-cuu\`, đặt bên trong `ha-tang-antigravity` để tiện quản lý tách biệt khỏi Phiếu 1 (hạ tầng IDE toàn máy).
> **Bản sao hiện trạng đính kèm:** Xem thư mục con [`tai-lieu-va-ma-nguon-hien-trang/`](./tai-lieu-va-ma-nguon-hien-trang/).

---

## 1. 4 Hạng mục Nâng cấp Thuần Python Stdlib (0 Dependency Ngoài)

### Hạng mục 1 — Vá 3 Điểm Nghẽn Thực tế Trong `collect_github_data.py`
1. **Sửa lỗi `search_cad_bim_3d: HTTP Error 422: Unprocessable Entity`:**
   - Dòng `852` của `collect_github_data.py` đang ghép 7 toán tử `OR` (`autocad OR revit OR rhino OR ifc OR brep OR freecad OR cadquery OR blender ...`), vượt trần tối đa 5 toán tử `OR` của GitHub Search API.
   - *Phương án:* Tách làm 2 truy vấn con (`cad_bim` và `3d_brep_mesh`) rồi gộp và lọc trùng kết quả.
2. **Nâng cấp bộ lọc `security_flags` chống chiến dịch bơm fork đồng loạt:**
   - Ngày `2026-12-10` phát hiện cụm 5 repo giả mạo (`BladesmithNote/DolphinPro`, `fiendpelicanmarch/OllamaDesktop`, `RapidMartinRenew/XMRigEnhanced`, `RollerWarehouse/YuzuEnhanced`, `swarmbaserecord93/FreqtradeEnhanced`) lọt qua ngưỡng `fork/star < 2,5%` vì bơm nhân tạo cùng lúc đúng `173` forks (`language: Unknown`, `open_issues: 0`, `created_at` sát nhau trong 20 phút).
   - *Phương án:* Bổ sung cờ cảnh báo cụm bất thường (cùng `forks` chính xác trên >= 3 repo mới tạo trong 24h hoặc `language == Unknown` + `open_issues == 0` + `forks` lặp). Đồng thời nghiên cứu thêm `mvanhorn/last30days-skill` (`MIT`) để kiểm chéo tín hiệu thảo luận thực trên Hacker News/GitHub cho nhóm `breakout_72h`.
3. **Tự đồng bộ repo đã trích dẫn vào `verified_evidence.json`:**
   - Tránh lỗi R1 khi `latest_snapshot.json` ghi đè theo ngày làm repo chỉ xuất hiện ở ngày cũ bị thiếu trong cache ngày mới (như trường hợp `bruceblay/materia-ui` giữa `2026-12-09` và `2026-12-10`).

### Hạng mục 2 — Xây Chỉ mục Lịch sử `research_index.db` (SQLite FTS5)
- **Nguồn học tập:** `mksglu/context-mode` (`src/core/store/fts.ts`, `src/core/tools/search.ts` — mẫu `zeroHits` gợi ý mở rộng scope) và `hindsightai/hindsight` (`MIT`, commit `9f06aa5` — `_text_search.py` giữ biểu thức index nhất quán).
- **Mục tiêu:** Lập chỉ mục toàn bộ `bao-cao/*.md`, `seen_repos.json`, `deep_verification*.json` vào `sqlite3` FTS5 (có sẵn trong Python stdlib) để agent tra cứu chéo theo chủ đề/repo/commit thay vì đọc cả tệp JSON hàng trăm KB.

### Hạng mục 3 — Tăng cường `anti_fabrication_gate.py` & Bộ Kiểm thử `pytest`
- **Nguồn học tập:**
  - `ferhatcore/claude-codex-project-os` (`MIT`, commit `3f420b6` — `scripts/check.mjs`): thêm kiểm tra độ dài `AGENTS.md <= 130` dòng, kiểm placeholder sót (`{{...}}`, `TODO` kèm dấu mở ngoặc) và liên kết nội bộ gãy.
  - `Asymptote-Labs/agent-beacon` (`MIT`, commit `f5eab93` — `hostguard.go` & `invariants.go`): viết fixture test cô lập hoàn toàn khỏi sổ dữ liệu thật trên đĩa.

### Hạng mục 4 — Nâng cấp `render_editorial_html.py` Thành Trang Tra cứu Offline Động
- **Nguồn học tập:** `QERSSD/HowToAvoidScams` (ứng dụng HTML đơn tệp offline có ô tìm kiếm & bộ lọc đa chiều) và `weavon/weavon` (`Apache-2.0`, `weavon diff`).
- **Mục tiêu:** Loại bỏ các khối văn bản nhúng cứng từ ngày `2026-12-08` trong `render_editorial_html.py` (dòng `396–645`), sinh bảng và biểu đồ 100% động từ dữ liệu ngày + tích hợp bộ lọc theo lĩnh vực / giấy phép / tương thích `RTX 2050 4 GB VRAM` (0 URL ngoài theo R3).

---

## 2. Danh mục Tệp Hiện trạng Đính kèm (`tai-lieu-va-ma-nguon-hien-trang/`)
- `AGENTS.md`, `hooks.json` (`.agents/hooks.json`), `QUY_TRINH_QUET_HANG_NGAY.md`
- `collect_github_data.py`, `deep_verify_projects.py`, `anti_fabrication_gate.py`, `render_editorial_html.py`
- `machine_facts.json`, `seen_repos.json`, `2026-12-10.md`, `2026-12-10.html`

---

## 3. Prompt Khởi Động Nghiên cứu Riêng (Copy–Paste tại `D:\ADD IN\_luu-cuc-bo\antigravity-nghien-cuu`)

```text
/plan Đọc "D:\ANTIGRAVITY\ha-tang-antigravity\Đề xuất nghiên cứu riêng - Hệ thống Quét và Kiểm toán\00_PHIEU_5_DE_XUAT_NGHIEN_CUU_RIENG_2026-12-10.md" cùng collect_github_data.py, anti_fabrication_gate.py và render_editorial_html.py trong github-trending/.

Thiết kế bản nâng cấp thuần Python stdlib (0 dependency ngoài):
1. Tách query cad_bim_3d hết lỗi HTTP 422 và bổ sung bộ lọc bắt cụm bơm fork đồng loạt trong collect_github_data.py.
2. Tạo research_index.db (sqlite3 FTS5) lập chỉ mục bao-cao/*.md và deep_verification*.json kèm phản hồi gợi ý mở rộng scope khi 0-hit.
3. Mở rộng anti_fabrication_gate.py (kiểm tra AGENTS.md <= 130 dòng, fixture kiểu hostguard) và động hoá render_editorial_html.py giữ 0 URL ngoài (R3).
Xác minh cuối cùng: toàn bộ pytest PASS và anti_fabrication_gate.py đạt PASS (0 violations).
```
