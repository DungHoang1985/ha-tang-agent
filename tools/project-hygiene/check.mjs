#!/usr/bin/env node
/**
 * Project Hygiene & Antigravity Rule Cap Static Checker
 * Adapted from ferhatcore/claude-codex-project-os (MIT @ 3f420b6: scripts/check.mjs + scripts/lib.mjs)
 * tailored for Antigravity IDE on Windows 11.
 *
 * Pure Node.js ESM, zero external dependencies, 100% read-only.
 */

import { existsSync, lstatSync, readdirSync, readFileSync, realpathSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

export const DEFAULT_MAX_RULE_LINES = 130;
export const DEFAULT_MAX_RULE_BYTES = 24_000;
export const DEFAULT_MAX_FILE_BYTES = 2_000_000;

const RULE_FILENAMES = new Set(["AGENTS.md", "CLAUDE.md", "GEMINI.md"]);
const SKIP_DIRS = new Set([".git", "node_modules", "sandbox-eval", "coverage"]);
const VALID_HOOK_EVENTS = new Set([
  "enabled",
  "SessionStart",
  "PreToolUse",
  "PostToolUse",
  "PreInvocation",
  "PostInvocation",
  "Stop",
]);
const FLAT_HOOK_EVENTS = new Set(["SessionStart", "PreInvocation", "PostInvocation", "Stop"]);
const GROUPED_HOOK_EVENTS = new Set(["PreToolUse", "PostToolUse"]);

const PLACEHOLDER_RE = /\{\{[A-Z][A-Z0-9_]*\}\}|TODO\((?:[^)\r\n]*)\)|\bFIXME\b|\x3cTBD\x3e|\[FILL_IN\]/;

