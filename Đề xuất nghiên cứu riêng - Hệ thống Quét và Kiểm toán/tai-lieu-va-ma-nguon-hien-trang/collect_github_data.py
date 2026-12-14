#!/usr/bin/env python3
"""Thu thập dữ liệu thực tế từ GitHub Trending (daily/weekly/monthly),
Breakout Repos (24-72h & 7d), các ngách chuyên sâu và trích đoạn README.

Chỉ dùng thư viện chuẩn Python (stdlib), không cần cài gói ngoài, không dùng token cá nhân.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import email.utils
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
API_HEADERS = {
    "User-Agent": "antigravity-github-radar/1.0",
    "Accept": "application/vnd.github+json",
}
HTML_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}

ARTICLE_RE = re.compile(r"<article\b[^>]*class=\"[^\"]*Box-row[^\"]*\"[^>]*>(.*?)</article>", re.S)
H2_HREF_RE = re.compile(r"<h2\b[^>]*>.*?<a\b[^>]*href=\"/([^\"/?#]+/[^\"/?#]+)\"", re.S)
DESC_RE = re.compile(r"<p\b[^>]*class=\"[^\"]*col-9[^\"]*\"[^>]*>(.*?)</p>", re.S)
LANG_RE = re.compile(r"itemprop=\"programmingLanguage\"[^>]*>(.*?)</span>", re.S)
STARGAZERS_RE = re.compile(r"href=\"/[^\"#?]+/stargazers\"[^>]*>(.*?)</a>", re.S)
FORKS_RE = re.compile(r"href=\"/[^\"#?]+/forks\"[^>]*>(.*?)</a>", re.S)
PERIOD_STARS_RE = re.compile(r"([\d,]+)\s+stars\s+(today|this week|this month)", re.I)
TAG_STRIP_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")

BADGE_INDICATOR_RE = re.compile(
    r"(?:shields\.io|trendshift\.io|badge\.svg|/badge/|/badges/|"
    r"github\.com/[^\"')\s]+/actions/workflows/|codecov\.io|coveralls\.io|"
    r"travis-ci|circleci|sonarcloud|snyk\.io|pepy\.tech|star-history|"
    r"buymeacoffee\.com|ko-fi\.com|opencollective\.com|github\.com/sponsors|"
    r"cursor\.com/deeplink|vscode\.dev/redirect|crates\.io/crates|npmjs\.com/package)",
    re.I,
)
_MD_URL_PAT = r"(?:\([^()\s]*\)|[^()\s])+"
MD_LINKED_IMG_RE = re.compile(
    rf"\[!\[[^\]]*\]\(({_MD_URL_PAT})\)\]\(({_MD_URL_PAT})\)"
)
MD_IMG_RE = re.compile(rf"!\[[^\]]*\]\(({_MD_URL_PAT})\)")
HTML_LINKED_MEDIA_RE = re.compile(
    r"<a\b[^>]*>(?:\s*(?:<picture\b[^>]*>[\s\S]*?</picture>|<img\b[^>]*>|<br\s*/?>|&nbsp;))+\s*</a>",
    re.I,
)
HTML_PICTURE_RE = re.compile(r"<picture\b[^>]*>[\s\S]*?</picture>", re.I)
HTML_IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
HEADING_INLINE_TAG_RE = re.compile(r"</?(?:a|span|sup|sub|img|kbd|b|strong|i|em)\b[^>]*>", re.I)
HEADING_MD_LINK_RE = re.compile(rf"\[([^\]]+)\]\({_MD_URL_PAT}\)")


def parse_fence_marker(line: str) -> tuple[str, int, str] | None:
    """Parse a CommonMark fence line (0-3 leading spaces, >=3 ` or ~).

    Returns (fence_char, fence_len, trailing_text) or None.
    """
    clean = line.rstrip("\r\n")
    trimmed = clean.lstrip(" ")
    if len(clean) - len(trimmed) > 3 or not trimmed:
        return None
    first = trimmed[0]
    if first not in ("`", "~"):
        return None
    count = 0
    for ch in trimmed:
        if ch == first:
            count += 1
        else:
            break
    if count < 3:
        return None
    return first, count, trimmed[count:]


class FenceTracker:
    """Track open CommonMark fenced code blocks (` or ~, len >= 3, indent <= 3).

    Clean-room Python stdlib implementation inspired by QwinkleTee/fastsh (MIT).
    """

    def __init__(self, active: tuple[str, int] | None = None) -> None:
        self.active: tuple[str, int] | None = active

    @property
    def is_open(self) -> bool:
        return self.active is not None

    def clone(self) -> FenceTracker:
        return FenceTracker(self.active)

    def feed_line(self, line: str) -> bool:
        """Update fence state for `line`. Return True if `line` is a fence delimiter or inside a fence."""
        marker = parse_fence_marker(line)
        if self.active is not None:
            active_char, active_len = self.active
            if marker is not None:
                ch, length, rest = marker
                if ch == active_char and length >= active_len and rest.strip(" \t") == "":
                    self.active = None
            return True

        if marker is not None:
            ch, length, rest = marker
            # CommonMark §4.5: backtick fence info strings cannot contain backticks
            if ch == "`" and "`" in rest:
                return False
            self.active = (ch, length)
            return True
        return False

    def closing_fence(self) -> str | None:
        if self.active is None:
            return None
        ch, length = self.active
        return ch * length


def parse_atx_heading(line: str, max_level: int = 3) -> tuple[int, str] | None:
    """Parse a CommonMark ATX heading (`#`..`###` by default), returning (level, title) or None."""
    clean = line.rstrip("\r\n")
    trimmed = clean.lstrip(" ")
    if len(clean) - len(trimmed) > 3 or not trimmed.startswith("#"):
        return None
    hashes = 0
    for ch in trimmed:
        if ch == "#":
            hashes += 1
        else:
            break
    if hashes < 1 or hashes > 6 or hashes > max_level:
        return None
    rest = trimmed[hashes:]
    if rest and rest[0] not in (" ", "\t"):
        return None
    rest_stripped = rest.strip(" \t")
    if not rest_stripped or all(c == "#" for c in rest_stripped):
        return None
    title = re.sub(r"[ \t]+#+$", "", rest_stripped)
    title = HEADING_INLINE_TAG_RE.sub("", title)
    title = HEADING_MD_LINK_RE.sub(r"\1", title)
    title = html.unescape(title)
    title = WS_RE.sub(" ", title).strip()
    if not title:
        return None
    return hashes, title


def _strip_html_comments_outside_fences(text: str) -> str:
    """Remove HTML <!-- ... --> comments while leaving fenced code blocks untouched."""
    out_lines: list[str] = []
    tracker = FenceTracker()
    in_comment = False

    for line in text.split("\n"):
        raw_had_comment = False
        if in_comment:
            raw_had_comment = True
            end_idx = line.find("-->")
            if end_idx == -1:
                continue
            in_comment = False
            line = line[end_idx + 3 :]

        if tracker.is_open:
            tracker.feed_line(line)
            out_lines.append(line)
            continue

        # Check if the line opens a code fence before any HTML comment
        marker = parse_fence_marker(line)
        if marker is not None and not (marker[0] == "`" and "`" in marker[2]):
            tracker.feed_line(line)
            out_lines.append(line)
            continue

        while "<!--" in line:
            raw_had_comment = True
            start_idx = line.find("<!--")
            end_idx = line.find("-->", start_idx + 4)
            if end_idx != -1:
                line = line[:start_idx] + line[end_idx + 3 :]
            else:
                line = line[:start_idx]
                in_comment = True
                break

        if raw_had_comment and not line.strip():
            continue
        out_lines.append(line)

    return "\n".join(out_lines)


def _has_prose_text(fragment: str) -> bool:
    """Return True if `fragment` retains alphanumeric prose after removing media/tags/separators."""
    txt = HTML_PICTURE_RE.sub(" ", fragment)
    txt = HTML_LINKED_MEDIA_RE.sub(" ", txt)
    txt = HTML_IMG_RE.sub(" ", txt)
    txt = MD_LINKED_IMG_RE.sub(" ", txt)
    txt = MD_IMG_RE.sub(" ", txt)
    txt = TAG_STRIP_RE.sub(" ", txt)
    txt = html.unescape(txt)
    for ch in txt:
        if ch.isalnum():
            return True
    return False


def _clean_centered_html_inner(inner: str) -> str:
    """Strip pure decorative images/badges from inside an align='center' HTML container."""
    cleaned = HTML_PICTURE_RE.sub("", inner)
    cleaned = HTML_LINKED_MEDIA_RE.sub("", cleaned)
    cleaned = HTML_IMG_RE.sub("", cleaned)
    cleaned = MD_LINKED_IMG_RE.sub("", cleaned)
    cleaned = MD_IMG_RE.sub(
        lambda m: "" if BADGE_INDICATOR_RE.search(m.group(1)) else m.group(0),
        cleaned,
    )
    cleaned = re.sub(r"^(?:\s|&nbsp;|<br\s*/?>)+", "", cleaned, flags=re.I)
    cleaned = re.sub(r"(?:\s|&nbsp;|<br\s*/?>)+$", "", cleaned, flags=re.I)
    return cleaned


def _clean_preamble_decorations(preamble: str) -> str:
    """Strip decorative badge/logo HTML & shield strips in the README preamble while keeping technical prose."""
    s = preamble

    # 1. Remove explicit badge/shield/trendshift/sponsor HTML & Markdown images anywhere in preamble
    s = HTML_LINKED_MEDIA_RE.sub(
        lambda m: "" if BADGE_INDICATOR_RE.search(m.group(0)) else m.group(0),
        s,
    )
    s = HTML_IMG_RE.sub(
        lambda m: "" if BADGE_INDICATOR_RE.search(m.group(0)) else m.group(0),
        s,
    )
    s = MD_LINKED_IMG_RE.sub(
        lambda m: ""
        if (BADGE_INDICATOR_RE.search(m.group(1)) or BADGE_INDICATOR_RE.search(m.group(2)))
        else m.group(0),
        s,
    )
    s = MD_IMG_RE.sub(
        lambda m: "" if BADGE_INDICATOR_RE.search(m.group(1)) else m.group(0),
        s,
    )

    # 2. Clean <p ...> and <h1-6 ...> containers (leaf level)
    def _clean_leaf_tag(match: re.Match[str]) -> str:
        open_tag, inner, close_tag = match.group(1), match.group(2), match.group(3)
        if re.search(r"\balign\s*=\s*[\"']?center[\"']?", open_tag, re.I):
            inner_clean = _clean_centered_html_inner(inner)
            if not _has_prose_text(inner_clean):
                return ""
            return f"{open_tag}{inner_clean}{close_tag}"
        if not _has_prose_text(inner):
            return ""
        return match.group(0)

    s = re.sub(r"(<p\b[^>]*>)((?:(?!</?p\b)[\s\S])*?)(</p>)", _clean_leaf_tag, s, flags=re.I)
    s = re.sub(
        r"(<h([1-6])\b[^>]*>)([\s\S]*?)(</h\2>)",
        lambda m: ""
        if not _has_prose_text(m.group(3))
        else (
            f"{m.group(1)}{_clean_centered_html_inner(m.group(3))}{m.group(4)}"
            if re.search(r"\balign\s*=\s*[\"']?center[\"']?", m.group(1), re.I)
            else m.group(0)
        ),
        s,
        flags=re.I,
    )

    # 3. Clean <div>...</div> innermost-first so nested decorative badge wrappers collapse safely
    leaf_div_re = re.compile(r"(<div\b[^>]*>)((?:(?!</?div\b)[\s\S])*?)(</div>)", re.I)
    for _ in range(8):
        changed = False

        def _clean_div(match: re.Match[str]) -> str:
            nonlocal changed
            open_tag, inner, close_tag = match.group(1), match.group(2), match.group(3)
            if not _has_prose_text(inner):
                changed = True
                return ""
            if re.search(r"\balign\s*=\s*[\"']?center[\"']?", open_tag, re.I):
                inner_clean = _clean_centered_html_inner(inner)
                if not _has_prose_text(inner_clean):
                    changed = True
                    return ""
                if inner_clean != inner.strip():
                    changed = True
                    return f"{open_tag}\n{inner_clean}\n{close_tag}"
            return match.group(0)

        s_next = leaf_div_re.sub(_clean_div, s)
        s = s_next
        if not changed:
            break

    # 4. Remove standalone <picture> logo blocks in preamble that carry no prose
    s = HTML_PICTURE_RE.sub("", s)

    # 5. Drop orphan separator / <br/> / &nbsp; lines left behind after badge removal
    cleaned_lines: list[str] = []
    for line in s.split("\n"):
        probe = re.sub(r"(?:&nbsp;|<br\s*/?>)", "", line, flags=re.I).strip()
        if line.strip() and (not probe or all(ch in "|·•" for ch in probe)):
            cleaned_lines.append("")
        else:
            cleaned_lines.append(line)

    s = "\n".join(cleaned_lines)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip("\n")


def extract_readme_toc(markdown: str, max_level: int = 3) -> list[str]:
    """Single-pass scan over full Markdown to collect ATX headings (`#`..`###`) outside code fences."""
    headings: list[str] = []
    tracker = FenceTracker()
    for line in markdown.split("\n"):
        if tracker.feed_line(line):
            continue
        parsed = parse_atx_heading(line, max_level=max_level)
        if parsed is not None:
            level, title = parsed
            headings.append(f"{'#' * level} {title}")
    return headings


def _format_toc_block(headings: list[str], max_toc_chars: int) -> str:
    """Format `[README_TOC]` compactly, preserving head + end-of-file headings if capped."""
    if not headings or max_toc_chars < 20:
        return ""
    prefix = "[README_TOC] "
    full = prefix + " | ".join(headings)
    if len(full) <= max_toc_chars:
        return full

    budget = max_toc_chars - len(prefix) - len(" | ... | ")
    if budget <= 12:
        return full[:max_toc_chars].rstrip()

    head_budget = int(budget * 0.35)
    tail_budget = budget - head_budget

    head: list[str] = []
    used_head = 0
    for h in headings:
        cost = len(h) + (3 if head else 0)
        if used_head + cost > head_budget:
            break
        head.append(h)
        used_head += cost

    tail_rev: list[str] = []
    used_tail = 0
    stop_idx = len(head)
    for idx in range(len(headings) - 1, stop_idx - 1, -1):
        h = headings[idx]
        cost = len(h) + (3 if tail_rev else 0)
        if used_tail + cost > tail_budget:
            break
        tail_rev.append(h)
        used_tail += cost
    tail = list(reversed(tail_rev))

    if not tail and headings:
        last_h = headings[-1][:budget]
        return f"{prefix}... | {last_h}"
    if not head:
        return f"{prefix}... | {' | '.join(tail)}"
    return f"{prefix}{' | '.join(head)} | ... | {' | '.join(tail)}"


def _truncate_fence_safe(markdown: str, budget: int) -> str:
    """Truncate `markdown` to at most `budget` chars on line/UTF-8 boundaries and close any open fence."""
    if budget <= 0 or not markdown:
        return ""

    if len(markdown) <= budget:
        tracker = FenceTracker()
        for ln in markdown.split("\n"):
            tracker.feed_line(ln)
        close_str = tracker.closing_fence()
        if close_str is None:
            return markdown
        if len(markdown) + 1 + len(close_str) <= budget:
            return f"{markdown}\n{close_str}"

    lines = markdown.split("\n")
    tracker = FenceTracker()
    kept: list[str] = []
    cur_len = 0

    for line in lines:
        sep_cost = 1 if kept else 0
        next_tracker = tracker.clone()
        next_tracker.feed_line(line)
        next_close = next_tracker.closing_fence()
        close_cost = (1 + len(next_close)) if next_close is not None else 0

        if cur_len + sep_cost + len(line) + close_cost <= budget:
            kept.append(line)
            cur_len += sep_cost + len(line)
            tracker = next_tracker
            continue

        # Line does not fit in full. If <75% of budget used and line is not a new fence opener,
        # slice cleanly at word/char boundary while reserving space for any active closing fence.
        marker = parse_fence_marker(line)
        is_fence_opener = (
            not tracker.is_open
            and marker is not None
            and not (marker[0] == "`" and "`" in marker[2])
        )
        cur_close = tracker.closing_fence()
        cur_close_cost = (1 + len(cur_close)) if cur_close is not None else 0
        rem = budget - cur_len - sep_cost - cur_close_cost

        if not is_fence_opener and rem > 16 and cur_len < int(budget * 0.75):
            chunk = line[:rem]
            ws_pos = chunk.rfind(" ")
            if ws_pos >= rem // 2:
                chunk = chunk[:ws_pos]
            chunk = chunk.rstrip()
            if chunk:
                # Guard against a sliced line inside an open fence accidentally becoming a closing fence
                probe_tracker = tracker.clone()
                probe_tracker.feed_line(chunk)
                probe_close = probe_tracker.closing_fence()
                probe_close_cost = (1 + len(probe_close)) if probe_close is not None else 0
                if cur_len + sep_cost + len(chunk) + probe_close_cost <= budget:
                    kept.append(chunk)
                    cur_len += sep_cost + len(chunk)
                    tracker = probe_tracker
        break

    body = "\n".join(kept)
    close_fence = tracker.closing_fence()
    if close_fence is not None:
        body = f"{body}\n{close_fence}" if body else close_fence[:budget]
    return body


def build_smart_readme_excerpt(raw_markdown: str, max_chars: int = 4500) -> str:
    """Build a fence-safe, badge-cleaned README excerpt with a full-document `[README_TOC]` when truncated.

    1. Strip HTML comments outside code fences and collapse decorative badge/logo HTML in the preamble.
    2. Scan the entire document once (ignoring `#` inside code fences) to collect ATX `#`..`###` headings.
    3. Truncate body within `max_chars` via `FenceTracker`, auto-closing any open fenced code block.
    """
    if max_chars <= 0 or not raw_markdown:
        return ""

    normalized = raw_markdown.replace("\r\n", "\n").replace("\r", "\n")

    # Step 1: Strip HTML comments & clean decorative badge/logo clutter in the opening preamble
    no_comments = _strip_html_comments_outside_fences(normalized)
    lines = no_comments.split("\n")
    split_idx = len(lines)
    scan_tracker = FenceTracker()
    for idx, line in enumerate(lines):
        marker = parse_fence_marker(line)
        if not scan_tracker.is_open and marker is not None and not (marker[0] == "`" and "`" in marker[2]):
            split_idx = idx
            break
        parsed_h = parse_atx_heading(line, max_level=6)
        if parsed_h is not None and parsed_h[0] >= 2:
            split_idx = idx
            break
        scan_tracker.feed_line(line)

    preamble = "\n".join(lines[:split_idx])
    rest = "\n".join(lines[split_idx:])
    cleaned_preamble = _clean_preamble_decorations(preamble)
    if cleaned_preamble and rest:
        cleaned = f"{cleaned_preamble}\n\n{rest.lstrip(chr(10))}"
    elif cleaned_preamble:
        cleaned = cleaned_preamble
    else:
        cleaned = rest.lstrip("\n")
    cleaned = cleaned.strip()

    if not cleaned:
        return ""

    # Step 2: Single-pass full-document ATX heading scan (`#` to `###`) for `[README_TOC]`
    headings = extract_readme_toc(cleaned, max_level=3)

    # If the entire cleaned README fits in `max_chars`, no TOC header needed; just ensure fence safety
    if len(cleaned) <= max_chars:
        return _truncate_fence_safe(cleaned, max_chars)

    max_toc_chars = min(max_chars // 2, max(160, int(max_chars * 0.35)))
    toc_block = _format_toc_block(headings, max_toc_chars) if headings else ""

    # Step 3: Fence-safe truncation within remaining character budget
    if toc_block and (len(toc_block) + 2 < max_chars - 20):
        body_budget = max_chars - len(toc_block) - 2
        body = _truncate_fence_safe(cleaned, body_budget)
        return f"{toc_block}\n\n{body}" if body else toc_block[:max_chars]

    return _truncate_fence_safe(cleaned, max_chars)

CURATED_ECOSYSTEM_WATCHLIST: tuple[str, ...] = (
    "tanishqbhattad/rhino-mcp",
    "QuantGeekDev/awesome-ai-archviz",
    "docling-project/docling",
    "wrong-nebula/sculta",
    "weavon/weavon",
    "U-C4N/Autocad-MCP",
)


def clean_text(raw: str) -> str:
    txt = TAG_STRIP_RE.sub(" ", raw or "")
    txt = html.unescape(txt)
    return WS_RE.sub(" ", txt).strip()


def parse_int(raw: str) -> int:
    digits = re.sub(r"[^\d]", "", raw or "")
    return int(digits) if digits else 0


def http_get(url: str, headers: dict[str, str], timeout: float = 20.0) -> tuple[str, dict[str, str]]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        body = resp.read().decode(charset, errors="replace")
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        return body, hdrs


def get_github_server_now() -> dt.datetime:
    try:
        _, hdrs = http_get("https://api.github.com/rate_limit", API_HEADERS, timeout=10.0)
        date_hdr = hdrs.get("date")
        if date_hdr:
            parsed = email.utils.parsedate_to_datetime(date_hdr)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt.timezone.utc)
            return parsed.astimezone(dt.timezone.utc)
    except Exception:
        pass
    return dt.datetime.now(dt.timezone.utc)


def fetch_trending(since: str) -> list[dict[str, Any]]:
    url = f"https://github.com/trending?since={urllib.parse.quote(since)}"
    body, _ = http_get(url, HTML_HEADERS, timeout=25.0)
    items: list[dict[str, Any]] = []
    for rank, match in enumerate(ARTICLE_RE.finditer(body), start=1):
        block = match.group(1)
        m_repo = H2_HREF_RE.search(block)
        if not m_repo:
            continue
        full_name = m_repo.group(1).strip()
        m_desc = DESC_RE.search(block)
        m_lang = LANG_RE.search(block)
        m_stars = STARGAZERS_RE.search(block)
        m_forks = FORKS_RE.search(block)
        m_pstars = PERIOD_STARS_RE.search(clean_text(block))

        items.append(
            {
                "rank": rank,
                "full_name": full_name,
                "url": f"https://github.com/{full_name}",
                "description": clean_text(m_desc.group(1)) if m_desc else "",
                "language": clean_text(m_lang.group(1)) if m_lang else "Unknown",
                "stars": parse_int(clean_text(m_stars.group(1))) if m_stars else 0,
                "forks": parse_int(clean_text(m_forks.group(1))) if m_forks else 0,
                "period_stars": parse_int(m_pstars.group(1)) if m_pstars else 0,
                "period_label": m_pstars.group(2).lower() if m_pstars else since,
            }
        )
    return items


def search_github_repos(query: str, per_page: int = 12, sort: str = "stars") -> list[dict[str, Any]]:
    params = urllib.parse.urlencode(
        {"q": query, "sort": sort, "order": "desc", "per_page": per_page}
    )
    url = f"https://api.github.com/search/repositories?{params}"
    body = ""
    hdrs: dict[str, str] = {}
    for attempt in range(2):
        try:
            body, hdrs = http_get(url, API_HEADERS, timeout=20.0)
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429) and attempt == 0:
                reset_raw = exc.headers.get("x-ratelimit-reset") if exc.headers else None
                try:
                    reset_ts = float(reset_raw) if reset_raw else (time.time() + 15.0)
                except ValueError:
                    reset_ts = time.time() + 15.0
                wait_s = min(45.0, max(5.0, reset_ts - time.time() + 1.0))
                time.sleep(wait_s)
                continue
            raise

    remaining_raw = hdrs.get("x-ratelimit-remaining")
    if remaining_raw is not None:
        try:
            if int(remaining_raw) <= 1:
                reset_ts = float(hdrs.get("x-ratelimit-reset") or (time.time() + 10.0))
                time.sleep(min(20.0, max(3.0, reset_ts - time.time() + 1.0)))
        except ValueError:
            pass

    data = json.loads(body)
    results: list[dict[str, Any]] = []
    for item in data.get("items", []):
        lic = item.get("license") or {}
        results.append(
            {
                "full_name": item.get("full_name", ""),
                "url": item.get("html_url", ""),
                "description": (item.get("description") or "").strip(),
                "language": item.get("language") or "Unknown",
                "stars": int(item.get("stargazers_count") or 0),
                "forks": int(item.get("forks_count") or 0),
                "open_issues": int(item.get("open_issues_count") or 0),
                "created_at": item.get("created_at", ""),
                "pushed_at": item.get("pushed_at", ""),
                "topics": item.get("topics") or [],
                "license": lic.get("spdx_id") or lic.get("name") or "Unknown",
            }
        )
    return results


