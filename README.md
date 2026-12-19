# ha-tang-antigravity

Bộ công cụ hạ tầng cục bộ cho Antigravity trên Windows 11 (Node.js ESM, không phụ thuộc ngoài). Quy tắc làm việc: xem `AGENTS.md`.

## Kiểm thử

```powershell
node --test tools/continual-learning/stop-gate.test.mjs tools/hostguard/hostguard.test.mjs tools/project-hygiene/check.test.mjs
node tools/project-hygiene/check.mjs --root .
```

GitHub Actions (`.github/workflows/kiem-thu.yml`) chạy đúng hai lệnh trên bằng `windows-latest`, Node 24.22.3, khi đẩy lên `main` và khi mở hoặc cập nhật PR.

## Không chạy trên GitHub (chạy cục bộ trên máy phát triển)

| Phần | Lý do |
|---|---|
| `sandbox-eval/tests/*.mjs` | Gán cứng đường dẫn `D:\ANTIGRAVITY\ha-tang-antigravity`; cần `fastsh-windows-x86_64.exe` và gói `context-mode` không nằm trong repo; đọc cấu hình thật của máy (`~/.gemini/config/mcp_config.json`, `~/.gemini/config/hooks.json`, `~/.claude/settings.json`, `D:\ADD IN\_luu-cuc-bo\antigravity-nghien-cuu\.agents\hooks.json`, `D:\ANTIGRAVITY\_infra\context-mode-data`); ghi đè `sandbox-eval/results/*.json`. |
| `sandbox-eval/phase3-4-refs/**/hostguard_test.go` | Mã tham khảo, không phải bộ kiểm thử của dự án. |
