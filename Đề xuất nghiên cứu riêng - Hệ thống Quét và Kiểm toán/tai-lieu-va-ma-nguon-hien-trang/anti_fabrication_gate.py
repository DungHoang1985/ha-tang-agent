#!/usr/bin/env python3
"""Lõi cổng chống bịa và kiểm chứng bằng chứng tất định (Anti-Fabrication Core Gate).

Kiểm tra các báo cáo nghiên cứu và gói bàn giao theo 7 quy tắc tất định (R1-R7),
đối chiếu với sổ phần cứng thật (`machine_facts.json`) và sổ bằng chứng GitHub API
(`verified_evidence.json`), đồng thời hỗ trợ Antigravity Lifecycle `Stop` Hook.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import json
import os
import platform
import re
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = SCRIPT_DIR.parent

MACHINE_FACTS_PATH = SCRIPT_DIR / "machine_facts.json"
VERIFIED_EVIDENCE_PATH = SCRIPT_DIR / "verified_evidence.json"
SNAPSHOT_PATH = SCRIPT_DIR / "latest_snapshot.json"
EXTRA_READMES_PATH = SCRIPT_DIR / "extra_readmes.json"
SEEN_REPOS_PATH = SCRIPT_DIR / "seen_repos.json"

EXEC_CODE_LANGS = {
    "typescript",
    "ts",
    "javascript",
    "js",
    "python",
    "py",
    "csharp",
    "cs",
    "rust",
    "rs",
}

PROVENANCE_BADGES = (
    "[ĐÃ CHẠY KIỂM CHỨNG",
    "[MÃ GỐC TRÍCH TỪ",
    "[PHÁC THẢO CHƯA CHẠY THỬ",
)

GITHUB_META_OWNERS = {
    "features",
    "topics",
    "trending",
    "orgs",
    "users",
    "settings",
    "sponsors",
    "user-attachments",
    "marketplace",
    "collections",
}

GITHUB_PLACEHOLDER_REPOS = {
    "owner/repo",
    "owner1/repo1",
    "owner2/repo2",
}

RETRACTION_KEYWORDS = (
    "đã gỡ",
    "đã rút",
    "thu hồi",
    "đính chính",
    "không còn trong gói",
    "gỡ bỏ",
    "loại bỏ",
)

SEPARATION_KEYWORDS = (
    "đính chính",
    "không nằm trong",
    "không liên quan",
    "tệp riêng",
    "ngoài phạm vi",
    "tách riêng",
    "tách khỏi",
    "khác với",
    "riêng biệt",
    "thu hồi",
)

VRAM_WARNING_KEYWORDS = (
    "không chạy vừa vram",
    "không dùng được trong vram",
    "vượt quá",
    "vượt ngưỡng",
    "thu hồi",
    "không phù hợp",
    "rtx 2050",
    "4 gb vram",
    "4.0 gb vram",
    "4gb vram",
    "loại trừ",
)


@dataclass
class Violation:
    rule: str
    file: str
    line: int
    message: str

    def format_line(self) -> str:
        return f"[{self.rule}] {self.file}:{self.line} — {self.message}"


def _now_utc_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _github_get_json(url: str) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "antigravity-anti-fabrication-gate/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def collect_machine_facts() -> dict[str, Any]:
    gpus: list[dict[str, Any]] = []
    ps_cmd = (
        "Get-CimInstance Win32_VideoController | "
        "Select-Object Name,AdapterRAM,DriverVersion | ConvertTo-Json -Compress"
    )
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        raw = proc.stdout.strip()
        if raw:
            parsed = json.loads(raw)
            items = parsed if isinstance(parsed, list) else [parsed]
            for item in items:
                ram_bytes = int(item.get("AdapterRAM") or 0)
                gpus.append(
                    {
                        "name": str(item.get("Name") or "Unknown"),
                        "adapter_ram_bytes": ram_bytes,
                        "adapter_ram_gb": round(ram_bytes / (1024**3), 2),
                        "driver_version": str(item.get("DriverVersion") or ""),
                    }
                )
    except Exception as exc:
        gpus.append({"name": f"probe_error: {exc}", "adapter_ram_bytes": 0, "adapter_ram_gb": 0.0})

    total_ram_gb = 0.0
    if os.name == "nt":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        mem = MEMORYSTATUSEX()
        mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):  # type: ignore[attr-defined]
            total_ram_gb = round(mem.ullTotalPhys / (1024**3), 2)

    dedicated_vrams = [
        float(g["adapter_ram_gb"])
        for g in gpus
        if "nvidia" in g["name"].lower() or "amd" in g["name"].lower() or "radeon" in g["name"].lower()
    ]
    if not dedicated_vrams:
        dedicated_vrams = [float(g["adapter_ram_gb"]) for g in gpus if float(g["adapter_ram_gb"]) > 0]

    max_vram = max(dedicated_vrams, default=0.0)
    return {
        "captured_at_utc": _now_utc_iso(),
        "os": platform.platform(),
        "machine": platform.machine(),
        "total_system_ram_gb": total_ram_gb,
        "gpus": gpus,
        "max_dedicated_vram_gb": max_vram,
    }


def _known_repos_from_local_caches(script_dir: Path) -> set[str]:
    known: set[str] = set()
    snap_path = script_dir / "latest_snapshot.json"
    if snap_path.is_file():
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        for key in ("trending_daily_top15", "trending_weekly_top15", "trending_monthly_top15"):
            for r in snap.get(key) or []:
                if isinstance(r, dict) and r.get("full_name"):
                    known.add(str(r["full_name"]).lower())
        for bucket in (snap.get("searches") or {}).values():
            if isinstance(bucket, list):
                for r in bucket:
                    if isinstance(r, dict) and r.get("full_name"):
                        known.add(str(r["full_name"]).lower())
        for r in snap.get("enriched_candidates") or []:
            if isinstance(r, dict) and r.get("full_name"):
                known.add(str(r["full_name"]).lower())
        for name in (snap.get("ecosystem_watchlist") or {}).keys():
            known.add(str(name).lower())

    extra_path = script_dir / "extra_readmes.json"
    if extra_path.is_file():
        extra = json.loads(extra_path.read_text(encoding="utf-8"))
        if isinstance(extra, dict):
            for name in extra.keys():
                known.add(str(name).lower())

    seen_path = script_dir / "seen_repos.json"
    if seen_path.is_file():
        seen = json.loads(seen_path.read_text(encoding="utf-8"))
        if isinstance(seen, list):
            for name in seen:
                known.add(str(name).lower())
        elif isinstance(seen, dict):
            for name in seen.get("repos") or seen.keys():
                known.add(str(name).lower())
    return known


def _discover_github_repos_in_workspace(root: Path) -> set[str]:
    found: set[str] = set()
    for p in _iter_target_files(root):
        if p.suffix.lower() not in {".md", ".html"}:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", text):
            owner, repo = m.group(1), m.group(2).rstrip(".,);:\"'`<>")
            if owner.lower() in GITHUB_META_OWNERS:
                continue
            slug = f"{owner}/{repo}"
            if slug.lower() in GITHUB_PLACEHOLDER_REPOS:
                continue
            found.add(slug)
    return found


def collect_verified_evidence(root: Path) -> dict[str, Any]:
    existing: dict[str, Any] = {}
    ev_path = root / "github-trending" / "verified_evidence.json"
    if ev_path.is_file():
        existing = json.loads(ev_path.read_text(encoding="utf-8"))

    evidence: dict[str, Any] = {
        "captured_at_utc": _now_utc_iso(),
        "commits": dict(existing.get("commits") or {}),
        "pull_requests": dict(existing.get("pull_requests") or {}),
        "repo_files": dict(existing.get("repo_files") or {}),
        "repos": dict(existing.get("repos") or {}),
    }

    # 1. Verify docling commits & PRs directly via GitHub API
    for repo, sha in (("docling-project/docling", "a0bd015"), ("docling-project/docling", "63524cc")):
        try:
            data = _github_get_json(f"https://api.github.com/repos/{repo}/commits/{sha}")
            full_sha = str(data.get("sha") or sha)
            evidence["commits"][sha] = {
                "repo": repo,
                "sha": full_sha,
                "short_sha": full_sha[:7],
                "message": str((data.get("commit") or {}).get("message") or "").splitlines()[0],
                "files": [f.get("filename") for f in (data.get("files") or []) if f.get("filename")],
                "verified_via": "github_api",
            }
        except urllib.error.HTTPError as exc:
            print(f"[WARN] GitHub commit {repo}@{sha} HTTP {exc.code}", file=sys.stderr)

    for repo, pr_num in (("docling-project/docling", "5683"), ("docling-project/docling", "5652")):
        try:
            pr_meta = _github_get_json(f"https://api.github.com/repos/{repo}/pulls/{pr_num}")
            pr_files = _github_get_json(f"https://api.github.com/repos/{repo}/pulls/{pr_num}/files?per_page=100")
            evidence["pull_requests"][f"{repo}#{pr_num}"] = {
                "repo": repo,
                "number": int(pr_num),
                "title": str(pr_meta.get("title") or ""),
                "state": str(pr_meta.get("state") or ""),
                "merged_at": pr_meta.get("merged_at"),
                "merge_commit_sha": pr_meta.get("merge_commit_sha"),
                "files_changed": [f.get("filename") for f in pr_files if isinstance(f, dict) and f.get("filename")],
                "verified_via": "github_api",
            }
        except urllib.error.HTTPError as exc:
            print(f"[WARN] GitHub PR {repo}#{pr_num} HTTP {exc.code}", file=sys.stderr)

    for repo, fpath in (
        ("docling-project/docling", "docling/backend/utils/charts.py"),
        ("docling-project/docling", "docling/backend/utils/chartex.py"),
        ("docling-project/docling", "docling/backend/msword_backend.py"),
        ("docling-project/docling", "docling/backend/mspowerpoint_backend.py"),
    ):
        key = f"{repo}:{fpath}"
        try:
            content_meta = _github_get_json(f"https://api.github.com/repos/{repo}/contents/{fpath}")
            evidence["repo_files"][key] = {
                "exists": True,
                "sha": content_meta.get("sha"),
                "size": content_meta.get("size"),
                "html_url": content_meta.get("html_url"),
            }
        except urllib.error.HTTPError as exc:
            print(f"[WARN] GitHub file {key} HTTP {exc.code}", file=sys.stderr)

    # 2. Verify any repo URL cited in 2026 reports that isn't already in local caches
    local_known = _known_repos_from_local_caches(root / "github-trending")
    cited = _discover_github_repos_in_workspace(root)
    for slug in sorted(cited):
        low = slug.lower()
        if low in local_known or low in {k.lower() for k in evidence["repos"]}:
            continue
        try:
            repo_meta = _github_get_json(f"https://api.github.com/repos/{slug}")
            evidence["repos"][str(repo_meta.get("full_name") or slug)] = {
                "full_name": repo_meta.get("full_name") or slug,
                "url": repo_meta.get("html_url") or f"https://github.com/{slug}",
                "stars": repo_meta.get("stargazers_count"),
                "license": (repo_meta.get("license") or {}).get("spdx_id"),
                "verified_via": "github_api",
            }
        except urllib.error.HTTPError as exc:
            print(f"[WARN] GitHub repo {slug} HTTP {exc.code} (NOT added)", file=sys.stderr)

    return evidence


def _iter_target_files(root: Path) -> list[Path]:
    targets: list[Path] = []
    date_re = re.compile(r"20\d\d-\d\d-\d\d")

    for p in root.glob("giao-*.md"):
        m = date_re.search(p.name)
        if m and m.group(0) >= "2026-12-08":
            targets.append(p)

    report_dir = root / "github-trending" / "bao-cao"
    if report_dir.is_dir():
        for p in sorted(report_dir.iterdir()):
            m = date_re.search(p.name)
            if p.is_file() and m and m.group(0) >= "2026-12-08" and p.suffix.lower() in {".md", ".html"}:
                targets.append(p)

    for bdir in sorted(root.glob("goi-ban-giao-*")):
        if not bdir.is_dir():
            continue
        for p in sorted(bdir.rglob("*")):
            if p.is_file() and p.suffix.lower() in {".md", ".html"}:
                targets.append(p)

    return sorted(set(targets))


def _strip_code_fences(text: str) -> str:
    return re.sub(r"```[\s\S]*?```", "", text)


def _split_markdown_sections(text: str) -> list[tuple[int, str, list[tuple[int, str]]]]:
    sections: list[tuple[int, str, list[tuple[int, str]]]] = []
    cur_line = 1
    cur_heading = ""
    cur_body: list[tuple[int, str]] = []
    in_fence = False

    for idx, line in enumerate(text.splitlines(), start=1):
        if line.strip().startswith("```"):
            in_fence = not in_fence
        if not in_fence and re.match(r"^#{1,4}\s+", line):
            if cur_heading or cur_body:
                sections.append((cur_line, cur_heading, cur_body))
            cur_line = idx
            cur_heading = line
            cur_body = []
        else:
            cur_body.append((idx, line))

    if cur_heading or cur_body:
        sections.append((cur_line, cur_heading, cur_body))
    return sections


def _check_r1_repo_existence(
    path: Path, rel: str, text: str, known_repos: set[str]
) -> list[Violation]:
    out: list[Violation] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        for m in re.finditer(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", line):
            owner = m.group(1)
            repo = m.group(2).rstrip(".,);:\"'`<>")
            if owner.lower() in GITHUB_META_OWNERS:
                continue
            slug = f"{owner}/{repo}"
            if slug.lower() in GITHUB_PLACEHOLDER_REPOS:
                continue
            if slug.lower() not in known_repos:
                out.append(
                    Violation(
                        "R1_REPO_EXISTENCE",
                        rel,
                        idx,
                        f"Repository '{slug}' chưa có trong snapshot hoặc verified_evidence.json.",
                    )
                )
    return out


def _check_r2_commit_pr_scope(
    path: Path, rel: str, text: str, evidence: dict[str, Any]
) -> list[Violation]:
    out: list[Violation] = []
    commits: dict[str, Any] = evidence.get("commits") or {}
    prs: dict[str, Any] = evidence.get("pull_requests") or {}
    pr_by_num: dict[str, dict[str, Any]] = {}
    for k, v in prs.items():
        if "#" in k:
            pr_by_num[k.split("#", 1)[1]] = v

    # Check commit SHAs outside code fences
    for idx, line in enumerate(text.splitlines(), start=1):
        for m in re.finditer(r"\bcommit\s+`?([0-9a-f]{7,40})`?", line, re.I):
            sha_ref = m.group(1).lower()
            matched = any(
                k.lower().startswith(sha_ref) or str(v.get("sha", "")).lower().startswith(sha_ref)
                for k, v in commits.items()
            )
            if not matched:
                out.append(
                    Violation(
                        "R2_COMMIT_PR_SCOPE",
                        rel,
                        idx,
                        f"Commit '{sha_ref}' chưa được xác minh trong verified_evidence.json.",
                    )
                )

    is_curated_handoff = (
        path.name.startswith("giao-")
        or "goi-ban-giao-" in path.parts
        or any(p.startswith("goi-ban-giao-") for p in path.parts)
    )

    if is_curated_handoff:
        for head_line, heading, body_lines in _split_markdown_sections(text):
            head_low = heading.lower()
            head_prs = re.findall(r"#(\d{3,5})\b", heading)
            head_files = re.findall(r"([\w./-]+\.(?:py|ts|tsx|js|cs|rs))", heading)

            # Verify all cited PRs in curated handoffs exist in verified_evidence
            for pr_num in head_prs:
                if pr_num not in pr_by_num:
                    out.append(
                        Violation(
                            "R2_COMMIT_PR_SCOPE",
                            rel,
                            head_line,
                            f"PR #{pr_num} ở tiêu đề chưa được xác minh trong verified_evidence.json.",
                        )
                    )
            if head_prs and ("biểu đồ" in head_low or "chart" in head_low):
                for pr_num in head_prs:
                    pr_info = pr_by_num.get(pr_num)
                    if pr_info:
                        files_changed = pr_info.get("files_changed") or []
                        if not any("chart" in f.lower() for f in files_changed):
                            out.append(
                                Violation(
                                    "R2_COMMIT_PR_SCOPE",
                                    rel,
                                    head_line,
                                    f"Tiêu đề về biểu đồ/charts gộp nhầm PR #{pr_num} ({pr_info.get('title')}), vốn không sửa tệp chart nào.",
                                )
                            )

            # Check body lines inside a file-scoped heading (e.g. docling/backend/utils/charts.py)
            target_file = head_files[0] if head_files else ""
            in_retraction_subblock = False
            for b_idx, b_line in body_lines:
                b_low = b_line.lower()
                if any(k in b_low for k in ("đính chính", "ngoài phạm vi", "tách riêng", "không nằm trong")):
                    in_retraction_subblock = True
                elif re.match(r"^\*\*|^###\s+", b_line.strip()):
                    if not any(k in b_low for k in SEPARATION_KEYWORDS):
                        in_retraction_subblock = False

                line_prs = re.findall(r"(?:PR\s*#|`#|\(#)(\d{3,5})\b", b_line, re.I)
                for pr_num in line_prs:
                    if pr_num not in pr_by_num:
                        out.append(
                            Violation(
                                "R2_COMMIT_PR_SCOPE",
                                rel,
                                b_idx,
                                f"PR #{pr_num} chưa được xác minh trong verified_evidence.json.",
                            )
                        )
                        continue
                    if target_file and not in_retraction_subblock and not any(k in b_low for k in SEPARATION_KEYWORDS):
                        files_changed = pr_by_num[pr_num].get("files_changed") or []
                        if not any(f.endswith(target_file) or target_file in f for f in files_changed):
                            out.append(
                                Violation(
                                    "R2_COMMIT_PR_SCOPE",
                                    rel,
                                    b_idx,
                                    f"Dưới mục '{target_file}', viện dẫn PR #{pr_num} mà không ghi tách biệt (PR #{pr_num} chỉ sửa {files_changed}).",
                                )
                            )

                if target_file == "docling/backend/utils/charts.py" and not in_retraction_subblock:
                    if "chartex.py" in b_low and not any(k in b_low for k in SEPARATION_KEYWORDS):
                        out.append(
                            Violation(
                                "R2_COMMIT_PR_SCOPE",
                                rel,
                                b_idx,
                                "Trộn 'chartex.py' vào danh sách quy tắc của 'charts.py' mà không ghi rõ đó là tệp riêng.",
                            )
                        )
    return out


def _check_r3_offline_html_honesty(path: Path, rel: str, text: str) -> list[Violation]:
    if path.suffix.lower() != ".html":
        return []
    out: list[Violation] = []
    patterns = (
        (r'<link[^>]+href=["\']https?://', "Thẻ <link> gọi tài nguyên ngoài qua HTTP/HTTPS (Google Fonts/CDN)."),
        (r'<script[^>]+src=["\']https?://', "Thẻ <script> gọi mã JS ngoài qua HTTP/HTTPS."),
        (r'<img[^>]+src=["\']https?://', "Thẻ <img> tải ảnh ngoài qua HTTP/HTTPS."),
        (r'<iframe[^>]+src=["\']https?://', "Thẻ <iframe> nhúng URL ngoài qua HTTP/HTTPS."),
        (r'@import\s+url\(["\']?https?://', "CSS @import tải font/stylesheet ngoài qua HTTP/HTTPS."),
    )
    for idx, line in enumerate(text.splitlines(), start=1):
        for pat, msg in patterns:
            if re.search(pat, line, re.I):
                out.append(Violation("R3_OFFLINE_HTML_HONESTY", rel, idx, msg))
    return out


def _check_r4_hardware_vram_fit(
    path: Path, rel: str, text: str, machine_facts: dict[str, Any]
) -> list[Violation]:
    out: list[Violation] = []
    max_vram = float(machine_facts.get("max_dedicated_vram_gb") or 4.0)

    blocks: list[tuple[int, str, str]] = []
    if path.suffix.lower() == ".html":
        for m in re.finditer(r"<section\b[^>]*>([\s\S]*?)</section>", text, re.I):
            line_no = text[: m.start()].count("\n") + 1
            blocks.append((line_no, "", m.group(1)))
    else:
        for head_line, heading, body_lines in _split_markdown_sections(text):
            blocks.append((head_line, heading, "\n".join(line for _, line in body_lines)))

    for start_line, heading, body in blocks:
        combined = f"{heading}\n{body}"
        low = combined.lower()
        mentions_local_gpu_pkg = (
            ("strata" in low or "vram" in low or "máy windows" in low or "máy trạm" in low or "máy hiện tại" in low)
            and ("vram" in low or "gib" in low or "strata" in low)
        )
        if not mentions_local_gpu_pkg:
            continue

        # Look for VRAM/pack capacities >= max_vram * 1.1 associated with GPU/VRAM/Strata
        oversized: list[float] = []
        for m in re.finditer(
            r"(?:gpu|vram|compact|balanced|ultra|strata)[^.\n]{0,40}?(\d+(?:[.,]\d+)?)\s*(?:gib|gb)",
            low,
        ):
            val = float(m.group(1).replace(",", "."))
            if val > max_vram + 0.5:
                oversized.append(val)
        for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(?:gib|gb)\s*(?:vram|—\s*gpu|cho\s*gpu)", low):
            val = float(m.group(1).replace(",", "."))
            if val > max_vram + 0.5:
                oversized.append(val)

        if oversized and not any(w in low for w in VRAM_WARNING_KEYWORDS):
            out.append(
                Violation(
                    "R4_HARDWARE_VRAM_FIT",
                    rel,
                    start_line,
                    f"Đề cập gói GPU/VRAM ({max(oversized)} GB) vượt mức phần cứng thực tế ({max_vram} GB VRAM) nhưng thiếu cảnh báo giới hạn RTX 2050.",
                )
            )
    return out


def _check_r5_code_provenance_badge(path: Path, rel: str, text: str) -> list[Violation]:
    is_curated = (
        path.name.startswith("giao-")
        or any(p.startswith("goi-ban-giao-") for p in path.parts)
    )
    if not is_curated or path.suffix.lower() != ".md":
        return []

    out: list[Violation] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^\s*```([A-Za-z0-9_+-]+)\s*$", lines[i])
        if m:
            lang = m.group(1).lower()
            start_idx = i
            j = i + 1
            while j < len(lines) and not re.match(r"^\s*```\s*$", lines[j]):
                j += 1
            code_len = j - (start_idx + 1)
            if lang in EXEC_CODE_LANGS and code_len >= 6:
                window = lines[max(0, start_idx - 5) : start_idx] + lines[start_idx + 1 : min(j, start_idx + 3)]
                window_text = "\n".join(window).upper()
                if not any(badge in window_text for badge in PROVENANCE_BADGES):
                    out.append(
                        Violation(
                            "R5_CODE_PROVENANCE_BADGE",
                            rel,
                            start_idx + 1,
                            f"Khối mã '{lang}' dài {code_len} dòng thiếu nhãn nguồn gốc ([ĐÃ CHẠY KIỂM CHỨNG] / [MÃ GỐC TRÍCH TỪ] / [PHÁC THẢO CHƯA CHẠY THỬ]).",
                        )
                    )
            i = j + 1
        else:
            i += 1
    return out


def _check_r6_source_vs_proposal_separation(path: Path, rel: str, text: str) -> list[Violation]:
    if path.suffix.lower() != ".md":
        return []
    out: list[Violation] = []
    for head_line, heading, body_lines in _split_markdown_sections(text):
        combined = f"{heading}\n" + "\n".join(line for _, line in body_lines)
        low = combined.lower()
        if "icm-architect" in low and "01_dau_vao" in low:
            if not any(
                k in low
                for k in (
                    "ví dụ tự đặt",
                    "không có trong readme",
                    "tự diễn giải",
                    "minh họa do antigravity",
                    "thu hồi",
                )
            ):
                out.append(
                    Violation(
                        "R6_SOURCE_VS_PROPOSAL_SEPARATION",
                        rel,
                        head_line,
                        "Đặt cây thư mục tự nghĩ '01_dau_vao/...' cạnh 'icm-architect' mà chưa ghi rõ không có trong README gốc.",
                    )
                )

    if path.name.startswith("giao-du-an-autocad-mcp-"):
        for head_line, heading, body_lines in _split_markdown_sections(text):
            if re.match(r"^###\s+2\.\d+\b", heading.strip()):
                body_text = "\n".join(line for _, line in body_lines)
                if "[Thực tế trong mã nguồn gốc" not in body_text or "[Phương án tự thiết kế đề xuất" not in body_text:
                    out.append(
                        Violation(
                            "R6_SOURCE_VS_PROPOSAL_SEPARATION",
                            rel,
                            head_line,
                            "Tiểu mục trong báo cáo AUTOCAD-MCP thiếu cặp nhãn tách bạch '[Thực tế trong mã nguồn gốc...]' và '[Phương án tự thiết kế đề xuất...]'.",
                        )
                    )
    return out


def _check_r7_bundle_and_boundary_integrity(root: Path) -> list[Violation]:
    out: list[Violation] = []
    for bdir in sorted(root.glob("goi-ban-giao-*")):
        if not bdir.is_dir():
            continue
        bname = bdir.name
        is_claude_bundle = "claude" in bname.lower()

        # 1. Check banned AutoCAD standalone files inside Claude bundle
        actual_rel_files: set[str] = set()
        for f in bdir.rglob("*"):
            if f.is_file():
                rel_posix = f.relative_to(bdir).as_posix()
                actual_rel_files.add(rel_posix)
                if is_claude_bundle and "NGHIEN_CUU_AUTOCAD_MCP" in f.name.upper():
                    out.append(
                        Violation(
                            "R7_BUNDLE_AND_BOUNDARY_INTEGRITY",
                            f"{bname}/{rel_posix}",
                            1,
                            "Gói bàn giao cho Claude Desktop vẫn chứa báo cáo riêng của AUTOCAD-MCP (nhiễu chéo dự án).",
                        )
                    )

        # 2. Check dangling 0X_... references in bundle .md files
        for md_file in sorted(bdir.glob("*.md")):
            rel = f"{bname}/{md_file.name}"
            for idx, line in enumerate(md_file.read_text(encoding="utf-8").splitlines(), start=1):
                low = line.lower()
                if any(k in low for k in RETRACTION_KEYWORDS):
                    continue
                for m in re.finditer(r"\b(0[0-9]_[A-Za-z0-9_.-]+\.(?:md|html|pdf|py))\b", line):
                    ref_name = m.group(1)
                    if ref_name not in actual_rel_files and not any(
                        p.endswith("/" + ref_name) for p in actual_rel_files
                    ):
                        out.append(
                            Violation(
                                "R7_BUNDLE_AND_BOUNDARY_INTEGRITY",
                                rel,
                                idx,
                                f"Tham chiếu tới tệp '{ref_name}' nhưng tệp không tồn tại trong thư mục '{bname}/'.",
                            )
                        )

        # 3. Check companion zip exists, passes CRC check, and matches folder contents exactly
        zip_path = root / f"{bname}.zip"
        if not zip_path.is_file():
            out.append(
                Violation(
                    "R7_BUNDLE_AND_BOUNDARY_INTEGRITY",
                    zip_path.name,
                    1,
                    f"Thiếu tệp nén '{zip_path.name}' tương ứng với thư mục '{bname}/'.",
                )
            )
            continue
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                bad = zf.testzip()
                if bad is not None:
                    out.append(
                        Violation(
                            "R7_BUNDLE_AND_BOUNDARY_INTEGRITY",
                            zip_path.name,
                            1,
                            f"Tệp nén hỏng tại phần tử '{bad}'.",
                        )
                    )
                zip_entries = {
                    n.rstrip("/")
                    for n in zf.namelist()
                    if n and not n.endswith("/")
                }
                expected_entries = {f"{bname}/{rel_p}" for rel_p in actual_rel_files}
                if zip_entries != expected_entries:
                    missing = sorted(expected_entries - zip_entries)
                    extra = sorted(zip_entries - expected_entries)
                    out.append(
                        Violation(
                            "R7_BUNDLE_AND_BOUNDARY_INTEGRITY",
                            zip_path.name,
                            1,
                            f"Nội dung .zip lệch so với thư mục '{bname}/' (thiếu={missing}, thừa={extra}).",
                        )
                    )
        except zipfile.BadZipFile as exc:
            out.append(
                Violation(
                    "R7_BUNDLE_AND_BOUNDARY_INTEGRITY",
                    zip_path.name,
                    1,
                    f"Không đọc được .zip: {exc}",
                )
            )
    return out


def audit_workspace(root: Path) -> list[Violation]:
    script_dir = root / "github-trending"
    mf_path = script_dir / "machine_facts.json"
    ev_path = script_dir / "verified_evidence.json"

    violations: list[Violation] = []
    if not mf_path.is_file():
        violations.append(
            Violation("R4_HARDWARE_VRAM_FIT", "github-trending/machine_facts.json", 1, "Thiếu sổ phần cứng machine_facts.json.")
        )
        machine_facts: dict[str, Any] = {"max_dedicated_vram_gb": 4.0}
    else:
        machine_facts = json.loads(mf_path.read_text(encoding="utf-8"))

    if not ev_path.is_file():
        violations.append(
            Violation("R2_COMMIT_PR_SCOPE", "github-trending/verified_evidence.json", 1, "Thiếu sổ bằng chứng verified_evidence.json.")
        )
        evidence: dict[str, Any] = {"commits": {}, "pull_requests": {}, "repo_files": {}, "repos": {}}
    else:
        evidence = json.loads(ev_path.read_text(encoding="utf-8"))

    known_repos = _known_repos_from_local_caches(script_dir)
    for k in (evidence.get("repos") or {}).keys():
        known_repos.add(str(k).lower())

    for target in _iter_target_files(root):
        rel = target.relative_to(root).as_posix()
        text = target.read_text(encoding="utf-8", errors="ignore")
        violations.extend(_check_r1_repo_existence(target, rel, text, known_repos))
        if target.suffix.lower() == ".md":
            violations.extend(_check_r2_commit_pr_scope(target, rel, text, evidence))
            violations.extend(_check_r5_code_provenance_badge(target, rel, text))
            violations.extend(_check_r6_source_vs_proposal_separation(target, rel, text))
        violations.extend(_check_r3_offline_html_honesty(target, rel, text))
        violations.extend(_check_r4_hardware_vram_fit(target, rel, text, machine_facts))

    violations.extend(_check_r7_bundle_and_boundary_integrity(root))
    return violations


def run_stop_hook(root: Path, stdin_text: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    raw = sys.stdin.read() if stdin_text is None else stdin_text
    if raw.strip():
        try:
            payload = json.loads(raw)
        except Exception:
            return {"decision": "allow"}

    if payload.get("continuationActive") is True:
        return {"decision": "allow"}

    term_reason = str(payload.get("terminationReason") or "NO_TOOL_CALL")
    if term_reason != "NO_TOOL_CALL":
        return {"decision": "allow"}

    ws_paths = payload.get("workspacePaths") or []
    target_root = root
    if isinstance(ws_paths, list) and ws_paths:
        cand = Path(str(ws_paths[0]))
        if (cand / "github-trending").is_dir():
            target_root = cand

    violations = audit_workspace(target_root)
    if not violations:
        return {"decision": "allow"}

    summary_lines = [v.format_line() for v in violations[:15]]
    extra = f"\n... và còn {len(violations) - 15} vi phạm khác." if len(violations) > 15 else ""
    return {
        "decision": "continue",
        "reason": (
            "[CỔNG CHỐNG BỊA LÕI HỆ THỐNG CHẶN DỪNG LƯỢT]\n"
            f"Phát hiện {len(violations)} vi phạm bằng chứng bắt buộc sửa ngay trước khi báo cáo:\n"
            + "\n".join(f"- {ln}" for ln in summary_lines)
            + extra
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Anti-Fabrication Core Gate & Antigravity Stop Hook")
    parser.add_argument("--root", default=str(WORKSPACE_ROOT), help="Workspace root directory")
    parser.add_argument("--init-ledgers", action="store_true", help="Collect live hardware + GitHub API evidence")
    parser.add_argument("--hook-stop", action="store_true", help="Run as Antigravity Lifecycle Stop hook")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()

    root = Path(args.root).resolve()

    if args.hook_stop:
        decision = run_stop_hook(root)
        print(json.dumps(decision, ensure_ascii=False))
        return 0

    if args.init_ledgers:
        mf = collect_machine_facts()
        (root / "github-trending" / "machine_facts.json").write_text(
            json.dumps(mf, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        ev = collect_verified_evidence(root)
        (root / "github-trending" / "verified_evidence.json").write_text(
            json.dumps(ev, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "ok": True,
                    "max_dedicated_vram_gb": mf.get("max_dedicated_vram_gb"),
                    "commits_verified": len(ev.get("commits") or {}),
                    "prs_verified": len(ev.get("pull_requests") or {}),
                    "repo_files_verified": len(ev.get("repo_files") or {}),
                    "extra_repos_verified": len(ev.get("repos") or {}),
                },
                ensure_ascii=False,
            )
        )
        return 0

    violations = audit_workspace(root)
    if args.json:
        print(
            json.dumps(
                {
                    "ok": len(violations) == 0,
                    "violation_count": len(violations),
                    "violations": [asdict(v) for v in violations],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        if not violations:
            print("PASS (0 violations)")
        else:
            print(f"FAIL ({len(violations)} violations):")
            for v in violations:
                print(" -", v.format_line())
    return 0 if not violations else 1


if __name__ == "__main__":
    raise SystemExit(main())