def fetch_repo_meta_and_readme(full_name: str, max_chars: int = 4500) -> dict[str, Any]:
    info: dict[str, Any] = {"full_name": full_name, "url": f"https://github.com/{full_name}"}
    try:
        body, _ = http_get(f"https://api.github.com/repos/{full_name}", API_HEADERS, timeout=12.0)
        meta = json.loads(body)
        lic = meta.get("license") or {}
        info.update(
            {
                "stars": int(meta.get("stargazers_count") or 0),
                "forks": int(meta.get("forks_count") or 0),
                "language": meta.get("language") or "Unknown",
                "license": lic.get("spdx_id") or lic.get("name") or "Unknown",
                "created_at": meta.get("created_at", ""),
                "pushed_at": meta.get("pushed_at", ""),
                "topics": meta.get("topics") or [],
                "homepage": meta.get("homepage") or "",
                "description": (meta.get("description") or "").strip(),
            }
        )
    except Exception as exc:
        info["meta_error"] = str(exc)

    for candidate in ("README.md", "readme.md", "README.rst"):
        raw_url = f"https://raw.githubusercontent.com/{full_name}/HEAD/{candidate}"
        try:
            readme_text, _ = http_get(raw_url, {"User-Agent": USER_AGENT}, timeout=12.0)
            info["readme_excerpt"] = build_smart_readme_excerpt(readme_text, max_chars=max_chars)
            break
        except Exception:
            continue
    return info


