# Quy trình Quét GitHub Trending, Đối chứng Sâu Mã nguồn & Lập Báo cáo Ngày cho Claude

> Quy trình chuẩn 6 bước được tự động hoá lúc **08:00 sáng hàng ngày (`Asia/Ho_Chi_Minh`)** và cưỡng chế kiểm định qua `github-trending/anti_fabrication_gate.py` (`R1..R7`).

## Sơ đồ Luồng Thực thi 6 Bước

```text
[Bước 1] collect_github_data.py ──▶ latest_snapshot.json + extra_readmes.json
   │
   ▼
[Bước 2] Lọc nhiễu Star-Bot (fork/star < 2,5%), cảnh báo irm|iex & đối chiếu machine_facts.json (4 GB VRAM)
   │
   ▼
[Bước 3] deep_verify_projects.py ──▶ Xác thực commit HEAD (git ls-remote) + quét cây tarball chính thức
   │     (--repos & --inspect-files)  ──▶ Kiểm LICENSE thực, số tệp code/test, đọc mã lõi ──▶ verified_evidence.json
   ▼
[Bước 4] Lưu báo cáo tổng quan 9 lĩnh vực:
   │     - github-trending/bao-cao/YYYY-MM-DD.md (+ cập nhật seen_repos.json)
   │     - github-trending/bao-cao/YYYY-MM-DD.html (render_editorial_html.py — 100% offline)
   ▼
[Bước 5] Lập Báo cáo Bàn giao Hàng ngày cho Claude (giữ sạch ranh giới R7, tách khỏi AUTOCAD-MCP):
   │     - giao-claude-hoc-tap-cong-nghe-YYYY-MM-DD.md
   │     - giao-claude-hoc-tap-cong-nghe-YYYY-MM-DD.pdf (xuất qua weavon.exe không cần TeX)
   ▼
[Bước 6] Chạy anti_fabrication_gate.py ──▶ Bắt buộc đạt PASS (0 violations) trước khi kết thúc phiên
```

## Các Lệnh Chuẩn Đã Kiểm Chứng

1. **Thu thập dữ liệu Trending & Breakout:**
   ```powershell
   C:\Python314\python.exe "D:/ADD IN/_luu-cuc-bo/antigravity-nghien-cuu/github-trending/collect_github_data.py"
   ```
2. **Đối chứng sâu cây mã nguồn, giấy phép & commit HEAD (0 tốn hạn mức 60 req/giờ của GitHub REST API):**
   ```powershell
   C:\Python314\python.exe "D:/ADD IN/_luu-cuc-bo/antigravity-nghien-cuu/github-trending/deep_verify_projects.py" --repos owner1/repo1,owner2/repo2
   C:\Python314\python.exe "D:/ADD IN/_luu-cuc-bo/antigravity-nghien-cuu/github-trending/deep_verify_projects.py" --out "D:/ADD IN/_luu-cuc-bo/antigravity-nghien-cuu/github-trending/deep_verification_pass2.json" --inspect-files owner1/repo1:src/main.rs
   ```
3. **Xuất HTML lưu trữ nội bộ (offline 100%) & Xuất PDF bàn giao Claude:**
   ```powershell
   C:\Python314\python.exe "D:/ADD IN/_luu-cuc-bo/antigravity-nghien-cuu/github-trending/render_editorial_html.py"
   C:\Users\Admin\.local\bin\weavon.exe "D:/ADD IN/_luu-cuc-bo/antigravity-nghien-cuu/giao-claude-hoc-tap-cong-nghe-YYYY-MM-DD.md" -o "D:/ADD IN/_luu-cuc-bo/antigravity-nghien-cuu/giao-claude-hoc-tap-cong-nghe-YYYY-MM-DD.pdf"
   ```
4. **Cổng kiểm toán chống bịa bắt buộc:**
   ```powershell
   C:\Python314\python.exe "D:/ADD IN/_luu-cuc-bo/antigravity-nghien-cuu/github-trending/anti_fabrication_gate.py"
   ```
