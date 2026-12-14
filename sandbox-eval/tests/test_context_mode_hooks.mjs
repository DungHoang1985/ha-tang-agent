import { spawn, spawnSync } from "node:child_process";
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";

const WORKSPACE = "d:\\ANTIGRAVITY\\ha-tang-antigravity";
const SB = path.join(WORKSPACE, "sandbox-eval");
const CM_PKG = path.join(SB, "context-mode-pkg", "node_modules", "context-mode");
const CLI_MJS = path.join(CM_PKG, "cli.mjs");
const HOOK_MJS = path.join(CM_PKG, "hook.mjs");
const SERVER_MJS = path.join(CM_PKG, "server.mjs");
const CM_DATA = path.join(SB, "cm-data");
const FAKE_HOME = path.join(SB, "fake-home");
const ALLOWED_ROOT = path.join(SB, "fixtures", "allowed-root");
const RESULTS_PATH = path.join(SB, "results", "context_mode_tests.json");

function isolatedEnv(extra = {}) {
  return {
    ...process.env,
    HOME: FAKE_HOME,
    USERPROFILE: FAKE_HOME,
    CLAUDE_CONFIG_DIR: path.join(FAKE_HOME, ".claude"),
    GEMINI_CLI_HOME: FAKE_HOME,
    CONTEXT_MODE_DATA_DIR: CM_DATA,
    ...extra,
  };
}

function runHook(agent, payload, envExtra = {}) {
  const res = spawnSync(process.execPath, [HOOK_MJS, "--agent", agent], {
    input: JSON.stringify(payload),
    encoding: "utf8",
    cwd: ALLOWED_ROOT,
    env: isolatedEnv(envExtra),
    timeout: 10000,
  });
  let parsed = null;
  try {
    parsed = res.stdout.trim() ? JSON.parse(res.stdout.trim()) : null;
  } catch {}
  return {
    status: res.status,
    stdout: res.stdout.trim(),
    stderr: res.stderr.trim(),
    parsed,
  };
}

class McpNodeClient {
  constructor(script, args, cwd) {
    this.script = script;
    this.args = args;
    this.cwd = cwd;
    this.nextId = 1;
    this.pending = new Map();
    this.buf = "";
    this.stderrChunks = [];
    this.proc = null;
  }

  async start() {
    this.proc = spawn(process.execPath, [this.script, ...this.args], {
      cwd: this.cwd,
      env: isolatedEnv(),
      stdio: ["pipe", "pipe", "pipe"],
    });
    this.proc.stdout.setEncoding("utf8");
    this.proc.stderr.setEncoding("utf8");
    this.proc.stderr.on("data", (d) => this.stderrChunks.push(d));
    this.proc.stdout.on("data", (chunk) => {
      this.buf += chunk;
      let idx;
      while ((idx = this.buf.indexOf("\n")) !== -1) {
        const line = this.buf.slice(0, idx).trim();
        this.buf = this.buf.slice(idx + 1);
        if (!line) continue;
        try {
          const msg = JSON.parse(line);
          if (msg.id !== undefined && this.pending.has(msg.id)) {
            const { resolve, reject, timer } = this.pending.get(msg.id);
            clearTimeout(timer);
            this.pending.delete(msg.id);
            if (msg.error) reject(new Error(JSON.stringify(msg.error)));
            else resolve(msg.result);
          }
        } catch {}
      }
    });
    const init = await this.request("initialize", {
      protocolVersion: "2024-11-05",
      capabilities: {},
      clientInfo: { name: "context-mode-verifier", version: "1.0.0" },
    });
    this.notify("notifications/initialized", {});
    return init;
  }

  request(method, params, timeoutMs = 15000) {
    return new Promise((resolve, reject) => {
      const id = this.nextId++;
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`MCP request ${method} timed out after ${timeoutMs}ms`));
      }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      this.proc.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n");
    });
  }

  notify(method, params) {
    this.proc.stdin.write(JSON.stringify({ jsonrpc: "2.0", method, params }) + "\n");
  }

  async callTool(name, args, timeoutMs = 15000) {
    const t0 = performance.now();
    const res = await this.request("tools/call", { name, arguments: args }, timeoutMs);
    const elapsedMs = Math.round((performance.now() - t0) * 100) / 100;
    const text = (res.content || []).map((c) => c.text || "").join("\n");
    return {
      isError: Boolean(res.isError),
      text,
      bytes: Buffer.byteLength(text, "utf8"),
      elapsedMs,
    };
  }

  async close() {
    if (!this.proc) return;
    try {
      this.proc.stdin.end();
    } catch {}
    await new Promise((resolve) => {
      const t = setTimeout(() => {
        try {
          this.proc.kill("SIGKILL");
        } catch {}
        resolve();
      }, 1500);
      this.proc.once("exit", () => {
        clearTimeout(t);
        resolve();
      });
    });
  }
}

