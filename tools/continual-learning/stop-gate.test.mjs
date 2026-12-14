import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, utimesSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, test } from "node:test";
import { evaluateStopGate } from "./stop-gate.mjs";

const tempDirs = [];
function makeTempDir(prefix = "cl-test-") {
  const dir = mkdtempSync(path.join(os.tmpdir(), prefix));
  tempDirs.push(dir);
  return dir;
}

afterEach(() => {
  while (tempDirs.length > 0) {
    rmSync(tempDirs.pop(), { recursive: true, force: true });
  }
});

const STOP_GATE_CLI = path.resolve(import.meta.dirname, "stop-gate.mjs");

function createTranscript(dir, userTurns = 12, secretText = "SECRET_API_KEY_XYZ_9988") {
  const fp = path.join(dir, "transcript.jsonl");
  const lines = [];
  for (let i = 1; i <= userTurns; i++) {
    lines.push(JSON.stringify({ role: "user", text: `Turn ${i}: ${secretText}` }));
    lines.push(JSON.stringify({ role: "assistant", text: `Reply ${i}` }));
  }
  writeFileSync(fp, lines.join("\n") + "\n", "utf8");
  return fp;
}

describe("4-Gate Continual Learning Stop Hook", () => {
  test("Pre-Gate 0: skips immediately when continuationActive=true or executionNum > 1", () => {
    const root = makeTempDir();
    const transcriptPath = createTranscript(root, 15);
    const statePath = path.join(root, "state.json");
    const queuePath = path.join(root, "queue.jsonl");

    const r1 = evaluateStopGate(
      {
        conversationId: "conv-1",
        transcriptPath,
        terminationReason: "NO_TOOL_CALL",
        fullyIdle: true,
        continuationActive: true,
        executionNum: 1,
        cwd: root,
      },
      { statePath, queuePath }
    );
    assert.deepEqual(r1.output, { decision: "allow" });
    assert.equal(r1.gateResult, "skipped_continuation_active");
    assert.equal(existsSync(queuePath), false);

    const r2 = evaluateStopGate(
      {
        conversationId: "conv-1",
        transcriptPath,
        terminationReason: "NO_TOOL_CALL",
        fullyIdle: true,
        continuationActive: false,
        executionNum: 2,
        cwd: root,
      },
      { statePath, queuePath }
    );
    assert.deepEqual(r2.output, { decision: "allow" });
    assert.equal(r2.gateResult, "skipped_continuation_active");
  });

  test("Gate 1: blocks trigger on ERROR, USER_CANCELED, or fullyIdle=false", () => {
    const root = makeTempDir();
    const transcriptPath = createTranscript(root, 15);
    const opts = { statePath: path.join(root, "s.json"), queuePath: path.join(root, "q.jsonl") };

    for (const bad of [
      { terminationReason: "ERROR", error: "boom", fullyIdle: true },
      { terminationReason: "USER_CANCELED", fullyIdle: true },
      { terminationReason: "NO_TOOL_CALL", fullyIdle: false },
    ]) {
      const r = evaluateStopGate({ conversationId: "c1", transcriptPath, cwd: root, ...bad }, opts);
      assert.deepEqual(r.output, { decision: "allow" });
      assert.equal(r.triggered, false);
      assert.equal(r.gateResult, "failed_gate1_clean_completion");
    }
  });

  test("Gate 2: blocks trigger when user turns < minTurns (default 10)", () => {
    const root = makeTempDir();
    const transcriptPath = createTranscript(root, 9);
    const r = evaluateStopGate(
      { conversationId: "c1", transcriptPath, terminationReason: "NO_TOOL_CALL", fullyIdle: true, cwd: root },
      { statePath: path.join(root, "s.json"), queuePath: path.join(root, "q.jsonl") }
    );
    assert.equal(r.triggered, false);
    assert.equal(r.gateResult, "failed_gate2_min_turns");
  });

  test("Gate 3 & Gate 4: enforces 120-min cooldown and transcript advancement", () => {
    const root = makeTempDir();
    const transcriptPath = createTranscript(root, 12);
    const statePath = path.join(root, "s.json");
    const queuePath = path.join(root, "q.jsonl");
    const t0 = 1_765_360_000_000;

    // First run passes all 4 gates
    const r1 = evaluateStopGate(
      { conversationId: "c1", transcriptPath, terminationReason: "NO_TOOL_CALL", fullyIdle: true, cwd: root },
      { statePath, queuePath, nowMs: t0 }
    );
    assert.equal(r1.triggered, true);
    assert.deepEqual(r1.output, { decision: "allow" });

    // Gate 3: 30 minutes later -> blocked even if transcript changed
    const rTooSoon = evaluateStopGate(
      { conversationId: "c2", transcriptPath, terminationReason: "NO_TOOL_CALL", fullyIdle: true, cwd: root },
      { statePath, queuePath, nowMs: t0 + 30 * 60_000 }
    );
    assert.equal(rTooSoon.triggered, false);
    assert.equal(rTooSoon.gateResult, "failed_gate3_min_interval");

    // Gate 4: 125 minutes later, same conversationId, same transcript mtime/size -> blocked
    const rSameTranscript = evaluateStopGate(
      { conversationId: "c1", transcriptPath, terminationReason: "NO_TOOL_CALL", fullyIdle: true, cwd: root },
      { statePath, queuePath, nowMs: t0 + 125 * 60_000 }
    );
    assert.equal(rSameTranscript.triggered, false);
    assert.equal(rSameTranscript.gateResult, "failed_gate4_transcript_not_newer");

    // Bump transcript mtime -> passes Gate 3 & Gate 4
    const futureDate = new Date(Date.now() + 5000);
    utimesSync(transcriptPath, futureDate, futureDate);
    const r2 = evaluateStopGate(
      { conversationId: "c1", transcriptPath, terminationReason: "NO_TOOL_CALL", fullyIdle: true, cwd: root },
      { statePath, queuePath, nowMs: t0 + 125 * 60_000 }
    );
    assert.equal(r2.triggered, true);
  });

  test("advisory-queue never leaks transcript secrets into state or queue files", () => {
    const root = makeTempDir();
    const secret = "PRIVATE_ZALO_MESSAGE_AND_TOKEN_7744";
    const transcriptPath = createTranscript(root, 11, secret);
    const statePath = path.join(root, "state.json");
    const queuePath = path.join(root, "queue.jsonl");

    const r = evaluateStopGate(
      { conversationId: "c-secret", transcriptPath, terminationReason: "NO_TOOL_CALL", fullyIdle: true, cwd: root },
      { statePath, queuePath, mode: "advisory-queue" }
    );
    assert.equal(r.triggered, true);
    assert.deepEqual(r.output, { decision: "allow" });

    const queueText = readFileSync(queuePath, "utf8");
    const stateText = readFileSync(statePath, "utf8");
    assert.equal(queueText.includes(secret), false);
    assert.equal(stateText.includes(secret), false);
    const row = JSON.parse(queueText.trim());
    assert.equal(row.status, "pending_human_review");
    assert.equal(row.turnCount, 11);
  });

  test("prompt-review mode returns continue with ask_question guardrail and respects continuationActive", () => {
    const root = makeTempDir();
    const transcriptPath = createTranscript(root, 12);
    const statePath = path.join(root, "state.json");
    const queuePath = path.join(root, "queue.jsonl");

    const r1 = evaluateStopGate(
      { conversationId: "c-pr", transcriptPath, terminationReason: "NO_TOOL_CALL", fullyIdle: true, cwd: root },
      { statePath, queuePath, mode: "prompt-review" }
    );
    assert.equal(r1.output.decision, "continue");
    assert.match(r1.output.reason, /ask_question/);
    assert.match(r1.output.reason, /AGENTS\.md/);

    // Next turn with continuationActive=true must exit cleanly
    const r2 = evaluateStopGate(
      {
        conversationId: "c-pr",
        transcriptPath,
        terminationReason: "NO_TOOL_CALL",
        fullyIdle: true,
        continuationActive: true,
        cwd: root,
      },
      { statePath, queuePath, mode: "prompt-review" }
    );
    assert.deepEqual(r2.output, { decision: "allow" });
    assert.equal(r2.gateResult, "skipped_continuation_active");
  });

  test("CLI fails open on malformed JSON and coexists sequentially with anti-fabrication-core-gate", () => {
    const badRes = spawnSync(process.execPath, [STOP_GATE_CLI], {
      input: "{not-json",
      encoding: "utf8",
    });
    assert.equal(badRes.status, 0);
    assert.deepEqual(JSON.parse(badRes.stdout.trim()), { decision: "allow" });

    // Coexistence simulation with anti-fabrication-core-gate in an isolated hooks.json
    const root = makeTempDir("hooks-việt & sim-");
    const mockAntiFab = path.join(root, "mock_anti_fab.mjs");
    writeFileSync(mockAntiFab, 'console.log(JSON.stringify({ decision: "allow" }));\n', "utf8");

    const hooksConfig = {
      "anti-fabrication-core-gate": {
        enabled: true,
        Stop: [{ type: "command", command: `node "${mockAntiFab}"`, timeout: 15 }],
      },
      "continual-learning-4gate": {
        enabled: true,
        Stop: [{ type: "command", command: `node "${STOP_GATE_CLI}" --mode advisory-queue`, timeout: 10 }],
      },
    };
    const hooksPath = path.join(root, "hooks.json");
    writeFileSync(hooksPath, JSON.stringify(hooksConfig, null, 2), "utf8");
    const parsedHooks = JSON.parse(readFileSync(hooksPath, "utf8"));
    assert.equal(Object.keys(parsedHooks).length, 2);

    const transcriptPath = createTranscript(root, 10);
    const stdinPayload = JSON.stringify({
      conversationId: "conv-coexist",
      transcriptPath,
      terminationReason: "NO_TOOL_CALL",
      fullyIdle: true,
      continuationActive: false,
      cwd: root,
    });

    const res1 = spawnSync(process.execPath, [mockAntiFab], { input: stdinPayload, encoding: "utf8" });
    assert.equal(res1.status, 0);
    assert.deepEqual(JSON.parse(res1.stdout.trim()), { decision: "allow" });

    const res2 = spawnSync(
      process.execPath,
      [STOP_GATE_CLI, "--state", path.join(root, "s.json"), "--queue", path.join(root, "q.jsonl")],
      { input: stdinPayload, encoding: "utf8" }
    );
    assert.equal(res2.status, 0);
    assert.deepEqual(JSON.parse(res2.stdout.trim()), { decision: "allow" });
    assert.equal(existsSync(path.join(root, "q.jsonl")), true);
  });
});
