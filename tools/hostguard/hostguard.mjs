#!/usr/bin/env node
/**
 * Hostguard (Antigravity IDE / Windows 11)
 * Adapted from Asymptote-Labs/agent-beacon (MIT @ f5eab93: beacon-sandbox/hostguard/hostguard.go).
 * Pure Node.js ESM, zero external dependencies, read-only integrity fingerprinting.
 */

import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { lstatSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

export const WATCH_MODES = Object.freeze({
  FULL: "watchFull",
  EXISTENCE: "watchExistence",
  BEACON_ENTRIES: "watchBeaconEntries",
  ENTRIES: "watchEntries",
});

export function resolveHomeDir(env = process.env) {
  return env.USERPROFILE || env.HOME || os.homedir();
}

export function defaultAntigravityManifest(env = process.env) {
  const home = resolveHomeDir(env);
  const geminiConfig = path.join(home, ".gemini", "config");
  const geminiBrain = path.join(home, ".gemini", "antigravity", "brain");

  return {
    version: 1,
    scope: "antigravity-ide-only",
    serviceKeywords: ["beacon", "antigravity"],
    entries: [
      { path: path.join(geminiConfig, "mcp_config.json"), mode: WATCH_MODES.FULL },
      { path: path.join(geminiConfig, "hooks.json"), mode: WATCH_MODES.FULL },
      { path: path.join(geminiConfig, "config.json"), mode: WATCH_MODES.FULL },
      { path: path.join(geminiConfig, "rules", "user_system_preferences.md"), mode: WATCH_MODES.FULL },
      {
        path: "D:\\ADD IN\\_luu-cuc-bo\\antigravity-nghien-cuu\\.agents\\hooks.json",
        mode: WATCH_MODES.FULL,
      },
      { path: path.join(geminiConfig, "plugins"), mode: WATCH_MODES.ENTRIES, keywords: ["*"] },
      { path: path.join(geminiConfig, "rules"), mode: WATCH_MODES.ENTRIES, keywords: ["*"] },
      { path: path.join(geminiConfig, "skills"), mode: WATCH_MODES.ENTRIES, keywords: ["*"] },
      { path: geminiBrain, mode: WATCH_MODES.EXISTENCE },
    ],
  };
}

function entryTypeOf(stat) {
  if (stat.isSymbolicLink()) return "symlink";
  if (stat.isDirectory()) return "dir";
  if (stat.isFile()) return "file";
  return "other";
}

function modeOctal(stat) {
  return (stat.mode & 0o7777).toString(8).padStart(4, "0");
}

function normalizeKeywords(entry) {
  if (Array.isArray(entry.keywords) && entry.keywords.length > 0) {
    return entry.keywords.map((k) => String(k).toLowerCase());
  }
  if (entry.mode === WATCH_MODES.BEACON_ENTRIES) {
    return ["beacon"];
  }
  return ["*"];
}

export function digestEntry(entry) {
  const targetPath = entry.path;
  const mode = entry.mode || WATCH_MODES.FULL;
  if (!Object.values(WATCH_MODES).includes(mode)) {
    throw new Error(`Unsupported watchMode "${mode}" for path: ${targetPath}`);
  }

  let stat;
  try {
    stat = lstatSync(targetPath);
  } catch (err) {
    if (err && err.code === "ENOENT") {
      return "absent";
    }
    return `stat-error:${err?.code || err?.message || String(err)}`;
  }

  const perm = modeOctal(stat);
  const type = entryTypeOf(stat);

  if (mode === WATCH_MODES.EXISTENCE) {
    return `present:type=${type};mode=${perm}`;
  }

  if (mode === WATCH_MODES.BEACON_ENTRIES || mode === WATCH_MODES.ENTRIES) {
    if (!stat.isDirectory()) {
      return `unexpected-${type}`;
    }
    let dirents;
    try {
      dirents = readdirSync(targetPath, { withFileTypes: true });
    } catch (err) {
      return `readdir-error:${err?.code || err?.message || String(err)}`;
    }
    const keywords = normalizeKeywords(entry);
    const matchAll = keywords.includes("*");
    const names = [];
    for (const d of dirents) {
      const lower = d.name.toLowerCase();
      if (matchAll || keywords.some((kw) => lower.includes(kw))) {
        names.push(d.name);
      }
    }
    names.sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
    return `entries:${names.join(",")}`;
  }

  // watchFull
  if (stat.isDirectory()) {
    return "unexpected-dir";
  }
  if (stat.isSymbolicLink()) {
    return `unexpected-symlink`;
  }
  let buf;
  try {
    buf = readFileSync(targetPath);
  } catch (err) {
    return `read-error:${err?.code || err?.message || String(err)}`;
  }
  const h = createHash("sha256");
  h.update(`mode=${perm};`);
  h.update(buf);
  return `sha256:${h.digest("hex")}`;
}

export function parseScServiceOutput(stdout, keywords = ["beacon", "antigravity"]) {
  const lowerKeywords = keywords.map((k) => k.toLowerCase());
  const matchAll = lowerKeywords.includes("*");
  const services = new Set();
  const lines = String(stdout || "").split(/\r?\n/);

  let currentServiceName = null;
  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith("SERVICE_NAME:")) {
      currentServiceName = trimmed.slice("SERVICE_NAME:".length).trim();
      if (currentServiceName && (matchAll || lowerKeywords.some((kw) => currentServiceName.toLowerCase().includes(kw)))) {
        services.add(currentServiceName);
      }
    } else if (trimmed.startsWith("DISPLAY_NAME:") && currentServiceName) {
      const displayName = trimmed.slice("DISPLAY_NAME:".length).trim();
      if (matchAll || lowerKeywords.some((kw) => displayName.toLowerCase().includes(kw))) {
        services.add(currentServiceName);
      }
    }
  }
  return [...services].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
}

