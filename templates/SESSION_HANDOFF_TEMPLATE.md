# Bàn giao Phiên Làm Việc — {{PROJECT_NAME}}

> **Ngày giờ:** {{TIMESTAMP_LOCAL}} · **Workspace:** `{{WORKSPACE_PATH}}`
> **Môi trường đã xác thực:** {{OS_AND_RUNTIMES}} · **GPU/VRAM:** {{GPU_VRAM}}

## 1. Bối cảnh & Trạng thái Hiện tại

- **Mục tiêu phiên:** {{SESSION_GOAL}}
- **Trạng thái hoàn thành:** {{COMPLETED_SUMMARY}}

## 2. Bằng chứng & Đường dẫn/SHA đã kiểm chứng

- **Tệp đã tạo/sửa:** {{CHANGED_FILES}}
- **Kết quả kiểm thử thực đo:** {{TEST_RESULTS}}
- **Hostguard SHA-256 (`before` vs `after`):** {{HOSTGUARD_STATUS}}

## 3. Quyết định đã chốt / Thành phần đã loại bỏ

- **Đã áp dụng:** {{ADOPTED_ITEMS}}
- **Đã loại bỏ & Lý do:** {{REJECTED_ITEMS_AND_REASONS}}

## 4. Ràng buộc bất biến (Không được vi phạm ở phiên sau)

- Không cắt/nén đầu ra công cụ/MCP làm mất nguyên văn luật, QCVN hay log kiểm thử.
- Không sao chép dữ liệu nhạy cảm ra kho văn bản thuần / SQLite ngoài workspace.
- Không sửa `~/.gemini/config/*` hay `.agents/hooks.json` hiện hữu khi chưa duyệt bằng `ask_question`.
- Không vượt trần `AGENTS.md <= 130` dòng (`<= 24.000` bytes).

## 5. Bước kế tiếp & Rủi ro còn mở

- **Bước tiếp theo:** {{NEXT_STEPS}}
- **Rủi ro / Lưu ý môi trường:** {{OPEN_RISKS}}
