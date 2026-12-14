#!/usr/bin/env node
/**
 * 4-Gate Continual Learning Stop Hook for Antigravity IDE (Windows 11)
 * Inspired by cursor/plugins (MIT @ 848dd7c: continual-learning-stop.ts)
 * and Asymptote-Labs/agent-beacon (MIT @ f5eab93: beacon-memory-distill).
 *
 * Adapted to Antigravity IDE camelCase Stop Hook contract:
 *   Input:  conversationId, workspacePaths, transcriptPath, artifactDirectoryPath,
 *           terminationReason, error, fullyIdle, continuationActive, executionNum, cwd
 *   Output: {"decision": "allow"} or {"decision": "continue", "reason": "..."}
 *
 * Privacy & Safety invariants:
 *   - NEVER copies transcript text or secrets into state/queue files.
 *   - NEVER auto-edits AGENTS.md or global configs.
 *   - Fails open ({"decision": "allow"}, exit 0) on invalid input so it never blocks Antigravity.
 */

import { appendFileSync, existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

export const DEFAULT_MIN_TURNS = 10;
export const DEFAULT_MIN_INTERVAL_MINUTES = 120;
export const DEFAULT_MODE = "advisory-queue";

function parsePositiveInt(raw, fallback) {
  if (raw === undefined || raw === null || raw === "") return fallback;
  const n = Number.parseInt(String(raw), 10);
  return Number.isFinite(n) && n > 0 ? n : fallback;
}

function loadState(statePath) {
  const empty = {
    version: 1,
    lastTriggeredAtMs: null,
    lastIndexedMtimeMs: null,
    lastIndexedSize: null,
    lastConversationId: null,
  };
  if (!existsSync(statePath)) return empty;
  try {
    const parsed = JSON.parse(readFileSync(statePath, "utf8"));
    if (!parsed || typeof parsed !== "object" || parsed.version !== 1) return empty;
    return {
      version: 1,
      lastTriggeredAtMs:
        typeof parsed.lastTriggeredAtMs === "number" && Number.isFinite(parsed.lastTriggeredAtMs)
          ? parsed.lastTriggeredAtMs
          : null,
      lastIndexedMtimeMs:
        typeof parsed.lastIndexedMtimeMs === "number" && Number.isFinite(parsed.lastIndexedMtimeMs)
          ? parsed.lastIndexedMtimeMs
          : null,
      lastIndexedSize:
        typeof parsed.lastIndexedSize === "number" && Number.isFinite(parsed.lastIndexedSize)
          ? parsed.lastIndexedSize
          : null,
      lastConversationId:
        typeof parsed.lastConversationId === "string" ? parsed.lastConversationId : null,
    };
  } catch {
    return empty;
  }
}

function saveState(statePath, state) {
  mkdirSync(path.dirname(statePath), { recursive: true });
  writeFileSync(statePath, `${JSON.stringify(state, null, 2)}\n`, "utf8");
}

function appendQueueMetadata(queuePath, entry) {
  mkdirSync(path.dirname(queuePath), { recursive: true });
  appendFileSync(queuePath, `${JSON.stringify(entry)}\n`, "utf8");
}

/**
 * Counts user turns in a JSONL transcript without retaining any message content.
 */
export function countTranscriptUserTurns(transcriptPath) {
  if (!transcriptPath || !existsSync(transcriptPath)) {
    return { exists: false, turnCount: 0, mtimeMs: null, size: null };
  }
  let stat;
  try {
    stat = statSync(transcriptPath);
    if (!stat.isFile()) {
      return { exists: false, turnCount: 0, mtimeMs: null, size: null };
    }
  } catch {
    return { exists: false, turnCount: 0, mtimeMs: null, size: null };
  }

  let raw;
  try {
    raw = readFileSync(transcriptPath, "utf8");
  } catch {
    return { exists: false, turnCount: 0, mtimeMs: stat.mtimeMs, size: stat.size };
  }

  const lines = raw.split(/\r?\n/).filter((l) => l.trim().length > 0);
  let explicitUserTurns = 0;
  let structuredEventCount = 0;

  for (const line of lines) {
    try {
      const obj = JSON.parse(line);
      if (obj && typeof obj === "object") {
        const hasRoleOrType =
          "role" in obj ||
          "type" in obj ||
          "kind" in obj ||
          "stepType" in obj ||
          "userInput" in obj ||
          "userMessage" in obj;
        if (hasRoleOrType) structuredEventCount++;

        const role = typeof obj.role === "string" ? obj.role.toLowerCase() : "";
        const type = typeof obj.type === "string" ? obj.type.toLowerCase() : "";
        const kind = typeof obj.kind === "string" ? obj.kind.toLowerCase() : "";
        const stepType = typeof obj.stepType === "string" ? obj.stepType.toLowerCase() : "";

        if (
          role === "user" ||
          type === "user" ||
          type === "user_message" ||
          kind === "user" ||
          stepType.includes("user_input") ||
          "userInput" in obj ||
          "userMessage" in obj
        ) {
          explicitUserTurns++;
        }
      }
    } catch {
      // Ignore malformed lines when counting
    }
  }

  const turnCount = structuredEventCount > 0 ? explicitUserTurns : lines.length;
  return {
    exists: true,
    turnCount,
    mtimeMs: stat.mtimeMs,
    size: stat.size,
  };
}

export function evaluateStopGate(payload, options = {}) {
  const cwd = payload?.cwd || options.cwd || process.cwd();
  const mode = options.mode || process.env.CL_MODE || DEFAULT_MODE;
  const minTurns = parsePositiveInt(options.minTurns ?? process.env.CL_MIN_TURNS, DEFAULT_MIN_TURNS);
  const minIntervalMinutes = parsePositiveInt(
    options.minIntervalMinutes ?? process.env.CL_MIN_INTERVAL_MINUTES,
    DEFAULT_MIN_INTERVAL_MINUTES
  );
  const nowMs =
    typeof options.nowMs === "number" && Number.isFinite(options.nowMs) ? options.nowMs : Date.now();
  const statePath =
    options.statePath ||
    process.env.CL_STATE_PATH ||
    path.join(cwd, ".agents", "state", "continual-learning-state.json");
  const queuePath =
    options.queuePath ||
    process.env.CL_QUEUE_PATH ||
    path.join(cwd, ".agents", "state", "continual-learning-queue.jsonl");

  // Pre-Gate 0: Anti-Loop (must never trigger inside a Stop continuation)
  if (payload?.continuationActive === true || (typeof payload?.executionNum === "number" && payload.executionNum > 1)) {
    return {
      output: { decision: "allow" },
      triggered: false,
      gateResult: "skipped_continuation_active",
      statePath,
      queuePath,
    };
  }

  // Gate 1: Clean completion
  const terminationReason = payload?.terminationReason || "";
  const hasError = typeof payload?.error === "string" && payload.error.trim().length > 0;
  const isIdle = payload?.fullyIdle !== false;
  if (terminationReason !== "NO_TOOL_CALL" || hasError || !isIdle) {
    return {
      output: { decision: "allow" },
      triggered: false,
      gateResult: "failed_gate1_clean_completion",
      details: { terminationReason, hasError, isIdle },
      statePath,
      queuePath,
    };
  }

  // Gate 2 & Gate 4 depend on transcript inspection
  const transcriptPath = payload?.transcriptPath || null;
  const transcriptInfo = countTranscriptUserTurns(transcriptPath);
  if (!transcriptInfo.exists) {
    return {
      output: { decision: "allow" },
      triggered: false,
      gateResult: "failed_gate4_transcript_missing",
      statePath,
      queuePath,
    };
  }

  if (transcriptInfo.turnCount < minTurns) {
    return {
      output: { decision: "allow" },
      triggered: false,
      gateResult: "failed_gate2_min_turns",
      details: { turnCount: transcriptInfo.turnCount, minTurns },
      statePath,
      queuePath,
    };
  }

  const state = loadState(statePath);

  // Gate 3: Minimum interval (default 120 minutes)
  if (state.lastTriggeredAtMs !== null) {
    const elapsedMs = nowMs - state.lastTriggeredAtMs;
    const requiredMs = minIntervalMinutes * 60_000;
    if (elapsedMs < requiredMs) {
      return {
        output: { decision: "allow" },
        triggered: false,
        gateResult: "failed_gate3_min_interval",
        details: { elapsedMinutes: Math.floor(elapsedMs / 60_000), minIntervalMinutes },
        statePath,
        queuePath,
      };
    }
  }

  // Gate 4: Transcript newer than previously indexed checkpoint
  const conversationId = typeof payload?.conversationId === "string" ? payload.conversationId : null;
  const hasAdvanced =
    state.lastIndexedMtimeMs === null ||
    transcriptInfo.mtimeMs > state.lastIndexedMtimeMs ||
    transcriptInfo.size !== state.lastIndexedSize ||
    (conversationId !== null && conversationId !== state.lastConversationId);

  if (!hasAdvanced) {
    return {
      output: { decision: "allow" },
      triggered: false,
      gateResult: "failed_gate4_transcript_not_newer",
      statePath,
      queuePath,
    };
  }

  // All 4 gates passed -> persist metadata state (never transcript content)
  const nextState = {
    version: 1,
    lastTriggeredAtMs: nowMs,
    lastIndexedMtimeMs: transcriptInfo.mtimeMs,
    lastIndexedSize: transcriptInfo.size,
    lastConversationId: conversationId,
  };
  saveState(statePath, nextState);

  if (mode === "prompt-review") {
    return {
      output: {
        decision: "continue",
        reason:
          "4-Gate Continual Learning đã đạt ngưỡng (clean completion, đủ lượt, đủ khoảng nghỉ, transcript mới). Hãy dùng skill `distill-lessons` soạn tối đa 3 bài học ứng viên từ phiên này và BẮT BUỘC hỏi người dùng duyệt qua `ask_question` trước khi ghi; TUYỆT ĐỐI không tự sửa `AGENTS.md`.",
      },
      triggered: true,
      mode: "prompt-review",
      gateResult: "passed_all_gates",
      turnCount: transcriptInfo.turnCount,
      statePath,
      queuePath,
    };
  }

  // Default: advisory-queue (metadata-only queue + allow clean exit)
  const queueEntry = {
    queuedAtUtc: new Date(nowMs).toISOString(),
    conversationId,
    transcriptPath,
    turnCount: transcriptInfo.turnCount,
    mtimeMs: transcriptInfo.mtimeMs,
    size: transcriptInfo.size,
    status: "pending_human_review",
  };
  appendQueueMetadata(queuePath, queueEntry);

  return {
    output: { decision: "allow" },
    triggered: true,
    mode: "advisory-queue",
    gateResult: "passed_all_gates",
    turnCount: transcriptInfo.turnCount,
    queueEntry,
    statePath,
    queuePath,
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
    if (token === "--debug-stderr") {
      opts.debugStderr = true;
      continue;
    }
    const val = argv[i + 1];
    if (val === undefined) throw new Error(`Missing value for ${token}`);
    if (token === "--mode") opts.mode = val;
    else if (token === "--min-turns") opts.minTurns = Number(val);
    else if (token === "--min-interval-min") opts.minIntervalMinutes = Number(val);
    else if (token === "--state") opts.statePath = path.resolve(val);
    else if (token === "--queue") opts.queuePath = path.resolve(val);
    else if (token === "--now-ms") opts.nowMs = Number(val);
    else throw new Error(`Unknown option: ${token}`);
    i++;
  }
  return opts;
}

export function runCli(argv = process.argv.slice(2), stdinRaw = null) {
  try {
    const opts = parseCliArgs(argv);
    if (opts.help) {
      console.log(
        "Usage: node stop-gate.mjs [--mode advisory-queue|prompt-review] [--min-turns 10] [--min-interval-min 120] [--state <file>] [--queue <file>] [--now-ms <ms>] [--debug-stderr]"
      );
      return 0;
    }
    const raw = stdinRaw !== null ? stdinRaw : readFileSync(0, "utf8");
    if (!raw || !raw.trim()) {
      console.error("[continual-learning-stop] Empty stdin; failing open.");
      console.log(JSON.stringify({ decision: "allow" }));
      return 0;
    }
    const payload = JSON.parse(raw);
    const result = evaluateStopGate(payload, opts);
    if (opts.debugStderr) {
      console.error(`[continual-learning-stop] gateResult=${result.gateResult} triggered=${result.triggered}`);
    }
    console.log(JSON.stringify(result.output));
    return 0;
  } catch (err) {
    console.error(`[continual-learning-stop] Fail-open error: ${err.message}`);
    console.log(JSON.stringify({ decision: "allow" }));
    return 0;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = runCli();
}