export function probeWindowsServices({
  keywords = ["beacon", "antigravity"],
  timeoutMs = 3000,
  runner = spawnSync,
  platform = process.platform,
} = {}) {
  if (platform !== "win32") {
    return {
      available: false,
      services: null,
      reason: `unsupported_platform:${platform}`,
    };
  }
  try {
    const res = runner("sc.exe", ["query", "type=", "service", "state=", "all"], {
      timeout: timeoutMs,
      windowsHide: true,
      encoding: "utf8",
      maxBuffer: 16 * 1024 * 1024,
    });
    if (res.error || res.status !== 0) {
      return {
        available: false,
        services: null,
        reason: res.error ? res.error.message : `exit_${res.status}`,
      };
    }
    return {
      available: true,
      services: parseScServiceOutput(res.stdout, keywords),
    };
  } catch (err) {
    return {
      available: false,
      services: null,
      reason: err?.message || String(err),
    };
  }
}

export function takeSnapshot(manifest = defaultAntigravityManifest(), { probeServices = false, serviceRunner } = {}) {
  const entries = Array.isArray(manifest?.entries) ? manifest.entries : [];
  const paths = {};
  const modes = {};
  const entryDefs = [];

  for (const rawEntry of entries) {
    const entry = {
      path: rawEntry.path,
      mode: rawEntry.mode || WATCH_MODES.FULL,
      ...(rawEntry.keywords ? { keywords: rawEntry.keywords } : {}),
    };
    paths[entry.path] = digestEntry(entry);
    modes[entry.path] = entry.mode;
    entryDefs.push(entry);
  }

  let serviceProbe = {
    available: false,
    services: null,
    reason: "probe_not_requested",
  };
  if (probeServices || manifest?.probeServices === true) {
    serviceProbe = probeWindowsServices({
      keywords: manifest?.serviceKeywords || ["beacon", "antigravity"],
      ...(serviceRunner ? { runner: serviceRunner } : {}),
    });
  }

  return {
    schemaVersion: 1,
    capturedAtUtc: new Date().toISOString(),
    platform: process.platform,
    scope: manifest?.scope || "custom",
    entries: entryDefs,
    paths,
    modes,
    servicesAvailable: serviceProbe.available,
    services: serviceProbe.services,
    ...(serviceProbe.reason ? { servicesReason: serviceProbe.reason } : {}),
  };
}

function summarizeDigest(value) {
  if (value === undefined) return "not-snapshotted";
  if (typeof value !== "string") return String(value);
  if (value.startsWith("sha256:")) {
    return `sha256:${value.slice(7, 19)}...`;
  }
  return value;
}

export function compareSnapshots(before, after) {
  const allKeys = new Set([
    ...Object.keys(before?.paths || {}),
    ...Object.keys(after?.paths || {}),
  ]);
  const sortedKeys = [...allKeys].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));

  const changed = [];
  const unchanged = [];

  for (const p of sortedKeys) {
    const bVal = before?.paths?.[p];
    const aVal = after?.paths?.[p];
    if (bVal !== undefined && bVal === aVal) {
      unchanged.push({ path: p, mode: after?.modes?.[p] || before?.modes?.[p] || null, digest: aVal });
    } else {
      changed.push({
        path: p,
        mode: after?.modes?.[p] || before?.modes?.[p] || null,
        before: bVal ?? "not-snapshotted",
        after: aVal ?? "not-snapshotted",
        summary: `${summarizeDigest(bVal)} -> ${summarizeDigest(aVal)}`,
      });
    }
  }

  const servicesBothAvailable = Boolean(before?.servicesAvailable) && Boolean(after?.servicesAvailable);
  let newServices = [];
  let goneServices = [];
  let servicesComparison = "inconclusive";

  if (servicesBothAvailable) {
    const bSet = new Set(Array.isArray(before.services) ? before.services : []);
    const aSet = new Set(Array.isArray(after.services) ? after.services : []);
    newServices = [...aSet].filter((s) => !bSet.has(s)).sort();
    goneServices = [...bSet].filter((s) => !aSet.has(s)).sort();
    servicesComparison = newServices.length === 0 && goneServices.length === 0 ? "unchanged" : "changed";
  }

  const allUnchanged = changed.length === 0 && newServices.length === 0 && goneServices.length === 0;
  let statusDescription;
  if (!allUnchanged) {
    statusDescription = "drift_detected";
  } else if (servicesBothAvailable) {
    statusDescription = "host_state_unchanged";
  } else {
    statusDescription = "files_unchanged_services_unverified";
  }

  return {
    allUnchanged,
    statusDescription,
    servicesComparison,
    servicesVerified: servicesBothAvailable,
    changed,
    unchangedCount: unchanged.length,
    newServices,
    goneServices,
  };
}

