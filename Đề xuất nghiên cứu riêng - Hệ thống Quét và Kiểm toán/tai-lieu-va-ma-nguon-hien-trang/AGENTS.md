# Hợp đồng Chống Bịa & Bằng Chứng Bắt Buộc (Core Anti-Fabrication Gate)

Mọi tác tử làm việc trong không gian nghiên cứu này bắt buộc tuân thủ 7 quy tắc kiểm chứng dưới đây (được cưỡng chế tự động bằng mã tại `github-trending/anti_fabrication_gate.py` và Antigravity `Stop` hook trong `.agents/hooks.json`):

1. **R1 — Truy nguyên Repository Thật:** Mọi liên kết `https://github.com/<owner>/<repo>` nêu trong báo cáo từ `2026-12-08` trở đi phải có mặt trong `github-trending/latest_snapshot.json`, `extra_readmes.json`, `seen_repos.json` hoặc đã được xác thực trả `HTTP 200` trong `github-trending/verified_evidence.json`. Cấm tự bịa hoặc nhớ mang máng tên repo.
2. **R2 — Đúng Phạm vi Commit, PR & Tệp Mã nguồn:** Mọi commit SHA và số hiệu PR (`#NNNN`) nêu trong báo cáo bàn giao phải được kiểm chứng trong `verified_evidence.json`. Cấm gộp PR hoặc tệp khác (ví dụ `#5652` sửa `.docm/.dotx/.dotm` trong `msword_backend.py` hay `chartex.py`) vào mục đang trình bày quy tắc của `charts.py` (`#5683`) nếu không có dòng đính chính phân tách rõ.
3. **R3 — Trung thực HTML Offline:** Cấm ghi *"không cần internet / offline 100%"* hoặc xuất báo cáo HTML kỹ thuật nếu tệp `.html` còn bất kỳ thẻ `<link>`, `<script>`, `<img>`, `<iframe>` hay `@import` nào trỏ ra URL `http://` / `https://` bên ngoài (kể cả Google Fonts CDN).
4. **R4 — Đối chiếu Phần cứng Thật Trước Khi Khuyên Dùng:** Trước khi khuyến nghị mô hình/công cụ AI cục bộ theo dung lượng VRAM trên máy Windows này, bắt buộc đối chiếu `github-trending/machine_facts.json` (hiện xác thực **`NVIDIA GeForce RTX 2050` — `4 GB VRAM`**). Nếu công cụ yêu cầu VRAM lớn hơn mức thực tế (ví dụ `11,49 GB` / `12 GiB`), bắt buộc ghi cảnh báo không chạy vừa VRAM ngay trong mục đó hoặc không khuyến nghị.
5. **R5 — Gắn Nhãn Nguồn Gốc Cho Mọi Khối Mã (`>= 6 dòng`):** Mọi đoạn code minh họa trong báo cáo/tài liệu bàn giao dài từ `6 dòng` trở lên bắt buộc gắn một trong ba nhãn ngay phía trên hoặc ở 2 dòng đầu khối mã:
   - `[ĐÃ CHẠY KIỂM CHỨNG: <lệnh và kết quả thực tế>]`
   - `[MÃ GỐC TRÍCH TỪ: <repo/file>]`
   - `[PHÁC THẢO CHƯA CHẠY THỬ — <bước kiểm thử cần làm>]`
6. **R6 — Tách Bạch Sự Thật Mã Nguồn Gốc vs. Tự Diễn Giải:** Cấm trình bày ví dụ minh họa do agent tự nghĩ ra (như cây thư mục `01_dau_vao/...`) như thể có trong README gốc. Trong mọi phân tích chuyển đổi kiến trúc (ví dụ `rhino-mcp` sang `AUTOCAD-MCP`), phải tách bạch rõ hai nhãn `[Thực tế trong mã nguồn gốc ...]` và `[Phương án tự thiết kế đề xuất ...]`.
7. **R7 — Toàn vẹn Gói Bàn Giao & Ranh giới Dự án:** Mọi tên tệp `0X_...` được nhắc tới trong gói `goi-ban-giao-*` (trừ dòng ghi rõ đã thu hồi/gỡ bỏ) phải tồn tại thật trên đĩa và khớp 100% với tệp `.zip` tương ứng. Không nhét tài liệu riêng của `AUTOCAD-MCP` (thuộc Antigravity) vào gói bàn giao cho Claude Desktop (`AI Đa Nguồn` / `PID Group`).

> **Quy trình Quét Hàng Ngày Chuẩn Hoá (6 Bước — từ `2026-12-09`):**
> Chi tiết tại `github-trending/QUY_TRINH_QUET_HANG_NGAY.md`: (1) `collect_github_data.py` -> (2) Lọc Star-Bot / `irm|iex` & đối chiếu `machine_facts.json` -> (3) **Đối chứng sâu mã nguồn thực tế** qua `github-trending/deep_verify_projects.py` (tự đồng bộ SHA & tệp vào `verified_evidence.json`) -> (4) Lưu `bao-cao/YYYY-MM-DD.md` + `.html` & `seen_repos.json` -> (5) **Lập báo cáo bàn giao ngày cho Claude** `giao-claude-hoc-tap-cong-nghe-YYYY-MM-DD.md` (+ `.pdf` qua `weavon.exe`, tách sạch khỏi `AUTOCAD-MCP` theo R7) -> (6) Cổng kiểm toán dưới đây.

> **Cổng kiểm tra bắt buộc trước khi kết thúc phiên:**
> Chạy `C:\Python314\python.exe github-trending/anti_fabrication_gate.py` -> bắt buộc đạt `PASS (0 violations)`. Khi chạy qua Antigravity, `.agents/hooks.json` (`Stop`) sẽ tự động chạy cổng này và chặn kết thúc lượt (`decision: "continue"`) nếu còn bất kỳ vi phạm nào.