def fetch_ecosystem_watchlist(
    repos: tuple[str, ...] = CURATED_ECOSYSTEM_WATCHLIST,
) -> dict[str, dict[str, Any]]:
    """Theo dõi nhóm repo ngách AEC/Document qua Core REST API (không tốn Search API quota)."""
    out: dict[str, dict[str, Any]] = {}

    def _one(full_name: str) -> dict[str, Any]:
        entry: dict[str, Any] = {"full_name": full_name, "url": f"https://github.com/{full_name}"}
        try:
            body, _ = http_get(f"https://api.github.com/repos/{full_name}", API_HEADERS, timeout=12.0)
            meta = json.loads(body)
            lic = meta.get("license") or {}
            entry.update(
                {
                    "stars": int(meta.get("stargazers_count") or 0),
                    "forks": int(meta.get("forks_count") or 0),
                    "language": meta.get("language") or "Unknown",
                    "license": lic.get("spdx_id") or lic.get("name") or "Unknown",
                    "pushed_at": meta.get("pushed_at", ""),
                    "description": (meta.get("description") or "").strip(),
                }
            )
        except Exception as exc:
            entry["meta_error"] = str(exc)

        try:
            rel_body, _ = http_get(
                f"https://api.github.com/repos/{full_name}/releases/latest",
                API_HEADERS,
                timeout=10.0,
            )
            rel = json.loads(rel_body)
            entry["latest_release"] = rel.get("tag_name") or ""
            entry["latest_release_at"] = rel.get("published_at") or ""
        except Exception:
            pass
        return entry

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(_one, fn): fn for fn in repos}
        for fut in concurrent.futures.as_completed(futs):
            fn = futs[fut]
            try:
                out[fn] = fut.result()
            except Exception as exc:
                out[fn] = {"full_name": fn, "error": str(exc)}
    return out