function parseCliArgs(argv) {
  const positionals = [];
  const flags = {};
  for (let i = 0; i < argv.length; i++) {
    const token = argv[i];
    if (!token.startsWith("--")) {
      positionals.push(token);
      continue;
    }
    if (token === "--help" || token === "-h" || token === "--json" || token === "--probe-services") {
      flags[token] = true;
      continue;
    }
    const next = argv[i + 1];
    if (next === undefined || next.startsWith("--")) {
      throw new Error(`Missing value for option ${token}`);
    }
    flags[token] = next;
    i++;
  }
  return { command: positionals[0] || "", flags };
}

function loadJsonFile(filePath, label) {
  try {
    return JSON.parse(readFileSync(filePath, "utf8"));
  } catch (err) {
    throw new Error(`Cannot read ${label} (${filePath}): ${err.message}`);
  }
}

export function runCli(argv = process.argv.slice(2)) {
  try {
    const { command, flags } = parseCliArgs(argv);
    if (flags["--help"] || !command) {
      console.log(
        [
          "Usage:",
          "  node hostguard.mjs snapshot --out <file> [--manifest <file>] [--probe-services] [--json]",
          "  node hostguard.mjs compare --before <file> --after <file> [--json]",
          "  node hostguard.mjs verify --baseline <file> [--manifest <file>] [--probe-services] [--json]",
        ].join("\n")
      );
      return command ? 0 : 2;
    }

    if (command === "snapshot") {
      if (!flags["--out"]) throw new Error("snapshot requires --out <file>");
      const manifest = flags["--manifest"]
        ? loadJsonFile(path.resolve(flags["--manifest"]), "manifest")
        : defaultAntigravityManifest();
      const snap = takeSnapshot(manifest, { probeServices: Boolean(flags["--probe-services"]) });
      const outPath = path.resolve(flags["--out"]);
      mkdirSync(path.dirname(outPath), { recursive: true });
      writeFileSync(outPath, `${JSON.stringify(snap, null, 2)}\n`, "utf8");
      if (flags["--json"]) {
        console.log(JSON.stringify({ ok: true, out: outPath, pathCount: Object.keys(snap.paths).length, servicesAvailable: snap.servicesAvailable }));
      } else {
        console.log(`Snapshot written to ${outPath} (${Object.keys(snap.paths).length} paths, servicesAvailable=${snap.servicesAvailable})`);
      }
      return 0;
    }

    if (command === "compare") {
      if (!flags["--before"] || !flags["--after"]) {
        throw new Error("compare requires --before <file> and --after <file>");
      }
      const before = loadJsonFile(path.resolve(flags["--before"]), "before snapshot");
      const after = loadJsonFile(path.resolve(flags["--after"]), "after snapshot");
      const diff = compareSnapshots(before, after);
      if (flags["--json"]) {
        console.log(JSON.stringify(diff, null, 2));
      } else {
        console.log(`[${diff.statusDescription}] unchanged=${diff.unchangedCount}, changed=${diff.changed.length}, services=${diff.servicesComparison}`);
        for (const c of diff.changed) console.log(`  DRIFT ${c.path}: ${c.summary}`);
      }
      return diff.allUnchanged ? 0 : 1;
    }

    if (command === "verify") {
      if (!flags["--baseline"]) throw new Error("verify requires --baseline <file>");
      const before = loadJsonFile(path.resolve(flags["--baseline"]), "baseline snapshot");
      const manifest = flags["--manifest"]
        ? loadJsonFile(path.resolve(flags["--manifest"]), "manifest")
        : before.entries
          ? { version: 1, scope: before.scope || "baseline", entries: before.entries }
          : defaultAntigravityManifest();
      const after = takeSnapshot(manifest, { probeServices: Boolean(flags["--probe-services"]) });
      const diff = compareSnapshots(before, after);
      if (flags["--json"]) {
        console.log(JSON.stringify(diff, null, 2));
      } else {
        console.log(`[${diff.statusDescription}] unchanged=${diff.unchangedCount}, changed=${diff.changed.length}, services=${diff.servicesComparison}`);
        for (const c of diff.changed) console.log(`  DRIFT ${c.path}: ${c.summary}`);
      }
      return diff.allUnchanged ? 0 : 1;
    }

    throw new Error(`Unknown command: ${command}`);
  } catch (err) {
    console.error(`Hostguard error: ${err.message}`);
    return 2;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = runCli();
}
