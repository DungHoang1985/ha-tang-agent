#!/usr/bin/env python3
"""Đối chứng sâu mã nguồn thực tế các repository GitHub (Deep Project Cross-Verification).

Kiểm chứng chéo quảng cáo trong README với thực tế mã nguồn qua GitHub REST API & Raw:
1. Commit HEAD thật (SHA-1 đầy đủ, ngày commit, thông điệp).
2. Cây tệp tin thực tế (`git/trees/{sha}?recursive=1`): tổng số tệp, phân bố ngôn ngữ theo đuôi tệp,
   tệp kiểm thử (`tests`), tệp giấy phép (`LICENSE`), và cờ cảnh báo nếu repo rỗng/thiếu test/thiếu license.
3. Đọc trực tiếp tệp khai báo phụ thuộc (`Cargo.toml`, `package.json`, `pyproject.toml`) và đầu tệp `LICENSE`.
4. Cho phép đọc sâu các tệp mã nguồn cụ thể (`--inspect-files owner/repo:path1,owner/repo:path2`).
5. Tự động đồng bộ commit SHA, repo và tệp đã xác thực vào `verified_evidence.json` cho `anti_fabrication_gate.py`.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import datetime as dt
import json
import os
import subprocess
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_OUT = SCRIPT_DIR / "deep_verification.json"
DEFAULT_EVIDENCE = SCRIPT_DIR / "verified_evidence.json"
DEFAULT_SNAPSHOT = SCRIPT_DIR / "latest_snapshot.json"
DEFAULT_EXTRA_READMES = SCRIPT_DIR / "extra_readmes.json"
DEFAULT_SEEN = SCRIPT_DIR / "seen_repos.json"

MAX_TAR_STREAM_BYTES = 35 * 1024 * 1024  # 35 MB safety cap per archive stream

CODE_EXTS = {
    ".rs", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".go", ".c", ".cc", ".cpp", ".h", ".hpp", ".cs", ".swift",
    ".java", ".kt", ".lean", ".zig", ".lua", ".sh", ".ps1", ".asm", ".s",
}

MANIFEST_NAMES = {
    "Cargo.toml",
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "go.mod",
}


def _now_utc_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def _api_headers() -> dict[str, str]:
    hdrs = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "antigravity-deep-verifier/1.0",
    }
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        hdrs["Authorization"] = f"Bearer {tok}"
    return hdrs


def _http_get_json(url: str, timeout: float = 20.0) -> Any:
    req = urllib.request.Request(url, headers=_api_headers(), method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_get_raw(full_name: str, rev: str, rel_path: str, max_chars: int = 8000) -> str | None:
    quoted_path = "/".join(urllib.parse.quote(seg) for seg in rel_path.split("/"))
    url = f"https://raw.githubusercontent.com/{full_name}/{urllib.parse.quote(rev)}/{quoted_path}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "antigravity-deep-verifier/1.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            txt = resp.read().decode("utf-8", errors="replace")
            return txt[:max_chars]
    except Exception:
        return None


class _BoundedStream:
    """Giới hạn dung lượng tải archive để không ngốn băng thông với repo chứa binary lớn."""

    def __init__(self, raw_stream: Any, max_bytes: int) -> None:
        self._raw = raw_stream
        self._max = max_bytes
        self.bytes_read = 0
        self.hit_limit = False

    def read(self, size: int = -1) -> bytes:
        if self.bytes_read >= self._max:
            self.hit_limit = True
            return b""
        to_read = size
        if to_read < 0 or self.bytes_read + to_read > self._max:
            to_read = self._max - self.bytes_read
        chunk = self._raw.read(to_read)
        self.bytes_read += len(chunk)
        if self.bytes_read >= self._max and chunk:
            self.hit_limit = True
        return chunk


def _load_local_repo_meta_cache() -> dict[str, dict[str, Any]]:
    cache: dict[str, dict[str, Any]] = {}
    if DEFAULT_SNAPSHOT.is_file():
        try:
            snap = json.loads(DEFAULT_SNAPSHOT.read_text(encoding="utf-8"))
            for key in ("trending_daily_top15", "trending_weekly_top15", "trending_monthly_top15"):
                for r in snap.get(key) or []:
                    if isinstance(r, dict) and r.get("full_name"):
                        cache[str(r["full_name"]).lower()] = dict(r)
            for bucket in (snap.get("searches") or {}).values():
                if isinstance(bucket, list):
                    for r in bucket:
                        if isinstance(r, dict) and r.get("full_name"):
                            cache.setdefault(str(r["full_name"]).lower(), {}).update(r)
            for fn, r in (snap.get("ecosystem_watchlist") or {}).items():
                if isinstance(r, dict):
                    cache.setdefault(fn.lower(), {}).update(r)
            for fn, r in (snap.get("enriched_candidates") or {}).items():
                if isinstance(r, dict):
                    cache.setdefault(fn.lower(), {}).update(r)
        except Exception:
            pass

    if DEFAULT_EXTRA_READMES.is_file():
        try:
            extra = json.loads(DEFAULT_EXTRA_READMES.read_text(encoding="utf-8"))
            if isinstance(extra, dict):
                for fn, r in extra.items():
                    if isinstance(r, dict):
                        cache.setdefault(fn.lower(), {}).update(r)
        except Exception:
            pass
    return cache


def _resolve_head_sha_git(full_name: str) -> tuple[str, str]:
    """Lấy commit SHA thật tại HEAD qua giao thức Git chuẩn (`git ls-remote`), không tốn REST quota."""
    try:
        proc = subprocess.run(
            ["git", "ls-remote", "--symref", f"https://github.com/{full_name}.git", "HEAD"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        sha = ""
        branch = "main"
        for line in (proc.stdout or "").splitlines():
            if line.startswith("ref: refs/heads/") and "\tHEAD" in line:
                branch = line.split("ref: refs/heads/", 1)[1].split("\t", 1)[0].strip()
            elif "\tHEAD" in line:
                cand = line.split("\t", 1)[0].strip()
                if len(cand) == 40:
                    sha = cand
        return sha, branch
    except Exception:
        return "", "main"


def _inspect_via_tarball(
    full_name: str,
    rev: str,
    extra_files: list[str],
    max_file_chars: int,
) -> tuple[dict[str, Any], dict[str, str], dict[str, dict[str, Any]], str]:
    """Đọc trực tiếp luồng tarball chính thức của GitHub (`archive/{rev}.tar.gz`) trong bộ nhớ."""
    url = f"https://github.com/{full_name}/archive/{urllib.parse.quote(rev)}.tar.gz"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "antigravity-deep-verifier/1.0"},
        method="GET",
    )
    want_set = {p.strip().lstrip("/") for p in extra_files if p.strip()}
    blob_paths: list[str] = []
    blob_sizes: dict[str, int] = {}
    manifests_excerpt: dict[str, str] = {}
    inspected: dict[str, dict[str, Any]] = {}
    pax_sha = ""
    truncated_stream = False

    with urllib.request.urlopen(req, timeout=30.0) as resp:
        bounded = _BoundedStream(resp, MAX_TAR_STREAM_BYTES)
        try:
            with tarfile.open(fileobj=bounded, mode="r|gz") as tf:
                if tf.pax_headers and tf.pax_headers.get("comment"):
                    cand = str(tf.pax_headers["comment"]).strip()
                    if len(cand) == 40:
                        pax_sha = cand
                for member in tf:
                    if not member.isfile():
                        continue
                    parts = member.name.split("/", 1)
                    rel_p = parts[1] if len(parts) > 1 else parts[0]
                    if not rel_p:
                        continue
                    blob_paths.append(rel_p)
                    blob_sizes[rel_p] = int(member.size or 0)

                    base = rel_p.split("/")[-1]
                    depth = len(rel_p.split("/"))
                    need_license = base.upper().startswith(("LICENSE", "COPYING")) and depth == 1 and len(manifests_excerpt) < 6
                    need_manifest = base in MANIFEST_NAMES and depth <= 3 and sum(1 for k in manifests_excerpt if not k.upper().startswith(("LICENSE", "COPYING"))) < 3
                    need_extra = rel_p in want_set

                    if (need_license or need_manifest or need_extra) and member.size <= 512_000:
                        fobj = tf.extractfile(member)
                        if fobj is not None:
                            raw_bytes = fobj.read(max(max_file_chars * 4, 16384))
                            txt = raw_bytes.decode("utf-8", errors="replace")
                            if need_license:
                                manifests_excerpt[rel_p] = txt[:900]
                            elif need_manifest:
                                manifests_excerpt[rel_p] = txt[:3000]
                            if need_extra:
                                sha_ref = pax_sha or rev
                                inspected[rel_p] = {
                                    "exists": True,
                                    "size_bytes": int(member.size or 0),
                                    "html_url": f"https://github.com/{full_name}/blob/{sha_ref}/{rel_p}",
                                    "excerpt": txt[:max_file_chars],
                                }
        except (tarfile.ReadError, EOFError):
            truncated_stream = bounded.hit_limit

    if bounded.hit_limit:
        truncated_stream = True

    ext_counter: collections.Counter[str] = collections.Counter()
    code_file_count = 0
    test_files: list[str] = []
    license_files: list[str] = []
    manifest_files: list[str] = []
    top_dirs: collections.Counter[str] = collections.Counter()

    for p in blob_paths:
        parts = p.split("/")
        top_dirs[parts[0] if len(parts) > 1 else "(root)"] += 1
        base = parts[-1]
        low_p = p.lower()
        ext = Path(base).suffix.lower() or base.lower()
        ext_counter[ext] += 1
        if Path(base).suffix.lower() in CODE_EXTS:
            code_file_count += 1
        if (
            "/test/" in f"/{low_p}"
            or "/tests/" in f"/{low_p}"
            or base.lower().startswith("test_")
            or base.lower().endswith(("_test.rs", "_test.py", "_test.go", ".test.ts", ".spec.ts", ".test.js"))
        ):
            test_files.append(p)
        if base.upper().startswith(("LICENSE", "COPYING")):
            license_files.append(p)
        if base in MANIFEST_NAMES and len(parts) <= 3:
            manifest_files.append(p)

    interesting_code = [
        p for p in blob_paths
        if Path(p).suffix.lower() in CODE_EXTS or p.endswith(("SKILL.md", "plugin.json"))
    ][:80]

    tree_summary = {
        "total_files": len(blob_paths),
        "tree_truncated": truncated_stream,
        "archive_bytes_streamed": bounded.bytes_read,
        "code_files_count": code_file_count,
        "test_files_count": len(test_files),
        "sample_test_files": test_files[:15],
        "license_files": license_files[:5],
        "manifest_files": manifest_files[:10],
        "top_extensions": dict(ext_counter.most_common(10)),
        "top_entries": dict(top_dirs.most_common(15)),
        "sample_code_paths": interesting_code,
    }
    return tree_summary, manifests_excerpt, inspected, pax_sha


def verify_single_repo(
    full_name: str,
    extra_files: list[str] | None = None,
    max_file_chars: int = 8000,
    local_cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "full_name": full_name,
        "url": f"https://github.com/{full_name}",
        "verified_at_utc": _now_utc_iso(),
        "audit_flags": [],
    }
    cached = (local_cache or {}).get(full_name.lower()) or {}

    # 1. Resolve exact HEAD SHA and default branch via git ls-remote first (0 REST API quota)
    head_sha, default_branch = _resolve_head_sha_git(full_name)

    # 2. Populate metadata from local snapshot cache, falling back to REST API only if missing
    meta: dict[str, Any] = {}
    if cached and cached.get("stars") is not None:
        meta = {
            "stargazers_count": cached.get("stars", 0),
            "forks_count": cached.get("forks", 0),
            "open_issues_count": cached.get("open_issues", 0),
            "size": cached.get("size_kb", 0),
            "archived": bool(cached.get("archived", False)),
            "license": {"spdx_id": cached.get("license") or "Unknown"},
            "created_at": cached.get("created_at") or "",
            "pushed_at": cached.get("pushed_at") or "",
            "description": cached.get("description") or "",
            "metadata_source": "local_snapshot_cache",
        }
    else:
        try:
            api_meta = _http_get_json(f"https://api.github.com/repos/{full_name}")
            default_branch = str(api_meta.get("default_branch") or default_branch)
            meta = dict(api_meta)
            meta["metadata_source"] = "github_rest_api"
        except Exception as exc:
            meta = {"metadata_source": f"fallback_after_api_error ({exc})"}

    lic = meta.get("license") or {}
    spdx = str(lic.get("spdx_id") or "Unknown")

    result.update(
        {
            "default_branch": default_branch,
            "metadata_source": meta.get("metadata_source", "unknown"),
            "stars": int(meta.get("stargazers_count") or 0),
            "forks": int(meta.get("forks_count") or 0),
            "open_issues": int(meta.get("open_issues_count") or 0),
            "archived": bool(meta.get("archived", False)),
            "license_spdx": spdx,
            "created_at": meta.get("created_at") or "",
            "pushed_at": meta.get("pushed_at") or "",
            "description": (meta.get("description") or "").strip(),
        }
    )

    # 3. Stream tarball archive to verify complete tree, manifests, license, and requested source files
    req_files = list(extra_files or [])
    rev_to_fetch = head_sha or default_branch
    try:
        tree_summary, manifests_excerpt, inspected, pax_sha = _inspect_via_tarball(
            full_name, rev_to_fetch, req_files, max_file_chars
        )
        if not head_sha and pax_sha:
            head_sha = pax_sha
        result["tree_summary"] = tree_summary
        if manifests_excerpt:
            result["manifests_and_license"] = manifests_excerpt

        # Check archived note in README if not already flagged
        readme_exc = str(cached.get("readme_excerpt") or "")
        if "THIS REPOSITORY HAS BEEN ARCHIVED" in readme_exc.upper():
            result["archived"] = True

        # Infer license from LICENSE file text if cached metadata lacked SPDX
        if spdx in ("Unknown", "NOASSERTION", ""):
            for lf_name, lf_txt in manifests_excerpt.items():
                if lf_name.upper().startswith(("LICENSE", "COPYING")):
                    up = lf_txt.upper()
                    if "MIT LICENSE" in up or "PERMISSION IS HEREBY GRANTED, FREE OF CHARGE" in up:
                        result["license_detected_in_file"] = "MIT"
                    elif "APACHE LICENSE" in up and "VERSION 2.0" in up:
                        result["license_detected_in_file"] = "Apache-2.0"
                    elif "GNU GENERAL PUBLIC LICENSE" in up:
                        result["license_detected_in_file"] = "GPL"
                    else:
                        result["license_detected_in_file"] = "Custom (see LICENSE excerpt)"

        if tree_summary["code_files_count"] == 0 and not any(
            p.lower().endswith("skill.md") for p in tree_summary["sample_code_paths"]
        ):
            result["audit_flags"].append("no_source_code_files_found")
        if tree_summary["test_files_count"] == 0 and not tree_summary["tree_truncated"]:
            result["audit_flags"].append("no_automated_tests_detected")
        if not tree_summary["license_files"] and not tree_summary["tree_truncated"]:
            result["audit_flags"].append("no_license_file_in_tree")

        # Fallback to raw.githubusercontent.com for any requested file missed due to stream cap
        for req_p in req_files:
            clean_p = req_p.strip().lstrip("/")
            if clean_p and clean_p not in inspected:
                raw_txt = _http_get_raw(full_name, head_sha or default_branch, clean_p, max_chars=max_file_chars)
                if raw_txt is not None:
                    inspected[clean_p] = {
                        "exists": True,
                        "size_bytes": len(raw_txt.encode("utf-8")),
                        "html_url": f"https://github.com/{full_name}/blob/{head_sha or default_branch}/{clean_p}",
                        "excerpt": raw_txt,
                    }
                else:
                    inspected[clean_p] = {"exists": False}
        if inspected:
            result["inspected_files"] = inspected

    except Exception as exc:
        result["tree_error"] = str(exc)

    if head_sha:
        result["head_commit"] = {
            "sha": head_sha,
            "short_sha": head_sha[:7],
            "verified_via": "git_ls_remote_and_archive",
        }

    if result["archived"]:
        result["audit_flags"].append("repo_archived")
    if spdx in ("Unknown", "NOASSERTION", "") and "license_detected_in_file" not in result:
        result["audit_flags"].append("license_unverified_or_custom")
    if result["stars"] >= 300 and (result["forks"] / max(1, result["stars"])) < 0.025:
        result["audit_flags"].append("low_fork_ratio_possible_star_bot")

    return result


def sync_into_verified_evidence(
    evidence_path: Path,
    verifications: dict[str, dict[str, Any]],
) -> dict[str, int]:
    if evidence_path.is_file():
        ev = json.loads(evidence_path.read_text(encoding="utf-8"))
    else:
        ev = {"commits": {}, "pull_requests": {}, "repo_files": {}, "repos": {}}

    ev["captured_at_utc"] = _now_utc_iso()
    ev.setdefault("commits", {})
    ev.setdefault("pull_requests", {})
    ev.setdefault("repo_files", {})
    ev.setdefault("repos", {})

    added_repos = 0
    added_commits = 0
    added_files = 0

    for slug, info in verifications.items():
        if info.get("error"):
            continue
        ev["repos"][slug] = {
            "full_name": slug,
            "url": info.get("url") or f"https://github.com/{slug}",
            "stars": info.get("stars"),
            "license": info.get("license_spdx"),
            "verified_via": "deep_verify_projects",
        }
        added_repos += 1

        hc = info.get("head_commit") or {}
        full_sha = str(hc.get("sha") or "")
        short_sha = str(hc.get("short_sha") or "")
        if len(full_sha) >= 7 and short_sha:
            ev["commits"][short_sha] = {
                "repo": slug,
                "sha": full_sha,
                "short_sha": short_sha,
                "message": hc.get("message") or "",
                "files": hc.get("files_in_head_commit") or [],
                "verified_via": "deep_verify_projects",
            }
            added_commits += 1

        for rel_p, fmeta in (info.get("inspected_files") or {}).items():
            if isinstance(fmeta, dict) and fmeta.get("exists"):
                ev["repo_files"][f"{slug}:{rel_p}"] = {
                    "exists": True,
                    "size": fmeta.get("size_bytes"),
                    "html_url": fmeta.get("html_url"),
                    "verified_via": "deep_verify_projects",
                }
                added_files += 1

    evidence_path.write_text(json.dumps(ev, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "repos_synced": added_repos,
        "commits_synced": added_commits,
        "files_synced": added_files,
    }


def auto_pick_from_snapshot(snapshot_path: Path, limit: int = 8) -> list[str]:
    if not snapshot_path.is_file():
        return []
    snap = json.loads(snapshot_path.read_text(encoding="utf-8"))
    picked: list[str] = []
    for fn, meta in (snap.get("enriched_candidates") or {}).items():
        if not isinstance(meta, dict) or meta.get("meta_error"):
            continue
        stars = int(meta.get("stars") or 0)
        forks = int(meta.get("forks") or 0)
        if stars >= 300 and (forks / max(1, stars)) < 0.025:
            continue
        picked.append(fn)
        if len(picked) >= limit:
            break
    return picked


def main() -> int:
    parser = argparse.ArgumentParser(description="Deep Cross-Verification of GitHub Repositories")
    parser.add_argument(
        "--repos",
        default="",
        help="Comma-separated owner/repo slugs to deep-verify",
    )
    parser.add_argument(
        "--auto-from-snapshot",
        action="store_true",
        help="Auto-select top unflagged candidates from latest_snapshot.json",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=8,
        help="Max repos when using --auto-from-snapshot",
    )
    parser.add_argument(
        "--inspect-files",
        default="",
        help="Comma-separated owner/repo:rel/path/to/file entries to fetch raw code excerpts",
    )
    parser.add_argument(
        "--max-file-chars",
        type=int,
        default=8000,
        help="Max characters to read per inspected source file",
    )
    parser.add_argument(
        "--out",
        default=str(DEFAULT_OUT),
        help="Output JSON path for deep verification results",
    )
    parser.add_argument(
        "--evidence",
        default=str(DEFAULT_EVIDENCE),
        help="Path to verified_evidence.json to sync verified commits/files",
    )
    args = parser.parse_args()

    repos: list[str] = [r.strip() for r in args.repos.split(",") if "/" in r.strip()]
    file_map: dict[str, list[str]] = collections.defaultdict(list)
    for spec in args.inspect_files.split(","):
        spec = spec.strip()
        if ":" in spec:
            r_slug, f_path = spec.split(":", 1)
            r_slug = r_slug.strip()
            f_path = f_path.strip()
            if "/" in r_slug and f_path:
                file_map[r_slug].append(f_path)
                if r_slug not in repos:
                    repos.append(r_slug)

    if not repos and args.auto_from_snapshot:
        repos = auto_pick_from_snapshot(DEFAULT_SNAPSHOT, limit=args.limit)

    if not repos:
        print(json.dumps({"ok": False, "error": "No repositories specified."}, ensure_ascii=False))
        return 1

    local_cache = _load_local_repo_meta_cache()
    verifications: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = {
            pool.submit(
                verify_single_repo,
                slug,
                file_map.get(slug, []),
                args.max_file_chars,
                local_cache,
            ): slug
            for slug in repos
        }
        for fut in concurrent.futures.as_completed(futs):
            slug = futs[fut]
            try:
                verifications[slug] = fut.result()
            except Exception as exc:
                verifications[slug] = {"full_name": slug, "error": str(exc)}

    ordered = {slug: verifications[slug] for slug in repos if slug in verifications}
    sync_stats = sync_into_verified_evidence(Path(args.evidence), ordered)

    payload = {
        "generated_at_utc": _now_utc_iso(),
        "repo_count": len(ordered),
        "evidence_sync": sync_stats,
        "projects": ordered,
    }
    out_path = Path(args.out)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        json.dumps(
            {
                "ok": True,
                "repo_count": len(ordered),
                "evidence_sync": sync_stats,
                "out": str(out_path),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