def compute_velocity(repo: dict[str, Any], server_now: dt.datetime) -> dict[str, Any]:
    created_str = repo.get("created_at", "")
    if created_str:
        try:
            created_dt = dt.datetime.fromisoformat(created_str.replace("Z", "+00:00"))
            age_hours = max(1.0, (server_now - created_dt).total_seconds() / 3600.0)
            age_days = age_hours / 24.0
            repo["age_hours"] = round(age_hours, 1)
            repo["stars_per_day"] = round(repo.get("stars", 0) / max(0.5, age_days), 1)
        except Exception:
            pass
    stars = int(repo.get("stars") or 0)
    forks = int(repo.get("forks") or 0)
    flags: list[str] = []
    if stars >= 300 and (forks / max(1, stars)) < 0.025:
        flags.append("low_fork_ratio_possible_star_bot")
    if flags:
        repo["security_flags"] = flags
    return repo


def load_seen_repos(seen_path: Path) -> dict[str, Any]:
    if not seen_path.exists():
        return {}
    try:
        return json.loads(seen_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect GitHub Trending & Breakout Repositories")
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent / "latest_snapshot.json"),
        help="Output JSON snapshot path",
    )
    parser.add_argument(
        "--seen",
        default=str(Path(__file__).resolve().parent / "seen_repos.json"),
        help="Seen repos JSON ledger path",
    )
    parser.add_argument(
        "--readme-limit",
        type=int,
        default=24,
        help="Max candidate repos to enrich with metadata + README excerpt",
    )
    parser.add_argument(
        "--only-repos",
        default="",
        help="Comma-separated list of owner/repo to fetch metadata + README only",
    )
    args = parser.parse_args()

    if args.only_repos.strip():
        targets = [r.strip() for r in args.only_repos.split(",") if "/" in r.strip()]
        extra: dict[str, dict[str, Any]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            futs_only = {pool.submit(fetch_repo_meta_and_readme, fn, 6000): fn for fn in targets}
            for fut in concurrent.futures.as_completed(futs_only):
                fn = futs_only[fut]
                try:
                    extra[fn] = fut.result()
                except Exception as exc:
                    extra[fn] = {"full_name": fn, "error": str(exc)}
        extra_out = Path(args.out).parent / "extra_readmes.json"
        extra_out.write_text(json.dumps(extra, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"ok": True, "count": len(extra), "out": str(extra_out)}, ensure_ascii=False))
        return 0

    server_now = get_github_server_now()
    d_3d = (server_now - dt.timedelta(days=3)).strftime("%Y-%m-%d")
    d_7d = (server_now - dt.timedelta(days=7)).strftime("%Y-%m-%d")
    d_14d = (server_now - dt.timedelta(days=14)).strftime("%Y-%m-%d")
    d_30d = (server_now - dt.timedelta(days=30)).strftime("%Y-%m-%d")
    d_60d = (server_now - dt.timedelta(days=60)).strftime("%Y-%m-%d")
    d_90d = (server_now - dt.timedelta(days=90)).strftime("%Y-%m-%d")

    seen_data = load_seen_repos(Path(args.seen))
    seen_set = set((seen_data.get("repos") or {}).keys()) if isinstance(seen_data, dict) else set()

    # 1. Lấy song song GitHub Trending daily, weekly, monthly
    trending: dict[str, list[dict[str, Any]]] = {}
    errors: dict[str, str] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futs = {
            pool.submit(fetch_trending, period): period
            for period in ("daily", "weekly", "monthly")
        }
        for fut in concurrent.futures.as_completed(futs):
            period = futs[fut]
            try:
                trending[period] = fut.result()
            except Exception as exc:
                trending[period] = []
                errors[f"trending_{period}"] = str(exc)

    # 2. Truy vấn tuần tự có nhịp nghỉ ngắn trên GitHub Search API (giữ dưới ngưỡng 10 req/phút unauthenticated)
    search_queries = {
        "breakout_72h": (f"created:>={d_3d} stars:>25", 15),
        "breakout_7d": (f"created:>={d_7d} stars:>80", 15),
        "ai_agents_harness_skills": (
            f'"agent skills" OR "multi-agent" OR "claude code" OR mcp created:>={d_14d} stars:>25',
            12,
        ),
        "video_content_automation": (
            f'"video generation" OR remotion OR tts OR "voice cloning" created:>={d_60d} pushed:>={d_14d} stars:>30',
            10,
        ),
        "ocr_and_doc_translation": (
            f'ocr OR "pdf to markdown" OR epub OR "book translation" created:>={d_90d} pushed:>={d_14d} stars:>20',
            12,
        ),
        "cad_bim_3d": (
            f'autocad OR revit OR rhino OR ifc OR brep OR freecad OR cadquery OR blender created:>={d_90d} pushed:>={d_14d} stars:>15',
            12,
        ),
        "arch_and_project_mgmt": (
            f'"software architecture" OR "workflow engine" OR "project management" OR observability created:>={d_30d} stars:>35',
            10,
        ),
    }

    searches: dict[str, list[dict[str, Any]]] = {}
    for key, (q, limit) in search_queries.items():
        try:
            items = search_github_repos(q, per_page=limit)
            searches[key] = [compute_velocity(r, server_now) for r in items]
        except Exception as exc:
            searches[key] = []
            errors[f"search_{key}"] = str(exc)
        time.sleep(2.5)

    # 3. Chọn các ứng viên ưu tiên (chưa nằm trong seen_set trước, sau đó tới top trending/breakout/ngách) để lấy README
    candidates: list[str] = []

    def add_candidates(items: list[dict[str, Any]], take: int, skip_seen: bool = True) -> None:
        count = 0
        for it in items:
            fn = it.get("full_name", "")
            if not fn or fn in candidates:
                continue
            if skip_seen and fn in seen_set:
                continue
            if it.get("security_flags"):
                continue
            candidates.append(fn)
            count += 1
            if count >= take:
                break

    add_candidates(trending.get("weekly", []), 5)
    add_candidates(trending.get("daily", []), 4)
    add_candidates(searches.get("breakout_72h", []), 3)
    add_candidates(searches.get("breakout_7d", []), 3)
    add_candidates(searches.get("ai_agents_harness_skills", []), 2)
    add_candidates(searches.get("video_content_automation", []), 2)
    add_candidates(searches.get("ocr_and_doc_translation", []), 2)
    add_candidates(searches.get("cad_bim_3d", []), 2)
    add_candidates(searches.get("arch_and_project_mgmt", []), 2)
    add_candidates(trending.get("monthly", []), 3)

    candidates = candidates[: args.readme_limit]

    enriched: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs_meta = {
            pool.submit(fetch_repo_meta_and_readme, fn): fn for fn in candidates
        }
        for fut in concurrent.futures.as_completed(futs_meta):
            fn = futs_meta[fut]
            try:
                enriched[fn] = fut.result()
            except Exception as exc:
                enriched[fn] = {"full_name": fn, "error": str(exc)}

    watchlist = fetch_ecosystem_watchlist()

    snapshot = {
        "generated_at_utc": server_now.isoformat(),
        "seen_repos_count": len(seen_set),
        "trending_weekly_top15": trending.get("weekly", [])[:15],
        "trending_monthly_top15": trending.get("monthly", [])[:15],
        "trending_daily_top15": trending.get("daily", [])[:15],
        "searches": searches,
        "ecosystem_watchlist": watchlist,
        "enriched_candidates": enriched,
        "errors": errors,
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "ok": True,
                "python_exe": sys.executable,
                "server_utc": server_now.isoformat(),
                "weekly_count": len(trending.get("weekly", [])),
                "monthly_count": len(trending.get("monthly", [])),
                "daily_count": len(trending.get("daily", [])),
                "search_counts": {k: len(v) for k, v in searches.items()},
                "enriched_count": len(enriched),
                "errors": errors,
                "out": str(out_path),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