function listFilesRecursive(dir) {
  if (!existsSync(dir)) return [];
  const out = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...listFilesRecursive(full));
    else out.push(full);
  }
  return out;
}

async function main() {
  // Prepare fake-home copies of real user configs
  const fakeClaudeDir = path.join(FAKE_HOME, ".claude");
  const fakeGeminiDir = path.join(FAKE_HOME, ".gemini", "config");
  const fakeProjAgents = path.join(FAKE_HOME, "proj-nghien-cuu", ".agents");
  mkdirSync(fakeClaudeDir, { recursive: true });
  mkdirSync(fakeGeminiDir, { recursive: true });
  mkdirSync(fakeProjAgents, { recursive: true });

  const realClaudeSettings = path.join(os.homedir(), ".claude", "settings.json");
  const realGeminiHooks = path.join(os.homedir(), ".gemini", "config", "hooks.json");
  const realNghienCuuHooks = "D:\\ADD IN\\_luu-cuc-bo\\antigravity-nghien-cuu\\.agents\\hooks.json";

  const fakeClaudeSettings = path.join(fakeClaudeDir, "settings.json");
  const fakeAgentsHooks = path.join(fakeProjAgents, "hooks.json");
  copyFileSync(realClaudeSettings, fakeClaudeSettings);
  copyFileSync(realGeminiHooks, path.join(fakeGeminiDir, "hooks.json"));
  copyFileSync(realNghienCuuHooks, fakeAgentsHooks);

  const claudeBefore = readFileSync(fakeClaudeSettings, "utf8");
  const agentsBefore = readFileSync(fakeAgentsHooks, "utf8");

  const report = {
    executed_at_utc: new Date().toISOString(),
    node_version: process.version,
    cm_data_dir: CM_DATA,
    fake_home: FAKE_HOME,
    tests: [],
  };

  // T1: Hook PreToolUse enforcement (Claude Code & Gemini CLI)
  const hWebFetch = runHook("claude-code", {
    hook_event_name: "PreToolUse",
    session_id: "cm-test-s1",
    cwd: ALLOWED_ROOT,
    tool_name: "WebFetch",
    tool_input: { url: "https://example.com/docs", prompt: "read docs" },
  });
  const hBashCurlClaude = runHook("claude-code", {
    hook_event_name: "PreToolUse",
    session_id: "cm-test-s1",
    cwd: ALLOWED_ROOT,
    tool_name: "Bash",
    tool_input: { command: "curl -s https://example.com/api" },
  });
  const hBashPostReplaceClaude = runHook("claude-code", {
    hook_event_name: "PostToolUse",
    session_id: "cm-test-s1",
    cwd: ALLOWED_ROOT,
    tool_name: "Bash",
    tool_input: { command: "type big_log.log" },
    tool_response: {
      stdout: readFileSync(path.join(ALLOWED_ROOT, "big_log.log"), "utf8"),
      stderr: "",
      interrupted: false,
    },
  });
  const hBashCurlCodex = runHook("codex", {
    hook_event_name: "PreToolUse",
    session_id: "cm-test-c1",
    cwd: ALLOWED_ROOT,
    tool_name: "Bash",
    tool_input: { command: "curl -s https://example.com/api" },
  });
  const hBashLs = runHook("claude-code", {
    hook_event_name: "PreToolUse",
    session_id: "cm-test-s1",
    cwd: ALLOWED_ROOT,
    tool_name: "Bash",
    tool_input: { command: "ls -la" },
  });
  const hReadBig = runHook("claude-code", {
    hook_event_name: "PreToolUse",
    session_id: "cm-test-s1",
    cwd: ALLOWED_ROOT,
    tool_name: "Read",
    tool_input: { file_path: path.join(ALLOWED_ROOT, "big_log.log") },
  });
  const hGeminiWeb = runHook("gemini", {
    hook_event_name: "BeforeTool",
    session_id: "cm-test-g1",
    cwd: ALLOWED_ROOT,
    tool_name: "web_fetch",
    tool_input: { prompt: "Fetch https://example.com/docs" },
  });
  const hStop = runHook("claude-code", {
    hook_event_name: "Stop",
    session_id: "cm-test-s1",
    cwd: ALLOWED_ROOT,
  });

  report.tests.push({
    id: "T1_hook_pretooluse_posttooluse_and_stop",
    passed:
      hWebFetch.status === 0 &&
      hWebFetch.stdout.includes("deny") &&
      hBashCurlClaude.status === 0 &&
      hBashCurlClaude.stdout === "" &&
      hBashPostReplaceClaude.status === 0 &&
      hBashPostReplaceClaude.stdout.includes("updatedMCPToolOutput") === false &&
      (hBashPostReplaceClaude.stdout.includes("updatedToolOutput") || hBashPostReplaceClaude.stdout.includes("ctx_search")) &&
      hBashCurlCodex.status === 0 &&
      hBashCurlCodex.stdout.includes("deny") &&
      hBashLs.status === 0 &&
      !hBashLs.stdout.includes("deny") &&
      hReadBig.status === 0 &&
      hReadBig.stdout.includes("deny") &&
      hGeminiWeb.status === 0 &&
      hGeminiWeb.stdout.includes("deny") &&
      hStop.status === 0 &&
      !hStop.stdout.includes("deny"),
    details: {
      hWebFetch,
      hBashCurlClaude,
      hBashPostReplaceClaude_bytes: Buffer.byteLength(hBashPostReplaceClaude.stdout, "utf8"),
      hBashPostReplaceClaude_preview: hBashPostReplaceClaude.stdout.slice(0, 500),
      hBashCurlCodex,
      hBashLs,
      hReadBig,
      hGeminiWeb,
      hStop,
    },
  });

  // T2: Setup dry-run in fake-home & preservation of existing hooks
  const setupDry = spawnSync(
    process.execPath,
    [CLI_MJS, "setup", "--dry-run", "--json"],
    {
      encoding: "utf8",
      cwd: path.join(FAKE_HOME, "proj-nghien-cuu"),
      env: isolatedEnv(),
      timeout: 15000,
    }
  );
  const claudeAfter = readFileSync(fakeClaudeSettings, "utf8");
  const agentsAfter = readFileSync(fakeAgentsHooks, "utf8");
  report.tests.push({
    id: "T2_setup_dry_run_and_hook_preservation",
    passed:
      claudeBefore === claudeAfter &&
      agentsBefore === agentsAfter,
    details: {
      setup_exit_code: setupDry.status,
      setup_stdout: setupDry.stdout.trim(),
      setup_stderr: setupDry.stderr.trim(),
      claude_settings_unchanged: claudeBefore === claudeAfter,
      agents_hooks_unchanged: agentsBefore === agentsAfter,
    },
  });

  // T3: MCP server (server.mjs) tools, ctx_index, ctx_search (FTS5 + zeroHits), ctx_execute
  const client = new McpNodeClient(SERVER_MJS, ["--agent", "claude-code"], ALLOWED_ROOT);
  const initInfo = await client.start();
  const toolsList = await client.request("tools/list", {});
  report.mcp_server_info = initInfo.serverInfo || null;
  report.mcp_tools = (toolsList.tools || []).map((t) => ({
    name: t.name,
    required: t.inputSchema?.required || [],
    properties: Object.keys(t.inputSchema?.properties || {}),
  }));

  const bigLogContent = readFileSync(path.join(ALLOWED_ROOT, "big_log.log"), "utf8");
  const rIndex = await client.callTool("ctx_index", {
    content: bigLogContent,
    source: "big_log_test",
  });
  const rSearchHit = await client.callTool("ctx_search", {
    queries: ["E_TIMEOUT upstream pipe"],
    source: "big_log_test",
  });
  const rSearchMissing = await client.callTool("ctx_search", {
    queries: ["NONEXISTENT_XYZ_TOKEN"],
    source: "missing_source_probe",
    scope: "session",
  });
  const rExec = await client.callTool("ctx_execute", {
    language: "javascript",
    code: "const fs = require('fs'); const txt = fs.readFileSync('big_log.log','utf8'); const errs = txt.split('\\n').filter(l=>l.includes('ERROR')); console.log('errors=' + errs.length); console.log(errs.slice(0,3).join('\\n'));",
  });

  await client.close();

  report.tests.push({
    id: "T3_mcp_fts5_index_search_execute",
    passed:
      !rIndex.isError &&
      !rSearchHit.isError &&
      rSearchHit.text.includes("E_TIMEOUT") &&
      rSearchHit.bytes < 5000 &&
      !rExec.isError &&
      rExec.text.includes("errors=12"),
    details: {
      raw_big_log_bytes: Buffer.byteLength(bigLogContent, "utf8"),
      rIndex,
      rSearchHit,
      rSearchMissing,
      rExec,
    },
  });

  // T4: Verify DB files stored in cm-data and NOT in real ~/.context-mode
  const cmFiles = listFilesRecursive(CM_DATA);
  const realHomeCmExists = existsSync(path.join(os.homedir(), ".context-mode"));
  report.tests.push({
    id: "T4_isolated_sqlite_db_and_zero_real_home_touch",
    passed: cmFiles.some((f) => f.endsWith(".db")) && !realHomeCmExists,
    details: {
      cm_data_files: cmFiles,
      real_home_context_mode_exists: realHomeCmExists,
    },
  });

  writeFileSync(RESULTS_PATH, JSON.stringify(report, null, 2), "utf8");
  console.log(JSON.stringify(report, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
