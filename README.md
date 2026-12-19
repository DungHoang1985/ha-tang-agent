# ha-tang-antigravity

Bộ công cụ hạ tầng cục bộ cho Antigravity trên Windows 11 (Node.js ESM, không phụ thuộc ngoài). Quy tắc làm việc: xem `AGENTS.md`.

## Kiểm thử

```powershell
node --test tools/continual-learning/stop-gate.test.mjs tools/hostguard/hostguard.test.mjs tools/project-hygiene/check.test.mjs
node tools/project-hygiene/check.mjs --root .
```

GitHub Actions (`.github/workflows/kiem-thu.yml`) chạy đúng hai lệnh trên bằng `windows-latest`, Node 24.22.3, khi đẩy lên `main` và khi mở hoặc cập nhật PR.

## Không chạy trên GitHub (chạy trên máy anh)

| Phần | Lý do |
|---|---|
| `sandbox-eval/tests/*.mjs` | Cần đường dẫn `D:\ANTIGRAVITY\ha-tang-antigravity`, tệp `fastsh-windows-x86_64.exe` và gói `context-mode` không nằm trong repo, cùng `~/.gemini/config/mcp_config.json` thật của máy. |
| `sandbox-eval/phase3-4-refs/**/hostguard_test.go` | Mã tham khảo, không phải bộ kiểm thử của dự án. |