const HANDOFF_REQUIRED_SECTIONS = [
  { label: "Bối cảnh & Trạng thái", pattern: /^#{1,3}\s+.*(Bối cảnh|Trạng thái|Context|Status)/im },
  { label: "Bằng chứng & Đường dẫn/SHA", pattern: /^#{1,3}\s+.*(Bằng chứng|Đường dẫn|Evidence|Paths|SHA)/im },
  { label: "Quyết định đã chốt / Loại bỏ", pattern: /^#{1,3}\s+.*(Quyết định|Loại bỏ|Decisions|Rejected)/im },
  { label: "Ràng buộc bất biến", pattern: /^#{1,3}\s+.*(Ràng buộc|Invariants|Constraints)/im },
  { label: "Bước kế tiếp & Rủi ro", pattern: /^#{1,3}\s+.*(Bước kế tiếp|Tiếp theo|Rủi ro|Next Steps|Risks)/im },
];

export function countNormalizedLines(text) {
  if (!text) return 0;
  let normalized = text.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  if (normalized.endsWith("\n")) {
    normalized = normalized.slice(0, -1);
  }
  if (normalized.length === 0) return 0;
  return normalized.split("\n").length;
}

function isPlainObject(value) {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function isTemplatePath(relativePosix) {
  const base = path.posix.basename(relativePosix);
  return (
    relativePosix.startsWith("templates/") ||
    relativePosix.includes("/templates/") ||
    /(?:_template|_TEMPLATE)\.md$/.test(base)
  );
}

function isHandoffPath(relativePosix) {
  const base = path.posix.basename(relativePosix);
  if (isTemplatePath(relativePosix)) return false;
  return base === "HANDOFF.md" || /^planning\/handoff\/[^/]+\.md$/.test(relativePosix);
}

function walkFiles(rootDir) {
  const files = [];
  const warnings = [];

  function visit(dir) {
    let entries;
    try {
      entries = readdirSync(dir, { withFileTypes: true }).sort((a, b) =>
        a.name.localeCompare(b.name)
      );
    } catch (err) {
      warnings.push(`${path.relative(rootDir, dir) || "."}: cannot read directory (${err.message})`);
      return;
    }

    for (const entry of entries) {
      if (SKIP_DIRS.has(entry.name)) continue;
      const full = path.join(dir, entry.name);
      const rel = path.relative(rootDir, full).replaceAll("\\", "/");
      if (rel === ".agents/state" || rel.startsWith(".agents/state/")) continue;

      if (entry.isSymbolicLink()) {
        warnings.push(`${rel}: symbolic link skipped`);
        continue;
      }
      if (entry.isDirectory()) {
        visit(full);
      } else if (entry.isFile()) {
        files.push({ full, relative: rel });
      }
    }
  }

  visit(rootDir);
  return { files, warnings };
}

export function validateHooksSchema(parsed, relative) {
  const errors = [];
  const warnings = [];
  if (!isPlainObject(parsed)) {
    errors.push(`${relative}: hooks.json root must be a JSON object`);
    return { errors, warnings };
  }

  for (const [hookName, spec] of Object.entries(parsed)) {
    if (!isPlainObject(spec)) {
      errors.push(`${relative}: hook "${hookName}" must be an object`);
      continue;
    }
    for (const [key, val] of Object.entries(spec)) {
      if (!VALID_HOOK_EVENTS.has(key)) {
        errors.push(`${relative}: hook "${hookName}" has unsupported event/field "${key}"`);
        continue;
      }
      if (key === "enabled") {
        if (typeof val !== "boolean") {
          errors.push(`${relative}: hook "${hookName}.enabled" must be boolean`);
        }
        continue;
      }
      if (!Array.isArray(val)) {
        errors.push(`${relative}: hook "${hookName}.${key}" must be an array`);
        continue;
      }
      if (FLAT_HOOK_EVENTS.has(key)) {
        val.forEach((handler, idx) => {
          validateHandler(handler, `${relative} (${hookName}.${key}[${idx}])`, errors, warnings);
        });
      } else if (GROUPED_HOOK_EVENTS.has(key)) {
        val.forEach((group, gIdx) => {
          if (!isPlainObject(group) || !Array.isArray(group.hooks)) {
            errors.push(`${relative}: ${hookName}.${key}[${gIdx}] must have a "hooks" array`);
            return;
          }
          group.hooks.forEach((handler, hIdx) => {
            validateHandler(handler, `${relative} (${hookName}.${key}[${gIdx}].hooks[${hIdx}])`, errors, warnings);
          });
        });
      }
    }
  }
  return { errors, warnings };
}

function validateHandler(handler, label, errors, warnings) {
  if (!isPlainObject(handler)) {
    errors.push(`${label}: handler must be an object`);
    return;
  }
  if (handler.type !== undefined && handler.type !== "command") {
    errors.push(`${label}: unsupported handler type "${handler.type}" (only "command" supported)`);
  }
  if (typeof handler.command !== "string" || !handler.command.trim()) {
    errors.push(`${label}: handler requires non-empty "command" string`);
    return;
  }
  if (/\b(?:powershell|pwsh)(?:\.exe)?\b/i.test(handler.command)) {
    warnings.push(`${label}: invoking PowerShell in hook may hang on Windows paths containing '&' or non-ASCII`);
  }
}

export function validateHandoffContent(text, relative) {
  const errors = [];
  if (PLACEHOLDER_RE.test(text)) {
    errors.push(`${relative}: handoff document contains unresolved template placeholder`);
  }
  for (const sec of HANDOFF_REQUIRED_SECTIONS) {
    if (!sec.pattern.test(text)) {
      errors.push(`${relative}: handoff missing required section "${sec.label}"`);
    }
  }
  return errors;
}

export function validateProject(
  rootDir,
  {
    maxRuleLines = DEFAULT_MAX_RULE_LINES,
    maxRuleBytes = DEFAULT_MAX_RULE_BYTES,
    maxFileBytes = DEFAULT_MAX_FILE_BYTES,
    denylist = [],
    checkHandoff = null,
    strictSensitive = true,
  } = {}
) {
  const resolvedRoot = realpathSync(path.resolve(rootDir));
  const errors = [];
  const warnings = [];
  const checkedRules = [];

  const { files, warnings: walkWarnings } = walkFiles(resolvedRoot);
  warnings.push(...walkWarnings);

  let markdownCount = 0;
  let jsonCount = 0;

  for (const { full, relative } of files) {
    const base = path.posix.basename(relative);

    // 1. Sensitive / private artifact check
    const isSensitiveFile =
      (/^\.env(?:\.|$)/.test(base) && base !== ".env.example") ||
      /\.(?:pem|key)$/i.test(base) ||
      base === "settings.local.json";
    if (isSensitiveFile) {
      const msg = `${relative}: sensitive/local artifact must not be committed or distributed`;
      if (strictSensitive) errors.push(msg);
      else warnings.push(msg);
    }

    const sizeBytes = lstatSync(full).size;
    if (sizeBytes > maxFileBytes) {
      errors.push(`${relative}: file exceeds ${maxFileBytes} bytes (${sizeBytes} B)`);
      continue;
    }

    const buf = readFileSync(full);
    if (buf.includes(0)) {
      errors.push(`${relative}: unexpected binary/NUL byte content`);
      continue;
    }

    const text = buf.toString("utf8");

    // Denylist check
    if (Array.isArray(denylist) && denylist.length > 0) {
      const lower = text.toLowerCase();
      for (const term of denylist) {
        if (lower.includes(term.toLowerCase())) {
          errors.push(`${relative}: matches denylist identifier`);
          break;
        }
      }
    }

    // 2. JSON validity & Antigravity hooks.json schema
    if (base.endsWith(".json")) {
      jsonCount++;
      try {
        const parsed = JSON.parse(text);
        if (base === "hooks.json" || /(?:^|[-_.])hooks(?:\.example)?\.json$/i.test(base)) {
          const hookCheck = validateHooksSchema(parsed, relative);
          errors.push(...hookCheck.errors);
          warnings.push(...hookCheck.warnings);
        }
      } catch (err) {
        errors.push(`${relative}: invalid JSON (${err.message})`);
      }
    }

    // 3. Unresolved template placeholder check
    if (!isTemplatePath(relative) && PLACEHOLDER_RE.test(text)) {
      errors.push(`${relative}: unresolved template marker or placeholder`);
    }

    // 4. Rule file line & byte caps
    if (base.endsWith(".md")) {
      markdownCount++;
      if (RULE_FILENAMES.has(base)) {
        const lines = countNormalizedLines(text);
        const bytes = Buffer.byteLength(text, "utf8");
        checkedRules.push({ path: relative, lines, bytes });
        if (lines > maxRuleLines) {
          errors.push(`${relative}: rule file has ${lines} lines (cap <= ${maxRuleLines})`);
        }
        if (bytes > maxRuleBytes) {
          errors.push(`${relative}: rule file has ${bytes} bytes (Antigravity cap <= ${maxRuleBytes})`);
        }
      }

      if (isHandoffPath(relative)) {
        errors.push(...validateHandoffContent(text, relative));
      }
    }

    // 5. GitHub Actions full 40-char SHA pinning
    if (/^\.github\/workflows\/[^/]+\.ya?ml$/i.test(relative)) {
      for (const m of text.matchAll(/^\s*(?:-\s*)?uses:\s*([^\s#]+)/gm)) {
        const target = m[1].replace(/^['"]|['"]$/g, "");
        if (!target.startsWith("./") && !target.startsWith("docker://") && !/@[a-f0-9]{40}$/.test(target)) {
          errors.push(`${relative}: GitHub Action "${target}" must be pinned to a full 40-char SHA`);
        }
      }
    }
  }

  // Optional explicit handoff file check (can reside outside root or inside)
  if (checkHandoff) {
    const handoffAbs = path.resolve(checkHandoff);
    if (!existsSync(handoffAbs)) {
      errors.push(`${checkHandoff}: handoff file not found`);
    } else {
      const hText = readFileSync(handoffAbs, "utf8");
      const relLabel = path.relative(resolvedRoot, handoffAbs).replaceAll("\\", "/") || path.basename(handoffAbs);
      errors.push(...validateHandoffContent(hText, relLabel));
    }
  }

  return {
    ok: errors.length === 0,
    root: resolvedRoot,
    filesChecked: files.length,
    markdownFiles: markdownCount,
    jsonFiles: jsonCount,
    rulesChecked: checkedRules,
    errors,
    warnings,
  };
}

function parseCliArgs(argv) {
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    const token = argv[i];
    if (token === "--help" || token === "-h") {
      opts.help = true;
      continue;
    }
    if (token === "--json") {
      opts.json = true;
      continue;
    }
    if (token === "--strict-sensitive") {
      opts.strictSensitive = true;
      continue;
    }
    if (token === "--no-strict-sensitive") {
      opts.strictSensitive = false;
      continue;
    }
    const val = argv[i + 1];
    if (val === undefined || val.startsWith("--")) {
      throw new Error(`Missing value for ${token}`);
    }
    if (token === "--root") opts.root = val;
    else if (token === "--max-rule-lines") opts.maxRuleLines = Number(val);
    else if (token === "--max-rule-bytes") opts.maxRuleBytes = Number(val);
    else if (token === "--denylist") opts.denylistPath = val;
    else if (token === "--check-handoff") opts.checkHandoff = val;
    else throw new Error(`Unknown option: ${token}`);
    i++;
  }
  return opts;
}

export function runCli(argv = process.argv.slice(2)) {
  try {
    const opts = parseCliArgs(argv);
    if (opts.help) {
      console.log(
        "Usage: node check.mjs --root <dir> [--max-rule-lines 130] [--max-rule-bytes 24000] [--denylist <json>] [--check-handoff <path>] [--strict-sensitive] [--json]"
      );
      return 0;
    }
    const rootDir = opts.root ? path.resolve(opts.root) : process.cwd();
    let denylist = [];
    if (opts.denylistPath) {
      const parsed = JSON.parse(readFileSync(path.resolve(opts.denylistPath), "utf8"));
      if (!Array.isArray(parsed) || !parsed.every((v) => typeof v === "string" && v.length >= 3)) {
        throw new Error("Denylist must be a JSON array of strings (length >= 3)");
      }
      denylist = parsed;
    }

    const result = validateProject(rootDir, {
      ...(Number.isFinite(opts.maxRuleLines) ? { maxRuleLines: opts.maxRuleLines } : {}),
      ...(Number.isFinite(opts.maxRuleBytes) ? { maxRuleBytes: opts.maxRuleBytes } : {}),
      ...(opts.strictSensitive !== undefined ? { strictSensitive: opts.strictSensitive } : {}),
      ...(opts.checkHandoff ? { checkHandoff: opts.checkHandoff } : {}),
      denylist,
    });

    if (opts.json) {
      console.log(JSON.stringify(result, null, 2));
    } else {
      for (const w of result.warnings) console.warn(`WARN ${w}`);
      for (const e of result.errors) console.error(`FAIL ${e}`);
      console.log(
        `${result.ok ? "PASS" : "FAIL"}: ${result.filesChecked} files, ${result.markdownFiles} Markdown, ${result.jsonFiles} JSON, ${result.errors.length} error(s), ${result.warnings.length} warning(s).`
      );
    }
    return result.ok ? 0 : 1;
  } catch (err) {
    console.error(`Check CLI error: ${err.message}`);
    return 2;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = runCli();
}
